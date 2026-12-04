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

        exported = page.request.get(page.url + "/export")
        assert exported.status == 200
        body = exported.text()
        assert "验证清单" in body
        (ARTIFACTS / "review-export.md").write_text(body, encoding="utf-8")
        flow["export_bytes"] = len(body.encode("utf-8"))
        browser.close()

    (OUT / "ui-flow.json").write_text(json.dumps(flow, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(flow, ensure_ascii=False))


if __name__ == "__main__":
    main()
