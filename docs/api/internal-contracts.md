# Internal API Contracts

BenchEval exposes Python modules, frozen Pydantic DTOs, and the `bencheval` CLI. It has no public HTTP or WebSocket API. The optional loopback NiceGUI console uses a private browser transport over `application/operations.py`; see [operator-console-contract.md](operator-console-contract.md).

## Core module contracts

| Module | Contract |
| --- | --- |
| [`domain.py`](../../src/bencheval/domain.py) | Shared enums, `RunPlan` (`max_completion_tokens` omitted from JSON when `None`), runtime/slice/binding DTOs, `FailureLabel` |
| [`evidence.py`](../../src/bencheval/evidence.py) | Frozen flat `EvidenceRecord` JSONL schema (v0.2 base + additive v0.3/access fields) |
| [`score_summary.py`](../../src/bencheval/score_summary.py) | `classify_evidence_unit`, `PreparedEvidencePopulation`, `prepare_evidence_population`, native score summaries, per-instance comparison unit guard (`ADR-SV-02`), paired coverage/outcome accounting, protocol snapshots/diffs, and 4-field disclosure (`ADR-SV-05`) |
| [`stats.py`](../../src/bencheval/stats.py) | `deduplicate_attempt_records`, unbiased `aggregate_pass_hat_k` (excludes whole-slice and BFCL category aggregates), exact two-sided binomial sign test, Wilson/Newcombe intervals, finite-population Horowitz-Manski bounds |
| [`evidence_compare.py`](../../src/bencheval/evidence_compare.py), [`model_compare.py`](../../src/bencheval/model_compare.py), [`runtime_compare.py`](../../src/bencheval/runtime_compare.py), [`product_compare.py`](../../src/bencheval/product_compare.py) | Per-instance run comparisons with nested `coverage` and `paired_outcomes`; refuse whole-slice and BFCL category aggregates before matching |
| [`benchmark_registry.py`](../../src/bencheval/benchmark_registry.py), [`model_registry.py`](../../src/bencheval/model_registry.py), [`provider_registry.py`](../../src/bencheval/provider_registry.py), [`runtime_registry.py`](../../src/bencheval/runtime_registry.py), [`agent_registry.py`](../../src/bencheval/agent_registry.py) | Strict YAML catalog loaders (`frozen=True, extra="forbid"`) enforcing unique IDs fail-closed |
| [`benchmark_plan.py`](../../src/bencheval/benchmark_plan.py), [`model_binding.py`](../../src/bencheval/model_binding.py), [`actor_binding.py`](../../src/bencheval/actor_binding.py) | Phase-1 planner and canonical null-omitting SHA-256 binding snapshots |
| [`doctor.py`](../../src/bencheval/doctor.py) | Plan-aware preflight (`run_plan_doctor`) checking the resolved route, judge route, pins, and dependencies before output reservation |
| [`control_plane_executor.py`](../../src/bencheval/control_plane_executor.py), [`lifecycle.py`](../../src/bencheval/lifecycle.py), [`path_safety.py`](../../src/bencheval/path_safety.py) | Adapter dispatch, monotonic wall-clock clamping, process-group timeout termination, symlink/aliasing/atomic output guards |
| [`live_proof.py`](../../src/bencheval/live_proof.py), [`proof_bundle.py`](../../src/bencheval/proof_bundle.py) | Single-parse raw-row registration qualification (`qualify_passed_registration_evidence`) and fail-closed `private_proof_v1` export/verify/explain/import |
| [`application/operations.py`](../../src/bencheval/application/operations.py) | Transport-neutral `OperatorOperations` plus shared `execute_evidence_report`, `execute_evidence_comparison`, and `DualAxisComparisonDriftError` used by both CLI and console |
| [`exceptions.py`](../../src/bencheval/exceptions.py) | `BenchEvalError`, `ComparisonError`, `EvidenceValidationError`, `AdapterFailureError`, `LiveRunManifestError` |

## CLI contract

```text
bencheval list [--format json]
bencheval benchmark list|show …
bencheval catalog runtime|provider|agent|model list|show
bencheval doctor <benchmark>[/<slice>] --model <id> [--runtime <id> | --agent <id>]
            [--provider <id>] [--diagnostic]
bencheval doctor --backend … | --profile pilot --model <id>
bencheval run <benchmark>[/<slice>] --model <id> [--runtime <id> | --agent <id>]
            [--provider <id>] [--dry-run | -y] [--diagnostic] [--output …] [--artifacts-dir …]
bencheval report <evidence> --output <path> [--pricing <yaml>]
bencheval compare <base> <cur> --output <path> [--mode auto|product] [--format md|json] [--pricing <yaml>]
bencheval export|export-run …
bencheval evidence register … | list --current
bencheval proof export|verify|explain|import …
bencheval study validate|select|report|verify|protocol|protocol-verify …
bencheval ui [--port <loopback-port>] [--no-open]
```

Exit codes and write rules:

- `run` is two-phase: print envelope, confirm (`-y` skips), then execute. `--dry-run` stops after phase 1. Unknown IDs, runtime/agent XOR violations, route mismatches, and unsupported harnesses fail before subprocess launch.
- `compare` exits `0` on a valid comparison, `1` on invalid comparisons or unit refusals (writing no output on refusal), and `2` on auto-mode dual-axis drift (`DualAxisComparisonDriftError`).
- `report` and `compare` reject symlink targets, directories, and paths aliasing any input file. CLI writes use temp-file + `fsync` + `os.replace` (`exclusive=False`); Console writes use `O_CREAT | O_EXCL | O_NOFOLLOW` (`exclusive=True`).
- `evidence register --status passed` parses the evidence file once without deduplicating and requires exact planned task membership (or valid bound aggregate slot count) plus matching adapter, harness, provider, runtime, and agent axes.
- `proof explain PATH [--expected sha256:...]` verifies the inventory digest once, decodes the inventoried HLE authority bytes, and returns exit `0` with deterministic JSON (`score_status: "verified"` or `"unavailable"`). Unsupported adapters, legacy proofs lacking `run-plan.json`, integrity errors, duplicate JSON keys, or count mismatches exit `1`.

## Dependency direction

`ui -> application -> domain modules`. Core and domain modules never import `nicegui` or `application`. Wheel installs ship `bencheval/_bundled/config/`, `warehouse/views/`, and `docs/context/tier2/`; set `BENCHEVAL_HOME` to override config roots.
