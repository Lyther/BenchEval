# HLE Tier-2 Ledger

Route-scoped operational Tier-2 ledger for `hle` on the `bytellm` candidate and judge route. Maps [production-readiness.md](../production-readiness.md) §A–§E against verified `private_proof_v1` objects. Population bounds (`smoke`: 2 samples + pinned judge) stay attached to every claim.

## Proof anchors

| Kind | `run_id` | `proof_id` / Notes |
| --- | --- | --- |
| Identity-bound proof (2026-08-26) | `run-20260826-135512-189732-203685b9` | `sha256:4be3b7cdfb9f06b5eef96929dface503ea68cdbd5b3652126fdaf939e9f4b62b` (`gpt-5.4-2026-03-05`, official CAIS judge 0/2 `model_wrong_solution`, `cleanup_result=success`, `hle@5a81a4c7271a2a2a+data-6d0ee0602e8aea6b`) |
| Clean-host rehearsal (2026-09-09) | `run-20260909-073706-188201-02ec6d7d` | Fresh checkout/venv on `n37-089-091` (`gpt-5.2-2025-12-11`), registered `passed` |
| Earlier Tier-1 / isolated-cache proofs | `run-20260824-092017-110245-dbbdf99e`, `hle-isolated-cache-live-20260825T072129Z` | Predate `run-plan.json` (`legacy_unverifiable`); earlier `b3260e8b…` superseded by ambient-cache-free `4be3b7cd…` |

## Checklist (§A–§E)

| Gate | Status | Evidence & boundary |
| --- | --- | --- |
| A. Catalog & policy | proven | `config/benchmarks.yaml` (`executable_adapter`, `manifest_available`, Tier-0 count = 5); not a dual-use benchmark |
| B. Native runner, versions, artifacts | proven | Official CAIS predict -> judge scripts on fresh run-owned `HF_DATASETS_CACHE` (`hle@5a81a4c7271a2a2a+data-6d0ee0602e8aea6b`), judged JSON, stdout/stderr, `run-plan.json` (`smoke` 2 samples only) |
| B. Failure separation & cleanup replay | proven | Native 0/2 `model_wrong_solution` retained; post-artifact calibration `IndexError` typed as `known_post_artifact_small_slice_calibration_failure`; `cleanup_result=success` removes dataset cache |
| B. Typed slice, dry-run, caveats | proven | `config/slices/hle-smoke.yaml` (explicit `max_completion_tokens: 8192`); dry-run matches 2 samples; labeled `adapter_smoke` |
| C. Runtime admission | not-applicable | Model-only lane; no runtime scaffold |
| D. Comparison & retention | proven / not-applicable | Wrong-solution rows retained; whole-slice aggregate rows refused in per-instance `compare` (`ADR-SV-02`); no superiority claim from smoke |
| E. Honest-labeling floor | proven | No `benchmark_native_claim`, no smoke significance claim, no calibration mix-in |

**Tier-2 decision:** **Approved — route-scoped operational Tier-2 (2026-11-30).** Covers the HLE adapter and official CAIS judge flow on `bytellm`. Published summaries must carry the 2-sample `smoke` bound and pinned judge binding rather than extrapolating to full-corpus HLE scores.
