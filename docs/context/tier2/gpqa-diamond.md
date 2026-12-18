# GPQA Diamond Tier-2 Ledger

Route-scoped operational Tier-2 ledger for `gpqa-diamond` on `bytellm`. Maps [production-readiness.md](../production-readiness.md) §A–§E against verified `private_proof_v1` objects. Population bounds (`smoke`: 2 unique samples x 4 epochs) stay attached to every reported result.

## Proof anchors

| Kind | `run_id` | `proof_id` / Notes |
| --- | --- | --- |
| Historical Tier-1 | `run-20260825-160511-036214-304c2cee` | `sha256:aa19d02b7d1457d0f43d9588b3d08c042e967a981ed8537068412e1797ff0eda` (Inspect log, 2 unique x 4 epochs = 8/8) |
| Scored-byte retention refresh | `run-20260826-082238-670967-54af8e96` | `sha256:90978d9e161419aba7ca9c48ceedabc1a009403a7e36deeee861b22a7c21c032` (owned `gpqa-official-log.json`, `score_artifact_sha256` bound) |
| Cleanup replay | `run-20260826-103433-678152-7ace1b73` | `sha256:a8f17d90cd44dea3f6a032f7db406ec8061f878626c8b2a7615552fe4c6da2f8` (`cleanup_result=success`, `materialized-workspace` removed, official log retained) |
| Clean-host rehearsal (2026-09-09) | `run-20260909-054344-074803-4eb3204f` | Fresh checkout/venv on `n37-089-091`, registered `passed` |
| Operational refresh (2026-11-30) | `run-20261130-072224-911348-f5268d54` | `smoke` 1/1 aggregate pass on `bytellm` |

## Checklist (§A–§E)

| Gate | Status | Evidence & boundary |
| --- | --- | --- |
| A. Catalog & policy | proven | `config/benchmarks.yaml` (`executable_adapter`, `manifest_available`, Tier-0 count = 5); not a dual-use benchmark |
| B. Native runner, versions, artifacts | proven | `gpqa-diamond@inspect-evals-0.8.0+eval-2-B+csv-41d1213cd7a49986`; official Inspect log bytes, digest, stdout/stderr, `run-plan.json` (`smoke` only, not full 198-question Diamond set) |
| B. Failure separation & cleanup replay | proven | Official scores and error classes preserved; cleanup replay removed `materialized-workspace` while retaining `gpqa-official-log.json` |
| B. Typed slice, dry-run, caveats | proven | `config/slices/gpqa-diamond-smoke.yaml`; dry-run matches 2 planned samples; labeled `adapter_smoke` |
| C. Runtime admission | not-applicable | Model-only lane; no runtime scaffold |
| D. Comparison & retention | proven / not-applicable | Official log retained; whole-slice aggregate rows refused in per-instance `compare` (`ADR-SV-02`); no superiority claim from smoke |
| E. Honest-labeling floor | proven | No `benchmark_native_claim`, no smoke significance claim, no calibration mix-in |

**Tier-2 decision:** **Approved — route-scoped operational Tier-2 (2026-11-30).** Covers the GPQA Diamond Inspect adapter on `bytellm`. Published summaries must state the 2-unique x 4-epoch `smoke` bound and never present 8/8 smoke counts as full-benchmark rankings.
