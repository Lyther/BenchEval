# BenchEval Architecture

This document is the canonical design reference for BenchEval as built on `main` plus Round 8 scoring/safety fixes and `C1`/`C2` refactors. Product intent lives in [concept-zero.md](context/concept-zero.md); live proof records and upcoming work live in [roadmap.md](roadmap.md); diagrams live in [diagrams/README.md](diagrams/README.md).

## 1. Product spine and core rules

Every evaluation resolves four explicit axes before any subprocess runs:

```text
benchmark_id / slice_id     what is evaluated
runtime_id XOR agent_id     optional scaffold (omit both for model-only benchmarks)
model_id / provider_id      model and serving route
adapter_id -> harness_kind  code-owned adapter and derived runner metadata
```

Core architectural rules:

1. **Defined benchmarks only.** Live execution requires `executable: true` in `config/benchmarks.yaml`, unless the operator passes `--diagnostic` on a wired diagnostic-only benchmark. Unknown IDs, missing credentials, and drifted pins fail before output reservation or model calls.
2. **Official scoring authority.** BenchEval runs official benchmark runners and reads their verdict files. Exit code 0, stdout summaries, and local adapter-authored files never grant a pass when upstream defines an official score artifact. `cybermetric-500` is the single narrowly admitted local reimplementation and stamps `verifier_integrity_label: "bencheval"` instead of `"native"`.
3. **Config-first on existing drivers.** Adding a model or provider on `openai_compatible` or a profile on an existing Harbor driver is YAML work (`config/models.yaml`, `config/providers/`, `config/runtimes/`, `config/agents/`). Adding a new runner family requires a dedicated Python adapter, executor wiring, and official artifact parser.
4. **Runner-owned sandboxes.** Harbor and Inspect own container lifecycles when tasks need isolation. BenchEval ships no Docker orchestration plane.
5. **Single truth across CLI and console.** Both `bencheval` CLI commands and the optional loopback NiceGUI console call shared domain and application operations (`ui -> application -> domain`). Neither UI state nor DTOs hold scoring or lifecycle authority.
6. **Evidence over attribution.** Reports preserve native scores, denominators, protocols, and unknowns. Exposure studies measure benchmark-specific dependence; they never label a model clean, attribute cheating, or emit a decontaminated score.

## 2. Stack and packaging

| Layer | Implementation | Notes |
| --- | --- | --- |
| Core runtime | Python 3.12, `uv`, hatchling, Pydantic v2 (`frozen=True, extra="forbid"`), PyYAML, `argparse` | Core install stays free of optional eval, analytics, and UI dependencies |
| Optional extras | `eval` (`inspect-ai==0.3.287`, `inspect-evals>=0.8,<0.9`, `harbor==0.17.1`, `inspect-swe>=0.2.47,<0.3`), `analytics` (`duckdb`, `pyarrow`), `ui` (`nicegui>=4.2,<5.0`) | `pyproject.toml` constrains `datasets>=5.0.1`, `openai>=3.4.0`, `semver>=3.1.3` |
| Repo dependency groups | `bfcl` (`bfcl-eval==2026.3.23`, `soundfile`), `swe` (`swebench==5.0.1`), `dev` (`pytest`, `pytest-cov`, `hypothesis`, `ruff`) | `bfcl` carries audited lock overrides (`datamodel-code-generator==0.84.0`, `filelock==4.3.2`) |
| Bundled assets | `config/`, `warehouse/views/`, `docs/context/tier2/` | Included in wheels via `bencheval/_bundled/`; override root with `BENCHEVAL_HOME` |
| Local storage | Append-only JSONL (`results/evidence/`, `results/manifests/runs.jsonl`), `private_proof_v1` directories (`results/proofs/`), optional Parquet/DuckDB exports | No database, background daemon, or hosted service |
| Secrets | Environment variables and `.env` only | Never in config YAML, process `argv`, public bundles, or logs |

## 3. Execution lifecycle and official authority

Every executable and diagnostic adapter follows one fail-closed lifecycle:

```text
resolve typed plan + immutable benchmark/model/actor bindings
  -> run plan-aware preflight (doctor.run_plan_doctor)
  -> capture effective official access configuration
  -> claim exclusive run/evidence/artifact paths and write frozen run-plan.json
  -> run official generator / runner under cumulative wall-clock deadlines
  -> run official evaluator / judge when generation alone is not authoritative
  -> verify retained artifact identity and parse official score bytes
  -> normalize into EvidenceRecord, clean named transients, verify before registration
```

| Benchmark | Runner / lifecycle | Sole scoring authority |
| --- | --- | --- |
| `terminal-bench` | Harbor `terminal-bench/terminal-bench-2-1` (`--runtime` XOR `--agent`) | Trial `verifier_result.rewards["reward"] == 1.0` |
| `gpqa-diamond` | Inspect Evals `inspect_evals/gpqa_diamond` (model-only) | Successful Inspect eval log accuracy (copied to run-owned `gpqa-official-log.json`) |
| `hle` | CAIS `run_model_predictions.py` then `run_judge_results.py` (model-only) | Exact run-owned `judged_<predictions>.json` (dirfd-pinned inside `hle-work`) |
| `bfcl-v4` | `bfcl generate` then `bfcl evaluate` (model-only) | Official `BFCL_v4_<category>_score.json` JSONL reconciled against generation records |
| `cybermetric-500` | In-process stdlib POST to `<base_url>/chat/completions` (model-only) | Local `cybermetric-evaluator-v1` (`verifier_integrity_label: "bencheval"`) |
| `swe-bench-verified` (`diagnostic` only) | Inspect Evals + Inspect SWE (`codex-cli`) then isolated `swebench==5.0.1` | Official per-instance `report.json[id]["resolved"]` + coherent schema-v2 summary (`empty_patch_ids` is a valid model failure) |

### Process isolation, timeouts, and path safety

- **Bounded subprocess groups (`lifecycle.py`).** Harbor and external agent runners launch commands in dedicated process groups (`start_new_session=True`). On timeout, `run_bounded_subprocess_group` sends `SIGTERM` to the whole process group, polls group liveness (`os.killpg(pgid, 0)`), and escalates to `SIGKILL` after the grace window so detached descendants cannot outlive timeouts or write late files.
- **Cumulative monotonic deadlines.** Per-instance (`max_wall_clock_sec_per_instance`) and run-total (`max_wall_clock_sec`) budgets are separate `RunPlan` fields. Executors track elapsed run time with `time.monotonic()` and clamp each subsequent instance's allowance against remaining total budget. Aggregate subprocess runners (GPQA, HLE) enforce the run-total deadline only (`per_instance_wall_enforcement=unavailable_aggregate_harness`).
- **Budget truth.** Wall-clock limits are enforced; `max_cost_usd` is a planning estimate, never a provider-enforced dollar shutoff. When no provider billing is returned, `cost_usd=0.0` with `reported_cost_usd="unavailable"`, and reports compute reference-rate estimates from dated pricing sheets (`config/pricing/2026-12-01.yaml`) with explicit cost-basis provenance.
- **Per-slot failure logs.** Model-only executors (`gpqa`, `hle`, `cybermetric`) write failure artifacts into per-slot subdirectories (`<artifacts_dir>/<instance_id>/`) so multi-slot prelaunch failures never collide on one `failure.log`.
- **Safe output writing (`path_safety.py`).** CLI and Console report, comparison, and export writers reject symlink components, directory targets, and any path aliasing an input file (by resolved path or device/inode). CLI writers use temp-file + `fsync` + `os.replace` (`exclusive=False`) to preserve overwrite compatibility; Console writers enforce `O_CREAT | O_EXCL | O_NOFOLLOW` (`exclusive=True`).

### Execution profiles and failure taxonomy

Planning vocabulary uses `E0` (model-only API), `E1` (runtime sandbox), `E2` (Harbor sandbox), `E3` (calibration external), and `E4` (stretch sandbox). New evidence normalizes the concrete launch to `E0`, `E1`, or `E2`.

Canonical failure labels (`FailureLabel` in `domain.py`) separate model outcomes (`model_wrong_solution`, `model_output_invalid`, `wrong_solution`) from infrastructure and runtime failures (`harness_failure`, `runtime_launch_failure`, `runtime_auth_failure`, `runtime_permission_block`, `runtime_output_unparseable`, `runtime_context_overflow`, `runtime_tool_failure`, `runtime_config_drift`, `runtime_budget_exceeded`, `runtime_output_cap_reached`, `runtime_no_progress_stall`, `runtime_wall_clock_timeout`, `materialization_failure`, `adapter_error`, `budget_exceeded`, `operator_interrupted`, `interrupted_by_harness`, `config_failed`, `remote_infra_failure`, `evidence_corrupt`, `duplicate_launch`). Preflight failures abort without evidence; post-launch failures always write an `EvidenceRecord` with `primary_pass=False` and their failure class.

## 4. Data contracts, evidence population, and score validity

### `EvidenceRecord` (additive v0.3 flat schema)

`EvidenceRecord` (`evidence.py`) keeps all v0.2 fields frozen and extends them additively with provenance axes (`benchmark_id`, `benchmark_version`, `slice_id`, `adapter_id`, `harness_kind`, `harness_version`, `runtime_id`, `runtime_version`, `runtime_kind`, `runtime_config_hash`, `agent_id`, `provider_id`, `provider_config_hash`, `judge_model_id`, `instance_id`), telemetry (`steps`, `token_usage`, `native_score`, `normalized_score`), attempt accounting (`attempt_validity`, `invalid_reason`, `counts_toward_pass_at_k`, `physical_launch_id`, `logical_attempt_number`, `runtime_output_cap`), labels (`interpretation_label`, `contamination_label`, `reward_hack_risk_label`, `verifier_integrity_label`, `cleanup_result`, `failure_class`), and effective access fields (`access_control_source`, `egress_control`, `repository_history`, `retrieval_audit`).

Effective access fields are stamped strictly from concrete official launch facts (`access_evidence.py`) and never inferred from `RunPlan.network_policy`.

### `PreparedEvidencePopulation` and unit classification (`score_summary.py`)

Analytical readers share one canonical evidence-unit classifier (`classify_evidence_unit`):

- `aggregate_slice`: whole-slice summary rows (`gpqa`, `hle`, `evidence_shape: "aggregate_slice"`, `*-aggregate`).
- `category_aggregate`: BFCL category summary rows (`bfcl-v4/smoke-5` categories such as `simple_python`, `irrelevance`, `parallel`, `multiple`, `parallel_multiple`).
- `per_instance`: individual task/question rows (Terminal-Bench tasks, CyberMetric questions, exact-case BFCL IDs such as `simple_python_0`).

`prepare_evidence_population(records, scope_by_config=..., allow_conflicts=...)` deduplicates, classifies, and groups analytical populations once:

- Reports, native score summaries, `pass^k`, protocol snapshots, and four-field disclosures reuse one prepared population (`scope_by_config=True`), reducing report deduplication passes from 8 to 1.
- `product_compare.py` prepares each side with `scope_by_config=False, allow_conflicts=True` to preserve per-side single-config conflict invalidation.
- Registration (`live_proof.py`) never deduplicates submitted rows. CLI and Console registration parse the evidence JSONL once and pass raw rows straight into `qualify_passed_registration_evidence`, so duplicate rows continue to fail exact planned-population checks.

### Score validity contracts (`SV0`–`SV2`)

1. **Exact planned population on registration (`SV0`).** Both CLI `evidence register --status passed` and Console `OperatorOperations.register` call `qualify_passed_registration_evidence`, verifying exact planned task-ID membership (or bound whole-slice aggregate slot count) plus per-record adapter, harness, provider, runtime, and agent identity matching `proof_bundle._assert_complete_identity`.
2. **Native units first (`SV1.1`).** Reports and Console Run Detail lead with native score summaries per `(run_id, evaluated_config)` separating native accuracy (`judgments` for HLE, `scored_samples` with `unique_samples x epochs` for GPQA, `cases` for BFCL category aggregates, `tasks` for per-instance lanes), whole-slice pass flags, unavailable/prelaunch runs, and conflicting metadata. Whole-slice and BFCL category aggregates are excluded from `aggregate_pass_hat_k` and generic binary `- Pass rate:` lines.
3. **Unit-checked comparison refusal (`SV1.2` / `ADR-SV-02`).** `require_per_instance_comparison_unit` refuses both whole-slice (`aggregate_slice`) and BFCL category (`category_aggregate`) rows across `evidence_compare`, `model_compare`, `runtime_compare`, `product_compare`, CLI `compare` (including `--mode product`), and Console `compare`. Refusals exit `1`, write no output file, and direct operators to inspect each native `bencheval report` separately.
4. **Offline verified proof explanation (`SV1.3`).** `bencheval proof explain PATH [--expected sha256:...]` and Console Proofs verify the inventory digest once, decode the explicitly referenced inventoried native authority bytes (currently HLE, rejecting duplicate JSON keys, count conflicts, or missing small-slice calibration markers), and emit deterministic text-free JSON (`score_status: "verified"` or `"unavailable"`).
5. **Protocol budget, paired coverage, observation denominators, and disclosure (`SV2` / `ADR-SV-05`).**
   - `SliceBudget.max_completion_tokens` / `RunPlan.max_completion_tokens` (`int | None = None`, omitted from JSON when `None`) binds HLE completion caps explicitly, exposes them in `doctor`, resolves HLE prediction filenames by colon-preserving effective `api_model`, and records response/usage telemetry and phase state (`hle_prediction_completed`, `hle_judge_launched`) post-launch.
   - Per-instance comparisons emit nested `coverage` (planned vs observed union, unique items vs physical calls, eligible/absent/ineligible breakdown) and `paired_outcomes` (wins/losses/recovered/regressed, unrounded exact sign-test `p`, finite-population Horowitz-Manski bounds).
   - `retrieval_audit.py` reports `observation_status` (`usable`, `no_agent_material`, `partial_truncated`, `unreadable`) and stamps `verdict="not_run"` whenever missing, synthetic-error-only, unreadable, or >2 MiB truncated logs prevent a clean negative observation while always preserving positive `retrieval_observed` findings.
   - `report.py` renders `## Protocol Configuration Comparison` (or `## Protocol & Execution Settings`) and `## Evaluation Disclosure` (4-field disclosure: strata/uncertainty, harness/budget/attempts, exposure controls with explicit observation denominators, and artifact availability). Console Compare also exposes `OperatorOperations.protocol_diff` (settings-only diff, zero score delta).

## 5. Config-first binding, BFCL staging, and exposure studies

### Model and actor bindings

- `model_binding.py` resolves logical `model_id`, exact vendor `api_model`, provider protocol/public endpoint, native BFCL registry settings, and a canonical null-omitting SHA-256 (`canonical_sha256`). `RunPlan` snapshots `model_binding_snapshot` (and `judge_binding_snapshot` for HLE) before launch; execution fails closed if the runtime endpoint drifts from the confirmed snapshot.
- `actor_binding.py` resolves runtime `launch.harbor` bindings (`config/runtimes/*.yaml`) and `kind: harbor` native agent profiles (`config/agents/*.yaml`) into `RunPlan.actor_binding_snapshot`, retained as `execution/actor-binding.json`. Editing a profile after planning fails before launch; `agent_info.version` mismatch in Harbor trial results fails closed as `runtime_config_drift`.
- `model_registry.py` and sibling catalogs enforce unique IDs fail-closed at load time regardless of row order.

### BFCL registration-only copy and derived data overlays

Installed `bfcl-eval` bytes are read-only and never mutated in place. `bfcl_package.py` stages real run-owned copies inside the run root for two narrow cases:

1. **Configured model registration (`backend_bindings.bfcl.mode: configured`).** Appends one typed `ModelConfig` entry to `constants/model_config.py` (original bytes stay an exact prefix; all handlers and scorers stay byte-identical), retains `execution/bfcl-registration.json`, stamps `bfcl-eval@2026.3.23+registration-<sha256>`, and requires explicit `--diagnostic` opt-in.
2. **Tool-order study overlay (`bfcl_study.py`).** Rotates `function` declaration order deterministically (`sha256_rotate_v1`) in `BFCL_v4_multiple.json` and `BFCL_v4_parallel_multiple.json`, retains `study/variant-manifest.json`, and re-verifies both overlay and installed package hashes before generate and around evaluate.

Both `bfcl-v4-live` and `bfcl-v4-tool-order-v1` stay diagnostic-only (`executable: false`).

### Exposure studies and repeat protocol

- `config/studies/*.yaml` defines closed `ExposureStudyManifest` records (`freshness_contrast` or `representation_pair`). `study select` writes seeded exact-id slices and `.selection.json`; `study report` builds deterministic `exposure-report-v1` JSON/Markdown and `exposure-study-lock-v1` locks; `study verify` reproduces locked reports offline from copied proofs. Any ineligible or infrastructure-failure row fails a declared study closed.
- `exposure_protocol.py` and `exposure_repeat.py` implement `study protocol` and `study protocol-verify` for blocked 3-arm repeat studies (`exposure-protocol-lock-v1`) using exact integer subset-sum counting over balanced block allocations (see [bfcl-repeat-protocol.md](context/bfcl-repeat-protocol.md)).
- Diagnostic variant builders (`cybermetric_variants.py`, `bfcl_variants.py`) stamp `contamination_label="public_possible"` on all arms, exclude self-referential and semantically equivalent CyberMetric items (such as `cybermetric-33f7c21cab97aaa0` after `v1` arm assignment so surviving items keep identical arms), deduplicate arms order-invariantly, fail closed on ambiguous multi-run inputs, and retain unrounded `exact_binomial_p`.

## 6. Portable private proofs (`private_proof_v1`)

`results/manifests/runs.jsonl` is an append-only, `fcntl.flock`-serialized machine-local run index (immutable run/model IDs, fill-once optional axes, monotonic timestamps, legal status transitions). `bencheval evidence list --current` computes a validated last-valid-event projection without rewriting raw rows.

Portable internal evidence lives in content-addressed `private_proof_v1` directories under `results/proofs/sha256/<inventory-digest>/`:

```text
results/proofs/
  proofs.jsonl
  sha256/<inventory-digest>/
    inventory.json      # canonical manifest; proof_id = sha256:<digest of these exact bytes>
    proof.json
    history.jsonl
    projection.json
    evidence.jsonl
    run-plan.json
    report.md
    artifacts/{raw,capture}/...
```

Export, verification, and import are fail-closed (`proof_bundle.py`): every regular file appears once in `inventory.json` with role, byte size, and SHA-256; symlinks, hardlinks, path traversal, case-fold/Unicode collisions, missing or extra files, and cross-artifact identity mismatches are rejected. Legacy `run_bundle.py` private exports also fail closed if any evidence-referenced file is unreadable or traverses a skipped symlink. Finalized proofs are retained permanently with no delete command.

## 7. Local operator console (`bencheval ui`)

`bencheval ui [--port <port>] [--no-open]` starts one local NiceGUI (`>=4.2,<5.0`) process bound strictly to `127.0.0.1` (no `--host` or remote mode).

- **Shared execution (`C2`).** `application/operations.py` owns `execute_evidence_report`, `execute_evidence_comparison`, and `DualAxisComparisonDriftError`, called by both `cli.py` (`exclusive=False`, CLI exit codes `0`/`1`/`2`) and `OperatorOperations` (`exclusive=True`, `ArtifactResultDTO`).
- **Session model.** `ui/session.py` owns at most one active mutating child process, explicit cancellation, and a bounded live log buffer; refreshing or closing a tab never cancels or retries a run.
- **Local web security (`ui/security.py`).** Startup issues a random per-process capability nonce exchanged once for an `HttpOnly`, `SameSite=Strict` cookie; middleware rejects non-loopback clients, proxy headers, foreign `Host`/`Origin`, CORS, and framing. Every event revalidates request DTOs and domain invariants.

Full DTO and operation contracts live in [operator-console-contract.md](api/operator-console-contract.md).

## 8. Security boundaries and verification gates

- **Dual-use benchmarks.** `cybergym` and `exploitgym` stay `executable: false` and catalog-only in v1. No exploit or PoC execution lifecycle ships in this release.
- **Untrusted inputs.** Benchmark datasets, transcripts, model outputs, and browser paths are treated as untrusted data. Public bundles (`--redaction public`) strip host paths and secrets; private bundles never copy secret-bearing proxy env files.
- **Tier 0 gate (`make check-production-v1`).** Enforces installed `analytics` extra (`duckdb`, `pyarrow`), full test suite with `>=80%` production package coverage, separate uninstrumented 15 ms planner latency test, Ruff lint/format, ShellCheck/`bash -n`, `uv lock --check`, executable count `== 5`, and negative-evidence unknown-benchmark refusal. CI also runs `uv audit --preview-features audit-command`.
- **Tier 1 & Tier 2.** Defined in [production-readiness.md](context/production-readiness.md); route-scoped Tier-2 ledgers live under `docs/context/tier2/`.

## 9. Module map (`src/bencheval/`, 78 files)

| Group | Modules | Responsibility |
| --- | --- | --- |
| Core types & exceptions | `__init__.py`, `domain.py`, `contracts.py`, `models.py`, `exceptions.py`, `backends.py`, `ids.py`, `identity_strings.py` | Public exports, `RunPlan`, failure/validity enums, legacy selftest `SummaryRow`, deterministic IDs and version strings |
| Registries & config | `benchmark_registry.py`, `slice_manifest.py`, `manifest.py`, `model_registry.py`, `provider_registry.py`, `runtime_registry.py`, `agent_registry.py`, `config_cache.py`, `paths.py`, `budget_defaults.py` | Strict Pydantic YAML loaders, duplicate-ID validation, wheel-bundled vs `BENCHEVAL_HOME` path resolution, planner cache |
| Binding, planning & preflight | `model_binding.py`, `actor_binding.py`, `benchmark_plan.py`, `adapter_admission.py`, `doctor.py`, `preflight_report.py` | Frozen model/judge/actor binding digests, two-phase `RunPlan` builder, plan-aware `run_plan_doctor` |
| Execution & lifecycle | `control_plane_executor.py`, `lifecycle.py`, `run_isolation.py`, `path_safety.py`, `redaction.py`, `anthropic_role_shim.py` | Adapter dispatch, monotonic wall-clock budgeting, process-group timeout termination, no-follow file I/O, symlink/aliasing output guards, secret redaction, Anthropic role shim |
| Benchmark adapters | `terminal_bench_harbor.py`, `harbor_claude_code_npm.py`, `harbor_codex_npm.py`, `gpqa_adapter.py`, `hle_adapter.py`, `bfcl_native_adapter.py`, `bfcl_package.py`, `cybermetric_adapter.py`, `swebench_adapter.py`, `swebench_pro_harbor.py`, `cybergym_adapter.py`, `exploitgym_adapter.py`, `external_agent_adapter.py`, `momo_agent_adapter.py` | Official runner lifecycles, BFCL staging, narrow CyberMetric HTTP transport, diagnostic SWE adapter, pending/scaffold stubs |
| Evidence, scoring & provenance | `evidence.py`, `access_evidence.py`, `retrieval_audit.py`, `provenance_gates.py`, `score_summary.py`, `stats.py`, `pricing.py`, `live_run_manifest.py`, `live_proof.py` | `EvidenceRecord`, effective access & trace observation coverage, `PreparedEvidencePopulation`, native score summaries, paired stats & Horowitz-Manski bounds, pricing estimates, `runs.jsonl` locking, registration qualification |
| Reporting, compare & export | `report.py`, `evidence_compare.py`, `model_compare.py`, `runtime_compare.py`, `product_compare.py`, `export.py`, `run_bundle.py`, `proof_bundle.py` | Markdown/JSON reports, single/multi-axis comparisons, Parquet/DuckDB warehouse export, legacy run bundles, `private_proof_v1` export/verify/explain/import |
| Exposure studies & variants | `exposure_study.py`, `exposure_selection.py`, `exposure_report.py`, `exposure_protocol.py`, `exposure_repeat.py`, `bfcl_study.py`, `bfcl_variants.py`, `cybermetric_variants.py` | Study manifests, seeded selection, locked exposure reports, exact-counting repeat protocol, diagnostic BFCL/CyberMetric variant builders |
| Entry points & console | `cli.py`, `application/__init__.py`, `application/dto.py`, `application/operations.py`, `ui/__init__.py`, `ui/app.py`, `ui/security.py`, `ui/session.py`, `ui/pages.py` | CLI parser/handlers, shared report/compare executors, frozen `ui_v1` DTOs, loopback NiceGUI console |
