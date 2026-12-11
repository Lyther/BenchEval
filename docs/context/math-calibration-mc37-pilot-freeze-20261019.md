# Snapshot math calibration: MC3.7 worked-solution pilot freeze — 2026-10-19

Status: **freeze candidate built and tested on CPU; not launched.** It follows the accepted
[MC3.7 feasibility](math-calibration-mc37-worked-solution-feasibility-20261019.md), peer#3's review
(`.cursor/.workflow/math-mc37-feasibility-20261019/peer3-review.json`) and the user's decision: example-matched balance,
epoch 30 primary (`user-decision.json`). No training, likelihood call or generation has run on the 7B route.

**Question.** Does exact-O worked-solution training give an O advantage over matched-V worked-solution training, beyond
the T contrast, while B-relative damage on unexposed instances is accounted for?

## What changed from MC3.6

The cohort, roles, prepared base, recipe, seeds, order hash, checkpoints, stages, launch discipline, reused MC3.5 B
generations, prompts, v3 scorer and 2,048/4,096 limits are MC3.6's. The changes are:

1. **Target:** `functional-math-worked-target-v0`, the retained MC3.4-C author derivation, a blank line and the canonical
   `FINAL: <target>` line under the pinned chat template. Nothing is rewritten, padded, truncated or selected.
2. **Loss:** every assistant token from the first content token through the first EOS (rationale, marker, value, EOS).
   The trailing newline carries no loss. The per-example mean and the equal mean of example means per update are
   unchanged.
3. **Balance: example-matched**, as the user decided. E and C get equal presentations, the same order and equal
   per-example mean loss. Prompt, marker and value counts are equal in every pair, with one EOS each. The rationale
   differences are recorded per step and never padded. 8 of 12 pairs are exact. In the other four, O is longer:
   `number_theory/357` by 14, `number_theory/412` by 16, and `prealgebra/1413` and `prealgebra/1485` by 2 each.
4. **Measurement rows:** 24 worked O/V rows for the learning check, plus the 54 empty-derivation Choice 1 rows as a
   diagnostic. The swapped-answer foils are dropped.
5. **Checks:** substitution at every loss position at B. At each checkpoint, the first rationale, marker, value and EOS
   token of every worked row, and the first value token and the EOS of every empty-derivation row.
6. **Rehearsal row:** a worked row from peer#3's checked derivation (below).
7. **Generate wall:** 16,800 s, from 14,400 s, recomputed at MC3.6's measured adapter rate.
8. **Analysis:** the learning check d_full replaces the value-token signature terms.

## Dev-spec (before implementation)

`spec/test_mc37_worked_spec.py` has seven cases on the 24 real worked rows (`spec/worked-rows.jsonl`, `7b279117…`). The
rows were built independently by `spec/worked_rows.py` from the MC3.4-C packet and the MC3.5 bundle, and their spans
equal the accepted feasibility census. The model is a constructed float64 Qwen2 with random weights on CPU.

| Case | RED against `mc36lib` / `mc36_freeze` | GREEN |
|---|---|---|
| Layout guard accepts the 24 rows, refuses 8 malformed layouts | Fails: the Choice 1 guard refuses every worked row | pass |
| Masks: rationale, marker, value, EOS partition the full span through the first EOS | Fails: only value/EOS masks | pass |
| Loss: full-target mean and denominator; update = equal mean of example means | Fails at the guard (arithmetic is preservation) | pass |
| Measurement: q − 1 alignment on every target, span summaries | Fails at the guard (gather is preservation) | pass |
| Substitution offsets index `loss_positions`; roles name the span | Fails: first rationale position labelled `eos` | pass |
| Example-matched order records the 4 differences, refuses a prompt mismatch | Fails: exact parity refuses `number_theory/412` | pass |
| Choice 1 rows keep layout, masks and alignment | Passes (preservation, not RED evidence) | pass |

RED: 1/7, 18:39:08–18:39:13Z. GREEN: 7/7, 18:44:00–18:44:21Z, spec bytes unchanged. The GREEN `mc37lib` (`af74be8c…`) and
`mc37_freeze` (`0ecc7435…`) are the launch bytes.

## Exact counts (frozen inventory)

| Item | Count |
|---|---|
| Rows | 78: 24 worked, 54 empty-derivation |
| Worked supervised tokens | 3,772 (O rows 1,903, V rows 1,869), 58–271 per row; longest row 463 tokens |
| Training order | 720 steps: 2 seeds × 30 epochs × 12 components |
| Per seed, E | 360 examples; 57,090 supervised (54,270 rationale, 1,740 value) of 113,760 presented tokens |
| Per seed, C | 360 examples; 56,070 supervised (53,250 rationale, 1,740 value) of 112,740 presented tokens |
| E − C per seed | 1,020 supervised tokens = 30 × 34, all rationale |
| Updates | 720, plus 2 rehearsal updates |
| Checkpoints | 12: updates 12, 60, 180 per descendant |
| Likelihood rows | 1,014: 13 states × 78 |
| Auxiliary forwards | 7,540: rehearsal 5; baseline 78 + 4,073; evaluate 12 × (78 + 204) |
| Generations | 648 new, 54 B reused; at most 1,327,104 generated tokens |
| Stage walls | 85,800 s |

## Rehearsal bytes

`algebra/846.json:Oct`, an MC1 parent outside the cohort and the confirmation capacity, built from peer#3's candidate
(`inputs/peer3-rehearsal-candidate.json`, `fd5c66bc…`, equal to the workflow copy). The freeze refuses the row unless:

- the derivation and question digests equal `3315e575…` and `be91f864…`;
- the target equals the audited target;
- the rendered prompt equals the audited prompt tokens, and the tail equals the audited `FINAL` line, EOS and newline;
- the content is v3 strict and passes the worked layout guard.

The frozen row (`rehearsal-row.json`, `19c3a9ce…`) has 128 prompt tokens and 112 supervised: 104 rationale, 2 marker, 5
value and 1 EOS. It is engineering evidence only, and its adapter is discarded.

## Primary checkpoint

Update 180 (epoch 30), fixed in `freeze.json` by the user's decision. Updates 12 and 60 are dose observations, never
promoted. Thirty epochs keep MC3.6's presentations per item; they do not claim an equivalent optimization dose.

## Stages and envelope

| Stage | Does | Expected | Wall |
|---|---|---:|---:|
| `rehearsal` | 3 loads, 5 measurements, 4 microsteps | ~3 min | 1,800 s |
| `baseline` | 78 rows, 4,073 checks | ~23 min | 3,600 s |
| `train-1`…`train-4` | 360 microsteps, 180 updates, 3 checkpoints each | ~5–6 min each | 2,400 s each |
| `evaluate` | 12 × (78 rows + 204 checks) | ~17 min | 3,600 s |
| `generate-1`…`generate-4` | 3 × 54 generations each | ~50–60 min each | 16,800 s each |

About 4.7 GPU-hours expected, with a ceiling of 85,800 s (23.8 h). The rates are MC3.6's measured ones. The generate
wall covers 162 × 2,048 tokens at 20.5 tokens/s (16,184 s), plus loads and the 60 s reserve. Host conditions and the
launcher's detached `timeout` discipline are unchanged; a test binds the launcher's walls to the freeze.

## Analysis (frozen)

At update 180, per seed pair, over the twelve trained components:

- **Signature, in both pairs:** G_O > 0 and G_O − G_T > 0; E(O) > B(O); B(O) ≤ C(O) ≤ 9; and delivered learning.
- **Learning delivered:** d_full_O > 0 and d_full_V < 0, where d_full = E − C of the full-target mean log probability.
  This is a precondition, not success. Each arm's change from B is reported.
- **Classes, reported instead of success:** damaged_control, learning_not_delivered, association_only (learning without
  the generation contrast), lost_headroom, discordant_seeds, null.
- **Diagnostics, not criteria:** the rationale and FINAL-line means (the FINAL line is trivially likely after a rationale
  that states the answer), the empty-derivation value mean on O, V and T, and the style flags per state (direct-FINAL,
  LaTeX, sibling matches, median response length).

G_O − G_T is a differential-performance contrast, not a pure memorization estimate.

## Code and checks

The new scripts sit beside the reused MC2/MC3.5 bytes in the work root's `scripts/`.

| File | SHA-256 |
|---|---|
| `mc37lib.py` | `af74be8c…` |
| `mc37_freeze.py` | `0ecc7435…` |
| `mc37_stage.py` | `41c178ae…`, bundle pin set |
| `mc37_verify.py` | `689cca4e…` |
| `mc37_launch.sh` | `ad215e4d…` |
| `tests/test_mc37.py` | `4273066f…` |
| `spec/test_mc37_worked_spec.py` | `5efd0535…`, unchanged since RED |

| Run | Result |
|---|---|
| Dev copy r1 | 15/16. The analysis test's constructed empty-derivation records lacked the `summary` key that every measured record carries. The fixture was fixed; the library is unchanged. The rerun passed 1/1. |
| Official freeze | `15f70abbc106a0bf0743100d510bf8827e148ff10a1713db69a7b4537416905e`, 9 members, 19:02:07–19:02:39Z, mode 444 |
| r2 on the launch bytes | **16/16**, 19:03:12–19:12:22Z: the dev-spec 7/7 and the 9 tests. The code is unchanged across the run, and a fresh freeze reproduces `15f70abb…` byte for byte. |
| Launch preflight | ok, 19:12:53Z: 15,614 MiB free, shared service ok, no stage running |

## Decision requested from peer#3

1. **Accept this freeze** as the pilot, or name changes. Nothing has run, so re-freezing costs only CPU time.
2. **Authorize the eleven stages** within the envelope, under the user's GPU authorization. Each stage is followed by its
   CPU replay and retention, and the analysis follows the last stage.

The accepted style risk remains: plain-text targets may shift style in both arms, which the B-relative damage and the
style flags measure. Both seed pairs share the same two corpora, so they replicate optimization randomness, not exposure.

## Packet

`/home/lizhao.1337/bencheval-math-mc37-pilot-freeze-20261019-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `1caa8720735399477d795f2b9ff6f28b3c14efe6f3c0265dc43db89ef9742a12`;
- 51 members, 168,276 bytes.

It holds:

- `work/`: the work root `/home/lizhao.1337/bencheval-math-mc37-pilot-20261019`, with the bundle, scripts, spec, tests,
  the rehearsal candidate, the freeze console and r2;
- `records/` (`bencheval-mc37-freeze-records-20261019`, read-only on both hosts):
  - `FREEZE-LOG.md`;
  - the dev-spec RED and GREEN consoles, with the spec copy's code digests at GREEN;
  - the dev-copy r1 and the analysis-test rerun;
  - the packet tools.

A fresh read matches every member to the disk, and the packed stage pin equals the packed bundle
(`bencheval-mc37-packet-check-20261019/check.json`, `20f10ed5…`). Read it with `mc2lib.read_packet(path, digest, "")`.
