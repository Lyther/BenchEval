# Execution Roadmap

Status: ACCEPTED
Source architecture: [docs/architecture.md](architecture.md)
Last updated: 2026-12-19

This document tracks BenchEval's shipped baseline, live proof ledger, retained offline acceptance cases, and executable work phases. Completed historical milestones (`X0`–`X5`, `CF1`–`CF3`, `SEC1`, `M-OC1`, `SV0`–`SV2`, Round 8 + `C1`/`C2`) live in git history.

## Current Baseline

- **Merged on `main` (`24fa171`):** `SV0`–`SV2` score validity (`PR #30`), Round 8 core correctness + variant guards + `C1` (`PreparedEvidencePopulation`) + `C2` (shared CLI/Console report & compare executors) + consolidated documentation (`PR #31`), `M-OC1` operator clarity (`PR #22`), `M-AP1` pilot (`PR #27`), config-first bindings (`CF1`–`CF3`), and loopback NiceGUI console (`bencheval ui`).
- **Ready to land on local `fix/round9-remediation` (`c9206d8`, 7 commits ahead of `main`, unpushed):** Rounds 9 and 10 remediation (`R9-01`..`R9-16`, `R10-01`..`R10-10`) passing `make check-production-v1` (`1,801 passed`, `86%` coverage) and all three offline QA replay kits.
- **Catalog state:** 11 catalog rows, 5 executable (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, `cybermetric-500`), 3 diagnostic-only (`bfcl-v4-live`, `bfcl-v4-tool-order-v1`, `swe-bench-verified`), 3 pending (`swe-bench-pro`, `cybergym`, `exploitgym`), 41 models, 2 admitted runtimes (`claude-code`, `codex-cli`), 0 admitted agents (`terminus-2` draft, `momo` scaffold), 1 admitted provider (`bytellm`; `ollama-cloud` draft since subscription cancellation on 2026-10-18).

## Live Proof Ledger

| Benchmark | Tier 0 | Tier 1 live anchor | Tier 2 status | Scope note |
| --- | --- | --- | --- | --- |
| `terminal-bench` | Executable | `fix-git` (`tier1-one`): `claude-code` 2.1.235 `run-20261130-072340-564385-8f9648b3` (reward `1.0`), `codex-cli` 0.148.0 `run-20261130-081413-964707-5fecfe16` (reward `1.0`); August proofs `4f43e296`, `aa08dd1d`; cleanup replay `facd93a7` | Approved route-scoped (`bytellm` x `claude-code`/`codex-cli`) | `fix-git` smoke only; `terminus-2` stays `draft` |
| `gpqa-diamond` | Executable | `smoke` (2 unique x 4 epochs): `run-20260825-160511-036214-304c2cee` (`sha256:aa19d02b...ff0eda`, 8/8), refresh `run-20261130-072224-911348-f5268d54`, cleanup replay `7ace1b73` | Approved route-scoped (Inspect on `bytellm`) | Keep 2-unique x 4-epoch bound attached |
| `hle` | Executable | `smoke` (2 samples): `run-20260826-135512-189732-203685b9` (`sha256:4be3b7cd...f4b62b`, official 0/2, cleanup success), clean-host `run-20260909-073706-188201-02ec6d7d` | Approved route-scoped (CAIS + judge on `bytellm`) | 2-sample smoke bound attached; see `SV-Close.2` |
| `bfcl-v4` | Executable | `smoke-5` `run-20260824-045622-854659-a46ae44d`, refresh `run-20260826-083403-019994-e449daac` (`sha256:8323f916...0c38bc`), clean-host `run-20260909-054622-852393-b3c7eefe`, plus 200-case canonical cohorts | Approved route-scoped (`bfcl-eval` allowlist on `bytellm`) | Cleanup replay `not-applicable` |
| `cybermetric-500` | Executable | `smoke-5` `run-20261130-101652-173021-acd16972` (`gemini-3-flash-preview` / `bytellm`, 5/5, proof `sha256:3c565889...871b0b`) | Not claimed (Tier 0 / Tier 1 narrow admission) | Local `cybermetric-evaluator-v1` (`verifier_integrity_label: bencheval`) |

Run IDs locate evidence on `dev-box-cpu`; exported `private_proof_v1` directories are portable by digest. Detailed Tier-2 ledgers live under `docs/context/tier2/`.

## Retained Offline Acceptance Cases

Five private proofs on `dev-box-cpu` (`BenchEval-r5/results/proofs/sha256/`) serve as offline regression anchors:

| Case | Inventory SHA-256 | Expected offline behavior |
| --- | --- | --- |
| HLE A | `b3260e8b17d46ec4da9a848270df2aa69bcf0d59ef94f8cedd81b6dc48601b77` | `1/2 judgments (50.00%)`, whole slice failed, `proof explain` verified (post-artifact calibration exception) |
| HLE B | `4be3b7cdfb9f06b5eef96929dface503ea68cdbd5b3652126fdaf939e9f4b62b` | `0/2 judgments (0.00%)`, whole slice failed, `proof explain` verified |
| HLE C | `4a00ff6e057d0da347366179587d991e5a9a3a8feea6f96e73be47da3fa6c80e` | Prelaunch drift on 2 planned slots, score unavailable, `proof explain` returns `unavailable` |
| HLE D | `85c59dce2e1ebcbe5decd7cd625a72216382a00a1812b07f6ecbf30e9f9b079b` | Second prelaunch failure proof, score unavailable |
| GPQA | `a8f17d90cd44dea3f6a032f7db406ec8061f878626c8b2a7615552fe4c6da2f8` | `8/8 scored samples (100.00%)` (2 unique x 4 epochs); `compare` stays refused; `SV-Close.3` transitions `proof explain` from refused to `verified` |

---

## Phase 0: Baseline Closure, HLE SV2.1 Live Proof, and GPQA Proof Explain (`SV-Close`)

**Objective:** Land verified Round 9–10 fixes onto `main` and close the two remaining `SV` operational items at near-zero spend (`< $0.20`).
**Exit gate:** `main` passes `make check-production-v1` with Rounds 9–10 merged; one post-`SV2.1` 2-sample HLE `private_proof_v1` is exported and verified via `proof explain`; offline GPQA `proof explain` passes synthetic contracts and retained proof `sha256:a8f17d90...`.

- [ ] `SV-Close.1` Land `fix/round9-remediation` and reconcile Dependabot PR `#28`
  - Files: branch merge into `main`; `.github/workflows/` (`origin/dependabot/github_actions/github-actions-33fc1cad45`, open PR `#28`).
  - Scope: Push `fix/round9-remediation` (`c9206d8`) and open its PR into `main` per `USER_DECISION C1` (`2026-12-19`); review and merge or close open Dependabot PR `#28`; keep untracked `docs/deliverables/` excluded.
  - Dependencies: Owner `C1` execution go-ahead after doc review.
  - Acceptance evidence: GitHub CI green on `main` (including `uv audit` and `make check-production-v1`).

- [ ] `SV-Close.2` Align HLE smoke judge route and capture post-`SV2.1` live proof
  - Files: `config/slices/hle-smoke.yaml`, `config/models.yaml` (if alias entry needed), `docs/ops/benchmarks/hle.md`, `docs/roadmap.md`.
  - Scope: Update `judge_model_id` from unserved `gpt-5.3-chat-2026-03-03` to verified live ByteLLM `gpt-5.3-chat` (or restore dated route on ByteLLM); keep `max_completion_tokens` explicitly bound; run `bencheval doctor` and 2-sample `hle/smoke` on `dev-box-cpu` (`< $0.20`), export `private_proof_v1`, and record its digest in the Live Proof Ledger.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: `bencheval proof verify` and `bencheval proof explain` exit `0` on the new post-`SV2.1` HLE proof with `max_completion_tokens` captured.

- [ ] `SV-Close.3` Specify and implement offline GPQA `bencheval proof explain`
  - Files: `src/bencheval/gpqa_adapter.py`, `src/bencheval/proof_bundle.py`, `tests/specs/test_private_proof_v1_contracts.py`, `docs/api/internal-contracts.md`, `docs/ops/benchmarks/gpqa-diamond.md`.
  - Scope: Implement `parse_gpqa_official_log_explanation()` and wire `GPQA_ADAPTER_ID` into `explain_private_proof()` per [architecture.md §3](architecture.md#3-execution-lifecycle-official-authority-and-offline-proof-explain): reject duplicate JSON keys, verify `(sample_id, epoch)` Cartesian completeness (`len(samples) == U * E == results.total_samples`), reconcile reduced `scored_samples == U` against `correct_sample_epochs / (U * E)`, and emit text-free per-`(sample_id, epoch)` metadata. Update `tests/specs/test_private_proof_v1_contracts.py` line 1511 so unsupported-adapter refusal tests `bfcl`/`terminal-bench-harbor` while GPQA `proof explain` is locked with positive and negative tests. Do not weaken `ADR-SV-02` whole-slice `compare` refusal.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: `pytest tests/specs/test_private_proof_v1_contracts.py` green; offline `bencheval proof explain` on `dev-box-cpu` retained proof `sha256:a8f17d90cd44dea3f6a032f7db406ec8061f878626c8b2a7615552fe4c6da2f8` exits `0` with `8/8 scored samples (2 unique x 4 epochs)` and `0` prompt/CoT fields.

---

## Phase 1: External Item-Audit Overlays and Zero-Spend Retained Corpus Reanalysis (`SV-R1`)

**Objective:** Land non-mutating external item-quality overlays (`ADR-SV-03`) and turn the already-paid `dev-box-cpu` 8+ model `ap1_tier1` corpus into reconciled, score-validity-compliant evidence at `$0` API spend.
**Exit gate:** `item_audit.py` and `config/audits/` pass unit, non-mutation, and wheel-bundle checks; `report`/`compare`/`proof explain` render separate item-quality sensitivity sections; reconciled `ap1_tier1` multi-model findings are recorded under `docs/context/`.

- [ ] `SV-R1.1` Add `item_audit.py`, tiered `config/audits/` manifests, and wheel packaging (`USER_DECISION A1`)
  - Files: `src/bencheval/item_audit.py` (new), `config/audits/hle-verified-v1.yaml` (new), `config/audits/cybermetric-500-structural-v1.yaml` (new), `pyproject.toml`, `scripts/export-config-bundle.sh`, `tests/specs/test_item_audit_contracts.py` (new).
  - Scope: Implement frozen `ItemAuditManifest` (`item_audit_v1`) with `AuditEvidenceTier` (`peer_reviewed_revision`, `deterministic_structural`, `external_unverified`) enforcing `benchmark_id` and `source_dataset_sha256` match against catalog pins; bundle `config/audits` in `pyproject.toml` `[tool.hatch.build.targets.wheel.force-include]` and `scripts/export-config-bundle.sh`. Ship **only** `hle-verified-v1.yaml` (`arXiv:2602.13964` v4, `peer_reviewed_revision`) and `cybermetric-500-structural-v1.yaml` (`deterministic_structural`, 7 self-referential items + `cybermetric-33f7c21cab97aaa0`); exclude `GPQA-Diamond-Clean` from `config/audits/` and support local cross-checks via `--audit-file <path.yaml>` forced/validated as `external_unverified`. Do not modify any scoring adapter or `EvidenceRecord` schema.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: Contract tests pass for valid matching, `evidence_tier` enforcement, hash-mismatch fail-closed refusal, non-mutation of `EvidenceRecord`/`NativeScoreSummary`/`private_proof_v1`, and wheel/bundle lookup via `BENCHEVAL_HOME`.

- [ ] `SV-R1.2` Wire `--audit` and `--audit-file` overlays into `report`, `compare`, `proof explain`, and Console
  - Files: `src/bencheval/score_summary.py`, `src/bencheval/report.py`, `src/bencheval/proof_bundle.py`, `src/bencheval/cli.py`, `src/bencheval/application/dto.py`, `src/bencheval/application/operations.py`, `src/bencheval/ui/pages.py`, `tests/test_report.py`, `tests/test_operator_console.py`.
  - Scope: Add optional `--audit <bundled_audit_id>` and CLI `--audit-file <path.yaml>` (restricting Console selectors to bundled `config/audits/` manifests) rendering `## External Item-Quality Sensitivity` (`clean` / `revised` / `defective` / `uncertain` item counts and stratum accuracies) strictly below native score summaries. Display an explicit unverified-source warning banner for `external_unverified` files and block them from populating VAW Layer 3 (`USER_DECISION A1`). Preserve `Q-02` non-mutation invariant.
  - Dependencies: `SV-R1.1`, `SV-Close.3`.
  - Acceptance evidence: `bencheval report`, `bencheval compare`, `bencheval proof explain --audit` / `--audit-file`, and Console Run Detail / Proofs render native scores identically with or without overlays, fail closed on unknown or mismatched audit IDs/hashes, and stamp unverified banners on `--audit-file` outputs.

- [ ] `SV-R1.3` Zero-spend offline reanalysis of retained `dev-box-cpu` `ap1_tier1` corpus
  - Files: `docs/context/anti-pollution-evaluation-results-20261207.md` (or companion `docs/context/ap1-tier1-reanalysis-202612.md`), local gitignored `.archify/` EN/ZH explainers (`< 500 KB` each).
  - Scope: Reanalyze retained `~/BenchEval-ap1/results/ap1_tier1/` outputs on `dev-box-cpu` (8+ models across HLE-50 `8k` vs `65k` + dual-judge `gpt-6.1-sol`/`gpt-6.2-astra`, GPQA-198, CyberMetric-500, BFCL 3 tracks, and `deepseek-v4.1-flash` vs `1214`) through `SV0`–`SV2` + bundled `hle-verified-v1` and `cybermetric-500-structural-v1` overlays at `$0` API spend. Report `GPQA-Diamond-Clean` strictly as an explicitly labeled `external_unverified` cross-check arm alongside Epoch AI's manual audit context (~2–3 invalid items), and stamp historical runs lacking `finish_reason` as `truncation_observability="unmeasured"` alongside separate proxy cap/empty counts (`USER_DECISION A1 + B1`).
  - Dependencies: `SV-R1.2`.
  - Acceptance evidence: Reproducible offline recount script produces reconciled tables matching retained JSONL/proof hashes with `$0` model spend; refreshed EN/ZH `.archify/` HTML files verify `< 500 KB`.

---

## Phase 2: Variance Attribution Waterfall and ATIF Trajectory Forensics (`VAW`)

**Objective:** Deliver the four-layer Variance Attribution Waterfall (`ADR-SV-08`) with monotone-attrition sub-bounds and Harbor ATIF trajectory forensics so operators can pinpoint why scores moved before switching models.
**Exit gate:** Exact additive waterfall identity holds within `1e-12` across unit and Hypothesis tests; monotone-attrition bounds nest strictly inside Horowitz-Manski bounds; ATIF + deterministic scanners replay cleanly over the `86` retained Terminal-Bench trials on `dev-box-cpu`.

- [ ] `VAW.1` Implement monotone-attrition sub-bounds in `stats.py`
  - Files: `src/bencheval/stats.py`, `tests/test_stats.py`.
  - Scope: Add `monotone_attrition_rate_bounds()` and `monotone_attrition_diff_bounds()` per [architecture.md §4](architecture.md#monotone-attrition-sub-bounds-proposed-phase-2--vaw1), partitioning endogenous timeout/cap `FailureLabel`s (`m_hard`, upper-clamped by `p_hat_elig`) from exogenous infra/absent dropouts (`m_exo`, `[0, 1]`). Keep worst-case Horowitz-Manski bounds primary and unchanged.
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: Hypothesis property tests prove `hm_lo == mono_lo <= mono_hi <= hm_hi`, `m_hard == 0` reproduces Horowitz-Manski identically, and `m_hard + m_exo == 0` collapses both intervals to point estimates.

- [ ] `VAW.2` Implement native `finish_reason` capture and 4-layer Variance Attribution Waterfall (`USER_DECISION A1 + B1`)
  - Files: `src/bencheval/cybermetric_adapter.py`, `src/bencheval/score_summary.py`, `src/bencheval/report.py`, `src/bencheval/evidence_compare.py`, `src/bencheval/model_compare.py`, `src/bencheval/runtime_compare.py`, `src/bencheval/product_compare.py`, `src/bencheval/application/dto.py`, `src/bencheval/application/operations.py`, `src/bencheval/ui/pages.py`, `tests/specs/test_cybermetric_contracts.py`, `tests/specs/test_score_validity_contracts.py`.
  - Scope: Capture passive `choices[0].finish_reason` directly in `cybermetric_adapter.py` (preserving `ChatRequest`, `EVALUATOR_SHA256`, and `cybermetric_harness_version()`); add `classify_protocol_cliff()`, `SingleRunErrorWaterfall`, and `PairedVarianceWaterfall` per [architecture.md §4](architecture.md#four-layer-variance-attribution-waterfall-proposed-phase-2--vaw2). Require explicit captured stop reasons (`finish_reason == "length"`, Inspect `stop_reason in {"max_tokens", "model_length"}`, or `runtime_output_cap_reached`) for Layer-2 `truncated_at_cap` (never inferring from `completion_tokens >= cap` and never wrapping pinned CAIS HLE in an HTTP proxy); emit `truncation_observability` (`captured` / `partial` / `unmeasured`, setting `truncated_at_cap_count=None` when `unmeasured`); block `external_unverified` manifests from Layer 3 (`A1`); render the 4-layer waterfall in Markdown/JSON reports, comparison artifacts, and Console Compare without weakening native scores or `ADR-SV-02` unit refusals.
  - Dependencies: `SV-R1.2`, `VAW.1`.
  - Acceptance evidence: `Q-01` verified across synthetic, Hypothesis, and retained `ap1_tier1` HLE/GPQA/CyberMetric fixtures: `abs((L2 + L3 + L4) - shared_delta) <= 1e-12` over measured partitions, single-run buckets sum exactly to `non_pass_total`, `unmeasured` runs emit `truncated_at_cap_count=None`, `external_unverified` audits yield `audit_bound=False` in Layer 3, `cybermetric_harness_version()` stays unchanged, and exact replay invariance holds.

- [ ] `VAW.3` Add Harbor ATIF trajectory parsing and deterministic forensics scanners in `retrieval_audit.py`
  - Files: `src/bencheval/retrieval_audit.py`, `src/bencheval/terminal_bench_harbor.py`, `tests/specs/test_retrieval_audit_contracts.py`.
  - Scope: Parse Harbor ATIF JSON (`steps[]` reasoning, tool calls, observations) alongside Codex/Claude JSONL logs; add deterministic `external_retrieval` (Search-Time Contamination URLs), `git_local_history` (`git log --all`/`-S`/`-G`), `interactive_stall` (`advisory`), and separate `verifier_env_anomaly` (`advisory`, scanned from `verifier/` logs without affecting agent `observation_status`, `retrieval_audit` verdict, or official `primary_pass`).
  - Dependencies: `SV-Close.1`.
  - Acceptance evidence: Unit/contract tests cover ATIF, STC URLs, pager stalls, verifier `HTTP 504`, and empty/synthetic-error non-upgrade (`Q-03`); offline `$0` replay over the `86` retained Terminal-Bench trials on `dev-box-cpu` produces `0` false `clean` negatives.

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
- [ ] **Zero-spend offline gate:** Prove every `SV-R1` and `VAW` change offline at `$0` spend before authorizing any paid run.
