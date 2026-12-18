# BenchEval

BenchEval is a local evaluation control plane for LLM and agent benchmarks. Every run follows one pipeline:

```text
benchmark/slice -> (runtime | agent)? -> model via provider -> evidence
```

BenchEval wraps official benchmark runners, captures exact dataset, runner, model, and runtime provenance, writes append-only `EvidenceRecord` JSONL, and exports offline-verifiable `private_proof_v1` bundles. It never ships a Docker orchestration plane or forks upstream benchmark scorers.

## Current catalog

`config/benchmarks.yaml` defines 11 benchmarks:

- Executable (`5`): `terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, and narrowly admitted `cybermetric-500`.
- Diagnostic only (`3`): `bfcl-v4-live`, `bfcl-v4-tool-order-v1`, and `swe-bench-verified` (`executable: false`; require `--diagnostic` and can never register `passed`).
- Pending (`3`): `swe-bench-pro`, `cybergym`, and `exploitgym` (catalog metadata only).

Admitted runtimes are `claude-code` and `codex-cli` (runtime and agent are mutually exclusive; omit both for model-only benchmarks). `terminus-2` is a `draft` Harbor agent (diagnostic only), and `momo` is a non-executable scaffold. Admitted provider: `bytellm` (`ollama-cloud` stays `draft`). See [docs/roadmap.md](docs/roadmap.md) for live proof records and [docs/context/production-readiness.md](docs/context/production-readiness.md) for Tier 0/1/2 rules.

## Install

Requires Python 3.12 (pinned in `.python-version`) and `uv`.

```bash
uv sync                                                      # core CLI + cybermetric-500
uv sync --extra eval                                         # Inspect Evals + Harbor runners
uv sync --group bfcl                                         # pinned bfcl-eval + audited overrides
uv sync --extra ui                                           # optional loopback operator console
uv sync --dev --extra eval --extra analytics --extra ui      # full contributor gate
```

Wheel installs (`uv tool install bencheval`) bundle public config under `bencheval/_bundled/config/`. Set `BENCHEVAL_HOME` to override the config root. Datasets, container images, and runner caches live on the host, outside this repository.

## Quickstart

```bash
# List executable benchmarks (expect 5)
uv run bencheval list --format json

# Inspect configured runtimes, providers, agents, and models
uv run bencheval catalog runtime list
uv run bencheval catalog provider list
uv run bencheval catalog agent list

# Preflight the exact selection a run would execute
uv run bencheval doctor gpqa-diamond/smoke --model kimi-k2.7-code

# Phase 1 dry-run (prints plan envelope, budgets, and caveats without launching)
uv run bencheval run gpqa-diamond --model kimi-k2.7-code --provider bytellm --dry-run
uv run bencheval run terminal-bench --runtime claude-code --model kimi-k2.7-code --dry-run

# Live run (-y skips the confirmation prompt; bare benchmark names use default_slice)
uv run bencheval run gpqa-diamond --model kimi-k2.7-code --provider bytellm -y
```

## Reports, comparisons, proofs, and console

```bash
# Single-run Markdown report (leads with native score units, protocol settings, and disclosure)
uv run bencheval report results/evidence/run-001.jsonl --output results/reports/run-001.md

# Per-instance comparison (auto mode detects runtime/model/legacy; --mode product allows dual-axis)
uv run bencheval compare results/evidence/base.jsonl results/evidence/cur.jsonl \
  --format md --output results/reports/delta.md

# Offline-verifiable private proof
uv run bencheval proof verify results/proofs/sha256/<digest>
uv run bencheval proof explain results/proofs/sha256/<digest>

# Optional loopback-only local console (127.0.0.1; CLI remains the automation surface)
uv run bencheval ui --no-open
```

## CLI overview

| Group | Commands | Role |
| --- | --- | --- |
| Run & catalog | `list`, `benchmark`, `catalog …`, `run` | Discover catalog entries; plan (`--dry-run`) and run slices (`-y`) |
| Preflight | `doctor` | Plan-aware preflight (`doctor <bench>[/<slice>] --model …`) and legacy host checks; never prints secrets |
| Evidence & proof | `report`, `compare`, `export`, `export-run`, `evidence register\|list`, `proof export\|verify\|explain\|import` | Native-unit reports, paired comparisons, Parquet/DuckDB export, bundles, manifest registry, portable proofs |
| Exposure studies | `study validate\|select\|report\|verify\|protocol\|protocol-verify` | Seeded population selection, deterministic exposure reports, and lock verification |
| Console | `ui` | Single-process loopback NiceGUI interface over the same application operations as the CLI |

## Documentation map

| Document | Owns |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | System architecture, contracts, score validity, console design, and module map |
| [docs/roadmap.md](docs/roadmap.md) | Current release state, live proof ledger, and active or conditional next work |
| [docs/diagrams/README.md](docs/diagrams/README.md) | System, sequence, data-model, lifecycle, and deployment diagrams |
| [docs/context/concept-zero.md](docs/context/concept-zero.md) | Product intent, non-goals, constraints, unacceptable outcomes, and glossary |
| [docs/context/production-readiness.md](docs/context/production-readiness.md) | Tier 0/1/2 admission gates and route-scoped operational Tier-2 scope |
| [docs/api/internal-contracts.md](docs/api/internal-contracts.md) | Python, CLI, evidence, and proof API contracts |
| [docs/api/operator-console-contract.md](docs/api/operator-console-contract.md) | Console DTOs, operations, error model, and loopback security |
| [docs/ops/dev-box-pilot.md](docs/ops/dev-box-pilot.md) | Phase B live pilot runbook on `dev-box-cpu` |
| [docs/ops/benchmarks/README.md](docs/ops/benchmarks/README.md) | Per-benchmark operator guides and host prerequisites |
| [docs/context/README.md](docs/context/README.md) | Active specs, pilot results, external catalog, and git-history archive index |
