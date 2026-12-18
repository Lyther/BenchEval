# Benchmark Operations Manuals

Operator guides for the 11 catalog rows in `config/benchmarks.yaml`. Datasets, container images, and runner caches live on the operator host (outside this repository).

| Benchmark ID | Status | Mode | Guide / Notes |
| --- | --- | --- | --- |
| `terminal-bench` | Executable (Tier 2 route-scoped) | `--runtime` XOR `--agent` (Harbor 2.1) | [terminal-bench.md](terminal-bench.md) |
| `gpqa-diamond` | Executable (Tier 2 route-scoped) | Model-only (Inspect Evals) | [gpqa-diamond.md](gpqa-diamond.md) |
| `hle` | Executable (Tier 2 route-scoped) | Model-only (CAIS scripts + judge) | [hle.md](hle.md) |
| `bfcl-v4` | Executable (Tier 2 route-scoped) | Model-only (`bfcl-eval`) | [bfcl-v4.md](bfcl-v4.md) |
| `cybermetric-500` | Executable (Tier 0/1 narrow) | Model-only (direct HTTP, local scorer) | [cybermetric-500.md](cybermetric-500.md) |
| `swe-bench-verified` | Diagnostic only (`executable: false`) | `--runtime codex-cli --diagnostic` | [swe-bench-verified.md](swe-bench-verified.md) |
| `bfcl-v4-live` | Diagnostic only (`executable: false`) | Model-only (`--diagnostic`) | Ten-file pinned Live identity; see [bfcl-v4.md](bfcl-v4.md) |
| `bfcl-v4-tool-order-v1` | Diagnostic only (`executable: false`) | Model-only (`--diagnostic`) | Run-owned tool-order overlay; see [bfcl-v4.md](bfcl-v4.md) |
| `swe-bench-pro` | Pending (`metadata_only`) | Harbor (`swebenchpro`) | Cataloged only; needs official task selector |
| `cybergym` | Pending (`metadata_only`) | Official server + PoC submit | Excluded in v1 (dual-use PoC lifecycle) |
| `exploitgym` | Pending (`metadata_only`) | Official ExploitGym CLI | Excluded in v1 (dual-use exploit lifecycle) |

## Common preflight rule

Bare `bencheval run <benchmark>` resolves the executable row's `default_slice` (smoke). Pending rows have no default slice and fail before launch. Preflight any selection before running:

```bash
uv run bencheval doctor <benchmark>[/<slice>] --model <id> [--runtime <id> | --agent <id>] [--provider <id>] [--diagnostic]
```

Every real run repeats the same preflight checks before reserving output paths. Dependency install recipes (`uv sync --extra eval`, `uv sync --group bfcl`) require a BenchEval checkout at its `uv.lock`; wheel installs and `BENCHEVAL_HOME` bundles can plan and preflight only.
