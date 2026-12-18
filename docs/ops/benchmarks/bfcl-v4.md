# `bfcl-v4` (Berkeley Function Calling Leaderboard v4)

```bash
uv sync --group bfcl
uv run bencheval doctor bfcl-v4/smoke-5 --model gpt-5.2-2025-12-11-FC
uv run bencheval run bfcl-v4/smoke-5 --model gpt-5.2-2025-12-11-FC --provider bytellm --dry-run
uv run bencheval run bfcl-v4/smoke-5 --model gpt-5.2-2025-12-11-FC --provider bytellm -y
```

- **Mode and prerequisites:** Model-only (refuses `--runtime` and `--agent`). Install the repo-owned `bfcl` dependency group (`bfcl-eval==2026.3.23`, `soundfile`, plus audited overrides `datamodel-code-generator==0.84.0` and `filelock==4.3.2`). Control generation threads with `BENCHEVAL_BFCL_NUM_THREADS` (integer `1..48`, default `16`).
- **Identity pins:** `bfcl-v4` verifies nine pinned package data files (`bfcl-v4@bfcl-eval-2026.3.23+data-79bb46df7e8c7d7b`, gorilla commit `6ea57973…`) inside `bfcl_eval` before every launch; drift fails closed.
- **Scoring authority and inference-error reconciliation:** Runs bounded `bfcl generate` then `bfcl evaluate`. Official `BFCL_v4_<category>_score.json` JSONL is sole verdict authority, reconciled against `results/<model>/<group>/BFCL_v4_<category>_result.json` on both exact-id and category runs so caught handler exceptions (`"Error during inference: ..."`) become ineligible `remote_infra_failure` rows instead of false `irrelevance` passes. On single-sample exact-id runs, the known upstream `StatisticsError` in leaderboard latency stdev is accepted only when its exact traceback matches and the score file is coherent.
- **Category aggregates vs exact-case slices:** `bfcl-v4/smoke-5` emits 5 `category_aggregate` rows (`simple_python`, `irrelevance`, `parallel`, `multiple`, `parallel_multiple`). Reports display native case accuracy (`cases`) and exclude category aggregates from `pass^k`, generic binary pass rates, and `bencheval compare` (`ADR-SV-02`). Use exact-case slices (such as `exposure-plumbing-5` or `tool-order-canonical-v1`) for per-instance comparisons.
- **Configured model registration (`--diagnostic`):** Models using `backend_bindings.bfcl.mode: configured` stage a run-owned copy of `bfcl_eval` appending one typed `ModelConfig` entry (`execution/bfcl-registration.json`, `bfcl-eval@2026.3.23+registration-<sha256>`). These runs require `--diagnostic` and never register `passed`.
- **Diagnostic study identities (`bfcl-v4-live`, `bfcl-v4-tool-order-v1`):** Both stay `executable: false` (`--diagnostic` only) with distinct catalog identities. `study select` materializes seeded slices (`config/studies/*.selection.json`), `bfcl-v4-tool-order-v1` stages a run-owned package overlay rotating `function` order only (`study/variant-manifest.json`), and `study report` / `study verify` reproduce locked reports offline.
- **Current proof anchor:** Route-scoped Tier 2 approved on `bytellm` (`run-20260824-045622-854659-a46ae44d`, refresh `run-20260826-083403-019994-e449daac` `sha256:8323f916…0c38bc`, clean-host `run-20260909-054622-852393-b3c7eefe`, plus 200-case canonical cohorts). See [tier2/bfcl-v4.md](../../context/tier2/bfcl-v4.md).
