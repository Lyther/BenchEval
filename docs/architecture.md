# BenchEval Architecture

Status: ACCEPTED
Source concept: [docs/context/concept-zero.md](context/concept-zero.md)
Last updated: 2026-12-21

## 1. Executive Decision, Source Reconciliation, and Drivers

BenchEval is a single local Python 3.12 control plane (`bencheval` CLI + optional loopback `127.0.0.1` NiceGUI console) that orchestrates official benchmark runners (`harbor`, `inspect_evals`, CAIS `hle`, `bfcl-eval`, and local `cybermetric-evaluator-v1`), preserves immutable content-addressed `private_proof_v1` bundles, layers non-mutating component-level item-quality audits (`item_audit.py`, `PROPOSED Phase 1`), and summarizes single-run outcomes and paired score movement through a descriptive four-layer **Score Change Breakdown** (`PROPOSED Phase 2`). It deliberately excludes hosted services, BenchEval-owned Docker or egress proxy planes, custom scorer forks, third-party `EvalSpec` / `Every Eval Ever` exporters, and self-hosted GPU anchor calibration gates.

### Source Reconciliation

- `main @ 24fa171` (`IMPLEMENTED`): Includes `SV0`–`SV2` score validity (`PR #30`), Round 8 correctness fixes, `C1` (`PreparedEvidencePopulation`), `C2` (shared CLI/Console report & comparison executors), and documentation consolidation (`PR #31`).
- `fix/round9-remediation @ 58863d8` (`IMPLEMENTED`, open `PR #32`, `10` commits ahead of `main`): Adds Rounds 9–11 remediations: single-plan `OperatorOperations.start()` dispatch (`R10-01`), signal-shielded subprocess-group teardown (`R10-02`) plus unreaped-sentinel worker-group cleanup and bounded post-`SIGKILL` child-group frame drain (`ui/session.py`), collision-free pilot preflight receipt allocation (`R10-03`), replay-invariant conflict-suppressed operational telemetry (`R10-04`) with `O(N)` `attempt_launch_key` conflict bucketing (`R11-02`), coherent warm `_resolve_slice_manifest()` cache refresh (`R10-05`), runtime-backed `actor_binding_sha256` comparison gating (`R10-06`), configured wall-clock budget metadata stamping and numeric comparison gating across Harbor and all four comparators (`R11-01` / `R12-01`), BFCL family-pin enforcement (`R10-07`), reconciled AP1 errata and evaluation-vs-attempt counts (`R10-08`, `R11-03`), single-run/single-seed variant arm identity (`R10-09`), and `Generator[None]` lifecycle typing (`R10-10`).
- Unmerged `feat/m-ap1-tier1-productization @ 450ae0c` (closed `PR #29`) and `feat/m-ap1-tier2-anti-pollution @ 2cbf135` (`DEPRECATED` as combined branches): Hand-authored Terminal-Bench verifiers and non-Inspect GPQA scoring are rejected for violating official scoring authority.
- Operator host `dev-box-cpu` (`VERIFIED_EXISTING`): Holds `43+` distinct verified `private_proof_v1` bundles (including `4` GPQA proofs and `5` HLE proofs), `8` verified two-arm `exposure-study-lock-v1` bundles, and the retained 8+ model `~/BenchEval-ap1/results/ap1_tier1/` corpus (HLE-50 `8k` vs `65k` same-judge files, GPQA-198, CyberMetric-500, BFCL 3 tracks, `deepseek-v4.1-flash` vs `1214`), serving as the `$0` offline target for `SV-R1` and `SCB` validation. ByteLLM on `dev-box-cpu:4000` serves `47` models including undated `gpt-5.3-chat` (not `gpt-5.3-chat-2026-03-03`).

### Architecture Drivers

- `G-01` Official execution and provenance (`IMPLEMENTED`): Every executable adapter runs upstream generation/scoring and binds official verdict bytes; only `cybermetric-500` runs local `cybermetric-evaluator-v1` (`verifier_integrity_label="bencheval"`). Gate: `make check-production-v1` + Tier-1 proof ledger.
- `G-02` Config-first onboarding (`IMPLEMENTED`): Models, providers, and Harbor profiles bind through strict Pydantic YAML (`extra="forbid"`). Gate: `tests/specs/test_config_first_*`.
- `G-03` Controlled comparisons and honest units (`IMPLEMENTED`): Unit classifier refuses aggregate/category rows from per-instance comparison; frozen model, judge, actor, and configured wall-clock budget bindings (`R11-01`) must match across non-varied axes. Gate: `tests/test_model_compare.py`, `tests/regressions/test_round10_remediation.py`, `tests/regressions/test_round11_remediation.py`.
- `G-04` Descriptive Score Change Breakdown (`PROPOSED Phase 2`, `USER_DECISION B1 + HITL 1`): `stats.py` computes unlaunched-gated monotone-attrition sensitivity sub-bounds weakly nested (`<=`) inside primary Horowitz-Manski bounds (`R12-07`); `cybermetric_adapter.py` records per-attempt `choices[0].finish_reason`; `score_summary.py`, `report.py`, and comparators build an overlap-preserving paired item table and derive a descriptive 4-layer **Score Change Breakdown** (`R12-03`) with per-record `truncation_observability` (`F004`), `model_length` context-rejection separation (`R12-09`), honest `residual_scope` (`F003`), and paired `paired_diff_ci` (`R12-08`). Gate: `Q-01` exact additive identity (`1e-12`) + Hypothesis bounds tests.
- `G-05` Offline portable proof explanation (`IMPLEMENTED` for HLE; `PROPOSED Phase 0` for GPQA): `proof_bundle.py` verifies `inventory.json` once, resolves logs via verified `verifier_log_path`, and explains inventoried HLE and GPQA artifacts offline with zero prompt/CoT output (`R12-10`). Gate: `Q-04` + 4 GPQA and 5 HLE retained proofs.
- `G-06` Component-level item-audit overlays and ATIF trajectory forensics (`PROPOSED Phase 1 / Phase 2`, `USER_DECISION A1`): `item_audit.py` + `config/audits/` bundle only `hle-verified-v1.yaml` (`peer_reviewed_revision`) and `cybermetric-500-structural-v1.yaml` (`deterministic_structural`) with component validity (`question_valid`, `answer_valid`, `rationale_valid`, `finding_kind`, `R12-02`, `R12-05`); external GPQA audits (Epoch-16 `8.1%` and Allcock-9) load only via `--audit-file` (`external_unverified`) and stay excluded from `SCB` Layer 3; `retrieval_audit.py` extends its existing ATIF handling with labeled positive/negative controls and separate `verifier_env_anomaly` findings. Gate: `Q-02`, `Q-03`.
- `G-07` CLI and loopback console parity (`IMPLEMENTED`): Shared `application/operations.py` executors back both `cli.py` and `ui/pages.py`. Gate: `tests/test_operator_console.py` + browser acceptance suite.
- Explicit exclusions (`N-01`–`N-07`): No dollar shutoffs, no hosted/multi-user DB/queue/PKI, no clean-model certification, no scorer forks, no synthetic per-item `EvidenceRecord` fabrication from aggregate runs, no dual-use exploit execution, no `EvalSpec` exporter (`ADR-SV-09`), and no GPU anchor calibration gate (`ADR-SV-09`).

## 2. System Context, Stack, and Runtime View

Every evaluation resolves four explicit axes before any subprocess runs:

```text
benchmark_id / slice_id     what is evaluated
runtime_id XOR agent_id     optional scaffold (omit both for model-only benchmarks)
model_id / provider_id      model and serving route
adapter_id -> harness_kind  code-owned adapter and derived runner metadata
```

| Layer | Implementation | Notes |
| --- | --- | --- |
| Core runtime | Python 3.12, `uv`, hatchling, Pydantic v2 (`frozen=True, extra="forbid"`), PyYAML, `argparse` | Core install stays free of optional eval, analytics, and UI dependencies |
| Optional extras | `eval` (`inspect-ai==0.3.287`, `inspect-evals>=0.8,<0.9`, `harbor==0.17.1`, `inspect-swe>=0.2.47,<0.3`), `analytics` (`duckdb`, `pyarrow`), `ui` (`nicegui>=4.2,<5.0`) | `pyproject.toml` constrains `datasets>=5.0.1`, `openai>=3.4.0`, `semver>=3.1.3` |
| Repo dependency groups | `bfcl` (`bfcl-eval==2026.3.23`, `soundfile`), `swe` (`swebench==5.0.1`), `dev` (`pytest`, `pytest-cov`, `hypothesis`, `ruff`) | `bfcl` carries audited lock overrides (`datamodel-code-generator==0.84.0`, `filelock==4.3.2`) |
| Bundled assets | `config/`, `config/audits/` (`PROPOSED Phase 1`), `warehouse/views/`, `docs/context/tier2/` | Included in wheels via `pyproject.toml` `force-include` and `scripts/export-config-bundle.sh`; override root with `BENCHEVAL_HOME` |
| Local storage | Append-only JSONL (`results/evidence/`, `results/manifests/runs.jsonl`), `private_proof_v1` (`results/proofs/`), optional Parquet/DuckDB exports | No database, background daemon, or hosted service |
| Secrets | Environment variables and `.env` only | Never in config YAML, `argv`, public bundles, or logs |

### Runtime View and Process Safety

- **Single-plan dispatch (`IMPLEMENTED` in `R10-01`):** `OperatorOperations.start()` clears config caches, resolves `RunPlan` once, verifies its fingerprint against `expected_fingerprint`, validates output symlink safety, and passes that exact `RunPlan` object to `execute_control_plane_run()`.
- **Coherent warm slice cache (`IMPLEMENTED` in `R10-05`):** `_resolve_slice_manifest()` validates cached `_slice_lookup_index(slices_dir)` entries against `(manifest.slice.id, manifest.slice.benchmark_id)` and rebuilds the directory index on miss, deletion, or in-place rename while maintaining `<15 ms` warm p50 latency.
- **Shielded subprocess groups (`IMPLEMENTED` in `R10-02`):** `run_bounded_subprocess_group` launches Harbor and external-agent commands in dedicated sessions (`start_new_session=True`), wraps `Popen` binding and `_terminate_process_group` in re-entrant `_shield_termination_signals()`, keeps spawn and start notification inside `try/except`, and drains late `child_group_started` frames in `RunSessionController._stop_owned_process_locked` so neither startup races nor mid-cleanup `SIGINT`/`SIGTERM` leak child processes.
- **Configured budget provenance (`IMPLEMENTED` in `R11-01`):** `control_plane_executor.py` stamps `max_wall_clock_sec_per_instance` and `max_wall_clock_sec` onto every Harbor, scored-instance, and failure `EvidenceRecord` (without overwriting explicit CyberMetric values). `provenance_gates.configured_wall_budget_validity_reasons()` validates numeric equality across `model_compare`, `runtime_compare`, `evidence_compare`, and `product_compare`, rejecting mismatches, intra-run mixed capture, one-sided capture, and malformed values while keeping legacy uncaptured-on-both-sides evidence valid with `configured_wall_budget_uncaptured`.
- **Safe output writing (`path_safety.py`):** Report, comparison, and export writers reject symlink components, directory targets, and input-file aliasing (resolved path or device/inode). CLI writers use temp-file + `fsync` + `os.replace` (`exclusive=False`); Console writers enforce `O_CREAT | O_EXCL | O_NOFOLLOW` (`exclusive=True`).

## 3. Execution Lifecycle, Official Authority, and Offline `proof explain`

```text
resolve typed plan + immutable benchmark/model/judge/actor bindings
  -> run plan-aware preflight (doctor.run_plan_doctor)
  -> capture effective official access configuration
  -> claim exclusive run/evidence/artifact paths and write frozen run-plan.json
  -> run official generator / runner under cumulative monotonic wall-clock deadlines
  -> run official evaluator / judge when generation alone is not authoritative
  -> verify retained artifact identity and parse official score bytes
  -> normalize into EvidenceRecord, clean named transients, verify before registration
```

| Benchmark | Runner / lifecycle | Sole scoring authority |
| --- | --- | --- |
| `terminal-bench` | Harbor `terminal-bench/terminal-bench-2-1` (`--runtime` XOR `--agent`) | Trial `verifier_result.rewards["reward"] == 1.0` |
| `gpqa-diamond` | Inspect Evals `inspect_evals/gpqa_diamond` (model-only) | Successful Inspect eval log accuracy (copied to run-owned log recorded in `verifier_log_path`) |
| `hle` | CAIS `run_model_predictions.py` then `run_judge_results.py` (model-only) | Exact run-owned `judged_<predictions>.json` (`dirfd`-pinned inside `hle-work`) |
| `bfcl-v4` | `bfcl generate` then `bfcl evaluate` (model-only) | Official `BFCL_v4_<category>_score.json` JSONL reconciled against generation records |
| `cybermetric-500` | In-process stdlib POST to `<base_url>/chat/completions` (model-only; `PROPOSED Phase 2 / SCB.2` records per-attempt passive `choices[0].finish_reason`) | Local `cybermetric-evaluator-v1` (`verifier_integrity_label: "bencheval"`) |
| `swe-bench-verified` (`diagnostic` only) | Inspect Evals + Inspect SWE (`codex-cli`) then isolated `swebench==5.0.1` | Official per-instance `report.json[id]["resolved"]` + coherent schema-v2 summary (`empty_patch_ids` is a valid model failure) |

### Offline Proof Explanation (`bencheval proof explain`)

- **HLE (`IMPLEMENTED`):** `explain_private_proof()` (`proof_bundle.py`) verifies `inventory.json` once under a held `dir_fd`, checks `run-plan.json` against `evidence.jsonl`, rejects duplicate JSON keys in `judged_<predictions>.json`, checks small-slice calibration markers, attributes failure return codes to the phase that ran, and emits text-free JSON (`score_status: "verified"` or `"unavailable"`). `SV-Close.3` (`PROPOSED Phase 0`) aligns `config/slices/hle-smoke.yaml` `judge_model_id` to live ByteLLM `gpt-5.3-chat` and requires `proof explain` `score_status == "verified"` with the expected denominator and captured `requested_max_completion_tokens` (`R12-10`).
- **GPQA (`PROPOSED Phase 0 / SV-Close.2`):** Extend `explain_private_proof()` (`proof_bundle.py`) and `parse_gpqa_official_log_explanation()` (`gpqa_adapter.py`) to decode the inventoried Inspect GPQA log offline (`R12-10`):
  1. Resolve the inventoried log path from the verified `evidence.jsonl` `verifier_log_path` entry (supporting both current `artifacts/raw/gpqa-official-log.json` and older historical retained log filenames such as August proof `aa19d02b`).
  2. Reject duplicate JSON keys at every object depth.
  3. For unscored/failed runs with no claimed score, return `score_status="unavailable"` with phase failure diagnostics.
  4. For scored runs, require `status == "success"`, `eval.task` matching `inspect_evals/gpqa_diamond`, positive integer `epochs = eval.config.epochs` (or derived unique epoch count when omitted, rejecting irregular per-sample epoch counts), independent binding of expected unique sample IDs from retained plan/eval metadata (rejecting a missing entire sample ID as well as missing individual epochs), and exact Cartesian completeness over `samples[]`: `U` unique `sample.id` values times `{1, ..., E}` with zero duplicate `(id, epoch)` pairs, zero missing pairs, and `len(samples) == U * E == results.total_samples`.
  5. Locate the named `choice` scorer explicitly inside `results.scores` (never blindly indexing `[0]`): verify Inspect `0.3.287`'s epoch-reduced `scored_samples == U` and confirm its `metrics["accuracy"]["value"]` agrees with `correct_sample_epochs / (U * E)` within `1e-6` (counting `scores["choice"]["value"] == "C"`).
  6. Read `stop_reason` from Inspect's serialized `sample["output"]["choices"][0]["stop_reason"]` (verified across `32/32` historical GPQA proof epoch records, where flat `output.stop_reason` is absent) and emit deterministic text-free per-`(sample_id, epoch)` explanation rows (`sample_id`, `epoch`, `passed`, `extracted_answer` in `{"A","B","C","D",None}`, `stop_reason`, `input_tokens`, `output_tokens`), stripping raw prompts, choices, and CoT explanations.

## 4. Data Contracts, Prepared Populations, Item Audits, and Score Change Breakdown

### `EvidenceRecord`, `PreparedEvidencePopulation`, and `SV0`–`SV2` (`IMPLEMENTED`)

`EvidenceRecord` (`evidence.py`) keeps v0.2 fields frozen and adds provenance axes, attempt accounting (`attempt_validity`, `counts_toward_pass_at_k`, `physical_launch_id`, `logical_attempt_number`, `runtime_output_cap`), labels (`interpretation_label`, `contamination_label`, `verifier_integrity_label`, `failure_class`), and concrete effective access fields (`access_control_source`, `egress_control`, `repository_history`, `retrieval_audit`). Canonical `FailureLabel` (`domain.py`) separates model outcomes (`model_wrong_solution`, `model_output_invalid`, `wrong_solution`) from infrastructure and runtime failures (`runtime_budget_exceeded`, `runtime_wall_clock_timeout`, `runtime_output_cap_reached`, `runtime_no_progress_stall`, `runtime_context_overflow`, `remote_infra_failure`, `runtime_auth_failure`, `runtime_launch_failure`, `runtime_config_drift`, etc.).

`PreparedEvidencePopulation` (`score_summary.py`) deduplicates, classifies (`aggregate_slice`, `category_aggregate`, `per_instance`), and groups analytical populations once (`scope_by_config=True` for reports/summaries/`pass^k`; `scope_by_config=False, allow_conflicts=True` for `product_compare.py`). Strict consumers reject attempt conflicts; Console operational summaries suppress unresolved latency/token/cost totals in `O(N)` (`estimated_cost_basis="conflict_suppressed"`, `R10-04`, `R11-02`). Registration (`live_proof.py`) never deduplicates and enforces exact planned task membership and plan-axis identity (`SV0`). `require_per_instance_comparison_unit` refuses both whole-slice and BFCL category aggregates across all comparators (`ADR-SV-02`).

### External Item-Audit Overlays and Proof-Backed Item Projection (`PROPOSED Phase 1 / SV-R1`)

One new pure module `src/bencheval/item_audit.py` loads digest-pinned bundled manifests from `config/audits/*.yaml` and explicit local cross-check files via `--audit-file <path.yaml>`, preserving component-level validity (`R12-02`, `R12-05`):

```python
ItemAuditStatus = Literal["clean", "revised", "defective", "uncertain"]
AuditEvidenceTier = Literal[
    "peer_reviewed_revision",
    "deterministic_structural",
    "external_unverified",
]
AuditFindingKind = Literal[
    "none",
    "answer_defect",
    "question_ambiguity",
    "rationale_only_revision",
    "transformation_dependency",
    "uncertain",
]

class AuditedItemEntry(BaseModel):  # frozen=True, extra="forbid"
    status: ItemAuditStatus
    finding_kind: AuditFindingKind = "none"
    question_valid: bool | None = None
    answer_valid: bool | None = None
    rationale_valid: bool | None = None
    reasons: tuple[str, ...] = ()

class ItemAuditManifest(BaseModel):  # frozen=True, extra="forbid"
    schema_version: Literal["item_audit_v1"] = "item_audit_v1"
    audit_id: str
    evidence_tier: AuditEvidenceTier
    benchmark_id: str
    source_dataset_sha256: str      # verified against the analyzed run's frozen dataset identity
    upstream_name: str
    upstream_version: str
    upstream_reference: str
    items: dict[str, AuditedItemEntry]
```

- **Bundled manifests shipped in `config/audits/` (`USER_DECISION A1`):**
  - `config/audits/hle-verified-v1.yaml` (`evidence_tier="peer_reviewed_revision"`, `skylenage-ai/HLE-Verified@0bc83643672d4f68a5f8999863717182f03bfeea`, `arXiv:2602.13964` v4, all `2,500` items keyed by 24-hex HLE ID). Preserves exact component validity: `668` Gold (`answer_valid=True`), `1,143` Revision (`583` `answer_valid=True` including `521` `rationale_only_revision`, vs `560` `answer_defect`), and `689` Uncertain (`finding_kind="uncertain"`, component flags `None`).
  - `config/audits/cybermetric-500-structural-v1.yaml` (`evidence_tier="deterministic_structural"`, deterministic predicate over pinned `CyberMetric-500-v1.json`): records the `16` `_SELF_REFERENTIAL_PATTERN` (`cybermetric_variants.py:103`) items as `finding_kind="transformation_dependency"` (distinct from canonical invalidity), the `1` duplicate-option semantic exclusion `cybermetric-33f7c21cab97aaa0` as `finding_kind="answer_defect"`, and the `2` unresolved IP-equivalence candidates as `finding_kind="uncertain"` (`answer_valid=None`, `R12-05`). Because this manifest checks structural predicates only rather than human semantic key verification, unflagged items retain `question_valid=None, answer_valid=None` and never assert affirmative item-level validity.
- **External GPQA cross-checks (`USER_DECISION A1` + `R12-04`):** Neither Epoch AI's Nov 2026 formal GPQA review (`16/198 = 8.1%` public IDs) nor single-author model-adjudicated `GPQA-Diamond-Clean` (Zenodo `10.5281/zenodo.21613590`, `9/198` exclusions, `7` overlapping Epoch) is bundled in `config/audits/` or the wheel. Operators and `SV-R1.3` offline recounts load local files explicitly via `--audit-file <path.yaml>`, forced/validated as `evidence_tier="external_unverified"` (still enforcing `benchmark_id` and dataset SHA-256 compatibility), rendered with an explicit unverified-source warning banner, and **refused** from populating `SCB` Layer 3.
- **Run-provenance binding & non-mutation (`ADR-SV-03`, `R12-02`):** Compatibility is verified against the **analyzed run's frozen `benchmark_version` / dataset SHA-256** (not merely the live catalog), and every derived overlay output records `audit_id`, `upstream_version`, and `manifest_sha256`. Overlays never alter `EvidenceRecord`, `NativeScoreSummary`, `qualify_passed_registration_evidence`, or `private_proof_v1` bytes.
- **Proof-backed read-only item projection (Round 12 §7 simplification):** Because official HLE and GPQA `EvidenceRecord` JSONLs are whole-slice aggregates (`ADR-SV-02`), `SV-R1.2` builds a read-only, text-free `DerivedItemOutcome` projection (`source_item_id`, `epoch`, `native_verdict`, `eligibility`, `observed_stop_reason`, `audit_annotation`) directly from verified `private_proof_v1` / raw native artifacts (`judged_*.json`, Inspect GPQA log) or per-instance `EvidenceRecord`s. When only aggregate JSONL is supplied without raw/proof judgments, item-level sensitivity reports `status="unavailable"` rather than fabricating synthetic per-item `EvidenceRecord`s.

### Monotone-Attrition Sensitivity Sub-Bounds (`PROPOSED Phase 2 / SCB.1`)

Extend `src/bencheval/stats.py` with `monotone_attrition_rate_bounds` and `monotone_attrition_diff_bounds` alongside primary worst-case `horowitz_manski_rate_bounds` / `horowitz_manski_diff_bounds` (`R12-07`):

- Partition all $m$ absent or ineligible (`not eligible_for_pass_at_k(row)`) planned slots exhaustively as $m = m^{\text{hard}} + m^{\text{exo}}$ using a closed-complement rule over launch status and canonical `FailureLabel` (`INFRASTRUCTURE_FAILURE_CLASSES` in `evidence.py:119`):
  - **Pre-gate (`R12-07`):** Any record satisfying `is_prelaunch_or_unlaunched_record(row)` (`score_summary.py:1217`), including never-launched run-envelope skips (`_record_budget_skip`, `control_plane_executor.py:648`), MUST stay in `m_exo` (`[0, 1]`) regardless of `failure_class`.
  - `m_hard` (concretely launched endogenous capacity/time exhaustion allowlist): launched ineligible records (`not eligible_for_pass_at_k(row)` and `not is_prelaunch_or_unlaunched_record(row)`) whose `failure_class` is in the 6-label allowlist `{"runtime_budget_exceeded", "runtime_wall_clock_timeout", "runtime_output_cap_reached", "runtime_no_progress_stall", "runtime_context_overflow", "budget_exceeded"}`.
  - `m_exo` (exact complement $m - m^{\text{hard}}$, conservative `[0, 1]` default): **every remaining absent or ineligible slot not in `m_hard`**, explicitly covering absent planned items, all unlaunched/prelaunch records, all 15 remaining canonical `INFRASTRUCTURE_FAILURE_CLASSES` labels (`remote_infra_failure`, `runtime_auth_failure`, `runtime_launch_failure`, `runtime_permission_block`, `runtime_tool_failure`, `runtime_output_unparseable`, `runtime_config_drift`, `harness_failure`, `materialization_failure`, `adapter_error`, `operator_interrupted`, `interrupted_by_harness`, `config_failed`, `evidence_corrupt`, `duplicate_launch`), and any other or unlabelled ineligible row (`failure_class is None` with `not eligible_for_pass_at_k(row)`). Because `m_exo` is the closed complement of `m_hard` over all `21/21` `INFRASTRUCTURE_FAILURE_CLASSES` and absent slots, $m^{\text{hard}} + m^{\text{exo}} = m$ holds by construction.
- Given planned total $N > 0$, observed eligible passes $s$, and observed eligible count $n_{\text{elig}} = N - m$, let $\hat{p} = s / n_{\text{elig}}$ when $n_{\text{elig}} > 0$ else $1.0$. Under the optional monotone-attrition assumption ($E[Y \mid \text{launched hard dropout}] \le \hat{p}$ while `m_exo` remains in $[0, 1]$):

$$\text{rate}_{\text{mono}} \in \left[\frac{s}{N},\ \frac{s + m^{\text{hard}} \hat{p} + m^{\text{exo}}}{N}\right], \quad \Delta_{\text{mono}} \in [\text{lo}_C - \text{hi}_B,\ \text{hi}_C - \text{lo}_B].$$

- Monotone bounds are **weakly nested** inside primary worst-case Horowitz-Manski bounds ($\text{lo}_{\text{mono}} = \text{lo}_{\text{HM}} \le \text{hi}_{\text{mono}} \le \text{hi}_{\text{HM}}$, allowing equality when $m^{\text{hard}} = 0$ or $\hat{p} = 1.0$) and are always reported second as an explicitly assumption-dependent sensitivity analysis.

### Four-Layer Score Change Breakdown (`PROPOSED Phase 2 / SCB.2`)

Add passive per-attempt stop-reason capture in `src/bencheval/cybermetric_adapter.py`, an overlap-preserving per-item outcome table, and descriptive `SingleRunOutcomeBreakdown` / `PairedScoreBreakdown` views in `src/bencheval/score_summary.py`, surfaced in `report.py`, comparison modules, CLI JSON/MD, and Console Compare (`USER_DECISION A1 + B1 + HITL 1`, `R12-03`, `R12-08`, `R12-09`, `F001-A`, `F002-B`, `F003`, `F004`):

- **Native stop-reason capture & shipped HLE counter preservation:**
  - `cybermetric_adapter.py`: Record `choices[0].get("finish_reason")` directly from `ChatResponse.raw` onto every `AttemptRecord` (`finish_reason: str | None = None`), keeping `ChatRequest`, `EVALUATOR_SHA256`, and `cybermetric_harness_version()` unchanged. On retries (`MAX_ATTEMPTS = 5`), retain per-attempt `finish_reason` in `attempts/<id>.json` and stamp the terminal outcome's `finish_reason` from the winning parsed attempt (or final attempt if all 5 fail) so an earlier truncated retry followed by a parsed pass remains a clean pass (`R12-09`).
  - `gpqa_adapter.py`: Read `sample["output"]["choices"][0]["stop_reason"]` in `parse_gpqa_official_log_explanation()`.
  - `hle_adapter.py` / `proof_bundle.py`: Keep official CAIS scripts (`73ae974`) unwrapped with zero HTTP proxy and **retain all shipped HLE counters untouched** (`completion_tokens_at_limit_count`, `completion_tokens_at_limit_denominator`, `max_completion_tokens_observed`, `empty_or_whitespace_response_count`, `missing_response_count`, `F001-A`). Do **not** add `truncated_at_cap_upper_bound` (`HITL 1`: `gemini-4-carbon` truncated `10/50 = 20%` at its intrinsic `32,768` ceiling while `at_limit_count >= 65,536` was `0/50`). Disclose explicitly that CAIS collapses API exceptions and `content is None` budget exhaustion into `return None` missing slots in Layer 1 (`F002-B`).
- **Stop-reason & protocol-signal taxonomy (`classify_protocol_signal`, `R12-09`):**
  - `generation_length_cap`: explicit `finish_reason == "length"` or Inspect `stop_reason == "max_tokens"`. **Never** inferred from `completion_tokens >= requested_cap` or empty response strings alone.
  - `context_length_limit`: Inspect `stop_reason == "model_length"` (context-length rejection, often with `usage=None`) or `failure_class == "runtime_context_overflow"`.
  - `runtime_output_cap`: `failure_class == "runtime_output_cap_reached"` (preserving existing eligibility policy).
  - `format_extraction_miss`: non-truncated failure where raw output was observed and extraction failed (`failure_class == "model_output_invalid"`, `"model_output_invalid" in failure_labels`, or non-empty response with `extracted_answer is None`).
- **Per-record truncation observability (`F004`) & benchmark coverage:**
  - `truncation_observability: Literal["captured", "partial", "unmeasured"]` is computed **strictly from per-record captured stop-reason metadata** (never from `adapter_id` or `cybermetric_harness_version()`, which hashes upstream `CyberMetric_evaluator.py` and is identical for pre- and post-`SCB.2` CyberMetric runs).
  - Observability across benchmarks: `cybermetric-500` (post-`SCB.2`) and `gpqa-diamond` (Inspect proofs via `proof explain`) are `captured`; `hle` (CAIS `73ae974`), `bfcl-v4`, `terminal-bench`, and historical `ap1_tier1` runs are `unmeasured` (reporting `truncated_at_cap_count=None` and labeling Layer 2 `format_extraction_miss_only (truncation unmeasured)` so `0` is never mistaken for zero truncation).
- **Overlap-preserving paired item table -> descriptive 4-layer Score Change Breakdown (`R12-03`):**
  - First build the underlying per-item paired table retaining independent `(eligibility_status, protocol_signal, audit_finding_kind)` for every item and emitting `protocol_audit_overlap_count` explicitly.
  - Derive the disjoint 4-layer additive presentation over universe $\mathcal{U}$ and shared eligible set $\mathcal{S}_{\text{shared}}$ ($n_{\text{shared}} = |\mathcal{S}_{\text{shared}}|$), explicitly labeled as a **descriptive accounting breakdown** (not causal attribution):
    - **Layer 1 (Coverage and identification bounds over $\mathcal{U}$):** `population_scope` (`"planned"` when frozen `run-plan.json` / `planned_item_ids` is supplied; `"observed_union"` when only observed evidence files are supplied, `R12-08`), `shared_eligible`, primary worst-case Horowitz-Manski bounds, and optional unlaunched-gated monotone sensitivity bounds.
    - **Layer 2 (Protocol-associated outcomes on $\mathcal{S}_{\text{proto}} \subseteq \mathcal{S}_{\text{shared}}$):** items where either side recorded a measured protocol signal (`generation_length_cap`, `context_length_limit`, `runtime_output_cap`, or `format_extraction_miss`), carrying `truncation_observability`; additive share $\Delta_{\text{contrib}}^{\text{proto}} = \sum_{i \in \mathcal{S}_{\text{proto}}} (Y_{C,i} - Y_{B,i}) / n_{\text{shared}}$.
    - **Layer 3 (Audit-associated outcomes on $\mathcal{S}_{\text{audit}} \subseteq \mathcal{S}_{\text{shared}} \setminus \mathcal{S}_{\text{proto}}$):** populated **only** when a bound `ItemAuditManifest` has `evidence_tier in {"peer_reviewed_revision", "deterministic_structural"}` (`USER_DECISION A1`) and the item carries `finding_kind in {"answer_defect", "question_ambiguity"}` (`R12-02`, `R12-05`); `rationale_only_revision`, `transformation_dependency`, and `uncertain` stay visible in the audit stratum table without being conflated with broken keys. When unbound or loaded via `--audit-file` (`external_unverified`), $\mathcal{S}_{\text{audit}} = \emptyset$ (`audit_bound=False`, contribution `0.0`).
    - **Layer 4 (Remaining shared outcomes on $\mathcal{S}_{\text{rem}} = \mathcal{S}_{\text{shared}} \setminus (\mathcal{S}_{\text{proto}} \cup \mathcal{S}_{\text{audit}})$):** `residual_shared_delta` ($\Delta_{\text{contrib}}^{\text{rem}} = \sum_{i \in \mathcal{S}_{\text{rem}}} (Y_{C,i} - Y_{B,i}) / n_{\text{shared}}$), conditional residual delta, **paired** 95% CI via existing `paired_diff_ci()` (`stats.py:72`, never independent `newcombe_diff`, `R12-08`), exact two-sided binomial $p$-value on binary paired outcomes, and explicit `residual_scope: Literal["audited_clean_shared", "unaudited_shared_residual"]` (`"audited_clean_shared"` **only** when `audit_bound=True`, `truncation_observability == "captured"`, **and** every residual item $i \in \mathcal{S}_{\text{rem}}$ is present in `manifest.items` with affirmative component validity `entry.question_valid is True and entry.answer_valid is True` and `entry.finding_kind not in {"answer_defect", "question_ambiguity", "uncertain"}`; otherwise conservative `"unaudited_shared_residual"` rendered as *"Remaining shared outcomes (includes unaudited / unresolved item defects or unmeasured truncation)"*, `F003`). Consequently, post-`SCB.2` CyberMetric runs with `cybermetric-500-structural-v1.yaml` (which leaves unflagged items with `question_valid=None, answer_valid=None` and retains `2` `uncertain` IP-equivalence candidates) and any HLE slice retaining `Uncertain` items (`question_valid=None, answer_valid=None`) stay `"unaudited_shared_residual"` rather than overclaiming a clean residual.
  - **Exact arithmetic invariant (`Q-01`) and boundary rules (`R12-08`):**
    1. When $n_{\text{shared}} > 0$ on binary per-item runs: $\Delta_{\text{contrib}}^{\text{proto}} + \Delta_{\text{contrib}}^{\text{audit}} + \Delta_{\text{contrib}}^{\text{rem}} = \Delta_{\text{shared}}$ within `1e-12`.
    2. When $n_{\text{shared}} == 0$: shared delta and all layer contributions return `None` (`unavailable`).
    3. When $|\mathcal{S}_{\text{rem}}| == 0$: conditional residual delta, `paired_diff_ci`, and $p$-value return `None`.
    4. When repeated attempts per item exist ($k > 1$ fractional per-item pass rates): preserve fractional paired rate deltas and `paired_diff_ci`, marking binary discordant binomial $p$ and binary partition inapplicable (`None`).
    5. Items missing from *both* arms enter Layer 1 only when frozen `planned_item_ids` / `run-plan.json` is provided; otherwise `population_scope = "observed_union"`.

## 5. Config-First Bindings, BFCL Staging, and Exposure Studies

- **Model and actor bindings (`IMPLEMENTED`):** `model_binding.py` freezes logical `model_id`, exact `api_model`, provider endpoint, BFCL registry settings, and `canonical_sha256`; `actor_binding.py` freezes runtime/agent Harbor launch specs into `execution/actor-binding.json`. `model_compare.py` enforces `actor_binding_sha256` consistency across both runtime-backed and agent-backed rows whenever captured (`R10-06`).
- **BFCL run-owned staging (`IMPLEMENTED`):** Installed `bfcl-eval` bytes stay read-only. `bfcl_package.py` stages run-owned copies for configured model registration (`--diagnostic`) and deterministic tool-order overlays (`bfcl_study.py`). `bfcl_variants.py` enforces family/identity pin membership before staging or dispatch (`R10-07`).
- **Exposure studies and manifest-bound variants (`IMPLEMENTED`):** `exposure_study.py`, `exposure_selection.py`, `exposure_report.py`, `exposure_protocol.py`, and `exposure_repeat.py` implement seeded exact-ID studies, `exposure-study-lock-v1`, and exact integer subset-sum repeat tests (`bfcl-repeat-protocol.md`). Diagnostic variant summarizers (`cybermetric_variants.py`, `bfcl_variants.py`) keep `nota-v1` frozen, bind NOTA cohorts via ordered selection + `cybermetric-variant-manifest.json`, stamp `contamination_label="public_possible"`, enforce single `run_id`, `benchmark_version`, and intra-arm transformation seed after exact-replay deduplication (`R10-09`), and retain unrounded `exact_binomial_p`.

## 6. Trajectory Forensics (`ATIF` and Deterministic Scanners)

`src/bencheval/retrieval_audit.py` already classifies `ATIF-v1.7` usability (`30/32` retained AP1 trials classified `usable`, `2/32` `no_agent_material`), preserves `observation_status` (`usable`, `no_agent_material`, `partial_truncated`, `unreadable`), and emits `verdict="not_run"` whenever missing, synthetic-error-only, unreadable, or >2 MiB truncated logs preclude a clean negative observation while always preserving positive `retrieval_observed` findings (`SV2.3` / `R4-01` / `R5-01`).

**Proposed extension (`Phase 2 / SCB.3`):**

- **Extend existing ATIF step handling (`retrieval_audit.py:481`):** Reuse `_classify_agent_file_activity` and structured ATIF `steps[]` traversal so scanners inspect agent reasoning, tool invocations, and tool outputs cleanly without duplicating the existing parser.
- **Expanded zero-LLM deterministic scanners (validated against labeled positive & negative controls):**
  - `external_retrieval` (`high`): Search-Time Contamination URLs (`huggingface.co/datasets`, `github.com/.../(issues|pull|commit|blob)`, `swebench.com`, `tbench.ai`).
  - `git_local_history` (`high`/`advisory`): `git log --all`, `git log -S`, `git log -G`, `git reflog`, `.git/logs/HEAD`.
  - `interactive_stall` (`advisory`): interactive pager/editor invocations (`less`, `more`, `vim`, `nano`, `man`, or unpaged `git log`/`git diff`) when a trial timed out or stalled.
  - `verifier_env_anomaly` (`advisory`, stored in separate `verifier_findings` tuple): scans `verifier/` logs for HTTP `502`/`503`/`504`, DNS/TLS errors, or `ModuleNotFoundError` inside `tests/test.sh` without affecting agent `observation_status`, `retrieval_audit` verdict, or official Harbor `primary_pass`.
  - **Discrimination fixtures (`Q-03`):** Require independently labeled fixtures for executed tool actions, quoted commands, failed retrieval attempts, successful retrieval, and verifier-only activity alongside full 86-trial retained replay.

## 7. Portable Private Proofs (`private_proof_v1`) and Operator Console (`bencheval ui`)

- **`runs.jsonl` and `private_proof_v1` (`IMPLEMENTED`):** `live_run_manifest.py` serializes appends with `fcntl.flock` and monotonic lifecycle checks. `proof_bundle.py` exports permanent content-addressed `results/proofs/sha256/<inventory-sha256>/` directories binding `inventory.json`, `proof.json`, `history.jsonl`, `projection.json`, `evidence.jsonl`, `run-plan.json`, `report.md`, and `artifacts/{raw,capture}/...` with no-follow verification and zero delete path.
- **Local operator console (`IMPLEMENTED`):** `bencheval ui [--port <port>] [--no-open]` binds strictly to `127.0.0.1` (`ui/security.py` single-use `?cap=` nonce -> `HttpOnly; SameSite=Strict` cookie, Host/Origin/WebSocket guards). `application/operations.py` shares `execute_evidence_report` and `execute_evidence_comparison` with `cli.py` (`C2`); `ui/session.py` owns at most one active mutating child process with explicit cancellation. Full contracts live in [operator-console-contract.md](api/operator-console-contract.md).

## 8. Source Tree and File Responsibilities

Every production source file under `src/bencheval/` (`78` `IMPLEMENTED` + `1` `PROPOSED Phase 1`) has one architectural home:

```text
config/
  benchmarks.yaml                     - Catalog of 11 benchmarks (5 executable, 3 diagnostic, 3 pending) and dataset identity pins.
  models.yaml                         - Model registry with provider routes, exact api_model bindings, and BFCL registration metadata.
  bfcl-v4-supported-models.yaml       - Canonical BFCL upstream support allowlist.
  experiments.yaml                    - Empty placeholder matrix (deferred; no wired loader).
  audits/                             - [PROPOSED Phase 1] Pinned item_audit_v1 YAML manifests (hle-verified-v1 and cybermetric-500-structural-v1; GPQA external-only per A1).
  pricing/                            - Dated token reference pricing sheets for observational cost estimates.
  providers/, runtimes/, agents/      - Typed provider routes, Harbor runtime pins, and native/scaffold agent profiles.
  slices/, studies/                   - Typed slice manifests (with budgets/judges) and exposure study manifests/selections.

src/bencheval/
  __init__.py                         - Public package exports (EvidenceRecord, registries, DTOs, core exceptions).
  domain.py                           - Frozen domain types (RunPlan, FailureLabel, SliceManifest, budgets, access enums); pure, no I/O.
  contracts.py                        - Internal protocol interfaces for planners, adapters, and evidence sinks.
  models.py                           - Legacy selftest SummaryRow and TaskContract models kept separate from EvidenceRecord.
  exceptions.py                       - Typed BenchEvalError hierarchy (ComparisonError, EvidenceValidationError, AdapterFailureError).
  backends.py                         - Backend identifier constants (harbor, inspect, local).
  ids.py                              - Deterministic run ID and physical launch ID generators.
  identity_strings.py                 - Canonical SHA-256 and version-string helpers; pure file/byte hashing.
  paths.py                            - Workspace root, BENCHEVAL_HOME, results root, and wheel-bundled asset resolution.
  path_safety.py                      - Symlink, traversal, instance-ID, and input-output aliasing guards for safe writes.
  config_cache.py                     - Unified invalidation helper across all stat-keyed config loader caches.
  budget_defaults.py                  - Budget class definitions and default per-instance wall/cost ceilings (§9).
  benchmark_registry.py               - Strict Pydantic loader for config/benchmarks.yaml and identity pin schemas.
  slice_manifest.py                   - Stat-cached loader for config/slices/*.yaml and ordered instance-ID extraction.
  manifest.py                         - Legacy line-oriented task-ID manifest parser for instances_source slices.
  model_registry.py                   - Stat-cached loader for config/models.yaml enforcing unique model IDs fail-closed.
  provider_registry.py                - Stat-cached loader for config/providers/*.yaml and OpenAI-compatible launch env resolution.
  runtime_registry.py                 - Stat-cached loader for config/runtimes/*.yaml with Harbor agent version pins.
  agent_registry.py                   - Stat-cached loader for config/agents/*.yaml enforcing admission gates (admitted/draft/scaffold).
  model_binding.py                    - Canonical model/provider/BFCL binding snapshots and fail-closed endpoint verification.
  actor_binding.py                    - Canonical runtime/agent Harbor binding snapshots and SHA-256 provenance digests.
  benchmark_plan.py                   - Two-phase RunPlan builder, warm _resolve_slice_manifest coherence, and budget clamping (§9).
  adapter_admission.py                - Admission predicates separating executable, wired diagnostic, and pending catalog rows.
  doctor.py                           - Host, credential, harness, and plan-aware preflight checks (run_plan_doctor).
  preflight_report.py                 - Structured preflight_v1 negative-evidence JSON writer with public/private redaction.
  control_plane_executor.py           - Dispatches RunPlan to adapters under cumulative monotonic deadlines, stamps wall budgets, and emits EvidenceRecord JSONL.
  lifecycle.py                        - Transient artifact cleanup, Generator[None] observers, and signal-shielded subprocess-group teardown.
  run_isolation.py                    - Dirfd-pinned O_NOFOLLOW exclusive directory/file I/O helpers preventing symlink races.
  redaction.py                        - Secret value collection and recursive string/JSON scrubbing for logs and public exports.
  anthropic_role_shim.py              - Loopback/gateway HTTP shim adapting Anthropic system-role and OpenAI auth headers for containers.
  terminal_bench_harbor.py            - Harbor Terminal-Bench adapter pinning container agent versions and parsing verifier_result.rewards.
  harbor_claude_code_npm.py           - Harbor Claude Code npm version pin and container launch argument helper.
  harbor_codex_npm.py                 - Harbor Codex CLI npm version pin and container launch argument helper.
  gpqa_adapter.py                     - Inspect Evals GPQA Diamond adapter, CSV pin verification, and [PROPOSED Phase 0] log explanation parser.
  hle_adapter.py                      - Two-phase CAIS HLE predict/judge adapter, completion-cap binding, and dirfd-pinned score parser.
  bfcl_native_adapter.py              - Official bfcl generate/evaluate adapter reconciling generation inference errors against score JSONL.
  bfcl_package.py                     - Read-only bfcl-eval tree hashing and run-owned registration/overlay package staging.
  cybermetric_adapter.py              - Narrow stdlib HTTP CyberMetric-500 evaluator (verifier_integrity_label="bencheval") and [PROPOSED Phase 2] per-attempt finish_reason capture.
  swebench_adapter.py                 - Diagnostic-only two-phase Inspect SWE (codex-cli) + swebench==5.0.1 evaluator adapter.
  swebench_pro_harbor.py              - Pending SWE-bench Pro Harbor wrapper (not wired for live dispatch).
  cybergym_adapter.py                 - Pending catalog-only CyberGym stub (v1 dual-use excluded).
  exploitgym_adapter.py               - Pending catalog-only ExploitGym stub (v1 dual-use excluded).
  external_agent_adapter.py           - Bounded subprocess wrapper for external CLI agent scaffolds (no native verifier authority yet).
  momo_agent_adapter.py               - Compatibility re-exports for the non-executable momo agent scaffold.
  evidence.py                         - Additive v0.3 EvidenceRecord schema, JSONL read/write/sink, and pass@k eligibility predicates.
  access_evidence.py                  - Concrete launch effective-access evidence builders (never inferred from RunPlan.network_policy).
  retrieval_audit.py                  - Deterministic trajectory/log auditor, observation_status gating, and [PROPOSED Phase 2] extended ATIF/verifier scanners.
  provenance_gates.py                 - Captured-axis, provisional-version, harness-version, and configured wall-clock budget validity predicates (R11-01).
  item_audit.py                       - [PROPOSED Phase 1] Pure loader/matcher for config/audits/*.yaml and --audit-file overlays enforcing evidence_tier and component validity; never mutates verdicts.
  score_summary.py                    - PreparedEvidencePopulation, unit classifier, native summaries, protocol snapshots, [PROPOSED Phase 1] DerivedItemOutcome projection, and [PROPOSED Phase 2] 4-layer Score Change Breakdown.
  stats.py                            - Attempt deduplication, Wilson/Newcombe/paired CIs, exact binomial p, Horowitz-Manski, and [PROPOSED Phase 2] unlaunched-gated monotone sensitivity bounds.
  pricing.py                          - Dated YAML pricing-sheet loader and observational record cost estimation.
  live_run_manifest.py                - Append-only flock-serialized runs.jsonl ledger and validated current-state projection.
  live_proof.py                       - Registration qualification (SV0 exact planned population & axis checks) and pilot lane verification.
  report.py                           - Single/multi-run Markdown report renderer (native units, protocol diff, 4-field disclosure, [PROPOSED] audit & breakdown sections).
  evidence_compare.py                 - Same-actor/same-model cross-run comparator with provenance/budget gates, coverage, and paired outcomes.
  model_compare.py                    - Constant-runtime/agent model comparator enforcing actor_binding_sha256, wall budgets, and model_comparison validity.
  runtime_compare.py                  - Constant-model runtime comparator enforcing wall budgets over shared eligible instances.
  product_compare.py                  - Multi-axis product comparator validating per-side single-config consistency, wall budgets, and unit eligibility.
  export.py                           - Parquet and DuckDB analytical warehouse exporter over EvidenceRecord JSONL.
  run_bundle.py                       - Legacy private/public tar.gz run-bundle exporter failing closed on unreadable references.
  proof_bundle.py                     - Permanent private_proof_v1 export/verify/import and offline HLE + [PROPOSED Phase 0] GPQA proof explain.
  exposure_study.py                   - ExposureStudyManifest schema/loader for freshness_contrast and representation_pair studies.
  exposure_selection.py               - Deterministic seeded exact-ID slice selector writing .selection.json manifests.
  exposure_report.py                  - Locked exposure-report-v1 JSON/MD generator and offline exposure-study-lock-v1 verifier.
  exposure_protocol.py                - Blocked 3-arm exposure-protocol-lock-v1 builder and verifier for repeat protocols.
  exposure_repeat.py                  - Exact integer subset-sum permutation test engine for blocked repeat studies.
  bfcl_study.py                       - Deterministic BFCL tool-order rotation generator (sha256_rotate_v1) and manifest verifier.
  bfcl_variants.py                    - Diagnostic BFCL alias/reinstantiation/order runner, family-pin guard, and single-run arm summarizer.
  cybermetric_variants.py             - Diagnostic CyberMetric optperm-v1 and frozen nota-v1 builder, runner, and single-run arm summarizer.
  cli.py                              - Argparse CLI entrypoint delegating report/compare/proof/study/run commands to shared domain/app operations.
  application/__init__.py             - Public exports for OperatorOperations and frozen ui_v1 DTOs.
  application/dto.py                  - Frozen ui_v1 Pydantic view/request DTOs (extra="forbid"); no business logic.
  application/operations.py           - Shared CLI/Console executors (C2), single-plan start, O(N) conflict-safe telemetry (R11-02), and bounded untrusted readers.
  ui/__init__.py                      - Optional NiceGUI UI package marker (keeps core NiceGUI-free).
  ui/app.py                           - Loopback-only (127.0.0.1) NiceGUI application factory and browser launch hook.
  ui/security.py                      - Per-process ?cap= capability exchange, HttpOnly cookie, and Host/Origin/WebSocket middleware.
  ui/session.py                       - Single active RunSessionController with PGID tracking, late-frame drain, and explicit cancellation.
  ui/pages.py                         - NiceGUI page renderers consuming frozen DTOs only; no direct storage or scoring logic.
```

## 9. Budget Envelopes, Security Gates, ADRs, and Guardrails

### Budget Envelope Semantics (`§9`)

- `SliceBudget` declares `max_wall_clock_sec_per_instance` and `max_total_cost_usd` (plus required `max_completion_tokens` for HLE). `benchmark_plan.py` classifies the slice into a `BUDGET_CLASS_DEFAULTS` band and clamps `max_wall_per_instance = min(slice_wall_per_instance, default_wall)` and `max_cost = min(slice_cost, default_cost)`, setting `max_wall_clock_sec = max_wall_per_instance * len(instance_ids)`.
- Per-instance and run-total wall limits are distinct `RunPlan` fields: adapters must **never** derive a per-instance deadline by dividing `max_wall_clock_sec`. Executors track elapsed `time.monotonic()` and clamp each subsequent instance's timeout against remaining `max_wall_clock_sec`. Aggregate harnesses (GPQA, HLE) enforce run-total wall time only.
- `max_cost_usd` is a planning estimate, not a provider-enforced dollar shutoff.

### Security Boundaries and Verification Gates

- **Dual-use boundary:** `cybergym` and `exploitgym` stay `executable: false` in v1; no PoC execution lifecycle ships.
- **Untrusted inputs:** Datasets, logs, trajectories, model outputs, and browser paths are untrusted. Public exports strip host paths and secrets; private bundles exclude secret-bearing env files.
- **Tier 0 gate (`make check-production-v1`):** Installed `analytics` extra (`duckdb`, `pyarrow`), full test suite with `>=80%` production coverage, separate uninstrumented `<15 ms` planner latency test, Ruff lint/format, ShellCheck/`bash -n`, `uv lock --check`, executable catalog count `== 5`, and unknown-benchmark refusal. CI also runs `uv audit --preview-features audit-command`.
- **Tier 1 / Tier 2:** Defined in [production-readiness.md](context/production-readiness.md); route-scoped Tier-2 ledgers live under `docs/context/tier2/`.

### Architecture Decisions

- **`ADR-SV-02` (`ACCEPTED`):** Refuse whole-slice (`aggregate_slice`) and BFCL category (`category_aggregate`) rows in all per-instance comparisons and `pass^k`; direct operators to native `bencheval report`, proof-backed `DerivedItemOutcome` overlays, or exact-case slices.
- **`ADR-SV-03` (`ACCEPTED`, `USER_DECISION A1` + `R12-02`):** External item-quality audits (`SV-R1`) carry an explicit `evidence_tier` (`peer_reviewed_revision`, `deterministic_structural`, `external_unverified`) and component validity (`question_valid`, `answer_valid`, `rationale_valid`, `finding_kind`) loaded by `item_audit.py` and verified against the analyzed run's frozen `benchmark_version` / dataset SHA-256. Only `hle-verified-v1.yaml` and `cybermetric-500-structural-v1.yaml` ship inside `config/audits/`; GPQA external audits (Epoch-16 `8.1%` and `GPQA-Diamond-Clean`) load only via `--audit-file` as `external_unverified` and are barred from populating `SCB` Layer 3. All overlays are strictly read-only and never alter `EvidenceRecord`, native scores, registration, or `private_proof_v1` digests.
- **`ADR-SV-05` (`ACCEPTED`):** Bind HLE `max_completion_tokens` in `RunPlan`, report nested coverage/Horowitz-Manski bounds on per-instance comparisons, track `observation_status` in `retrieval_audit.py`, and render 4-field disclosures.
- **`ADR-SV-08` (`ACCEPTED`, `USER_DECISION B1 + HITL 1` + `R12-03`/`R12-07`/`R12-08`/`R12-09`):** Summarize score movement through an overlap-preserving per-item table and descriptive 4-layer **Score Change Breakdown** (`PairedScoreBreakdown` / `SingleRunOutcomeBreakdown`, never claiming causal attribution), using paired `paired_diff_ci` and explicit `residual_scope` (`audited_clean_shared` only when `audit_bound=True`, `truncation_observability == "captured"`, and every item in $\mathcal{S}_{\text{rem}}$ has affirmative `question_valid is True and answer_valid is True` with no `uncertain`/defect finding; otherwise `unaudited_shared_residual`), plus optional monotone-attrition sensitivity sub-bounds weakly nested (`<=`) inside primary Horowitz-Manski bounds and restricted strictly to concretely launched records (`not is_prelaunch_or_unlaunched_record`). Capture per-attempt `finish_reason` directly in `cybermetric_adapter.py` and `output.choices[0].stop_reason` in GPQA `proof explain`, separate Inspect `model_length` context rejections from generation-cap truncation, retain shipped HLE counters unchanged without `truncated_at_cap_upper_bound`, keep pinned CAIS HLE unwrapped with zero HTTP proxy, and derive `truncation_observability` strictly per record (`captured` / `partial` / `unmeasured`).
- **`ADR-SV-09` (`ACCEPTED`, `USER_DECISION`):** Reject building third-party `EvalSpec` / `Every Eval Ever` metadata-exchange exporters and reject building self-hosted pre-cutoff GPU anchor calibration gates. Keep BenchEval focused on local native-authority proofs, `SV-R1` overlays, descriptive score breakdowns, and ATIF trajectory audits.

### Implementation Guardrails and Revisit Triggers

- **Dependency direction:** `ui/pages.py -> application/{operations,dto}.py -> domain/scoring/adapters`; `domain.py`, `stats.py`, `provenance_gates.py`, and `item_audit.py` stay pure (no subprocess or network I/O).
- **Packaging parity:** Every new runtime directory under `config/` (including `config/audits/`) must be registered in `pyproject.toml` `[tool.hatch.build.targets.wheel.force-include]` and `scripts/export-config-bundle.sh`.
- **Revisit triggers:** Reopen `C3`–`C6` only when a concrete bug touches duplicate executor/adapter code; reopen `U3.2` only when local manifest/evidence volume breaches interactive Console latency; reopen cohort-independent `nota-v2` only if a new MCQA campaign requires subset-independent draws.
