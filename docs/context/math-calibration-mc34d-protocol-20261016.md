# Snapshot math calibration: MC3.4-D training/likelihood interface — 2026-10-16

Status: **Choice 1 and the reservation parity basis are adopted, with the qualifications and history decisions in
[peer#3's rulings](math-calibration-mc34-review-rulings-20261016.md).** Implementation of B's remaining items and the
one-shot 24-parent reservation are still pending. Only CPU work has run: boundary probes used literal strings and the
aggregate census mechanically tokenized the pinned questions with the real retained 7B tokenizer. No new question was
manually inspected, and no forward, training or reservation took place.

The cohort-aware baseline freeze proposal follows once C's cohort exists, as the
[MC3.4 assignment](math-calibration-mc34-assignment-20261016.md) requires.

## Recommendation: Choice 1, a short canonical FINAL target

**Training row.** The v2 system message (`1bed43b2`) and the verbatim question, as in generation. The assistant content is
exactly `FINAL: <canonical integer>`: no derivation, no period. The native template then appends `<|im_end|>` and a
newline. The real tokenizer gives, after the `<|im_start|>assistant\n` prefix:

| Span | Tokens | Supervised |
|---|---|---|
| Marker M | `FINAL`, `:` (2 tokens, the same for every row) | no |
| Value V | `' '` (or `' -'` when negative), then one token per digit | yes |
| EOS E | the first `<\|im_end\|>` | yes |
| Trailing N | the newline after EOS | no |

Leaving M unsupervised removes direct loss on the marker. It does not prevent shared-parameter updates from changing
the derivation policy; direct-FINAL rates must be measured. MC2's answer-only frame scored 0/15 strict.

The pilot design uses:

- the per-example mean loss over V+E, then an equal average across each two-example update;
- a separately frozen LoRA recipe, seeds, doses, order and resource envelope before any training;
- no training on rationales, solutions, T or untouched questions.

**Likelihood.** This is an explicitly conditional diagnostic. `L_a(q, y)` is log p of V+E given the prefix plus the
marker, which is an empty derivation. The paired odds `M_a(O)` and `M_a(V)` keep MC2.5's definition, with the foils
(qO, `FINAL: yV`) and (qV, `FINAL: yO`).

The diagnostic measures the delivered item–integer association. It is not the probability of a correct answer after the
model's own derivation. Generation outcomes stay primary:

- G_O, G_V, G_T and G_O − G_T;
- all transitions from B.

Two descriptive flags should be pre-declared:

- **Direct FINAL:** the response opens with `FINAL:` and no derivation.
- **Wrong sibling-target match:** the parsed final integer equals the trained sibling's target, i.e. E on V/T or C on
  O/T, and that target differs from this instance's correct answer. Report correct target coincidences separately.
  A match alone does not establish memorization; report its B-state rate and changes under E/C.

**Parity.** Recompute each O/V pair from the actual v2 prompt, native template and Choice 1 serialization, requiring
equal prompt, value, supervised V+E and total token counts. Bind the exact value and loss masks. The observed
digit/separator pattern explains the counts but is not a substitute for tokenization. A CPU census over the whole
development order can establish these counts mechanically, without anyone reading the questions.

**Main risk.** The two contexts differ: the association is trained after an empty derivation, but the final line comes
after a derivation. It may not transfer, so no generation signal appears. Or it may leak sibling integers, which shows up
as damage to C, T or the untouched components. The design reports both.

**Cost.** Training and likelihood are small: rows are about 130–215 tokens. Generation dominates:

- At the retained v1/v2 response lengths (median ~320–360 tokens), 702 MC2.5-style generations are estimated at about 3 GPU-hours.
- The worst case at the 2,048-token cap is 1.44M tokens, about 14 GPU-hours.
- MC2's envelope (12 GPU-hours; 97,536 generated tokens at a 128-token cap) does not fit. A fresh pilot envelope is
  needed when the pilot is frozen. It does not affect the baseline.

## Not recommended now: Choice 2, the source solution followed by the FINAL line

Training on the pinned source solution, followed by `FINAL: <integer>`, keeps the derivation format. It has four problems:

- It trains on solutions, which MC2.5 excluded; that needs an explicit ruling.
- The solution text is unreviewed, since C reviews answers only.
- Exact E/C parity including solution length is unestablished and needs a separate census; Choice 1's capacity does
  not establish it.
- Checking the additional supervised positions needs a separately costed numerical-check budget.

Keep it as a separately named later experiment, gated on a token-only census.

Set aside training on the model's own baseline derivations: they would turn baseline outcomes into new training
content, and their exact parity is unestablished. That is outside the chosen experiment.

## Baseline (generation only; proposal after C)

The baseline uses:

- 54 instances of the 18 new components;
- the v2 prompt and the v3 parser (bundle `2a139988…`, packet A);
- greedy decoding, a 2,048-token cap and a 4,096-token limit;
- at most 54 generations, 110,592 tokens and 7,200 s with a 60 s reserve;
- the existing health and memory conditions.

It reports literal-format, period and cap counts beside v3 acceptance. It includes no likelihood call, so the B-state
likelihood rows for the pilot will need their own later stage, frozen before training.

## Decisions and implementation follow-through

1. **D protocol.** Choice 1 is adopted for pilot design under the linked rulings. This authorizes no training stage.
2. **Parity basis for the reservation (B rule 7).** Recompute eligibility parity on the Choice 1 rows under the v2 prompt,
   replacing the old bare-integer basis, and freeze it before the reservation. The cap is 24 with no
   replacement, and parity decides which components can take trained roles.

   A mechanical census with the real tokenizer (aggregate counts only, `census.json` `3044366f`; no parent identities, so
   no reservation preview), independently reproduced by peer#3, shows one fewer feasible parent overall:

   | Basis | Valid primary parents with a feasible cyclic order (of 265) |
   |---|---:|
   | Choice 1 | 162 (157 outside MC0's development-reserved parents) |
   | Old bare-integer basis | 163 |
   | Prompt-only | 209 |

   - Distribution of feasible orders under Choice 1: 103 have none, 121 have one, 41 have all three; the old basis gave
     102, 123 and 40.
   - All 981 rows fit prompt + 2,048 ≤ 4,096.
3. **Resolving a history flag (B rule 1).** Adopt a resolved-excluded state. A manual decision citing exact
   content (surface, path, SHA-256) excludes the parent, and review continues within the 24. An unresolved flag still keeps
   its slot and halts admission at that position, with no replacement and no skipping ahead.
4. **Transcript surface (B rule 5).** Use the exact BenchEval sessions, their subagents and the supplied Cursor export
   listed in the linked ruling. The proposed cross-project globs and parent-count clearance heuristic are not adopted.
   Classify event use from its command/result and evidence, bind the event and inventory bytes, and leave ambiguous
   adaptivity unresolved. The existing manual-history file can carry the exploration ledger with its source pointers.

B's other corrections do not depend on these rulings and are delivered in
[MC3.4-B](math-calibration-mc34b-admission-20261016.md). Rulings 2–4 now specify its three remaining items, 7c, 1c and 5e.
