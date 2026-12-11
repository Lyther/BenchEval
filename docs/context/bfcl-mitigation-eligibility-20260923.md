# BFCL eligibility extensions — 2026-09-23

Status: **model-free feasibility comparison complete; four-category research population selected; semantic admission and protocol freeze remain open**. After the [strict census](bfcl-mitigation-census-20260923.md) exposed the coverage limit, the user selected broader eligibility research while preserving intended precision. The exact-item exposure target and exclusion-only scorer policy remain in force. The [compact receipt](bfcl-mitigation-eligibility-20260923.json) binds the full comparison; no model inference, variant design or training occurred.

## Compared rules

All profiles require every required target argument to pass their rule, source/answer structural consistency, absence from the existing 25-ID ledger, and a potential mutable required numeric slot. An empty or boolean-only task cannot supply numeric re-instantiation merely by passing the type rule.

1. **Strict scalar:** numeric scalars or explicit schema enums, as in the preceding census.
2. **Numeric containers and finite arguments:** strict scalar plus booleans and one-level arrays/tuples whose declared element types are numeric, boolean or explicit schema enums. Untyped, nested and dictionary containers remain outside this screen. A potential numeric slot requires a single accepted numeric scalar or a single nonempty flat numeric container at a required argument. Container length, order, numeric type and coupled constraints still need finite-domain review; passing this screen does not authorize arbitrary element replacement.
3. **Explicit finite prose:** the second rule plus six exact, retained source-description vocabulary proposals. Examples, `etc.`, a default, or enumeration in the answer file alone are insufficient. These are source-bound review proposals, not inserted schema enums or repaired answer sets. This narrow list is not a claim that every finite prose contract was discovered.

The source scope is also compared. The original two categories contain 400 items. Adding `simple_python` (400) and `parallel` (200) gives 1,000. Their four additional question/answer hashes match the existing [benchmark identity pins](../../config/benchmarks.yaml); all nine data/answer/scorer pins were verified against installed bytes. The new categories have different task structure and unreviewed prior exploration history, so their counts are coverage upper bounds, not an admitted fresh population.

## Results

| Source scope and required-field rule | Candidate items with a potential numeric slot | Provisional shared-target groups |
|---|---:|---:|
| Original two categories, strict scalar | 68 | 53 |
| Original two, numeric containers and finite arguments | 82 | 62 |
| Original two, also the finite-prose proposals | 83 | 63 |
| All four categories, strict scalar | 250 | 140 |
| All four, numeric containers and finite arguments | 288 | 162 |
| All four, also the finite-prose proposals | 289 | 163 |

Groups use the same conservative shared-target rule as the census, now over all 1,000 source items. They are not proven independent scientific families. No eligible component contains one of the 25 quarantined IDs under this signature rule; renamed semantic siblings may still be present.

Under the numeric-container profile, counts by category are `multiple` 52, `parallel_multiple` 30, `simple_python` 120 and `parallel` 86. The original-scope preliminary type screen added 15 items, but `multiple_69` has only boolean required inputs and no numeric slot, leaving 14 additions. The prose profile additionally screens in `parallel_multiple_108`, also without a numeric slot; its only additional numeric candidate is `parallel_multiple_3`.

Optional lexical risks persist. Fifty of the 288 numeric-container candidates have scored, non-enumerated optional strings. If those items are provisionally withheld, 238 candidates occupy 136 provisional groups. Among groups containing none of the original-scope eligible items, 82 contain at least one candidate without a scored optional string. These counts can shrink after semantic and history review. Optional strings are review flags, not automatically defects; required-only rules never replace the full task/default/answer audit.

The complete ledger retains rejected fields and structural issues for all 1,000 items. The two schema/answer inconsistencies remain `parallel_multiple_12` and `parallel_multiple_26`; the former is already quarantined. No source or score repair is made.

## Selected research population and remaining qualification

Prioritize the four-category numeric-container profile for independent audit. It expands candidate capacity materially without depending on individual prose exceptions; the tested prose extension adds only one numeric candidate. Keep those prose proposals as research observations until a specific need justifies them.

Using the added categories only for transfer would leave primary calibration at 82 candidate items in 62 provisional groups before a separate development reserve and other exclusions. That cannot support the illustrative 67-family, 50%-discordance canonical-gap calculation under this grouping. The user selected all four categories for calibration and transfer, with category strata predeclared and results reported separately. It preserves the exact-item exposure intervention within each family, but broadens the capability population; the accepted category strata preserve that distinction rather than treating the categories as interchangeable. `multiple`/`parallel_multiple` retain the distractor-selection setting, while `simple_python`/`parallel` emphasize argument construction and call multiplicity.

The 162 provisional groups are not a power result. For scale, an illustrative 20-group development reserve, 67-family canonical comparison and 59-family transfer check would consume 146 independent groups, before semantic exclusions and before qualifying the full reduction estimand or seed dependence. The 20-group reserve and these margins/counts are not frozen. With all optional-string candidates withheld, even the provisional group count is 136; valid optional/default contracts, revised allocations or a further source search may matter. Do not silently weaken the intended precision to fit the available rows.

The next packet must reconcile prior exploration history across all four categories, review semantic siblings across category/name boundaries, audit tasks and finite domains independently, and retain exclusions over the complete denominator. Existing repository slices already name items from the added categories; a selection file is not proof of execution, but the additional 600 items cannot simply be labeled untouched. Bind a reviewed family map, category allocation and development/confirmation split before base-model screening. A headroom screen must then demonstrate that the matched control retains room for a measurable exposure advantage; this source census supplies no such evidence.

The concept, architecture and planned mitigation contract now name all four categories and the eight-file question/answer allowlist. This design change does not widen the implemented adapter or the existing tool-order identity. Independent audit, explicit source/scorer identity coverage, discriminating specification and native lifecycle proof still precede implementation acceptance or execution. The intake schema refers to source/population/analysis artifacts, so no schema shape change is required by this population decision. BM0.2 and BM1.1 remain open.

## Retention and verification

Execution: `/home/lizhao.1337/BenchEval-r5/.venv/bin/python /home/lizhao.1337/bencheval-bm02-extension-20260923.py /home/lizhao.1337/bencheval-bm02-extension-20260923` on `dev-box-cpu`, exit 0.

Private archive: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-extension-20260923/retained-extension-packet.tar.gz`, SHA-256 `27d6b1c5b548e1dd3be4fec52afaa6104a8cc6d39916547adb6042a352dc6947`. Its nine members retain the exact script, rules, nine pins, provenance, all source/answer rows, the full selection ledger, grouping, receipt and inventory. The compact receipt preserves the original source fields, with an appended independent-recount block; the archived packet is unchanged. The earlier preliminary type/description profile remains on the same host and its digest is linked from provenance; the complete extension script supplies the reproducible comparison.

Only pinned source data and real retained files are read. This is not an independent semantic review or evidence of native generation/evaluation, exposure resistance, fidelity or E2E readiness.
