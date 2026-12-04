"""Immutable review objects persisted as JSON."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DiffLine:
    kind: str
    old_line: int | None
    new_line: int | None
    text: str


@dataclass(frozen=True)
class Hunk:
    header: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLine] = field(default_factory=list)


@dataclass(frozen=True)
class ChangedFile:
    path: str
    old_path: str
    status: str
    additions: int
    deletions: int
    binary: bool
    hunks: list[Hunk] = field(default_factory=list)


@dataclass(frozen=True)
class Impact:
    path: str
    distance: int
    via: str
    line: int
    evidence: str


@dataclass(frozen=True)
class Finding:
    id: str
    severity: str
    title: str
    detail: str
    evidence: list[dict] = field(default_factory=list)
    checklist: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ChecklistItem:
    text: str
    reason: str
    done: bool = False


@dataclass(frozen=True)
class Review:
    id: str
    title: str
    repo_path: str
    base_ref: str
    head_ref: str
    base_sha: str
    head_sha: str
    status: str
    risk: str
    created_at: str
    summary: dict
    files: list[ChangedFile]
    impacts: list[Impact]
    findings: list[Finding]
    checklist: list[ChecklistItem]
