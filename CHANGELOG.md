# Changelog

## 0.1.0 — 2026-12-04

- Start Change Guard as the second project in the next24 batch.
- Read-only Git adapter: resolve refs to full SHAs, bounded unified diff, commit-scoped Python file listing and file reads.
- Unified diff parser with file status, hunks, old/new line numbers and add/remove counts.
- Static impact chain over Python imports at the head commit, up to two hops and bounded to 80 impacted files.
- Deterministic findings for removed public symbols, changed public signatures, deleted/renamed files, Python changes without test changes, dependency fan-out and large diffs.
- SQLite review docket with checklist state, Markdown export and a three-pane inspection workbench.
- No target-code execution, no model calls, no real credentials.
