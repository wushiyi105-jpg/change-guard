from __future__ import annotations

import time

from fastapi.testclient import TestClient

from change_guard.adapters.db import SQLiteReviewStore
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
    response = client.post("/settings", data={"base_url": base_url, "model": model, "api_key": key})
    assert response.status_code == 200
    assert "配置已保存" in response.text


def preview_and_confirm(client: TestClient, review_url: str) -> str:
    preview = client.post(f"{review_url}/ai/preview", follow_redirects=False)
    assert preview.status_code == 303, preview.text
    task_url = preview.headers["location"]
    confirm = client.post(f"{task_url}/confirm", follow_redirects=False)
    assert confirm.status_code == 303, confirm.text
    return task_url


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


def test_ai_task_uses_two_calls_and_read_only_tool(tmp_path, fake_model):
    app = create_app(db_path=str(tmp_path / "ai.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        save_config(client, fake_model.base_url)
        review_url = setup_review(client, tmp_path)
        task_url = preview_and_confirm(client, review_url)
        task = wait_task(client, f"{task_url}/state", {"succeeded", "failed"})
        assert task["status"] == "succeeded", task
        assert task["calls_used"] == 2
        assert task["result"]["judgments"]
        assert task["result"]["explanations"]
        assert task["result"]["suggestions"]
        assert task["result"]["tool_observations"][0]["ok"] is True
        assert "diff" in task["result"]["tool_observations"][0]["text"]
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
        assert task["calls_used"] == 2
        assert any("预算不足" in item for item in task["result"]["uncertainties"])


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
