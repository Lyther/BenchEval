# Phase B Live Pilot Runbook (`dev-box-cpu`)

Runbook for executing Phase B live proof runs on `dev-box-cpu` (or an equivalent operator host) with real credentials and official benchmark runners. Blocked steps write `results/preflight/*.json` negative evidence rather than fake passes.

BenchEval does not manage Docker. Docker is required on the host only when an official runner (Harbor for Terminal-Bench, or `swebench` for diagnostic SWE-bench Verified) uses containers. See [production-readiness.md](../context/production-readiness.md) for tier rules and [benchmarks/README.md](benchmarks/README.md) for per-benchmark commands.

## Minimum matrix proof

`scripts/run-live-pilot-matrix.sh` targets one minimum proof:

1. `terminal-bench/tier1-one` (`fix-git`; override with `BENCHEVAL_PILOT_TB_SLICE=smoke-5`) on both `claude-code` and `codex-cli` using the same `model_id`.
2. `bencheval compare` succeeds on those two evidence files as a single-axis `runtime_comparison` with `>= 1` shared eligible instance.

`bfcl-v4` is executable outside this matrix (`uv sync --group bfcl`). `swe-bench-verified` stays diagnostic-only (`--diagnostic`, never registers `passed`).

## 1. Host prerequisites

| Requirement | Purpose | Check |
| --- | --- | --- |
| CPython 3.12 (`.python-version`) & `uv` | Control plane and locked deps | `uv python find 3.12 && uv --version` |
| Docker daemon | Harbor Terminal-Bench tasks | `docker info` |
| `harbor` CLI | Terminal-Bench runner | `harbor --version` (or `uv sync --extra eval`) |
| Provider keys in `.env` / env | Live model calls | `bash scripts/verify_auth.sh` |
| Outbound HTTPS to `huggingface.co` (HLE only) | Pinned `cais/hle` snapshot | Export `HTTPS_PROXY`/`NO_PROXY` on proxied hosts |

```bash
uv sync --dev --extra eval --extra analytics
```

Keep all live evidence, reports, raw outputs, and bundles under gitignored `results/`.

## 2. Auth, proxy, and preflight

Verify credentials and proxy routing before launching paid runs:

```bash
# 1. On proxied hosts, export both upper- and lowercase proxy vars and keep loopback direct.
export HTTP_PROXY="http://your-proxy:port"
export HTTPS_PROXY="$HTTP_PROXY"
export NO_PROXY="127.0.0.1,localhost,::1,.internal"
export http_proxy="$HTTP_PROXY"
export https_proxy="$HTTPS_PROXY"
export no_proxy="$NO_PROXY"

# 2. Probe ByteLLM (/v1/messages/count_tokens) or baseline provider /v1/models without secrets in argv.
bash scripts/verify_auth.sh

# 3. Combined pilot check (auth + Harbor + Docker + model env).
scripts/doctor-pilot.sh

# 4. Plan-aware preflight for a specific lane (identical checks run automatically before launch).
uv run bencheval doctor terminal-bench/tier1-one --runtime claude-code --model "${BENCHEVAL_PILOT_MODEL}"
```

When routing through ByteLLM on `127.0.0.1:4000`, keep `127.0.0.1` and `localhost` in `NO_PROXY`. The pilot matrix sets `BENCHEVAL_HARBOR_FORWARD_PROXY=1` (forwarding proxy env via a mode-0600 `--env-file` unlinked after launch) and passes dummy runtime keys into containers while injecting the real ByteLLM key on the host shim (`BENCHEVAL_SHIM_AUTH_TOKEN_ENV`). Set `BENCHEVAL_ANTHROPIC_SYSTEM_ROLE_SHIM=1` if your Anthropic router requires a top-level `system` field.

## 3. Run the pilot matrix

```bash
export BYTELLM_API_KEY='sk-...'
export BYTELLM_BASE_URL='http://127.0.0.1:4000'
export BENCHEVAL_PILOT_MODEL='gpt-5.3-codex-2026-02-24'
export BENCHEVAL_PILOT_CLAUDE_MODEL="${BENCHEVAL_PILOT_MODEL}"
export BENCHEVAL_PILOT_CODEX_MODEL="${BENCHEVAL_PILOT_MODEL}"

# Optional overrides:
export BENCHEVAL_ANTHROPIC_SYSTEM_ROLE_SHIM=1
export BENCHEVAL_SHIM_AUTH_TOKEN_ENV=BYTELLM_PROXY_API_KEY
export BENCHEVAL_CLAUDE_CODE_NPM_REGISTRY='https://registry.npmjs.org/'
export BENCHEVAL_CLAUDE_CODE_ALLOWED_TOOLS='Bash,Read,Write'

./scripts/run-live-pilot-matrix.sh
```

The script writes outputs under `results/{evidence,reports,bundles,compare,preflight,raw}/`. A nonzero benchmark verdict (such as `model_wrong_solution` with `reward == 0.0`) still passes the step when complete eligible native evidence is produced.

### Exit codes and `BENCHEVAL_ALLOW_PREFLIGHT_ONLY`

| Outcome | Default | `BENCHEVAL_ALLOW_PREFLIGHT_ONLY=1` |
| --- | --- | --- |
| Minimum proof met (both TB lanes + valid compare + `>= 1` shared eligible) | `0` | `0` |
| Blocked in preflight (`BLOCKED > 0`), zero execution failures (`FAILED == 0`) | `1` | `0` (preflight-only) |
| Any execution failure (`FAILED > 0`) | `1` | `1` (never waived) |

Leave `BENCHEVAL_ALLOW_PREFLIGHT_ONLY` unset for real Phase B runs.

## 4. Manual one-off run and registration

```bash
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
EVIDENCE="results/evidence/tb-codex-cli-${STAMP}.jsonl"

# Run one lane
uv run bencheval run terminal-bench/tier1-one --runtime codex-cli \
  --model "${BENCHEVAL_PILOT_MODEL}" -y \
  --output "${EVIDENCE}" \
  --artifacts-dir "results/raw/tb-codex-cli-${STAMP}"

# Generate report
uv run bencheval report "${EVIDENCE}" --output "results/reports/tb-codex-cli-${STAMP}.md"

# Extract the generated run_id from evidence JSONL (never substitute the filename tag)
RUN_ID="$(
  jq -esr '
    map(.run_id) | unique |
    if length == 1 then .[0]
    else error("expected exactly one run_id")
    end
  ' "${EVIDENCE}"
)"

# Register in results/manifests/runs.jsonl (verifies exact planned population and identity)
uv run bencheval evidence register \
  --run-id "${RUN_ID}" \
  --benchmark terminal-bench --slice tier1-one --runtime codex-cli \
  --model "${BENCHEVAL_PILOT_MODEL}" \
  --evidence "${EVIDENCE}" \
  --report "results/reports/tb-codex-cli-${STAMP}.md" \
  --status passed \
  --notes "manual one-off on dev-box"
```

If a manual run is blocked before launch (for example, Docker is down), record negative evidence instead:

```bash
uv run python scripts/write_preflight.py \
  --output "results/preflight/tb-codex-cli-${STAMP}.json" \
  --benchmark terminal-bench --slice tier1-one --runtime codex-cli \
  --model "${BENCHEVAL_PILOT_MODEL}" --ok false --reason "docker not available"
```

Compare two runs on the same `model_id`:

```bash
uv run bencheval compare \
  "results/evidence/tb-claude-code-${STAMP}.jsonl" \
  "results/evidence/tb-codex-cli-${STAMP}.jsonl" \
  --format md --output "results/compare/tb-runtime-${STAMP}.md"
```

## 5. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `verify_auth.sh` exits nonzero | Bad key, proxy mismatch, or unreachable router | Check `.env` key and `HTTP_PROXY`/`NO_PROXY` (§2) |
| Harbor doctor fails | `harbor` missing or Docker down | Run `uv sync --extra eval` and verify `docker info` |
| `compare` exits `2` (`dual-axis drift`) | Runtimes ran with different `model_id` values | Set `BENCHEVAL_PILOT_CLAUDE_MODEL` and `_CODEX_MODEL` to the same model ID, or use `--mode product` intentionally |
| `swe-bench-verified` refused | Row is `executable: false` | Pass `--diagnostic` (never registers `passed`) |
| Anthropic router rejects `role=system` | Router expects top-level `system` | Export `BENCHEVAL_ANTHROPIC_SYSTEM_ROLE_SHIM=1` |
| Slow npm installs inside TB container | Default npm registry throttled | Set `BENCHEVAL_CLAUDE_CODE_NPM_REGISTRY` |
| Loopback `403 Forbidden` when proxy is exported | Proxy intercepted `127.0.0.1` / `localhost` | Add `127.0.0.1,localhost,::1` to both `no_proxy` and `NO_PROXY` |
