# Changelog

## 0.3.1 — 2026-12-08

- Require at least one substantive, non-empty judgment, explanation, or suggestion before a model task can count as complete. Empty suggestion objects, whitespace-only reasons/bodies, and entries whose finding references are all invalid no longer unlock the formal report.
- Apply the same substantive-content predicate at model-output normalization, in-memory gate evaluation, historical `latest_complete_ai_task` lookup, and export payload validation, so legacy or edge-case succeeded rows cannot bypass the gate.
- Add synthetic HTTP Web-path coverage: `{"generate":[{}]}` must fail and keep the report locked; a later valid retry on the same review must unlock finalized JSON. UI evidence now captures the invalid-output locked state before the valid retry.

## 0.3.0 — 2026-12-08

- Make a complete, validated model review a mandatory gate for the formal Markdown/JSON report. Rule findings alone remain reviewable facts but cannot be exported as a finished report.
- Add a visible gate state on the docket: model unavailable, waiting for review, pending, failed, partial, or complete; the export route returns 409 unless a non-partial succeeded task exists.
- Put validated model judgments, explanations, suggestions, tool feedback, revised checklist and uncertainties into the formal report, kept separate from deterministic rule facts.
- Add regression tests and synthetic-model UI evidence for locked-before-review and unlocked-after-review exports.

## 0.2.2 — 2026-12-04

- Gate every task model request on a fresh saved-config snapshot: non-empty Key, matching version/fingerprint, and one atomic budget reservation in the same checked update. Deleting or replacing a Key stops all following requests.
- Package templates, static assets and Alembic migrations under `change_guard/resources`; declare package data and add a wheel-install smoke test outside the checkout.
- Make the configured export format real: JSON and Markdown responses with correct content type, filename and report-signature fields; explicit query format overrides the default.
- Move runtime review/task CRUD and CAS operations onto SQLAlchemy 2 connections/transactions while keeping Alembic for schema changes and the existing atomic guards.
- Mark budget/step-limited results as partial and stopped; remove the unavailable direct-resume promise, expose `partial`/`resumable` in the state API and keep the new-task path explicit.

## 0.2.1 — 2026-12-04

- Make AI call reservation, lease renewal and finalisation atomic against expired owners and the cancel window; cancellation now writes the terminal state immediately.
- Split workbench settings into `/profile`, `/general` and `/ai`; profile and general preferences survive restart.
- Saving AI configuration performs no HTTP request; add explicit `/ai/test`, Key deletion and masking; deleted keys block preview/confirm and old-task resume.
- Gate task execution and resume on the confirmed configuration version and fingerprint.
- Replace `CREATE TABLE IF NOT EXISTS` with SQLAlchemy + Alembic migrations; stamp legacy databases at `0001_initial` before upgrading.
- Add a bounded tool loop: after a failed tool the model may choose another read-only tool or finish, with per-step checkpoints and partial results when budget/steps run out.
- Raise the model-call budget to five and persist `partial`/`checkpoint_json`; resume reuses completed observations.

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
