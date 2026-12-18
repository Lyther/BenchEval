# Runtime Invocation Contracts

Per-runner launch, isolation, and parsing contracts honored by BenchEval adapters. See `config/runtimes/*.yaml`, `config/agents/*.yaml`, and [docs/ops/benchmarks/README.md](../ops/benchmarks/README.md) for host commands.

## Harbor + Terminal-Bench (`terminal-bench-harbor`)

| Field | Contract |
| --- | --- |
| Binary & version | `harbor` on `PATH` (`harbor==0.17.1`); Docker daemon required |
| Command shape | `harbor run` with dataset `terminal-bench/terminal-bench-2-1`, `--agent` from runtime `launch.harbor` binding (`claude-code` 2.1.235, `codex-cli` 0.148.0) or `kind: harbor` agent profile (`terminus-2` 2.0.0, `draft` / `--diagnostic` only), `--agent-kwarg version=<pin>` |
| Network & secrets | `benchmark_required` (Harbor rejects `deny`). Optional proxy forwarding (`BENCHEVAL_HARBOR_FORWARD_PROXY=1`) and provider keys travel via mode-0600 `--env-file` unlinked after launch, never `--agent-env` argv |
| Timeout & cleanup | Process-group termination (`run_bounded_subprocess_group`) under monotonic per-instance and run-total deadlines; removes transient `harbor-package` after copying official result |
| Scoring authority | Official `verifier_result.rewards["reward"] == 1.0`. Missing or mismatched `agent_info.version` fails closed as `runtime_config_drift`. Post-trial `retrieval_audit` stamps `observation_status` and `verdict="not_run"` when no usable trajectory exists |

## Inspect Evals + GPQA Diamond (`gpqa`)

| Field | Contract |
| --- | --- |
| Package | `inspect-ai==0.3.287`, `inspect-evals>=0.8,<0.9`, `openai>=3.4.0` (`uv sync --extra eval`); model-only (no Docker, refuses `--runtime`/`--agent`) |
| Command shape | `inspect eval inspect_evals/gpqa_diamond --limit N --log-dir <owned>` using protocol-derived Inspect model identity |
| Scoring authority | Successful Inspect eval log copied into run-owned `gpqa-official-log.json` with `score_artifact_sha256`; emits one `aggregate_slice` row preserving `unique_samples x epochs` |

## CAIS HLE (`hle`)

| Field | Contract |
| --- | --- |
| Package & source | Pinned `centerforaisafety/hle` checkout (`BENCHEVAL_HLE_HOME`, commit `73ae974`) and pinned gated `cais/hle` snapshot materialized into a fresh run-owned `HF_DATASETS_CACHE`; model-only |
| Command shape | Byte-verified copies of `run_model_predictions.py` (with explicit `--max_completion_tokens` from slice budget) then `run_judge_results.py` (with slice-pinned judge binding) under one run-total deadline |
| Scoring authority | Dirfd-pinned `judged_<predictions>.json` matched by colon-preserving effective `api_model` basename; small-slice calibration `IndexError` accepted only with captured harness, exact traceback markers, and complete judged rows |

## BFCL v4 (`bfcl`)

| Field | Contract |
| --- | --- |
| Package | Repo group `bfcl` (`bfcl-eval==2026.3.23`, `soundfile`, audited lock overrides); model-only |
| Command shape | `bfcl generate` then `bfcl evaluate` within one wall envelope (`BENCHEVAL_BFCL_NUM_THREADS`, default `16`, `1..48`). Upstream-allowlisted models run normally; `backend_bindings.bfcl.mode: configured` stages a run-owned package copy with one appended `ModelConfig` entry and requires `--diagnostic` |
| Scoring authority | Official `BFCL_v4_<category>_score.json` JSONL reconciled against generation records so inference errors become ineligible `remote_infra_failure` instead of `irrelevance` passes. Single-sample `StatisticsError` in leaderboard summary accepted only on exact-id runs with a coherent score file |

## CyberMetric-500 (`cybermetric`)

| Field | Contract |
| --- | --- |
| Transport | Direct stdlib `http.client` POST to `<confirmed base_url>/chat/completions` (no proxy, no redirects, no hidden transport retry); model-only, core `uv sync` only |
| Protocol & deadlines | Pinned `cybermetric-evaluator-v1` prompt and `ANSWER:?\s*([A-D])` regex, up to 5 attempts stopping on first parseable letter, parameterless body. Socket watchdog enforces both per-question and run-total deadlines |
| Scoring authority | Local reimplementation (`verifier_integrity_label: "bencheval"`, never `"native"`). Five unparseable replies score eligible `model_output_invalid`; HTTP/network errors are ineligible `remote_infra_failure` |

## Diagnostic only: SWE-bench Verified (`swebench`)

`swe-bench-verified` stays `executable: false`; launch requires `--diagnostic` and `codex-cli` (`claude-code` rejected before launch). Phase 1 runs locked Inspect Evals + Inspect SWE (`swebench==4.1.0` in isolated env) with run-owned `setup` preparation (`swe-diagnostic-prepare/1`) and positive `.eval` `ModelEvent` attribution; phase 2 runs isolated `uv run --isolated --locked --only-group swe -- swebench eval <run-owned eval-input>` (`swebench==5.0.1`) within the remaining cumulative deadline. Only official `report.json[instance_id]["resolved"]` + coherent schema-v2 summary (`empty_patch_ids` as valid failure) holds scoring authority.

## Attempt validity and monitor rules

Adapters never fail solely on log silence; monitor states distinguish clean exit, active quiet execution, wall timeout, output cap, and operator interrupt. Evidence records carry `attempt_validity` (`valid` | `invalid`), `invalid_reason`, `counts_toward_pass_at_k`, `physical_launch_id`, `logical_attempt_number`, and `runtime_output_cap`.
