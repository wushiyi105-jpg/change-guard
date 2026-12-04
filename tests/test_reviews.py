from __future__ import annotations

from change_guard.adapters.db import SQLiteReviewStore
from change_guard.adapters.git_cli import GitCLI
from change_guard.app.reviews import ReviewService
from change_guard.domain.errors import ValidationFailure

from conftest import make_repo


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
    assert any(item.path == "consumer.py" for item in review.impacts)
    assert any("consumer.py" in item["text"] for item in review.findings[-1].evidence) or review.impacts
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
    body = service.export_markdown(store.get(review.id))
    assert "公开签名变化" in body
    assert "影响链" in body
    assert "验证清单" in body
    assert "不执行目标代码" in body
