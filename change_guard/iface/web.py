"""FastAPI workbench for diff, impact chain and findings."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from change_guard.adapters.crypto import SecretBox
from change_guard.adapters.db import SQLiteReviewStore
from change_guard.adapters.git_cli import GitCLI
from change_guard.app.ai_review import AIReviewService, config_summary, now_iso
from change_guard.app.model_gate import build_gate, model_review_payload
from change_guard.app.reviews import ReviewService
from change_guard.domain.errors import DomainError, NotFound
from change_guard.paths import DATA_ROOT, STATIC_DIR, TEMPLATES_DIR


def create_app(db_path: str | None = None, git: Any = None, secret_path: str | None = None,
               model: Any = None) -> FastAPI:
    app = FastAPI(title="Change Guard", version="0.3.1")
    store = SQLiteReviewStore(db_path or os.environ.get(
        "CHANGE_GUARD_DB", str(DATA_ROOT / "change-guard.db")))
    store.init()
    store.recover_stale_ai_tasks(now_iso())
    service = ReviewService(git or GitCLI(), store)
    secrets = SecretBox(secret_path or os.environ.get(
        "CHANGE_GUARD_SECRET", str(DATA_ROOT / "secret.key")))
    ai_service = AIReviewService(store, git or GitCLI(), secrets, model)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.state.store = store
    app.state.service = service
    app.state.ai_service = ai_service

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
        return render(request, "new_review.html", {
            "nav": "new", "default_base_ref": store.get_preferences()["default_base_ref"],
        })

    def settings_context() -> dict:
        return {"config": config_summary(store.get_ai_config(with_secret=True))}

    def review_context(review: dict, ai_error: str = "") -> dict:
        tasks = store.list_ai_tasks(review["id"], 50)
        config = config_summary(store.get_ai_config(with_secret=True))
        return {
            "review": review, "nav": "reviews", "ai_error": ai_error,
            "ai_tasks": tasks[:6], "ai_config": config,
            "prefs": store.get_preferences(),
            "model_gate": build_gate(
                tasks, bool(config.get("configured")),
                store.latest_complete_ai_task(review["id"]),
            ),
        }

    @app.get("/profile", response_class=HTMLResponse)
    def profile_page(request: Request) -> HTMLResponse:
        return render(request, "profile.html", {
            "nav": "profile", "prefs": store.get_preferences(),
            "saved": request.query_params.get("saved") == "1",
        })

    @app.post("/profile", response_class=HTMLResponse)
    def profile_save(request: Request, display_name: str = Form(""),
                     role: str = Form("")) -> HTMLResponse:
        store.save_preferences({"display_name": display_name, "role": role}, now_iso())
        return RedirectResponse("/profile?saved=1", status_code=303)

    @app.get("/general", response_class=HTMLResponse)
    def general_page(request: Request) -> HTMLResponse:
        return render(request, "general.html", {
            "nav": "general", "prefs": store.get_preferences(),
            "saved": request.query_params.get("saved") == "1",
        })

    @app.post("/general", response_class=HTMLResponse)
    def general_save(request: Request, export_format: str = Form("markdown"),
                     default_base_ref: str = Form("HEAD~1")) -> HTMLResponse:
        store.save_preferences({
            "export_format": export_format if export_format in {"markdown", "json"} else "markdown",
            "default_base_ref": default_base_ref,
        }, now_iso())
        return RedirectResponse("/general?saved=1", status_code=303)

    @app.get("/ai", response_class=HTMLResponse)
    def ai_settings_page(request: Request) -> HTMLResponse:
        return render(request, "settings.html", {
            "nav": "ai", **settings_context(),
            "saved": request.query_params.get("saved"),
        })

    @app.post("/ai", response_class=HTMLResponse)
    def ai_settings_save(request: Request, base_url: str = Form(""), model: str = Form(""),
                         api_key: str = Form("")) -> HTMLResponse:
        try:
            ai_service.save_config(base_url, model, api_key)
        except DomainError as exc:
            return render(request, "settings.html", {
                "nav": "ai", **settings_context(), "error": str(exc),
                "base_url": base_url, "model": model,
            }, 422)
        return RedirectResponse("/ai?saved=config", status_code=303)

    @app.post("/ai/delete-key", response_class=HTMLResponse)
    def ai_settings_delete_key(request: Request) -> Response:
        try:
            ai_service.delete_key()
        except DomainError as exc:
            return render(request, "settings.html", {
                "nav": "ai", **settings_context(), "error": str(exc),
            }, 422)
        return RedirectResponse("/ai?saved=deleted", status_code=303)

    @app.post("/ai/test", response_class=HTMLResponse)
    def ai_settings_test(request: Request) -> HTMLResponse:
        try:
            test_result = ai_service.test_connection()
        except DomainError as exc:
            return render(request, "settings.html", {
                "nav": "ai", **settings_context(), "test_error": str(exc),
            }, 502)
        return render(request, "settings.html", {
            "nav": "ai", **settings_context(), "test_result": test_result,
        })

    @app.get("/settings")
    def legacy_settings() -> Response:
        return RedirectResponse("/ai", status_code=307)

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
        return render(request, "review_detail.html", review_context(review))

    @app.post("/reviews/{review_id}/check/{index}")
    def review_check(review_id: str, index: int, done: str = Form("")) -> Response:
        try:
            store.set_check(review_id, index, done == "1")
        except NotFound:
            return Response("评审不存在", status_code=404)
        return RedirectResponse(f"/reviews/{review_id}#checklist", status_code=303)

    @app.get("/reviews/{review_id}/export")
    def review_export(request: Request, review_id: str) -> Response:
        review = store.get(review_id)
        if not review:
            return Response("评审不存在", status_code=404)
        model_task = store.latest_complete_ai_task(review_id)
        if not model_task:
            context = review_context(review)
            context["ai_error"] = ""
            return render(request, "review_detail.html", context, 409)
        prefs = store.get_preferences()
        requested = request.query_params.get("format", "")
        export_format = requested if requested in {"markdown", "json"} else prefs["export_format"]
        display_name = prefs["display_name"]
        role = prefs["role"]
        model_review = model_review_payload(model_task)
        if export_format == "json":
            body = ReviewService.export_json(review, display_name, role, model_review)
            media_type = "application/json"
            filename = f"{review_id}.json"
        else:
            body = ReviewService.export_markdown(review, display_name, role, model_review)
            media_type = "text/markdown"
            filename = f"{review_id}.md"
        return Response(body, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    def task_context(review_id: str, task_id: str, error_message: str = "") -> dict | None:
        task = store.get_ai_task(task_id)
        if not task or task["review_id"] != review_id:
            return None
        review = store.get(review_id)
        if not review:
            return None
        return {
            "review": review, "task": task, "nav": "reviews", "ai_error": error_message,
            "config_changed": ai_service.config_changed(task) if task["status"] == "awaiting_confirmation" else False,
        }

    @app.post("/reviews/{review_id}/ai/preview")
    def ai_preview(request: Request, review_id: str, source_task_id: str = Form("")) -> Response:
        try:
            task = ai_service.preview(review_id, source_task_id or None)
        except DomainError as exc:
            review = store.get(review_id)
            if not review:
                return error(request, "这份评审不存在。", 404, "找不到评审")
            return render(request, "review_detail.html", review_context(review, str(exc)), 422)
        return RedirectResponse(f"/reviews/{review_id}/ai/tasks/{task['id']}", status_code=303)

    @app.get("/reviews/{review_id}/ai/tasks/{task_id}", response_class=HTMLResponse)
    def ai_task_page(request: Request, review_id: str, task_id: str) -> HTMLResponse:
        context = task_context(review_id, task_id)
        if context is None:
            return error(request, "这个 AI 任务不存在。", 404, "找不到任务")
        return render(request, "ai_task.html", context)

    @app.post("/reviews/{review_id}/ai/tasks/{task_id}/confirm")
    def ai_task_confirm(request: Request, review_id: str, task_id: str) -> Response:
        try:
            ai_service.confirm(review_id, task_id)
        except DomainError as exc:
            context = task_context(review_id, task_id, str(exc))
            if context is None:
                return error(request, "这个 AI 任务不存在。", 404, "找不到任务")
            return render(request, "ai_task.html", context, 409)
        return RedirectResponse(f"/reviews/{review_id}/ai/tasks/{task_id}", status_code=303)

    @app.post("/reviews/{review_id}/ai/tasks/{task_id}/cancel")
    def ai_task_cancel(request: Request, review_id: str, task_id: str) -> Response:
        try:
            ai_service.cancel(review_id, task_id)
        except DomainError as exc:
            context = task_context(review_id, task_id, str(exc))
            if context is None:
                return error(request, "这个 AI 任务不存在。", 404, "找不到任务")
            return render(request, "ai_task.html", context, 409)
        return RedirectResponse(f"/reviews/{review_id}/ai/tasks/{task_id}", status_code=303)

    @app.post("/reviews/{review_id}/ai/tasks/{task_id}/resume")
    def ai_task_resume(request: Request, review_id: str, task_id: str) -> Response:
        try:
            ai_service.resume(review_id, task_id)
        except DomainError as exc:
            context = task_context(review_id, task_id, str(exc))
            if context is None:
                return error(request, "这个 AI 任务不存在。", 404, "找不到任务")
            return render(request, "ai_task.html", context, 409)
        return RedirectResponse(f"/reviews/{review_id}/ai/tasks/{task_id}", status_code=303)

    @app.get("/reviews/{review_id}/ai/tasks/{task_id}/state")
    def ai_task_state(review_id: str, task_id: str) -> Response:
        task = store.get_ai_task(task_id)
        if not task or task["review_id"] != review_id:
            return JSONResponse({"error": "任务不存在"}, status_code=404)
        payload = dict(task)
        payload["partial"] = bool(task.get("result") and task["result"].get("partial"))
        payload["resumable"] = (
            task["status"] in {"failed", "cancelled", "interrupted"}
            and int(task["attempts"]) < int(task["max_attempts"])
            and int(task["calls_used"]) < int(task["budget_calls"])
            and not ai_service.config_changed(task)
        )
        return JSONResponse(payload)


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
