# Internal API contracts

BenchEval has **no public HTTP surface**. Current boundaries are Python modules, Pydantic DTOs, and the CLI. The implemented local operator console uses a private NiceGUI browser transport over typed in-process application operations; it does not create a supported HTTP/WebSocket API. Canonical design: [`operator-console-contract.md`](operator-console-contract.md).

Product spine: `benchmark → (runtime | agent)? → model via provider → evidence`.

## Frozen modules

| Artifact | Role |
| --- | --- |
| [`domain.py`](../../src/bencheval/domain.py) | Shared enums, `RunPlan`, runtime/slice DTOs, failure labels |
| [`evidence.py`](../../src/bencheval/evidence.py) | `EvidenceRecord` JSONL schema |
| [`score_summary.py`](../../src/bencheval/score_summary.py) | Pure interpretation of native score units (`judgments`, `scored_samples`, `tasks`), whole-slice pass flags, unavailable runs, and per-instance comparison unit guards (`ADR-SV-02`) |
| [`evidence_compare.py`](../../src/bencheval/evidence_compare.py) | Compare two per-instance evidence JSONL runs (refuses whole-slice aggregate evidence under `ADR-SV-02`) |
| [`benchmark_registry.py`](../../src/bencheval/benchmark_registry.py) | `config/benchmarks.yaml` → catalog (8 rows; 4 Tier-0 executables) |
| [`runtime_registry.py`](../../src/bencheval/runtime_registry.py) | `config/runtimes/*.yaml` |
| [`agent_registry.py`](../../src/bencheval/agent_registry.py) | `config/agents/*.yaml` |
| [`provider_registry.py`](../../src/bencheval/provider_registry.py) | `config/providers/*.yaml` |
| [`model_registry.py`](../../src/bencheval/model_registry.py) | `config/models.yaml` |
| [`benchmark_plan.py`](../../src/bencheval/benchmark_plan.py) | Phase-1 planner (`RunPlanner`) |
| [`control_plane_executor.py`](../../src/bencheval/control_plane_executor.py) | Adapter dispatch (`AdapterDispatcher`) |
| [`external_agent_adapter.py`](../../src/bencheval/external_agent_adapter.py) | Generic agent CLI runner from agent YAML |
| [`doctor.py`](../../src/bencheval/doctor.py) | Preflight; the plan form (`run_plan_doctor`) checks the route the plan selected (model binding snapshot, else `provider_id`; the HLE judge through its judge binding) with the launch resolver itself; the legacy `--backend`/`--profile` form checks the model's declared route |
| [`exceptions.py`](../../src/bencheval/exceptions.py) | `BenchEvalError`, `AdapterFailureError`, … |

## CLI surface

```text
bencheval list [--format json]                          # runnable benchmarks (default: 4)
bencheval benchmark list|show|slices …                  # compat catalog
bencheval catalog runtime|provider|agent|model list|show
bencheval doctor <benchmark>[/<slice>] --model <id> [--runtime <id> | --agent <id>]
            [--provider <id>] [--diagnostic]        # plan-aware preflight (same refusals as run)
bencheval doctor --backend … | --profile pilot --model <id>   # legacy host form
bencheval run <benchmark>/<slice> --model <id>
            [--runtime <id> | --agent <id>] [--provider <id>]
            [--dry-run | -y] [--output …] [--artifacts-dir …]
bencheval report|compare|export|export-run …
bencheval evidence register … | list --current
bencheval proof export|verify|explain|import …
bencheval ui [--port <loopback-port>] [--no-open]       # optional `ui` extra
```

`run` is two-phase: print envelope → confirm (`-y` skips) → execute. `--dry-run` stops after phase 1.

Planning rejects unknown models, provider_route mismatches, runtime/agent XOR violations, and agents whose `supported_harnesses` excludes the benchmark harness.

## Evidence

Primary scoring is `EvidenceRecord` JSONL + `bencheval compare`. Failed adapter attempts must still append a row with a canonical `FailureLabel` (never crash on construct).

- **Native score summaries (`SV1.1`):** `bencheval report` and the console's Run Detail lead with a per-`(run_id, config)` native score summary separating native accuracy (`judgments` for HLE, `scored_samples` with `unique_samples × epochs` for GPQA, `tasks` for per-instance lanes), whole-slice pass flags (`primary_pass`), unavailable/prelaunch runs, and conflicting metadata.
- **Aggregate comparison refusal (`SV1.2` / `ADR-SV-02`):** `bencheval compare` (including `--mode product`, mixed inputs, and direct library calls) refuses whole-slice aggregate evidence (`gpqa`, `hle`, `evidence_shape: aggregate_slice`, `*-aggregate`) before matching, exiting with code `1` and writing no output artifact. Automation consumers inspecting HLE or GPQA runs must call `bencheval report <evidence.jsonl>` separately for each run rather than comparing whole-slice `primary_pass` flags.
- **Verified offline proof explanation (`SV1.3`):** `bencheval proof explain PATH [--expected sha256:...]` (and the console Proofs page) verifies a complete `private_proof_v1` directory against its inventory, binds `--expected` to the same held inventory, decodes the explicitly referenced inventoried native authority bytes (currently HLE), and emits a deterministic, text-free JSON explanation (`score_status: "verified"` or `"unavailable"`, exit `0`). Unsupported adapters (such as GPQA), legacy proofs missing `run-plan.json`, integrity mismatches, duplicate keys, conflicting counts, or invalid nonzero-exit exceptions exit `1` with no success payload while leaving `bencheval proof verify` and `bencheval report` intact.

## Config bundle

Wheel installs ship `bencheval/_bundled/config/`. `BENCHEVAL_HOME` overrides for a custom bundle.

## Proposed application/UI boundary

`application/` will expose transport-neutral operation functions and frozen secret-free view DTOs shared by CLI and the optional UI. The dependency direction is `ui -> application -> existing domain modules`; core/domain modules never import NiceGUI. Browser routes/events are private implementation details. YAML, JSONL, artifacts, reports, and `private_proof_v1` remain authoritative; UI session state is disposable and owns no scoring, readiness, lifecycle, or proof truth.
