# Production Readiness Tiers (vNext v0.3)

> **Role:** Canonical definition of what "production-ready" means for BenchEval and how a benchmark adapter graduates from *software* to *live evidence* to *Production v1*.
> **Source of truth:** [`docs/context/concept-zero.md`](concept-zero.md), [`docs/architecture.md`](../architecture.md) §13 (verification gates), this readiness checklist, and the [`dev-box pilot runbook`](../ops/dev-box-pilot.md). [`docs/context/concept-hld.md`](concept-hld.md) is a historical design ledger only.

BenchEval is an evaluation **control plane**, not a benchmark author. "Production-ready" therefore has three tiers. A benchmark may sit at Tier 0 (software only) indefinitely; it is never promoted to Tier 2 (Production v1) without real live evidence. There is no partial credit.

```text
Tier 0  Phase A — Software          control plane compiles, plans, and gates correctly with NO live deps
Tier 1  Phase B — Live Evidence     ≥1 real instance end-to-end via the benchmark’s native harness (credentials; sandbox when the harness requires it)
Tier 2  Production v1               adapter admitted + live proof + full checklist satisfied
```

## Tier 0 — Phase A: Software (no live dependencies)

**Question answered:** *Does the control plane itself behave correctly, deterministically, and safely with zero network, zero credentials, and zero harness sandbox on the host?*

This tier is fully covered by the single command:

```bash
make check-production-v1        # → ./scripts/check-production-v1.sh
```

`check-production-v1.sh` enforces, with `set -euo pipefail`:

1. Installed `analytics` extra — real PyArrow/DuckDB export round trips cannot silently skip.
2. `scripts/check-domain-coverage.sh` — full test suite green while measuring the complete production package at the configured 80% supporting-evidence floor; the 15 ms planner timing assertion runs separately without coverage instrumentation.
3. `uv run --no-sync ruff check src tests scripts/` and `ruff format --check` — lint + format clean.
4. `shellcheck scripts/*.sh` and `bash -n scripts/*.sh` — shell hygiene.
5. `uv lock --check` — lockfile in sync with `pyproject.toml`.
6. **Executable-adapter count = 5.** `bencheval benchmark list --execution-support executable_adapter --format json` must report exactly: `terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, `cybermetric-500`. The catalog has **11** YAML rows: `5` executable (`cybermetric-500` admitted narrowly for cybersecurity-knowledge MCQ regression/model comparison with `default_slice: smoke-5` and `cybermetric-evaluator-v1`), `3` diagnostic-only (`bfcl-v4-live`, `bfcl-v4-tool-order-v1`, `swe-bench-verified`), and `3` pending (`swe-bench-pro`, `cybergym`, `exploitgym`). Executability is config-declared in [`config/benchmarks.yaml`](../../config/benchmarks.yaml) (`executable: true` + `adapter_id`). `harness_kind` is derived from adapter code, not YAML, so config cannot introduce a behavior-changing harness. Adding a benchmark on an **existing** adapter family can be config-only; a **new** harness family needs a Python adapter, executor wiring, and official score ingestion — not just a YAML flip.
7. **Negative-evidence gate:** `bencheval run no-such-benchmark/smoke-5 ...` must **fail** before subprocess dispatch with a benchmark-not-found error. Research candidates live in docs, not as undeclared YAML executables.

**Passing Tier 0 means:** the configured local software gates passed. It does **not** prove every behavior is correct or that any benchmark result is real. Non-executable benchmarks stay `metadata_only` / `manifest_only`; reports produced without live deps must carry the `adapter_smoke` interpretation label, never `benchmark_native_claim` (architecture §13.1, §15 risk "Harbor unavailable / Docker absent").

## Tier 1 — Phase B: Live Evidence (credentials + native harness)

**Question answered:** *Did at least one real instance run end-to-end through the benchmark’s native harness and produce a valid `EvidenceRecord`?*

Phase B lifts the Tier 0 live blockers. **Expected operator environment:** dev-box-cpu (or equivalent VPS) — not every developer laptop. **Operator procedure:** [`docs/ops/dev-box-pilot.md`](../ops/dev-box-pilot.md). **Host dependencies:** [`docs/roadmap.md`](../roadmap.md) §Live blockers (provider keys; Harbor/Docker for Terminal-Bench; Inspect Evals or the CAIS HLE scripts for those executable model-only paths).

BenchEval does **not** implement a separate Docker orchestration plane. When Terminal-Bench (Harbor) or similar adapters need containers, that isolation is provided by the **official harness/runtime**, not by BenchEval core.

Native agents (`kind: harbor` profiles in `config/agents/*.yaml`) are admitted per demonstrated profile/combination and dispatched through the benchmark adapter and Harbor's official verifier; legacy `external_cli` profiles are scaffold and never launch. An admitted agent does **not** by itself promote a cataloged benchmark to Production v1; promotion still requires the native-harness evidence and checklist below.

Outputs live under `results/` (gitignored): evidence, reports, bundles (`--redaction private` default), and `preflight/*.json` when a step is blocked — **negative evidence**, not a fake pass.

### Peer anchor: the Terminal-Bench `fix-git` pass

The canonical one-instance live-evidence proof for the `terminal-bench-harbor` adapter is the **`fix-git`** instance, the first entry in [`config/slices/terminal-bench-smoke-5.yaml`](../../config/slices/terminal-bench-smoke-5.yaml):

```text
fix-git
overfull-hbox
cobol-modernization
modernize-scientific-stack
log-summary-date-ranges
```

A "Peer TB `fix-git` pass" means: `fix-git` ran through `harbor run --dataset terminal-bench/terminal-bench-2-1 ...` and produced an `EvidenceRecord` whose `native_score`, raw result, stdout/stderr, verifier log, and workspace diff are all present and non-fake. This satisfies architecture §13.1's "native harness invocation ≥1 instance" requirement at the minimum bar. The remaining four instances extend smoke coverage but are **not** required for the single-instance admission floor.

> Reference unit coverage for the `fix-git` command shape: [`tests/test_terminal_bench_harbor.py`](../../tests/test_terminal_bench_harbor.py) asserts the `--include-task-name terminal-bench/fix-git` argument, version-capture fields, and Harbor `--agent module:Class` wiring. These are Tier 0 (software) proofs of the *plumbing*; the Peer pass is the Tier 1 proof of the *live run*.

### Phase B comparison rule

Only treat `bencheval compare` as a **runtime_comparison** when both evidence files share the same `model_id` (architecture §13.3). Harbor agents may bind models differently; if the model axis drifts, `compare` exits with a dual-axis error rather than emitting a misleading runtime-only delta.

## Tier 2 — Production v1: full checklist

**Question answered:** *Is this benchmark adapter ready to be a first-class, publicly-comparable benchmark — evidence complete, versions pinned, caveats labelled, comparison valid?*

A benchmark graduates to **Production v1** only when **all** of the following hold. This is the union of Tier 0 + Tier 1 + the architecture §13 gates, with no waivers.

### A. Catalog state

- [ ] `execution_support` = `executable_adapter` in `config/benchmarks.yaml` (Tier 0 gate currently asserts exactly 5).
- [ ] `adapter_status` flipped to `manifest_available` (not `cataloged` / `adapter_pending` / `unverified`).
- [ ] Cybersecurity benchmarks use the same control-plane contract as other benchmarks. Authorization and environment policy belong to the operator host and the official harness; BenchEval does **not** add a separate policy or confirmation layer.

### B. Adapter admission (architecture §13.1)

- [ ] Native harness invoked on ≥1 real instance (Phase B; for TB the Peer `fix-git` pass).
- [ ] Version capture on every `EvidenceRecord`: benchmark, harness, adapter, runtime, model.
- [ ] Evidence completeness: raw result, stdout, stderr, verifier logs, candidate artifacts, run config.
- [ ] Failure separation: failed attempts written with a failure label, never silently dropped.
- [ ] Cleanup replay: `--cleanup always|on-success` removes transient dirs (`agent-workspace`, `harbor-package`, `hle-datasets-cache`, `materialized-workspace`) **without** deleting evidence; Docker image pruning deliberately **not** owned by BenchEval (external adapters must document it).
- [ ] ≥1 typed slice with instance ids committed under `config/slices/`.
- [ ] Dry-run accuracy: `run --dry-run` plan matches the real envelope (instance count, cost, caveats).
- [ ] Caveat labels attached (e.g. `contaminated_or_legacy` for SWE-bench-family).

### C. Runtime admission (architecture §13.2) — when a runtime CLI is the scaffold

- [ ] Noninteractive launch; version captured; ephemeral workspace + config isolation (no global mutation unless explicitly allowed).
- [ ] Known/controllable network; budget enforcement; failure mapped to standard classes.

### D. Report validity (architecture §13.3)

- [ ] Any model/runtime superiority claim is gated by identical benchmark/slice/adapter/harness version.
- [ ] Failed/invalid attempts reported, not dropped.
- [ ] Interpretation label present: `adapter_smoke` · `rough_regression` · `benchmark_native_claim` · `runtime_comparison` · `model_comparison` · `contaminated_or_legacy` · `defensive_security_only`.

### E. Honest-labelling floor (non-negotiable)

- [ ] **No `benchmark_native_claim` label without a real Phase B run.** Controlled injected-runner tests are diagnostic only: they may exercise local failure/normalization behavior, but cannot satisfy integration, admission, acceptance, security, readiness, or deployment evidence.
- [ ] No statistical-significance claim from smoke/lite slices alone (VETO, architecture §14).
- [ ] No mixing of Calibration / Stretch / selftest tasks into weighted public-benchmark totals.

### Route-scoped Tier-2 operational approval (2026-11-30)

As of 2026-11-30, **route-scoped operational Tier-2** is approved for the four native-harness executable benchmarks (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`), bounded strictly to each ledger's qualified adapter and proven routes:

- **`terminal-bench`:** Harbor adapter on `bytellm` with `claude-code` and `codex-cli` (`fix-git` smoke only; `terminus-2` stays `draft` / diagnostic-only).
- **`gpqa-diamond`:** Inspect adapter on `bytellm` (`smoke` slice: 2 unique samples × 4 epochs = 8/8).
- **`hle`:** CAIS HLE adapter + judge flow on `bytellm` (`smoke` slice: 2 samples + pinned judge).
- **`bfcl-v4`:** BFCL v4 adapter on `bytellm` under the `config/bfcl-v4-supported-models.yaml` allowlist (`smoke-5` plus 200-case canonical non-smoke evidence on the ledger-backed route).

Population bounds always travel with every reported result (§E): smoke slices never license full-benchmark rankings or superiority claims. `cybermetric-500` enters as an admitted Tier-0/Tier-1 executable (`verifier_integrity_label: bencheval`, local `cybermetric-evaluator-v1`, `contamination_risk: high`) and does not claim Tier-2 until its own ledger closes.
