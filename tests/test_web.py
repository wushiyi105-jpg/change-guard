from __future__ import annotations

import json

from fastapi.testclient import TestClient

from change_guard.iface.web import create_app
from change_guard.paths import MIGRATIONS_DIR, STATIC_DIR, TEMPLATES_DIR
from conftest import make_repo


def test_ui_and_migration_assets_are_packaged():
    assert (TEMPLATES_DIR / "landing.html").is_file()
    assert (STATIC_DIR / "app.css").is_file()
    assert (MIGRATIONS_DIR / "env.py").is_file()
    assert (MIGRATIONS_DIR / "versions" / "0003_checkpoint.py").is_file()


def test_profile_and_general_settings_survive_restart(tmp_path):
    db = tmp_path / "web.db"
    app = create_app(db_path=str(db))
    with TestClient(app) as client:
        response = client.post("/profile", data={"display_name": "罗总", "role": "发布复核"},
                               follow_redirects=False)
        assert response.status_code == 303
        response = client.post("/general", data={"export_format": "json", "default_base_ref": "main"},
                               follow_redirects=False)
        assert response.status_code == 303
    restarted = create_app(db_path=str(db))
    with TestClient(restarted) as client:
        profile = client.get("/profile")
        assert "罗总" in profile.text
        general = client.get("/general")
        assert 'value="json" selected' in general.text
        assert "main" in general.text
        new_page = client.get("/reviews/new")
        assert 'value="main"' in new_page.text


def test_saving_ai_config_makes_no_http_request_until_explicit_test(tmp_path, fake_model):
    app = create_app(db_path=str(tmp_path / "web.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        saved = client.post("/ai", data={
            "base_url": fake_model.base_url, "model": "fake-1", "api_key": "sk-web-1234",
        }, follow_redirects=True)
        assert saved.status_code == 200
        assert "配置已保存" in saved.text
        assert fake_model.requests == []
        tested = client.post("/ai/test")
        assert tested.status_code == 200
        assert "连接成功" in tested.text
        assert len(fake_model.requests) == 1


def test_delete_key_blocks_preview_until_key_is_restored(tmp_path):
    app = create_app(db_path=str(tmp_path / "web.db"), secret_path=str(tmp_path / "secret.key"))
    with TestClient(app) as client:
        client.post("/ai", data={
            "base_url": "https://api.example.com/v1", "model": "m", "api_key": "sk-delete-1234",
        })
        deleted = client.post("/ai/delete-key", follow_redirects=True)
        assert deleted.status_code == 200
        assert "Key 已删除" in deleted.text
        config = app.state.store.get_ai_config(with_secret=True)
        assert config["key_ciphertext"] == ""


def test_default_export_honours_format_and_report_signature(tmp_path):
    db = tmp_path / "web.db"
    repo, base, head = make_repo(tmp_path)
    app = create_app(db_path=str(db))
    with TestClient(app) as client:
        created = client.post("/reviews", data={
            "repo_path": str(repo), "base_ref": base, "head_ref": head, "title": "导出设置",
        }, follow_redirects=False)
        assert created.status_code == 303
        review_id = created.headers["location"].rsplit("/", 1)[-1]
        client.post("/profile", data={"display_name": "罗总", "role": "发布复核"})
        client.post("/general", data={"export_format": "json", "default_base_ref": "main"})

    restarted = create_app(db_path=str(db))
    with TestClient(restarted) as client:
        exported = client.get(f"/reviews/{review_id}/export")
        assert exported.status_code == 200
        assert exported.headers["content-type"].startswith("application/json")
        assert exported.headers["content-disposition"].endswith(f'{review_id}.json"')
        payload = json.loads(exported.text)
        assert payload["review"]["id"] == review_id
        assert payload["signature"]["report_display_name"] == "罗总"
        assert payload["signature"]["project_author"]["name"] == "小米"

        markdown = client.get(f"/reviews/{review_id}/export?format=markdown")
        assert markdown.status_code == 200
        assert markdown.headers["content-type"].startswith("text/markdown")
        assert markdown.headers["content-disposition"].endswith(f'{review_id}.md"')
        assert "报告署名：罗总（发布复核）" in markdown.text
        assert "项目作者：小米 · @wushiyi105-jpg · 17612850106" in markdown.text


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
