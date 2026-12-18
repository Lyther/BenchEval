# Scripts

| Script | Role |
| --- | --- |
| `check-production-v1.sh` | Tier 0 gate (`make check-production-v1`): checks `duckdb`/`pyarrow`, domain coverage + planner timing, Ruff, ShellCheck, `bash -n`, `uv lock --check`, executable count (`5`), and unknown-benchmark refusal |
| `check-domain-coverage.sh` | Runs the full pytest suite with Coverage.py (`>= 80%` across `src/bencheval/`) plus the uninstrumented 15 ms planner latency test |
| `verify-performance.sh` | Micro-benchmarks for planner, catalog, and comparison hot paths |
| `export-config-bundle.sh` | Copies the public `config/` tree for standalone `BENCHEVAL_HOME` wheel installs |
| `run-live-pilot-matrix.sh` | Phase B Terminal-Bench runtime matrix (`claude-code` vs `codex-cli`); writes `results/preflight/` on blockers and routes ByteLLM auth through the host shim (`BENCHEVAL_ANTHROPIC_SYSTEM_ROLE_SHIM=1` when routers need top-level `system`) |
| `doctor-pilot.sh` | Phase B preflight wrapper: runs `verify_auth.sh` (unless `--no-auth`) then `bencheval doctor --profile pilot` |
| `verify_auth.sh` | Probes ByteLLM (`/v1/messages/count_tokens`) or baseline provider `/v1/models` endpoints via a mode-0600 `mktemp` curl config without printing secrets |
| `write_preflight.py` | Writes a `preflight_v1` JSON negative-evidence file for blocked manual runs |
| `preflight_disk.sh` | Checks free disk space for `results/raw` |
