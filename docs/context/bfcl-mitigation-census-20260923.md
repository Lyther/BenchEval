# BFCL candidate census — 2026-09-23

Status: **model-free source census complete; semantic admission, family partition and calibration remain open**. This follows the [retrospective audit](bfcl-mitigation-audit-20260923.md) and the prospective rules in the [research record](bfcl-mitigation-research.md). The [compact receipt](bfcl-mitigation-census-20260923.json) binds the complete private selection ledger, rules, source rows and script. This is not a model difficulty screen or a qualified population packet.

## Denominator and eligibility

The denominator is all 400 pinned `multiple` and `parallel_multiple` source items, 200 per category, from `bfcl-eval==2026.3.23` / `gorilla@6ea57973`. All four data/answer hashes and the scorer hash match the preceding audit. No model, training log, model score, provider, GPU or hypothetical tool service was called.

The literal required-argument rule is applied to every expected target call: each required field must be scalar numeric (`integer`, `float`, `number`) or have a nonempty explicit schema `enum`. A boolean, numeric array or finite vocabulary described only in prose does not satisfy this literal rule. Distractor-only schemas do not determine correct-call argument eligibility. Numeric slot candidates additionally require one actual numeric accepted value at a required, non-enum field; question bindings and valid variant domains are not established by finding such a field.

| Primary disposition | Source items |
|---|---:|
| Quarantined by the existing exploration ledger | 25 |
| Excluded by the required-argument rule | 306 |
| Additional source schema/answer inconsistency | 1 |
| Candidates awaiting semantic audit | 68 |
| Complete denominator | 400 |

The structural exclusion is `parallel_multiple_26`: the answer for `bank.calculate_balance` includes `type`, absent from that function's parameter schema. The census also rediscovers the already-quarantined `parallel_multiple_12` answer/schema mismatch for `permeability`. Neither source nor answer is repaired. Primary dispositions are mutually exclusive; all observed reasons remain in the private ledger.

The 68 candidates comprise 45 `multiple` and 23 `parallel_multiple` items. Every candidate has a potential required numeric slot. This does not establish semantic correctness, difficulty, scorer completeness, finite-domain fidelity or exact-item headroom.

## Optional arguments still require review

Eleven candidates have scored, non-enumerated optional strings: `multiple_97`, `multiple_98`, `multiple_106`, `multiple_107`, `multiple_108`, `multiple_116`, `multiple_121`, `multiple_195`, `parallel_multiple_85`, `parallel_multiple_131`, `parallel_multiple_163`. Required-only filtering therefore cannot replace an audit of all scored arguments, including defaults and omissions.

These are review flags, not eleven established defects. For example, `multiple_97` supplies a schema default of `meters`; `multiple_106` describes the default medium as `vacuum`; and `parallel_multiple_85` explicitly describes finite `euclidean`/`binary` and `standard`/`reduced` choices even though it does not encode them as JSON enums. Questions, descriptions and schemas are contract evidence alongside the possible-answer file. Their consistency and completeness require review; native membership in the answer file alone cannot establish semantic correctness. `parallel_multiple_131` instead explicitly requests feet while the schema has an open string unit field, illustrating why the optional-field audit matters.

If all eleven are provisionally withheld, 57 source items remain. Five of those have optional booleans, which are finite values and do not create the same lexical issue. Requiring every scored field to be scalar numeric or schema-enumerated would leave 52; that is a different, stricter rule, not an adopted exclusion. No optional-string family is admitted or rejected by this census alone.

## Items are not independent families

Two pairs have identical questions and expected target declarations, with different distractor tools: `multiple_108` / `multiple_195`, and `multiple_111` / `multiple_198`. Each pair must stay together for partitioning. Source IDs alone are insufficient family identities.

As a conservative grouping diagnostic, connect all 400 source items sharing any expected target declaration after recursively removing description text, while preserving function names, parameter types, required lists, defaults and enums. The 68 candidates occupy **53 connected components**; connections through excluded source items are retained. With the eleven optional-string items provisionally withheld, the remaining 57 occupy 46 of these components. The full groups and connecting source items are retained privately.

These components are proposed partition constraints, not 53 proven independent families. Shared tools can overgroup composed tasks, while renamed semantic siblings can escape the signature check. No candidate component contains one of the 25 quarantined IDs under this exact rule; that observation does not establish absence of semantic siblings. Semantic grouping review remains necessary before any split or model screen.

## Exploration history and statistical consequence

This is source-only eligibility work before model outcomes or pool assignment. The automatic census traversed all 400 items. Manual source readings covered the four optional-field examples above and the four members of the two duplicate pairs; no numeric variant, training example or answer repair was designed. Record this activity separately from the existing 25-item model/manual-development ledger and S2's earlier automatic name-transport sweep. No confirmation pool is declared untouched, frozen or admitted by this record. Prospective assignment must bind this history and keep all identified siblings together.

The earlier figures remain conditional planning examples, not selected margins: 31 families for one paired 25-point canonical advantage under 25% discordance, and 59 independent transfer families for a one-sided 95% upper bound below 5% if no regressions occur. Together they require at least 90 distinct training/transfer families even before a separate development reserve. The entire 68-item candidate pool cannot supply that example. More seeds or numeric siblings do not increase its independent-family count. Full advantage-reduction inference may need more than this canonical-gap illustration.

This census prompted a choice between broader eligibility research and a smaller conditional claim. The user selected broader research while preserving intended precision. The subsequent [eligibility comparison](bfcl-mitigation-eligibility-20260923.md) investigates numeric containers, explicitly finite argument contracts and additional pinned BFCL categories. This census remains the unchanged strict-rule baseline; it does not adopt a broader admission rule, smaller fidelity margin, pool split or GPU schedule. Independent semantic admission, post-training control headroom, exposure-specific learning signatures and a frozen feasible protocol remain gates.

## Retention and checks

Execution on `dev-box-cpu`: `/home/lizhao.1337/BenchEval-r5/.venv/bin/python /home/lizhao.1337/bencheval-bm02-census-20260923.py /home/lizhao.1337/bencheval-bm02-census-20260923-r2`, exit 0. The first attempt stopped on the known `parallel_multiple_12` mismatch because it asserted source consistency. Its script and failure are retained; the second version records per-item structural exclusions over the full denominator. It did not change benchmark data or silently drop the item. Destinations are exclusive.

Private archive: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-census-20260923-r2/retained-census-packet.tar.gz`, SHA-256 `070eaf7019547acf8dfdf1fbaf338ac266a7c49c528434aeba92b1a72fece262`. The seven-file archive retains `census.py`, `rule.json`, `source-items.jsonl`, `selection-ledger.jsonl`, `grouping.json`, `receipt.json` and `inventory.json`. Its archive hash, all six inventoried members, 400 unique ledger IDs and disposition recount were checked after creation. Raw task data remain outside the repository; the compact receipt preserves the original source fields, with an appended independent-recount block; the archived packet is unchanged.

These are checks against real installed source bytes and retained files. No constructed model responses or scorer verdicts are used in this census. It supplies no model, native generation/evaluation lifecycle, efficacy, fidelity or E2E acceptance evidence. BM0.2 remains open.
