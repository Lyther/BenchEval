# `terminal-bench` (Harbor 2.1)

```bash
uv sync --extra eval
uv run bencheval doctor terminal-bench/tier1-one --runtime claude-code --model kimi-k2.7-code
uv run bencheval run terminal-bench --runtime claude-code --model kimi-k2.7-code --provider bytellm --dry-run
uv run bencheval run terminal-bench --runtime claude-code --model kimi-k2.7-code --provider bytellm -y
```

- **Runner and slices:** Harbor `0.17.1` dataset `terminal-bench/terminal-bench-2-1` (Docker required; task images cache on the host). Default slice is `smoke-5`; Tier-1 single-task slice is `tier1-one` (`fix-git`).
- **Runtimes and agents:** Admitted runtimes are `claude-code` (`2.1.235`) and `codex-cli` (`0.148.0`), each launched strictly from `launch.harbor` in `config/runtimes/*.yaml`. `terminus-2` (`2.0.0`, `kind: harbor`) is `draft` and requires `--diagnostic`; `momo` stays a non-executable scaffold. Confirmed actor bindings are retained as `execution/actor-binding.json`.
- **Scoring authority:** Official Harbor trial `verifier_result.rewards["reward"] == 1.0`. Official `reward == 0.0` is a valid `model_wrong_solution`. Missing or mismatched `agent_info.version` fails closed as `runtime_config_drift`.
- **Retrieval audit coverage:** `retrieval_audit.audit_harbor_trial_dir` records `observation_status` (`usable`, `no_agent_material`, `partial_truncated`, `unreadable`). Setup timeouts with no usable agent trajectory, synthetic API error envelopes, unreadable files, or >2 MiB truncated logs stamp `verdict="not_run"` rather than `no_retrieval_observed`, while preserving positive `retrieval_observed` alerts.
- **Host notes:** Provider keys and optional proxy settings travel to Harbor via a mode-0600 `--env-file` unlinked after launch. Harbor Claude uses `ANTHROPIC_CUSTOM_MODEL_OPTION` for non-Anthropic catalog IDs; run with `BENCHEVAL_ANTHROPIC_SYSTEM_ROLE_SHIM=1` when routers reject `messages[].role=system`. Task containers cannot reach a router bound only to `127.0.0.1`.
- **Current proof anchor:** Route-scoped Tier 2 approved on `bytellm` for `claude-code` (`run-20261130-072340-564385-8f9648b3`, reward `1.0`) and `codex-cli` (`run-20261130-081413-964707-5fecfe16`, reward `1.0`) on `fix-git` smoke; see [tier2/terminal-bench.md](../../context/tier2/terminal-bench.md).
