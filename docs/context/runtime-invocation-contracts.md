# Runtime invocation contracts (operational)

**Status:** production v1 pins executable paths only. CyBench has no native four-axis adapter (`metadata_only`), and the generic **external-command** adapter lane has been removed from the product surface; BenchEval does not ship solver-specific CyBench profiles or duplicate the official benchmark scorer/assets.
**Scope:** per-runtime fields BenchEval adapters must honor—see also `config/runtimes/*.yaml`.

## Harbor + Terminal-Bench (`terminal-bench-harbor` adapter)

| Field | Contract |
|-------|----------|
| Binary | `harbor` on PATH |
| Version | `harbor --version` |
| Command shape | `harbor run` with dataset/slice, `--agent` from the profile's `launch.harbor` binding (recipe import path or upstream agent name), `--model <model-id>`; a `kind: harbor` agent profile launches `--agent <harbor_agent> --model <litellm namespace>/<api_model> --agent-kwarg api_base=<confirmed endpoint>` (exact flags in adapter) |
| Docker | **Required** (official TB 2.0 harness) |
| Network | `benchmark_required` (Harbor rejects `network_policy=deny`; proxy forwarding is opt-in) |
| Env (names only) | Provider keys per agent (e.g. `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`)—never commit values |
| Outputs | Verifier logs under `--artifacts-dir`; Harbor stdout/stderr captured by adapter |
| Timeout | `config/runtimes/*.yaml` `timeout_sec_default`; slice may tighten |
| Parser | Harbor exit code + structured agent output → `EvidenceRecord` |
| Failure | `failure_class` from harness/verifier; invalid attempts excluded from Pass@k when capped |

Runtimes using Harbor agents: `claude-code`, `codex-cli` (`config/runtimes/claude-code.yaml`, `codex-cli.yaml`), each through its closed `launch.harbor` binding. Native agent profiles (`config/agents/*.yaml`, `kind: harbor`) are dispatched by the same adapter with null `runtime_id`; a draft profile runs only with `--diagnostic`.

## Diagnostic only: Inspect Evals + official SWE-bench

`swe-bench-verified` is cataloged but non-executable. The table documents retained
adapter research; it is not a pilot prerequisite or a supported `run` path.

| Field | Contract |
|-------|----------|
| Binary | `inspect` plus exact `swebench==5.0.1` from the isolated `swe` dependency group |
| Version | locked Inspect Evals / Inspect SWE pins; official `swebench==5.0.1` |
| Command shape | Codex-only `inspect eval inspect_evals/swe_bench` (`codex-cli`); then `swebench eval <run-owned eval-input> -p <preds> -i <id> -j 1 --run-id <id> --report-dir <dir>`. `claude-code` is rejected before launch. |
| Container | Docker per the official SWE-bench evaluator |
| Env (names only) | Model provider env vars; no secrets in evidence export (`public` redaction) |
| Outputs | Prediction JSONL, official/Inspect rows, transformation manifest, Inspect `.eval` log, schema-v2 aggregate, and per-instance `report.json` when the instance was executed |
| Timeout | Generation and evaluation share one cumulative per-instance wall envelope; phase two receives only the remaining time |
| Parser | Only boolean `report.json[instance_id]["resolved"]` is authoritative; local `verifier.json`/`result.json`, stdout, and exit code cannot grant a pass |

v1 SWE diagnostic is Codex-only (`config/runtimes/codex-cli.yaml`). Harbor still admits both `claude-code` and `codex-cli`. mini-SWE-agent remains a separately named future agent scaffold, not this diagnostic path.

## BFCL v4 (executable)

`bfcl-v4` is executable (admitted 2026-08-24 on the diagnostic-labeled dev-box lifecycle demonstration `run-20260824-040631-228703-4756f857` plus the registered `passed` run `run-20260824-045622-854659-a46ae44d`). The module implements the bounded generate → evaluate lifecycle as the only route; the CLI refuses `--diagnostic` for this catalog-executable row on upstream-allowlisted bindings, while C-10 / §23 configured-registration bindings (`backend_bindings.bfcl.mode: configured`) require explicit diagnostic opt-in (`--diagnostic`) and emit `diagnostic`-labeled evidence that never registers `passed`.

| Field | Contract |
|-------|----------|
| Package | **`bfcl-eval`**; it installs the `bfcl` console script |
| Version | `bfcl version` or package metadata |
| Command shape | `bfcl generate --test-category <category> --result-dir <results> --model <model>`, then `bfcl evaluate --test-category <category> --result-dir <results> --score-dir <scores> --model <model>` within one wall-clock envelope. |
| Docker | Usually not required for smoke-5; full suite per Gorilla docs |
| Env (names only) | Provider credential env for generation (via model `provider_route`) |
| Outputs | Generation files plus the official `BFCL_v4_<category>_score.json` JSONL; registered Tier-1 evidence is documented in `docs/ops/benchmarks/bfcl-v4.md` |
| Parser | Strict official score parser: coherent summary counts plus failure-only rows, paired with generation-record inference-error exclusion so provider failures cannot earn irrelevance passes; generation-side verdict files have no authority |

BFCL is model-only (omit `--runtime` / `--agent`). Deleted profiles such as `native-api` remain unadmitted.

## Monitor semantics (target product)

Do **not** fail on log silence alone. Distinguish: clean exit, alive-but-quiet, wall-clock exceeded, output cap, operator interrupt.

## Attempt validity (evidence v0.3 additive fields)

| Field | Meaning |
|-------|---------|
| `attempt_validity` | `valid` \| `invalid` |
| `invalid_reason` | e.g. `output_cap_reached`, `operator_interrupted` |
| `counts_toward_pass_at_k` | whether the row consumes Pass@k budget |
| `physical_launch_id` / `logical_attempt_number` | separate physical launches from logical attempts |
| `runtime_output_cap` | cap env/config in effect |

## Execution support vs catalog

| Label | Meaning |
|-------|---------|
| `executable_adapter` | TB / GPQA / HLE / BFCL control-plane adapters (`swe-bench-verified` stays demoted; diagnostic official-eval only) |
| `manifest_only` | Slice/manifest without full lifecycle adapter |
| `metadata_only` | Catalog entry only (e.g. CyBench until adapter ships) |

Dry-run JSON includes `slice_resolution.execution_support`. Non-dry-run `run` refuses anything except `executable_adapter`.
