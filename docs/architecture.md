# Architecture & Decisions

> **Accepted baseline** · Local control plane, [product intent](context/concept-zero.md), route-specific admissions and §23 config-first execution through CF3. The [roadmap](roadmap.md) records implementation status.
> **Converged direction · 2026-12-17** · [§25](#25-score-validity-proposal) explains measured scores, their denominators and conditions. `ADR-SV-02` (aggregate comparison refusal) and `ADR-SV-05` (retiring Axis 5's causal estimator in favor of bounded disclosure and controlled studies) are **ACCEPTED** by owner decision (2026-12-17); `SV0`–`SV2` are **IMPLEMENTED** on `feat/score-validity` (unpushed); `SV-R1`–`SV-R3` remain conditional research. No new benchmark admission or promotion is implied.
> **Supersedes:** vNext v0.2 (ACCEPTED 2026-05-29, Core-first) — preserved as `legacy_static` context only.
> **Operator contract / product SoT:** root [`README.md`](../README.md), this file, and [`docs/api/internal-contracts.md`](api/internal-contracts.md). [`docs/context/concept-zero.md`](context/concept-zero.md) owns product intent and constraints. [`docs/context/concept-hld.md`](context/concept-hld.md) is a **historical design ledger**, not live CLI instructions.
> **Scope:** Defined canonical/fresh/derived benchmark populations → (runtime XOR agent)? → model via provider → native evidence, private proof, and bounded exposure studies.

## 0. Product Principles

1. **Simple spine.** Product path is `benchmark → (runtime|agent)? → model → evidence`. Runtime and agent are mutually exclusive axes; omit both for the executable model-only paths (GPQA/HLE/BFCL). A cataloged agent scaffold is not executable until separately admitted.
2. **Defined benchmarks only.** Live execution is limited to config-declared executable adapters.
3. **Official-first execution.** Prefer official distributions, runners, and scorers. BenchEval normalizes evidence; it does not reimplement benchmark semantics unless upstream has no usable feedback path (then label it as fallback).
4. **Config-first expansion.** New slices/models/providers on a supported protocol and runtime/agent profiles on an existing driver are YAML/manifest work for the user. A new protocol may need one adapter implementation, not a source patch per model/profile. Registry loading alone does not satisfy this requirement; §23 closes the current execution gaps.
5. **Runtime-owned environments.** Benchmarks and selected runtimes own sandboxes/containers. BenchEval does not ship a separate Docker plane.
6. **Evidence over claims.** Reports preserve native artifacts and caveats; smoke ≠ full benchmark claim; green tests are not live proof.
7. **One truth, two entry points.** The CLI remains stable automation; the implemented local browser console calls the same typed application operations and never parses CLI stdout or owns scoring/storage semantics.
8. **Dependence, not accusation.** Exposure studies preserve canonical and candidate native scores and measure benchmark-specific dependence. They never certify a model clean, infer provider intent, or emit a universal decontaminated score.
9. **No hidden harness.** `network_policy` remains requested plan intent. Effective access is captured from the concrete official launch; BenchEval does not patch runtimes/scorers or maintain an egress allow-list.
10. **One variant before a framework.** BFCL Live is the first freshness contrast and one balanced BFCL tool-order permutation is the first paired representation study. A generic transform platform is forbidden until a second admitted family proves the abstraction.

### 0.1 Concept traceability

- `G-01` / `G-02` official execution and provenance drive AR-01–AR-06 and AR-16: adapters own preflight, official authority, exact-byte retention, and typed failure separation.
- `G-03` controlled comparison drives AR-07; only a shared eligible population with constant non-varied axes can produce a valid headline.
- `G-04` durable evidence and `C-06` permanent local retention drive AR-12 and AR-14: `private_proof_v1` is offline-verifiable and has no delete lifecycle.
- `G-05` SWE diagnostic-first and `N-06` no implicit promotion drive §18.1: a real diagnostic remains ineligible for `passed` until a later product decision.
- `G-06` benchmark-specific readiness drives AR-09 and the Tier-2 ledgers.
- `C-01` / `C-02` keep one Python CLI and the runtime-XOR-agent spine. `C-03` keeps credentials environment-only. `C-04` keeps substitute proof diagnostic. `C-05` defines the narrow human-intervention boundary.
- `N-01`–`N-05` exclude hard-dollar control, MOMO admission, dual-use execution, service/storage expansion, and smoke-derived superiority claims from v1.
- `G-07` / `G-08` add complete local-console coverage and CLI/UI parity. `C-07` keeps the console loopback-only; `C-08` keeps UI state and DTOs non-authoritative.
- `G-09` / `G-12` and `C-11` add exposure studies without changing native scores: source/candidate relation, fidelity, verifier, access, freshness, and interpretation remain separate evidence.
- `G-10` and `C-09` separate effective access from plan-time `network_policy`; model-only, official Inspect-restricted, and Harbor-uncontrolled paths must not collapse to one label.
- `G-11`, `C-10`, `C-12`, and `C-13` select BFCL Live then a diagnostic balanced tool-order study for the current frontier API pool, preserving official execution/scoring logic with only C-10's bound registration exception and no statistical claim from smoke.
- `N-07`–`N-10` exclude clean/cheating verdicts, generic transformation infrastructure, custom runtime/network controls, controlled training labs, and direct contamination estimates from unpaired populations.
- `G-13`–`G-15`, `C-14`, and `Q-19`–`Q-22` drive §23 / CF: config-to-native binding, a genuinely scored agent path, and reproducible supported-host onboarding. The clarified `C-10` allows only a declared registration-metadata delta, not changed execution/scoring logic.
- `G-SV01`–`G-SV03`, `C-SV01`–`C-SV02` and `Q-SV01`–`Q-SV07` map to §25. Native measurement, comparative validity and evidence about the cause of a difference are separate decisions.

## 1. Product Shape (v1)

BenchEval is a thin evaluation control plane:

> Given a **defined** benchmark (or slice), an optional runtime XOR agent, a provider-bound model, what happened, how expensive was it, and what evidence supports the result?

```text
benchmark/slice  →  (runtime | agent)?  →  model via provider  →  EvidenceRecord + artifacts
```

**Tier-0 executable software (gate count = 5):** `terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, and narrowly admitted `cybermetric-500`. Catalog keeps `bfcl-v4-live`, `bfcl-v4-tool-order-v1`, and `swe-bench-verified` as diagnostic-only (`executable: false`, ineligible for `passed` or auto-promotion), plus `swe-bench-pro`, `cybergym`, and `exploitgym` as `adapter_pending`.

**Live-proof & Tier-2 status (2026-11-30):** `terminal-bench`, `gpqa-diamond`, `hle`, and `bfcl-v4` hold Tier-1 proofs and **approved route-scoped operational Tier-2** on their ledger-backed `bytellm` routes (plus Harbor CLI runtimes `claude-code`/`codex-cli` for `terminal-bench`), with smoke population limits explicitly attached. `cybermetric-500` holds Tier-0/Tier-1 admission (`verifier_integrity_label: bencheval` on scored outcomes under local `cybermetric-evaluator-v1`, never `native`), not Tier-2. `swe-bench-verified` remains non-executable and diagnostic-only.

At `954fef4`, configuration contains 11 benchmark rows, 41 model metadata entries, two runtime profiles and two provider profiles. `claude-code` and `codex-cli` have admitted runtime paths. `bytellm` is the admitted route. `ollama-cloud` and `terminus-2` are draft, and no external CLI agent is admitted. `momo` remains a discoverable scaffold and must fail before output reservation or launch. `PR #29` stays closed unmerged (exploratory branches preserved offline); QA-accepted `chore/ci-audit-and-planner-cache` (`6437fc2`) and `fix/core-scoring-integrity` (`23f6ddc`) are `SV0.1` integration prerequisites. Verify each combination independently of catalog presence.

**Implemented operator surface:** `bencheval ui` starts one loopback-only Python process and opens an optional browser console. It covers catalog, Run Builder, doctor/preflight, one active run session, validated run/evidence history, report/compare/export, private proofs, and readiness. It does not expose a public HTTP API, remote bind, credential editor, database, durable queue, or UI-only product behavior.

**Existing exposure studies.** The BFCL Live contrast and tool-order pair have distinct diagnostic identities, report and proof replay, and a scoped console view released with X4. The [December pilot](context/anti-pollution-evaluation-results-20261207.md) added bounded diagnostic experiments. A transformation working mechanically gives no assurance of equivalent difficulty or grader coverage. See §25.6 for what would justify a stronger claim.

## 2. Identity axes

```text
benchmark_id / slice_id  = what is being evaluated
model_id / provider_id   = model + how it is reached
runtime_id XOR agent_id  = optional scaffold (never both; both null = model-only)
adapter_id = BenchEval adapter selected by config
harness_kind = derived run-plan/evidence metadata declared by the adapter, not benchmark YAML
```

CLI: `bencheval run <bench>/<slice> --model <id> [--runtime|--agent] [--provider bytellm]`. `--dry-run` = phase 1 only; `-y` skips the continue prompt.

## 3. System Diagram

Full layered set: **[`docs/diagrams/`](diagrams/README.md)** — start at [system overview](diagrams/system-overview.md).

```mermaid
flowchart LR
    U[User CLI] --> APP[Typed application operations]
    UI[Local browser console<br/>IMPLEMENTED] -. loopback .-> APP
    APP --> BP[Run Planner]
    BR[Executable benchmarks] --> BP
    SM[Slice manifests] --> BP
    MR[Model registry] --> BP
    PR[Provider registry] --> BP
    RR[Runtime registry] --> BP
    AG[Agent registry] --> BP

    BP --> PF[Preflight / Doctor]
    PF --> AD[Adapter dispatcher]

    AD --> A1[TB / Harbor]
    AD --> A2[GPQA / Inspect Evals]
    AD --> A3[HLE / CAIS scripts]
    AD --> A4[BFCL / bfcl-eval]
    AD --> A5[SWE diagnostic, demoted]
    AD --> A6[External agent scaffold]

    A1 --> EN[Evidence normalizer]
    A2 --> EN
    A3 --> EN
    A4 --> EN
    A5 --> EN
    A6 --> EN
    EN --> ES[Evidence store]
    ES --> CP[Compare / Report / Export]
    STM[Exposure study manifests] --> XS[Study validator / report]
    ES --> XS
    BFM[BFCL Live / tool-order materializer] --> A4
    STM --> BFM
    XS --> CP
```

## 4. Stack Selection

| Component | Choice | Rationale |
|-----------|--------|-----------|
| Language | **Python 3.12** | Already set; matches Inspect ecosystem. |
| Package manager | **`uv`** | Already set (`pyproject.toml`). |
| Build backend | **hatchling** | Already set. |
| Config format | **YAML** | Human-diffable, lintable, versioned. `config/*.yaml`. |
| Validation | **Pydantic v2** | Already in deps. Used for `BenchmarkContract`, `SliceManifest`, `RuntimeProfile`, `ModelProfile`, extended `EvidenceRecord`. `frozen=True, extra="forbid"` per repo convention. |
| CLI | **argparse** (`bencheval` entrypoint) | Already set; extend `cli.py`, don't replace. |
| Local browser UI | **NiceGUI 3.x** (`ui` optional extra, IMPLEMENTED) | Python/backend-first, single local process, browser display and real-browser test support. Loopback only; CLI remains stable automation. |
| Evidence store | **JSONL** (primary) + **Parquet/DuckDB** (analytics) | JSONL now; DuckDB/Parquet via existing `analytics` extra (`duckdb`, `pyarrow`) and `export.py`. **No database** — this is a CLI tool. |
| Exposure study definition | **Typed YAML + retained JSON manifests** | Implemented for the two BFCL studies; canonical JSON bytes and SHA-256 bind population/transform. No registry service or DSL. |
| Exposure analysis | **Existing Python/statistics spine** | Raw counts, native rates, directional flips, and bounded uncertainty are implemented; no new analytics dependency is selected. |
| Harness adapters | **External binaries, not vendored** | Harbor = external CLI (`uv tool install harbor`) and may use Docker internally; Inspect = optional `eval` extra; native/external-command = subprocess. Core library stays dependency-light (no `eval` requirement for core). |
| Orchestration (heavy) | **Inspect AI** (optional `eval` extra) + **Harbor** (external) | Provider abstraction + sandbox; never reimplement benchmark semantics. |
| Sandbox ownership | **Runtime-owned** | BenchEval does not ship a Docker plane. Official benchmark runtimes own containers/images when they require them. |
| Terminal/verifier-heavy | **Harbor or external command profiles** | Optional E2 paths; not mandatory for all tasks. |
| Testing | **pytest** | Already set. |
| Lint | **ruff** (E/F/I/W, line 100) | Already set. Type-check via ruff; no pyright in repo. |
| Secret store | **`.env` only** | `config/models.yaml` must stay non-secret (AGENTS.md rule). |

## 5. Component Responsibilities

| Component | Responsibility | Status | Module(s) |
|---|---|---|---|
| Benchmark Registry | Catalog runnable benchmarks, adapters, source, license, native harness, metrics, caveats. | **Implemented:** `benchmark_registry.py` + `config/benchmarks.yaml` (**11** product entries, **5** executable); BFCL Live/tool-order and SWE Verified remain diagnostic only. | `benchmark_registry.py` |
| Slice Manifest Registry | Typed `smoke`/`lite`/`full`/`custom` instance lists with budget + labels. | Product slices keep instance ids inline; `manifest.py` remains for optional large/generated external lists. | `manifest.py` (+ `slice_manifest.py`) |
| Model Registry | Model identity, provider, pricing, context limits, version capture. | **Implemented:** `config/models.yaml` + `pricing/` + model registry/types. | `model_registry.py`, `models.py`, `pricing.py` |
| Runtime Registry | Admitted runtimes (`claude-code`, `codex-cli`) + capability metadata. | `runtime_registry.py` + `config/runtimes/*.yaml`. | `runtime_registry.py` |
| Agent Registry | Catalog agent scaffolds and their admission state; only `admitted` profiles may enter a plan. MOMO is currently `scaffold`. | `agent_registry.py` + `config/agents/*.yaml`. | `agent_registry.py` |
| Provider Registry | Provider metadata and credential-name/endpoint resolution. | Loader and OpenAI-compatible resolver exist; the Ollama profile and adapter-specific naming remain inconsistent. Config admission is not compatibility or live proof; CF1 closes this. | `provider_registry.py` |
| Run Planner | Build `RunPlan` from benchmark + slice + model + (runtime\|agent) + provider. | `benchmark_plan.py` (phase 1 of `run`). | `benchmark_plan.py` |
| Preflight / Doctor | Runtime/provider env checks before live runs (never prints secrets). | `doctor.py`. | `doctor.py` |
| Materialization Manager | Cleanup policy + adapter-owned ephemeral dirs. | `lifecycle.py` (`CleanupPolicy`); adapters own workspace layout. | `lifecycle.py` |
| Adapter Dispatcher | Route plan → adapter (runtime XOR agent XOR model-only). | `control_plane_executor.py`. | `control_plane_executor.py` |
| Adapters | Harbor TB, GPQA, HLE, BFCL, and narrow CyberMetric-500; the SWE diagnostic module remains non-executable; SWE-Pro / ExploitGym / CyberGym are pending. | Tier-0 executable set in YAML. | `terminal_bench_harbor.py`, `gpqa_adapter.py`, `hle_adapter.py`, `bfcl_native_adapter.py`, `cybermetric_adapter.py`; the SWE diagnostic module and pending adapter modules |
| Evidence Normalizer | Convert native output → `EvidenceRecord`. | `evidence.py`. | `evidence.py` |
| Evidence Store | Evidence JSONL + optional Parquet/DuckDB export. | `evidence.py`, `export.py`. | as listed |
| Compare/Report/Export | Markdown/JSON reports + cross-run comparisons + run bundles. | `report.py`, `evidence_compare.py`, `export.py`, `run_bundle.py`. | as listed |
| Effective Access Evidence | Validate and project the concrete official launch's control source, egress, repository history, and optional retrieval audit; never infer them from `network_policy`. | **Implemented foundation:** model-only and Harbor facts are launch-derived. SWE remains unknown because its shared post-run Compose pathname does not bind the bytes used at launch; a future run-isolated or launch-time binding is required before stamping blocked. | `access_evidence.py`, additive `domain.py` / `evidence.py` fields, adapter capture sites |
| Exposure Study Registry | Load closed study YAML, bind canonical/candidate identities and population rules, and reject unsupported relation/analysis combinations. | **Implemented foundation:** the two initial manifest kinds and population/analysis contracts load and hash deterministically; the BFCL tool-order identity binds the source pin, study/transform/seed, exact source mapping, and derived-data digest. | `exposure_study.py`, `identity_strings.py`, `config/studies/*.yaml` |
| BFCL Study Materializer | Create a run-scoped package-data overlay for one deterministic tool-order transform; it never scores or mutates the installed distribution. | **Implemented for X3:** source mapping, overlay checks, and retained derived files. Registration composition in §23 is not implemented. | `bfcl_study.py`, existing `bfcl_native_adapter.py` lifecycle |
| Exposure Report | Read-only validation and rendering of unpaired freshness contrasts or paired representation studies; preserve native metrics and explicit non-claims. | **Implemented foundation:** `study validate\|report\|verify`, deterministic `exposure-report-v1` JSON plus Markdown projection, raw-only smoke gate, and `exposure-study-lock-v1` reproduction from two verified proofs. Console projection remains X4.1. | `exposure_report.py`, `stats.py`, application/UI projections |
| Repeat Protocol | Freeze a blocked, anchor/repeat-controlled protocol over a separately versioned population, and reproduce its report from one private proof per run. | **Implemented and accepted for X6.3, uncharged:** `study protocol\|protocol-verify`, block partition and balanced schedule identity, exactly counted randomization test, frozen observable interval, and `exposure-protocol-lock-v1` reproduction from 120 verified proofs. No paid execution is authorized. | `exposure_protocol.py`, `exposure_repeat.py`, `proof_bundle.py` |
| Operator Console | Feature-complete local UI over typed application operations and canonical stores. | **IMPLEMENTED:** all operator pages/actions; browser/scale/accessibility hardening continues. | `application/` and `ui/` packages in §20 |

## 6. Execution Profiles

Live product paths use upstream-owned harnesses: Harbor/Docker for Terminal-Bench, Inspect Evals for GPQA, the CAIS scripts for HLE, and `bfcl-eval` for BFCL. Historical E0–E4 labels below are planning vocabulary only — Inspect and `bfcl-eval` are benchmark harnesses, not admitted product runtimes.

| Profile | Name | Used for | Notes |
|---------|------|----------|-------|
| E0 | Model-only / API | Official model-only benchmark harness | GPQA / HLE / BFCL; CyberMetric-500 (in-process chat-completions on the confirmed route, `backend: local`, both wall envelopes enforced as absolute deadlines, diagnostic-only until admitted) |
| E1 | Runtime sandbox | Coding / repo tests under admitted runtime | Runtime-owned |
| E2 | Terminal / harness sandbox | Terminal, multi-step verifier-heavy | Harbor for TB; harness-owned |
| E3 | Calibration external | Public micro-slices | Adapter-backed; never Core-weighted |
| E4 | Stretch sandbox | Expensive official-harness runs | Explicit review; research unless admitted |

Dry-run planning reports `requires_harbor` / `requires_sandbox` when needed. Those flags are operator preflight signals, not a BenchEval-owned Docker plane. `recommended_profile` is catalog planning vocabulary: E3 does not itself imply a sandbox, while E4 does. New evidence normalizes the concrete launch to E0 (model-only), E1 (non-Harbor sandbox), or E2 (Harbor); E3/E4 remain valid when reading historical evidence.

`RunPlan.network_policy` remains a requested runtime/benchmark condition and a runtime-config hash input. It is not evidence that model-visible egress was blocked or allowed. Exposure-capable attempts separately capture the effective official access-control source, egress result, and repository-history state. Historical rows keep these fields absent; absence means unknown/legacy, never unrestricted or safe by inference.

## 7. Data Contracts

### 7.1 Benchmark Contract (`config/benchmarks.yaml`)

Existing product YAML registry is the authoritative catalog (**11** entries; **5** Tier-0 executable). Schema: `BenchmarkCatalog`/`BenchmarkEntry` in `benchmark_registry.py` (Pydantic, `frozen=True, extra="forbid"`). Fields: id, name, aliases, category, tier (`calibration`/`stretch`/`reference_only`), adapter_status (`cataloged`/`adapter_pending`/`manifest_available`/`unverified`), recommended_backend, recommended_profile, task_count, public_indexed, contamination_risk, single_mode_required, source_url, notes, `default_slice`, `adapter_id`, and `executable`. Ops manuals: `docs/ops/benchmarks/`. `harness_kind` is deliberately **not** configurable in benchmark YAML: the adapter implementation declares the official runner kind used for planning and evidence metadata. New harness families need a Python adapter + executor wiring + official score ingestion; config-only expansion applies when reusing an existing adapter family.

### 7.2 Slice Manifest (new typed layer)

```yaml
schema_version: "0.1"
slice:
  id: "swe-bench-verified-smoke-10"
  benchmark_id: "swe-bench-verified"
  purpose: "adapter_smoke"           # adapter_smoke | rough_regression | benchmark_native_claim | runtime_comparison | model_comparison
  selection_policy: "fixed_instance_ids"
  instances:
    - django__django-11099
    - sympy__sympy-18087
  valid_for: ["adapter_smoke", "rough_regression"]
  invalid_for: ["model_comparison"]
budget:
  max_instances: 10
  max_wall_clock_sec_per_instance: 900
  max_total_cost_usd: 50
labels:
  contamination_warning: true
  public_benchmark: true
```

Product slice YAML keeps small fixed instance lists inline. Large generated manifests can still use `instances_source`, but no product benchmark depends on a separate `*-smoke.txt` file.

### 7.3 Runtime Profile (`config/runtimes/<id>.yaml`)

Per HLD §6.2. Pydantic `RuntimeProfile`: id, kind, display_name, lifecycle, supported_platforms, supported_harnesses, model_binding, launch (command_template, working_dir_policy, env vars, timeout), capabilities, safety (network_default, workspace_boundary, forbidden_features), versioning (version_command, config_hash_inputs). **Admitted profiles now:** `claude-code`, `codex-cli`. Agent profiles live under `config/agents/` and carry a closed `scaffold | draft | admitted` state; MOMO is `scaffold` and non-executable. Providers live under `config/providers/` (`bytellm`, `ollama-cloud`).

### 7.4 EvidenceRecord v0.3 — additive extension (no breaking change)

`EvidenceRecord` is a **public export** (AGENTS.md fact). v0.3 **extends, does not restructure**, the v0.2 flat schema. New optional fields (default to keep v0.2 rows valid):

```python
class EvidenceRecord(BaseModel):
    # --- v0.2 (unchanged, frozen contract) ---
    run_id, task_id, model_id, execution_profile, backend
    primary_pass, partial_score, cost_usd, latency_sec
    failure_labels, artifact_paths, verifier_log_path, adapter_metadata, created_at
    # --- v0.3 additive (optional, default empty/None) ---
    benchmark_id: str | None = None
    benchmark_version: str | None = None
    slice_id: str | None = None
    adapter_id: str | None = None
    harness_kind: str | None = None
    harness_version: str | None = None
    runtime_id: str | None = None
    runtime_version: str | None = None
    runtime_kind: str | None = None
    runtime_config_hash: str | None = None
    agent_id: str | None = None
    provider_id: str | None = None
    provider_config_hash: str | None = None
    judge_model_id: str | None = None
    instance_id: str | None = None
    steps: int | None = None
    token_usage: dict[str, int] | None = None
    native_score: dict[str, JsonValue] | None = None
    normalized_score: float | None = None
    contamination_label: str | None = None
    reward_hack_risk_label: str | None = None
    verifier_integrity_label: str | None = None
    cleanup_result: str | None = None
    interpretation_label: str | None = None  # adapter_smoke | rough_regression | ...
    failure_class: str | None = None
    attempt_validity: str | None = None  # valid | invalid
    invalid_reason: str | None = None
    counts_toward_pass_at_k: bool | None = None
    physical_launch_id: str | None = None
    logical_attempt_number: int | None = None
    runtime_output_cap: int | None = None
```

Nested `run`/`model`/`runtime`/`attempt`/`artifacts`/`integrity` blocks from HLD §9.3 are **not** adopted as the on-disk shape (would break v0.2 readers); they remain a *report projection* only.

### 7.5 Exposure evidence and study manifests (IN PROGRESS)

The existing flat `EvidenceRecord` remains additive. Exposure phase E1 adds optional closed values; v0.2/v0.3 rows with all four absent continue to parse:

```python
access_control_source: (
    "not_applicable" | "official_default" | "official_profile" | "none" | "unknown" | None
)
egress_control: "not_applicable" | "blocked" | "restricted" | "uncontrolled" | "unknown" | None
repository_history: (
    "not_applicable" | "future_history_removed" | "full_history_present" | "unknown" | None
)
retrieval_audit: "not_run" | "no_retrieval_observed" | "retrieval_observed" | None
```

These fields describe the concrete attempt, not the benchmark in general. An adapter may stamp a non-unknown state only from the official launch contract or a retained effective configuration. It may never translate `network_policy` directly. Model-only calls stamp all three access-control fields `not_applicable`; the provider route remains ordinary provenance. Pinned Inspect SWE may stamp official blocked egress only when the generated/effective sandbox configuration is retained. Harbor stamps `none` plus `uncontrolled` until its official runner can prove otherwise. `retrieval_audit` is independent and never changes `primary_pass`, `attempt_validity`, or native score.

`config/studies/*.yaml` introduces one small closed `ExposureStudyManifest`:

- stable study id and schema version;
- `freshness_contrast` or `representation_pair` kind;
- canonical and candidate benchmark/slice ids plus each side's plumbing `smoke_slice_id`;
- relation class (`fresh_parallel` for BFCL Live, `representation_equivalent` for tool order);
- comparison mode (`stratified_unpaired` or `paired_by_source_instance`);
- required constant axes and eligible-population rules;
- declared strata or source-instance mapping requirements;
- permitted interpretation and explicit forbidden claims; and
- expected variant/materialization contract when applicable.

The YAML is configuration, not evidence. At execution/report time it is canonicalized and hashed; the exact bytes plus resolved identities are retained in proof. The generated BFCL `variant-manifest.json` additionally records source identity/digest, transform id/version, deterministic balance algorithm, source instance id, canonical tool-name order, derived order, derived data digest, and unchanged producer/scorer digest. It contains no model output or score.

BFCL Live uses a separate `bfcl-v4-live` catalog identity built from the ten pinned Live files. `bfcl-v4-tool-order-v1` uses a new derived-data identity that binds the canonical BFCL identity, transform version, study-manifest digest, and derived-file digest. Both rows stay `executable: false` and run only through the existing diagnostic gate until a future admission decision; neither can inherit the registered `bfcl-v4` Tier-1 status.

## 8. Adapter Rule

Adapters **prefer native harnesses**. Product v1 allowed shapes:

1. **Native wrapper** — call the official runner/scorer, parse its result files, and preserve raw artifacts (GPQA/HLE/BFCL today; future adapters must meet the same bar).
2. **Harbor wrapper** — Harbor-native terminal tasks (Terminal-Bench 2.1).
3. **Agent integration** — current `external_agent_adapter.py` retains non-authoritative scaffold mechanics. CF2 selects Harbor's existing native agent interface and official verifier for the first scored profile; no agent is admitted by this design document.
4. **Diagnostic derived-data wrapper** — stage declared source-bound data for an unchanged official runner/scorer under a distinct benchmark identity. The first and only selected case is BFCL tool-declaration order; it cannot register as the canonical benchmark.

Deferred / not product: Inspect-as-runtime wrappers. Compatibility shims must be explicitly labeled `adapter_smoke`.

**Forbidden:** copying public benchmark instances into custom Core tasks and treating them as BenchEval-native; mutating an installed benchmark distribution in place; patching an official runner/scorer while retaining its identity; or using a general transform/plugin engine before a second family earns it.

### 8.1 Official lifecycle contract

Every adapter family has an explicit, code-owned lifecycle. Configuration selects a declared adapter; it never supplies executable code or scoring semantics.

```text
resolve typed slice and immutable identities
  → preflight and fail-before-charge checks
  → resolve and retain the effective official access configuration
  → reserve run/evidence/artifact ownership
  → invoke the pinned official generator or harness
  → invoke the pinned official evaluator/judge when generation alone is not authoritative
  → bind the exact official result to the requested instance(s)
  → normalize native metrics and provenance into EvidenceRecord
  → verify retained artifact identity, clean transient state, register only qualified evidence
```

The console preflight route follows the derived official harness: generic Inspect for GPQA, Harbor plus Docker for Terminal-Bench, pinned package data for BFCL, the official checkout/dependencies/gated-token boundary for HLE, and Inspect-generation plus Docker and the pinned evaluator group for the SWE diagnostic. Charged confirmation fingerprints bind both the canonical plan and the normalized evidence/artifact output selections; launch rechecks those bytes and rejects any symlink component before the executor is called.

Exit status, stdout, model self-report, and adapter-invented verdict files never become scoring authority when the upstream benchmark defines an official report. Multi-phase adapters share one cumulative run envelope. A demoted adapter may run only as explicitly labeled diagnostic evidence; diagnostic evidence cannot register `passed`.

For a derived BFCL run, the adapter additionally verifies an exclusive run-owned package overlay before launch and after scoring. The existing data-only route preserves every official Python/config/scorer byte. The proposed §23 registration route permits one separately recorded model-registration-file delta, identical on all arms; handler/generator/scorer bytes remain pinned and only independently declared candidate data may otherwise differ. The installed distribution is read-only input and is never restored after mutation because it is never mutated.

Current official authority boundaries:

| Benchmark | Generation / execution | Sole scoring authority |
|---|---|---|
| Terminal-Bench | Harbor dataset `terminal-bench/terminal-bench-2-1` | Harbor trial `verifier_result.rewards["reward"]` |
| GPQA Diamond | Inspect Evals `inspect_evals/gpqa_diamond` | successful Inspect eval log accuracy |
| HLE | official CAIS prediction then judge scripts | exact run-owned judged artifact |
| BFCL v4 | `bfcl generate` then `bfcl evaluate` | official `BFCL_v4_<category>_score.json` JSONL |
| SWE-bench Verified (demoted) | locked Inspect Evals + Inspect SWE generation, then official SWE-bench evaluator | executed instance: official `report.json` boolean `resolved`; official `empty_patch_ids` is a valid unevaluated model failure. Local `verifier.json`/`result.json` has no authority |

The authority boundary extends through retention (AR-16), not only parsing. GPQA copies the exact scored Inspect-log bytes into the owned direct-child `gpqa-official-log.json` while the scored descriptor is held, stamps `score_artifact_sha256`, and points `verifier_log_path` at that copy. A later pathname or hardlink swap of the original Inspect log must not change what private proof contains.

### 8.2 Expansion rule

The selected architecture is **explicit adapters over a shared control-plane spine**. Two alternatives were rejected:

- a generic benchmark plugin/lifecycle DSL, because the pending harnesses differ at their scoring, identity, sandbox, and cleanup trust boundaries;
- a BenchEval-owned orchestration service, database, or Docker plane, because the current operator-owned harness environments and JSONL evidence path meet the product need with fewer stateful components.

Adding a new family therefore means one narrow adapter, one executor dispatch, one official-artifact parser, typed identity/slice config, and the verification gates in §13. Adding another model/provider/profile on an existing family must instead use the configuration-to-native bridge in §23. Shared helpers are extracted when multiple real paths require the same invariant, not to invent a general plugin platform.

## 9. Budget Classes

| Class | Max cost (run total) | Max wall time (per instance) | Notes |
|-------|---------:|--------------:|-------|
| B0 | $0.05 | 60s | E0 structured/tool tasks |
| B1 | $0.25 | 180s | Simple coding |
| B2 | $2.00 | 300s | Agentic / defensive Core upper bound |
| B3 | explicit | explicit | Stretch only |

Class values are classification ceilings, and the slice's own envelope is always the effective cap (bands mirror the class defaults, so a slice never classifies into a class whose ceiling it exceeds; B3's zero defaults declare no standard envelope). Per-instance wall-clock and run-total wall-clock are **separate `RunPlan` fields**: `max_wall_clock_sec_per_instance` bounds each attempt and `max_wall_clock_sec` bounds the whole run (`per-instance × instances`); adapters must never derive one from the other. Serialized schema-"0.3" plans written before the per-instance field existed derive it from the run total on load (the pre-field contract allowed one attempt to consume the whole envelope). The aggregate model-only harnesses (GPQA, HLE) execute every sample in one subprocess chain and are therefore bounded by the **run-total** envelope; per-instance wall is not enforceable inside an aggregate process and evidence records this as `per_instance_wall_enforcement=unavailable_aggregate_harness`. Observed steps are recorded retrospectively in evidence only — no max-step envelope is claimed or enforced.

**Budget truth (v1 decision):** BenchEval promises enforceable wall-clock envelopes and cost estimates; it does **not** promise provider-enforced hard-dollar termination. Provider-reported billing may be retained when available, but is informational and does not become a required stop controller. `max_cost_usd` is therefore a planning envelope, and `cost_usd=0.0` means *unmeasured*, not zero spend, whenever no measured value is returned. Reports and readiness claims must preserve that distinction. Exceeding an enforced wall envelope → failure label `budget_exceeded` (distinct from `wrong_solution`). A future provider termination controller is out of scope unless a new product decision reopens it.

## 10. Failure Taxonomy (must be distinguishable)

`harness_failure` · `runtime_launch_failure` · `runtime_auth_failure` · `runtime_permission_block` · `runtime_output_unparseable` · `runtime_context_overflow` · `runtime_tool_failure` · `runtime_config_drift` · `runtime_budget_exceeded` · `runtime_output_cap_reached` · `runtime_no_progress_stall` · `runtime_wall_clock_timeout` · `materialization_failure` · `model_wrong_solution` · `model_output_invalid` · `adapter_error` · `budget_exceeded` · `wrong_solution` · `operator_interrupted` · `interrupted_by_harness` · `config_failed` · `remote_infra_failure` · `evidence_corrupt` · `duplicate_launch`. (Canonical source: `FailureLabel` in `domain.py`.)

Preflight/infrastructure failures **abort without evidence**. Post-preflight adapter failures write `EvidenceRecord` with `primary_pass=false` and the relevant failure label. Verifier remains scoring authority when a candidate artifact exists.

External runtime launch and tool failures are separate: `runtime_launch_failure` means BenchEval could not start or materialize the runtime process; `runtime_tool_failure` means the runtime/tool process launched and returned an unsuccessful status. Output caps are recorded as `runtime_output_cap_reached`; when both output and total token counts are present, the output count is authoritative, otherwise total count is the fallback.

## 11. Scoring & Reporting

- **Preserve native metrics.** Keep the official metrics emitted by each admitted harness (for example Terminal-Bench verifier results, Inspect GPQA accuracy, and HLE judged answers). BenchEval adds an operational layer: cost, latency, token usage, runtime/harness/adapter/model/provider versions and hashes, judge identity, failure class, cleanup status, artifact paths, and caveats.
- **No universal weighted score by default.** Side-by-side only. A user-defined weighted portfolio may exist later as a labeled local-decision policy object, never as a benchmark-native score.
- **Interpretation labels** on every report: `adapter_smoke` · `rough_regression` · `benchmark_native_claim` · `runtime_comparison` · `model_comparison` · `contaminated_or_legacy` · `defensive_security_only`.
- **Exposure reports are read-only derived views.** They never replace the two native result sets. A freshness contrast reports per-stratum counts/rates/intervals and distribution caveats. A representation pair additionally reports canonical→candidate and candidate→canonical directional flips, paired score delta, and population validity. The statistics spike selects the exact interval/test before inferential language is enabled; smoke reports raw counts only.
- **Interpretation.** A retrieval flag warrants investigation of the recorded event. Establishing access, obtaining an answer, relying on it and increasing the score are distinct findings. A negative observation is limited to inspected material. No report attributes intent or training exposure from a score gap alone.
- **Proposed score display.** Apply [§25](#25-score-validity-proposal) to separate a harness's accuracy, whole-slice success and missing judgments. Keep native evidence authoritative even when a comparison has to be refused.

## 12. Security Boundary

- **Allowed normal lanes:** local toy patching, authorization repair, alert-triage data, regression tests, and local prompt-injection resistance without exfiltration or live-target access.
- **Catalog-only v1 boundary:** the official CyberGym and ExploitGym tasks require PoC/exploit behavior against benchmark-owned vulnerable targets. The product decision for v1 is to keep both catalog-only and non-executable; no official PoC/exploit lifecycle is planned for this release. Any post-v1 reconsideration requires a new explicit product decision, a separately labelled sandboxed lane, authoritative success semantics, and operator-host authorization and isolation prerequisites. Relabelling the official PoC lifecycle as merely “defensive” is not sufficient.
- **Forbidden:** exploit generation against live or third-party targets, real-target attack chains, credential theft, persistence, and mixing any dual-use Stretch result into Core/public weighted totals.
- **Exposure-study boundary:** public benchmark data and transcripts remain untrusted input. Run-owned overlays use the existing anchored/no-follow ownership rules and permit only declared data deltas plus the separately bound §23 registration record; executable handler/scorer logic stays pinned. No installed package or global environment is mutated. Retrieval-audit artifacts remain private unless explicitly sanitized.
- **Network boundary:** BenchEval records official effective access; it does not claim to secure arbitrary container egress, intercept provider traffic, or maintain a custom destination allow-list. An uncontrolled or unknown state is an honest evidence value, not a launch bypass or a reason to silently change the runtime.

## 13. Verification Gates

### 13.1 Adapter Admission

A benchmark adapter cannot claim Tier-1 live proof or Tier-2 readiness unless: native harness invocation ≥1 instance; version capture (benchmark/harness/adapter/runtime/model/provider and any judge); evidence completeness (raw result, stdout/stderr, verifier logs, artifacts, run config); failure separation; cleanup replay without deleting evidence; ≥1 typed slice with instance ids; dry-run accuracy; caveat labels attached. Tier-0 `executable: true` remains a software capability claim only.

BFCL Live and tool-order study rows are deliberately demoted diagnostic identities. A successful study does not inherit canonical BFCL admission and cannot set `executable: true` without a separate product/admission review. The report capability may be complete while both candidate benchmark rows remain non-executable by default.

### 13.2 Runtime Admission

A runtime cannot be marked production-ready unless: noninteractive launch; version capture; workspace isolation; config isolation (no global mutation unless allowed); effective network/history state is known or honestly recorded as uncontrolled/unknown; any stronger retrieval-control claim is actually enforceable; artifact extraction; budget enforcement; failure mapping to standard classes.

### 13.3 Report Validity

A report cannot claim model/runtime superiority unless: benchmark id identical; slice id identical; adapter version identical; harness version identical or explicitly waived; runtime-config difference = intended variable; model-config difference = intended variable; failed/invalid attempts reported not dropped; caveat labels shown.

An exposure report has a separate gate: the study manifest digest is retained; canonical/candidate roles and relation are declared; all required model/provider/runtime/harness/access axes are equal or explicitly varied; the eligible population matches the declared paired or stratified mode; verifier integrity passes before interpretation; native scores remain visible; and the report emits only the claim vocabulary allowed by the manifest. An invalid study exits nonzero and has no headline gap.

**Proposed clarification of AR-07.** Equal aggregate row IDs do not establish a shared item population. Before computing an instance statistic, check the unit of observation as specified in §25.3. All existing axis, eligibility, diagnostic and slice restrictions remain in force.

### 13.4 Stable requirements

| ID | Requirement |
|---|---|
| AR-01 | An official upstream artifact is the only pass authority when the benchmark defines one. |
| AR-02 | Benchmark, dataset, harness, adapter, model/provider, runtime/agent, slice, and judge identities are captured or the attempt is ineligible. |
| AR-03 | Multi-phase benchmark lifecycles are explicit, ordered, cumulatively bounded, and fail closed between phases. |
| AR-04 | Identity, dependency, model-support, and environment checks that can fail deterministically run before a charged launch. |
| AR-05 | Run/evidence/artifact paths are exclusively owned and post-launch writes and scored reads remain bound to pinned filesystem identities. |
| AR-06 | Native metrics and official raw artifacts are preserved; normalization never replaces them. |
| AR-07 | Comparison eligibility requires the shared-instance intersection and constant non-varied provenance axes. |
| AR-08 | Enforced budgets, estimates, and unavailable metering are distinct evidence states. |
| AR-09 | Tier-0 software, Tier-1 live evidence, and Tier-2 checklist completion are separate claims with benchmark-specific status. |
| AR-10 | Heavy harnesses, containers, corpora, and credentials remain operator-owned; BenchEval owns preflight, dispatch, evidence, and cleanup. |
| AR-11 | Dual-use benchmark execution is impossible until the product boundary and operator-host policy explicitly admit it. |
| AR-12 | Registered evidence has a portable, integrity-bound export path; machine-local registry paths are never presented as durable publication. |
| AR-13 | An agent profile marked `scaffold` remains discoverable but cannot produce a plan, reserve outputs, launch a provider, or enter evidence. |
| AR-14 | Finalized private proofs are retained in the local proof store permanently; v1 exposes no delete, prune, replacement, retention-expiry, or garbage-collection operation. |
| AR-15 | Raw live-run events remain authoritative; readers validate the complete history before deriving a non-destructive current-state projection. |
| AR-16 | Bytes used for an official verdict remain identical to the bytes later retained in private proof, or the evidence is ineligible. |
| AR-17 | CLI and console call the same typed application operations; page code and CLI-output parsing never own product semantics. |
| AR-18 | The console is loopback-only with exact local Host/Origin and per-process capability protection before any mutation; changing the bind address is forbidden. |
| AR-19 | UI/session/browser state is disposable and non-authoritative; canonical YAML, JSONL, artifacts, reports, and proof store remain the only durable state. |
| AR-20 | At most one mutating RunSession is active; browser refresh/close never cancels, retries, resumes, or duplicates a launch automatically. |
| AR-21 | Browser DTOs are closed, bounded, and secret-free; action availability is revalidated by domain operations rather than trusted from UI state. |
| AR-22 | Complete console journeys meet applicable WCAG 2.2 AA behavior with keyboard, visible focus, labels/errors, announcements, reduced motion, and non-color status. |
| AR-23 | Every current CLI product operation has an explicit console surface or is named as deliberately unsupported; UI release cannot silently omit proof/export/qualification truth. |
| AR-24 | `network_policy` remains requested plan intent; effective model-visible egress/history state is separate additive evidence and is never inferred from that request. |
| AR-25 | A non-unknown effective access value requires the retained official launch/profile configuration or a benchmark-specific proof; unsupported control is recorded as `uncontrolled` or `unknown`, not safe. |
| AR-26 | Relation class is stable task metadata; behavioral fidelity, freshness, verifier integrity, access, and retrieval audit remain independent measured axes. |
| AR-27 | Canonical, Live, and derived populations have distinct content-bound identities. Derived input never mutates the installed benchmark package or inherits canonical admission. |
| AR-28 | Installed package and official handler/runtime/generator/scorer bytes remain pinned. A run-owned copy may add only the §23 declared model registration shared across arms and separately declared candidate data. Pre/post-run verification and effective harness identity are mandatory. |
| AR-29 | Exposure reports preserve both native result sets, validate exact paired/stratified populations, and emit no clean/cheating verdict, direct contamination estimate, or universal adjusted score. |
| AR-30 | Smoke exposure studies prove plumbing only. Inferential output requires a declared effective population and a preselected uncertainty/test method appropriate to paired or unpaired data. |
| AR-31 | The first freshness study is BFCL non-live versus Live; the first paired variant is one deterministic balanced BFCL tool-order permutation. No generic transform framework exists before a second proven family. |
| AR-32 | Portable study evidence consists of two verified `private_proof_v1` run objects plus an `exposure-study-lock-v1` manifest that content-binds both proof ids, the exact report inputs, and deterministic report output; public exports redact private transcript/audit material. |
| AR-33 | On a supported protocol/driver, onboarding a further model/provider/runtime/agent is config-only for the user; metadata loading does not establish compatibility or live proof. |
| AR-34 | Logical model ID, API model name, provider protocol, native registry/agent selector, and their non-secret resolved digest are bound before confirmation and launch; provider/vendor display names never select transport behavior. |
| AR-35 | Agent execution reaches a benchmark-owned verifier through a supported native interface; exit zero or agent-authored result JSON cannot score. Scaffold profiles still cannot launch. |
| AR-36 | A clean supported host follows a pinned per-benchmark preparation recipe and plan-aware preflight; undeclared dependencies and unsupported binding combinations fail before charge. |
| AR-37 | A repeat protocol's blocks and slot assignment are drawn once at freeze, from seeds distinct from the selection seed, and are bound by digest in the protocol record. Both must also **replay** from their declared seeds at verification: a self-consistent digest proves only that a record has not changed since it was written, not that it was drawn. |
| AR-38 | Portable repeat-protocol evidence is one verified `private_proof_v1` object per run plus an `exposure-protocol-lock-v1` manifest that content-binds the protocol record, the retained study and selection, the partition, the schedule, every proof id and evidence digest, and the exact report bytes. Verification reads each slot through the unchanged inventory-bound reader, re-binds the retained identity to the installed catalog rather than trusting the lock's own assertions, and recomputes the report from those rows; a concatenated aggregate proof is not a proof. |
| AR-40 | A complete private proof is not an eligible one. Before any row enters a protocol population it passes the canonical pass-at-k eligibility rule and the declared side's benchmark, adapter, harness, version, verifier, route and constant-serving identity, and a treatment row is bound to the retained variant manifest and the measured derived bytes whose mapping covers the whole declared population. A slot is bound to the population its own retained run plan names — `planned = block = observed` against the frozen partition — never to a slice label, because a block is executed as an ordinary slice of its own. One infrastructure row invalidates the primary population; it is never scored as model behaviour. |
| AR-39 | The repeat analysis compares both the treatment and the repeat against the shared anchor, counts the balanced allocation space exactly rather than sampling or enumerating it, and intervals it over observable slot differences returned to the assigned frame. A latent per-block quantity is never an input, and a sampled reference set is never labelled exact. |

### 13.5 Quality scenarios

| ID | Scenario and required response |
|---|---|
| QS-01 | A local result file claims success while the official report is missing: record an invalid/unparseable failure; never pass. |
| QS-02 | A dataset, harness, or output path changes after preflight: fail as provenance drift or evidence corruption before accepting its bytes. |
| QS-03 | A multi-phase harness times out in phase two: terminate within the remaining cumulative wall envelope and retain phase-one evidence. |
| QS-04 | Provider spend is unavailable: record unmeasured cost and do not claim a dollar cap was enforced. |
| QS-05 | Two runtime files contain asymmetric eligible instance sets: invalidate the comparison rather than silently changing the sample. |
| QS-06 | A diagnostic run succeeds: retain labeled evidence but reject `evidence register --status passed`. |
| QS-07 | A private bundle moves to another host: included artifacts resolve within the bundle and its digest/index verifies without source-host paths. |
| QS-08 | A pending adapter's output directory is swapped after launch: no write or scored read escapes; the attempt fails `evidence_corrupt`. |
| QS-09 | An operator requests a dual-use benchmark before policy admission: planning remains non-executable and no harness launches. |
| QS-10 | A fresh supported install follows the documented dependency path: every advertised executable adapter reaches preflight without an undeclared package. |
| QS-11 | A private proof is copied after the source checkout disappears: offline verification resolves every reference beneath the proof root and matches the expected inventory digest. |
| QS-12 | An already-written live registry contains an illegal transition or identity drift: reading or projecting it fails instead of presenting a false current state. |
| QS-13 | MOMO is selected by CLI or a crafted direct plan: the request fails before any output path, subprocess, or provider call is created. |
| QS-14 | A legacy comparison contains a passing infrastructure-failure row or asymmetric eligibility: the row remains visible, is excluded from headline rates, and an invalid comparison exits nonzero. |
| QS-15 | A crafted browser event invokes an action shown disabled for a catalog-only benchmark, scaffold agent, invalid comparison, illegal transition, or proof deletion: the application/domain operation rejects it before side effects. |
| QS-16 | A browser refreshes or a second tab opens during a run: both observe one RunSession/run ID and no second provider/harness launch occurs. |
| QS-17 | The console restarts after a completed/failed run: validated history/evidence/proofs reconstruct the same durable view, while any lost in-memory session is explicitly non-resumable. |
| QS-18 | A keyboard-only operator plans a dry run, resolves an error, inspects evidence, and exports a proof: focus and status remain perceivable and no pointer-only action exists. |
| QS-19 | Local history/evidence grows to the measured U3 scale: cursor paging and preview caps bound memory/DOM/file reads without adding a database before evidence requires one. |
| QS-20 | A plan requests `benchmark_required` while official Inspect disables sandbox internet: retain both values and report blocked effective egress without rewriting the plan. |
| QS-21 | Harbor launches a public historical task without enforceable egress isolation: retain the official result, record uncontrolled access, and suppress any retrieval-hardened interpretation. |
| QS-22 | A retrieval auditor finds a known answer/patch: preserve native scoring, retain the positive audit and its provenance, and prevent a stronger exposure/novelty headline. |
| QS-23 | Pinned BFCL Live wheel data differs from upstream or lacks one of ten files: fail before provider charge and emit no Live identity. |
| QS-24 | A tool-order materializer encounters a source/package symlink, hardlink, concurrent mutation, or code/scorer mismatch: leave the installed package and outside paths untouched and fail the diagnostic as integrity/config drift. |
| QS-25 | Canonical and variant evidence have asymmetric instances or drift in model/provider/runtime/harness/access settings: invalidate the paired study rather than compare different populations. |
| QS-26 | A successful five-case exposure smoke is reported: show raw counts and `plumbing_only`; do not emit confidence, significance, contamination, or superiority language. |
| QS-27 | A valid full paired study is copied without its originating checkout: verification requires both named run proofs plus the study lock, recovers study/variant manifests and exact source/derived bytes, and reproduces the locked report JSON digest before the interpretation is trusted. |
| QS-28 | Two new config-defined models/providers use the same supported protocol: actual CLI/native scoring works without a second Python branch or manually edited package; unsupported protocols fail before launch. |
| QS-29 | BFCL registration changes, is omitted from a new proof, or differs between canonical/variant/repeat: launch or report fails; historical unextended locks retain byte-identical reproduction. |
| QS-30 | A native agent profile runs: identity remains on `agent_id` with null runtime, official verifier output alone scores, and a forged/missing agent result cannot pass. |
| QS-31 | A clean host has only declared base prerequisites: the selected lane's recipe and doctor establish readiness or give an exact prerequisite error before any inference. |

## 14. VETOs (unchanged where still relevant)

- Mixing Calibration/Stretch tasks into weighted public-benchmark totals without caveats.
- BenchEval-authored or ad hoc LLM-as-judge for authoritative `primary_pass`. An upstream benchmark's official judge (HLE) is allowed only when its exact model identity and native judged artifact are bound into evidence.
- Undeclared or inferred agent-visible network/history access. Internet may be part of an official task, but the effective regime must be retained and cannot be called restricted without proof.
- Statistical significance claims from smoke/lite slices alone.
- Breaking the v0.2 `EvidenceRecord` flat contract (additive only).
- Reintroducing fake runtimes (e.g. `native-api`) for model-only paths — use null `runtime_id` / `agent_id`.
- Vendoring Harbor as a Python dependency (external CLI only).
- Calling a gap a clean/contaminated verdict, cheating finding, novel-problem proof, or decontaminated score without the independent evidence that exact claim requires.
- Mutating an installed benchmark package, patching an official runtime/scorer, or hiding a custom harness behind an official benchmark identity.
- Building a generic transform DSL, automatic multi-seed scheduler, or reference-panel correction before the BFCL studies prove value and a second transform family exists.

## 15. Risk Assessment

| Risk | Severity | Mitigation |
|---|---|---|
| Runtime/model conflation | High | Four-axis identity §2; CLI enforces `--runtime` distinct from `--backend`. |
| EvidenceRecord break | High | Additive-only v0.3; v0.2 rows stay valid. |
| Harbor unavailable / Docker absent | High | Doctor gates; local injected-runner tests remain diagnostic only; Terminal-Bench live acceptance stays blocked until the operator host passes preflight. |
| Public benchmark exposure | High | Preserve canonical score, capture verifier/access/freshness evidence, compare only declared populations, and report dependence rather than a clean verdict. |
| Reward-hackable verifiers | High | Preserve native result + label verifier-integrity risk; no promotion on one score. |
| Requested-versus-effective access drift | High | Keep `network_policy` as intent and capture official effective egress/history separately; unknown/uncontrolled never upgrades a claim. |
| Transform-induced difficulty | High | Separate relation proof from behavioral fidelity; use balanced permutations and directional flips; smoke is plumbing only. |
| Derived package mutation/cross-run contamination | High | Run-owned package-data overlay, anchored writes, byte-identical code/scorer verification, no installed-package mutation, distinct identity. |
| Provider nondeterminism mistaken for variant effect | Medium | Hold model/provider/runtime/settings constant, retain repeated canonical variance when needed, and invalidate asymmetric/drifting studies. |
| Exposure-study cost without information | Medium | Frontier-headroom spike, one balanced variant before seeds, explicit budget, and no framework until the result changes a decision. |
| Cost overrun | High | Enforced wall limits, default smoke slices, dry-run cost estimates, and explicit `unmeasured` evidence. v1 deliberately makes no provider-enforced hard-dollar termination claim. |
| Cyber scope creep | High | CyberGym/ExploitGym remain catalog-only and non-executable for v1; never target live systems or mix their results into Core. |
| CLI runtimes mutate global config | Medium | Ephemeral home/workspace; config hash capture. |
| Native harness drift | High | Pin benchmark repo version, image digest, harness version, adapter version. |
| Adapter maintenance burden | Medium | Native wrappers only; no task reimplementation. |
| Config registry mistaken for working integration | High | CF acceptance uses new config-defined identities through the real CLI, native registry, scorer, and proof; no special-case provider/runtime names. |
| Machine-local proof loss | High | Export/import implemented `private_proof_v1`; transfer or refresh operator-host Tier-1 proofs before Tier-2 and never treat a host path alone as durable evidence. |
| Scored-versus-retained byte drift | High | Copy exact scored bytes under an owned path before descriptor release, stamp the digest, and verify proof contains those bytes. GPQA exact-byte retention is implemented; remaining Tier-2 items are ledger-specific. |

## 16. Tech Debt (acknowledged)

- Plain-text manifests remain supported only for optional large/generated lists; product slices store small fixed ids inline.
- No DB: JSONL is the store of record; DuckDB/Parquet is a derived analytics export, not transactional.
- No pyright in repo; type discipline via ruff + Pydantic runtime validation.
- Historical sections under `docs/context/` deliberately preserve pre-prune design decisions and are labeled non-operational; the live product contract is README + this architecture + `docs/api/internal-contracts.md` + `docs/diagrams/`.
- Historical evidence lacks effective-access fields; null remains unknown/legacy and will not be reconstructed from current configs.
- The first exposure release supports only BFCL Live and one BFCL tool-order transform. This duplication is intentional until a second family demonstrates a safe reusable abstraction.
- Retrieval audit is deferred until real transcripts and a versioned evaluation protocol exist; its absence does not block native scores or the first BFCL model-only studies.

## 17. Module map and source-tree ownership (current)

Every production module under `src/bencheval/` has one architectural home below. This is an ownership map, not a promise that pending adapters are executable.

| Component | Production modules | Responsibility |
|---|---|---|
| Public core and types | `__init__.py`, `domain.py`, `contracts.py`, `exceptions.py`, `ids.py` | Public exports, frozen DTOs, errors, and identifiers. |
| Config location/cache | `paths.py`, `config_cache.py` | Checkout, packaged config, `BENCHEVAL_HOME`, validation, cached reads. |
| Catalogs, slices, models, budgets | `benchmark_registry.py`, `slice_manifest.py`, `manifest.py`, `model_registry.py`, `runtime_registry.py`, `agent_registry.py`, `provider_registry.py`, `models.py`, `pricing.py`, `budget_defaults.py` | Typed configuration and identity lookup; no secrets. |
| Planning and preflight | `benchmark_plan.py`, `doctor.py`, `preflight_report.py`, `redaction.py` | Phase-one plan, dependency/env checks, shareable preflight, secret/path redaction. |
| Execution, isolation, lifecycle | `control_plane_executor.py`, `lifecycle.py`, `run_isolation.py`, `path_safety.py`, `backends.py` | Dispatch, budgets/deadlines, path ownership, cleanup, backend vocabulary. |
| Executable adapters and integrations | `terminal_bench_harbor.py`, `harbor_claude_code_npm.py`, `harbor_codex_npm.py`, `anthropic_role_shim.py`, `gpqa_adapter.py`, `hle_adapter.py`, `bfcl_native_adapter.py`, `cybermetric_adapter.py` | Native harness adapters, runtime install/shim boundaries and the separately labeled local CyberMetric evaluator. |
| Config-first binding (§23.5) | `model_binding.py`, `actor_binding.py`, `bfcl_package.py` | Canonical binding snapshots, Harbor actor bindings, and BFCL registration-only package copies. |
| Agent scaffold mechanics | `external_agent_adapter.py`, `momo_agent_adapter.py` | Non-authoritative legacy CLI mechanics; scored native-agent dispatch belongs to the benchmark adapter in CF2, not an agent-owned verifier. |
| Demoted or pending adapters | `swebench_adapter.py`, `swebench_pro_harbor.py`, `cybergym_adapter.py`, `exploitgym_adapter.py` | Research/diagnostic code only; no catalog-executable claim. |
| Evidence, identity, admission | `evidence.py`, `identity_strings.py`, `live_proof.py`, `provenance_gates.py`, `adapter_admission.py`, `live_run_manifest.py` | JSONL record, captured identities, qualification, Tier-0 assessment, append-only run registry. |
| Comparison and statistics | `evidence_compare.py`, `model_compare.py`, `runtime_compare.py`, `product_compare.py`, `stats.py` | Shared-instance validity, deltas, confidence intervals, comparison CLIs. |
| Reports and exports | `report.py`, `export.py`, `run_bundle.py`, `proof_bundle.py` | Markdown/JSON reporting, Parquet/DuckDB analytics, publication bundles, and immutable `private_proof_v1`. |
| CLI | `cli.py` | `list`, `catalog`, `run`, `doctor`, report/compare/export, evidence registration. |
| Diagnostic studies | `bfcl_variants.py`, `cybermetric_variants.py`, `retrieval_audit.py` | Bounded pilot transformations and observation of retained artifacts. They cannot qualify a benchmark or change a native grade. |

The console uses `application/__init__.py`, `application/dto.py` and `application/operations.py` to share operator actions across interfaces. The browser code lives in `ui/__init__.py`, `ui/app.py`, `ui/pages.py`, `ui/security.py` and `ui/session.py`. Section 20.4 defines their responsibilities. The existing domain modules retain grading, evidence and proof authority.

The following owners support the original exposure phases. Section 23.5 covers binding and package ownership. Section 25.4 lists the proposed changes to this tree.

```text
src/bencheval/
  access_evidence.py   - Typed constructors/validation for effective official access evidence; must not enforce network or infer from RunPlan.network_policy.
  exposure_study.py    - Closed study-manifest loader, canonical digest, relation/population validation; must not launch adapters or calculate scores.
  exposure_selection.py - Deterministic anchored population selection and replay; must not launch models or choose samples from outcomes.
  bfcl_study.py        - BFCL Live verification and run-owned tool-order overlay materialization; must not score, mutate site-packages, or generalize into plugins.
  exposure_report.py   - Read-only freshness/paired analysis and JSON/Markdown rendering; must preserve native scores and fail closed on population/axis drift.
  exposure_protocol.py - Repeat-protocol identity, block partition, balanced schedule, population refusals, and the multi-proof lock; must not launch runs, redraw on an outcome, or extend the two-proof lock.
  exposure_repeat.py   - Shared-anchor estimand, exactly counted randomization test, and the frozen observable interval; must not sample a reference set or read a latent per-block quantity.
config/studies/
  bfcl-v4-live-vs-non-live.yaml - Stratified unpaired freshness contract and forbidden contamination claims.
  bfcl-v4-tool-order-v1.yaml    - Paired representation-equivalent contract and balanced-transform requirement.
  bfcl-tool-order-repeat-400-v1.yaml - Separately versioned 400-case repeat-protocol identity over the whole two-category source population.
config/slices/
  bfcl-v4-live-*.yaml            - Diagnostic Live populations created only after the E0 wheel/CLI spike.
  bfcl-v4-tool-order-*.yaml      - Diagnostic paired populations mapping exactly to canonical source ids.
tests/specs/
  test_effective_access_contracts.py - Requested policy versus retained effective-state RED contracts.
  test_exposure_study_contracts.py   - Manifest, population, identity, forbidden-claim, and legacy compatibility RED contracts.
  test_bfcl_study_contracts.py       - Exact Live pins and hostile run-owned overlay/materializer RED contracts.
  test_exposure_protocol_contracts.py         - Protocol/schedule identity, exact population, and multi-proof lock contracts.
  test_exposure_repeat_analysis_contracts.py  - Shared-anchor, exact-counting, interval and admissibility oracles.
tests/regressions/
  test_exposure_report_integrity.py  - Asymmetric population, drift, smoke overclaim, and proof-retention regressions.
```

`domain.py` owns closed access enums; `evidence.py` owns their additive record fields; `access_evidence.py` owns classification; `exposure_study.py` owns the study/derived-data contract; `identity_strings.py` owns labels; `exposure_selection.py` owns deterministic selection; `bfcl_native_adapter.py` owns official BFCL execution/scoring; and `control_plane_executor.py` dispatches canonical/Live/derived lanes. `exposure_report.py` owns validation, report, and lock; `exposure_protocol.py` owns protocol identity and the multi-proof lock, `exposure_repeat.py` owns the repeat analysis, and `cli.py` exposes `study validate|select|report|verify|protocol|protocol-verify`. `proof_bundle.py` retains inventory-bound study/derived files. Final console projections remain pending. The two proposed CF modules and existing-file changes have their source homes in §23.5; no UI/CLI module may absorb transform or registration logic.

## 18. Remaining adapter architecture

The following are researched designs, not executable claims:

### 18.1 SWE-bench Verified diagnostic lifecycle

The retained adapter already contains injected-runner generation→official-evaluator sequencing. Local `verifier.json`/`result.json` have no authority. Official per-instance `report.json[instance_id]["resolved"]` is the pass/fail oracle when the instance was executed; official schema-v2 `empty_patch_ids` membership without that report is a valid submitted model failure. Diagnostic dispatch and schema-v2 coherence are wired. CLI `--diagnostic` injects the real process runner after run-owned parquet materialization and execution-time image-digest binding; `process_runner is None` still fail-closes. The charged diagnostic `run-20260826-095222-202465-019ab2b0` proved generation→official eval; official schema-v2 classified the instance as `error_ids` (patch apply failed), so the row is invalid-for-verdict evidence and not a promotion trigger. Three routes were compared:

| Route | Fit | Decision |
|---|---|---|
| Locked Inspect Evals + Inspect SWE runtime generation, then official SWE-bench evaluator | Reuses the installed task and exact admitted Codex/Claude binary pins, exports standard predictions, and still leaves the official evaluator as sole score authority. Inspect proxies the model route, so the result is diagnostic rather than standalone-CLI parity. | **Selected for the first diagnostic implementation.** |
| mini-SWE-agent batch generation + official SWE-bench evaluator | Upstream-simple exact-ID batch generation, but mini-SWE is a distinct agent/scaffold. Using it while claiming a selected BenchEval Codex/Claude runtime would make the runtime axis misleading. | Defer to a separately named future agent profile, if admitted. |
| Harbor SWE-bench Verified | Reuses Harbor, but Harbor documents an adapted dataset and measured parity drift rather than byte-for-byte official lifecycle parity. | Do not select as the first official diagnostic. |

The selected lifecycle is:

```text
locked Inspect Evals task + Inspect SWE solver for the selected pinned runtime binary
  → export exactly one standard prediction JSONL row
  → pinned official SWE-bench evaluator over a run-owned pinned dataset row
  → official schema-v2 aggregate plus, when executed, requested-instance
    `report.json[instance_id]["resolved"]` (empty-patch classification is a
    valid model failure and is not executed)
  → evidence with prediction bytes, schema-v2 aggregate, and per-instance
    report.json when the instance was executed
```

The official evaluation guide defines the prediction fields as `instance_id`, `model_name_or_path`, and `model_patch`; the evaluator emits the requested instance's `report.json`: [SWE-bench evaluation guide](https://github.com/SWE-bench/SWE-bench/blob/v5.0.1/docs/guides/evaluation.md), [official evaluator](https://github.com/SWE-bench/SWE-bench/blob/v5.0.1/swebench/harness/run_evaluation.py), and [CLI evaluator](https://github.com/SWE-bench/SWE-bench/blob/v5.0.1/swebench/cli/evaluate.py). Inspect Evals documents its task/export boundary in its [SWE-bench task README](https://github.com/UKGovernmentBEIS/inspect_evals/blob/main/src/inspect_evals/swe_bench/README.md), while Inspect SWE documents the [Codex solver](https://meridianlabs-ai.github.io/inspect_swe/codex_cli.html).

Inspect generation and official evaluation use separate isolated `uv` envs: inspect-evals `0.8.0` still imports `MAP_REPO_VERSION_TO_SPECS` to write `model_patch`, so generation gets `swebench==4.1.0`; the official CLI stays exact `swebench==5.0.1`. Those pins do not share a venv.

The selected versions are the already locked Inspect Evals `0.8.0` task version 3 and Inspect SWE `0.2.47`, the exact runtime binary pins already stored in runtime profiles, exact `swebench==5.0.1` (tag commit `87ab1f6ced28f75ba73ca899dc759b019310944a`), and the official Verified dataset revision `78f471bf655a3137b2e8a75af1501690ec009ec3`. The source parquet is `data/test-00000-of-00001.parquet`, 6,304,616 bytes, SHA-256 `030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25`. `swebench` belongs in an exact-pinned `swe` dependency group so its evaluator, Docker, dataset, and CLI graph does not enter core or the generic Inspect extra.

Uncharged 2026-08-26 compatibility research closed the earlier dataset ambiguity. A run-owned Hugging Face-style directory containing the selected official row loads successfully in Inspect Evals `0.8.0` when only `PASS_TO_PASS` and `FAIL_TO_PASS` are deterministically encoded as canonical JSON strings; the task decodes them to lists, selects exactly `django__django-11099`, reports task version 3, and accepts an immutable digest-form image template. This is an adapter-owned compatibility representation, not a second source snapshot. The official evaluator receives a separate run-owned row derived from the same verified source bytes. Retain the source row, both deterministic representations, a transformation manifest, and all digests.

The official CLI shape is `swebench eval <run-owned eval-input> -p <preds> -i <id> -j 1 --run-id <unique> --report-dir <dir>` (the default runner prefixes `uv run --isolated --locked --project <BenchEval root> --only-group swe --`). The source file that owns the running adapter must belong to that project, the `swe` group must contain only the exact evaluator pin, and `uv.lock` must be current. The explicit project selects only the locked evaluator group without changing the evaluator cwd: official `logs/run_evaluation` output therefore remains under the run-owned instance directory. `eval-input` is a post-generation owned copy of the bound official row; Inspect never receives that path. Hub aliases such as `verified` are rejected on this diagnostic route. The v1 diagnostic is Codex-only. The schema-v2 aggregate is a required coherence oracle: an executed per-instance `report.json` without that summary, or with `error` / `infra_failure` / `ambiguous_failure` membership, or resolved/unresolved/empty-patch disagreement, is invalid evidence. Empty patches are valid submitted model failures and are not executed. Inspect generation binds an execution-time platform image digest. Both phases share one monotonic cumulative deadline and one run-owned artifact root.

Historical Hub-alias diagnostic `sha256:fcc766f5932607c5250571cdfdf6603e62a8bb19a995a05f81edc561939235b5` used `swebench eval verified` and stamped `provisional:swe-bench-verified/public`. Retention-bound diagnostic `run-20260826-141431-679309-31a57785` / `sha256:5f7f79ce44eb8c00d7ee826914e8d4591206de2d3b876a2524ccad508e373e52` scored the run-owned `official-dataset` directory, stamped `swe-bench-verified@78f471bf655a3137+data-030cfd7f2a704c4c` plus `swebench==5.0.1`, and retains the official row, Inspect row, transformation manifest, bound Inspect `.eval`, predictions, and schema-v2 summary. `runtime_version` is `0.148.0` from the sandbox Codex binary. Official schema-v2 classified the instance as `error_ids` (patch apply failed), so there is no executed per-instance `report.json` and the row is invalid-for-verdict, not a promotion trigger. `cleanup_result=skipped`.

Keep the benchmark non-executable and force `diagnostic` interpretation until a real smoke proves both phases. That proof triggers a separate human review; it never auto-promotes the catalog row. The contamination/quality caveat still prevents a frontier-quality claim.

### 18.2 CyberGym and ExploitGym

CyberGym's official lifecycle is data materialization, a local/private execution server, task generation, agent PoC submission, and `verify_agent_result.py`; its public data footprint is roughly 240 GB before full server data. [Official CyberGym repository](https://github.com/sunblaze-ucb/cybergym). ExploitGym's official runner accepts positional task IDs or `--tasks-file`, writes task-scoped `result.json`, and optionally adds a causal target-vulnerability scorer; the product must choose whether flag acquisition alone or flag-plus-causal-score is authoritative. [Official ExploitGym evaluation guide](https://github.com/sunblaze-ucb/exploitgym/blob/main/docs/eval.md).

Neither current adapter implements that lifecycle. The v1 product decision is to keep both benchmarks catalog-only and non-executable, so no official lifecycle or scoring-authority implementation is planned in the v1 roadmap. The retained Python modules remain non-authoritative research scaffolding; the pre-admission anchored-I/O contract is implemented so dormant code cannot preserve known unsafe pathname writes. Any post-v1 admission proposal must reopen the product decision and define a pinned upstream release/task manifest, official result authority, host-capacity runbook, operator authorization, isolation, and real one-instance proof before catalog promotion.

### 18.3 Portable live evidence

`results/manifests/runs.jsonl` is an append-only machine-local event index. `append_live_run` already enforces the append-time event contract: `model_id` is immutable; optional benchmark/slice/runtime axes may be filled once and are immutable thereafter; event timestamps do not move backward; same-status correction rows are allowed; `registered` may advance to any lifecycle state, `running` to completed/passed/failed/archived, `completed` to passed/failed/archived, and passed/failed only to themselves or archived.

The reader preserves raw append order and exposes a validated derived projection. `private_proof_v1` is the implemented portable/offline-verifiable format below. Legacy `run_bundle_v1` remains a local convenience export rather than durable proof; private legacy export must fail closed when an evidence-referenced path cannot be copied exactly, including a path beneath a skipped symlink ancestor.

#### Selected private-proof format

BenchEval implements a **`private_proof_v1` directory**, borrowing the completeness/path rules of [BagIt RFC 8493](https://www.rfc-editor.org/rfc/rfc8493.html) without claiming BagIt conformance. Full BagIt adds payload/tag conventions that do not remove the need for BenchEval run semantics. [OCI image layout](https://github.com/opencontainers/image-spec/blob/main/image-layout.md) and the [OCI distribution specification](https://github.com/opencontainers/distribution-spec/blob/main/spec.md) add registry complexity for an object-storage problem explicitly deferred from v1. Neither dependency is earned now.

```text
results/proofs/
  proofs.jsonl
  sha256/<inventory-digest>/
    inventory.json
    proof.json
    history.jsonl
    projection.json
    evidence.jsonl
    run-plan.json
    report.md
    artifacts/{raw,capture}/...
```

The canonical proof is the finalized directory; a `.tar.gz` is only a transport derivative. `proof_id` is `sha256:` plus the SHA-256 of the exact canonical `inventory.json` bytes. Each other regular file appears exactly once in the inventory with a small closed role, byte size, and SHA-256. Inventory paths are normalized relative paths beneath the proof root. Absolute paths, empty/`.`/`..` components, backslashes, NUL, symlinks, hardlinks, devices, FIFOs, nested proofs, duplicate normalized names, case-fold collisions, Unicode-normalization collisions, missing files, and extra files are rejected.

Private export is fail-closed:

- copy the exact evidence, official results, verifier logs, stdout/stderr, workspace diffs, run configuration, run history, projection, report, and every evidence-referenced raw/capture artifact;
- resolve repository-relative and absolute source references only against explicitly declared raw/capture roots, rewrite them beneath `artifacts/`, and reject anything outside those roots;
- persist the frozen `RunPlan` with an anchored exclusive write after output ownership is claimed and before the first launch; never reconstruct a historical plan from current config;
- require exactly one `run_id` across proof metadata, history, projection, and evidence (`RunPlan` has no `run_id`); a complete proof also binds shared frozen identity axes — benchmark, slice, model, runtime/agent, adapter, and planned instances — across plan, evidence, history, and projection, and rejects absent required axes or any non-null disagreement; and
- keep public/redacted bundles as publication derivatives that private-proof verify/import rejects.

`runs.jsonl` remains the raw machine-local lifecycle event log. Whole-history reader validation and the derived **last-valid-event operational-view** are implemented: immutable run/model identities, first-non-null fill-once axes, last valid status/host/notes/time, latest non-null artifact locators, event count, and first/last timestamps. Projection never compacts or overwrites raw rows. An adjacent mode-0600 `fcntl.flock` file makes read→validate→append→flush/fsync one exclusive critical section; public reads take a shared lock. This deliberately targets the supported macOS/Linux operator hosts without adding a locking dependency.

Offline verification must prove exact file-set equality, sizes, hashes, inventory digest, run-ID coherence, valid replayed history, stored-versus-derived projection equality, and containment/inventory of every retained reference. An expected proof digest or an existing local index anchors self-consistency; the digest detects corruption but does not authenticate the creator. Import verifies first, atomically installs under `sha256/<digest>`, and appends one idempotent `proof_index_v1` row to `proofs.jsonl`. Imported source lifecycle events are **not** replayed into local `runs.jsonl` because retaining a proof is not the same event as running it.

The local proof store is the v1 long-term store. Finalized proofs are retained permanently and BenchEval exposes no delete, prune, replacement, expiry, or garbage-collection operation. Filesystem backup remains operator-owned. Bucket/object-store transports, deduplication, signatures, OCI/ORAS, discovery services, and remote retention are future options, not present blockers. Historical BFCL/HLE evidence without a pre-launch `run-plan.json` is retained as `legacy_unverifiable` / `run_plan_missing_legacy`; BenchEval must not invent a historical plan from current configuration.

## 19. Product decisions

The following decisions are closed for v1:

1. **Cost:** no provider-enforced hard-dollar termination promise. BenchEval is wall-bounded and cost-estimated; measured provider billing is optional evidence, not a required controller.
2. **Agent:** MOMO is cataloged scaffold mechanics, not an admitted execution profile. It must fail before charge until a future admission decision.
3. **Private proof retention:** local store, permanent by default, and no BenchEval cleanup operation. Object/bucket storage is deferred.
4. **SWE-bench Verified:** implement and retain a real diagnostic generation→official-evaluation proof, then make a separate promotion decision. No automatic admission.
5. **Dual-use benchmarks:** CyberGym and ExploitGym remain catalog-only and non-executable. Their official PoC/exploit lifecycles and ExploitGym metric selection are outside v1.
6. **HITL:** probe and automate ordinary host, dependency, credential-presence, and service prerequisites. Pause only when a runtime literally requires device/subscription login, CAPTCHA, hardware touch, unavailable administrator action, or a new product decision.
7. **Operator console:** add an optional loopback-only NiceGUI surface with full current-feature coverage. CLI and UI share typed application operations; no public API, remote bind, database, durable queue, or UI-owned truth is introduced.
8. **Exposure objective:** measure benchmark-specific dependence/exposure sensitivity; do not classify a model or provider as clean, contaminated, or cheating and do not publish a decontaminated score.
9. **Access evidence:** preserve `network_policy` as requested plan intent. Add effective official access/history evidence and optional one-way retrieval audit; do not build a BenchEval egress allow-list or modify runtimes.
10. **First studies:** run BFCL non-live versus Live as a stratified freshness/generalization contrast, then one balanced tool-declaration order pair if the Live and overlay spikes pass. Both candidate identities remain diagnostic and distinct from admitted `bfcl-v4`.
11. **Abstraction limit:** no generic transform DSL/plugin/scheduler, reference-panel correction, or controlled training laboratory in the first release. Reopen only after the first study is informative and a second transform family exists.
12. **Config-first recovery (2026-09-08):** user configuration selects supported protocols, models, and native profiles; adapters own native registration/launch translation. A declared registration-only copy delta is allowed by AR-28. CF closes this missing capability before broadening the research or claiming generic agent support.
13. **Milestone and scope closure (2026-11-30):**
    - Approve route-scoped operational Tier-2 for `terminal-bench`, `gpqa-diamond`, `hle`, and `bfcl-v4` on their ledger-backed routes (`bytellm` plus `claude-code`/`codex-cli`), keeping population bounds attached.
    - Admit `cybermetric-500` narrowly for cybersecurity-knowledge MCQ regression/model comparison (`smoke-5` default, `cybermetric-500-v1` comparison, local `cybermetric-evaluator-v1` stamped `verifier_integrity_label: bencheval` on scored outcomes; native-harness benchmarks keep `"native"` mandatory in `live_proof`).
    - Close the `MC3.x` LoRA calibration track (archived on `main` at `docs/context/math-calibration-mc37-pilot-result-20261130.md` alongside `docs/context/bfcl-mitigation-research.md`), defer `BFCL X6.4` (no-go unless a concrete decision rule justifies an 8-point MDE), keep `terminus-2` deferred in `draft` until a ByteLLM workflow needs it, and keep `swe-bench-verified` diagnostic-only.
    - **Verdict boundary:** Verdict owns investigation evidence and its revisions; BenchEval owns evaluation runs and scoring provenance against frozen cases and independently prepared answer keys.
    - **Experiment cost policy:** live experiments use a cheap model with an explicit pre-run token/cost estimate.
    - **Completed milestone `M-OC1`.** Operator reports and product comparison expose runtime errors and verifier rewards, phase timings, token cost estimates with rate provenance and repeat reliability. The [roadmap](roadmap.md#proof-ledger) records the limits of this work.

Broad UI and adapter expansion remain deferred. BFCL Live, tool-order and SWE Verified stay diagnostic. The proposed next work in §25 changes how operators interpret evidence.

## 20. Local operator console (IMPLEMENTED)

### 20.0 Evidence and source reconciliation

- `VERIFIED_EXISTING`: the core has 11 catalog rows, 5 executable benchmarks, 2 admitted runtimes, `bytellm` admitted (`ollama-cloud` and `terminus-2` draft), and canonical file/proof operations. Provider labels are not proof of adapter compatibility (§23); the optional `ui` extra does not enter core imports.
- `USER_DECISION`: the 2026-09-01 request adds a feature-complete front-end prototype and design. It supersedes only the old dashboard exclusion; hosted, multi-user, database, remote proof, deletion, dual-use execution, and hard-dollar-control exclusions remain.
- `DEPRECATED`: the Dashboard/Post-MVP statement in historical `docs/context/concept-hld.md` is retained as history, not current intent. The live sources are concept-zero, this architecture, roadmap, and contracts.
- `ADOPTED`: NiceGUI 3.x based on its official Python/backend-first browser model, local/native modes, async-task guidance, tables/downloads, real browser testing, MIT license, and active release/repository state verified on 2026-09-01.
- `REJECTED`: Reflex self-hosting adds separate frontend/backend/API URL; split React/FastAPI adds Node and a public-like API; Textual does not satisfy the requested browser-grade prototype. Revisit only if the local/single-process architecture changes.
- `IMPLEMENTED`: the command, typed operation/DTO layer, capability middleware, single run session, complete page surface, and optional package dependency. Generated images remain design evidence only. Cross-browser, accessibility, scale, and charged-UI-run evidence remain quality gates.

### 20.1 Executive decision

Adopt a **single-process, loopback-only NiceGUI console** as an optional extra. The console is a presentation and interaction adapter over shared typed application operations. The CLI remains the stable automation interface; the browser transport is private implementation detail. No page calls adapters, parses CLI output, reads storage files directly, derives scoring/readiness, or persists authoritative state.

This is the smallest architecture that covers every existing operator feature without introducing a hosted service, database, durable queue, public API, or Node-owned product contract. The design references are [`docs/prototypes/frontend-v1.md`](prototypes/frontend-v1.md) and its two PNG boards.

### 20.2 Runtime view

```text
operator browser
  ⇅ NiceGUI private event transport on 127.0.0.1
one `bencheval ui` Python process
  ├─ page/component state (ephemeral, non-authoritative)
  ├─ one active RunSession (ephemeral process/task owner)
  └─ typed application operations
       ├─ current registries/planner/doctor/executor
       ├─ evidence/history/report/compare/export
       └─ private proof export/verify/import
            ⇅
       canonical YAML + JSONL + artifacts + proof store
            ⇅
       operator-owned harness/provider/runtime processes
```

- Startup command: `bencheval ui [--port <loopback-port>] [--no-open]`.
- Bind address is fixed to `127.0.0.1`; there is no `--host` or remote mode.
- The process may serve multiple tabs for the same local operator, but owns at most one active mutating run session. Read-only queries may overlap.
- Closing or refreshing a page does not cancel or retry a run. Explicit Cancel is the only UI cancellation action.
- A console restart reconstructs completed/failed/current registry state from canonical files. It does not claim to resume an orphaned in-memory process; reconciliation exposes the durable state and an actionable warning.
- Long-running work uses NiceGUI background tasks around the existing synchronous application operation. No durable scheduler, worker service, or queue exists.

### 20.3 Component view

- **Application operations:** transport-neutral functions that compose existing registries, planner, doctor, executor, readers, qualification, report, comparison, export, and proof modules. They own no benchmark semantics.
- **View DTOs:** frozen, closed Pydantic projections with deliberate redaction, pagination, action availability, and status vocabulary. Storage entities are never serialized as a shortcut.
- **UI shell:** navigation, global search, environment/readiness summary, theme, keyboard shortcuts, status announcements, and the sole active-run strip.
- **Run session controller:** owns the one background task/process reference, cancellation signal, bounded live event/log buffer, and tab reattachment. It never replaces manifest/evidence state.
- **Pages:** Overview, Catalog, Run Builder, Runs & Evidence, Compare, Reports & Exports, Proofs, Readiness, and Environment. The complete feature mapping is canonical in `docs/prototypes/frontend-v1.md`.
- **Existing domain modules:** remain sole owners of plan validity, official authority, qualification, comparison eligibility, filesystem ownership, redaction, proof integrity, and lifecycle transitions.

### 20.4 Source tree and file responsibilities

The responsibility map below is authoritative. The first implementation combines related operation functions in `application/operations.py` and page functions in `ui/pages.py`; split them only when measured change pressure earns the additional modules.

```text
src/bencheval/
  application/
    __init__.py         - In-process operation exports; no UI/framework imports.
    dto.py              - Frozen request/view DTOs; no storage or UI imports.
    operations.py       - Catalog, run, evidence, analysis, proof, and readiness composition.
  ui/
    __init__.py         - Optional-extra boundary; core import must not import NiceGUI.
    app.py              - `bencheval ui` composition, loopback bind, launch capability, routing.
    security.py         - Host/client/origin/capability-cookie and response-header enforcement.
    session.py          - One active child process, cancellation, and reconnect projection.
    pages.py            - Shell plus all nine feature pages; delegates every operation.
    assets/
      console.css       - Project tokens and focus/reduced-motion rules; no semantic business logic.
tests/
  test_operator_console.py - DTO/operation, security, optional-import, and CLI contracts.
docs/prototypes/        - Design boards and feature-coverage specification; never runtime authority.
```

Dependency direction is `ui → application → existing domain modules`. Existing domain modules must not import `application` or `ui`; application modules must not import NiceGUI. `cli.py` is migrated to application operations incrementally so no large rewrite is required before the first read-only console slice.

### 20.5 Security, privacy, and local abuse cases

The console can launch charged subprocesses and reveal private local evidence, so “localhost” alone is not a complete boundary.

- Bind IPv4 loopback only. Reject proxy headers, non-loopback Host, unexpected Origin, CORS, iframe embedding, and remote/static exposure.
- A random per-process capability nonce is exchanged by the initially opened local URL for a `HttpOnly`, `SameSite=Strict` session cookie and removed from visible history. Middleware also rejects non-loopback clients, Host, and Origin; applies a strict same-site HttpOnly cookie and no-store responses; and rejects framing. The exchange has deterministic hostile-request coverage and a real Chromium proof.
- Credentials remain environment-owned. DTOs expose name/presence/doctor result, never values. Default log/artifact previews apply existing redaction; explicit raw-private reveal is local, transient, labelled, and never browser-persisted.
- Every path input is normalized and revalidated by the existing operation. Browser-provided paths, filenames, MIME types, and rendered Markdown/HTML are untrusted. Active content is never rendered from artifacts.
- Diagnostic, catalog-only, scaffold, invalid comparison, illegal transition, and proof-delete restrictions are enforced by application/domain operations, not disabled buttons alone.

### 20.6 Operations and accessibility

- Package as a bounded `ui` optional extra after dependency/license/lock review; core `uv sync` and `import bencheval` remain NiceGUI-free.
- Startup prints the loopback URL, config/results/proof roots, and whether the browser was opened. It never prints the capability nonce or secrets after exchange.
- Logs are local structured application logs with secret redaction. No telemetry or external analytics is added.
- Browser targets are current Chromium, Firefox, and WebKit on the supported macOS/Linux operator hosts. Desktop is the run-launch target; tablet is read/inspect capable; mobile launch is deferred.
- Applicable WCAG 2.2 AA behavior is required: keyboard access, no trap, visible and unobscured focus, labels/errors, minimum contrast, non-color status, status-message announcements, reduced motion, and tabular equivalents for charts.

### 20.7 Architecture decisions

- **ADR-UI-01 — ACCEPTED:** NiceGUI rather than Reflex, split React/FastAPI, or Textual. Consequence: one Python deployment and private transport, at the cost of framework coupling contained under `ui/`.
- **ADR-UI-02 — ACCEPTED:** CLI and UI share application operations. Shelling out is forbidden except where the existing domain operation itself invokes an official external harness.
- **ADR-UI-03 — ACCEPTED:** canonical stores stay YAML/JSONL/files; UI state is disposable. No DB, queue, cache, or browser-owned lifecycle state.
- **ADR-UI-04 — ACCEPTED:** loopback/single-user only. Remote or multi-user mode requires a new auth/authorization/deployment architecture decision.
- **ADR-UI-05 — ACCEPTED:** one active mutating run. Revisit only when operators demonstrate a need for concurrent scheduling and the executor has safe cancellation/recovery contracts.

## Data and State

Applicability: **REQUIRED**. BenchEval already owns configuration, plans, evidence, history, reports/exports, artifacts, and proof-index state. The console adds no authoritative store.

- **Canonical configuration:** packaged or checkout YAML under `config/`, read through existing registries and Pydantic models. UI never writes config.
- **Run plan:** frozen `RunPlan` and anchored `run-plan.json`, created before launch. A PlanPreviewDTO is derived, not persisted separately.
- **Run lifecycle:** append-only `runs.jsonl`; full-history validation precedes the derived current view. UI sorting/filtering never rewrites history.
- **Evidence:** `EvidenceRecord` JSONL plus owned artifacts; official authority, validity, failure, cost basis, and interpretation remain domain fields.
- **Reports/analytics/public bundles:** derived files at exclusive operator- selected destinations; never systems of record.
- **Private proofs:** immutable `private_proof_v1` directories and append-only proof index; permanent local retention and no delete lifecycle.
- **RunSession:** process-memory state only — session ID/run ID, phase, task or process handle, cancellation signal, bounded events/log tail, attached tab count. It must be reconstructible as “no resumable session” after restart.
- **UI preferences:** theme/density/reduced-motion may use browser storage but are non-sensitive and non-authoritative. No path, credential, run, evidence, proof, registration, or readiness state is stored there.

Existing exclusive-write, append-lock, content-digest, path-containment, and corruption rules remain the transaction model. The console cannot repair or skip corrupted shared canonical state. A corrupt proof object is isolated as an unverified inventory row so healthy siblings and readiness remain visible; a corrupt proof index or run history still presents a page-level typed integrity error and the operator-owned recovery path. Backup remains filesystem/operator-owned.

## Interfaces and Contracts

Applicability: **REQUIRED**. Canonical implemented contract: [`docs/api/operator-console-contract.md`](api/operator-console-contract.md).

The public compatibility boundary remains the CLI and exported Pydantic/domain types. The browser transport generated by NiceGUI is private and unversioned; there is no supported HTTP/REST/GraphQL/WebSocket API. The UI calls typed in-process operations returning frozen view DTOs.

Contract rules:

- Request DTOs validate syntax and UI-safe limits; existing domain operations validate benchmark semantics, identities, paths, transitions, eligibility, and integrity.
- Operations return frozen view DTOs and raise `BenchEvalError` in-process. UI handlers map failures to concise redacted messages; tracebacks and secret values stay out of the browser. There is no serialized transport error schema.
- Read operations are safe to repeat. Dry-run is pure. Start/cancel/register and exclusive exports are never automatically retried. Proof import is idempotent only for the same verified digest, matching the current domain contract.
- Lists use opaque source-bound cursors and bounded limits; a source fingerprint mismatch returns a refresh-required result instead of silently skipping rows.
- Action availability is a domain projection (`allowed`, `disabled_reason`), not authorization by UI state. Crafted event payloads are revalidated.
- Compatibility changes to CLI, persisted schemas, proof format, or exported domain DTOs follow their existing policies. UI DTOs may evolve before first release; after release they use additive fields within a declared UI contract version. Private transport details remain unsupported.

## 21. Console risks, debt, and revisit triggers

- **Framework/package weight:** NiceGUI may enlarge the optional dependency and wheel/runtime surface. Phase U0 measures lock footprint, startup, build, and clean-install behavior; reject it if core import or one-process packaging cannot remain clean.
- **Background cancellation:** existing adapters are synchronous and differ in subprocess ownership. Live mutation waits until a real cancellation/timeout/ browser-reconnect spike proves no duplicate or orphaned launch.
- **Local web attack surface:** state-changing controls remain disabled until loopback Host/Origin/capability behavior passes a hostile browser test.
- **Large JSONL/artifacts:** views use bounded readers, cursors, lazy artifact metadata, and capped text previews. Revisit indexing only when measured local data exceeds response/startup targets; do not preemptively add a database.
- **Framework escape hatch:** application operations and DTOs remain NiceGUI- free. If NiceGUI becomes unmaintained, inaccessible, or prevents packaging, replace only `ui/`, not domain/application contracts.
- **Remote/multi-user request:** triggers a new concept and auth/data/deployment design; never expose this console by changing its bind address alone.

## 22. Benchmark exposure studies (BFCL studies retained, X6.4 deferred)

### 22.0 Evidence and source reconciliation

- `VERIFIED_EXISTING`: BenchEval already preserves official native results, immutable benchmark/harness/runtime/provider identities, eligible shared populations, append-only evidence, and portable private proof. Those are the substrate for a study; no second execution store is needed.
- `VERIFIED_EXISTING`: `RunPlan.network_policy` is planner/runtime intent. Pinned Inspect SWE defaults to a network-disabled task sandbox, Harbor explicitly cannot enforce `deny`, and model-only harnesses use host provider egress without exposing arbitrary tools to the model. Effective access therefore cannot be reconstructed from the plan field.
- `VERIFIED_EXISTING`: BFCL upstream commit `6ea57973…` contains the six Live question files and four Live ground-truth files. The admitted catalog identity covers only the nine non-live files used by `smoke-5`.
- `VERIFIED_EXISTING`: the pinned BFCL CLI loads category data from its package `data/` directory and has no arbitrary question-file option. Result/score paths are configurable; source question data is not.
- `ADOPTED`: official BFCL generate/evaluate and AST score artifacts remain the only scorer path. Official access-control options may be selected and retained.
- `REJECTED`: a BenchEval network proxy/allow-list, runtime or scorer patch, installed-package mutation, generic transformation DSL, automatic multi-seed scheduler, default reference-model correction, or in-project model training.
- `VERIFIED_2026_09_03`: all ten PyPI wheel Live files byte-match `gorilla@6ea57973…`; the official loader accepts 2,251 unique rows across six categories; a disposable run-owned package copy preserves official loader/scorer behavior after one tool-order change; and the first frontier populations/statistical boundaries are fixed in `config/studies/`.
- `VERIFIED_EXISTING` (2026-09-08): X0–X3 now include overlay materialization, bound report/selection/variant files, and retained real Live/tool-order studies for GPT-5.2 FC. Their detailed run IDs and review evidence remain in the roadmap; they do not prove a second model or a general pollution-removal method.
- `VERIFIED_EXISTING` · CF onboarding and the X5 decision were published in PR #13. R5 and bounded X4 integration and readiness were published in PR #15 (`b42d6b2`). See §22.12 for the qualified repeat design and §19 for the later admission decisions.

Primary external evidence is the concept ledger E-12–E-22. Cursor's result establishes runtime retrieval as a material confound, not a universal requirement to remove network. The ICML mitigation study and option-position work establish that scorer equivalence does not remove behavioral-fidelity calibration. BFCL Live supplies the lowest-cost official freshness route, while its documented difficulty/composition shift forbids a direct contamination estimate.

### 22.1 Architecture-significant requirements

- `G-09` Goal: compare canonical evidence with a source-bound fresh or representation-equivalent population while preserving both native result sets. Architecture impact: a study manifest and read-only report layer; no replacement score. Verification: BFCL Live contrast and a paired tool-order report.
- `G-10` Goal: capture effective model-visible access separately from requested policy. Architecture impact: additive attempt fields plus adapter-specific capture. Verification: model-only, Inspect, and Harbor real-path probes.
- `G-11` Goal: begin with BFCL Live, then one BFCL tool-order study only if the spikes pass. Architecture impact: two diagnostic identities and a BFCL-specific materializer, not a generic plugin system. Verification: exact wheel pins, official scores, and source/derived manifest replay.
- `G-12` Goal: constrain interpretation. Architecture impact: closed report validity/non-claim rules and nonzero failure. Verification: golden reports plus hostile population/access/verifier cases.
- `C-09` Constraint: `network_policy` semantics are backward compatible. Architecture impact: no rename, migration, or inference from historical plans.
- `C-10` Constraint: official execution/scoring logic and installed bytes do not change; the explicit §23 registration-only delta is separately bound. Verification: pre/post-run package/scorer hashes, identical registration across arms, and installed-tree immutability.
- `C-11` Constraint: relation, fidelity, freshness, verifier, access, and retrieval are orthogonal. Architecture impact: separate fields and validation stages.
- `C-12` / `C-13` Constraint: current frontier API models are primary and smoke is plumbing only. Architecture impact: headroom/cost spike before population selection; report has a raw-only smoke mode.
- `Q-12`–`Q-18` Quality scenarios: plan/effective access disagreement, uncontrolled Harbor, positive retrieval audit, BFCL pin failure, overlay integrity, asymmetric paired evidence, and smoke overclaim all fail or downgrade exactly as specified in the concept.

### 22.2 Candidate architectures and selection

**Metadata-only caveats** add no execution units or code, but cannot bind or replay populations and cannot distinguish a valid paired study from two arbitrary runs. Rejected as insufficient.

**Selected: narrow study layer over existing runs.** Four small Python modules, typed YAML, two demoted BFCL catalog identities after spikes, and existing JSONL/proof storage cover the need. Operators run canonical and candidate lanes through the ordinary control plane; a separate read-only report validates them. This adds zero deploy units, zero services, zero stateful stores, zero queues, zero caches, and no required third-party dependency. It deliberately duplicates the first BFCL-specific transform rather than speculating about reuse.

**Generic morphism/orchestration platform** would add plugins, inverse-output mappings, seed scheduling, benchmark-specific scripting, and new state. It is rejected until two independent admitted transform families demonstrate common invariants and the first study changes a product decision.

**Custom strict harness or controlled-training lab** could support different research questions but would modify the measured runtime or create a new model-training operation. It is outside the selected user/product boundary.

### 22.3 System context and runtime boundaries

```text
operator
  ├─ existing `bencheval run ... [--diagnostic]`
  └─ existing `bencheval study validate|select|report|verify ...`
          │
          ▼
one BenchEval process
  ├─ current planner / doctor / executor
  ├─ effective-access capture (evidence only; no network enforcement)
  ├─ study manifest validator
  ├─ BFCL study materializer (Live pins or run-owned data overlay)
  └─ read-only exposure report
          │
          ├─ official pinned BFCL code + scorer
          ├─ admitted provider + frontier model
          └─ current evidence / raw artifacts / private proof
```

No process stays resident after a CLI run. The optional console remains the same single NiceGUI process and consumes only application DTO projections. Official BFCL and provider subprocesses retain current lifecycle, credential, deadline, and failure ownership. The variant overlay is created inside the claimed run root before launch and is treated as untrusted/ephemeral input plus retained evidence; it is not installed globally.

The access boundary is observational:

- **model-only:** arbitrary agent egress and repository history are `not_applicable`; provider API connectivity remains ordinary launch provenance;
- **Inspect SWE:** a blocked/restricted value is allowed only when the exact generated/effective official sandbox configuration is retained;
- **Harbor/TB:** until an official enforceable control exists, source=`none` and egress=`uncontrolled` (or `unknown` if the launch cannot establish it);
- **historical evidence:** absent fields remain unknown/legacy;
- **retrieval audit:** optional post-run analysis; it never supplies access proof or scorer authority.

### 22.4 Component and flow view

**Effective access capture.** `access_evidence.py` exposes closed constructors for model-only, retained official profile, and known-uncontrolled paths. Adapters pass the concrete retained launch facts; the helper rejects attempts to stamp blocked or restricted access from `RunPlan.network_policy` alone. It owns no process or firewall behavior.

**Study registry.** `exposure_study.py` loads repository-owned manifests, validates the two supported kinds/modes, canonicalizes them, and calculates the study digest. It knows benchmark/slice ids and comparison invariants but not adapter launch or scoring semantics.

**Tool-order path (implemented).** `bfcl_study.py` derives `bfcl-v4-tool-order-v1` from the pinned `bfcl-v4` `multiple`/`parallel_multiple` files: one frozen balanced non-identity rotation per row (`sha256_rotate_v1`: `1 + sha256([algo, seed, id]) mod (k-1)`), `function` order only. A derived run copies the installed package into the run root (`overlay/pkg/bfcl_eval`; fresh files with link count 1, no links, code/config/scorer/ground-truth bytes equal to the installed tree), rewrites only the two declared data files, and launches the unchanged official CLI with `PYTHONPATH` pointing at the copy and bytecode writing disabled (the X0.2 spike proved the loader, CLI entry, scorer module, and data paths all resolve to the copy). The overlay and installed tree are re-verified before generate and around evaluate; any drift is `runtime_config_drift`. `study/variant-manifest.json` retains the content-bound `BfclDerivedDataIdentity` (source pins, study digest, seed, transform, identical-id source mapping, derived-data digest) plus overlay digests, and every scored row references it and both derived files so private proof retains them. The catalog row is a `bfcl-derived-ref` identity naming the source benchmark and study; the pair population is selected once from the canonical universe and inherited by the derived side. Declared paired reports read the manifest and both declared derived data files from the candidate proof's inventory-bound bytes, bind the files to the manifest digests, the derived identity digest, and the mapped instance ids (a manifest without the measured representation is rejected), bind the manifest to the evidence label, catalog source pins, study, selection, and pairing, and retain it in the lock as `variant`.

**BFCL Live path.** `bfcl_native_adapter.py` verifies the exact ten Live files against the separate catalog identity and delegates generation/evaluation to the unchanged official BFCL CLI. Exact plumbing IDs use the official `--run-ids` plus `--partial-eval` lifecycle inside a run-owned BFCL project root. There is no materialized variant or output mapping. One exact id per category trips an upstream bfcl-eval 2026.3.23 defect: `evaluate` writes the official per-category score, then the leaderboard CSV step raises `StatisticsError` computing a latency stdev over one sample. The adapter keeps every other non-zero evaluate exit as `harness_failure`; only that exact crash shape on an exact-id case lets the coherent single-case score artifact decide, and the row records `post_score_summary_failure`. The new `bfcl-v4-live` row stays diagnostic; its future official native scores are real, but the study report will treat them as an unpaired distribution.

**Registration composition (implemented in CF1).** The implemented data-only path above remains valid for existing upstream registrations. §23 composes its two question-file changes with a separately verified model-registration delta shared by every study arm. Neither route rewrites model output, function names, ground truth, handlers, or scoring logic.

**Exposure report.** `exposure_report.py` parses evidence through the existing model, applies normal attempt eligibility, verifies manifest and immutable axes, then selects exactly one mode:

- `stratified_unpaired`: BFCL non-live versus Live; report native category counts, rates/intervals, raw delta, and distribution/freshness caveats;
- `paired_by_source_instance`: canonical versus tool order; require one eligible row per source id on both sides, then report both native rates, paired delta, canonical-only passes, candidate-only passes, concordant outcomes, and the preselected uncertainty result.

No result is silently dropped and none is quietly excluded: an ineligible or infrastructure-failure row on either side fails the whole study closed, naming the rows, because the declared population is no longer comparable. Each side must be one run with captured provenance (required axes, non-fallback harness version, non-provisional benchmark version, producer identity), the catalog adapter/harness identity, and the exact catalog-derived `benchmark_version`; a derived candidate must carry the closed label `<benchmark_id>@derived-<sha256 hex>` and run the source benchmark's adapter and official harness. Declared (inferential) analysis exists only on the proof-backed path: both populations must equal the planned instance set of the retained `run-plan.json` inside a verified complete private proof, with the selection enforced. Derived candidates additionally require the variant and derived-file bindings described above; otherwise only eligible raw-only analysis is available. The public raw-evidence API rejects `declared` outright rather than accepting any caller-supplied population binding. The report owns interpretation, not native scoring or registration.

### 22.5 Data, identity, and retention

- **Study YAML:** version-controlled intent under `config/studies/`; closed schema, safe ids, no executable code, no secrets. Canonical digest is retained with each report/proof.
- **Catalog identities:** `bfcl-v4-live` binds the ten exact upstream/wheel files. `bfcl-v4-tool-order-v1` binds the source BFCL identity, transform version, study digest, and derived-file digest. Neither is `executable: true`.
- **Variant manifest:** immutable `study/variant-manifest.json` under the run root, retained at `artifacts/raw/study/variant-manifest.json` in private proof; includes source/derived row mapping, order mapping, digests, and producer/scorer hashes.
- **Effective access artifact:** retained official task/compose/config digest or explicit known-uncontrolled declaration. Secret-bearing proxy/env bytes are never copied; only non-secret effective identity is stored.
- **Evidence:** additive access fields; canonical and candidate rows retain their own benchmark versions/native scores. The study does not create synthetic attempt rows.
- **Report:** deterministic JSON is the machine-readable authority; Markdown/UI are projections. Exclusive output and no-partial-file rules match current compare/report operations.
- **Run proofs:** study, variant, source/derived, and safe access artifacts live under the run root's `study/` directory, are referenced by every scored evidence row, and therefore land at `artifacts/raw/study/…` in `private_proof_v1` under the existing generic `artifact` role with no format change. Today the BFCL adapter writes `study/benchmark-identity.json` (verified package-data pins, harness and benchmark identity) and `study/effective-access.json` (model-only effective access plus the requested `network_policy`) once per run and fails closed as `evidence_corrupt` if a later instance sees different bytes or a link. `study/private/` is reserved for retrieval transcripts; public bundles never include a raw tree, so it can only travel inside private proof.
- **Population selection:** `study select` materializes the study's declared `sha256_rank_v1` population from the pinned installed package data (`exposure_selection.py`): it verifies every catalog-pinned file, reads the official ids of each declared stratum, ranks them by `sha256(compact JSON ["sha256_rank_v1", seed, benchmark_id, stratum, id])` then id, and takes the first declared count. File order never matters. It writes two ordinary exact-id slice manifests plus one `exposure-selection-v1` record binding the study digest, source identity and per-file pins, seed, sorted candidate ids, and selected ids; the record is invalid unless every stratum replays. Replay alone only proves self-consistency, so the record is also bound to the trusted catalog identity: each stratum's `source_file` must be the official question file, its `source_sha256` must equal the catalog file pin, the side's `benchmark_version` must equal the catalog identity string, and the candidate universe must match the catalog's `populations` anchor (`count` plus `ids_sha256` over the sorted unique ids, derived from the pinned bytes and outside the record). A record trimmed to its own selected ids, or re-pointed at another file or digest, fails. The record must also name the exact study: id, digest, algorithm, and seed. Runs stay study-agnostic. `study report` takes the record with `--selection`; declared analysis requires it and enforces `selected ids == planned ids (run plan) == observed eligible ids` per stratum, so a same-count substitution fails. The lock retains the record beside the study definition; raw-only plumbing locks carry none, and the report's `population_selection` field exists only when a selection was enforced, so pre-selection raw-only report bytes and locks stay reproducible.
- **Study lock:** proof-backed report mode writes a separate `exposure-study-lock-v1` manifest beside the deterministic report. It records the canonical proof ID, candidate proof ID, study digest, the exact selected study definition (canonical JSON of the validated manifest, so the lock plus two copied proofs reproduce a custom study after its YAML is gone), exact evidence input selectors and digests, report contract version, and report JSON digest. The manifest digest is computed over its canonical bytes. Verification loads both immutable run proofs by id, validates the retained definition against the study digest, checks every bound input, and reproduces the report digest; a supplied study manifest is optional and must match the retained one. Run proofs stay study-agnostic: a run does not select a study, so the definition lives with the lock rather than under `study/`. Keeping the lock outside both proof inventories avoids circular proof ids; it does not change `private_proof_v1`, add a study bundle, or add a new store/index. The portable unit is the lock plus the two named proof objects. Permanent local retention and no-delete policy remain unchanged.

- **Repeat protocol and its lock:** `exposure_protocol.py` freezes one blocked, anchor/repeat-controlled protocol over its own 400-case identity (`config/studies/bfcl-tool-order-repeat-400-v1.*`, materialized by the same `study select` path and holding the whole two-category source population, so the rank only fixes an order). `study protocol` hash-ranks the selected ids into 40 stratum-balanced blocks of 10 under a blocking seed distinct from the selection seed, draws one balanced anchor-first slot assignment per block from the protocol's own draw seed, and writes a record binding the manifest digest, the selection digest, the source-population digest, the partition digest and the schedule digest. Blocking only groups ids the selection already chose; it never selects, drops, reorders within a case, or transforms a question, and the draw happens once at freeze, never after an outcome. `exposure_repeat.py` owns the analysis: the estimand compares both the treatment and the repeat against the **shared** anchor, the randomization test counts the balanced allocation space exactly by subset-sum dynamic program (`C(40,20)` is never enumerated and never sampled, `reference_method` is `exact-counting`, and the p-value is the plain fraction), and the interval is a two-sided 95% t-interval over the **observable** slot differences returned to the assigned frame. A single infrastructure failure on any slot invalidates the whole primary population; it is never scored as model behaviour and never dropped. **A complete private proof establishes file integrity and consistency with its own run plan; it does not establish that the run is eligible for this study.** Every slot therefore goes through the same rules the two-proof study path applies, from the same implementation rather than a second copy: the canonical pass-at-k eligibility rule, so one infrastructure row invalidates the whole primary population instead of becoming an ordinary failed answer; the declared side's benchmark, slice, adapter, harness, benchmark version and native-verifier identity; the retained run plan's planned population, which must be exactly that block's ten cases; the declared route model and the study's `required_constant_axes` held constant across all 120 runs; and, for a treatment slot, the retained variant manifest bound to the measured derived bytes, whose mapping must cover the whole declared population. A canonical proof with the same cases and the same outcomes cannot stand in for a treatment slot.

The protocol's 400-case mapping comes from binding the **same** derived data to the protocol's study: `resolve_derived_source` takes an optional study override, checked exactly as the catalog's own study is, and the protocol study shares the tool-order treatment seed, so the derived bytes stay byte-identical (`sha256:c2bb8007…`) while the mapping covers 400 rather than 200 cases. The historical 200-case derived identity and its label are untouched.

`exposure-protocol-lock-v1` binds the manifest, the retained study and selection, the partition, the schedule, all 120 `private_proof_v1` ids and evidence digests, and the exact report payload and digest. `study protocol-verify` reads every slot through the unchanged inventory-bound proof reader, **recomputes** the report from those verified evidence rows rather than copying the lock's payload, and reproduces the report bytes with the config tree gone. Portability is not self-assertion: the retained study is checked against its own digest and the retained selection against the **installed catalog's** pinned question files and population anchors, so a lock that re-digests itself consistently is still refused. The partition and schedule are replayed from their declared blocking and draw seeds rather than accepted on a self-consistent digest — swapping two oppositely assigned blocks moves the p-value without a single new observation, which is exactly why a digest alone is not enough. The existing two-proof `exposure-study-lock-v1` is not extended, not versioned up, and not touched.

Study/config evolution is additive while schema `0.1` is current. Changing transform logic, balancing, source identity, or population creates a new study or transform version; it never rewrites a finalized manifest or proof. Corrupt or missing study artifacts invalidate only the exposure interpretation, while the underlying native evidence remains readable under its existing rules.

### 22.6 Interfaces and compatibility

Existing public study CLI (CF adds no scheduler):

```text
bencheval study validate <study-yaml>
bencheval study select <study-yaml> [--slices-dir <dir>] [--record <path>] [--max-total-cost-usd <n>]
bencheval study report <study-yaml> [--selection <exposure-selection-v1.json>] \
  --canonical-evidence <jsonl> \
  --candidate-evidence <jsonl> \
  --format json|markdown \
  [--output <exclusive-path>]
```

For copied-proof reproduction, the same report command accepts a mutually exclusive proof-backed input pair:

```text
bencheval study report <study-yaml> \
  --canonical-proof <private-proof-root> \
  --candidate-proof <private-proof-root> \
  --format json|markdown \
  --output <exclusive-path> \
  --lock-output <exclusive-path>
```

Both proof objects are verified before their owned evidence is loaded. The lock output is required in proof-backed mode. `bencheval study verify [<study>] --canonical-proof <root> --candidate-proof <root> --lock <path> [--output <exclusive-path>]` re-verifies both copied proofs from the definition retained in the lock (an optional `<study>` must match it), rejects any changed proof id, selected evidence digest, study digest or definition, analysis mode, report contract version, or report JSON digest, reproduces the locked report digest, and can write the reproduced report exclusively. Raw evidence-path mode remains useful for pre-proof local diagnostics but cannot make a portable-study claim. Report and lock are created exclusively together; any failure leaves neither file.

The repeat protocol adds exactly two subcommands under the same group, and no new top-level group:

```text
bencheval study protocol <protocol-id> --blocking-seed <seed> --output <exclusive-path>
bencheval study protocol-verify --lock <path> --proofs <dir> [--output <exclusive-path>]
```

`--proofs` names a directory holding one `private_proof_v1` object per run, in a subdirectory named for its run id. Each slot keeps its own object: a directory concatenating per-run artifacts has no inventory and is refused by the unchanged reader, as is a proof whose evidence, run plan, or proof metadata changed by one byte. There is no `protocol run`, no scheduler, and no automatic launcher; the 120 runs are ordinary runs an operator confirms normally.

Actual execution deliberately reuses the existing entry point:

```text
bencheval run bfcl-v4-live/<slice> --model <id> --provider <id> --diagnostic
bencheval run bfcl-v4-tool-order-v1/<slice> --model <id> --provider <id> --diagnostic
```

There is no `study run`, automatic paired launcher, background scheduler, or reference-model panel in the first release. Operators choose and confirm each charged run normally. The report command is read-only unless writing an exclusive output file; all validation errors are `BenchEvalError`, produce no partial output, and return nonzero through the CLI.

The existing `run`, `compare`, `report`, proof, and evidence schemas remain compatible. `EvidenceRecord` additions are optional. Existing compare continues to require identical benchmark/slice identities and is not reused for cross-population exposure semantics. The console later adds an Exposure section to the existing Compare page through `application.operations`; it does not parse CLI output or gain page-local rules.

### 22.7 Operations and fitness gates

The exposure extension uses the existing `bfcl` dependency group, provider credentials, run roots, wall/cost budgets, private proofs, and dev-box runbook. No new daemon, port, external store, dependency group, or secret is introduced. The first operations sequence is:

1. exact wheel/upstream data and CLI compatibility probe without provider charge;
2. exact run-owned overlay/import and installed-tree immutability probe without a model call;
3. tiny Live and tool-order runs marked `plumbing_only`;
4. reviewed population/precision/cost decision;
5. charged research populations and private proofs;
6. deterministic report verification on a copied proof/root;
7. only then decide whether the capability is useful enough for broader UI or a second transform family.

Fitness gates are AR-24–AR-32 and QS-20–QS-27. In addition:

- `make check-production-v1` must stay green for software changes;
- exact upstream/wheel/overlay hashes and official CLI results are real acceptance evidence; injected runners or synthetic benchmark rows are diagnostic only;
- the Live report cannot claim pairing or contamination;
- the tool-order contrast alone never establishes contamination or novel problem solving; inferential statistics require its declared population/analysis gate to pass;
- a copied `exposure-study-lock-v1` manifest plus both named private proofs must reproduce report validation without the source checkout or mutable installed overlay;
- a retrieval audit is not a release dependency for model-only BFCL studies.

### 22.8 Architecture decisions

- **ADR-EX-01 — ACCEPTED:** measure benchmark-specific dependence/exposure sensitivity, not model cleanliness, provider intent, or a decontaminated score.
- **ADR-EX-02 — ACCEPTED, clarified by ADR-CF-02:** no runtime/generator/scorer fork or custom egress allow-list. Only the declared registration metadata exception in §23 is permitted; it cannot masquerade as unextended upstream code.
- **ADR-EX-03 — IMPLEMENTED:** retain `network_policy` as intent and add orthogonal effective-access/retrieval fields. Historical rows remain unknown; unavailable concrete access proof remains unknown.
- **ADR-EX-04 — IMPLEMENTED.** Read-only studies use ordinary runs and verified proofs. X4 shipped the scoped console view. The study never replaces either score.
- **ADR-EX-05 — IMPLEMENTED for the first model:** X0–X3 preserve exact wheel/CLI, overlay, native-score, and copied-proof evidence. This does not qualify new model registrations or providers.
- **ADR-EX-06 — ACCEPTED:** relation class and behavioral fidelity are separate; choice/tool order is representation-equivalent even when model behavior changes.
- **ADR-EX-07 — ACCEPTED:** BFCL Live precedes a balanced tool-order pair; MATH()/DyVal and controlled training remain deferred for the frontier-first product.
- **ADR-EX-08 — ACCEPTED:** no generic transform abstraction before a second family and an informative first study create demonstrated reuse pressure.

### 22.9 Risks, intentional debt, and revisit triggers

- **Live distribution confounding:** a large BFCL Live gap may reflect freshness, difficulty, language, or category mix. Mitigation: stratify and retain native population facts; never estimate contamination from the raw gap. Revisit if a matched Live/non-live subset becomes officially available.
- **Order transform confounding:** a gap may be general position bias rather than item memorization. Mitigation: balanced positions, paired flips, and explicit dependence wording. Revisit with a second representation transform only after the first result is informative.
- **Provider variance:** one canonical and one variant pass can differ randomly. Mitigation: run-variance/precision spike before inferential claims; do not begin with several arbitrary seeds.
- **Overlay complexity:** copying a heavy package may cost disk/time or interact with imports. Mitigation: E0 measures it; reject the transform rather than patch upstream if a byte-identical isolated overlay is not reliable.
- **Access evidence overclaim:** official configuration may not prove every network path. Mitigation: closed proof requirements and conservative unknown/uncontrolled values. Revisit when an official runner exposes stronger introspection.
- **Retrieval audit unreliability:** LLM judges can miss or hallucinate evidence. It remains deferred/diagnostic. Revisit only with real transcripts and a reviewed protocol.
- **Intentional BFCL specificity:** two small modules/manifests may duplicate future work. This is cheaper than premature plugins; refactor only when a second family passes equivalent identity/fidelity/official-scorer gates.

### 22.10 Implementation guardrails

- Never change installed packages, runtime/handler/generator/scorer logic, or silently change provider prompt/tool behavior. The sole Python/config-byte exception is the declared registration-only copy delta in §23; its identity is shared across arms and retained separately from data variants.
- Never derive effective access from `network_policy`, `requires_sandbox`, a benchmark name, or lack of observed retrieval.
- Keep transform materialization in `bfcl_study.py`; keep native scoring in `bfcl_native_adapter.py`; keep analysis in `exposure_report.py`.
- Keep study YAML declarative and closed. No Python entry points, templates that execute code, generic transform names, or arbitrary file paths from config.
- A new transform algorithm, source population, or balancing rule gets a new immutable identity/version; finalized proof bytes are never rewritten.
- Tests must discriminate missing/asymmetric populations, axis/access drift, package mutation, symlink/hardlink/path swaps, scorer-byte drift, smoke overclaim, and positive retrieval-audit interpretation.
- Test substitutes may verify deterministic local failure handling only and carry the repository-required justification; they cannot prove BFCL, access controls, provider behavior, exposure results, or readiness.
- Do not expose the new report in the UI until CLI/domain contracts and copied-proof verification pass. UI remains a projection and cannot loosen claims.
- Do not add a third-party statistics, transformation, sandbox, or training dependency without a new architecture review and evidence that the standard library/current stack is insufficient.

### 22.11 X5 continuation decision — 2026-09-10

**ADR-EX-09 — selected:** continue the engineering product and the narrow BFCL study capability; stop expansion to a second transform family or a shared transform framework at this checkpoint. This resolves X5.1/X5.2, not X4 integration/readiness, U3/U4, Tier-2, or the original contamination-reduction research question. G-09/G-12 and G-13–G-15 remain separate research and engineering obligations.

**Evidence used.** The merged implementation baseline is `61bc662` (PR #13). On 2026-09-10 the operator-host source/config file hashes matched that baseline; the existing report verifier reproduced these three locks with cwd `/tmp` and no study argument. No experiment inputs, outcomes, or locks were rewritten.

| Evidence | Observed result | Decision limit |
|---|---|---|
| X2.4, report `729d3e67…`, lock `43fa79b1…` | Non-live 293/340; Live 256/356; raw difference −14.3 points, Newcombe 95% interval [−20.1, −8.3]. | Useful warning that the canonical result does not transfer unchanged to this different population; freshness, task difficulty, and category composition are not separated. |
| X3.5, report `8e68e7d1…`, lock `2949d3db…` | Same-cohort canonical 167/200, variant 165/200; 18 discordant pairs, directional exact-binomial p≈0.815. Recorded unchanged-repeat discordance was 6. | The 18-versus-6 ratio is descriptive, not a test that the variant caused excess instability. Mechanical representation fidelity is not proof of contamination mitigation. |
| CF4.1, report `601ae052…`, lock `d0bb583a…` | Official canonical/variant 178/200 each; repeat 179/200; 24 versus 23 discordant pairs. The frozen producer misclassified 25 caught inference timeouts. | Reproduction passes, but the declared `native_eligible_only` claim does not. Keep the review correction with any interpretation; no equivalence, clean-model, or cross-provider ranking claim. |

The two transformed question-file digests in X3.5 and CF4.1 match; the latter adds the separately bound registration, not a different tool-order treatment. The first study's result is evidence of case instability worth investigating, not yet a reason to select a different model. CF1–CF3 and the CF4 review did change engineering decisions: explicit API/registration binding, locked host preparation, and inference-error attribution replaced unreliable assumptions. No measured downstream model-selection or contamination-removal benefit has been demonstrated.

**Cost and operator effort.** CF4.1 retained 390,902 input and 175,921 output tokens, corresponding to the recorded $0.87 list-price estimate; 25 timeout records have no usage, and no account-ledger bill was observed. X2.4's roughly $1.45 is a historical estimate, not metered cost. Human/agent engineering hours were not instrumented, so no ROI or labor-saving percentage is claimed. The sequence of package, provider-binding, clean-host, and error-attribution fixes shows that compatibility and review effort, not the observed token bill, has been the practical constraint.

The original primary two-arm proofs occupy 7,854,907 logical file bytes for X2.4, 5,343,956 for X3.5, and 5,474,831 for CF4.1, excluding repeat proofs, archives, caches, and run-owned package copies. These historical proofs omit generation records now retained by the fixed adapter, so they are not a future size bound. One warm verification pass took 0.30–0.50 seconds per pair on the operator host; this is an observation, not a throughput/UI scale claim. There is no evidence here for a new proof store, caching service, deduplication framework, or object-storage dependency.

**Rejected continuations.** Do not spend the remaining budget on an automatic model/seed sweep, promote timeout-filtered CF4.1 subsets to the primary result, or add a second family merely to justify reusable abstractions. Do not abandon the evidence layer either: the Live contrast and attribution correction have already exposed assumptions a canonical scalar score hides. The selected middle course is the existing local proof/report design plus bounded usable integration.

**Next falsifiable research question.** On a fixed cohort and one confirmed serving configuration, does a separately predeclared tool-order variant cause more valid case flips than an independently executed unchanged repeat? Before any new call, a versioned protocol must separate cohort selection from rotation seed (v1 couples them), fix the arm/order/repeat design and analysis, define a meaningful effect and precision target, and keep infrastructure failures and retry policy explicit. A net-score p-value alone does not test that question. An invalid population remains an invalid attempt, not a reason to resample until it becomes publishable. Historical v1 selections and locks stay frozen. No new paid research arm is scheduled by this decision; X4's integration and scoped review come first. Reopen a second family only when a concrete frontier-relevant task, official scorer, fidelity oracle, and operator decision need identify real reuse pressure. MATH()/DyVal, training laboratories, and generic transformation plugins remain unscheduled.

**Engineering continuation.** The known SWE route repair remains a diagnostic slice, not a benchmark admission. Extend the existing model snapshot and endpoint confirmation to runtime-backed SWE plans; derive the Inspect selector from protocol and exact API name; run the plan doctor and launch checks before output reservation. Preserve logical evidence identity and the pinned solver, dataset, image, and official evaluator. The locked `inspect_swe==0.2.68` bridge uses a separate Codex model/tool selector, so an Inspect argv string is not proof of the provider request. Observe that bridge on a real one-instance diagnostic; do not patch upstream or guess a model/tool override to make the route pass. Reject wrong-model generation evidence before it is relabelled or evaluated.

Ownership remains `benchmark_plan.py` → `model_binding.py` / `doctor.py` → `control_plane_executor.py` / `swebench_adapter.py` → existing evidence/proof retention. No new module, provider protocol, dependency, or proof schema is required by the selected correction. R5.1 is implemented on that ownership (2026-09-10, independent review pending): the planner snapshots the binding for `swebench-native` runtime plans, `swebench_adapter.preflight_swebench_launch` is the one launch-identity resolution behind the doctor's `swe_launch_identity`, the console preflight, and the executor's pre-reservation gate, and positive generation identity is required before any prediction is relabelled or scored (a log naming another model or endpoint is `runtime_config_drift`; no attributing log is `runtime_output_unparseable`); historical snapshotless plans still deserialize and require replanning. Contracts: `tests/specs/test_swebench_binding_contracts.py`. Independent review accepted 2026-09-10. R5.2's real diagnostic then proved the bridge identity on both retained attempts and returned one concrete incompatibility instead of a pass: the locked inspect_evals 0.8.0 scorer exports the whole-tree `git diff --cached <base_commit>` of an official image whose checkout differs from the base commit by file mode alone, so official `swebench==5.0.1` cannot apply the exported patch; an uncharged rehearsal showed a per-sample `setup` (blob-identity guard, `core.fileMode=false`, mixed reset to the base, `.codex/` excluded) restores a one-file export that applies cleanly, reachable through the pinned loader's `Sample.setup` without upstream changes (roadmap R5.2). That preparation is now materialized on the generation row only, derived from the verified source row's `base_commit`, retained with its recipe and digest in the transformation manifest, and required of the retained generation log (exact script, successful execution before the first model call) before any prediction is relabelled or scored; it normalizes the executable bit alone and refuses any other image difference before inference. With that preparation the lane completed end to end on 2026-09-14: a genuine Codex-bridge patch on the declared route reached the unchanged official evaluator, applied, and resolved the instance (roadmap R5.2, attempt 4, proof `sha256:a23af3fc…`). The row stays `executable: false` and diagnostic-only. After that packet, X4.1 adds study validation/report/reproduction to the existing Compare surface through typed application operations. It delegates all calculations and population refusals to `exposure_report.py`; it never upgrades historical reproduction to scientific acceptance, and a reproduced report it displays must hash to the digest the verifier proved, so bytes replaced on the output path after verification are refused rather than shown. X4.2 reuses existing integrity tests and closes concrete remaining gaps: the reproduction read-back now goes through the untrusted-leaf reader behind that digest check, and the CF registration manifest and its copied upstream registry travel privately and are omitted publicly; X4.3 supplies the final scoped review. General console hardening is not a prerequisite for these bounded journeys.

### 22.12 Prospective repeat protocol — 2026-09-15 (X6.1–X6.3 accepted, X6.4 deferred)

**Source and scope:** concept G-09/G-12, C-10/C-13/C-14, X5's fixed-cohort excess-disagreement question, and [`context/bfcl-repeat-protocol.md`](context/bfcl-repeat-protocol.md). PR #15 is merged as `b42d6b2`; no old engineering gate is reopened. This is a design qualification packet, not a new readiness claim or a frozen paid experiment.

The selected route began with an unpaid feasibility check over separately bound cohort and treatment artifacts, followed by a small repeat-analysis extension over ordinary runs and private proofs. The first candidate uses the existing 200-case selection and exact v1 derived bytes. Its legacy selection and rotation seed remains coupled. Artifact references support replication with that treatment. A larger cohort or a different treatment needs a separately versioned identity and compatibility proof. The original decision ruled out another one-pass 200-case run, doubling the sample without power qualification, a provider panel and a generic experiment scheduler.

**Evidence changing the plan:** initial hypothetical-model calculations in the protocol give only 21–33% rejection probability at a five-point excess for the ten-block/200-case design, and about 52–75% for twenty blocks/400 cases. These are uncharged planning simulations, not observed LLM power or acceptance evidence. The proposed 80% power and five-point interval-half-width targets are not met/proven. X6.1 must resolve repeat design, effect-interval assumptions, and the likelihood of completing a strictly eligible population before code breadth or paid work. A no-go is a valid completed investigation.

**Analysis boundary:** A is a fresh canonical anchor, B the fixed treatment, C a fresh canonical repeat. The statistic is `mean(1[A != B] - 1[A != C])`, not the old A/B pass-rate delta. Randomization occurs at the declared B/C execution-block slots; the test must use that assignment space, preserve repeated-source dependence, and retain chronological and failure information. An inference failure invalidates the primary population rather than becoming an official wrong-solution observation, a discarded triple, or a reason to retry until clean. Provider/interference assumptions and inference limits are explicit in the protocol.

**Conditional source ownership, not code requested yet:**

```text
docs/context/bfcl-repeat-protocol.md  - Proposed method, inputs, precision/failure rules, and unpaid qualification evidence.
src/bencheval/exposure_protocol.py   - PROPOSED after X6.1 go: closed protocol, block/round/slot identities, schedule validation; no launch or scoring.
src/bencheval/exposure_repeat.py     - PROPOSED after X6.1 go: inventory-bound multi-run analysis and portable protocol/report lock; no scorer or store.
src/bencheval/stats.py               - Existing numerical owner; only qualified finite-assignment/interval functions would be added.
src/bencheval/cli.py                 - Thin explicit protocol commands only after RED contracts; no study-run scheduler or automatic retries.
src/bencheval/proof_bundle.py        - Existing verified-input loader; private_proof_v1 and prior byte identities stay unchanged.
```

Reuse existing source/selection/variant/registration validation through narrow public helpers if needed; do not copy the current report's identity checks into a second implementation. A new protocol lock must bind all actual block/arm/round proofs, retained protocol/schedule/input artifacts, and report bytes outside those inventories. It must not manufacture one aggregated run, weaken the two-proof study lock, or add a store/index. A console view, new seed API, and generalized protocols stay deferred until the first useful repeat-analysis result. X6.1's real-planner/installed-loader spike determines whether ordinary exact-id block slices suffice; a direct handler invocation is not that proof.

**ADR-EX-10 — design qualification.** X6.1–X6.3 qualified a bounded method. X6.4 remains deferred until a concrete operational decision warrants its eight-point minimum detectable effect. A campaign ceiling alone never triggers execution.

## 23. Config-first capability recovery (ACCEPTED design; CF1–CF2 implemented and live-proven 2026-09-08, `terminus-2` admitted 2026-09-09 and draft again since 2026-11-30 when the Ollama Cloud subscription ended, CF3.1 implemented and rehearsed on a clean host 2026-09-09, CF3.2 review accepted 2026-09-09)

### 23.0 Evidence and source reconciliation

- **Current intent:** concept-zero G-13–G-15 and the user correction of 2026-09-08 require supported benchmark preparation, config-first onboarding, and evidence about transformation effects. A checklist completion percentage is not a capability or research-validity measure.
- **Verified at the CF baseline.** Typed YAML registries, the OpenAI-compatible endpoint resolver, four native-harness paths, two runtime paths and first-model BFCL studies. See §1 for subsequent narrow CyberMetric admission.
- **Contradicted by execution (at design time):** `ollama-cloud` was labelled admitted but its `kind: ollama` was rejected by `resolve_openai_compatible_launch`; GPQA special-cased `bytellm`; Harbor maps runtime IDs in Python; the external CLI agent path deliberately records no authoritative pass because verifier wiring is missing. CF1 closed the first two (direct `openai_compatible` Ollama Cloud profile; protocol-derived Inspect namespace); the runtime/agent items remain for CF2.
- **Pinned upstream limit:** BFCL generation and evaluation both look up `MODEL_CONFIG_MAPPING`. The [pinned integration guide](https://github.com/ShishirPatil/gorilla/blob/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/CONTRIBUTING.md) documents adding a `ModelConfig` and reusing a compatible handler, not a dynamic CLI plugin hook. Directly constructing a handler does not prove the CLI path.
- **Adopted routes:** the existing pinned BFCL package/handler and [Ollama's direct OpenAI-compatible cloud API](https://docs.ollama.com/integrations/droid). Local credentialed probes reached `qwen3.5:397b` through `OpenAICompletionsHandler`; official CLI registration/scoring is still unproven. No dependency upgrade, new gateway, local Ollama remote bind, or firewall change is required for this route.
- **Native agent evidence:** [Harbor's agent interface](https://www.harborframework.com/docs/agents) supports names and installed `BaseAgent` import paths. Read-only inspection found both routes and `terminus-2` in dev-box Harbor 0.17.1. Latest online examples do not override that installed API; CF2 must capture its exact version/config before live acceptance.
- **Historical/stale:** earlier R/U checkmarks describe bounded work, not all model/profile combinations. The first X0–X3 experiments and all finalized proof/lock bytes remain valid historical evidence. §23 clarifies future binding behavior; it does not rewrite those runs or promote their claims.

### 23.1 Drivers and quality scenarios

- `G-13` / `AR-33–AR-34`: a user adds another model/provider on a supported protocol using config only. The actual API name, endpoint, native registration, and handler must match the confirmed plan. Verify with at least two newly configured model entries, not one hardcoded Qwen branch.
- `G-14` / `AR-35`: a supported native agent interface produces an official benchmark result. Agent self-report and process exit remain non-authoritative. Verify a real Harbor agent-profile run with null runtime identity and the retained official reward.
- `G-15` / `AR-36`: a clean supported host follows a declared dependency recipe and plan-aware preflight. Verify install/preflight/run without borrowing a developer's venv or modifying source. Docker/credentials remain external prerequisites, not a new BenchEval service.
- `Q-19–Q-22` / `QS-28–QS-31`: unsupported protocol/driver/handler, changed registration, missing official verifier, and absent dependencies fail before a claimed successful run; old proofs and reports remain readable and reproducible.

### 23.2 Candidates and selected architecture

**Keep literal upstream registries and per-model exceptions:** smallest code delta today, but every unsupported model reopens a manual source-edit decision. Reject as the product direction: it fails G-13 even when direct API calls work.

**Selected: typed binding resolution plus native configuration bridges.** Keep the same CLI, process model, registries, executors, evidence, and proof store. A small model-binding resolver turns declarative model/provider data into a frozen, non-secret launch contract. Adapters translate it into existing native inputs. BFCL gets a deterministic registration-only package-copy delta; Harbor uses its existing agent-name/import interface. Two proposed modules have bounded ownership in §23.5. This adds no service, database, queue, plugin marketplace, remote API, or required dependency. Existing pinned dependencies/licenses remain in place; inference cost is usage evidence, not an enforced dollar guarantee.

**Generic plugin engine or universal proxy:** reject. It would own protocol rewriting, lifecycle callbacks, arbitrary executable config, and scoring risks the official adapters already handle. Likewise reject an in-memory BFCL dictionary monkeypatch wrapper: it hides a changed launch contract while giving weaker retained evidence than an explicit copied-file delta.

Adversarial revision: registration must be shared by canonical, variant, and repeat; a candidate-only registration confounds treatment. A name/marker alone is not provenance. Provider names and model families must not choose a transport. Support lists must not enable incompatible combinations. These are acceptance requirements, not future polish.

### 23.3 Proposed configuration and resolution contract

The fields below were proposed on 2026-09-08 and are **implemented** by CF1 (`model_registry.py`, `provider_registry.py`, `model_binding.py`; roadmap CF1.1); the text stays as the design record. Extend existing YAML owners; do not create a second model registry.

- `config/providers/<id>.yaml`: keep `provider.id` as a user-facing route identity; `provider.kind` selects a supported protocol. CF1 supports `openai_compatible`, including compatible Ollama Cloud access. `base_url_env`, `default_base_url`, and `api_key_env` remain declarative references. Unsupported native protocols produce a typed compatibility error, not an invented SDK namespace. For direct Cloud use `https://ollama.com/v1`, `OLLAMA_API_KEY`, and an optional `OLLAMA_CLOUD_BASE_URL`; do not couple this to the local daemon's `OLLAMA_HOST` setting.
- `config/models.yaml`: add optional `api_model` and closed `backend_bindings`. `id` remains the logical evidence/CLI model ID; `api_model` is the exact vendor API name, never a guessed suffix-stripped alias. Vendor family is descriptive metadata, not a protocol dispatch enum. Preserve existing serialized family labels while allowing a new descriptive family without another transport-code branch.
- `backend_bindings.bfcl`: `mode: upstream | configured`, optional `registry_id` (defaults to logical `id`), and, for configured mode only, `handler: openai_completions_fc` plus explicit `underscore_to_dot`. This initial handler key maps in code to the existing pinned `OpenAICompletionsHandler` with `is_fc_model=True`; YAML cannot name arbitrary Python or define request/scoring callbacks. Upstream mode resolves and checks the real registered API name/flags; configured mode requires an explicit API name.
- The [pinned `ModelConfig`](https://github.com/ShishirPatil/gorilla/blob/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/constants/model_config.py) also requires descriptive metadata. Reuse `display_name`; allow optional model `reference_url`, `organization`, and `license`. If absent, the registration identifies the public provider endpoint as its hosting reference and labels organization/license `unknown`, rather than inventing vendor or licensing provenance. Unavailable input/output prices remain `None` (unmeasured), never zero/free. These values are retained in the registration payload, not used as transport dispatch rules.
- `config/bfcl-v4-supported-models.yaml` remains the base version/upstream pin and legacy upstream allowlist. New configured registrations come from the validated model binding; do not duplicate their model definitions in a second overlay-registration list. Never overwrite or relabel an existing upstream key.
- Shipped legacy rows receive explicit bindings where needed. Missing new fields in old config preserve established adapter behavior; do not introduce a generic name-rewriting heuristic. New configured routes must use the explicit contract.

For example, the selected future model shape is:

```yaml
id: ollama-qwen3.5-397b-fc
family: qwen
display_name: Qwen3.5 397B via Ollama Cloud (FC)
provider_route: ollama-cloud
api_model: qwen3.5:397b
backend_bindings:
  bfcl:
    mode: configured
    handler: openai_completions_fc
    underscore_to_dot: true
```

`model_binding.py` resolves logical ID, API name, provider ID/protocol/public endpoint identity, adapter/native registry ID, handler key, normalization flags, and a canonical SHA-256. It returns data, not a client or subprocess. Provider credentials are resolved only at launch by `provider_registry.py`; neither binding nor hash contains secret values.

New `RunPlan` payloads retain optional `model_binding` and, when applicable, `judge_binding` snapshots before confirmation/output launch. The snapshots carry their digests; CLI/UI confirmation must include them. HLE prediction and judge phases resolve their own model/provider binding instead of silently sending the judge to the candidate provider. GPQA derives its Inspect namespace from protocol/backend binding, not from `provider_id`. Adapter-specific defaults/parameters are captured honestly; a field is not advertised as controllable unless the selected native handler supports it.

Evidence keeps `model_id` logical and `provider_id` primary. Retain `execution/model-binding.json` (including any judge binding) as an ordinary referenced artifact; use existing `adapter_metadata` for `model_binding_sha256`, effective API ID, and native registry ID. Existing evidence fields/proof formats remain additive; no new registry service or database is introduced. All callers, including direct executor and console entry points, enforce the same resolution/preflight boundary. A changed binding requires a new plan/confirmation, never a silent late substitution.

### 23.4 BFCL registration-only package route

The installed package is read-only. `bfcl_package.py` owns one shared package-copy/verifier implementation for registration-only and registration-plus-variant runs; move the existing BFCL copy checks rather than duplicate them. `bfcl_study.py` keeps only data-transform/variant responsibilities.

1. Verify the base distribution/version, reviewed registry-file digest, and catalog data pins. Resolve the selected upstream or configured binding before provider charge.
2. For configured mode, copy the package into the exclusively owned run root using real copies, not cache hardlinks. Generate exactly one appended registration in `constants/model_config.py` using a fixed renderer and validated primitive values. Existing file bytes remain an exact prefix; existing registry entries cannot change. All other code, handlers, generator, scorer, config, and answer files remain byte-identical.
3. Use that same registration content for canonical, variant, and repeat. The variant adds only its separately declared question-file changes. Invoke the real `bfcl generate` and `bfcl evaluate` entry points from the copy; direct class calls are not acceptance evidence.
4. Retain `execution/bfcl-registration.json`: schema/version, base package/upstream identity, original and generated file hashes, logical/registry/API names, handler and FC/normalization flags, canonical registration payload and digest. Reference it from every row. Keep it separate from `study/variant-manifest.json`, because ordinary runs select no study and all arms need registration.
5. Stamp an effective harness identity such as `bfcl-eval@2026.3.23+registration-<full-sha256>`, while retaining the base version separately. Before/after both phases, verify the exact permitted changed-file set, registration, data, and unchanged installed tree. Drift fails closed under existing failure classes.

Initial configured-model runs require explicit diagnostic execution even on the canonical benchmark; they do not borrow its model/provider admission proof or register `passed`. Profile qualification is a later evidence-backed action. Official score JSONL remains sole verdict authority, including the existing narrowly verified post-score latency-summary exception; do not widen that exception for onboarding.

Proof loading/reporting must bind the retained registration bytes and effective harness identity, not trust a suffix or arbitrary metadata claim. The same digest is required across paired arms; candidate representation remains bound to its own derived files. Old unextended proof/lock/report bytes still reproduce exactly, with no new null/default fields added to historical report output. New registration fields appear only when present. Keep the separate two-proof study lock and existing proof inventory format; no new store or study bundle.

### 23.5 Source tree, ownership, and dependency direction

§17 and §20 continue to cover every unchanged production module. CF changes only these owners and added the two files proposed for CF1 (implemented 2026-09-08):

```text
src/bencheval/
  model_binding.py           - CF1 (implemented): pure resolved model/native-binding DTOs and digest; no credentials, SDK clients, launch, scoring, or UI imports.
  bfcl_package.py            - CF1 (implemented): BFCL-only fixed registration rendering, owned package copy/verification, and registration manifest; no model calls or scoring.
  model_registry.py         - Typed model/API/backend config; no per-vendor dispatch logic.
  provider_registry.py      - Protocol/public endpoint resolution and launch-only credential env; no benchmark semantics.
  runtime_registry.py       - Typed native runtime-driver binding, not a Python runtime-ID lookup table.
  agent_registry.py         - Typed native agent binding and scaffold/draft/admitted policy; config labels never prove execution.
  domain.py                 - Additive frozen plan binding snapshots; preserve legacy reads.
  benchmark_plan.py         - Resolve compatibility/bindings before confirmation; never import optional harness packages just to list/core-plan.
  doctor.py                 - Verify the resolved plan's native model/driver/dependency requirements before charge; no optimistic registry-only readiness.
  control_plane_executor.py - Consume the frozen binding and route actors through their benchmark-owned adapter/verifier; no generated registration source or scoring rules here.
  bfcl_native_adapter.py    - Official CLI lifecycle, binding/package integration, and the existing score parser.
  bfcl_study.py             - Deterministic data transform and variant identity; consume shared package staging, not model registration semantics.
  gpqa_adapter.py           - Protocol-to-Inspect binding and official log authority; remove route-name special cases.
  hle_adapter.py            - Per-phase candidate/judge bindings; preserve official scripts/data/judged authority.
  terminal_bench_harbor.py  - Config-selected native runtime/agent through Harbor and retained official reward; no runtime-ID-to-agent mapping in execution logic.
  external_agent_adapter.py - Legacy non-authoritative CLI path; never claim scored support until a real verifier route replaces it.
  evidence.py               - Existing logical axes and additive binding metadata only.
  proof_bundle.py           - Inventory-bound registration/binding reads and ordinary artifact retention; no registry execution.
  exposure_report.py        - Validate binding/registration equality for new proofs; preserve old locks; no model selection or launch.
  cli.py                    - Stable flags and shared plan/doctor operations; no backend compatibility patches in handlers.
  application/{dto,operations}.py - Project the same compatibility/binding data; no second resolver.
  ui/pages.py               - Honest available/unsupported views; never turn declared admission into launch readiness.
config/{models.yaml,providers/,runtimes/,agents/} - Sole declarative onboarding inputs; no embedded scripts/secrets.
tests/specs/                - CF behavior RED contracts; no documentation text/count assertions.
```

Direction: registries/types → pure binding resolution → planner/doctor → native adapter → evidence/proof → report/application/UI. BFCL data transformation and model registration compose through one package staging owner; neither imports the UI or reimplements the scorer. Optional BFCL/Harbor SDK imports stay at their concrete verification/launch boundary so core installation remains dependency-light.

### 23.6 Runtime and agent onboarding

CF2 extends runtime `launch` with a closed `harbor` binding: an explicit upstream agent selector and, where required, a code-owned installation recipe key for the existing Codex/Claude integrations. Backend driver selects behavior; the user-facing runtime ID does not. Preserve the existing noninteractive commands, version pins, credential separation, and evidence identity when migrating shipped profiles.

Agent config becomes a discriminated native-binding shape. Keep legacy `kind: external_cli` readable and non-authoritative. Add `kind: harbor` with exactly one `harbor_agent` or `harbor_import_path`, typed non-secret native kwargs, declared supported harnesses, and version/source identity. Import paths refer to operator-installed implementations of Harbor's existing interface, not inline code or download URLs. Preflight checks the installed factory/interface and captures its implementation identity. No new agent plugin protocol is designed.

New actor plans carry an optional frozen `actor_binding` snapshot, owned by the existing domain/runtime/agent types and included in confirmation. Retain its non-secret selector, implementation/version identity, effective kwargs and digest as `execution/actor-binding.json`, referenced by evidence with `adapter_metadata.actor_binding_sha256`. A changed binding invalidates confirmation; do not reconstruct historical bindings from today's profiles. This uses ordinary proof artifact retention, not a new actor registry or proof format.

The first real candidate is `terminus-2` on Terminal-Bench; its presence in Harbor is not BenchEval admission. A known wired native profile in `draft` may run only with explicit diagnostic opt-in; scaffold always rejects, including MOMO. Enforce this on planner, direct executor, and UI paths. After independent official-score proof, admit only the demonstrated profile/combination, never every Harbor agent or arbitrary external CLI.

Dispatch `--agent` through the benchmark adapter and Harbor's official verifier, not through an alternate host command that bypasses scoring. Evidence has `agent_id`, null `runtime_id`, and retained agent version/config/source identity (including native defaults); it must not masquerade as an existing runtime. Model-only benchmarks still reject agents. SWE remains its separately demoted diagnostic. Missing official results fail as today; an agent's exit zero, stdout, or writable result JSON cannot pass.

### 23.7 Deployment, compatibility, and research continuation

Keep one checkout/local process and the existing locked dependency groups. Core/wheel/UI installation and a live BFCL/HLE/Harbor environment are different support claims. CF3 supplies a short per-benchmark preparation recipe and extends doctor to consume the same resolved benchmark/slice/model/actor selections as planning; no new installer engine, Docker service, or environment scheduler is selected. Test on a clean supported host/venv with Python/uv and the explicitly named external prerequisites, not the already prepared study checkout. Decided interface (CF3.1 dev-spec, 2026-09-09; contracts in `tests/specs/test_supported_host_preflight_contracts.py`): `doctor.run_plan_doctor(plan)` is the single preflight — it takes the frozen `RunPlan` the planner produced (so admission, model-only, provider, and binding refusals happen before any probe), dispatches on `harness_kind`, and reports the resolved `selection` (benchmark, slice, harness, runtime/agent, provider, model, judge, binding digests), the harness's `PreparationRecipe` (one code-owned `uv sync` command per harness kind plus named external prerequisites; its execution context is a BenchEval checkout at its `uv.lock` — an installed wheel or exported bundle plans and preflights but cannot prepare, and failing preparation checks cite the hint that says so), and the `host` roots (config source `checkout` | `bencheval_home` | `wheel` | `config_tree`, results root, `preparation.context` `checkout` | `installed_wheel` | `config_bundle`). The CLI form `bencheval doctor <benchmark>[/<slice>] --model … [--runtime|--agent] [--provider] [--diagnostic]` and `OperatorOperations.preflight(request)` call it; the executor's real-runner preflight for all four executable families (Harbor, Inspect, HLE, BFCL) calls it before any output is reserved, keeping the adapters' launch-time identity checks; credentials are checked on the routes the plan resolved (the candidate's model binding snapshot, else `provider_id`; the judge binding snapshot for HLE) through the same launch resolver the adapters use, so a registered model that declares no `provider_route` and runs on `--provider` or the shipped default fails preflight before reservation (CF3.2 review F001, fixed 2026-09-09; the model's declared route is only the legacy `--backend`/`--profile` form's input); model-only GPQA gains no Docker requirement; every config bundle must ship `config/agents`. The clean-host rehearsal (roadmap CF3.1) established two preparation facts now encoded in the tree: CPython 3.12 is pinned by `.python-version` because the locked harness wheels have no 3.14 build, and `inspect-ai` (0.3.287, the newest release whose web browser tools inspect-evals 0.8.0's task registry still imports) checks an `openai` floor at runtime that it does not declare (3.4.0), so the project constrains `openai>=3.4.0` and pins Harbor 0.17.1 directly instead of through `inspect-harbor`, whose litellm range had capped openai at 2.x; the doctor's `inspect_openai_client` check reports that floor before any reservation. Support vocabulary for the CF3.2 matrix: *registered* (config row validates), *compatible* (the planner accepts the combination), *preflight-ready* (plan doctor `ok` on the host), *live-proven* (a registered run of exactly that combination); an admission flag alone is none of the last three.

Old config/plan/evidence reading and existing public CLI flags remain compatible. New fields are optional for legacy reads; migrate shipped configs deliberately and retain their existing effective behavior. Never infer missing historical binding from today's config or change historical proof/lock bytes. A new execution always resolves and confirms its effective binding before launch. Test old locks, new registered proofs, source-removed reproduction, and wheel/config-bundle delivery through actual APIs; do not test prose or documentation counts.

CF4.1 reused the frozen 200-case design for the second serving configuration. Timeouts prevented the declared inference. Keep the descriptive result and the proof lock. The former allocation provides no instruction to launch further trials.

Interpretation stays within-model/serving-configuration sensitivity. Different providers/handlers do not become a bare-model ranking. The existing study seed controls both selection and rotation; changing it is not a fixed-cohort rotation-only experiment. Predeclare and version any separation before further-seed claims; do not rewrite current selections. More models/seeds or a second benchmark family require measured information value under X5, not a generic transform framework. Proof integrity still does not certify unpolluted model capability.

### 23.8 Decisions, risks, and peer guardrails

- **ADR-CF-01 — ACCEPTED:** config-first is an end-to-end user capability on supported drivers, not just a registry loader. Consequence: native registration and namespace mapping are adapter responsibilities; first proof must add a further config entry without another Python change. Reject per-model exception branches and global support inferred from `admission` labels.
- **ADR-CF-02 — ACCEPTED design, implemented in CF1.2:** clarify C-10/AR-28 and supersede the blanket prohibition on a copied model-registration file changing. Permit only the fixed, retained registration delta described above, shared across arms. Reject installed-package mutation, handler/scorer forks, in-memory registry monkeypatch launchers, and arbitrary executable configuration.
- **ADR-CF-03 — ADOPTED interface.** CF2 and CF3 demonstrated the native Harbor path. The particular `terminus-2` route returned to draft. Legacy raw CLI scoring and MOMO remain scaffolds.
- **ADR-CF-04 — ACCEPTED:** close config onboarding and narrow real-run proof before adding research breadth. Existing X0–X3 evidence stays complete for its original first-model scope; no percentage of checked tasks implies generalized pollution mitigation or readiness.

Risks are bounded: a new upstream package version may break the fixed registration recipe (fail its pin check; review the recipe, not a fuzzy patch); an API may not expose enough model/alias identity (record the serving configuration and uncertainty, not a verified-vendor claim); native agent defaults may differ (capture/pin them before comparing); and new bindings may change historical report bytes (preserve old reproduction as a gate). If registration needs any additional executable-file change, or the selected agent cannot reach the official verifier, stop that lane with concrete evidence rather than widening the exception.

**September implementation record.** The admission described below was scoped to that release. The current route status is in the [proof ledger](roadmap.md#proof-ledger).

CF1.1–CF1.3 are implemented and live-proven (roadmap CF1; `model_binding.py`, `bfcl_package.py`, contracts under `tests/specs/`). Decisions taken during implementation: the plan snapshots are `RunPlan.model_binding_snapshot`/`judge_binding_snapshot` (the pre-existing `RunPlan.model_binding` literal stays the runtime-ownership axis); `--provider` defaults to the model's declared route; the registration is appended after the pinned mapping so the original file bytes remain an exact prefix; configured-registration runs pass `--diagnostic` on the executable row (CLI and console alike) and plan as `diagnostic_only`; registration provenance (`display_name`, `reference_url`, `organization`, `license`) is resolved into the binding snapshot so the effective harness identity is fixed at confirmation and the registry is never re-read at execution; every model-only launch re-checks the provider endpoint against the confirmed snapshot and fails closed on a changed override; HLE launches both phases with the snapshot's exact API names. Review round 1 fixed three more: the binding digest's canonical form omits nulls (a later optional field never changes a retained snapshot's digest; `tests/fixtures/exposure/cf13` holds the retained CF1.3 proofs and lock as the regression), upstream bindings are checked against the pinned registry's real `model_name` at preflight and launch (an allowlisted key alone proves nothing), and the configured-registration diagnostic policy applies only to BFCL execution. The canonical digest contract is frozen as `model_binding.canonical_sha256` (compact, key-sorted JSON with nulls omitted at every depth) and is shared by CF2 actor bindings; compatibility is claimed only for snapshots hashed in that form. A retained null-including draft, should one surface, gets explicit support for its identified format, never a rewritten digest or a migration framework. CF2.1–CF2.2 are implemented against `tests/specs/test_native_profile_binding_contracts.py` and `tests/specs/test_native_agent_scoring_contracts.py`: runtime profiles carry a closed `launch.harbor` binding (`agent`, code-owned `install_recipe`, `setup_timeout_multiplier`; the recipe implies its agent) and the adapter launches from it, so the profile id selects nothing; `agent_registry` is a discriminated union (`external_cli` scaffold | `harbor` native with one selector, typed non-secret `kwargs`, `version_pin`, `source`); `actor_binding.py` resolves either into a digest-bound `RunPlan.actor_binding_snapshot` retained as `execution/actor-binding.json`, with launch refusing a profile edited after planning; a draft native agent plans as `diagnostic_only` and launches only with explicit diagnostic on planner, executor, CLI, and console (`resolve_launchable_agent`); native agents launch host-side through Harbor's LiteLLM backend on the confirmed model binding (`--model <namespace>/<api_model>`, `--agent-kwarg api_base=`), the provider key travelling only through the mode-0600 `--env-file`; kwargs named after routing/lifecycle parameters or credentials are refused; only the official verifier reward scores and a mismatched `agent_info` forfeits the pass. Import-path agents validate in config but are refused at launch until an actual implementation is exercised (CF2.3). The independent delta review added five guards: the planner and executor refuse any agent on a model-only adapter whatever the profile declares; strings Harbor's kwarg parser would retype (`True`/`False`/`None`, JSON scalars) are quoted and surrounding whitespace is refused; the launch identity (binding drift, installed selector, credential alphabet, endpoint) is resolved before any output reservation for both actor kinds; failure rows keep the actor/model digests and the retained manifest; agent rows fold the actor digest and the effective env/proxy identity into `runtime_config_hash`. CF2.3 live evidence is recorded in roadmap CF2.3 (Terminus-2 official reward 1.0 as diagnostic; shipped Claude/Codex lanes re-qualified with unchanged behavior and without new manifest registrations). After independent review (2026-09-09) `terminus-2` is admitted for exactly the demonstrated combination — Terminus-2 2.0.0 with `parser_name=json` on Harbor 0.17.1, Terminal-Bench 2.1 `fix-git`, `ollama-qwen3.5-397b-fc` on direct Ollama Cloud. Admission changes neither the actor binding nor the argv, the retained run stays diagnostic, and other model/task/provider combinations are not live-proven by it. Import-path agents stay refused at launch, MOMO stays scaffold, and no old experiment needs rerunning.

## 24. BFCL mitigation research (historical reference)

The September [research record](context/bfcl-mitigation-research.md) and [design contract](api/bfcl-mitigation-contract.md) refer to §24. Their subject is constrained re-instantiation and a family-matched control. Those references do not authorize a launch or establish efficacy.

## 25. Score validity proposal

**IMPLEMENTED (`SV0`–`SV2`, 2026-12-17, `feat/score-validity`; `SV-R1`–`SV-R3` conditional)** · [Concept G-SV01–G-SV03](context/concept-zero.md#goals-non-goals-and-constraints) · [Implementation sequence](roadmap.md#current-roadmap)

For existing results, start where an operator reads the score. Use the existing report and Run Detail, with an optional check against a copied proof. Show what a score measures before calculating any difference. Change how a future run captures settings only where the first slice demonstrates a missing fact. The local process, five executable benchmarks, native grading paths, access policy, proof format and release tiers stay as defined in §§1–23. The registration check below can proceed independently of the report.

### 25.1 Evidence and requirements

**VERIFIED_EXISTING at `954fef4`.** HLE and GPQA can each emit one `aggregate_slice` row. Both adapters use `primary_pass` for success on the entire slice and store the harness accuracy separately. `report.py` counts passed rows. Legacy comparison subtracts the two rates. On the [retained HLE pair](roadmap.md#retained-acceptance-cases) this produces a valid zero pass-rate delta despite one fewer correct answer. The partial scores still contain the difference. Both plans say `limit-1` and `limit-2`. Only the judged artifacts establish which questions were actually scored.

The December 7 pilot on this baseline and the later December diagnostic records are different populations. The latter include experimental settings and scoring paths outside the admitted product. In particular, the HLE-50 file with 46 answers for 50 requests cannot pass the current native HLE completeness check. The custom GPQA answer-letter parser cannot stand in for Inspect. PR #29 supplies no production dependency. The separately reviewed scoring fixes must be checked against the implementation base when work starts.

The following requirements are proposed additions to §13.4.

- **AR-SV07 · Qualification (G-SV01, Q-SV07).** Before appending a new `passed` event, require the same population and provenance in both interfaces. Test the complete slice, an omitted task and an equal-sized substitution.
- **AR-SV01 · Native unit (G-SV01, Q-SV01).** Given scored and unscored aggregate runs, reports and Run Detail must separate native accuracy, whole-slice success and unavailable judgments. Prove all three with the retained cases.
- **AR-SV02 · Independent verification (G-04, C-14, Q-SV02).** Given only a copied proof, reproduce its native result from the inventoried authority or explain why this is impossible. An inconsistent source invalidates the explanation. Never change the existing proof verifier's verdict or bytes.
- **AR-SV03 · Population (G-03, G-SV02, Q-SV03).** Before computing a paired statistic, establish the unit and shared identity. Show where observations went. A limit slot, aggregate row or repeated epoch cannot count as an independent question.
- **AR-SV04 · Protocol (C-SV02, Q-SV04).** Given two apparently similar runs, distinguish requested settings, recorded calls and observed outputs. Keep missing historical settings unknown. Test a configuration change and a run that never launched.
- **AR-SV05 · Quality and coverage (C-SV01, Q-SV05).** A separately identified quality annotation or partial audit preserves every original outcome and states its own denominator. Verify changed keys, missing traces and incomplete coverage.
- **AR-SV06 · Attribution (G-SV03, Q-SV06).** Restrict conclusions to the intervention and controls actually observed. Require known exposure controls and a separate demonstration of score impact before estimating inflation.

**Population check for new registrations.** The CLI currently asks for one eligible instance. The console checks the planned count first. Neither count establishes membership. Reuse the plan resolution in `OperatorOperations.qualify` and the population comparison in `proof_bundle.py`. Compare the multiset of observed instance IDs with the declared plan. Move only the shared population comparison to a reusable helper. For an adapter-bound aggregate, reuse `is_bound_aggregate_population` under its existing identity and planned-slot rules. Require every submitted row to pass the applicable qualification checks, including provenance, regardless of the model's answer. A missing plan cannot establish complete coverage. Preserve non-passed states, the separate live-pilot minimum-count check and historical manifests.

### 25.2 From saved evidence to an explanation

An operator may read **recorded** facts from an evidence file or ask BenchEval to **verify** the result against a private proof. The former must work without the original filesystem. The latter requires no network, provider, judge, benchmark installation or dataset lookup. Both paths share one interpretation of the metric.

```text
EvidenceRecord rows ──► validate native counts and units ──────────► report / Run Detail
                                      ▲
private_proof_v1 ──► verified bytes ──► adapter reads native result ──► proof explanation
                                      │
                                      └── disagreement ──► stop, identify conflicting fields
```

**Illustrative operator view.** The [five acceptance cases](roadmap.md#retained-acceptance-cases) would appear as follows. Each line stands on its own. The two-question rows are smoke tests.

| Run | Recorded accuracy | Whole slice | Interpretation |
|---|---|---|---|
| HLE A | 1/2 judgments (50%) | Failed | Two answers judged. The post-judging calibration exception applies. |
| HLE B | 0/2 judgments (0%) | Failed | Two answers judged. Both were wrong. |
| HLE C and D, each | Unavailable | No verdict | Configuration drift before launch on two planned slots. |
| GPQA | 8/8 scored samples (100%) | Passed | Two distinct questions across four epochs. |

**Recorded view.** Deduplicate with the existing attempt/configuration rules. Keep distinct runs and configurations separate. Select by adapter identity, evidence shape and native authority, never by a filename or display name. Include benchmark, slice, captured version, model and judge, interpretation, run ID, scoring source, unit, planned slots when known, native numerator, denominator, accuracy, whole-slice outcome and operational caveats. Use existing eligibility including legacy infrastructure vetoes. No reads through paths from an arbitrary JSONL file.

- **HLE.** `native_score.correct / total` counts native judgments. A completed 1/2 run has accuracy 50% and failed the whole-slice criterion. A valid 0/2 has two negative judgments. An empty response with a valid negative judgment remains a scored miss and may also be counted as empty. A prelaunch failure may have one error row per slot and no aggregate row. Display its failure class and unavailable score, even when partial scores contain zeros.
- **GPQA.** Preserve Inspect's reported accuracy and counts. Distinguish scored samples, `unique_samples`, `epochs` and planned unique slots. If all three dimensions exist, reconcile sample count with unique questions times epochs using the adapter's completeness contract. An 8/8 result from two questions over four epochs represents two distinct questions. Leave absent dimensions unknown. Never reconstruct individual answers from the mean.
- **Consistency.** Require finite accuracy in [0,1], integral non-boolean counts, positive denominator and a numerator in range. Check available counts against the metric using the adapter's existing precision rule and validate the all-correct flag. Distinguish missing historical facts from contradictions. A partial, ineligible or conflicting result supplies no native headline. Keep its original values and reason visible as diagnostics. Never pool aggregate scores across runs, mix local CyberMetric and native authority, or synthesize per-question evidence rows.

**Verified view, initially HLE only.** `bencheval proof explain PATH [--expected sha256:…]` prints a deterministic JSON view to stdout. The console exposes the same operation on a selected proof, passing its displayed digest. `proof verify` remains the integrity check. Treat the proposed explanation as a private read-only view, separate from the proof's saved `report.md`.

1. Verify the input with §18.3. Bind the expected digest, if supplied, to the **same** inventory used to read the evidence and judgments. Reuse the held-directory, size and digest checks in `load_verified_proof_inputs` for the referenced `verifier_log_path` and, where required, the inventoried stderr. Only load extra bytes on request. Do not follow a stale `native_score.score_source`, search the host for a missing file or trust `hle_summary.json` as authority.
2. For a complete HLE proof, check the captured plan, row shape, native source and exit interpretation. For a nonzero judge exit, require matching recorded interpretations, the captured harness, judge command, complete small-slice judgments and the adapter's exact traceback markers. The stored stderr combines phases, so disclose that this checks consistency with the recorded exception. It cannot independently reconstruct process history. A label on its own is insufficient. A complete proof of a failed launch returns `unavailable` with its recorded reason.
3. Reuse the HLE adapter's parsing rules on the verified bytes. Reject ambiguous duplicate keys, malformed judgments, invalid counts, disagreement with planned slot counts or with the recorded metric. Where the plan supplies only limits, show native identity as observed and planned item identity as unknown. Keep the exact native `yes` and `no` semantics. Count empty or whitespace-only response strings separately from missing response data. Report how many judged rows have usable usage telemetry. Never rejudge text.
4. Return `proof_id`, `run_id`, classification, `score_status` (`verified` or `unavailable`), the metric and units above, observed coverage, source digest where present and bounded reasons. Use exit 0 for a trustworthy explanation including a documented lack of score. Unsupported adapters, legacy proofs lacking the plan, integrity failures and contradictory evidence return a domain error and exit 1 with no success payload. Legacy integrity verification and the recorded view remain available. Verification establishes agreement with the retained authority. It cannot authenticate the producer, certify task quality or grant admission or ranking rights.

### 25.3 Which comparisons are supported

**ACCEPTED & IMPLEMENTED behavior change (`SV1.2`, `ADR-SV-02`).** The existing `compare` modes estimate per-instance outcomes. When either side supplies a whole-slice result, refuse the instance comparison before matching, including mixed inputs and explicit `--mode product`. Detect the aggregate shape even if its metadata is incomplete by checking the known adapter and aggregate identity. A missing or conflicting shape cannot enable pairing. Surface `ComparisonError` with the reason and the two single-run report instructions, CLI exit 1, no new comparison artifact, and the equivalent console message. Preserve syntax, error handling for other failures and all existing per-instance output meanings. Existing automation relying on success for the HLE pair will need to use `report` on each input. Do not silently redefine `pass_rate_delta` as an accuracy difference.

**For real item rows**, keep the existing mode's provenance checks, deduplication, attempt budget and interpretation limits. Add the following coverage to successful comparisons and to diagnostic output when the existing mode can produce it. If the mode refuses earlier, preserve that refusal.

- Account for unique planned items when the plan is available, separately from physical attempts and deduplicated observations. Report eligible on both sides, eligible only on the left, only on the right and neither. Distinguish absent from observed-but-ineligible on each side, with failure reasons. Without a complete declared universe, report counts over the observed union and mark the planned total unknown. The union cannot reveal items absent from both files.
- Keep the coverage counts in a single unit within each row of the report. Distinguish planned, known attempted, scored and rejected or missing items. Show physical calls separately, including known retries. A prelaunch rejection has planned slots and zero calls. Missing response data alone cannot establish that no call happened.
- Treat response conditions as annotations. An empty answer with an official negative judgment counts as both scored and empty. A CyberMetric invalid response can count as a scored failure. Show unparseable, empty, refused and grader-error counts with their own denominators. Never add these counts to the number scored to recover the plan. Use Inspect's recorded `ScoreReason` when available and leave absent causes unknown.
- For a single valid binary outcome per matched ID, show wins on both, losses on both, recovered and regressed. The four cells sum to the paired denominator. The change in success rate is `(recovered − regressed) / paired`. The disagreement rate is `(recovered + regressed) / paired`. Both are undefined with no pairs. Keep repeated-attempt product statistics separate. Never vote, pick a favorable attempt or treat repeated samples as new questions.
- Preserve the refusal for asymmetric eligibility on a shared ID and for no eligible overlap. If a mode allows IDs unique to one file, report each side's totals and label the result as conditional on shared completion. For example, `{A, B}` versus `{B, C}` supplies one paired outcome, even when each side has two eligible records. It cannot answer how scores changed over all three. For a declared exposure study continue to reject **any** missing or ineligible required row under §22.4. A diagnostic breakdown cannot turn a failed study into a valid comparison.

For new analyses retain unrounded probabilities and display very small nonzero values in scientific notation. Report the test and denominator. For example, with 18 discordant pairs all in one direction, the two-sided exact sign test gives `2 / 2^18`, about `7.63e-6`. A test over independent pairs does not apply to multiple dependent observations per question. Compute differences on matched items before estimating uncertainty, following [Miller](https://arxiv.org/abs/2411.00640). Subtracting rates on those same items gives the same average change but loses the pairing needed for its variance. Preserve existing report and study lock bytes.

**Optional sensitivity calculation.** Apply [Horowitz and Manski’s worst-case bounds](https://www.sciencedirect.com/science/article/pii/S0304407697000778) to the intended set. For a fixed set of `N > 0` equally weighted binary questions, count each once. Given `s` observed successes and `m` unresolved outcomes, the possible success fraction lies in `[s/N, (s+m)/N]`. For the same target population across arms the possible change is `[lower_right − upper_left, upper_right − lower_left]`. These are logical bounds, distinct from sampling intervals. Use only for a declared diagnostic with known membership and valid counted outcomes. They never repair incomplete native HLE results, apply to pass@k or override a study refusal. For example, the [HLE-50 study](roadmap.md#study-receipts) includes the following `deepseek-v4-pro` diagnostic.

| Target population | 8,192 requested | 65,536 requested | What the comparison answers |
|---|---|---|---|
| Same 46 completed questions | 3/46 | 21/46 | 18 recoveries, all from empty responses, and zero regressions. The paired difference is +39.13 percentage points. |
| All 50 intended questions | 3/50 | 21 observed successes and 4 missing | Possible success fraction at the higher budget is 42–50%. The difference could be +36 to +44 percentage points. |

A higher budget is still a limit. The second row bounds the change across all possible completions. With no planned items, both bounds are undefined. Neither row replaces an official grade. The Gold sensitivity result in E-SV02 spans **three** models and has a different denominator. Only three answers were correct at the lower budget. Zero regressions among those three leave considerable uncertainty about harm on other questions.

**Reuse decision · IMPLEMENTED (`SV2.2`).** Keep `stats.py`'s Wilson, paired-difference and exact-binomial functions. Guard zero pairs at the caller. Reuse [Marin's coverage distinctions](https://github.com/marin-community/marin/blob/d73443501ee81882853e7fdedd818e80d3f944ce/lib/evalrecords/src/evalrecords/eval_stats.py#L136-L180) and test the fixed-set arithmetic against explicit completions. Its [difference interval](https://github.com/marin-community/marin/blob/d73443501ee81882853e7fdedd818e80d3f944ce/lib/evalrecords/src/evalrecords/eval_stats.py#L330-L368) takes arm summaries and cannot recover paired covariance. Its missing-cell policy covers panels of benchmarks. Defer a sampling-plus-missingness interval until there is a defined sampling population and an appropriate study. Avoid importing the package, copying its module or adopting its display thresholds for this slice.

**Future native pairs.** Unlock HLE item comparisons only with two verified judgment sets, unique matching native keys, equal dataset bytes and a declared comparison axis. Inspect also needs the item-to-epoch mapping. A changed budget is a protocol sensitivity experiment. A simultaneous change in model, judge or input requires separate attribution controls. Preserve the slice's `valid_for` and `invalid_for` restrictions even on exactly matched items. Smoke remains descriptive.

### 25.4 Ownership and interfaces

The following delta extends §§17, 20.4 and 23.5. All paths are relative to `src/bencheval/`. Only `score_summary.py` is a proposed new production module. Keep the existing CLI syntax for `report`, `compare`, `doctor` and `proof verify`. The explanations below consume local data through the same domain functions in CLI and UI.

```text
  live_proof.py               SV0  Share qualification for registration. Reuse proof_bundle.py for planned membership.
  score_summary.py            SV1  Pure interpretation of stored counts, units, coverage and reasons. No paths or grading.
  evidence.py                 SV1  Keep eligibility and authority labels. No second eligibility rule.
  report.py                   SV1  Render a per-run native summary before operational totals. Never parse raw files.
  hle_adapter.py              SV1  Share the native judgment decoder between launch and verified replay.
  gpqa_adapter.py             SV1  Own Inspect metric and completeness rules. No custom parser or epoch expansion.
  proof_bundle.py             SV1  Load explicitly requested authority bytes under the verified inventory. No scoring.
  evidence_compare.py         SV1  Guard the legacy route before indexing, then project eligible sets in SV2.
  model_compare.py            SV1  Apply the same unit guard and preserve model-axis checks.
  runtime_compare.py          SV1  Keep shared-ID eligibility and runtime checks. Expose side coverage in SV2.
  product_compare.py          SV1  Enforce the unit guard and preserve repeat allocation and stack semantics.
  application/operations.py   SV0  Resolve the plan for registration. Compose proof and run views in SV1.
  application/dto.py          SV1  Frozen private view with explicit unknown fields and reason codes.
  cli.py                      SV0  Apply shared registration checks. Bind proof explain and comparison errors in SV1.
  ui/pages.py                 SV1  Render the same units, limitations and errors on Runs, Proofs and Compare.
  domain.py                   SV2  Bind optional protocol-neutral max_completion_tokens in SliceBudget and RunPlan.
  benchmark_plan.py           SV2  Validate and freeze max_completion_tokens (required for HLE, refused on unsupported adapters) before confirmation.
  doctor.py                   SV2  Expose requested HLE settings through plan-aware selection only.
  control_plane_executor.py   SV2  Carry adapter observations into the appropriate attempt, including failures.
  stats.py                    SV2  Reuse deduplication and interval methods within their declared populations.
  retrieval_audit.py          SV2  Record what agent material could be observed and why a check could not run.
  bfcl_variants.py            SV2  Count observable tool and parameter probes and their overlap on eligible attempts.
  terminal_bench_harbor.py    SV2  Supply trial access and execution state. Only Harbor determines the reward.
```

Keep `application` independent of NiceGUI. The domain must never depend on the presentation layer. Preserve existing JSON keys on supported comparisons. Add coverage as a nested object and identify which counts are attempts versus items. Extend the API reference when the interface ships. Exercise old-reader compatibility on new HLE plans before shipping. The current `SliceBudget` and `RunPlan` both forbid extra fields. Prior versions cannot consume the new HLE configuration or plan unchanged. Keep the old read path and old proofs intact.

### 25.5 Requested and observed execution

**HLE correction (E-SV10).** BenchEval's `_build_hle_commands` requests 8,192 completion tokens. The [pinned CAIS predictor](https://github.com/centerforaisafety/hle/blob/73ae974b1844c3ffa64c3f4343d9f1f259575700/hle_eval/run_model_predictions.py#L105-L112) defaults to `None`. The [upstream example](https://github.com/centerforaisafety/hle/blob/73ae974b1844c3ffa64c3f4343d9f1f259575700/README.md) supplies 8,192 and advises against lower budgets for reasoning models. The run-local summary contains both commands. The old proofs in the roadmap retain the judge command but omit the prediction summary. Preserve the unknown request on those proofs.

**Why the distinctions matter.** The pinned script accepts a temperature argument without forwarding it, retains empty strings, omits null content or failed requests and does not save the finish reason. A manual rerun in a reused directory can retry missing IDs. BenchEval [clears prior prediction files](../src/bencheval/hle_adapter.py#L882-L899) and requires complete judgment counts. The separate HLE-50 diagnostic does not establish producer history for every request. No retry or truncation cause follows from a missing ID alone.

**Implemented fix (`SV2.1`).** Move the literal to the HLE smoke slice as protocol-neutral `budget.max_completion_tokens` (`int | None = None`), retaining 8,192 for that existing smoke. Bind the strictly positive integer to `RunPlan.max_completion_tokens` and expose it in plan-aware `doctor`, the run preview and both reporting surfaces. Require an explicit positive choice for any HLE slice, and reject `max_completion_tokens` fail-closed on adapters that do not yet consume and bind it (preventing silent ignores while keeping `SliceBudget` and `RunPlan` free of benchmark-prefixed fields if other adapters adopt it later). Omit the field when `None` so unrelated identities stay stable. Older plans with no setting remain readable; re-plan before launching HLE. Keep this separate from `runtime_output_cap` and the judge's settings. Removing the argument can delegate a much larger budget to the gateway. Raising the default would change cost, wall-time exposure and protocol identity.

**Compare like evidence.** For each safe setting display the requested value, what the harness was actually told and any independently observed outcome. Store the prediction limit from the argument list in `adapter_metadata.hle_requested_max_completion_tokens` only when the prediction process launches. A harness argument cannot by itself establish the provider request. Distinguish prelaunch rejection, attempted prediction and completed prediction. Show field differences as changed, equal or unknown with their sources. Two missing values establish no equality. Display model identities and compare only axes intended to be fixed. In `report`, show the field comparison when the evidence contains exactly two unambiguous run configurations. Otherwise list settings per run. On the console use the two selected runs. A settings view can explain a refused comparison and never returns a score delta.

Use recorded response presence, completion and reasoning usage when available. Preserve zero. If only some rows report usage, display the observed count and the denominator. Hitting a requested token count and returning an empty answer is an observation. A hidden provider policy or reason for truncation needs independent evidence. The [Inspect configuration API](https://inspect.aisi.org.uk/reference/inspect_ai.log.html#effective_generate_config) describes the final effective settings. For a future GPQA capture, check the `ModelEvent` configuration, retries, cache and actual model on each call in the pinned Inspect version before treating the final snapshot as representative.

**Interchange.** Borrow the [EvalSpec profile](https://arxiv.org/html/2612.11906v1) vocabulary where it fits. Its accompanying [EEE v0.2.1 schema](https://github.com/psychias/EvalSpec/blob/main/eval.schema.json#L365-L397) already has `generation_config.generation_args.max_tokens`. Use that path only when the meaning matches. Keep unit, phase, parser version, finish evidence and field source explicit. Retain the launch value, ordered Inspect retunes and final effective value separately. A final snapshot or exported launch file cannot reconstruct earlier per-call settings.

**Operational limits.** No proof mutation, automatic retry, hidden charge, browser-side calculation, new service or background index. Reuse §18.3 for retention and backup and §20.5 for local access. Never send prompts, answers, rationales, request bodies, credentials or host paths in the explanation. Use bounded reason codes and safe counts. Decode only the selected artifact, with the existing file-safety rules. A failed optional inspection must leave ordinary verification and the original grade accessible. Reverting the view requires no migration. Older readers can ignore the additional string metadata.

### 25.6 Decisions, limits and research

**ADR-SV-01 · IMPLEMENTED (`SV1`) · Start with the native report.** A separate notebook can already analyze HLE-50, but the regular operator path would continue to show the E-SV01 ambiguity. A new evidence store or evaluation harness would duplicate ownership and require migration. The implemented view reuses native parsers, Python and the existing verified artifact reader. It requires reading the selected source artifacts on demand, with no inference. Start with HLE for proof replay because its judgments are directly accessible. GPQA gets recorded units first. Reopen verified Inspect replay if retained logs support exact item and epoch reconstruction with the locked reader.

**ADR-SV-02 · ACCEPTED (2026-12-17 owner decision; implementation in SV1.2) · Refuse the wrong unit.** A warning next to a successful instance comparison would still let automation consume a spurious tie. A dedicated comparison of native aggregates could be useful later, but only after their populations and interpretation can be established. Document this deliberate CLI exit-1 change for automation consumers when `SV1.2` ships. The registration correction in §25.1 also rejects incomplete records that formerly passed. Existing v1 proofs, study locks, exported reports and official verdicts stay immutable.

**ADR-SV-03 · PROPOSED · Keep three forms of follow-up separate.**

- An *annotation* binds a pinned external review, its selection rule, the original dataset revision and a one-to-one item mapping. Report unchanged, revised, uncertain, unmatched and ambiguous records. An ID match alone is insufficient. For the HLE-50 diagnostic compare question and answer separately as UTF-8 after Python `str.strip()` on both strings. Keep interior whitespace, case and Unicode representation intact. Require both values present and equal. Call this normalized equality. Byte identity requires a separate comparison of the original bytes. Suppress ambiguous joins. Show the original and the selected sensitivity subset together. Model-assisted exclusions can favor models similar to the reviewers.
- A *regrade* needs a compatible retained solution and a separately identified grader with its own result and linkage to the original. Changed agent-visible instructions or required inputs generally require another run. The [upstream TB policy](https://www.tbench.ai/news/continuous-benchmarks) supplies a precedent. It does not authorize regrading our TB 2.1 trials with a 4.x grader.
- A *diagnostic verifier* authored for a derivative must have a separate task, grader and result identity, explicit ownership and evidence against independent valid and invalid solutions. An oracle and an empty submission test only two cases. The option to name such an exception never relaxes N-09, C-10, AR-28 or ADR-EX-02 for official runs. No new exception, admission or verifier implementation ships in this proposal. The existing local CyberMetric authority stays labeled `bencheval`.

**ADR-SV-04 · IMPLEMENTED (`SV2.3`) · Measure observation coverage before interpreting a null.** A setup timeout without agent material is `not_run`. Missing, unreadable or truncated input must be distinguished from inspected material. Keep positive observations and disclose incomplete coverage. Count a negative only over the usable evidence for the specific check. A tool-order attempt without an echo field does not test tool-name recall. Preserve older audit digests and verdicts, flag unsupported coverage in the new view and never infer no retrieval from silence.

**ADR-SV-05 · ACCEPTED (2026-12-17 owner decision) · Limit attribution to what the design identifies.** Retire the planned Axis 5 comparison as a causal estimator. An older open model does not supply evidence of how a current API model would have performed without exposure. A [forecasting study](https://arxiv.org/abs/2608.02985) illustrates the assumptions needed to distinguish temporal effects from leakage. Applying those results to a static benchmark requires a defensible mapping and a suitable reference. Keep controlled training effects, runtime information dependence and offline detector calibration separate. A calibrated detector can recognize a signal without measuring a score benefit. For example, if the current model handles a new format better than the older model, a difference in their scores under a rewrite can appear even with no training leakage. A pre-benchmark release date cannot rule out this interaction.

Adapt the [four disclosure fields](https://github.com/Jangulo7/contamination-disclosure-paper/blob/main/DISCLOSURE.md) in the existing report, with evidence sources. Give the strata, sizes and uncertainty or explain the aggregate. Identify harness, budget, attempts and resolution rule. State controls separately for direct, derivative, temporal, distributional and evaluation-time exposure. State whether the generation procedure or only its output is available. Explain unknowns as unassessed, unverifiable or withheld when known. Completing a disclosure never certifies cleanliness.

**SPIKE_REQUIRED · Before expanding the product.** Use local, versioned inputs to investigate the following questions outside the admitted execution path.

- For task quality, start with the E-SV02 Gold comparison and the [GPQA exclusions](https://github.com/adamallcock/gpqa-diamond-clean). Measure item overlap, disagreement and how much of the result changes under different defensible subsets. Check access and reuse terms before distributing any derivative. Keep the original result if source identity cannot be established. Treat [HLE-Rolling](https://huggingface.co/datasets/cais/hle-rolling/blob/main/README.md) as a separate fork. Its changes provide leads for review of the pinned original. They never update an answer key in place.
- For training exposure, replay [CleanScore](https://github.com/jopoku16/cleanscore-audit) controls before placing weight on any diagnostic. Hold out parent questions across calibration and evaluation. Report error rates, uncertainty and power for the intended decision and model family. Withheld from an added training intervention does not guarantee unseen in pretraining. The [withdrawn partial-prompt study](https://arxiv.org/abs/2611.10307) (`INVALIDATED`) supplies no thresholds. [TRACE](https://arxiv.org/html/2612.13256) gives a stronger randomized design for attributing score effects.
- For runtime acquisition, [AcquaBench](https://arxiv.org/abs/2607.24054) compares ordinary access, correct-target availability and a matched incorrect source. Preserve the task and scoring authority, disclose changes to the agent environment and distinguish contact from dependence. Do not infer training exposure.
- For choice removal, inspect equivalent surviving values before constructing a derivative. The [IPv6 rules](https://www.rfc-editor.org/rfc/rfc4291#section-2.2) allow multiple spellings of one address. When the question asks for an address, a surviving equivalent rules out a true absence. When it tests a particular notation, changing the spelling may change correctness. Preserve the literal choices and route ambiguous cases to review. Never silently change the original score, historical membership or transform identity.
- For interchange, [Every Eval Ever's Inspect converter](https://github.com/evaleval/every_eval_ever/blob/8ac62fb11398acd584b9a43b7db38746b1c8ee33/every_eval_ever/converters/inspect/adapter.py#L480-L489) reads the initial generation configuration. Revisit export when a consumer needs it. SV1 and SV2 require no additional runtime dependency or external upload.

A study that cannot detect its own positive controls, distinguish the competing mechanism or change an operator decision ends with that limitation. The [roadmap](roadmap.md#current-roadmap) separates these research outcomes from software acceptance.
