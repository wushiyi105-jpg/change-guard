from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
OUT = ARTIFACTS / "ui"


def main() -> None:
    base_url = os.environ.get("CHANGE_GUARD_BASE_URL", "http://127.0.0.1:8051").rstrip("/")
    model_url = os.environ.get("FAKE_MODEL_BASE_URL", "http://127.0.0.1:8052/v1").rstrip("/")
    model_root = model_url[:-3] if model_url.endswith("/v1") else model_url
    control_url = model_root + "/control"
    fixture = json.loads((ARTIFACTS / "demo.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    flow: dict = {"screenshots": []}

    def shot(page, name: str) -> None:
        page.screenshot(path=str(OUT / name), full_page=True)
        flow["screenshots"].append(name)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 1100})
        page.goto(base_url + "/")
        assert "别只看改了什么" in page.inner_text("body")
        shot(page, "landing-desktop.png")

        page.set_viewport_size({"width": 360, "height": 900})
        page.reload()
        shot(page, "landing-360.png")

        page.set_viewport_size({"width": 1280, "height": 1100})
        page.goto(base_url + "/reviews/new")
        page.fill("#repo_path", fixture["repo"])
        page.fill("#base_ref", fixture["base"])
        page.fill("#head_ref", fixture["head"])
        page.fill("#title", "订单取消参数调整")
        page.set_viewport_size({"width": 360, "height": 900})
        shot(page, "new-review-360.png")
        page.set_viewport_size({"width": 1280, "height": 1100})
        page.click("button[type=submit]")
        page.wait_for_url("**/reviews/rev_*")
        page.wait_for_load_state("networkidle")
        assert "公开签名变化" in page.inner_text("body")
        assert "02 / IMPACT" in page.inner_text("body")
        flow["review_url"] = page.url
        shot(page, "detail-1280.png")

        page.set_viewport_size({"width": 768, "height": 1000})
        page.reload()
        shot(page, "detail-768.png")
        page.set_viewport_size({"width": 390, "height": 900})
        page.reload()
        shot(page, "detail-390.png")
        page.set_viewport_size({"width": 360, "height": 900})
        page.reload()
        shot(page, "detail-360.png")

        locked = page.request.get(flow["review_url"] + "/export")
        assert locked.status == 409
        assert "正式报告锁定" in locked.text()
        flow["locked_export_status"] = locked.status

        page.set_viewport_size({"width": 1280, "height": 1100})
        page.goto(base_url + "/ai")
        page.fill("#base_url", model_url)
        page.fill("#model", "fake-model")
        page.fill("#api_key", "sk-ci-fake-1234")
        page.click("button[type=submit]")
        assert "配置已保存" in page.inner_text("body")
        shot(page, "ai-settings-1280.png")

        page.goto(base_url + "/profile")
        page.fill("#display_name", "CI 复核员")
        page.click("button[type=submit]")
        assert "已保存" in page.inner_text("body")
        shot(page, "profile-1280.png")
        page.goto(base_url + "/general")
        page.select_option("#export_format", "markdown")
        page.click("button[type=submit]")
        assert "已保存" in page.inner_text("body")
        shot(page, "general-1280.png")

        assert page.request.post(control_url + "?mode=empty").status == 200
        page.goto(flow["review_url"])
        page.click("form[action$='/ai/preview'] button")
        page.wait_for_url("**/ai/tasks/ait_*")
        page.wait_for_load_state("networkidle")
        flow["invalid_task_url"] = page.url
        page.click("form[action$='/confirm'] button")
        page.wait_for_load_state("networkidle")
        for _ in range(40):
            invalid_state = page.request.get(flow["invalid_task_url"] + "/state").json()
            if invalid_state["status"] in {"failed", "succeeded"}:
                break
            page.wait_for_timeout(500)
        else:
            raise AssertionError("invalid-output task did not finish")
        assert invalid_state["status"] == "failed", invalid_state
        assert "实质内容" in invalid_state["error"]
        assert invalid_state["result"] is None
        flow["invalid_ai_status"] = invalid_state["status"]
        flow["invalid_ai_error"] = invalid_state["error"]
        flow["invalid_ai_calls_used"] = invalid_state["calls_used"]
        page.reload()
        page.wait_for_load_state("networkidle")
        assert "任务错误：" in page.inner_text("body")
        assert "实质内容" in page.inner_text("body")
        shot(page, "ai-invalid-empty-1280.png")

        page.goto(flow["review_url"])
        page.wait_for_load_state("networkidle")
        assert "正式报告锁定" in page.inner_text("body")
        assert "模型复核失败" in page.inner_text("body")
        assert "实质内容" in page.inner_text("body")
        shot(page, "detail-invalid-empty-1280.png")
        blocked_empty = page.request.get(flow["review_url"] + "/export")
        assert blocked_empty.status == 409
        flow["invalid_export_status"] = blocked_empty.status

        assert page.request.post(control_url + "?mode=ok").status == 200
        page.goto(flow["review_url"])
        page.click("form[action$='/ai/preview'] button")
        page.wait_for_url("**/ai/tasks/ait_*")
        page.wait_for_load_state("networkidle")
        assert "待确认" in page.inner_text("body")
        assert "不会执行目标代码" in page.inner_text("body")
        flow["ai_task_url"] = page.url
        shot(page, "ai-awaiting-1280.png")
        page.set_viewport_size({"width": 360, "height": 900})
        page.reload()
        shot(page, "ai-awaiting-360.png")

        page.set_viewport_size({"width": 1280, "height": 1100})
        page.reload()
        page.click("form[action$='/confirm'] button")
        page.wait_for_load_state("networkidle")
        for _ in range(40):
            body = page.inner_text("body")
            if "已完成" in body:
                break
            page.wait_for_timeout(500)
            page.reload()
            page.wait_for_load_state("networkidle")
        else:
            raise AssertionError("AI task did not finish")
        assert "工具计划与观察" in body
        assert "工具决策轨迹" in body
        assert "判断" in body
        state = page.request.get(flow["ai_task_url"] + "/state").json()
        flow["ai_calls_used"] = state["calls_used"]
        flow["ai_status"] = state["status"]
        flow["ai_judgments"] = len(state["result"]["judgments"])
        flow["ai_tool_observations"] = len(state["result"]["tool_observations"])
        flow["ai_tool_steps"] = len(state["result"]["tool_steps"])
        flow["ai_partial"] = state["result"]["partial"]
        shot(page, "ai-result-1280.png")
        page.set_viewport_size({"width": 768, "height": 1000})
        page.reload()
        shot(page, "ai-result-768.png")
        page.set_viewport_size({"width": 390, "height": 900})
        page.reload()
        shot(page, "ai-result-390.png")
        page.set_viewport_size({"width": 360, "height": 900})
        page.reload()
        shot(page, "ai-result-360.png")

        page.set_viewport_size({"width": 1280, "height": 1100})
        page.goto(flow["review_url"])
        page.wait_for_load_state("networkidle")
        assert "正式报告已解锁" in page.inner_text("body")
        flow["model_gate"] = "complete"
        shot(page, "detail-model-ready-1280.png")

        exported = page.request.get(flow["review_url"] + "/export")
        assert exported.status == 200
        body = exported.text()
        assert "正式结论（模型复核）" in body
        assert "验证清单" in body
        (ARTIFACTS / "review-export.md").write_text(body, encoding="utf-8")
        flow["export_bytes"] = len(body.encode("utf-8"))
        browser.close()

    (OUT / "ui-flow.json").write_text(json.dumps(flow, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(flow, ensure_ascii=False))


if __name__ == "__main__":
    main()
