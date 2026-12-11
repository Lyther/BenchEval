# BFCL mitigation development preflight — 2026-09-24

Status: **finite history review and bounded source-audit batch prepared; semantic admission, inferential freeze and GPU execution remain open**. This continues the [allocation preflight](bfcl-mitigation-allocation-20260923.md). The [receipt](bfcl-mitigation-development-preflight-20260924.json) binds the search inventories, record classifications, precision calculations and next source-audit batch. All work in this step is model-free.

## Decisions and peer cross-check

Accept unequal category counts. Put precision requirements on the pooled primary estimand; retain category-specific estimates and intervals without promising precision within every category. Fix the target population and inferential category weights before any model-outcome screening. Equal sample counts do not produce equal precision, and a category-specific claim requires its own justified sizing, not necessarily the identical sample size in every category.

The 40/20/20/20 proportions used here are a **planning reference** derived from the original four source-file sizes, in order `simple_python`, `multiple`, `parallel`, `parallel_multiple`. They guide the source-audit target and sensitivity examples below; they are not BFCL leaderboard weights or a frozen inferential estimand. No numerical effect/fidelity margin changes. A future weighted analysis must account for category, semantic-family and training-seed dependence; the earlier unweighted examples do not qualify that analysis.

Accept a finite evidence set for history clearance, with an explicit limited claim. Reject both treating an absent record as proof of never exposed and leaving every candidate permanently unresolved. The result is **no recorded development use within a bound search set**, subject to semantic sibling review and reopening when new evidence appears.

The 31/67/99-family figures reproduce for their original assumptions. They are canonical-advantage planning examples for one fixed E/C pair, not power results for the full weighted mitigation-reduction estimand. A development reserve cannot be promised to choose a confirmation size precisely. Its possible outcomes include a scoped feasibility result, an inconclusive result, or a scoped infeasibility stop. Further source-only coverage research remains possible; weakening the margin is not the required next step.

## Finite history audit

The retained set contains **353 file records**: 23 local repository files at commit `d0d090057a0c06786392511f47a9e27b51cb5bad`, 292 files on `dev-box-cpu`, and 38 on `dev-box-gpu`. Counts include copies. Each file is bound by path, byte count and SHA-256; host snapshots also record collection time, roots, search rule and read errors. No reads failed.

The local set covers tracked BFCL study configs and BFCL context documents, plus the roadmap, architecture and concept. On the dev boxes, the set covers project-named home directories: study declarations; retained evaluation/proof locks and evidence/run/protocol/assignment records; research-packet JSON, JSONL and scripts; and nested research run records. The current 2026-09-24 investigation is excluded from the prior-use search. Weights, package corpora/caches, credentials, raw provider transcripts, shell/chat histories, other roots and unrecorded human decisions are outside this finite set. These limits are part of the receipt, not implicit completeness claims.

The triage distinguishes 209 evaluation-selection/tooling records, 52 source-qualification/document-check records and 69 item-specific development records. The last group is confined to the already recorded calibration/family-matched work and its known exclusions. Its item IDs stay within the 25-ID quarantine. The bound repository exploration ledger supplies the manual-development history; declared source-only censuses, name-transport traversal and contract audits remain distinct from adaptive transformation tuning. Keyword checks on run/declaration records are a triage aid, not proof of the absence of unrecorded intent. Known study purposes, research receipts and the explicit search boundary determine the limited status.

For the 136 provisional queue groups, all signature-group members were checked, including siblings that are not eligible representatives. Every group has **no recorded development use in this set**. Sixty-four groups have a member appearing in retained BFCL evaluation/proof evidence; selected IDs in a config or lock are not automatically counted as execution. The scan reads 2,766 BFCL evidence/proof rows including copies, not 2,766 distinct model requests. The new `history-ledger.jsonl` is a derived audit record; it does not rewrite the old queue's original unresolved status.

History clearance remains separate from semantic admission. Missing required records, unreadable files or ambiguous record adaptivity stay unresolved. Recorded adaptive mitigation use quarantines the item and all identified siblings. A semantic merge with a quarantined family changes the disposition before screening. This audit does not establish base-model pretraining cleanliness, absence of unrecorded use, or an exhaustive semantic-family map.

## What the development reserve can establish

For the unweighted example, write total E/C discordance as `d` and canonical advantage as `delta = 0.25`. The two discordant probabilities are `(d + delta)/2` for E-only success and `(d - delta)/2` for C-only success. Thus the 31-family case at `d = 0.25` assumes zero C-only probability; it is a boundary case, not a default estimate. At `d = 0.50`, E-only/C-only probabilities are 0.375/0.125 and the minimum is 67 families. At `d = 0.75`, it is 99. These calculations enumerate exact conditional-binomial rejection probabilities with two-sided alpha 0.05 and target power 0.80. The paired-test basis and exact binomial implementation are documented by [NIST](https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/mcnemar.htm) and [SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html).

The following are hypothetical counts, not new model outcomes. They show sensitivity to pilot uncertainty even under the favorable unweighted independent-family assumptions:

| Development sample | Discordant | Exact 95% interval for discordance | One-sided 95% upper | Calibration N evaluated at that upper value | Total with development + 59 transfer |
|---|---:|---:|---:|---:|---:|
| 20 | 5 | 8.7–49.1% | 45.6% | 61 | 140 |
| 20 | 10 | 27.2–72.8% | 69.8% | 92 | 171 |
| 24 | 6 | 9.8–46.7% | 43.5% | 58 | 141 |
| 30 | 8 | 12.3–45.9% | 43.0% | 57 | 146 |
| 40 | 10 | 12.7–41.2% | 38.7% | 50 | 149 |

Using an upper bound in this table is a sensitivity calculation, not a qualified adaptive sizing procedure or a joint 80%-power guarantee. Larger reserves narrow uncertainty but also consume families otherwise available to confirmation. Multiple seed pairs on the same families do not create new independent family units. Do not multiply the pilot N by seed count or fit a point estimate and silently extend training until it works.

The transfer denominator also needs qualification under weighting. For one family-regression event, fixed stratum sample sizes `n_h` and category rates `p_h`, zero observed events have probability `product((1 - p_h) ** n_h)`. The diagnostic computes the maximum of this probability subject to pooled risk `sum(w_h * p_h) = r` and inverts it at 0.05. This calculation assumes independent families within fixed strata; it is not a simultaneous guarantee across multiple fidelity endpoints, checkpoints or seed pairs.

| Counts under 40/20/20/20 weights | Total | One-sided 95% upper pooled risk at zero events |
|---|---:|---:|
| 24 / 12 / 12 / 11 | 59 | 5.0063% |
| 23 / 12 / 12 / 12 | 59 | 4.9713% |
| 24 / 12 / 12 / 12 | 60 | 4.8703% |
| 30 / 10 / 10 / 9 | 59 | 5.9538% |

Therefore 59 is neither automatically valid nor automatically insufficient: allocation and the estimand matter. These are our retained mathematical sensitivity calculations, not an adopted fidelity test. No transfer sample size or endpoint multiplicity policy freezes here.

The eligibility recount confirms exactly one additional container-profile item with no mutable numeric slot and no scored optional string: `multiple_69`, in one additional signature group. It cannot supply the required changed-answer O/C/T relation as currently defined. A separately declared canonical-only transfer check could consider it after semantic audit; adding one group would not rescue the 146-group example. No such scope change is made here.

## Bounded source-audit batch

The next packet is concrete and does not wait for another quota approval:

| Category | Target admitted development groups | Maximum groups reviewed |
|---|---:|---:|
| `simple_python` | 8 | 12 |
| `multiple` | 4 | 6 |
| `parallel` | 4 | 5 |
| `parallel_multiple` | 4 | 5 |
| Total | 20 | 28 |

The extra eight slots are replacement review capacity, **not eight extra training families**. Additional admitted reserve is zero. Stop in each category at its admission target or review cap. Unvisited rows remain not reviewed; unresolved cases are withheld/excluded with reasons. An underfilled category stops this batch without an automatic extra search or model run.

`source-audit-batch.jsonl` binds 28 distinct provisional groups, representative question/schema/answer data, the full sibling-ID list, potential numeric paths, and blank review/disposition/domain/proof fields. All 28 representatives satisfy the strict scalar screen; none has been semantically admitted. Assignment uses the previous immutable category ranks and hash order, with one group assigned to at most one category. The retained minimum-cost rule prioritizes scalar groups before containers, then category rank and fixed hash order. Within an assigned category, representative selection is strict-first then lexical source ID. No model outcome or new random seed enters selection.

The reviewer must audit the complete source contract and finite re-instantiation domain: question binding, every scored field, defaults/omissions, units, alternatives and coupled constraints, followed by real pinned-parser/checker positive and discriminating negative cases. Unresolved contracts take the exclusion route; source answers and scorer stay unchanged. Use the identical parent source item for E/O, C and T. Audit semantic siblings against the remaining pool, including renamed tools, before any split or model screen. Merges consume one independent unit and require recorded reassignment; they do not justify exceeding the review cap.

This is a source-audit batch, not a development/confirmation partition or a frozen BM1.1 training protocol. After admission, at most 20 declared development families can investigate retained control headroom, exposure-specific answer likelihood, control damage and a bounded dose comparison under a separately frozen protocol. The aim is mechanism feasibility; the uncertainty table above limits what this reserve can say about confirmation sizing. Final inferential weights, population split, numerical margins, seed pairs, checkpoints, training/evaluation assignment and weighted analysis still precede model-outcome screening and decision-bearing execution as applicable.

## Retention and verification

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-development-20260924/retained-development-packet.tar.gz`, SHA-256 `eaed90d53f98bd44d8c4393684b32b54ca51e7f1c0d01781b12dd483a0f8f04a`.

Its 13 members retain the three history inventories, collection and assembly scripts, precision script/results, rule, record triage, group-history ledger, source-audit batch, receipt and inventory. The earlier source and allocation archives remain unchanged and digest-bound. Raw source rows and the per-file host inventory stay in the private packet; the repository receipt contains compact counts and artifact references. Initial inventory passes are retained on the hosts; the final r3 pass adds nested run records and excludes this investigation's own files. The r2 precision packet adds the alternative 59-family allocation rather than treating 60 as a universal requirement.

Reproduction uses the existing Python 3.12.12 environment on `dev-box-cpu`, with SciPy 1.17.1 and NumPy 1.26.4; no dependencies were installed. The retained scripts require exclusive output destinations. Exact conditional rejection decisions were checked against `scipy.stats.binomtest` for all discordant counts through 80; the proportional 60-family transfer case agrees with the binomial zero-event formula. These are mathematical and real-artifact checks, not substitute-backed evidence of a model or product path. Independent semantic review, scientific calibration qualification and the mitigation CLI E2E remain open.
