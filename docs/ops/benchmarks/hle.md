# `hle` (CAIS Humanity's Last Exam)

```bash
export BENCHEVAL_HLE_HOME=/path/to/centerforaisafety/hle
export HF_TOKEN=hf_...
uv sync --extra eval
uv run bencheval doctor hle/smoke --model kimi-k2.7-code
uv run bencheval run hle --model kimi-k2.7-code --provider bytellm --dry-run
uv run bencheval run hle --model kimi-k2.7-code --provider bytellm -y
```

- **Mode and prerequisites:** Model-only (refuses `--runtime` and `--agent`). Requires a clone of [centerforaisafety/hle](https://github.com/centerforaisafety/hle) at pinned commit `73ae974` under `BENCHEVAL_HLE_HOME`, `HF_TOKEN` authorized for gated `cais/hle`, and HTTPS egress to `huggingface.co` (set `HTTPS_PROXY`/`NO_PROXY` on proxied hosts).
- **Identity and cache isolation:** Pins official `cais/hle` commit `5a81a4c7271a2a2a…` and parquet SHA-256 `6d0ee0602e8aea6b…` (`hle@5a81a4c7271a2a2a+data-6d0ee0602e8aea6b`). BenchEval executes byte-verified copies of the CAIS scripts against a fresh run-owned `HF_DATASETS_CACHE` and re-verifies source and cache hashes after each phase. `BENCHEVAL_HLE_DATASET` may only restate `cais/hle`.
- **Completion budget:** `config/slices/hle-smoke.yaml` declares explicit `budget.max_completion_tokens: 8192`, passed to `run_model_predictions.py --max_completion_tokens` and exposed by `doctor`. Post-launch evidence records `hle_requested_max_completion_tokens`, separate prediction/judge commands, phase flags (`hle_prediction_completed`, `hle_judge_launched`), and response/usage telemetry (empty, non-empty, missing, and at-limit counts).
- **Scoring authority and filename resolution:** The slice pins judge `gpt-5.3-chat-2026-03-03` (Chat Completions `response_format` route). Predictions resolve by colon-preserving effective `api_model` basename (matching CAIS's `hle_{os.path.basename(args.model)}.json`). Only dirfd-pinned `judged_<predictions>.json` inside `hle-work` determines pass/fail; the known 100-row calibration `IndexError` on small slices is accepted only when the harness is captured, all traceback markers match, and every requested row was judged.
- **Compare and proof explain:** Per-instance `bencheval compare` refuses HLE whole-slice rows (`ADR-SV-02`, exit `1`); inspect runs via `bencheval report` or Console `"Inspect protocol diff"`. Run `bencheval proof explain <proof-dir> [--expected sha256:...]` to verify inventoried judged bytes offline and emit text-free JSON (`verified` or `unavailable`).
- **Open route note:** On `dev-box-cpu`, ByteLLM currently serves undated `gpt-5.3-chat` (`HTTP 400` on `gpt-5.3-chat-2026-03-03`). Update the slice pin explicitly or restore the dated alias before running a new live post-`SV2.1` HLE smoke.
- **Current proof anchor:** Route-scoped Tier 2 approved on `bytellm` (`smoke` 2 samples; `run-20260826-135512-189732-203685b9`, proof `sha256:4be3b7cd…f4b62b`; clean-host `run-20260909-073706-188201-02ec6d7d`). See [tier2/hle.md](../../context/tier2/hle.md).
