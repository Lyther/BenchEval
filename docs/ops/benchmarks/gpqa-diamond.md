# `gpqa-diamond` (Inspect Evals)

```bash
uv sync --extra eval
uv run bencheval doctor gpqa-diamond/smoke --model kimi-k2.7-code
uv run bencheval run gpqa-diamond --model kimi-k2.7-code --provider bytellm --dry-run
uv run bencheval run gpqa-diamond --model kimi-k2.7-code --provider bytellm -y
```

- **Mode and prerequisites:** Model-only (refuses `--runtime` and `--agent`; no Docker needed). Requires `inspect-ai==0.3.287`, `inspect-evals>=0.8,<0.9`, and `openai>=3.4.0` (`uv sync --extra eval`).
- **Identity pin:** `config/benchmarks.yaml` pins `inspect-evals` `0.8.0`, eval version `2-B`, and CSV SHA-256 `41d1213cd7a49986…`. Missing cache files download once from the pinned URL; mismatched local bytes fail closed as `runtime_config_drift`. Evidence stamps `gpqa-diamond@inspect-evals-0.8.0+eval-2-B+csv-41d1213cd7a49986`.
- **Model binding:** Inspect model names derive from the provider protocol and confirmed `api_model`. Legacy `BENCHEVAL_INSPECT_MODEL` overrides fail before launch unless they match the derived identity exactly.
- **Scoring authority:** Official Inspect eval logs under `--log-dir`, copied into run-owned `gpqa-official-log.json` with `score_artifact_sha256`. Completeness counts unique requested samples (GPQA defaults to 4 epochs). Emits one `aggregate_slice` row with `native_score` (`correct / total` scored samples, `unique_samples`, `epochs`) and whole-slice `primary_pass`.
- **Compare and proof limits:** Per-instance `bencheval compare` refuses GPQA whole-slice rows (`ADR-SV-02`, exit `1`); inspect each run with `bencheval report`. `bencheval proof verify` verifies GPQA proofs; `bencheval proof explain` currently refuses `gpqa` (exit `1`) until item-and-epoch replay is locked.
- **Current proof anchor:** Route-scoped Tier 2 approved on `bytellm` (`smoke`: 2 unique x 4 epochs = 8/8; `run-20260825-160511-036214-304c2cee`, proof `sha256:aa19d02b…ff0eda`; refresh `run-20261130-072224-911348-f5268d54`). See [tier2/gpqa-diamond.md](../../context/tier2/gpqa-diamond.md).
