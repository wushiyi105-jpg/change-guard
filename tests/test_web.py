from __future__ import annotations

from fastapi.testclient import TestClient

from change_guard.iface.web import create_app
from conftest import make_repo


def test_web_create_detail_check_and_export(tmp_path):
    repo, base, head = make_repo(tmp_path)
    app = create_app(db_path=str(tmp_path / "web.db"))
    with TestClient(app) as client:
        landing = client.get("/")
        assert landing.status_code == 200
        assert "别只看改了什么" in landing.text
        created = client.post("/reviews", data={
            "repo_path": str(repo), "base_ref": base, "head_ref": head, "title": "Web 检查",
        }, follow_redirects=False)
        assert created.status_code == 303
        location = created.headers["location"]
        detail = client.get(location)
        assert detail.status_code == 200
        assert "公开签名变化" in detail.text
        assert "consumer.py" in detail.text
        review = app.state.store.list()[0]
        assert review["checklist"]
        checked = client.post(f"/reviews/{review['id']}/check/0", data={"done": "1"}, follow_redirects=True)
        assert checked.status_code == 200
        assert app.state.store.get(review["id"])["checklist"][0]["done"] is True
        exported = client.get(f"/reviews/{review['id']}/export")
        assert exported.status_code == 200
        assert "验证清单" in exported.text


def test_web_invalid_repo_returns_form_error(tmp_path):
    app = create_app(db_path=str(tmp_path / "web.db"))
    with TestClient(app) as client:
        response = client.post("/reviews", data={
            "repo_path": str(tmp_path / "missing"), "base_ref": "HEAD~1", "head_ref": "HEAD", "title": "",
        })
        assert response.status_code == 422
        assert "目录不存在" in response.text
