# Context & Specifications

Supporting intent, readiness policy, active protocol specs, and empirical pilot records. Architecture and module ownership live in [docs/architecture.md](../architecture.md); release state and proof ledgers live in [docs/roadmap.md](../roadmap.md).

## Active documents

| Document | Role |
| --- | --- |
| [concept-zero.md](concept-zero.md) | Product intent, goals, non-goals, constraints, unacceptable outcomes, glossary |
| [production-readiness.md](production-readiness.md) | Tier 0/1/2 definitions, checklist (§A–§E), route-scoped Tier-2 policy |
| [runtime-invocation-contracts.md](runtime-invocation-contracts.md) | Per-runner launch, isolation, budget, and scoring authority contracts |
| [tier2/](tier2/terminal-bench.md) | Wheel-bundled route-scoped Tier-2 ledgers (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`) |
| [cybermetric-spec.md](cybermetric-spec.md) | CyberMetric-500 frozen dataset/protocol spec and SEC1.3 diagnostic baseline |
| [bfcl-repeat-protocol.md](bfcl-repeat-protocol.md) | Frozen blocked 3-arm BFCL tool-order repeat protocol and exact-counting spec (`X6.1`–`X6.3`, `X6.4` deferred) |
| [anti-pollution-evaluation-results-20261207.md](anti-pollution-evaluation-results-20261207.md) | `M-AP1` December 2026 mechanical proofs and multi-model diagnostic pilot results |
| [external-benchmark-catalog.md](external-benchmark-catalog.md) | Research-only reference list of external third-party benchmarks (not product YAML) |

## Closed historical records (preserved in git history)

The campaigns below are closed and have zero code, config, or test dependencies in `HEAD`. Inspect them at `main @ 83a0bf5` (`git show 83a0bf5:<path>`):

| Archived set | Last commit | Summary |
| --- | --- | --- |
| `docs/context/concept-hld.md` | `83a0bf5` | Superseded v0.3 concept HLD (replaced by [concept-zero.md](concept-zero.md) and [architecture.md](../architecture.md)) |
| `docs/context/math-calibration-*` (26 `.md`, 7 `.json`) | `83a0bf5` | Closed `MC3.x` LoRA math calibration campaign (Sept–Nov 2026; concluded at `MC3.7`) |
| `docs/context/bfcl-mitigation-*` & `docs/api/bfcl-mitigation-*` (12 `.md`, 13 `.json`) | `83a0bf5` | Closed Sept 2026 BFCL constrained re-instantiation research logs |
| `docs/context/core-{8,16}-admission.yaml` | `83a0bf5` | Superseded early core-set admission snapshots |
| `docs/prototypes/frontend-v1.md` & `*.png` | `83a0bf5` | Early UI design boards (implemented console contract lives in [operator-console-contract.md](../api/operator-console-contract.md)) |
