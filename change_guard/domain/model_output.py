"""Shared checks for substantive, business-linked model review output."""

from __future__ import annotations

from typing import Any


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def has_substantive_judgment(item: Any) -> bool:
    return bool(
        isinstance(item, dict)
        and _text(item.get("finding_id"))
        and _text(item.get("reason"))
    )


def has_substantive_explanation(item: Any) -> bool:
    return bool(
        isinstance(item, dict)
        and _text(item.get("path"))
        and _text(item.get("why"))
    )


def has_substantive_suggestion(item: Any) -> bool:
    return bool(
        isinstance(item, dict)
        and _text(item.get("title"))
        and _text(item.get("detail"))
    )


def has_substantive_review(result: Any) -> bool:
    """At least one non-empty judgment, explanation, or suggestion must remain."""
    if not isinstance(result, dict):
        return False
    checks = (
        ("judgments", has_substantive_judgment),
        ("explanations", has_substantive_explanation),
        ("suggestions", has_substantive_suggestion),
    )
    for key, predicate in checks:
        items = result.get(key)
        if isinstance(items, list) and any(predicate(item) for item in items):
            return True
    return False
