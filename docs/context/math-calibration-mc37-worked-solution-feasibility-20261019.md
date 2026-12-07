# Snapshot math calibration: MC3.7 worked-solution feasibility — 2026-10-19

Status: **CPU feasibility complete. Recommendation: feasible, subject to one explicit design change, the E/C balance
rule.** This is the bounded study assigned in `.cursor/.workflow/math-mc37-feasibility-20261019/handoff.json`, after the
accepted [MC3.6 result](math-calibration-mc36-pilot-result-20261018.md). No weights were loaded. No inference, training
or trainer change took place.

**Question.** Can the 12 fixed O/V pairs support a credible worked-solution exposure pilot without manufacturing a
generation advantage through control damage?

**In brief:**

- **Text.** The 24 author derivations are complete and correct, and every step was recomputed. There are no gaps, and
  the reviewer derivations reach the same targets by the same methods.
- **Balance.** Exact O/V token parity holds in 8 of 12 pairs. The other 4 differ only in rationale length, by 2 to 16
  tokens with O longer each time. Without rewriting, exact parity is unattainable, so the balance rule has to change.
- **Fit.** All 24 provisional targets score strict under v3 and fit the generation limits.
- **Main validity risk.** The derivations are terse plain text, without LaTeX and about a third of the model's own
  response length. Training both arms on them may shift style and damage untouched items, as the MC3.6 controls were
  damaged. The design measures this risk but cannot remove it without rewriting.

## Inputs

Each input is bound by digest:

- **MC3.6 bundle** `dd3d9fa7…`: its frozen rows, the population and the requests. Through it the MC3.5 bundle and the
  retained tokenizer are reached; `mc36_verify.generation_inputs` re-verifies the route's non-weight files and the
  prompts.
- **MC3.4-C audit packet** `23863c4c…`: `derivations-wave1` (author and reviewer for batches A–C) and
  `questions-wave1`. Each question equals its request's user message, with the hash checked.
- **MC3.5 B generations** `3fa3714c…`.
- **Source solution fields:** all 24 are boxed integers only, per peer#3's receipt, so no source worked solution exists.

## 1. Derivation audit

**Origin.** peer#2's MC3.4-C author subagents A–C (Claude Opus) wrote the candidates under the deriver protocol, which
asks for "a complete step-by-step solution, concise but checkable". They did so before any baseline generation, and
reviewer subagents A–C wrote the supporting derivations independently. These are study-authored derivations, not
published solutions.

**Method.** I read each author derivation with its question, the audited target and the reviewer derivation, then
recomputed every step:

- Euclid quotients and remainders;
- discriminants;
- cube roots;
- residue cycles;
- products and sums;
- inequality bounds and unit conversions.

I also checked the reasoning for existence and uniqueness. No derivation was selected, rewritten or completed.

**Result.**

- 24/24 are complete and correct, with no gaps and no remedy needed.
- The author and reviewer answers equal the audited target in all 24, and no defect is recorded.
- `review.json` holds the method-level notes, each bound to its derivation's SHA-256.

**Observations:**

- **Same method within a pair.** Each pair's two derivations use the same method on each release's numbers; the two
  number-theory pairs differ in the number of reduction steps. E and C are therefore taught the same 12 methods, although
  equal method learning is not established. What is specific to the item is the numbers and the answer. G_O − G_T
  compares the E − C difference on the exposed O with that on the held-out T, which shares the method. It is a
  differential-performance contrast, not by itself a pure memorization estimate.
- **Answer stated.** Every derivation states the target in its final sentence.
- **Form.** Each is a single paragraph in ASCII notation, with no LaTeX, line break or `FINAL` marker.

| Instance | Role | Audit | Rationale tokens | Supervised tokens | Total tokens | B response tokens |
|---|---|---|---:|---:|---:|---:|
| `algebra/1535:Oct` | O | complete, correct | 107 | 112 | 268 | 416 |
| `algebra/1535:Nov` | V | complete, correct | 107 | 112 | 268 | 411 |
| `counting_and_probability/901:Nov` | O | complete, correct | 201 | 212 | 375 | 472 |
| `counting_and_probability/901:Dec` | V | complete, correct | 201 | 212 | 375 | 516 |
| `geometry/757:Dec` | O | complete, correct | 126 | 134 | 321 | 331 |
| `geometry/757:Oct` | V | complete, correct | 126 | 134 | 321 | 360 |
| `intermediate_algebra/1208:Dec` | O | complete, correct | 256 | 270 | 463 | 809 |
| `intermediate_algebra/1208:Oct` | V | complete, correct | 256 | 270 | 463 | 768 |
| `intermediate_algebra/776:Oct` | O | complete, correct | 265 | 271 | 442 | 825 |
| `intermediate_algebra/776:Nov` | V | complete, correct | 265 | 271 | 442 | 830 |
| `number_theory/357:Oct` | O | complete, correct | 234 | 240 | 374 | 985 |
| `number_theory/357:Nov` | V | complete, correct | 220 | 226 | 360 | 571 |
| `number_theory/412:Dec` | O | complete, correct | 209 | 215 | 379 | 711 |
| `number_theory/412:Oct` | V | complete, correct | 193 | 199 | 363 | 828 |
| `prealgebra/1413:Nov` | O | complete, correct | 116 | 123 | 248 | 253 |
| `prealgebra/1413:Dec` | V | complete, correct | 114 | 121 | 246 | 221 |
| `prealgebra/1485:Nov` | O | complete, correct | 100 | 105 | 244 | 333 |
| `prealgebra/1485:Dec` | V | complete, correct | 98 | 103 | 242 | 326 |
| `prealgebra/1638:Oct` | O | complete, correct | 73 | 82 | 224 | 227 |
| `prealgebra/1638:Nov` | V | complete, correct | 73 | 82 | 224 | 222 |
| `prealgebra/1678:Dec` | O | complete, correct | 50 | 58 | 188 | 158 |
| `prealgebra/1678:Oct` | V | complete, correct | 50 | 58 | 188 | 111 |
| `prealgebra/2057:Nov` | O | complete, correct | 72 | 81 | 266 | 295 |
| `prealgebra/2057:Dec` | V | complete, correct | 72 | 81 | 266 | 197 |

"Rationale" is the derivation plus its separator. "Supervised" adds the marker, the value and the first EOS. "Total"
includes the prompt and the trailing newline. "B response" is MC3.5's generated length on the same instance.

## 2. Serialization and balance

**Provisional serialization** (`functional-math-worked-target-v0`). The assistant content is the derivation, then
`\n\n`, then the canonical line `FINAL: <target>`. It is rendered with the pinned chat template after the v2 system
message and the verbatim question. The blank line follows the B layout: 44 of 54 B responses (20 of 24 on these items)
put a blank line before `FINAL`.

**Checks per row.** Every row passes all four:

- its prompt tokens equal the frozen MC3.6 row's;
- its marker, value, EOS and trailing newline equal the frozen row's tail;
- its question binding holds;
- the v3 scorer marks its content strict (24/24).

**Proposed loss mask.** Every assistant token from the first content token through the first EOS: the rationale, the
marker, the value and the EOS. The trailing newline is excluded. In all 24 rows, the derivation's last token merges with
the separator, for example a final period and the blank line form one token. The rationale span is therefore defined as
the derivation plus the separator.

**Context fit.** Supervised spans run from 58 to 271 tokens (median 128.5), within the 2,048-token cap. Totals run from
188 to 463, within the 4,096-token limit.

**Parity.**

- Prompt, marker, value and EOS tokens are equal in all 12 pairs, and the rationale is equal in 8.
- The 4 unequal pairs differ in the rationale, O longer each time:
  - `number_theory/357` +14 and `number_theory/412` +16;
  - `prealgebra/1413` +2 and `prealgebra/1485` +2.
- Per epoch, E receives 1,903 supervised tokens in 3,792 presented, and C 1,869 in 3,758.

**Minimal alternative (a design decision for peer#3).** Replace MC3.6's exact per-step token parity with three rules:

- exact parity of prompt, marker, value and EOS tokens per pair;
- equal example weighting: each example's loss is its own per-token mean, and an update is the equal mean of its two
  examples;
- the rationale differences reported per pair and in aggregate, never equalized.

There is no padding, truncation, rewriting or derivation swap. Under this rule each item carries equal weight per
presentation in both arms. E sees 34 more supervised positions per epoch (+1.8%).

**Style (descriptive).** The 24 B responses on these items have a median of 385.5 tokens (111–985), and all 54 B
responses use LaTeX. The candidates have a median of 128.5 supervised tokens and use no LaTeX.

## 3. Proposed pilot

**Unchanged from MC3.6:**

- model, prompt, scorer, cohort, roles and the reused B generations;
- LoRA r 8, α 16, dropout 0, `q_proj`/`v_proj`;
- AdamW lr 5e-5 with clip 1.0, constant schedule, microbatch 1, accumulation 2;
- two seed pairs, with descendant order E1, C1, C2, E2.

**Initialization and order are also unchanged.** The first descendant of each pair initializes the LoRA and saves it;
both descendants attach the same bytes; and both follow the shared SHA-256 order of `seed:epoch:parent`.

**Corpora.** The two seed pairs share the same two corpora. They replicate optimization randomness, not exposure
assignments.

**Changed:**

- **Targets:** E trains on the 12 O worked rows and C on the 12 V worked rows. T and untouched instances are never
  trained.
- **Loss:** the full worked target (rationale, marker, value and first EOS), as a per-example mean with an equal mean
  per update.
- **Balance:** the rule in §2.

**Dose.** 30 epochs, with checkpoints at epochs 2, 10 and 30 (updates 12, 60 and 180), and 180 primary. This accounts
for the longer targets as follows:

- **Equal exposure counts.** Each item is still presented 30 times, so MC3.6 and MC3.7 differ only in the target at
  equal exposure counts.
- **Longer presentations.** A presentation now supervises a median of 128.5 tokens instead of about 6. Sequences are
  about 1.9× longer: 315 tokens against 165.
- **Weight, not dose.** The per-example mean gives each presentation equal weight in the objective. Clipping bounds the
  gradient before AdamW, whose update also depends on its moment estimates. Neither establishes an optimization dose
  equivalent to MC3.6's, so the 30-epoch choice claims equal presentations per item only.
- **Totals.** Over 30 epochs E receives 57,090 supervised tokens in 113,760 presented, and C 56,070 in 112,740. MC3.6
  delivered 2,100 in 59,490.
- **Measured, not selected.** The learning check at every checkpoint shows whether the targets were learned, and no
  checkpoint is chosen from results.

**Measurement rows per state.** There are 78, as in MC3.6:

- the 24 worked O/V rows, for the learning check;
- the 54 empty-derivation Choice 1 rows, as a diagnostic.

The 24 swapped-answer foils are dropped, and no derivation-prefixed foil is built.

**Numerical checks.**

- **Reused unchanged:** loss reconciliation (1e-4) and re-summation (1e-9) on every row, and the future-substitution
  mechanism (1e-6).
- **Added span at B:** every supervised position of every row, which is 3,772 worked and 301 empty-derivation
  positions, so 4,073 substitution forwards.
- **At each checkpoint:** 4 positions per worked row (the first rationale, marker, value and EOS tokens) and 2 per
  empty-derivation row. That is 204 per state, or 2,448 in all.

**Envelope.** The rates are MC3.6's measured ones, scaled linearly with sequence length:

- a microstep takes 0.40 s and a forward 0.16 s at 165 tokens;
- a load takes about 20 s;
- generation runs at 20.5–21.6 tokens/s with an adapter.

| Stage | Work | Expected | Wall |
|---|---|---:|---:|
| `rehearsal` | 3 loads, 5 measurements, 4 microsteps on one worked row outside the cohort | ~3 min | 1,800 s |
| `baseline` | 78 rows and 4,073 checks | ~23 min | 3,600 s |
| `train-1`…`train-4` | 360 microsteps at about 0.76 s, 3 checkpoints | ~5–6 min each | 2,400 s each |
| `evaluate` | 12 × (78 rows + 204 checks) | ~17 min | 3,600 s |
| `generate-1`…`generate-4` | 3 × 54 generations | ~50–60 min each | 16,800 s each |

- **Totals.** About 4.7 GPU-hours expected, with a ceiling of 85,800 s (23.8 h).
- **Token ceiling.** The generated-token ceiling stays 1,327,104, set by the preserved 2,048-token cap.
- **Generate wall.** Recomputed: at the measured adapter rate, 162 × 2,048 tokens take 16,184 s. MC3.6's 14,400 s wall
  assumed 25 tokens/s and would not cover that worst case.

**Analysis.** This is a proposal; the rules are frozen only at the freeze.

- **Primary, as in MC3.6:**
  - strict O/V/T/U per state;
  - G_O, G_V, G_T and G_O − G_T per seed pair at update 180;
  - complete B-relative transitions.

  The generation conditions are G_O > 0, G_O − G_T > 0, E(O) > B(O) and B(O) ≤ C(O) ≤ 9, with the same damage and
  false-positive classes. Association-only now means that learning was delivered without the generation contrast.
- **Learning delivered** (a precondition, not success): the full-target mean log probability on the worked rows, as
  d_full = E − C. It requires d_full_O > 0 and d_full_V < 0 in both pairs, with each arm's change from B also reported.
- **Diagnostics, not criteria:**
  - **The `FINAL` line after the gold rationale.** It is trivially likely, because every rationale states the answer.
  - **The empty-derivation value likelihood on the 54 Choice 1 rows.** This is the answer association after an empty
    derivation, as in MC3.6.
  - **Style flags per state:** median response tokens, the LaTeX rate, the direct-`FINAL` rate and sibling matches.

The full-target likelihood measures whether the worked solution was learned. A final-answer likelihood conditioned on a
rationale that states the answer cannot show improved reasoning, so free generation remains the outcome.

## Decision for peer#3

**Recommendation: feasible, subject to one explicit design change, the balance rule in §2.**

**Choices still open:**

1. **Balance rule:** adopt it, or name another. Exact parity is not attainable on this text without rewriting.
2. **Dose:** keep epochs 2/10/30 with 30 primary, which I recommend for equal exposure counts with MC3.6. Or pick a lower
   ladder to limit style damage. No checkpoint is chosen from results.
3. **Style risk:** accept that terse plain-text targets may shift style in both arms. The pilot measures this through
   B-relative damage and the style flags. Removing it would need rewritten or model-authored targets, which this
   assignment excludes.
4. **Rehearsal row:** `algebra/846:Oct` has no derivation. One engineering derivation under the deriver protocol, or
   another worked row outside the cohort, is needed; its adapter is discarded.

**Smallest next action.** Once the target, loss and balance rule are accepted, write the focused dev-spec RED tests
against the retained entry points before any trainer change:

- `mc36lib.check_row` (the Choice 1 layout guard) refuses a worked row.
- `mc36lib.masks` and `substitute` know only value and EOS spans.
- `mc36_freeze.training_order` requires exact token parity, which 4 pairs fail.
- `mc36lib.microstep` is expected to work unchanged (labels at the loss positions, per-example mean). A case should
  confirm this with the worked mask's denominator.

No dev-spec, freeze or GPU stage has been started.

## Records and packet

- **Work root:** `/home/lizhao.1337/bencheval-math-mc37-feasibility-20261019`, read-only on both dev boxes. It holds:
  - `scripts/mc37_feasibility.py` (`f120f239`);
  - `feasibility.json` (`9a5c3fce`): hashes, spans, flags and v3 verdicts per row, the pair differences, the aggregate
    and the B layout;
  - `review.json` (`a841d0aa`): the 24 verdicts, bound to the derivation digests;
  - the logs.
- **Records:** `bencheval-mc37-feasibility-records-20261019`, read-only on both dev boxes. It holds `RUN-LOG.md`
  (`2216f5fc`), with the exact reproduction command, and `tools/`.
- **Packet:** `/home/lizhao.1337/bencheval-math-mc37-feasibility-20261019-packet.tar.gz`, on both dev boxes in mode 444:
  - SHA-256 `98ab6c840750dcc4d78dd07d542bbe01f92338750929176e2067358bbb850f79`;
  - 11 members, 21,711 bytes.

  A fresh `mc2lib.read_packet` read is byte-identical to the disk.
