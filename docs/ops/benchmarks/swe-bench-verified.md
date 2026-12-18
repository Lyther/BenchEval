# `swe-bench-verified` (Diagnostic Only)

`swe-bench-verified` is `executable: false` in `config/benchmarks.yaml`. Ordinary `bencheval run` refuses it; `--diagnostic` is the only valid launch path, and diagnostic evidence can never register `passed`.

```bash
uv sync --extra eval
uv run bencheval doctor swe-bench-verified/swe-bench-verified-diagnostic-1 \
  --runtime codex-cli --model gpt-5.2-2025-12-11-FC --diagnostic
uv run bencheval run swe-bench-verified/swe-bench-verified-diagnostic-1 \
  --runtime codex-cli --model gpt-5.2-2025-12-11-FC --diagnostic -y
```

- **Runtime and prerequisites:** Codex-only (`codex-cli` 0.148.0 via `inspect_swe`; `claude-code` is rejected before launch). Requires Docker and two isolated dependency environments: `eval` (`inspect-evals==0.8.x` with `swebench==4.1.0` for generation) and the repo `swe` group (`swebench==5.0.1` invoked via `uv run --isolated --locked --only-group swe`).
- **Identity pin and sandbox preparation:** Pins official `SWE-bench/SWE-bench_Verified` commit `78f471bf655a3137…` (`swe-bench-verified@78f471bf655a3137+data-030cfd7f2a704c4c`). BenchEval derives run-owned Inspect and official-evaluator copies from the verified row. The Inspect copy includes per-sample setup recipe `swe-diagnostic-prepare/1`, which verifies `/testbed` differs from `base_commit` only by file mode bits, sets `core.fileMode=false`, mixed-resets HEAD/index, and excludes `/.codex/` so `git diff --cached` exports only agent edits.
- **Model binding and generation checks:** `preflight_swebench_launch` verifies the `model_binding_snapshot` and endpoint before output reservation. After generation, BenchEval binds the `.eval` log and requires positive `eval.model`, `eval.model_base_url`, `ModelEvent`, and setup-script verification before invoking the evaluator.
- **Scoring authority:** Runs `swebench eval <run-owned eval-input>` (Hub aliases such as `verified` are rejected) within the remaining cumulative per-instance wall budget. Only official per-instance `report.json[id]["resolved"]` plus coherent schema-v2 aggregate output decides pass/fail (`empty_patch_ids` is a valid unevaluated model failure; local `verifier.json`/`result.json` have no authority).
- **Proxy note:** If an outbound relay proxy is exported so Inspect's scorer can fetch repo requirements from GitHub, include `127.0.0.1,localhost,::1` in both `no_proxy` and `NO_PROXY` so the loopback shim and bridge stay direct.
- **Retained diagnostic lifecycle proof:** `run-20260914-031954-087120-43b51c96` (`django__django-11099`, `gpt-5.2-2025-12-11-FC` / `codex-cli`, official `resolved`, proof `sha256:a23af3fc…`, registered `completed`, never `passed`). Promotion requires a separate explicit decision.
