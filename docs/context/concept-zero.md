# BenchEval Concept Zero

Status: ACCEPTED
Last updated: 2026-12-19

## Executive Decision

BenchEval answers one operational question: given one or two benchmark results, should an operator switch models, fix an execution budget or parser, discount defective benchmark items, or gather better evidence? The selected concept is a single local Python CLI with an optional loopback (`127.0.0.1`) NiceGUI console that runs admitted benchmarks through their official upstream runners (`harbor`, `inspect_evals`, CAIS `hle`, `bfcl-eval`, plus explicitly labeled `cybermetric-evaluator-v1`), preserves portable content-addressed `private_proof_v1` bundles, applies non-mutating external item-quality overlays (`SV-R1`), and decomposes observed score movement through a four-layer **Variance Attribution Waterfall** before attributing deltas to model capability. BenchEval deliberately excludes hosted or multi-user services, BenchEval-owned Docker or egress proxy planes, custom scorer forks or "decontaminated" replacement scores, third-party `EvalSpec` / `Every Eval Ever` metadata exporters (`USER_DECISION`), and self-hosted GPU anchor calibration gates (`USER_DECISION`).

## Problem and Evidence

| ID | Claim | Source | Confidence | Impact |
| --- | --- | --- | --- | --- |
| `E-01` | `FACT`: Identical `(model, benchmark)` pairs diverge by more than 30 pp across 46,559 public evaluation records from 12 sources when prompt wrappers, extractors, or scoring modes differ. | Psychias et al. (`arXiv:2612.11906`, Dec 2026), introducing `EvalSpec` on `Every Eval Ever` (`arXiv:2606.14516`) | high | Keep official upstream artifacts as sole scoring authority; do not re-implement scorers. |
| `E-02` | `FACT`: Hard completion-token caps create steep artificial cliffs, and upstream CAIS HLE drops `finish_reason` plus `content is None` (`return None`). Retained `dev-box-cpu` HLE-50 runs moved DeepSeek from `3/50` (`6%`, `39/50` empty at `8,192` cap) to `21/46` (`42%` of 50, `4/50` dropped) at `65,536` cap (`+36.0 pp`, `p = 8e-6`, `50/50` dual-judge agreement); `gemini-4-carbon` at `65,536` had `10/50` empty strings with `0/50` reaching `65,536` tokens. | Retained `~/BenchEval-ap1/results/ap1_tier1/hle_65k/track4b_summary.json`; pinned CAIS `run_model_predictions.py` (`73ae974`) | high | Bind `max_completion_tokens` explicitly; require explicit captured stop reasons for Layer-2 `truncated_at_cap` and disclose CAIS HLE truncation as `unmeasured` alongside proxy counters (`USER_DECISION B1`). |
| `E-03` | `FACT`: Upstream harnesses exhibit silent scoring and environment failures: `bfcl evaluate` irrelevance awarded `100%` on `240/240` inference errors before generation reconciliation; one model hit `137/198` GPQA format-extraction misses; canonical Harbor `fix-git` hit `astral.sh` `HTTP 504` inside `tests/test.sh`. | BenchEval `M-AP1` and QA Rounds 1–10; `src/bencheval/bfcl_native_adapter.py` | high | Reconcile generation errors, count extraction misses explicitly, and surface verifier environment anomalies separately. |
| `E-04` | `FACT`: Frontier benchmarks contain answer-key defects with uneven audit provenance. `HLE-Verified` (v4, peer-reviewed track) audited all 2,500 HLE items: `668` (`26.7%`) gold unchanged, `1,143` (`45.7%`) repaired, `689` (`27.6%`) uncertain. On GPQA Diamond, Epoch AI's manual audit estimated 90–95% validity (~2–3 outright invalid items, no full 198-ID manifest), while single-author, non-peer-reviewed, model-adjudicated `GPQA-Diamond-Clean` flags `9/198` items. | `HLE-Verified` (`arXiv:2602.13964`, v4); Epoch AI (*"GPQA Diamond: What's left?"*); `GPQA-Diamond-Clean` (Zenodo `10.5281/zenodo.21613590`) | high | Bundle only `peer_reviewed_revision` (`hle-verified-v1`) and `deterministic_structural` (`cybermetric-500-structural-v1`) overlays in `config/audits/`; demote `GPQA-Diamond-Clean` to local `--audit-file` (`external_unverified`) cross-checks excluded from VAW Layer 3 (`USER_DECISION A1`). |
| `E-05` | `FACT`: Asymmetric timeout/infra attrition creates collider bias. Retained GPQA runs had `26`–`63` missing outcomes of `198`; conditioning on completed trials drops the hardest long-reasoning items. | Retained `ap1_tier1/gpqa/track2_summary.json`; Horowitz & Manski (2000) | high | Keep assumption-free Horowitz-Manski bounds primary and add monotone-attrition sub-bounds for timeout dropouts. |
| `E-06` | `FACT`: Replacing the true MCQA choice with NOTA changes the cognitive construct rather than measuring memorization. `M-AP1` `optperm-v1` stayed flat (`-0.77` to `+1.53 pp`) while `nota-v1` fell `-13.18` to `-17.97 pp` post-exclusion solely in `true_absent`, matching 28+ LLMs in external literature. | [anti-pollution-evaluation-results-20261207.md](anti-pollution-evaluation-results-20261207.md); `arXiv:2503.01550` (ACL 2025); `arXiv:2606.08239` | high | Report NOTA strictly by `true_present` vs `true_absent` strata as format/absence sensitivity, never as proof of memorization. |
| `E-07` | `FACT`: Cohort-coupled `nota-v1` assignment (`running_idx % 2` over selected cohort) flips `17/131` shared items when 1 excluded item is replaced and collapses `8` singleton runs from `4/4` to `8/0`. | Round 10 recount (`probes/retained_counts.py`, `probes/disjoint_arms.py`) | high | Keep `nota-v1` frozen, bind NOTA cohort identity to the ordered selection plus `cybermetric-variant-manifest.json`, and reject multi-run arm pooling (`R10-09`). |
| `E-08` | `FACT`: Uncalibrated prompt perturbations and RL post-training conceal or confound pre-training exposure; `M-AP1` recorded `0/228` BFCL tool-name echoes and `0/100` parameter echoes. | `CleanScore` (`arXiv:2609.22183`, Study 9); `arXiv:2510.02386`; [anti-pollution-evaluation-results-20261207.md](anti-pollution-evaluation-results-20261207.md) | high | Default to `contamination_label="public_possible"` and emit explicit `forbidden_claims`. |
| `E-09` | `FACT`: Live tool/web agents retrieve benchmark answers mid-run (Search-Time Contamination up to `+15 pp`) and inspect `git log --all`; `36/86` historical Terminal-Bench trials lacked usable agent logs. | `arXiv:2508.13180`; `arXiv:2606.05241`; `UTBoost` (`arXiv:2506.09289`); `retrieval_audit.py` | high | Capture effective access independently from `network_policy`, track observation coverage, and parse Harbor ATIF trajectories deterministically. |

## Users and Stakeholders

| Actor | Need | Constraints | Success signal |
| --- | --- | --- | --- |
| Model and platform operator | Decide whether to adopt a model, upgrade a runtime, or fix serving/budget configs using reproducible local evidence. | Private credentials and routes (`bytellm`), finite API budgets, zero tolerance for silent unit or binding drift. | Controlled report or comparison separates attrition, budget cliffs, and key defects from residual capability delta in one offline command. |
| Evaluation and reliability engineer | Reproduce, audit, and explain retained runs offline without the original host or source checkout. | Heterogeneous external harnesses (`harbor`, `inspect_evals`, CAIS, `bfcl-eval`); immutable historical evidence. | `private_proof_v1` verifies and explains HLE and GPQA native scores offline; `SV-R1` overlays run at `$0` spend without altering native proofs. |
| Excluded audiences | Multi-user hosted leaderboards, automated SaaS eval queues, or dual-use exploit execution. | Outside BenchEval's single-process local security boundary and v1 scope. | Explicitly excluded via non-goals and catalog admission gates (`executable: false`). |

## Goals, Non-Goals, and Constraints

| ID | Type | Statement | Evidence |
| --- | --- | --- | --- |
| `G-01` | goal | Run admitted benchmarks through official upstream generation and scoring paths, keeping official artifacts sole authority (`cybermetric-evaluator-v1` explicitly labeled `bencheval`). | `E-01`, `E-03` |
| `G-02` | goal | Onboard models, providers, and Harbor profiles via typed YAML without per-model source patches. | `VERIFIED_EXISTING` (`CF1`–`CF3`) |
| `G-03` | goal | Enforce axis-controlled comparisons over shared eligible per-instance units with frozen model, judge, and actor binding digests. | `E-01`, `E-05` |
| `G-04` | goal | `PROPOSAL` / `USER_DECISION B1`: Decompose single-run errors and paired deltas via a four-layer Variance Attribution Waterfall (attrition bounds, measured protocol truncation/format cliffs with explicit `truncation_observability`, verified-tier key defects, clean shared residual). | `E-02`, `E-03`, `E-04`, `E-05` |
| `G-05` | goal | Export, verify, and explain portable `private_proof_v1` bundles offline for both HLE and GPQA without prompt or CoT leakage. | `E-01`, `E-02`, `E-04` |
| `G-06` | goal | `PROPOSAL` / `USER_DECISION A1`: Support manifest-bound exposure/counterfactual studies, non-mutating `SV-R1` tiered item-audit overlays (`config/audits/` bundled peer-reviewed/deterministic manifests plus `--audit-file` external cross-checks), and ATIF trajectory forensics. | `E-04`, `E-06`, `E-07`, `E-09` |
| `G-07` | goal | Keep CLI and optional loopback NiceGUI console backed by shared typed application operations. | `VERIFIED_EXISTING` (`C2`) |
| `N-01` | non-goal | Provider-enforced dollar shutoffs (wall-clock limits are enforced; dollar caps are planning estimates). | `VERIFIED_EXISTING` |
| `N-02` | non-goal | Hosted or multi-user service, remote bind, RBAC, database, durable queue, signing PKI, or proof deletion/TTL. | `VERIFIED_EXISTING` |
| `N-03` | non-goal | Clean-model contamination certification, intent attribution, or universal decontaminated replacement scores. | `E-06`, `E-08` |
| `N-04` | non-goal | Generic benchmark rewrite DSL, hand-authored verifier forks (such as closed PR #29 TB verifiers), or BenchEval-owned Docker/egress proxy planes. | `E-01`, `E-08` |
| `N-05` | non-goal | Dual-use exploit execution (`cybergym`, `exploitgym` stay catalog-only) or statistical rankings from smoke slices. | `VERIFIED_EXISTING` |
| `N-06` | non-goal | `USER_DECISION`: Third-party `EvalSpec` or `Every Eval Ever` metadata-exchange exporter layers. | Owner decision (`2026-12-18`) |
| `N-07` | non-goal | `USER_DECISION`: Pre-cutoff self-hosted GPU anchor model calibration gates. | Owner decision (`2026-12-18`) |
| `C-01` | constraint | Axis exclusivity: runtime XOR admitted agent; omit both for model-only benchmarks. | `VERIFIED_EXISTING` |
| `C-02` | constraint | Secrets stay in environment variables and `.env` only; never in YAML, `argv`, logs, or public exports. | `VERIFIED_EXISTING` |
| `C-03` | constraint | Finalized `private_proof_v1` directories are permanent local artifacts with no delete or overwrite command. | `VERIFIED_EXISTING` |
| `C-04` | constraint | Effective access (`access_control_source`, `egress_control`, `repository_history`) and `retrieval_audit` observation coverage are captured from concrete launches, never inferred from `network_policy`. | `E-09` |
| `C-05` | constraint | External item-quality audits (`SV-R1`) are strictly additive diagnostic overlays carrying an explicit `evidence_tier`; they never modify `primary_pass`, `native_score`, registration qualification, or proof digests, and `external_unverified` files never populate VAW Layer 3 (`USER_DECISION A1`). | `E-04` |
| `C-06` | constraint | Preserve historical evidence compatibility: schema additions are additive, `nota-v1` remains frozen with manifest-bound single-run arm identity (`R10-09`), and new overlay schemas carry distinct version IDs (`item_audit_v1`). | `E-07` |
| `C-07` | constraint | All runtime config trees (including `config/audits/`) ship inside the Python wheel via `pyproject.toml` `force-include` and `scripts/export-config-bundle.sh`. | `VERIFIED_EXISTING` |

## Unacceptable Outcomes

| Outcome | Guard |
| --- | --- |
| Local or stale file grants an official pass | Official artifact is sole authority; fail-closed schema, digest, and identity checks. |
| Scored bytes differ from exported proof bytes | Retain scored bytes under run-owned paths and bind digests before descriptor release. |
| Prelaunch failure or empty response looks like a scored zero | Separate failure stage, `score_status="unavailable"`, and explicit cap/empty counters. |
| Whole-slice or category aggregate enters per-instance comparison | Unit classifier refuses aggregate and category rows before pairing (`ADR-SV-02`). |
| Incomplete, substituted, or conflicting slice registers `passed` | CLI and Console share exact planned-population and plan-axis qualification (`SV0`); conflicting attempts suppress operational totals (`R10-04`). |
| Unconfirmed plan executes or cancelled subprocess survives | Single-resolution `OperatorOperations.start()` (`R10-01`) and signal-shielded subprocess-group teardown (`R10-02`). |
| Truncation cliff, extraction miss, or broken answer key reads as model regression | 4-layer Variance Attribution Waterfall isolates attrition bounds, protocol cliffs, and pinned `SV-R1` key-defect strata alongside native scores. |
| External item-quality audit mutates native score or proof verdict | `item_audit.py` overlays are read-only projections bound by `source_dataset_sha256` and rendered in separate disclosure sections. |
| Disjoint multi-run or multi-seed variant files pool silently | Variant summarizers enforce single `run_id`, single `benchmark_version`, and consistent intra-arm transformation seed (`R10-09`). |
| Diagnostic run registers `passed` or browser refresh duplicates charged run | `diagnostic` label blocks `passed`; single in-process `RunSession` never auto-retries mutations. |
| Secrets leak into `argv` or public bundles | Environment-only keys, mode-0600 temp files unlinked after launch, redaction and file denylists. |
| Score gap presented as proof of contamination or cheating | Exposure reports emit explicit `forbidden_claims` and bounded interpretation only. |

## Glossary

| Term | Meaning |
| --- | --- |
| **Tier 0 / Tier 1 / Tier 2** | Software gate (`make check-production-v1`) / at least one qualified live run / full benchmark-specific operational ledger ([production-readiness.md](production-readiness.md)). |
| **Official authority** | Upstream result artifact or judge that alone determines the native verdict. |
| **Native score** | The benchmark's own metric, unit (`judgments`, `scored_samples`, `cases`, `tasks`), denominator, and authority. |
| **Private proof (`private_proof_v1`)** | Content-addressed, offline-verifiable local directory binding plan, evidence, history, report, official results, and artifacts by `inventory.json` SHA-256. |
| **Variance attribution waterfall** | Exact 4-layer decomposition separating (1) attrition/identification bounds, (2) completion-cap truncation and format-extraction cliffs, (3) externally audited defective benchmark keys, and (4) residual clean-item performance. |
| **Monotone-attrition bound** | Sensitivity sub-bound nested inside worst-case Horowitz-Manski bounds where endogenous timeout/budget dropouts are bounded above by the arm's observed eligible pass rate while exogenous infra errors remain in `[0, 1]`. |
| **Item-audit overlay (`item_audit_v1`)** | Digest-pinned benchmark quality annotation carrying `evidence_tier` (`peer_reviewed_revision` such as `HLE-Verified`, `deterministic_structural` such as `cybermetric-500-structural-v1`, or `external_unverified` via `--audit-file` such as `GPQA-Diamond-Clean`), rendered strictly beside native scores without altering official verdicts. |
| **ATIF trajectory** | Harbor's structured Agent Trajectory Interchange Format (`steps[]` containing reasoning, tool calls, and environment observations) consumed by `retrieval_audit.py`. |
| **Observation coverage** | How many planned or executed units supplied usable material for a named measurement (such as trajectories for `retrieval_audit` or non-null generations for echo counts). |

## Quality Scenarios

| ID | Scenario (stimulus -> response) | Measure | Architecture gate |
| --- | --- | --- | --- |
| `Q-01` | Compare two per-instance runs with timeouts, captured cap truncations or unmeasured stop reasons, and a verified-tier `SV-R1` audit manifest -> emit 4-layer Variance Attribution Waterfall with explicit `truncation_observability`. | `protocol_cliff_delta + key_defect_delta + clean_residual_delta == shared_delta` within `1e-12`; monotone-attrition interval strictly nested in worst-case Horowitz-Manski interval; `unmeasured` truncation reports `truncated_at_cap_count=None`; `external_unverified` audits yield `audit_bound=False` in Layer 3. | Unit + Hypothesis tests in `tests/test_stats.py` and `tests/specs/test_score_validity_contracts.py` |
| `Q-02` | Attach or detach an `item_audit_v1` overlay in `report`, `compare`, or `proof explain` -> native scores and proofs stay untouched. | `0` byte changes to `EvidenceRecord`, `NativeScoreSummary`, and `inventory.json` SHA-256. | Non-mutation contract suite for `item_audit.py` |
| `Q-03` | Audit Harbor ATIF trajectories and verifier logs across historical trials -> detect Search-Time Contamination, git lookahead, pager stalls, and verifier `504`s without false negatives on empty logs. | `0` false `clean` negatives on empty/synthetic-error trials; `verifier_env_anomaly` never alters `primary_pass` or `retrieval_audit` verdict. | `tests/specs/test_retrieval_audit_contracts.py` + 86-trial `dev-box-cpu` offline replay |
| `Q-04` | Copy an HLE or GPQA `private_proof_v1` directory to an offline machine without source checkout -> run `bencheval proof explain`. | Verifies `inventory.json` once, rejects duplicate JSON keys, reconciles exact `(sample_id, epoch)` GPQA or HLE records, emits `0` prompt/CoT text. | `tests/specs/test_private_proof_v1_contracts.py` + `dev-box-cpu` retained proof replay |
| `Q-05` | Mutate slice YAML mid-start or send `SIGINT`/`SIGTERM` during spawn or timeout cleanup -> execute confirmed plan only; reap all descendants. | Dispatched/persisted plan matches confirmed fingerprint; `0` surviving child PGIDs or late writes. | `tests/regressions/test_round10_remediation.py` |
| `Q-06` | Query `plan_control_plane` repeatedly in a warm process, including across an in-place slice ID rename -> stay fast while rejecting stale IDs. | Warm `p50 < 15 ms`; renamed old slice ID fails closed and new slice ID resolves identically to cold planning. | `tests/test_config_cache.py` + `tests/regressions/test_round10_remediation.py` |

## Research Landscape and Adopt / Adapt / Build Decisions

| Capability | Candidate route | Evidence | Verdict |
| --- | --- | --- | --- |
| Containerized CLI agent execution | `Harbor` (`0.17.1`) + `ATIF` trajectories (`arXiv:2601.11868`) | Official Terminal-Bench runner, environment-state rewards, structured ATIF step logs | **Adopt** (`VERIFIED_EXISTING` runner; **Adapt** ATIF parser in `retrieval_audit.py`) |
| Model-only GPQA & diagnostic SWE runner | `Inspect AI` (`0.3.287`) + `inspect-evals` / `inspect-swe` | Official GPQA JSON logs (`id`, `epoch`, `scores`, `stop_reason`), Codex SWE wrapper | **Adopt** for GPQA/diagnostic SWE; **Reject** replacing CAIS HLE, BFCL, or Harbor authorities |
| Function-calling evaluation | `bfcl-eval` (`2026.3.23`) | Official AST/executable scorer; silent irrelevance-on-error flaw requires BenchEval reconciliation | **Adopt** with read-only run-owned staging (`bfcl_package.py`) and generation reconciliation |
| External item-quality audits | `HLE-Verified` (`arXiv:2602.13964`, v4), deterministic CyberMetric structural flags, `GPQA-Diamond-Clean` (Zenodo `10.5281/zenodo.21613590`), Epoch AI manual GPQA review | `HLE-Verified` is peer-reviewed track (2,500 items); CyberMetric flags are deterministic from pinned bytes; `GPQA-Diamond-Clean` is single-author, uncertified, and model-adjudicated; Epoch AI reports ~90–95% valid (~2–3 invalid, no full 198-ID manifest) | **Bundle** `hle-verified-v1` + `cybermetric-500-structural-v1` in `config/audits/`; **Demote** `GPQA-Diamond-Clean` to local `--audit-file` (`external_unverified`, excluded from VAW Layer 3) (`USER_DECISION A1`) |
| Cross-harness score forensics & waterfall | `lm-eval`, `HELM`, Psychias et al. `EvalSpec` (`arXiv:2612.11906`), `Every Eval Ever` (`arXiv:2606.14516`) | `lm-eval`/`HELM` re-implement scorers; Psychias et al. (`arXiv:2612.11906`) proved `>30 pp` disagreement across `46,559` records and built `EvalSpec` over `Every Eval Ever` (`arXiv:2606.14516`), but both remain self-reported metadata schemas without byte proofs or Horowitz-Manski bounds | **Build** Variance Attribution Waterfall & offline proofs; **Reject** `EvalSpec` exporter (`N-06`, `USER_DECISION`) |
| Perturbation difficulty calibration | Self-hosted pre-cutoff GPU model gate | Adds GPU serving dependency and weak transfer validity across model families | **Reject** (`N-07`, `USER_DECISION`); keep perturbation claims bounded to control-stratum disclosures |

## Candidate Concepts and Adversarial Review

- **Candidate A (Thin runner wrapper + metadata exporter):** Wrap runners and emit standard JSON metadata without native-unit enforcement, attrition bounds, or offline proof replay. *Rejected:* reproduces the `>30 pp` discrepancy and collider-bias failures (`E-01`, `E-02`, `E-05`).
- **Candidate B (Benchmark-rewriting decontamination engine, as explored in closed PR #29):** Author custom Terminal-Bench verifiers, custom GPQA prompts, and AST mutators to emit "anti-pollution" scores. *Rejected:* violates official authority (`E-01`), confounds construct shifts with memorization (`E-06`, `E-08`), and creates unsustainable verifier maintenance.
- **Candidate C (Selected: Native-authority forensics and variance-attribution control plane):** Keep official runners authoritative, lock byte-addressed proofs, separate attrition/protocol/key-defect variance via the 4-layer waterfall, and keep counterfactuals manifest-bound and diagnostic-labeled.

| Adversarial finding | Design revision |
| --- | --- |
| Additive waterfall percentages lie when truncation, missingness, and key defects overlap. | Separate Layer 1 (bounds over full population) from Layers 2–4, which form a strictly disjoint partition of `S_shared` (`S_proto`, `S_defect \ S_proto`, `S_clean`) summing identically to `shared_delta`. |
| Monotone-attrition bounds fail if applied blindly to exogenous HTTP 429/5xx failures. | Restrict monotone upper-bound clamping (`<= p_hat_elig`) strictly to endogenous timeout/cap `FailureLabel`s; keep exogenous infra/absent slots in `[0, 1]`, and always print assumption-free Horowitz-Manski bounds first. |
| Adding `config/audits/` breaks wheel-only installs if forgotten in packaging. | Bind `C-07`: add `config/audits` to `pyproject.toml` `force-include` and `scripts/export-config-bundle.sh` alongside `SV-R1.1`. |
| Verifier-phase `HTTP 504` scans could corrupt agent `retrieval_audit` observation status. | Keep `verifier_env_anomaly` strictly separate from agent `observation_status` and `retrieval_audit` verdict; never alter `primary_pass`. |
| Inferring truncation from `completion_tokens >= cap` fails on CAIS HLE (CAIS drops `content is None` into Layer-1 missingness and `gemini-4-carbon` returned `10/50` empty strings `< 65,536` tokens), while wrapping pinned CAIS scripts in an HTTP proxy cannot save null-content items without mutating wire payloads. | Lock `USER_DECISION B1`: capture `finish_reason` directly in `cybermetric_adapter.py` and Inspect `stop_reason` in GPQA `proof explain`, require explicit captured stop reasons for Layer-2 `truncated_at_cap`, and stamp `truncation_observability="unmeasured"` on CAIS HLE and historical runs without stop reasons. |
| Shipping single-author, uncertified, model-adjudicated `GPQA-Diamond-Clean` alongside peer-reviewed `HLE-Verified` blurs audit authority. | Lock `USER_DECISION A1`: require `evidence_tier` on `ItemAuditManifest`; ship only `hle-verified-v1` and `cybermetric-500-structural-v1` in `config/audits/`; load `GPQA-Diamond-Clean` only via `--audit-file` as `external_unverified` and exclude it from VAW Layer 3. |

## Selected Concept HLD, First Production Slice, and Handoff

- **System boundary:** Single local Python 3.12 process (`bencheval` CLI + optional `127.0.0.1` NiceGUI console), operator-supplied runners/containers/credentials, durable YAML configs, append-only JSONL, and permanent `private_proof_v1` directories. Verdict boundary: Verdict owns investigation evidence and its revisions; BenchEval owns evaluation runs and scoring provenance against frozen cases and independently prepared answer keys.
- **First production slice (`USER_DECISION A1 + B1 + C1` locked):**
  1. `Phase 0 (SV-Close)`: push and open PR to merge `fix/round9-remediation @ c9206d8` (`USER_DECISION C1`), update `hle-smoke.yaml` judge to `gpt-5.3-chat` and capture one post-`SV2.1` HLE proof (`< $0.20`), and lock offline GPQA `proof explain` (`$0`).
  2. `Phase 1 (SV-R1)`: ship `item_audit.py` + bundled `config/audits/{hle-verified-v1,cybermetric-500-structural-v1}.yaml` + `--audit-file` (`external_unverified`) (`USER_DECISION A1`) and run `$0` offline reanalysis of the already-paid `dev-box-cpu` `~/BenchEval-ap1/results/ap1_tier1/` 8+ model corpus.
  3. `Phase 2 (VAW)`: ship monotone-attrition sub-bounds, direct `cybermetric_adapter.py` `finish_reason` capture + `truncation_observability`-gated 4-layer Variance Attribution Waterfall in `report`/`compare`/Console (`USER_DECISION B1`), and Harbor ATIF trajectory scanners in `retrieval_audit.py`.
- **Handoff to Architecture and Roadmap:** [docs/architecture.md](../architecture.md) specifies the exact schemas, formulas, module ownership (`78` existing + `1` proposed `item_audit.py`), and ADRs (`ADR-SV-02` through `ADR-SV-09`); [docs/roadmap.md](../roadmap.md) turns Phases 0–2 into checkable tasks with acceptance evidence.
