from __future__ import annotations

from change_guard.adapters.db import SQLiteReviewStore
from change_guard.adapters.git_cli import GitCLI
from change_guard.app.model_gate import model_review_payload
from change_guard.app.reviews import ReviewService
from change_guard.domain.errors import ValidationFailure

from conftest import make_repo

MODEL_TASK = {
    "id": "ait_test",
    "review_id": "rev_test",
    "status": "succeeded",
    "model": "fake-model",
    "base_url": "http://127.0.0.1:8052/v1",
    "config_version": 1,
    "calls_used": 2,
    "budget_calls": 5,
    "result": {
        "generated_at": "2026-12-08T00:00:00+00:00",
        "judgments": [{"finding_id": "signature-1", "priority": "high",
                       "reason": "先核对旧调用方。", "evidence": ["app.py:1"]}],
        "explanations": [{"path": "app.py", "line": 1, "why": "参数缺失。", "confidence": "high"}],
        "suggestions": [{"title": "补兼容验证", "detail": "覆盖省略参数。", "checklist": ["调用一次"]}],
        "tool_steps": [],
        "tool_observations": [],
        "feedback": [],
        "revised_checklist": ["运行导入 smoke"],
        "uncertainties": ["没有运行目标测试。"],
        "partial": False,
    },
}


def test_review_detects_signature_and_missing_tests(tmp_path):
    repo, base, head = make_repo(tmp_path)
    store = SQLiteReviewStore(tmp_path / "reviews.db")
    store.init()
    review = ReviewService(GitCLI(), store).create(str(repo), base, head, "取消签名变化")
    assert review.risk == "high"
    assert review.summary["files"] == 2
    titles = [finding.title for finding in review.findings]
    assert any("公开签名变化" in title for title in titles)
    assert any("未伴随测试" in title for title in titles)
    assert any(item.path == "caller.py" for item in review.impacts)
    assert all(item.path != "consumer.py" for item in review.impacts)
    saved = store.get(review.id)
    assert saved and saved["title"] == "取消签名变化"


def test_review_rejects_same_commit_and_non_git(tmp_path):
    repo, base, _head = make_repo(tmp_path)
    store = SQLiteReviewStore(tmp_path / "reviews.db")
    store.init()
    service = ReviewService(GitCLI(), store)
    try:
        service.create(str(repo), base, base, "same")
    except ValidationFailure as exc:
        assert "同一个提交" in str(exc)
    else:
        raise AssertionError("same commit must be rejected")
    plain = tmp_path / "plain"
    plain.mkdir()
    try:
        service.create(str(plain), "HEAD", "HEAD~1", "plain")
    except ValidationFailure as exc:
        assert "Git" in str(exc) or "仓库" in str(exc)
    else:
        raise AssertionError("non-git directory must be rejected")


def test_export_lists_findings_impact_and_checklist(tmp_path):
    repo, base, head = make_repo(tmp_path)
    store = SQLiteReviewStore(tmp_path / "reviews.db")
    store.init()
    service = ReviewService(GitCLI(), store)
    review = service.create(str(repo), base, head, "导出")
    body = service.export_markdown(store.get(review.id), "本机用户", "代码复核者",
                                   model_review_payload(MODEL_TASK))
    assert "正式结论（模型复核）" in body
    assert "先核对旧调用方" in body
    assert "公开签名变化" in body
    assert "影响链" in body
    assert "验证清单" in body
    assert "不执行目标代码" in body
