"""FastAPI workbench for diff, impact chain and findings."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from change_guard.adapters.db import SQLiteReviewStore
from change_guard.adapters.git_cli import GitCLI
from change_guard.app.reviews import ReviewService
from change_guard.domain.errors import DomainError, NotFound

ROOT = Path(__file__).resolve().parents[2]


def create_app(db_path: str | None = None, git: Any = None) -> FastAPI:
    app = FastAPI(title="Change Guard", version="0.1.0")
    store = SQLiteReviewStore(db_path or os.environ.get("CHANGE_GUARD_DB", str(ROOT / "data" / "change-guard.db")))
    store.init()
    service = ReviewService(git or GitCLI(), store)
    templates = Jinja2Templates(directory=str(ROOT / "templates"))
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
    app.state.store = store
    app.state.service = service

    def render(request: Request, name: str, context: dict, status_code: int = 200) -> HTMLResponse:
        return templates.TemplateResponse(request, name, {"nav": "", **context}, status_code=status_code)

    def error(request: Request, message: str, status_code: int, title: str) -> HTMLResponse:
        return render(request, "error.html", {"message": message, "title": title}, status_code)

    @app.get("/", response_class=HTMLResponse)
    def landing(request: Request) -> HTMLResponse:
        reviews = store.list()
        return render(request, "landing.html", {
            "stats": store.stats(), "reviews": reviews[:4], "nav": "home",
        })

    @app.get("/reviews", response_class=HTMLResponse)
    def review_list(request: Request) -> HTMLResponse:
        return render(request, "reviews.html", {"reviews": store.list(), "nav": "reviews"})

    @app.get("/reviews/new", response_class=HTMLResponse)
    def review_new(request: Request) -> HTMLResponse:
        return render(request, "new_review.html", {"nav": "new"})

    @app.post("/reviews")
    def review_create(request: Request, repo_path: str = Form(""), base_ref: str = Form("HEAD~1"),
                      head_ref: str = Form("HEAD"), title: str = Form("")) -> Response:
        try:
            review = service.create(repo_path.strip(), base_ref.strip(), head_ref.strip(), title)
        except DomainError as exc:
            return render(request, "new_review.html", {
                "nav": "new", "error": str(exc), "repo_path": repo_path,
                "base_ref": base_ref, "head_ref": head_ref, "title": title,
            }, 422)
        return RedirectResponse(f"/reviews/{review.id}", status_code=303)

    @app.get("/reviews/{review_id}", response_class=HTMLResponse)
    def review_detail(request: Request, review_id: str) -> HTMLResponse:
        review = store.get(review_id)
        if not review:
            return error(request, "这份评审不存在。", 404, "找不到评审")
        return render(request, "review_detail.html", {"review": review, "nav": "reviews"})

    @app.post("/reviews/{review_id}/check/{index}")
    def review_check(review_id: str, index: int, done: str = Form("")) -> Response:
        try:
            store.set_check(review_id, index, done == "1")
        except NotFound:
            return Response("评审不存在", status_code=404)
        return RedirectResponse(f"/reviews/{review_id}#checklist", status_code=303)

    @app.get("/reviews/{review_id}/export")
    def review_export(review_id: str) -> Response:
        review = store.get(review_id)
        if not review:
            return Response("评审不存在", status_code=404)
        body = ReviewService.export_markdown(review)
        return Response(body, media_type="text/markdown",
                        headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'})

    @app.get("/help", response_class=HTMLResponse)
    def help_page(request: Request) -> HTMLResponse:
        return render(request, "help.html", {"nav": "help"})

    @app.exception_handler(404)
    def not_found(request: Request, _exc: Exception) -> HTMLResponse:
        return error(request, "这个地址没有对应页面。", 404, "页面不存在")

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("CHANGE_GUARD_PORT", "8051")))


if __name__ == "__main__":
    main()
