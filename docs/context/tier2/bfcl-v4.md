# BFCL v4 Tier-2 Ledger

Route-scoped operational Tier-2 ledger for `bfcl-v4` on `bytellm` under the `config/bfcl-v4-supported-models.yaml` allowlist. Maps [production-readiness.md](../production-readiness.md) §A–§E against verified `private_proof_v1` objects. Exact slice, category set, and model-binding scope stay attached to every result.

## Proof anchors

| Kind | `run_id` | `proof_id` / Outcome |
| --- | --- | --- |
| Complete `smoke-5` refresh | `run-20260826-083403-019994-e449daac` | `sha256:8323f91621aeae863c78c53722d5ed6b0e91396ea90a7292bfdf10e25f0c38bc` (`gpt-5.2-2025-12-11`, official generate -> evaluate, 1/5 all-correct categories, 4 `model_wrong_solution`, `run-plan.json` present) |
| Initial registered `passed` smoke | `run-20260824-045622-854659-a46ae44d` | 5/5 smoke categories officially scored (predates `run-plan.json`); diagnostic demo `4756f857` never registered |
| Clean-host rehearsal (2026-09-09) | `run-20260909-054622-852393-b3c7eefe` | Fresh checkout/venv on `n37-089-091` (`tool-order-canonical-plumbing-2`, `gpt-5.2-2025-12-11-FC`), registered `passed` |

### Retained non-smoke canonical populations

Verified via `load_verified_proof_inputs(require_complete=True)` and `qualify_lane` (using each proof directory as root for proof-relative locators):

| Run | Slice | Rows | `interpretation_label` | Qualification |
| --- | --- | ---: | --- | --- |
| `run-20260905-064918-223328-f38fe8fe` (X2.4) | `exposure-non-live-v1` | 340 | `rough_regression` | `340/340` eligible (`ok=True`) |
| `run-20260907-044713-829381-5e5d4652` (X3 primary) | `tool-order-canonical-v1` | 200 | `rough_regression` | `200/200` eligible (`ok=True`) |
| `run-20260907-060237-419067-d9fb217f` (X3 repeat) | `tool-order-canonical-v1` | 200 | `rough_regression` | `200/200` eligible (`ok=True`) |
| `run-20260909-095350-269014-a37f9311` / `11afa080` (CF4.1 A/C) | `tool-order-canonical-v1` | 200 | `diagnostic` | Rejected (`diagnostic-interpretation`, intentional) |

## Checklist (§A–§E)

| Gate | Status | Evidence & boundary |
| --- | --- | --- |
| A. Catalog & policy | proven | `config/benchmarks.yaml` (`executable_adapter`, `manifest_available`, Tier-0 count = 5); not a dual-use benchmark |
| B. Native runner, versions, artifacts | proven | `bfcl-v4@bfcl-eval-2026.3.23+data-79bb46df7e8c7d7b`; official `BFCL_v4_<category>_score.json` + generation records + `run-plan.json` |
| B. Failure separation | proven | Native wrong-solution rows retained; inference errors reconciled from generation records as `remote_infra_failure` |
| B. Cleanup replay | not-applicable | BFCL writes official `results/` and `scores/` only (not transient directories) |
| B. Typed slice, dry-run, caveats | proven | `config/slices/bfcl-v4-smoke-5.yaml` + exact-case study slices; labeled `adapter_smoke` / `rough_regression` |
| C. Runtime admission | not-applicable | Model-only lane; no runtime scaffold |
| D. Comparison & retention | proven / not-applicable | Category aggregates refused in per-instance `compare` (`ADR-SV-02`); exact-case cohorts keep per-instance comparison |
| E. Honest-labeling floor | proven | No `benchmark_native_claim`, no smoke significance claim, no calibration mix-in |

**Tier-2 decision:** **Approved — route-scoped operational Tier-2 (2026-11-30).** Covers the BFCL v4 adapter on `bytellm` under `config/bfcl-v4-supported-models.yaml`, backed by `smoke-5` proofs and the 200-case canonical cohorts above. Comparisons must keep slice, category set, and model binding attached. Cleanup replay stays `not-applicable`.
