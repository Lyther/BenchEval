# BFCL mitigation allocation preflight — 2026-09-23

Status: **model-free capacity and review-order packet complete; semantic admission, history clearance, quotas and partition remain open**. This follows the [four-category eligibility comparison](bfcl-mitigation-eligibility-20260923.md). The [compact receipt](bfcl-mitigation-allocation-20260923.json) binds the retained computation, matching witnesses and source-only review queue. No model calls, numeric variants, training examples, source edits or scorer changes occurred.

**Continuation, 2026-09-24:** the [development preflight](bfcl-mitigation-development-preflight-20260924.md) accepts unequal category counts, supplies a finite history ledger and prepares the bounded source-audit batch. The original receipt and queue remain unchanged; the pending decisions/statuses below describe this 2026-09-23 snapshot. No final inferential weights or model protocol were frozen by it.

## Cross-check disposition

Accept same-item E/C training: E receives canonical O, C receives a new value instance of that identical parent category/source ID, and T is withheld from both. Shared-target and semantic-family groups constrain partition and dependence; they do not permit replacing C's item with a sibling.

Accept strict-scalar-first review and the distinction between not reviewed and excluded. Tighten the bound: fix source-only order/tie-breaks, admission targets, reserve and maximum review count before the relevant audit stage. An initial development audit is not the final confirmation allocation. Development headroom alone does not determine sample size; discordance, effect/fidelity margins, category weights, exclusions and training-seed dependence also matter.

Accept ordinary immutable-model evaluation as non-disqualifying by itself, provided its item-level outputs did not guide mitigation development or adaptive selection. Unknown history is unresolved. The existing 25-ID ledger is a known minimum quarantine, with siblings, not an exhaustive clearance of the other 975 items. Fixed-rule source-only eligibility and semantic/domain review is distinct from adaptive transformation prototyping. The [research record](bfcl-mitigation-research.md) owns the full rule.

Correct the history example: the retained X3 tool-order lock selects 100 `multiple` and 100 `parallel_multiple` items for both arms from a 400-item candidate population. The later 400-item X6.4 repeat is still recorded as unrun. The lock SHA-256 is `2949d3dbceacbb8a5be6210ccf71c5ab82a2c80587beb2fe50a232b0f3ec7488`; selected-ID equality and counts were rechecked without using model outcomes for this allocation work. Existing selection files for other studies do not alone establish their execution or subsequent development use.

## Category capacity

The unchanged extension archive recounts to 1,000 source rows in 547 total signature components. Category counts below are **marginal group capacities**, not additive independent-family counts: one component may contain candidates in several categories. Actual semantic-family review may merge components or exclude their members.

| Source screen | Candidate items | Distinct provisional groups | `simple_python` groups | `multiple` groups | `parallel` groups | `parallel_multiple` groups |
|---|---:|---:|---:|---:|---:|---:|
| Strict scalar, all screened candidates | 250 | 140 | 85 | 34 | 66 | 23 |
| Strict scalar, scored optional strings withheld | 201 | 115 | 69 | 29 | 49 | 20 |
| Numeric containers, all screened candidates | 288 | 162 | 96 | 38 | 72 | 30 |
| Numeric containers, scored optional strings withheld | 238 | 136 | 80 | 33 | 56 | 26 |

The optional-string cases remain review flags, not proven defects. Their provisional withholding is retained for the initial queue; resolving a full source contract could recover capacity, but no case is admitted on that basis here. No screened component touches the 25 known quarantined IDs under the exact signature rule. That is not a semantic-sibling or history clearance.

The computation assigns each provisional group to at most one category slot. It retains an explicit matching witness and separately checks all 15 nonempty category subsets for capacity shortfalls. This checks source capacity without summing shared groups repeatedly. The following layouts are illustrative planning totals, not selected sample sizes or analysis weights:

| Layout, category order as above | Counts | Strict / all | Strict / optional strings withheld | Containers / all | Containers / optional strings withheld |
|---|---|---:|---:|---:|---:|
| Balanced, total 110 | 28 / 28 / 27 / 27 | 106/110 | 101/110 | 110/110 | 109/110 |
| Source-count proportional, total 110 | 44 / 22 / 22 / 22 | 110/110 | 108/110 | 110/110 | 110/110 |
| Balanced, total 146 | 37 / 37 / 36 / 36 | 126/146 | 115/146 | 135/146 | 127/146 |
| Source-count proportional, total 146 | 58 / 30 / 29 / 29 | 140/146 | 115/146 | 146/146 | 136/146 |

Entries are matched/requested distinct groups. The source-count proportions are 40/20/20/20 because these four source files contain 400/200/200/200 rows; they are not BFCL leaderboard weights or a chosen capability estimand. A full match proves only combinatorial capacity under this provisional grouping. It does not allocate development, exposed training and untouched transfer roles, preserve reserve after semantic exclusions, or qualify statistical power. Equal counts also do not guarantee equal precision. The user is asked whether category sample sizes may differ while preserving the chosen effect/fidelity margins and separate category reporting; this packet leaves that policy and any pooled weights unresolved.

## Retained review queue and next executable step

`review-queue.jsonl` contains 136 unique provisional groups covering 238 candidate items with scored optional strings withheld. Each row binds all signature-group siblings, eligible members and category/tier ranks. Every row remains `not_reviewed`, history `unresolved` and partition `unassigned`.

Within each category, strict candidates precede container-extension-only candidates. Within each tier the order is the ascending SHA-256 of the fixed namespace `bfcl-bm02-source-review-20260923-v1`, a newline and canonical JSON of the sorted full-group member IDs; the full group digest breaks ties. Member IDs sort lexically. There is no model-result input or seed reroll. A category rank is an available assignment edge, not a separate family or a pool assignment. Do not independently take the first N entries of each category and double-assign a shared group.

Before semantic review starts, the next packet must:

1. Declare the initial review target, reserve and maximum review count by category. Resolve shared-group assignment against the fixed ranks, retaining any infeasible quota or unfilled slot. The earlier 20-group development reserve remains an illustration, not an adopted batch size.
2. Reconcile prior use and semantic siblings across categories and renamed tools under the recorded history rule. Retain exclusion/unresolved decisions and the full considered denominator; reconcile any merge before model screening. Unvisited candidates remain not reviewed.
3. Independently audit source questions, schemas, descriptions, accepted alternatives/defaults and bounded re-instantiation domains using the pinned native parser/checker. Use exclusion for unresolved contracts; no answer or scorer repair. Stop at the declared admission target plus reserve or review bound.
4. Bind a reviewed family map and development/confirmation split before any base-model screening, including whether screening stratifies both pools. Then use only declared development families to investigate control headroom and the item-specific exposure signature. Freeze decision-bearing sample/seed/transfer sizes and the small dose comparison before the corresponding run.

This ordering permits source qualification without falsely labeling every source-only audit as adaptive mitigation development. A family used for exploratory training or item-specific method tuning becomes development-only, with its siblings. The exact-item target, unchanged native scorer and intended precision remain binding.

## Reproduction and evidence boundary

Private archive: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-allocation-20260923/retained-allocation-packet.tar.gz`, SHA-256 `ffdb4320bfc14b44b429b22aa0f716768b09d25910e68890f101522337e5fac2`.

Its eight members are `allocation.py`, `rule.json`, `input-bindings.json`, `capacity.json`, `history-selection.json`, `review-queue.jsonl`, `receipt.json` and `inventory.json`. Input bindings retain the extension archive digest, all source inventory digests and nine installed question/answer/scorer pins. The source data and complete ledger remain in the unchanged linked extension archive. The compact receipt is copied exactly from this packet.

On `dev-box-cpu`, run the retained `allocation.py` with `/home/lizhao.1337/BenchEval-r5/.venv/bin/python` and a new, nonexistent output directory. Existing output directories are refused. Deterministic member bytes can be compared with the retained inventory; archive timestamps and destination paths are packaging metadata. This is an author-side, real-source diagnostic. It does not supply independent semantic review, verified exposure advantage, a frozen BM1.1 protocol, native CLI lifecycle proof or E2E readiness.
