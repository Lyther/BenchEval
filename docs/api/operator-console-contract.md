# Operator Console Contract

The optional local operator console (`src/bencheval/application/` and `src/bencheval/ui/`, launched via `bencheval ui`) provides a loopback-only NiceGUI (`>=4.2,<5.0`) interface over the same domain operations as the CLI.

## Architectural boundary

```text
CLI handlers ─┐
              ├─ application/operations.py ─ domain modules ─ YAML / JSONL / proofs / runners
UI handlers  ─┘
```

- The application layer composes existing domain modules; it never becomes a second planner, qualifier, comparator, or proof verifier.
- Pages receive frozen Pydantic view DTOs (`extra="forbid"`, `contract_version: "ui_v1"`) and `ActionDTO` descriptors. Raw storage rows never cross to the browser.
- Out of scope: public REST/GraphQL/WebSocket APIs, remote or multi-user access, credential editing, arbitrary shell commands, parallel run queues, resume after process restart, and proof deletion.

## Canonical state ownership

All authoritative state stays on disk: `config/**/*.yaml` (read-only in UI), frozen `run-plan.json`, append-only `runs.jsonl`, `EvidenceRecord` JSONL plus artifacts, and immutable `private_proof_v1` directories.

`ui/session.py` (`RunSessionController`) holds ephemeral in-process state for at most one active mutating child process, its cancellation signal, and a bounded live log buffer. Refreshing or closing a tab never cancels or retries a run; restarting the console reconciles durable files rather than claiming to resume an orphaned process. Browser storage holds non-sensitive UI preferences (theme, density) only.

## Operations and DTOs

| Operation | Input -> output | Write / retry rule |
| --- | --- | --- |
| `catalog` / `catalog_page` | optional kind/query/cursor/limit -> `CatalogSnapshotDTO` / `CatalogPageDTO` | Read-only; opaque source-bound cursor (`1..200`, default `50`) |
| `plan` / `preflight` | `PlanRequestDTO` -> `PlanPreviewDTO` / `DoctorViewDTO` | Pure / read-only probe; identical admission and route checks as `run` |
| `start` | `PlanRequestDTO` + `expected_fingerprint` -> `RunExecutionDTO` | Replans and verifies fingerprint before charge; never auto-retried |
| `runs` / `run_detail` | optional manifest path / `run_id` -> `RunSummaryDTO` / `RunDetailDTO` | Read-only; `RunDetailDTO` includes bounded `EvidenceSummaryDTO` rows (max 200), `OperationalSummaryDTO`, `NativeScoreSummaryDTO`, and `QualificationViewDTO` |
| `qualify` / `register` | evidence path / run metadata -> `QualificationViewDTO` / `RunSummaryDTO` | Single-parse bounded reader; `passed` enforces exact planned population (`SV0`); locked append |
| `report` / `compare` | evidence path(s) + output path -> `ArtifactResultDTO` | Shares `execute_evidence_report` / `execute_evidence_comparison` with CLI using `exclusive=True` (`O_EXCL`) |
| `protocol_diff` | baseline + current paths -> `ProtocolDiffDTO` | Settings-only diff and 4-field disclosure; zero score delta |
| `study_validate` / `study_report` / `study_verify` | study ref / proof pair / lock -> `StudyValidationDTO` / `StudyReportDTO` / `StudyLockVerificationDTO` | Read-only except exclusive outputs; never recomputes rates or upgrades claims; binds displayed JSON bytes to verified `report_sha256` |
| `warehouse` / `bundle` | evidence + empty output dir -> `ArtifactResultDTO` | Exclusive/empty directory checks; redaction rules enforced in domain |
| `proofs` / `proof_export` / `proof_verify` / `proof_explain` / `proof_import` | proof path/store -> `ProofViewDTO` / `ProofExplanationDTO` | Corrupt individual proofs isolate as `classification="corrupt"`; corrupt `proofs.jsonl` fails page closed; no delete action |
| `readiness` | none -> `tuple[ReadinessItemDTO, ...]` | Combines catalog state, verified proofs, and `docs/context/tier2/*.md` `**Tier-2 decision:**` lines; never upgrades tiers by inference |

## Error handling and redaction

Operations raise `BenchEvalError` in-process (including `ComparisonError`, `DualAxisComparisonDriftError`, and `EvidenceValidationError`). UI handlers catch them and show concise redacted notifications; tracebacks and secret values stay server-side. Bounded untrusted readers enforce regular-file no-follow opens and explicit size caps (`64 MiB` evidence, `32 MiB` manifest, `1 MiB` pricing).

## Loopback capability security (`ui/security.py`)

- Listener binds strictly to `127.0.0.1` (no `--host`).
- Startup generates a random per-process capability nonce. Opening the initial launch URL exchanges it once for an `HttpOnly`, `SameSite=Strict` cookie and strips it from URL history; the nonce is never logged or written to disk.
- Middleware rejects non-loopback clients, proxy headers, mismatched `Host` or `Origin`, CORS, and framing (`X-Frame-Options` / CSP `frame-ancestors 'none'`).
- Every UI action revalidates request DTOs and domain guards server-side; disabled buttons are never the only control.

## Accessibility and compatibility

- Console pages target WCAG 2.2 AA: keyboard navigation, visible focus, text labels alongside status indicators, reduced-motion support, and tabular equivalents (`StudyReportDTO.table_rows()`) for study results.
- CLI flags, persisted JSONL/YAML schemas, `private_proof_v1`, and exported domain types follow independent stability guarantees. NiceGUI routes and browser event frames are private implementation details.
