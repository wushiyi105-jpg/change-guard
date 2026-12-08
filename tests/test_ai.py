from __future__ import annotations

import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from change_guard.adapters.db import SQLiteReviewStore
from change_guard.app.ai_review import normalize_first
from change_guard.domain.errors import ModelFailure
from change_guard.iface.web import create_app

from conftest import make_repo, wait_task


def setup_review(client: TestClient, tmp_path) -> str:
    repo, base, head = make_repo(tmp_path)
    created = client.post("/reviews", data={
        "repo_path": str(repo), "base_ref": base, "head_ref": head, "title": "AI 取消签名",
    }, follow_redirects=False)
    assert created.status_code == 303
    return created.headers["location"]


def save_config(client: TestClient, base_url: str, model: str = "fake-1", key: str = "sk-test-1234") -> None:
    response = client.post("/ai", data={"base_url": base_url, "model": model, "api_key": key})
    assert response.status_code == 200
    assert "配置已保存" in response.text


def preview_and_confirm(client: TestClient, review_url: str) -> str:
    preview = client.post(f"{review_url}/ai/preview", follow_redirects=False)
    assert preview.status_code == 303, preview.text
    task_url = preview.headers["location"]
    confirm = client.post(f"{task_url}/confirm", follow_redirects=False)
    assert confirm.status_code == 303, confirm.text
    return task_url


def test_normalize_first_requires_substantive_content():
    review = {"findings": [{"id": "signature-1"}]}
    for payload in (
        {"generate": [{}]},
        {"generate": [{"title": "   ", "detail": "", "checklist": ["仍有一个动作"]}]},
        {
            "judge": [{"finding_id": "signature-1", "reason": "   "}],
            "explain": [{"path": "app.py", "why": ""}],
            "generate": [{"title": "空", "detail": "  "}],
        },
        {
            "judge": [{"finding_id": "missing", "reason": "看似有理由但没有有效引用"}],
            "explain": [{"path": "", "why": "没有业务路径"}],
        },
    ):
        with pytest.raises(ModelFailure, match="实质内容"):
            normalize_first(json.dumps(payload, ensure_ascii=False), review)

    no_issue = normalize_first(json.dumps({
        "generate": [{
            "title": "本次改动未发现新增阻断风险",
            "detail": "依据本次 diff 与静态影响链，现有调用方已同步；运行时仍需按验证清单确认。",
            "checklist": [],
        }],
    }, ensure_ascii=False), review)
    assert no_issue["suggestions"][0]["title"] == "本次改动未发现新增阻断风险"
    assert no_issue["suggestions"][0]["detail"]


def test_empty_model_output_keeps_report_locked_then_retry_unlocks(tmp_path, fake_model):
    fake_model.first_override = {"generate": [{}]}
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        review_id = review_url.rsplit("/", 1)[-1]
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"failed", "succeeded"})
        assert task["status"] == "failed", task
        assert "实质内容" in task["error"]
        assert task["result"] is None
        assert app.state.store.latest_complete_ai_task(review_id) is None
        blocked = client.get(f"{review_url}/export?format=json")
        assert blocked.status_code == 409
        assert "正式报告锁定" in blocked.text

        fake_model.first_override = None
        retry_url = preview_and_confirm(client, review_url)
        retry = wait_task(client, f"{retry_url}/state", {"failed", "succeeded"})
        assert retry["status"] == "succeeded", retry
        assert retry["result"]["partial"] is False
        exported = client.get(f"{review_url}/export?format=json")
        assert exported.status_code == 200
        payload = json.loads(exported.text)
        assert payload["finalized"] is True
        assert payload["model_gate"]["task_id"] == retry["id"]


def test_latest_complete_task_rejects_legacy_empty_result(tmp_path):
    store = SQLiteReviewStore(tmp_path / "legacy.db")
    store.init()
    now = "2026-12-08T00:00:00+00:00"
    store.create_ai_task({
        "id": "ait_legacy_empty", "review_id": "rev_empty", "status": "succeeded",
        "base_url": "http://127.0.0.1:8052/v1", "model": "fake-1",
        "key_ciphertext": "cipher", "key_last4": "1234",
        "config_version": 1, "config_fingerprint": "fp", "scope_json": "{}",
        "budget_calls": 5, "calls_used": 1, "max_attempts": 3, "attempts": 1,
        "lease_owner": None, "lease_expires": None, "cancel_requested": 0,
        "result_json": json.dumps({
            "generated_at": now, "judgments": [], "explanations": [],
            "suggestions": [{}], "partial": False,
        }),
        "error": None, "created_at": now, "updated_at": now,
    })
    assert store.latest_complete_ai_task("rev_empty") is None


def test_config_is_encrypted_and_masked(tmp_path):
    db = tmp_path / "ai.db"
    app = create_app(db_path=str(db), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, "https://api.example.com/v1", key="sk-plain-9876")
        settings = client.get("/settings")
        assert "sk-plain-9876" not in settings.text
        assert "9876" in settings.text
        assert "v1" in settings.text
    config = app.state.store.get_ai_config(with_secret=True)
    assert config["key_ciphertext"] != "sk-plain-9876"
    assert config["key_last4"] == "9876"
    assert b"sk-plain-9876" not in db.read_bytes()
    assert (tmp_path / "secret.key").exists()


def test_preview_rejects_config_change_before_confirm(tmp_path):
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, "https://api.example.com/v1", model="model-a")
        review_url = setup_review(client, tmp_path)
        preview = client.post(f"{review_url}/ai/preview", follow_redirects=False)
        task_url = preview.headers["location"]
        save_config(client, "https://api.example.com/v1", model="model-b")
        confirm = client.post(f"{task_url}/confirm", follow_redirects=False)
        assert confirm.status_code == 409
        assert "配置在预览后发生变化" in confirm.text
        state = client.get(f"{task_url}/state").json()
        assert state["status"] == "awaiting_confirmation"
        assert state["calls_used"] == 0


def test_ai_task_uses_bounded_tool_loop_and_read_only_tool(tmp_path, fake_model):
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        assert task["calls_used"] == 3
        assert task["result"]["judgments"]
        assert task["result"]["explanations"]
        assert task["result"]["suggestions"]
        assert task["result"]["tool_observations"][0]["ok"] is True
        assert "diff" in task["result"]["tool_observations"][0]["text"]
        assert task["result"]["tool_steps"][0]["action"] == "finish"
        assert task["result"]["feedback"]
        assert fake_model.requests[0]["authorization"] == "Bearer sk-test-1234"
        page = client.get(task_url)
        assert page.status_code == 200
        assert "工具计划与观察" in page.text
        assert "已完成" in page.text


def test_cancel_in_flight_then_resume_uses_remaining_budget(tmp_path, fake_model):
    fake_model.delay_first = 1.2
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.get(f"{task_url}/state").json()
            if state["status"] == "running" and state["calls_used"] == 1:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("task never entered running with a reserved call")
        cancelled = client.post(f"{task_url}/cancel", follow_redirects=False)
        assert cancelled.status_code == 303
        task = wait_task(client, f"{task_url}/state", {"cancelled", "succeeded", "failed"})
        assert task["status"] == "cancelled"
        assert task["calls_used"] == 1

        fake_model.delay_first = 0
        resumed = client.post(f"{task_url}/resume", follow_redirects=False)
        assert resumed.status_code == 303
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        assert task["attempts"] == 2
        assert task["calls_used"] == 4
        assert task["result"]["partial"] is False


def test_resume_rejects_task_after_config_change(tmp_path, fake_model):
    fake_model.delay_first = 1.2
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.get(f"{task_url}/state").json()
            if state["status"] == "running" and state["calls_used"] == 1:
                break
            time.sleep(0.05)
        client.post(f"{task_url}/cancel", follow_redirects=False)
        wait_task(client, f"{task_url}/state", {"cancelled", "succeeded", "failed"})
        save_config(client, fake_model.base_url, model="fake-2")
        resumed = client.post(f"{task_url}/resume", follow_redirects=False)
        assert resumed.status_code == 409
        assert "旧任务不能恢复" in resumed.text


def test_key_deletion_mid_run_stops_all_following_requests(tmp_path, fake_model):
    fake_model.delay_first = 1.2
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.get(f"{task_url}/state").json()
            if state["status"] == "running" and state["calls_used"] == 1:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("task never entered running with a reserved call")
        deleted = client.post("/ai/delete-key", follow_redirects=False)
        assert deleted.status_code == 303
        task = wait_task(client, f"{task_url}/state", {"failed", "cancelled"})
        assert task["status"] == "failed", task
        assert task["calls_used"] == 1
        assert len(fake_model.requests) == 1
        assert "后续请求已停止" in task["error"]


def test_config_swap_mid_run_rejects_old_task_without_second_request(tmp_path, fake_model):
    fake_model.delay_first = 1.2
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url, key="sk-old-1234")
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.get(f"{task_url}/state").json()
            if state["status"] == "running" and state["calls_used"] == 1:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("task never entered running with a reserved call")
        save_config(client, fake_model.base_url, key="sk-new-5678")
        task = wait_task(client, f"{task_url}/state", {"failed", "cancelled"})
        assert task["status"] == "failed", task
        assert task["calls_used"] == 1
        assert len(fake_model.requests) == 1
        assert "任务执行中已变化" in task["error"]


def test_step_limit_marks_partial_result_without_fake_resume(tmp_path, fake_model):
    fake_model.first_tool_plan = [{"tool": "read_diff", "args": {"path": "app.py"}}]
    fake_model.step_actions = [
        {"action": "tool", "tool": "read_file", "args": {"path": "consumer.py"}, "reason": "继续看调用方"},
        {"action": "tool", "tool": "read_file", "args": {"path": "caller.py"}, "reason": "继续看另一个调用方"},
        {"action": "tool", "tool": "read_diff", "args": {"path": "app.py"}, "reason": "仍未完成"},
    ]
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        assert task["result"]["partial"] is True
        assert any("步数上限" in item for item in task["result"]["uncertainties"])
        state = client.get(f"{task_url}/state").json()
        assert state["partial"] is True
        assert state["resumable"] is False
        page = client.get(task_url)
        assert "部分完成" in page.text
        assert "恢复任务" not in page.text


def test_expired_owner_and_cancel_window_are_atomic(tmp_path):
    store = SQLiteReviewStore(tmp_path / "atomic.db")
    store.init()
    start = "2026-12-04T00:00:00+00:00"
    expired_at = "2026-12-04T00:20:00+00:00"
    store.create_ai_task({
        "id": "ait_atomic", "review_id": "rev_x", "status": "queued",
        "base_url": "http://example.test/v1", "model": "m", "key_ciphertext": "cipher",
        "key_last4": "1234", "config_version": 1, "config_fingerprint": "fp",
        "scope_json": "{}", "budget_calls": 2, "calls_used": 0,
        "max_attempts": 3, "attempts": 0, "cancel_requested": 0,
        "created_at": start, "updated_at": start,
    })
    assert store.claim_ai_task("ait_atomic", "owner-a", start, "2026-12-04T00:10:00+00:00") is True
    assert store.reserve_ai_call("ait_atomic", "owner-a", expired_at, "2026-12-04T00:30:00+00:00") is False
    assert store.renew_ai_lease("ait_atomic", "owner-a", expired_at, "2026-12-04T00:30:00+00:00") is False
    assert store.finish_ai_task("ait_atomic", "owner-a", "succeeded", {"old": True}, None, expired_at) is False
    assert store.recover_stale_ai_tasks(expired_at) == 1
    assert store.claim_ai_task("ait_atomic", "owner-b", expired_at, "2026-12-04T00:30:00+00:00") is True
    assert store.finish_ai_task("ait_atomic", "owner-a", "succeeded", {"old": True}, None, expired_at) is False
    assert store.reserve_ai_call("ait_atomic", "owner-b", expired_at, "2026-12-04T00:30:00+00:00") is True

    assert store.cancel_ai_task("ait_atomic", expired_at) == "cancelled"
    assert store.finish_ai_task("ait_atomic", "owner-b", "succeeded", {"new": True}, None, expired_at) is False
    task = store.get_ai_task("ait_atomic")
    assert task["status"] == "cancelled" and task["result"] is None


def test_store_owner_and_budget_guards(tmp_path):
    store = SQLiteReviewStore(tmp_path / "guards.db")
    store.init()
    now = "2026-12-04T00:00:00+00:00"
    task = store.create_ai_task({
        "id": "ait_guard", "review_id": "rev_x", "status": "queued",
        "base_url": "http://example.test/v1", "model": "m", "key_ciphertext": "cipher",
        "key_last4": "1234", "config_version": 1, "config_fingerprint": "fp",
        "scope_json": "{}", "budget_calls": 2, "calls_used": 0,
        "max_attempts": 3, "attempts": 0, "cancel_requested": 0,
        "created_at": now, "updated_at": now,
    })
    assert task["status"] == "queued"
    assert store.claim_ai_task("ait_guard", "owner-a", now, "2026-12-04T00:10:00+00:00") is True
    assert store.claim_ai_task("ait_guard", "owner-b", now, "2026-12-04T00:10:00+00:00") is False
    assert store.reserve_ai_call("ait_guard", "owner-b", now, "2026-12-04T00:10:00+00:00") is False
    assert store.reserve_ai_call("ait_guard", "owner-a", now, "2026-12-04T00:10:00+00:00") is True
    assert store.reserve_ai_call("ait_guard", "owner-a", now, "2026-12-04T00:10:00+00:00") is True
    assert store.reserve_ai_call("ait_guard", "owner-a", now, "2026-12-04T00:10:00+00:00") is False
    assert store.finish_ai_task("ait_guard", "owner-b", "succeeded", {}, None, now) is False
    assert store.finish_ai_task("ait_guard", "owner-a", "succeeded", {"ok": True}, None, now) is True
    assert store.get_ai_task("ait_guard")["calls_used"] == 2


def test_invalid_model_json_fails_instead_of_fabricating(tmp_path, fake_model):
    fake_model.mode = "bad"
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"failed", "succeeded"})
        assert task["status"] == "failed"
        assert "JSON" in task["error"]
        assert task["calls_used"] == 1
        assert task["result"] is None


def test_tool_failure_lets_model_choose_another_read_only_tool(tmp_path, fake_model):
    fake_model.first_tool_plan = [{"tool": "read_diff", "args": {"path": "missing.py"}}]
    fake_model.step_actions = [
        {"action": "tool", "tool": "read_file", "args": {"path": "consumer.py", "start": 1, "end": 5},
         "reason": "首个路径不存在，改为读取调用方"},
        {"action": "finish", "reason": "已看到旧调用"},
    ]
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        observations = task["result"]["tool_observations"]
        assert observations[0]["ok"] is False
        assert observations[1]["ok"] is True and observations[1]["tool"] == "read_file"
        assert [step["action"] for step in task["result"]["tool_steps"]] == ["tool", "finish"]
        assert task["calls_used"] == 4
        assert task["result"]["partial"] is False


def test_budget_exhaustion_marks_partial_result(tmp_path, fake_model):
    fake_model.first_tool_plan = [{"tool": "read_diff", "args": {"path": "app.py"}}]
    fake_model.step_actions = [
        {"action": "tool", "tool": "read_file", "args": {"path": "consumer.py"}, "reason": "再看调用方"},
        {"action": "tool", "tool": "read_file", "args": {"path": "caller.py"}, "reason": "再看另一个调用方"},
    ]
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        preview = client.post(f"{review_url}/ai/preview", follow_redirects=False)
        task_url = preview.headers["location"]
        task_id = task_url.rsplit("/", 1)[-1]
        with sqlite3.connect(tmp_path / "ai.db") as connection:
            connection.execute("UPDATE ai_tasks SET budget_calls=2 WHERE id=?", (task_id,))
        confirm = client.post(f"{task_url}/confirm", follow_redirects=False)
        assert confirm.status_code == 303
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        assert task["result"]["partial"] is True
        assert any("预算不足" in item for item in task["result"]["uncertainties"])
        assert task["result"]["tool_observations"]
        state = client.get(f"{task_url}/state").json()
        assert state["partial"] is True
        assert state["resumable"] is False
        page = client.get(task_url)
        assert "部分完成" in page.text
        assert "不能直接恢复" in page.text
        assert "可直接恢复" not in page.text
        assert "恢复任务" not in page.text
        followed = client.post(f"{review_url}/ai/preview", data={"source_task_id": task["id"]},
                               follow_redirects=False)
        assert followed.status_code == 303
        followed_url = followed.headers["location"]
        assert client.get(f"{followed_url}/state").json()["scope"]["continued_from"] == task["id"]
        assert "来源任务" in client.get(followed_url).text

