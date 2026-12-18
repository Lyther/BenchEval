# Terminal-Bench Tier-2 Ledger

Route-scoped operational Tier-2 ledger for `terminal-bench` on `bytellm` with admitted Harbor CLI runtimes (`claude-code`, `codex-cli`). Maps [production-readiness.md](../production-readiness.md) §A–§E against verified `private_proof_v1` objects. Smoke population bounds (`fix-git` only) stay attached to every claim.

## Proof anchors

| Runtime / Lane | `run_id` | `proof_id` / Outcome |
| --- | --- | --- |
| `claude-code` 2.1.235 (2026-11-30 refresh) | `run-20261130-072340-564385-8f9648b3` | Official `reward == 1.0` (`fix-git`) |
| `codex-cli` 0.148.0 (2026-11-30 refresh) | `run-20261130-081413-964707-5fecfe16` | Official `reward == 1.0` (`fix-git`) |
| `claude-code` 2.1.235 (Tier-1 import) | `run-20260825-173913-754489-4f43e296` | `sha256:afe6f655f7c3f4f940c83703a7c2f5231ae9a87fd998803fdf92ed04967b9592` (`reward == 0.0`, `model_wrong_solution`) |
| `codex-cli` 0.148.0 (Tier-1 import) | `run-20260825-171829-685914-aa08dd1d` | `sha256:fca2295d6844e4dda99799527561985885a90b59e01c865082510eaa63d90c06` (`reward == 0.0`, `model_wrong_solution`) |
| Cleanup replay (`claude-code` 2.1.235) | `run-20260826-104126-417176-facd93a7` | `sha256:cd681305651cb985feccacb5e99f38edc8ac210b6e52c20dce3462a99f6e29c7` (`cleanup_result=success`, `harbor-package` removed, official result kept) |
| Clean-host rehearsal (`tier1-one`, 2026-09-09) | `run-20260909-054158-477883-0748b911` | Fresh checkout/venv on `n37-089-091`, registered `passed` |

## Checklist (§A–§E)

| Gate | Status | Evidence & boundary |
| --- | --- | --- |
| A. Catalog & policy | proven | `config/benchmarks.yaml` (`executable_adapter`, `manifest_available`, Tier-0 count = 5); not a dual-use benchmark |
| B. Native runner, versions, artifacts | proven | Harbor `0.17.1`, `terminal-bench@2.1`, pinned agent versions, official `result.json`, stdout/stderr, `run-plan.json` (`fix-git` only, not `smoke-5`) |
| B. Failure separation & cleanup replay | proven | `model_wrong_solution` and `runtime_launch_failure` separated; cleanup replay removed `harbor-package` while retaining `harbor-official-result.json` |
| B. Typed slice, dry-run, caveats | proven | `config/slices/terminal-bench-tier1-one.yaml`; dry-run matches 1 instance; labeled `adapter_smoke` |
| C. Runtime admission | proven | Both `claude-code` and `codex-cli` launch noninteractively with pinned container versions |
| D. Comparison & retention | proven / not-applicable | Wrong-solution rows retained; no superiority claim made from smoke |
| E. Honest-labeling floor | proven | No `benchmark_native_claim`, no smoke significance claim, no calibration mix-in |

**Tier-2 decision:** **Approved — route-scoped operational Tier-2 (2026-11-30).** Covers the Harbor Terminal-Bench adapter on `bytellm` with admitted CLI runtimes `claude-code` (`2.1.235`) and `codex-cli` (`0.148.0`) on `fix-git` smoke only. Does not license cross-runtime superiority or unmeasured task extrapolation. `terminus-2` stays `draft` (diagnostic only) until separately proven on `bytellm`.
