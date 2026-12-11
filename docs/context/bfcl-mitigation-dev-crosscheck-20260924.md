# BFCL development audit cross-check — 2026-09-24

Status: **mechanical evidence accepted; two admissions withheld; 17 remaining development items in 11 conservative partition components; bounded mechanism-pilot preparation selected by the user**. The original [audit report](bfcl-mitigation-dev-audit-20260924.md) and its unchanged receipt remain the historical record. The [cross-check receipt](bfcl-mitigation-dev-crosscheck-20260924.json) binds this correction. No model inference or training was performed.

## Verified evidence

On `dev-box-cpu`, all four input archive hashes and their inventories match: independent audit, development preparation, source extension and allocation. The audit archive has nine members. All eight source/answer files, the native AST checker and the parser match the retained pins for `bfcl-eval==2026.3.23`.

The retained audit script reproduced every member byte for byte in a new directory. A separate invocation path replayed all **955 recorded probes**: 267 accepted and 688 rejected, with no disagreement with the recorded expectations or verdicts. All 57 answer sets equal the original native answers with only the declared bound values replaced. The 28 review rows follow the fixed batch order, representative IDs, group membership and stopping rule. These checks establish reproducibility of the retained evidence; they do not independently establish when the original reviewer first wrote each expectation.

## Admission corrections

1. **Withhold `multiple_35`: accepted-answer incompleteness.** The question requests the greatest common divisor of 128 and 256. The schema explicitly supports both `euclidean` and `binary`; its default describes omission, not a user requirement to choose that algorithm. The real checker accepts `[calculate_gcd(num1=128, num2=256)]` and rejects `[calculate_gcd(num1=128, num2=256, algorithm='binary')]`. The second call uses an explicitly supported algorithm for the same requested result. A blanket rule that every unrequested non-default option is wrong cannot resolve that omission. Swapping the operands is also rejected, but the algorithm example alone suffices for withholding. No answer repair or scorer change.

2. **Withhold the submitted `parallel_102` recipe: required-slot invariant violated.** Its only changed path is the second call's `atm_pressure`. That field is optional; `gauge_pressure` is the only required field and remains unchanged. The [mitigation contract](../api/bfcl-mitigation-contract.md) requires every T to change at least one required argument's accepted-value relation. All stale-value probes can reject while this separate invariant still fails. This finding does not assert that every optional-value transformation is invalid or that the canonical task is defective. Rebinding another slot or widening the treatment would require another prospective recipe audit; this batch does neither.

The original five exclusions also need distinct interpretation. `simple_python_51` has contradictory physical premises and `parallel_multiple_53` has an unresolved answer relation. `multiple_179` has no explicit numeric question span; `parallel_162` binds standard-deck facts; and `parallel_multiple_2` has coupled radius/diameter and call-count requirements outside the submitted single-span recipe. Those last three exclusions do not establish three additional defective canonical tasks.

The corrected 28-row disposition is **17 retained, seven withheld/excluded, four not reviewed**. Retained counts are 8/3/3/3 across `simple_python`/`multiple`/`parallel`/`parallel_multiple`. No replacement search or review-cap extension occurred. The original receipt's 19 admissions remain an observation of the first review, not the current launch population.

## Partition correction

**Renamed tools remain linked when the retained semantic review identifies the same operation.** Restoring capacity is not a reason to separate those siblings. However, the original report's 18 dependence units checked direct overlap between admitted representatives only. The established signature components and new operation links must also be closed transitively under the retained conservative partition rule.

That closure yields **13 components over the original 19 items**, not 18. Seven items occupy one component:

`multiple_133`, `multiple_49`, `parallel_69`, `parallel_multiple_58`, `parallel_multiple_62`, `simple_python_114`, `simple_python_155`.

For example, `parallel_multiple_97` links the future-value and compound-interest operations; `parallel_multiple_59` links triangle and circle operations. Existing signature components connect further operations. The private `closure-witnesses.json` retains paths using only already declared links, with no new equivalence inferred from names or similarity scores. These are conservative partition components, not a proof that every task in a component is semantically identical or that different components are statistically independent. Any less conservative partition would need a separately reviewed rule, including how excluded bridging items are handled, before outcomes; none is adopted here.

After withholding the two items, **17 items occupy 11 components**. All seven members of the large component inherit development-only history through its recorded links to quarantined items. History cannot stop propagating at the two directly linked admitted representatives.

## Capacity and use history

The original **54 linked/reserved groups + four other excluded groups + 78 remaining groups = 136** reproduces. It is a conditional allocation bound if all original admissions enter development. Prescribed source-only review does not itself make every reviewed item irreversibly used for adaptive development.

For the corrected 17-item design, the known mapping reserves 48 queue groups; known historical quarantine touches 39, with overlap. After the original exclusions, the two new withholdings and known history are applied, at most **79 provisional queue groups** remain outside the selected development footprint. Removing `parallel_102` frees one linked group while its own group stays withheld. This is still below the illustrative 90-group confirmation need, before further semantic exclusions and closure among the remaining candidates. It is not 79 independently admitted families, a completed confirmation split or a powered sample-size result. Mapping of all quarantined operations remains incomplete.

## Selected next step

The user selected **a bounded mechanism pilot with confirmation precision targets unchanged**. The [pilot preparation](bfcl-mitigation-mechanism-preflight-20260924.md) reserves all 17 items for development, assigns entire components to trained or untouched roles, and retains the remaining queue without model screening. It fixes two seed pairs and two checkpoints, paired token budgets, item-specific likelihood measurements and descriptive damage checks.

This is a mechanism investigation, not BM1.1 calibration qualification. An absent likelihood signature is an unverified manipulation; no positive canonical advantage leaves mitigation calibration inconclusive. A small or null result cannot establish absence of exact-item effects, a sufficiently small transfer loss, or infeasibility of BFCL generally. The execution lock and likelihood-aware runner still precede any model computation. Existing GPU authorization persists; no new permission is required solely to use that route.

## Retention

The receipt binds `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-audit-crosscheck-20260924-r2/retained-crosscheck-packet.tar.gz`, the independent replay comparison, the original source archives, the 955 verdict replays, three additional GCD diagnostic calls, the closure witnesses and the cross-check script. The initial pass is retained separately; the r2 pass adds review-order checks, closure witnesses and the proposed corrected disposition. Neither pass changes source data, accepted answers or model outcomes.

Constructed diagnostic calls exercise the installed parser/checker directly. Their proof boundary is checker behavior and source-contract review; they replace no recorded model generation and supply no model, training, lifecycle or E2E evidence. The remaining 17 items retain the first review's finite three-value domains only; no unbounded generator or semantic-completeness certificate is implied.
