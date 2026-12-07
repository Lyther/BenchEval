# Independent review: mechanism result, successor counts and math audit — 2026-09-24

Status: **independent review complete; all retained evidence reproduces; the eight-parent math dispositions and both exclusions are confirmed; one source-count correction**. The reviewer is peer#2, who did not prepare the r2a execution, the [successor comparison](bfcl-mitigation-successor-comparison-20260924.md) or the [math audit](math-calibration-source-audit-20260924.md). The [receipt](math-calibration-independent-review-20260924.json) is copied unchanged from the private packet. No model, GPU, provider or training call occurred.

## Mechanism pilot result

The locked scorer `ed0f1c1b…` was rerun on the r2a GPU packet `6b67c3ca…` into a new directory. It reproduces the retained result and scored responses byte for byte, apart from the timestamp. That confirms the [pilot record](bfcl-mitigation-mechanism-run-20260924.md):

- All four descendants score 11/11 on O, V and T at update 110, and B scores 9/11.
- The seed-2 changed-literal C−E contrast on V is −1.36e-6.
- The update-22 regressions are as recorded.

The executed runner differs from the proposed r2 in four places only: the enforced changed-logits condition, the amendment record, the 10-second wall reservation and the output path.

## Math audit

Separately written code derives every answer from the question text alone, then compares it with the supplied answer.

| Parent | Independent derivation | Result |
|---|---|---|
| `algebra/183.json` | the squared denominator's only real root, where the numerator is nonzero | 8 / 2 / 7, valid |
| `algebra/846.json` | exact expansion over the roots | 1134 / 1176 / 92, valid |
| `counting_and_probability/313.json` | a nonzero integer with an integer reciprocal is ±1; enumerate x+y+z | 4 / 4 / 4, excluded |
| `geometry/673.json` | exact hypotenuse, halved | 2379 / 1515 / 4468, valid |
| `intermediate_algebra/279.json` | factorization over the integers into five monic irreducible factors | 14424 / 11961 / 11458, valid |
| `number_theory/1260.json` | n!, confirmed as the gcd of the first 199 products | 720 / 6 / 40320, valid |
| `prealgebra/1331.json` | smallest integer above the exact rational bound | 509 / 867 / 454, valid |
| `precalculus/276.json` | algebraic identity plus numerical checks on feasible angle pairs | 928 / 324 / 310, valid, printed coefficient |

The counting family's published answers are the number of named variables plus one: 18+1, 17+1 and 14+1. That is the number of distinct sums over all the variables, not the asked x+y+z. For `algebra/1001.json`, the October and December answers are correct. The November equation ⌈x⌉ + x = 32/3 has no solution, because n = ⌈x⌉ would need n ≥ 6 and n ≤ 5. The pinned matcher reproduces all 192 recorded verdicts, with the same six semantic disagreements and 0 of 48 alternate forms accepted.

## Source counts

A separately written parser reproduces 1,745 problems per snapshot and 559 hard parents. It finds one candidate more than the census: 464 numeric, 401 distinct triplets and 327 integral. The only difference is `prealgebra/1482.json`, whose answers carry a space inside `\boxed{ 366795}` that the strict screen rejected. Its answers equal n(n−3)/2 in all three instances, and the native matcher strips spaces. The corrected counts are:

| Count | Census | Corrected |
|---|---:|---:|
| Distinct hard numeric triplets | 400 | 401 |
| Not excluded, after both invalid parents | 398 | 399 |
| Not excluded and outside the original eight-parent batch | 391 | 392 |
| Integral-reference parents | 326 | 327 |
| Integral-reference and outside the original eight-parent batch | 318 | 319 |

**Cross-check qualification:** `prealgebra/1482.json` has itself now been inspected, so “outside the original eight” must not be labelled “unreviewed.” Record that inspection and reserve the parent for development. Fully unreviewed counts remain 391 non-excluded and 318 integral-reference parents. Its three native-compatible answers were separately checked from the source polygon sizes; the old eight-parent freeze remains unchanged. The immutable review receipt reports source totals and is not rewritten.

The frozen eight-parent selection reproduces exactly under either count. A separately written driver over the same retained eligibility predicates reproduces the BFCL Live numbers: containers 96 items in 59 groups, 53 in 34 after optional-string withholding, and strict 91 in 54, then 48 in 29. None of these groups intersects the static candidates. Multi-turn has 4 × 200 entries on shared indices.

## Printed-answer screen

28 of the 327 integral parents match the retained answer-in-question lexical heuristic in all three questions, and 60 in at least one. `precalculus/276.json` is among the 28. The screen is a heuristic: small integers can also appear as exponents or other quantities, and lexical matches do not prove a copying shortcut. In the BFCL pilot, every changed value was printed in the question, and E and C ended with near-identical changed-literal likelihoods. Direct copying is a plausible mechanism, not a cause isolated by that pilot. The [next assignment](math-calibration-preflight-assignment-20260924.md) conservatively withholds the whole 60-parent union from the initial primary candidate set and retains it as a separate diagnostic group. This is an explicit population restriction, not 60 mathematical exclusions or a complete semantic shortcut screen.

## Acceptance cross-check and handoff

The 2026-09-24 cross-check verifies all seven data files and the inventory in the retained archive, all 25 BFCL installed source/checker pins, the original and rescored BFCL result equality except `time`, and exact scored JSONL equality. Re-running the retained independent review script produces byte-identical result `fc59e46bc4ef5a7fb20c7a05a72687ea6e6e7ff251dc7c841943d6cc84c396d9`, which also matches the repository receipt. Snapshot IDs and level labels agree across all three releases. No model, GPU or provider call is involved.

**Accepted with the count labels and interpretation above.** The separately named snapshot calibration is selected for the next CPU preflight; original MATH pairing is not a prerequisite. Shared unknown prior exposure may affect headroom and generalizability but does not automatically invalidate a controlled added-exposure contrast from the same base. Rotation of public snapshots does not establish clean pretraining. Peer#2 implements the [next bounded packet](math-calibration-preflight-assignment-20260924.md); peer#3 owns protocol decisions and acceptance. Scientific calibration and a new benchmark lifecycle remain unqualified.

## Retention

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-independent-review-20260924-packet.tar.gz`, SHA-256 `4d3b6b4275121dd06ae0e15249921b6796f3cf05686a506febed03066988317a`, eight files including the inventory, ten tar entries including two directories. It retains the review script, its result, the pinned matcher copy, and the r2a rescore with its comparison record. Run the retained `review.py` with `/home/lizhao.1337/BenchEval-r5/.venv/bin/python` and a new output directory; it verifies the math packet digest and inventory before reading anything. The later replay, rescore comparison and count-correction witness are retained under `dev-box-cpu:/home/lizhao.1337/bencheval-independent-review-boss-crosscheck-20260924/`.
