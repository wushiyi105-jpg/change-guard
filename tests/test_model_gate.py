"""Tests for the mandatory formal-report model gate."""

from __future__ import annotations

import pytest

from change_guard.app.model_gate import build_gate, is_complete, model_review_payload


def _task(status: str, *, partial: bool = False, error: str | None = None) -> dict:
    return {
        "id": "ait_test",
        "review_id": "rev_test",
        "status": status,
        "model": "fake-model",
        "base_url": "http://127.0.0.1:8052/v1",
        "config_version": 1,
        "calls_used": 2,
        "budget_calls": 5,
        "error": error,
        "result": {
            "generated_at": "2026-12-08T00:00:00+00:00",
            "judgments": [{"finding_id": "signature-1", "priority": "high", "reason": "先核对调用方"}],
            "explanations": [],
            "suggestions": [],
            "tool_steps": [],
            "tool_observations": [],
            "feedback": [],
            "revised_checklist": [],
            "uncertainties": [],
            "partial": partial,
        } if status == "succeeded" else None,
    }


def test_gate_is_locked_without_config_or_task():
    gate = build_gate([], False)
    assert gate["state"] == "unavailable"
    assert gate["report_ready"] is False
    assert "不可用" in gate["message"]


def test_gate_is_locked_while_pending_and_failed():
    ready = build_gate([], True)
    assert ready["state"] == "ready_to_start"
    assert ready["report_ready"] is False
    running = build_gate([_task("running")], True)
    assert running["state"] == "pending"
    failed = build_gate([_task("failed", error="HTTP 500")], True)
    assert failed["state"] == "failed"
    assert "HTTP 500" in failed["message"]


def test_gate_requires_non_partial_success():
    partial = _task("succeeded", partial=True)
    assert is_complete(partial) is False
    gate = build_gate([partial], True)
    assert gate["report_ready"] is False
    assert gate["state"] == "partial"
    complete = _task("succeeded")
    assert is_complete(complete) is True
    gate = build_gate([partial, complete], True)
    assert gate["report_ready"] is True
    assert gate["state"] == "complete"


def test_gate_rejects_success_without_substantive_model_content():
    empty = _task("succeeded")
    empty["result"]["judgments"] = []
    empty["result"]["suggestions"] = [
        {},
        {"title": "   ", "detail": "", "checklist": ["不能只靠清单解锁"]},
    ]
    assert is_complete(empty) is False
    gate = build_gate([empty], True)
    assert gate["report_ready"] is False
    assert gate["state"] == "invalid"
    assert "没有给出实质判断、解释或建议" in gate["message"]
    with pytest.raises(ValueError, match="实质内容"):
        model_review_payload(empty)


def test_model_payload_excludes_key_material_and_carries_validated_results():
    task = _task("succeeded")
    task["key_ciphertext"] = "must-not-leak"
    payload = model_review_payload(task)
    assert payload["task_id"] == "ait_test"
    assert payload["judgments"][0]["finding_id"] == "signature-1"
    assert "key_ciphertext" not in payload
    assert payload["partial"] is False
