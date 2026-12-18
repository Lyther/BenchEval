# Production Readiness Tiers

BenchEval separates software verification from live benchmark proof. A benchmark can stay at Tier 0 indefinitely and moves to Tier 2 only when every required gate is backed by retained live evidence.

```text
Tier 0  Software          control plane plans, validates, and gates with zero live deps
Tier 1  Live evidence     >= 1 real instance through the official runner producing valid EvidenceRecord
Tier 2  Production v1     admitted adapter + Tier 1 proof + full checklist closed per benchmark
```

## Tier 0: Software gate

Verified locally and in CI with one command:

```bash
make check-production-v1   # runs scripts/check-production-v1.sh
```

`check-production-v1.sh` enforces:

1. Installed `analytics` extra (`duckdb`, `pyarrow`) so real Parquet/DuckDB export tests never skip.
2. `scripts/check-domain-coverage.sh`: full test suite green with `>= 80%` coverage across `src/bencheval/`, plus an uninstrumented 15 ms planner latency assertion.
3. `ruff check` and `ruff format --check` across `src/`, `tests/`, and `scripts/`.
4. `shellcheck` and `bash -n` on `scripts/*.sh`.
5. `uv lock --check` (lockfile matches `pyproject.toml`).
6. Executable catalog count equals `5` (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, `cybermetric-500`).
7. Negative-evidence gate: `bencheval run no-such-benchmark/smoke-5 ... --dry-run` fails before subprocess launch.

CI additionally runs `uv audit --preview-features audit-command` against the locked dependency graph. Passing Tier 0 proves local software contracts only; it never substitutes for live runner evidence or licenses `benchmark_native_claim`.

## Tier 1: Live evidence

At least one real instance runs end-to-end on an operator host (`dev-box-cpu` or equivalent) with real credentials and the benchmark's official runner, writing a qualified `EvidenceRecord` and official artifacts under gitignored `results/`. A native `model_wrong_solution` (such as Terminal-Bench `reward == 0.0`) still proves Tier 1 when provenance, official verdict, and artifacts are complete. Blocked steps write `results/preflight/*.json` negative evidence.

See [docs/ops/dev-box-pilot.md](../ops/dev-box-pilot.md) for the live runbook. For `terminal-bench`, the minimum Tier-1 anchor is `fix-git` (`config/slices/terminal-bench-tier1-one.yaml`) run through Harbor on both admitted runtimes (`claude-code`, `codex-cli`) with identical `model_id`.

## Tier 2: Production v1 checklist

Every benchmark claiming Tier 2 maintains a ledger under `docs/context/tier2/<benchmark>.md` proving or explicitly marking `not-applicable` every item below. `OperatorOperations.readiness()` reads each ledger's `**Tier-2 decision:**` line at runtime (bundled inside wheels).

### A. Catalog state

- `execution_support == executable_adapter` and `adapter_status == manifest_available` in `config/benchmarks.yaml`.
- Dual-use exploit benchmarks remain excluded in v1; cybersecurity knowledge lanes use the same control-plane contract without a separate policy layer.

### B. Adapter admission

- Real invocation on `>= 1` instance via the official runner (Tier 1).
- Version capture on every row: benchmark, harness, adapter, model, provider, and any runtime or judge.
- Complete artifacts retained: official result, stdout/stderr, verifier logs, run plan, and config.
- Failed attempts recorded with canonical failure classes, never silently dropped.
- Cleanup replay (`--cleanup always|on-success`) removes named transient directories (`agent-workspace`, `harbor-package`, `hle-datasets-cache`, `materialized-workspace`) without removing evidence (`not-applicable` when no BenchEval transient directory exists, as in BFCL).
- Typed slice manifest committed under `config/slices/` and dry-run envelope matches real execution.
- Caveat and contamination labels attached.

### C. Runtime admission (when a runtime CLI is used)

- Noninteractive launch with pinned version capture, isolated workspace/config, honest effective network/history recording, enforced wall budgets, and standard failure mapping.

### D. Report and comparison validity

- Comparisons hold non-varied benchmark, slice, adapter, and harness axes constant, operate on per-instance units only (`ADR-SV-02`), report failed/invalid attempts rather than dropping them, and stamp explicit interpretation labels.

### E. Honest-labeling floor

- No `benchmark_native_claim` without real Tier-1 runs (injected-runner tests are diagnostic only).
- No statistical significance or ranking claims from smoke slices.
- No mixing of calibration, stretch, or selftest tasks into weighted public totals.

## Route-scoped operational Tier-2 status

Approved as of 2026-11-30 on ledger-backed `bytellm` routes, with population bounds always attached:

| Benchmark | Approved scope | Ledger |
| --- | --- | --- |
| `terminal-bench` | Harbor on `bytellm` with `claude-code` and `codex-cli` (`fix-git` smoke; `terminus-2` stays `draft`) | [tier2/terminal-bench.md](tier2/terminal-bench.md) |
| `gpqa-diamond` | Inspect on `bytellm` (`smoke`: 2 unique x 4 epochs) | [tier2/gpqa-diamond.md](tier2/gpqa-diamond.md) |
| `hle` | CAIS scripts + pinned judge on `bytellm` (`smoke`: 2 samples) | [tier2/hle.md](tier2/hle.md) |
| `bfcl-v4` | `bfcl-eval` allowlist on `bytellm` (`smoke-5` + 200-case canonical cohorts) | [tier2/bfcl-v4.md](tier2/bfcl-v4.md) |

`cybermetric-500` holds Tier-0/Tier-1 narrow admission (`verifier_integrity_label: bencheval`, `contamination_risk: high`) and does not claim Tier 2.
