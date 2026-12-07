# Functional MATH development source audit — 2026-09-24

Status: **bounded author audit, independent mathematical review and mechanical replay complete; study admission and calibration remain open**. The user selected this audit after the [successor comparison](bfcl-mitigation-successor-comparison-20260924.md). The [receipt](math-calibration-source-audit-20260924.json) binds the original preflight, source bytes, mathematical witnesses, checker expectations/results and private archive. No model, GPU, provider or training call occurred in this source audit.

**Independent review, 2026-09-24:** the [review](math-calibration-independent-review-20260924.md) confirms all eight dispositions and both exclusions. A recount adds `prealgebra/1482.json`, whose boxed answers contain a space, so the pools are 401 distinct triplets and 327 integral parents. There are 392 non-excluded and 319 integral-reference parents outside the original eight-parent batch. Because the additional parent has now itself been inspected and reserved for development, fully unreviewed counts remain 391 and 318. The frozen selection and original receipt are unchanged. The [next CPU preflight](math-calibration-preflight-assignment-20260924.md) is assigned to peer#2; no new training protocol is frozen.

## Frozen scope

The population comes from the pinned [`ConsequentAI/fneval`](https://github.com/ConsequentAI/fneval/tree/a89e561466dac1d0a376aaad9d84fa366a9f8e93) October/November/December 2023 snapshots. It is a candidate finite-instance calibration, not original MATH and not a claim of unseen pretraining data. The earlier screen found 400 hard-labelled parents with three distinct questions and numeric answers, excluded the invalid `algebra/1001.json` parent, and left 326 with integral reference values in all three instances.

Before reading the selected problems, an exclusive preflight fixed eight development parents: two Algebra and one in each other subject, ordered by SHA-256 of `bencheval-functional-math-development-audit-20260924-v1:<parent>`, with parent path as tie-break. The review cap is eight, with zero replacements or additional admitted reserve. All three released instances of every selected parent are reviewed. The preflight is `af9e3f2c85cd09cfdb5f1f4e9da1f357f49a235addb50c83ea94320d7ee27236`.

This is a development feasibility sample, not a random estimate of the full benchmark's defect prevalence, a final population split or a training protocol. No O/V/T roles, model, response format or training recipe are assigned. All selected parents and subsequently discovered semantic siblings are reserved for development.

## Mathematical findings

Values in the table are October / November / December. “Valid” means the author audit derives the supplied answers and the same reasoning method applies across that triplet. It does not mean independent semantic signoff, native-lifecycle admission, equivalent difficulty or adequate control headroom.

| Parent | Supplied answers | Independently derived mathematical values | Disposition / witness |
|---|---|---|---|
| `algebra/846.json` | 1134 / 1176 / 92 | 1134 / 1176 / 92 | Valid: for quadratic roots, sum of squares is `(b/a)^2 - 2c/a`; all three discriminants are positive |
| `algebra/183.json` | 8 / 2 / 7 | 8 / 2 / 7 | Valid: denominator is `(x-h)^2`, with nonzero numerator at h; exactly one vertical asymptote |
| `counting_and_probability/313.json` | 19 / 18 / 15 | **4 / 4 / 4** | **Exclude entire parent:** irrelevant variables change while the requested sum remains x+y+z |
| `geometry/673.json` | 2379 / 1515 / 4468 | 2379 / 1515 / 4468 | Valid: median from the right angle is half the hypotenuse; exact squared-length identity in all three |
| `intermediate_algebra/279.json` | 14424 / 11961 / 11458 | 14424 / 11961 / 11458 | Valid: exact polynomial factorization and irreducibility witnesses below |
| `number_theory/1260.json` | 720 / 6 / 40320 | 720 / 6 / 40320 | Valid: gcd of all n-consecutive-positive-integer products is n! |
| `prealgebra/1331.json` | 509 / 867 / 454 | 509 / 867 / 454 | Valid: strict inequality gives `floor((a+b)/2)+1`; candidate and predecessor checked exactly |
| `precalculus/276.json` | 928 / 324 / 310 | 928 / 324 / 310 | Mathematically valid, but each answer is the printed common coefficient; visible-answer shortcut risk |

The counting defect has a direct proof. A nonzero integer with integer reciprocal must be +1 or −1. Thus x+y+z can only be −3, −1, 1 or 3; all four are attainable. Naming more unrelated variables adds no possible sum. The script enumerates all eight assignments as a finite witness. None of the three published answers is correct. The independently derived 4 is an audit witness only: it is not substituted into evaluation, training or the source files.

For the polynomial family, each expression factors as `(x^4-k^4)(x^4+4r^4)`. The five irreducible monic factors are `x-k`, `x+k`, `x^2+k^2`, `x^2-2rx+2r^2` and `x^2+2rx+2r^2`. Their product is checked coefficient by coefficient; all three quadratic discriminants are negative. At t their sum is `2t + 3t^2 + k^2 + 4r^2`. The source-derived `(k,r,t)` triples are `(4,10,68)`, `(7,8,62)` and `(21,17,57)`. This supplies exact identity and irreducibility evidence, not merely substitution into the supplied answer.

For the trig family, let `u=cos(alpha)/cos(beta)`, `v=sin(alpha)/sin(beta)`, `A=cos^2(beta)` and `B=sin^2(beta)`. The premise gives `u+v=-1`, `A+B=1`, `Au^2+Bv^2=1`. Therefore `Au+Bv=-1-uv` and `Av+Bu=uv`, so `A/u+B/v=1`. The original denominators and premise exclude u or v equal to zero; feasible angles exist. The requested value is always the coefficient already present in the question. Distinct answers and inherited Level 5 labels therefore do not, by themselves, prevent a copying shortcut or establish useful calibration headroom.

Seven triplets, 21 instances, survive the author mathematical check. One triplet, three instances, is excluded. Arithmetic size and radical/coefficient complexity vary even where the method is preserved; difficulty fidelity still needs measurement. All eight were reviewed, with no replacement or expansion.

## Scoring audit

The 192 constructed checker cases were written and hashed **before** calling the unchanged native matcher (`math_equivalence.py`, SHA-256 `f7efc49d799f0f57c67b9edc64972d1202a760fe95152864acb250cb5d058195`). Expectations SHA-256: `b445a38ffea88096478abbdad0237c17d04971b0b2526fc792d8c622ea43bc94`.

Each instance has six bare-integer cases: supplied answer, independently derived answer, +1, −1 and the other two snapshots' supplied answers. Two additional cases express the derived value as a decimal and an unreduced fraction. These are mathematical-equivalence diagnostics whose response-format admissibility is deliberately not adjudicated by the numerical oracle.

| Check | Observed result | Meaning |
|---|---|---|
| Bare-integer semantic cases | 138/144 agree with the mathematical witnesses | Six disagreements are all in the excluded counting parent |
| Published wrong counting answers | 3/3 accepted | The unchanged native checker follows the erroneous reference |
| Correct counting answer 4 | 3/3 rejected | Confirms the answer-set defect affects scoring |
| Seven mathematically valid triplets | 126/126 bare-integer cases agree | Positive, off-by-one and cross-snapshot probes; not exhaustive answer completeness |
| Alternate numeric forms | 0/48 accepted | Representation behavior, not automatically 48 benchmark errors |
| Separate mechanical replay | 192/192 saved verdicts reproduce | Reproducibility of the real matcher boundary, not independent mathematics review |

The upstream unformatted prompt asks for simplification; its chain-of-thought prompt requests a final answer marker and no extra words, with different extraction behavior. A mathematically equivalent string is not automatically compliant with those instructions. Conversely, a future integer-response profile must define its final-answer syntax explicitly and apply the same prompt/extraction rules in B/E/C and all instance roles. No custom numeric grader, source-answer repair, scorer patch or retrospective output cleanup is adopted here. These probes call the real published matcher with constructed strings; they do not substitute for model inference or prove the upstream full evaluation lifecycle.

## Capacity, interpretation and next gate

The initial 400-triplet pool now has two known invalid parents: `algebra/1001.json` from the initial inspection and `counting_and_probability/313.json` from this audit. Of the 398 non-excluded candidates, seven are reviewed and reserved for development; **391 remain unreviewed**. Within the 326 integral-reference candidates, eight were reviewed, leaving **318 unreviewed**. These are parent-path counts, not cleared independent families. Global semantic sibling mapping, development history, answer-format admission, training-token parity and exclusions can reduce them further.

This is enough evidence to continue investigating a mathematical-reasoning calibration, with no relaxation of the intended confirmation precision. It is not evidence that these seven families are hard enough, that C retains headroom, or that exact-item training produces a replicated signature and native-score advantage. The printed-answer trig case illustrates why selecting by source difficulty labels alone would repeat the previous mistake.

The next bounded work is independent review of the retained mathematical proofs and exclusions, then a declared source/answer-format profile and family/role assignment. A separately named finite-snapshot experiment may assign O, C-training V and T across releases under a frozen balanced rule; no release is presumed clean or intrinsically canonical. Resolve the actual training-token matching and likelihood measurement before a new GPU protocol. Keep benchmark validity, score-format effects and capability fidelity separate. Do not promote this author audit into confirmation admission or generalize the existing BFCL contract.

The current study pauses here for collaborative review. No larger audit, replacement families or new training run has been started. Independent semantic signoff and the new measurement contract are the next research gates; no human-only operational action is required to access the retained evidence.

## Retention

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-math-source-audit-20260924-packet.tar.gz`, SHA-256 `b8de2d433782770e85c33093ad8fe9166aecfd1fd89ff39c87f75ee3b0e993d9`, 17 members, 1,689,678 bytes. It retains the frozen preflight and selector, all 24 source instances, the derivation script and mathematical witnesses, the 192 predeclared expectations, native results, replay script/receipt, inspected prompt/evaluator code and the nested complete source-comparison packet. Every source instance was checked against its original pinned snapshot. Scripts and corpora remain private research artifacts outside Git; repository docs contain the receipt and findings only. A copied archive was verified against its digest and all 16 inventoried member hashes.
