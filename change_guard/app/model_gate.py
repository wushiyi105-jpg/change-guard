"""Formal-report gate derived from completed model-review tasks."""

from __future__ import annotations


def _result(task: dict | None) -> dict:
    if not task:
        return {}
    return task.get("result") or {}


def is_complete(task: dict | None) -> bool:
    return bool(
        task
        and task.get("status") == "succeeded"
        and _result(task)
        and not _result(task).get("partial")
    )


def model_review_payload(task: dict) -> dict:
    """Only expose the validated, user-facing result; never key material."""
    result = _result(task)
    if task.get("status") != "succeeded" or not result:
        raise ValueError("正式报告需要一次已成功的模型复核任务")
    return {
        "task_id": task["id"],
        "review_id": task["review_id"],
        "status": "succeeded",
        "model": task["model"],
        "base_url": task.get("base_url", ""),
        "config_version": task.get("config_version"),
        "generated_at": result.get("generated_at", ""),
        "calls_used": task.get("calls_used", 0),
        "budget_calls": task.get("budget_calls", 0),
        "judgments": result.get("judgments", []),
        "explanations": result.get("explanations", []),
        "suggestions": result.get("suggestions", []),
        "tool_steps": result.get("tool_steps", []),
        "tool_observations": result.get("tool_observations", []),
        "feedback": result.get("feedback", []),
        "revised_checklist": result.get("revised_checklist", []),
        "uncertainties": result.get("uncertainties", []),
        "partial": False,
    }


def build_gate(tasks: list[dict], model_configured: bool, complete: dict | None = None) -> dict:
    complete = complete or next((task for task in tasks if is_complete(task)), None)
    latest = tasks[0] if tasks else None
    if complete:
        result = _result(complete)
        return {
            "state": "complete",
            "label": "模型复核完成",
            "report_ready": True,
            "complete": complete,
            "latest": latest,
            "message": (
                f"模型任务 {complete['id']} 已成功校验（{complete['model']}，"
                f"配置 v{complete['config_version']}，{result.get('generated_at', '')}）。"
                "正式报告已解锁。"
            ),
        }
    if latest and latest.get("status") in {"awaiting_confirmation", "queued", "running"}:
        state, label = "pending", "模型复核未完成"
        message = "模型复核仍在等待确认、排队或运行；正式报告锁定，规则事实只作确定性底稿。"
    elif latest and latest.get("status") == "succeeded":
        state, label = "partial", "模型复核部分完成"
        message = "最近一次模型复核只完成了一部分；正式报告锁定，请重新预览并完成一次完整复核。"
    elif latest:
        state, label = "failed", "模型复核失败"
        message = f"最近一次模型复核是 {latest.get('status')}；正式报告锁定，可恢复或重新预览。"
        if latest.get("error"):
            message += f" 原因：{latest['error']}"
    elif model_configured:
        state, label = "ready_to_start", "等待模型复核"
        message = "模型连接已配置，但还没有成功的复核任务；正式报告锁定。"
    else:
        state, label = "unavailable", "模型不可用"
        message = "尚未配置模型连接，核心报告任务不可用；规则事实仅供浏览，不能当作已完成评审。"
    return {
        "state": state,
        "label": label,
        "report_ready": False,
        "complete": None,
        "latest": latest,
        "message": message,
    }
