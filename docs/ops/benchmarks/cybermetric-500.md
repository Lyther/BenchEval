# `cybermetric-500` (CyberMetric-500)

```bash
# Host cache layout:
# <cache>/32759c2fa90274706219e1cf946cadff93da52e3/{CyberMetric-500-v1.json,README.md,LICENSE-2.0.txt}
export BENCHEVAL_CYBERMETRIC_CACHE=/path/to/cybermetric-cache
uv run bencheval doctor cybermetric-500/smoke-5 --model gemini-3-flash-preview
uv run bencheval run cybermetric-500 --model gemini-3-flash-preview --dry-run
uv run bencheval run cybermetric-500 --model gemini-3-flash-preview -y

# Full 500-question comparison slice:
uv run bencheval run cybermetric-500/cybermetric-500-v1 --model gemini-3-flash-preview -y
```

- **Mode and prerequisites:** Model-only (refuses `--runtime` and `--agent`). Needs only core `uv sync` and the host-cached Apache-2.0 snapshot under `BENCHEVAL_CYBERMETRIC_CACHE`. BenchEval never downloads the dataset automatically; missing or altered bytes fail closed before any request.
- **Identity pin:** Pinned to `tihanyin/CyberMetric` commit `32759c2f…`, `CyberMetric-500-v1.json` (`sha256:036747c9…`, byte-identical to GitHub `62cc8a9`) plus `README.md` and `LICENSE-2.0.txt` (`cybermetric-500@32759c2fa9027470+data-036747c989da9f38`). Instance IDs are content-derived (`cybermetric-<16hex>`).
- **Protocol and transport:** Implements pinned `cybermetric-evaluator-v1` (`sha256:d73642a3…`) over direct stdlib `http.client` POSTs to `<confirmed base_url>/chat/completions` (no proxy, no redirects, no generation params, no hidden transport retry). Up to 5 attempts stop on the first regex match (`ANSWER:?\s*([A-D])`). A socket watchdog enforces both per-question and run-total deadlines.
- **Scoring authority and caveats:** Local reimplementation stamped `verifier_integrity_label: "bencheval"` (never `"native"`), `contamination_risk: high`. Five unparseable replies score eligible `model_output_invalid`; HTTP/network errors are ineligible `remote_infra_failure`; deadline cutoffs are ineligible `runtime_budget_exceeded`. Every run retains `cybermetric/attempts/<id>.json` and the attribution files.
- **Current admission and proof:** Narrow Tier-0/Tier-1 executable (`default_slice: smoke-5`, Tier 2 not claimed). Tier-1 proof: `run-20261130-101652-173021-acd16972` (`gemini-3-flash-preview` / `bytellm`, 5/5, proof `sha256:3c565889…871b0b`). Detailed spec: [cybermetric-spec.md](../../context/cybermetric-spec.md).
