# Changelog

## 0.2.0 — 2026-12-04

- Add a BYOK OpenAI-compatible review layer without a vendor SDK.
- Encrypt the model key with a local Fernet secret and store only ciphertext in SQLite.
- Preview records the send scope and configuration fingerprint without network calls; confirm rejects a changed configuration.
- Two-round model task: JSON judgment/explanation/suggestion, up to three read-only tools, then feedback/revised checklist/uncertainties.
- Add leased task claiming, atomic call reservation, cancellation, resume and owner-guarded idempotent finalisation.
- Add model settings, AI task pages, review-detail AI section, four-width responsive styles and a deterministic fake model for CI.
- Add AI tests for key handling, config binding, success, cancel/resume, store guards and malformed model output.

## 0.1.0 — 2026-12-04

- Start Change Guard as the second project in the next24 batch.
- Read-only Git adapter: resolve refs to full SHAs, bounded unified diff, commit-scoped Python file listing and file reads.
- Unified diff parser with file status, hunks, old/new line numbers and add/remove counts.
- Static impact chain over Python imports at the head commit, up to two hops and bounded to 80 impacted files.
- Deterministic findings for removed public symbols, changed public signatures, deleted/renamed files, Python changes without test changes, dependency fan-out and large diffs.
- SQLite review docket with checklist state, Markdown export and a three-pane inspection workbench.
- No target-code execution, no model calls, no real credentials.
