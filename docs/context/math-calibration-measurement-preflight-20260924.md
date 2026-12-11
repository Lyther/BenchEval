# Snapshot math calibration: measurement preflight MC0.1–MC0.3 — 2026-09-24

Status: **MC0.1 and MC0.3 accepted on 2026-09-24; MC0.2 closed after the accepted MC1.1 amendment on 2026-09-28; no model computation during MC0**. The [MC1 acceptance receipt](math-calibration-baseline-review-20260928.json) records the later closeout. This executes the [assignment](math-calibration-preflight-assignment-20260924.md) after the [independent review](math-calibration-independent-review-20260924.md). Peer#2 implemented and collected the evidence; protocol decisions and acceptance stay with peer#3. The original [receipt](math-calibration-measurement-preflight-20260924.json) remains unchanged. The [acceptance cross-check](math-calibration-preflight-review-20260924.json) and [next assignment](math-calibration-baseline-assignment-20260924.md) record the qualifications and user-selected strict primary rule. No model weights were loaded, and no forward pass, generation, training or provider call ran during MC0 or its cross-check.

## MC0.1 — Eligibility and history ledger

The ledger reads the three pinned snapshots from the retained successor packet and extracts each reference with the unchanged native helpers, `remove_boxed(last_boxed_only_string(solution))`. The parser grammar is closed: integers, decimals and `\frac`/`\dfrac` fractions, after removing ASCII spaces only. Anything else is an explicit `unsupported_syntax` disposition, never a repair. Regressions confirm that the real `prealgebra/1482.json` references parse as 366795, 22790 and 50720 with the space removed. Observed unsupported forms, such as `151,\!200`, `\frac65`, `54^\circ`, `x = 4` and `\$48.60`, and constructed malformed strings are all refused. Snapshot bytes were unchanged, and every instance's archive member and hash is recorded.

| Step | Parents |
|---|---:|
| All parents in each snapshot | 1,745 |
| Not level 4 or 5 | −1,186 |
| Reference not an exact number | −95 |
| Questions not distinct | −26 |
| Values not distinct | −37 |
| Distinct triplets | 401 |
| Non-integral references | −74 |
| Integral-reference parents | 327 |
| Any-instance lexical hit, withheld as a diagnostic group | −60 |
| Structural upper bound | 267 |

The ledger has one row per distinct parent. Structural state, validity, lexical hits with matched spans, history, development reservation, semantic links and study admission are separate fields. All 28 all-instance and 60 any-instance hits reproduce. The rule stays fixed, but `algebra/183.json` shows its small-number weakness: it is flagged only because its November answer, 2, matches the exponent in `x^2`. Both invalid parents stay excluded. Eight parents are reserved for development: the seven valid audited parents and `prealgebra/1482.json`. `algebra/10.json` is recorded as inspected, although it is outside the distinct population. Semantic links are unresolved for every parent, and no study admission is assigned. The unreviewed counts reproduce at 391 non-excluded and 318 integral-reference parents. A separate recount from the retained rows alone reproduces every denominator, and the frozen eight-parent selection reproduces exactly.

## MC0.2 — Response and likelihood interface

The candidate profile uses the assigned answer-only prompt verbatim, with the source problem appended unchanged. It is rendered as a single user turn through the retained tokenizer's own chat template, including its default system turn, and is identical for every state and role. Each response records five separate fields: raw response, native input, native reference, native verdict and format conformance. The native input is the full response with only outer ASCII whitespace stripped. The native verdict reproduces upstream `compare_answer`: `is_equiv`, with any exception counted as false. Conformance is `re.fullmatch("0|-?[1-9][0-9]*", native_input)`. There is no combined score.

The expectations were written and hashed before the first matcher call: 4,569 cases, SHA-256 `fecbe470…`.

| Check | Result |
|---|---|
| Development probes on the eight reserved parents, 27 families | 648 cases; every native and conformance prediction matched |
| Canonical integer against the raw native reference | 978 of 981 instances accepted |
| Wrong integers: +1, −1 and opposite sign | 2,940 of 2,940 rejected |

The three round-trip failures are all instances of `geometry/187.json`. Its references are integral decimals such as `376226.0`, and the unchanged matcher rejects the canonical `376226`. Under the frozen rule, the parent is withheld as response-incompatible, not mathematically invalid.

The native matcher accepts eight families of nonconformant strings:

- units in `\text{ …}`;
- a short `x =` prefix;
- `\%`;
- `^\circ`;
- an escaped dollar sign;
- an interior space, newline or `\!`.

Of these, `N\%` denotes N/100, but whether that conflicts with the requested answer depends on whether the question asks for a percentage. An interior space turns `12 34` into 1234. The following are rejected by both the matcher and the syntax rule: blank output, leading zeros, decimals, fractions, multiple numbers, explanations, plain units, `$N$`, `\boxed{N}`, a trailing period, a plus sign and commas. The treatment of the eight disagreement families was unresolved at delivery and is decided below, before any model call.

**Original review qualification (resolved by the [MC1 amendment](math-calibration-baseline-20260924.md), including `latex_percent` and `assignment`):** the generic `semantic=correct` labels for `plain_units`, `latex_units`, `degrees` and `escaped_dollar` do not establish correctness for each question's requested quantity or units. Numeric payload preservation and task semantics must be distinguished in an explicit amendment; the retained labels are not qualified semantic oracles. This does not change the reproduced native/conformance verdicts. The user selected primary success as **native acceptance AND integer-format conformance**, retaining native scores separately and all assigned responses in the denominator. Of the 648 development probes, 48 satisfy this prospective conjunction and 600 do not; 180 native-accepted nonconformant cases are preserved. Peer#2 must qualify the amended measurement/decoding profile before executing the next probe.

Likelihood masks are defined over the canonical target. Supervised tokens are all tokens after the generation prompt. The value mask covers the tokens inside the assistant content span. The terminator mask is the rest, `<|im_end|>` and a newline. Full-answer and value-only summaries keep both sums and per-token means, and alignment uses logits at q−1 with the r2a qualification checks. No numerical qualification is claimed without real logits.

## MC0.3 — Token parity and allocation

Tokenization ran on dev-box-gpu with the existing environment, CUDA hidden and no weights loaded. All six tokenizer and config files match the retained model receipt `ac6bcca9…`, and the chat template hashes to `cd8e9439…`. All 981 integral instances round-trip: every value mask decodes exactly to its target, and no token crosses the target boundary. The terminator is always `<|im_end|>` followed by a newline. The longest sequence is 880 tokens, against a median of 126 with a 3-token median value.

The parity rule is exact. E's O example and C's V example must have equal prompt, value, supervised and total token counts and different targets. T is unconstrained. No padding, truncation or prompt edit is used.

| Pool | Parents | With a parity-feasible O/V pair |
|---|---:|---:|
| Primary: integral, no lexical hit, native-compatible, not invalid | 265 | 163 |
| Of which unreviewed | 259 | 158 |
| Of which development-reserved | 6 | 5 |
| Lexical diagnostic group, kept separate | 60 | 33 |

In the primary pool, 102 parents have no feasible pair, 123 have exactly one, and 40 have all three. Changes in digit length can break parity; the saved token counts establish feasibility, but this packet does not classify the cause of every prompt mismatch. Each ordered role permutation is available to between 79 and 85 of them. `number_theory/1260.json` is the reserved parent without parity, because its answers are 720, 6 and 40320.

| Subject | Primary | Parity-feasible | Unreviewed and parity-feasible |
|---|---:|---:|---:|
| Algebra | 82 | 45 | 44 |
| Counting & Probability | 19 | 10 | 10 |
| Geometry | 12 | 7 | 6 |
| Intermediate Algebra | 36 | 25 | 24 |
| Number Theory | 38 | 20 | 20 |
| Prealgebra | 71 | 49 | 47 |
| Precalculus | 7 | 7 | 7 |

Balancing releases across roles requires the three cyclic role orders equally, the three anticyclic ones equally, or a mix of the two. A max-flow calculation fits 52 unreviewed parents on each cyclic order, 156 in all. That is a model-free planning bound, not a count of independent families: semantic sibling closure and further exclusions are still outstanding. A separate replay from the saved token ids and masks reproduces the chain.

## Proposal for the next development step

This proposal is not adopted; the protocol owner decides.

**Review decision:** defer new family consumption. First amend MC0.2 and execute the [bounded base-only probe](math-calibration-baseline-assignment-20260924.md) on the five already reserved, reviewed and parity-feasible parents. Its fifteen instances can expose a floor or response-format problem on this profile without consuming the unreviewed pool. The proposal below remains a retained proposal, with its capacity wording corrected.

1. **Population:** start with the five reserved parity-feasible parents, which are already reviewed. Add unreviewed parity-feasible primary parents in the frozen order `bencheval-functional-math-development-order-20260924-v1` until 18 are admitted after fresh independent semantic review. Review at most 24 new parents, with no replacement beyond that cap.
2. **Roles:** train on 12 parents and leave 6 untouched. Assign trained parents to the cyclic role orders equally by a rule fixed before outcomes.
3. **Recipe:** keep the BFCL recipe of paired seeds, fixed checkpoints and likelihood before generation. Use the MC0.2 profile and a small fixed generation cap.
4. **Capacity:** twenty-four direct removals from the 158 unreviewed parity-feasible paths leave 134 raw paths. The independent cyclic-role matching calculation fits 132 after removing the first 24 in this proposed order. Both numbers precede semantic sibling/history closure and validity losses; neither guarantees a lower bound on usable confirmation capacity. No confirmation size is inferred, and the old 31/67/99 and 59 examples are not reused.

Cost basis:

- **Review:** the dominant cost is independent review of up to 24 new parents, 72 instances, three times the eight-parent audit.
- **GPU:** the r2a run took 683 s for 440 updates, 459 likelihood sequences and 612 generations of up to 256 tokens. At the median of 126 tokens per example, 12 answer-only training examples carry about a quarter of the r2a tokens per epoch, and generations are far shorter.

Unknowns:

- **Base accuracy:** unknown for these parents. If B fails nearly everything, T and untouched checks cannot show pass-to-fail damage, and the pilot would say little about fidelity.
- **Mechanism outcomes:** post-training C headroom on O, a replicated value-token likelihood signature and a canonical native-score advantage are all unmeasured.
- **Disagreement rule:** decided after review as native acceptance AND integer-format conformance; executable qualification of that amended profile is assigned to peer#2.
- **Independence:** semantic sibling closure is unresolved, so parent counts are not independent family counts.
- **Model scale:** whether 0.5B is the right model is undecided.

## Retention and reproduction

The acceptance cross-check verifies the archive and all 38 inventoried data-file hashes. Seven CPU scripts reproduce twelve retained artifacts byte for byte, including all 4,569 matcher outcomes. Re-executing the real tokenizer with CUDA hidden reproduces all 981 token rows and the tokenizer receipt exactly. A separate calculation from saved IDs/masks and Hall's matching condition reproduces 265/163/158 and the 156 balanced-parent bound. It also retains the 134 raw / 132 balanced direct-removal calculation and the prospective strict-rule arithmetic check. The [cross-check receipt](math-calibration-preflight-review-20260924.json) binds these records; none establishes task validity for unreviewed parents or scientific calibration.

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-math-mc0-preflight-20260924-packet.tar.gz`, SHA-256 `e74f035e0b6ca61fa19cc69ed850fdd50ceb4b447d1cadf795755df555f5e5f4`, 39 files. It holds the eight scripts, the ledger, screen, recount, profile, frozen expectations, outcomes, inputs, token rows, tokenizer receipt, parity witnesses, allocation, replay and a README with the reproduction commands. Every attempt is retained; none failed or was discarded. The GPU-host working copy is `dev-box-gpu:/home/lizhao.1337/bencheval-math-mc0-tokenize-20260924/`. The work used about eight minutes of machine time, inside the two-hour envelope.
