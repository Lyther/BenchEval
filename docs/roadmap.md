# Execution Roadmap

Status: ACCEPTED
Source architecture: [docs/architecture.md](architecture.md)
Last updated: 2026-12-21

This document tracks BenchEval's shipped baseline, live proof ledger, retained offline acceptance cases, and executable work phases. Completed historical milestones (`X0`–`X5`, `CF1`–`CF3`, `SEC1`, `M-OC1`, `SV0`–`SV2`, Round 8 + `C1`/`C2`) live in git history.

## Current Baseline

- **Merged on `main` (`24fa171`):** `SV0`–`SV2` score validity (`PR #30`), Round 8 core correctness + variant guards + `C1` (`PreparedEvidencePopulation`) + `C2` (shared CLI/Console report & compare executors) + consolidated documentation (`PR #31`), `M-OC1` operator clarity (`PR #22`), `M-AP1` pilot (`PR #27`), config-first bindings (`CF1`–`CF3`), and loopback NiceGUI console (`bencheval ui`).
- **Open remediation PR `#32` (`fix/round9-remediation @ 58863d8`, `10` commits ahead of `main`):** Rounds 9, 10, and 11 remediation (`R9-01`..`R9-16`, `R10-01`..`R10-10`, `R11-01`/`R12-01` configured wall-clock budget comparability across Harbor and all four comparators, `R11-02` `O(N)` conflict summary bucketing, `R11-03` pilot evaluation vs attempt counts, and unreaped-sentinel / bounded post-`SIGKILL` child-group frame drain in `ui/session.py`) passing `make check-production-v1` (`1,811 passed`, `86%` coverage), Linux `8/8` `verify_budget.py --cybermetric`, `performance.py` (`4,000` conflicted rows in `0.061s`), and all offline QA replay kits.
- **Catalog state:** 11 catalog rows, 5 executable (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, `cybermetric-500`), 3 diagnostic-only (`bfcl-v4-live`, `bfcl-v4-tool-order-v1`, `swe-bench-verified`), 3 pending (`swe-bench-pro`, `cybergym`, `exploitgym`), 41 models, 2 admitted runtimes (`claude-code`, `codex-cli`), 0 admitted agents (`terminus-2` draft, `momo` scaffold), 1 admitted provider (`bytellm`; `ollama-cloud` draft since subscription cancellation on 2026-10-18).

## Live Proof Ledger

| Benchmark | Tier 0 | Tier 1 live anchor | Tier 2 status | Scope note |
| --- | --- | --- | --- | --- |
| `terminal-bench` | Executable | `fix-git` (`tier1-one`): `claude-code` 2.1.235 `run-20261130-072340-564385-8f9648b3` (reward `1.0`), `codex-cli` 0.148.0 `run-20261130-081413-964707-5fecfe16` (reward `1.0`); August proofs `4f43e296`, `aa08dd1d`; cleanup replay `facd93a7` | Approved route-scoped (`bytellm` x `claude-code`/`codex-cli`) | `fix-git` smoke only; `terminus-2` stays `draft` |
| `gpqa-diamond` | Executable | `smoke` (2 unique x 4 epochs): `run-20260825-160511-036214-304c2cee` (`sha256:aa19d02b...ff0eda`, 8/8), refresh `run-20261130-072224-911348-f5268d54`, cleanup replay `7ace1b73` | Approved route-scoped (Inspect on `bytellm`) | Keep 2-unique x 4-epoch bound attached |
| `hle` | Executable | `smoke` (2 samples): `run-20260826-135512-189732-203685b9` (`sha256:4be3b7cd...f4b62b`, official 0/2, cleanup success), clean-host `run-20260909-073706-188201-02ec6d7d` | Approved route-scoped (CAIS + judge on `bytellm`) | 2-sample smoke bound attached; see `SV-Close.3` |
| `bfcl-v4` | Executable | `smoke-5` `run-20260824-045622-854659-a46ae44d`, refresh `run-20260826-083403-019994-e449daac` (`sha256:8323f916...0c38bc`), clean-host `run-20260909-054622-852393-b3c7eefe`, plus 200-case canonical cohorts | Approved route-scoped (`bfcl-eval` allowlist on `bytellm`) | Cleanup replay `not-applicable` |
| `cybermetric-500` | Executable | `smoke-5` `run-20261130-101652-173021-acd16972` (`gemini-3-flash-preview` / `bytellm`, 5/5, proof `sha256:3c565889...871b0b`) | Not claimed (Tier 0 / Tier 1 narrow admission) | Local `cybermetric-evaluator-v1` (`verifier_integrity_label: bencheval`) |

Run IDs locate evidence on `dev-box-cpu`; exported `private_proof_v1` directories are portable by digest. Detailed Tier-2 ledgers live under `docs/context/tier2/`.

## Retained Offline Acceptance Cases

Retained private proofs and same-judge artifacts on `dev-box-cpu` serve as `$0` offline regression anchors:

| Case | Artifact / Inventory SHA-256 | Expected offline behavior |
| --- | --- | --- |
| HLE A | `b3260e8b17d46ec4da9a848270df2aa69bcf0d59ef94f8cedd81b6dc48601b77` | `1/2 judgments (50.00%)`, whole slice failed, `proof explain` verified (post-artifact calibration exception) |
| HLE B | `4be3b7cdfb9f06b5eef96929dface503ea68cdbd5b3652126fdaf939e9f4b62b` | `0/2 judgments (0.00%)`, whole slice failed, `proof explain` verified |
| HLE C | `4a00ff6e057d0da347366179587d991e5a9a3a8feea6f96e73be47da3fa6c80e` | Prelaunch drift on 2 planned slots, score unavailable, `proof explain` returns `unavailable` |
| HLE D | `85c59dce2e1ebcbe5decd7cd625a72216382a00a1812b07f6ecbf30e9f9b079b` | Second prelaunch failure proof, score unavailable |
| GPQA (4 proofs) | `a8f17d90...`, `aab0d3a9...`, `90978d9e...`, plus August `aa19d02b...` (legacy log filename) | `8/8 scored samples (100.00%)` (2 unique x 4 epochs, `32/32` `output.choices[0].stop_reason == "stop"`); `compare` stays refused; `SV-Close.2` transitions all 4 proofs to `proof explain` `verified` via verified `verifier_log_path` |
| DeepSeek HLE-50 `8k vs 65k` | Retained same-judge `ap1_tier1/hle_65k/judged_astra/` + `HLE-Verified` (`0bc83643...`) | Baseline `3/50` (`6.00%`), `65k` observed `21/46` (`45.65%`, `4/50` unresolved), shared-46 paired delta `+39.13 pp` (`18/0`, exact `p = 7.63e-6`), full-50 HM bounds `[+36.0, +44.0] pp`; `10` Gold recoveries, `7` Revision recoveries (`4` with `answer_valid=True`), `1` Uncertain; `truncation_observability="unmeasured"` (`SV-R1` primary acceptance case) |

---

## Phase 0: Baseline Closure, Offline GPQA Proof Explain, and HLE Live Proof (`SV-Close`)

**Objective:** Land Rounds 9–11 fixes (`PR #32`) onto `main`, ship `$0` offline GPQA `proof explain` across all 4 historical proofs, and capture one verified post-`SV2.1` HLE smoke proof (`< $0.20`).
**Exit gate:** `main` passes `make check-production-v1` with `PR #32` (`fix/round9-remediation @ 58863d8`) merged; offline GPQA `proof explain` passes synthetic mixed/missing-ID controls and all 4 retained GPQA proofs; one post-`SV2.1` 2-sample HLE proof verifies with `score_status == "verified"`.

- [ ] `SV-Close.1` Merge `PR #32` (`fix/round9-remediation`) and reconcile Dependabot PR `#28`
  - Files: branch merge into `main`; `.github/workflows/` (`origin/dependabot/github_actions/github-actions-33fc1cad45`, open PR `#28`).
  - Scope: Merge open `PR #32` (`fix/round9-remediation @ 58863d8`, resolving `R11-01`/`R12-01`, `R11-02`, `R11-03`, and unreaped-sentinel / bounded post-`SIGKILL` child-group drain) into `main` once CI passes, reconcile open Dependabot PR `#28`, and keep untracked `docs/deliverables/` excluded.
  - Dependencies: GitHub CI green on `PR #32` + owner merge.
  - Acceptance evidence: GitHub CI green on `main` (including `uv audit` and `make check-production-v1`), plus `8/8` Linux `verify_budget.py --cybermetric` passing.

- [ ] `SV-Close.2` Specify and implement offline GPQA `bencheval proof explain` (`$0` spend)
  - Files: `src/bencheval/gpqa_adapter.py`, `src/bencheval/proof_bundle.py`, `tests/specs/test_private_proof_v1_contracts.py`, `docs/api/internal-contracts.md`, `docs/ops/benchmarks/gpqa-diamond.md`.
  - Scope: Implement `parse_gpqa_official_log_explanation()` and wire `GPQA_ADAPTER_ID` into `explain_private_proof()` per [architecture.md §3](architecture.md#3-execution-lifecycle-official-authority-and-offline-proof-explain) (`R12-10`): resolve the inventoried log from verified `evidence.verifier_log_path` (supporting August proof `aa19d02b`'s older filename), reject duplicate JSON keys, bind expected unique sample IDs from retained plan/eval metadata (rejecting missing entire sample IDs as well as missing epochs), locate the named `choice` scorer explicitly, reconcile reduced `scored_samples == U` against `correct_sample_epochs / (U * E)`, read `sample["output"]["choices"][0]["stop_reason"]`, and emit text-free per-`(sample_id, epoch)` metadata. Update `tests/specs/test_private_proof_v1_contracts.py` line 1511 so unsupported-adapter refusal tests `bfcl`/`terminal-bench-harbor`, while locking mixed-outcome (`5/8`) and missing-ID GPQA controls. Do not weaken `ADR-SV-02` whole-slice `compare` refusal.
  - Dependencies: `SV-Close.1` (can be specified offline in parallel).
  - Acceptance evidence: `pytest tests/specs/test_private_proof_v1_contracts.py` green (including mixed `5/8` and missing-ID tests); offline `bencheval proof explain` passes all `4/4` retained GPQA proofs on `dev-box-cpu` (`a8f17d90`, `aab0d3a9`, `90978d9e`, `aa19d02b`) with `0` prompt/CoT fields.

- [ ] `SV-Close.3` Align HLE smoke judge route and capture post-`SV2.1` live proof (`< $0.20`)
  - Files: `config/slices/hle-smoke.yaml`, `config/models.yaml` (if alias entry needed), `docs/ops/benchmarks/hle.md`, `docs/roadmap.md`.
  - Scope: Update `judge_model_id` from unserved `gpt-5.3-chat-2026-03-03` to verified live ByteLLM `gpt-5.3-chat` (or restore dated route on ByteLLM); keep `max_completion_tokens` explicitly bound; run `bencheval doctor` and 2-sample `hle/smoke` on `dev-box-cpu` (`< $0.20`), export `private_proof_v1`, and record its digest in the Live Proof Ledger.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: `bencheval proof verify` exits `0` and `bencheval proof explain` exits `0` with `score_status == "verified"`, expected denominator (`2`), and captured `requested_max_completion_tokens` (`R12-10`).

---

## Phase 1: Proof-Backed Component Item Audits and Zero-Spend Retained Recounts (`SV-R1`)

**Objective:** Land non-mutating component-level item-quality overlays (`ADR-SV-03`) with a read-only proof-backed item projection and turn the already-paid `dev-box-cpu` `ap1_tier1` corpus into reconciled evidence at `$0` API spend before Console UI fan-out.
**Exit gate:** `item_audit.py`, `config/audits/`, and `DerivedItemOutcome` pass non-mutation, component-validity, frozen-dataset-binding, and wheel-bundle checks; the DeepSeek HLE-50 `8k vs 65k` + `HLE-Verified` recount (`18/0`, `10` Gold recoveries), GPQA (`Epoch-16` vs `Allcock-9`), and CyberMetric sensitivity analyses reproduce cleanly at `$0` spend.

- [ ] `SV-R1.1` Add component-level `item_audit.py`, tiered `config/audits/` manifests, and wheel packaging (`USER_DECISION A1` + `R12-02`/`R12-05`)
  - Files: `src/bencheval/item_audit.py` (new), `config/audits/hle-verified-v1.yaml` (new), `config/audits/cybermetric-500-structural-v1.yaml` (new), `pyproject.toml`, `scripts/export-config-bundle.sh`, `tests/specs/test_item_audit_contracts.py` (new).
  - Scope: Implement frozen `ItemAuditManifest` (`item_audit_v1`) with `AuditEvidenceTier` (`peer_reviewed_revision`, `deterministic_structural`, `external_unverified`) and `AuditedItemEntry` component validity (`question_valid`, `answer_valid`, `rationale_valid`, `finding_kind`), verifying `source_dataset_sha256` against the analyzed run's frozen `benchmark_version` / dataset digest and emitting `audit_id`, `upstream_version`, and `manifest_sha256`. Bundle **only** `hle-verified-v1.yaml` (`skylenage-ai/HLE-Verified@0bc83643...`, `2,500` items with exact component validity) and `cybermetric-500-structural-v1.yaml` (`16` `_SELF_REFERENTIAL_PATTERN` `transformation_dependency` items + `1` `cybermetric-33f7c21cab97aaa0` `answer_defect` + `2` IP-equivalence flags) in `pyproject.toml` `force-include` and `scripts/export-config-bundle.sh`. Support local external cross-checks via `--audit-file <path.yaml>` forced/validated as `external_unverified`. Do not modify any scoring adapter or `EvidenceRecord` schema.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: Contract tests pass for valid matching, component-level discrimination (`rationale_only_revision` != `answer_defect`), frozen dataset-digest mismatch refusal, `evidence_tier` enforcement, non-mutation of `EvidenceRecord`/`NativeScoreSummary`/`private_proof_v1`, and wheel/bundle lookup via `BENCHEVAL_HOME`.

- [ ] `SV-R1.2` Build read-only `DerivedItemOutcome` projection and wire `--audit` / `--audit-file` into `proof explain` and per-instance `report`
  - Files: `src/bencheval/score_summary.py`, `src/bencheval/proof_bundle.py`, `src/bencheval/report.py`, `src/bencheval/cli.py`, `tests/test_report.py`, `tests/specs/test_private_proof_v1_contracts.py`.
  - Scope: Implement read-only, text-free `DerivedItemOutcome` (`source_item_id`, `epoch`, `native_verdict`, `eligibility`, `observed_stop_reason`, `audit_annotation`) from verified `private_proof_v1` / raw native artifacts or per-instance `EvidenceRecord`s (returning `status="unavailable"` when only aggregate JSONL is supplied without raw/proof artifacts; never manufacturing synthetic per-item `EvidenceRecord`s). Wire `--audit <bundled_audit_id>` and `--audit-file <path.yaml>` into `bencheval proof explain` and `bencheval report` rendering `## External Item-Quality Sensitivity` strictly below native score summaries with an explicit unverified-source warning banner for `external_unverified` files. Defer Console UI integration to `SCB.3` (Round 12 §7 simplification).
  - Dependencies: `SV-R1.1`, `SV-Close.2`.
  - Acceptance evidence: `bencheval proof explain --audit` and `bencheval report --audit` / `--audit-file` keep native scores byte-identical, report `unavailable` on aggregate-only JSONL, and fail closed on unknown or dataset-mismatched manifests.

- [ ] `SV-R1.3` Zero-spend offline recounts of retained `dev-box-cpu` HLE, GPQA, and CyberMetric evidence
  - Files: `docs/context/ap1-tier1-reanalysis-202612.md` (or companion update to `docs/context/anti-pollution-evaluation-results-20261207.md`), local gitignored `.archify/` EN/ZH explainers (`< 500 KB` each).
  - Scope: Run `$0` offline recounts on `dev-box-cpu` anchored first by the **DeepSeek HLE-50 `8k vs 65k` + `HLE-Verified` acceptance case** (`3/50` vs `21/46`, `+39.13 pp` shared paired delta, `18/0` recoveries/regressions, `[+36.0, +44.0] pp` full-50 HM bounds, `10` Gold recoveries, `7` Revision recoveries of which `4` carry `answer_valid=True`, `1` Uncertain, `truncation_observability="unmeasured"`). Follow with GPQA 4-stratum sensitivity cross-checks comparing Epoch AI's Nov 2026 `16/198` (`8.1%`) vs `GPQA-Diamond-Clean` `9/198` (`7` overlap, `9` Epoch-only, `2` Allcock-only, `180` neither) as `--audit-file` `external_unverified` arms, plus reconciled CyberMetric (`16` self-ref + `1` semantic) and BFCL / `deepseek-v4.1-flash` vs `1214` summaries.
  - Dependencies: `SV-R1.2`.
  - Acceptance evidence: Reproducible offline recount reproduces the exact DeepSeek HLE-50 `18/0` (`10` Gold, `4/7` valid-answer Revision) and GPQA `16/9/7` overlap tables from retained hashes at `$0` model spend; refreshed EN/ZH `.archify/` HTML files verify `< 500 KB`.

---

## Phase 2: Stop-Reason Capture, Descriptive Score Change Breakdown, ATIF Extensions, and Console (`SCB`)

**Objective:** Deliver unlaunched-gated monotone sensitivity sub-bounds, passive per-attempt stop-reason capture, the overlap-preserving descriptive 4-layer Score Change Breakdown (`ADR-SV-08`), extended ATIF forensics with labeled controls, and Console integration.
**Exit gate:** Exact additive breakdown identity holds within `1e-12` over measured partitions with paired `paired_diff_ci` and all 5 boundary rules verified; monotone sensitivity bounds exclude unlaunched skips and weakly nest (`<=`) inside HM bounds; ATIF scanners pass labeled positive/negative controls and 86-trial replay.

- [ ] `SCB.1` Implement unlaunched-gated monotone-attrition sensitivity sub-bounds in `stats.py` (`R12-07`)
  - Files: `src/bencheval/stats.py`, `src/bencheval/score_summary.py`, `tests/test_stats.py`.
  - Scope: Add `monotone_attrition_rate_bounds()` and `monotone_attrition_diff_bounds()` per [architecture.md §4](architecture.md#monotone-attrition-sensitivity-sub-bounds-proposed-phase-2--scb1), gating `m_hard` strictly on `not is_prelaunch_or_unlaunched_record(row)` and the 6-label endogenous allowlist while assigning the exact complement `m_exo = m - m_hard` (including never-launched `_record_budget_skip` rows, `runtime_tool_failure`, `runtime_output_unparseable`, all other `INFRASTRUCTURE_FAILURE_CLASSES`, and unlabelled ineligible slots) to `[0, 1]`. Keep worst-case Horowitz-Manski bounds primary and label monotone bounds as an assumption-dependent sensitivity analysis.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: Unit and Hypothesis tests prove exact partition `m_hard + m_exo == m` across all `21/21` `INFRASTRUCTURE_FAILURE_CLASSES` (including `runtime_tool_failure`, `runtime_output_unparseable`, and unlabelled ineligible rows), weak nesting (`hm_lo == mono_lo <= mono_hi <= hm_hi`), the `1 failed + 1 unlaunched budget-skip` counterexample staying `[0%, 50%]` (never collapsing to `[0%, 0%]`), `m_hard == 0` reproducing Horowitz-Manski identically, and `m_hard + m_exo == 0` collapsing both intervals to point estimates.

- [ ] `SCB.2` Implement passive `finish_reason` capture and descriptive 4-layer Score Change Breakdown (`USER_DECISION A1 + B1 + HITL 1`, `R12-03`/`R12-08`/`R12-09`)
  - Files: `src/bencheval/cybermetric_adapter.py`, `src/bencheval/score_summary.py`, `src/bencheval/report.py`, `src/bencheval/evidence_compare.py`, `src/bencheval/model_compare.py`, `src/bencheval/runtime_compare.py`, `src/bencheval/product_compare.py`, `tests/specs/test_cybermetric_contracts.py`, `tests/specs/test_score_validity_contracts.py`.
  - Scope: Record per-attempt passive `choices[0].finish_reason` in `cybermetric_adapter.py` (preserving `ChatRequest`, `EVALUATOR_SHA256`, and `cybermetric_harness_version()`, and classifying retry terminal outcomes from the winning/final attempt); add `classify_protocol_signal()`, the overlap-preserving per-item table (`protocol_audit_overlap_count`), `SingleRunOutcomeBreakdown`, and `PairedScoreBreakdown` per [architecture.md §4](architecture.md#four-layer-score-change-breakdown-proposed-phase-2--scb2). Separate Inspect `model_length` context-length rejections from generation-cap truncation (`finish_reason == "length"` / Inspect `"max_tokens"`); retain shipped HLE counters untouched with no `truncated_at_cap_upper_bound`; derive `truncation_observability` strictly per record (`F004`); admit only bundled `answer_defect`/`question_ambiguity` into Layer 3 (`R12-02`, `A1`); require affirmative per-item validity (`question_valid is True and answer_valid is True` with no `uncertain`/defect finding across every item in `S_rem`) plus `truncation_observability == "captured"` before emitting `residual_scope == "audited_clean_shared"` (`F003`); use paired `paired_diff_ci` (`R12-08`) and all 5 boundary rules (`0` shared, `0` residual, `k > 1` repeats, frozen `run-plan.json` vs `"observed_union"`). Never weaken native scores or `ADR-SV-02` unit refusals.
  - Dependencies: `SV-R1.2`, `SCB.1`.
  - Acceptance evidence: `Q-01` verified across synthetic, Hypothesis, and retained fixtures: `abs((L2 + L3 + L4) - shared_delta) <= 1e-12`, single-run buckets sum to `non_pass_total`, `unmeasured` runs emit `truncated_at_cap_count=None`, Inspect `model_length` maps to `context_length_limit`, `external_unverified` yields `audit_bound=False` and `unaudited_shared_residual`, structural-only `cybermetric-500-structural-v1` (with `None` semantic validity and `uncertain` IP-equivalence candidates) and any slice retaining `uncertain` items yield `unaudited_shared_residual` even when `truncation_observability == "captured"`, paired discordant controls match `paired_diff_ci`, `cybermetric_harness_version()` stays unchanged, and exact replay invariance holds.

- [ ] `SCB.3` Extend Harbor ATIF forensics with labeled controls and integrate `SV-R1` / `SCB` into Console
  - Files: `src/bencheval/retrieval_audit.py`, `src/bencheval/terminal_bench_harbor.py`, `src/bencheval/application/dto.py`, `src/bencheval/application/operations.py`, `src/bencheval/ui/pages.py`, `tests/specs/test_retrieval_audit_contracts.py`, `tests/test_operator_console.py`.
  - Scope: Extend existing ATIF step handling in `retrieval_audit.py:481` with deterministic `external_retrieval` (Search-Time Contamination URLs), `git_local_history` (`git log --all`/`-S`/`-G`), `interactive_stall` (`advisory`), and separate `verifier_env_anomaly` (`advisory`, scanned from `verifier/` logs without affecting agent `observation_status`, `retrieval_audit` verdict, or official `primary_pass`). Wire validated `SV-R1` bundled-audit selectors and `SCB` DTOs into Console Run Detail, Proofs, and Compare.
  - Dependencies: `SCB.2`.
  - Acceptance evidence: Independently labeled positive/negative ATIF controls (executed tool actions, quoted commands, failed/successful retrieval, verifier-only `HTTP 504`, empty/synthetic-error non-upgrade) pass (`Q-03`); full 86-trial `dev-box-cpu` offline replay completes with `0` false `clean` negatives; Console tests and browser acceptance pass.

---

## Later / Not Now

- **`BFCL X6.4` paid 400-case repeat campaign:** Deferred unless detecting an 8-point excess flip rate would change an operational decision (protocol frozen in [bfcl-repeat-protocol.md](context/bfcl-repeat-protocol.md)).
- **Cohort-independent `nota-v2` MCQA protocol:** Deferred; revisit only if a new MCQA study requires subset-independent NOTA draws beyond manifest-bound `nota-v1`.
- **Selective native-scorer variant revival (`2cbf135`):** Revisit `bfcl-param-key-alias-v1` (scored by official `bfcl evaluate`) only when an operator decision needs deeper BFCL schema-aliasing evidence; hand-authored Terminal-Bench verifier forks from closed PR #29 remain permanently rejected.
- **Catalog promotions:** `swe-bench-verified` stays diagnostic-only; `terminus-2` stays `draft` until a ByteLLM workflow needs it; `momo` stays `scaffold`; `swe-bench-pro`, `cybergym`, and `exploitgym` stay pending.
- **Deferred structural cleanups (`C3`–`C6`) and Console `U3.2`–`U4.2`:** Deferred unless a demonstrated defect or measured local scale threshold warrants a targeted slice.
- **Explicitly rejected (`ADR-SV-09`, 2026-12-18 owner decision):** `EvalSpec` / `Every Eval Ever` metadata-exchange exporters and pre-cutoff GPU anchor calibration gates.
- **Closed historical campaigns:** `MC3.x` math calibration and September BFCL mitigation research are closed (see [docs/context/README.md](context/README.md)).

## Cross-Phase Gates

- [ ] **Architecture source-tree parity:** Before closing each phase, verify `docs/architecture.md §8` matches `find src/bencheval -name '*.py'` (`78/78` existing; `79/79` after `SV-R1.1`).
- [ ] **Wheel packaging parity:** Any new directory under `config/` (`config/audits/` in `SV-R1.1`) must be bundled in `pyproject.toml` `force-include` and `scripts/export-config-bundle.sh` and verified by wheel-install tests.
- [ ] **Tier 0 gate:** Every implementation PR must pass `make check-production-v1` (`>=80%` coverage, `<15 ms` planner latency, Ruff, ShellCheck, `bash -n`, `uv lock --check`) and `uv audit` in CI.
- [ ] **Zero-spend offline gate:** Prove every `SV-R1` and `SCB` change offline at `$0` spend before authorizing any paid run.
