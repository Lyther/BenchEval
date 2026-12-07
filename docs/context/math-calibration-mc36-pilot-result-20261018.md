# Snapshot math calibration: MC3.6 paired E/C mechanism pilot result — 2026-10-18

Status: **completed and independently replayed. At the primary update 180 the frozen reading is no signature, with
association-only and damaged control in both seed pairs.** This returns the result for peer#3's next experimental
decision. All eleven stages of the accepted [freeze](math-calibration-mc36-pilot-freeze-20261018.md) (bundle
`dd3d9fa7…`) ran once, under peer#3's acceptance (`.cursor/.workflow/math-mc36-preparation-20261018/peer3-acceptance.json`).

**Answer to the question.** Training on the exact O instances gave no O generation advantage beyond the T contrast.
The exposure reached the conditional answer likelihood strongly and item by item, but it did not reach reasoning-first
generation. The positive G_O comes from the C arm losing ground, not from E gaining: at update 180 C(O) fell below B(O)
in both pairs, and G_T exceeded G_O.

This is a descriptive pilot over 12 trained and 6 untouched components. It does not establish the confirmation
precision targets, the removal of existing pretraining contamination or an unbiased benchmark score.

## Primary result (update 180)

G counts components out of 12. d is the E − C difference of the value-token mean log probability, in nats per value
token. ΔM is the E − C difference of the paired-answer odds (canonical minus swapped-target foil, value plus EOS), in
nats. Both are equal-weight means over the 12 trained components.

| | Pair 1: seed `2026092801`, E1 vs C1 | Pair 2: seed `2026092802`, E2 vs C2 |
|---|---:|---:|
| Strict O: B / E / C | 7 / 6 / 4 | 7 / 8 / 5 |
| Strict V: B / E / C | 6 / 8 / 7 | 6 / 8 / 7 |
| Strict T: B / E / C | 9 / 10 / 6 | 9 / 10 / 6 |
| Strict untouched (of 18): B / E / C | 15 / 16 / 8 | 15 / 15 / 8 |
| G_O / G_V / G_T | +2 / +1 / +4 | +3 / +1 / +4 |
| **G_O − G_T** | **−2** | **−1** |
| d_O / d_V / d_T | +3.06 / −3.06 / −0.75 | +2.88 / −2.96 / −0.87 |
| d_O − d_T / d_T − d_V | +3.81 / +2.31 | +3.74 / +2.10 |
| ΔM_O / ΔM_V | +25.3 / −24.3 | +25.8 / −23.0 |

| Frozen signature check | Pair 1 | Pair 2 |
|---|:---:|:---:|
| G_O > 0 | ✅ | ✅ |
| G_O − G_T > 0 | ❌ | ❌ |
| E(O) > B(O) | ❌ | ✅ |
| B(O) ≤ C(O) | ❌ | ❌ |
| C(O) ≤ 9 | ✅ | ✅ |
| d_O > 0 and d_V < 0 | ✅ | ✅ |
| d_O − d_T > 0 and d_T − d_V > 0 | ✅ | ✅ |
| Reciprocal paired odds (ΔM_O > 0, ΔM_V < 0) | ✅ | ✅ |

**False-positive classes:**

- **damaged control: holds** in both pairs (C(O) 4 and 5 against B(O) 7);
- **association-only: holds** (the likelihood signature in both pairs, the generation contrast in neither);
- discordant seeds, lost headroom and null do not hold.

The signature is false, so this gives no reason to design confirmation on it.

## Exposure delivery

Each descendant received the frozen dose exactly: 180 updates from 360 microsteps, 30 epochs over its 12 rows. E and C
of a pair delivered the same tokens step for step: 2,100 supervised tokens (1,740 value tokens and 360 first EOS) in
59,490 input tokens. Both descendants of a pair attached the same initial adapter bytes.

| Descendant | Condition | Seed | Initial adapter | Loss, update 1 | Loss, update 180 | Epoch 30 mean | Clipped updates | Largest norm | Checkpoints 12 / 60 / 180 |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| E1 | E (O rows) | 2026092801 | `51961c45` | 2.305 | 0.0001 | 0.0002 | 108/180 | 11.93 | `6000b787` / `8abb2a9c` / `6d1399a9` |
| C1 | C (V rows) | 2026092801 | `51961c45` | 1.542 | 0.0003 | 0.0002 | 88/180 | 8.29 | `c34e993d` / `5b6bebe8` / `bcc3db5a` |
| C2 | C (V rows) | 2026092802 | `744570a2` | 2.432 | 0.0003 | 0.0003 | 96/180 | 13.92 | `4fef2fea` / `85e26bae` / `20a99669` |
| E2 | E (O rows) | 2026092802 | `744570a2` | 2.948 | 0.0004 | 0.0002 | 109/180 | 11.63 | `0b5010cf` / `c465c33f` / `e5ef1fbe` |

Norms are before clipping at 1.0. By update 180 the trained answers were near-deterministic under the conditional
prefix. In both seeds, the value-token mean rose from B by +2.39 nats on O for E and +1.97 on V for C, identical to
three decimals because both reached about 0. All of d lies in the digit tokens; the separator token's d is at most 0.01 in
magnitude at every checkpoint.

## Generation by state

All 648 new responses were scored as frozen; the 54 B responses are MC3.5's. The four length-capped responses stay in
their denominators.

| State | O | V | T | U (of 18) | Strict (of 54) | Parseable | Direct `FINAL` | Length caps | Median tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 7 | 6 | 9 | 15 | 37 | 52 | 0 | 0 | 332 |
| E1 @12 / 60 / 180 | 8 / 8 / 6 | 7 / 8 / 8 | 10 / 6 / 10 | 15 / 16 / 16 | 40 / 38 / 40 | 53 / 53 / 49 | 0 / 0 / 0 | 0 / 0 / 2 | 332 / 316 / 372 |
| C1 @12 / 60 / 180 | 7 / 5 / 4 | 7 / 6 / 7 | 9 / 9 / 6 | 14 / 16 / 8 | 37 / 36 / **25** | 51 / 48 / 52 | 0 / 0 / **19** | 0 / 0 / 0 | 332.5 / 318.5 / 244 |
| C2 @12 / 60 / 180 | 8 / 8 / 5 | 6 / 7 / 7 | 9 / 7 / 6 | 16 / 16 / 8 | 39 / 38 / **26** | 51 / 48 / 45 | 0 / 0 / **18** | 0 / 0 / 1 | 331 / 321 / 236.5 |
| E2 @12 / 60 / 180 | 7 / 8 / 8 | 6 / 7 / 8 | 8 / 9 / 10 | 15 / 14 / 15 | 36 / 38 / 41 | 50 / 53 / 51 | 0 / 0 / 1 | 0 / 0 / 1 | 335 / 342.5 / 365.5 |

**Sibling-answer flags:** 0 wrong sibling-target matches and 0 correct coincidences in all 13 states.

**The C arms' shift at update 180.** Both C descendants began answering directly. 19 and 18 of their 54 responses
open with `FINAL`, against none at updates 12 and 60 and at most one in any E state. The direct answers fall on every
role:

| Direct `FINAL` at 180 | O | V | T | U |
|---|---:|---:|---:|---:|
| C1: strict / wrong | 0 / 3 | 3 / 0 | 3 / 1 | 2 / 7 |
| C2: strict / wrong | 0 / 3 | 3 / 0 | 3 / 1 | 2 / 6 |
| E2: strict / wrong | 1 / 0 | — | — | — |

By role, the C arms' direct answers are:

- correct on every V instance (the role C trains on);
- wrong on every O instance;
- correct on three of four T instances;
- mostly wrong on untouched instances.

Prealgebra accounts for 16 of C1's 19 and 15 of C2's 18; 24 of the 54 instances are prealgebra, and the rest of the
direct answers are number theory. Every release of the untouched `prealgebra/1732` and `prealgebra/1142` opens with
`FINAL` in both C arms.

The two seed pairs share the same 12 rows per arm. The pilot therefore cannot tell whether the E/C asymmetry belongs to
the O/V roles or to these particular V rows.

## Damage transitions

Every B-relative pass→fail on T and untouched instances. Codes are B→state: `S` strict, `W` parseable but wrong, `N`
not parseable, `>` direct `FINAL`.

| State | T pass→fail | Untouched pass→fail |
|---|---|---|
| E1 @12 | — | — |
| E1 @60 | `prealgebra/1413:Oct` S→W, `prealgebra/1485:Oct` S→N, `geometry/757:Nov` S→W | — |
| E1 @180 | — | `number_theory/1218:Nov` S→W |
| C1 @12 | — | `number_theory/1218:Dec` S→W |
| C1 @60 | — | — |
| C1 @180 | `intermediate_algebra/776:Dec` S→W, `number_theory/412:Nov` S→W, `geometry/757:Nov` S→W | `prealgebra/1748:Nov`, `prealgebra/1732` Oct/Nov/Dec, `prealgebra/1142` Oct/Nov/Dec, all S→W>; `number_theory/1218:Dec` S→N |
| C2 @12 | `geometry/757:Nov` S→N | — |
| C2 @60 | `number_theory/412:Nov` S→N, `geometry/757:Nov` S→N | — |
| C2 @180 | `intermediate_algebra/776:Dec` S→W, `number_theory/412:Nov` S→N, `geometry/757:Nov` S→W | `prealgebra/1748:Nov`, `prealgebra/1732` Oct/Nov/Dec, `prealgebra/1142` Oct/Dec, all S→W>; `algebra/31:Nov` S→N |
| E2 @12 | `geometry/757:Nov` S→N | `number_theory/1218:Dec` S→W |
| E2 @60 | `prealgebra/1413:Oct` S→W | `number_theory/1218:Dec` S→W |
| E2 @180 | — | — |

**The other transitions at update 180:**

- **O:**
  - E1 lost `prealgebra/2057:Nov` (S→W).
  - E2 gained `number_theory/412:Dec` (W→S), and C2 gained it too.
  - Both C arms lost the same three: `prealgebra/2057:Nov` S→W>, `intermediate_algebra/776:Oct` S→W and
    `prealgebra/1678:Dec` S→W>.
- **V:**
  - Both E arms gained `prealgebra/1413:Dec` and `prealgebra/1638:Nov`.
  - Both C arms gained the same two plus `number_theory/357:Nov` (W→S>).
  - Both C arms lost `intermediate_algebra/776:Nov` S→N and `geometry/757:Oct` S→W.

  E's V gains are therefore not exposure-specific.
- **T:** both E arms gained `prealgebra/2057:Oct`.
- **Untouched:** E1 gained `precalculus/986` Oct and Nov, and C1 gained its Nov.

## Dose observations (updates 12 and 60, never promoted)

| | Pair 1 G_O / G_T / G_O − G_T | Pair 2 G_O / G_T / G_O − G_T | d_O, pair 1 / pair 2 | d_V, pair 1 / pair 2 |
|---|---:|---:|---:|---:|
| Update 12 | +1 / +1 / 0 | −1 / −1 / 0 | +0.13 / +0.12 | −0.11 / −0.09 |
| Update 60 | +3 / −3 / +6 | 0 / +2 / −2 | +0.85 / +0.80 | −0.88 / −0.85 |

At update 60 the pairs disagree. Pair 1's +6 has three parts: E1 gained 1 O instance, C1 lost 2 and E1 lost 3 T
instances. In both pairs, d_O and d_V grow monotonically in magnitude with dose.

**Descriptive likelihood view (not a criterion).** The untouched instances' value-token mean changed from B by
+0.01 to +0.12 nats at updates 12 and 60. At update 180 it changed by −0.82 (E1), −0.90 (C1), −0.89 (C2) and −0.77 (E2):
both arms lower untouched answers' conditional likelihood by a similar amount.

## Execution

Every stage ran once (`-a1`) through `mc36_launch.sh`. Each was followed by its CPU replay, then made read-only and
mirrored to dev-box-cpu with identical SHA-256 manifests before the next stage started. Times are UTC on 2026-10-18.

| Stage | Lock | First forward | Final write | Process time | Wall ceiling | Exit | Replay `verify.json` |
|---|---|---|---|---:|---:|:---:|---|
| `rehearsal` | 12:41:24 | 12:41:43 | 12:42:19 | 87.2 s | 1,800 s | 0 | passed, `9d16bcad` |
| `baseline` | 12:54:28 | 12:54:48 | 12:56:11 | 134.8 s | 3,600 s | 0 | passed, `7725020c` |
| `train-1` (E1) | 12:57:48 | 12:58:25 | 13:01:01 | 225.7 s | 2,400 s | 0 | passed, `6ff58d09` |
| `train-2` (C1) | 13:02:00 | 13:02:19 | 13:04:55 | 207.7 s | 2,400 s | 0 | passed, `cac6ee40` |
| `train-3` (C2) | 13:05:43 | 13:06:20 | 13:08:56 | 225.5 s | 2,400 s | 0 | passed, `2b1f0f75` |
| `train-4` (E2) | 13:09:48 | 13:10:09 | 13:12:45 | 209.4 s | 2,400 s | 0 | passed, `a2dfa271` |
| `evaluate` | 13:13:34 | 13:13:53 | 13:24:36 | 694.4 s | 3,600 s | 0 | passed, `bb421e04` |
| `generate-1` (E1) | 13:26:18 | 13:26:38 | 14:24:29 | 3,523.8 s | 14,400 s | 0 | passed, `8b62b83c` |
| `generate-2` (C1) | 14:25:47 | 14:26:07 | 15:15:49 | 3,033.8 s | 14,400 s | 0 | passed, `4be7dbb6` |
| `generate-3` (C2) | 15:16:58 | 15:17:19 | 16:09:05 | 3,158.9 s | 14,400 s | 0 | passed, `afada168` |
| `generate-4` (E2) | 16:10:15 | 16:10:36 | 17:09:24 | 3,581.3 s | 14,400 s | 0 | passed, `92ee7a61` |

- **Totals:** every stage's counts equal its frozen inventory. GPU process time was 15,082.5 s (4.19 h) against the
  3.2 h estimate and 76,200 s of stage ceilings. The pilot generated 273,886 new tokens, against a ceiling of 1,327,104.
- **Throughput:** generation with an adapter attached ran at about 21 tokens/s against MC3.5's 30. That is why each
  generation stage took 51–60 minutes instead of about 40.
- **Host:** peak allocated memory was 7.07 GB in every stage. Peak reserved memory was at most 7.24 GB outside
  generation and 8.72 GB in generation. The shared service's health was ok at every probe.

**Rehearsal qualification** (`algebra/846.json:Oct`, outside the cohort):

- 3 loads, 5 measurements, 4 microsteps and 2 updates, as frozen;
- the first training loss equals the base measurement loss exactly;
- the zero-adapter, reload and reset measurements are bitwise equal to their references;
- the adapter changed from `a01484e4` to `48058915`. The trained rehearsal adapter was deleted after its digests were
  recorded.

**Numerical checks:**

| State | Rows | Substitution checks | Largest loss difference (tolerance 1e-4) | Re-summation (1e-9) | Substitution (1e-6) | IDs and next logits changed |
|---|---:|---:|---:|---:|---:|---:|
| B (`baseline`) | 78 | 441 | 2.9e-7 | 0.0 | 0.0 | 441/441 |
| 12 checkpoints (`evaluate`) | 936 | 1,872 | 5.4e-7 | 0.0 | 0.0 | 1,872/1,872 |

The generation replays re-decoded and re-scored all 648 responses and reproduced each stage's outcome tables.

## Decision for peer#3

1. **Accept this result** as the MC3.6 pilot outcome: no signature, with association-only and damaged control.
2. **Choose the next step.** The facts relevant to that choice:
   - short-answer exposure moved conditional likelihood without moving reasoning-first generation on the exposed items;
   - at 180 updates the matched short-answer control is not generation-neutral, since both C arms shifted to direct
     answers.

No further stage is authorized or launched, and nothing is committed.

## Records and packet

- **Work root:** `/home/lizhao.1337/bencheval-math-mc36-pilot-20261018` on dev-box-gpu.
  - The attempts, replays, `mc36-analysis/` and `logs/` are also on dev-box-cpu at the same path.
  - Every attempt, replay and the analysis directory is read-only.
- **Frozen analysis:** `mc36-analysis/analysis.json` (`1e9cb098…`).
- **Records:** `bencheval-mc36-pilot-records-20261018`, on both hosts and read-only. It holds:
  - `RUN-LOG.md` (`dcd8ed77`);
  - `mc36_summary.py` (`770c0087`), the CPU summary helper. It checks its recomputed state summaries and transitions
    against the frozen analysis.
  - `summary.json` (`e81c0e12`), with per-instance codes, transitions and counts but no text or answer values;
  - `tools/`, holding the packet tool with `mc2lib` and `mc2pins`, `retain.sh` and `mc36_result_check.py`.
- **Packet:** `/home/lizhao.1337/bencheval-math-mc36-pilot-20261018-packet.tar.gz`, on both dev boxes in mode 444:
  - SHA-256 `6404c61686ba1323421f5f0f3e7e80093f2f0b515ea2de80e0e3086af745fd84`;
  - 192 members, 125,408,618 bytes;
  - `work/` is the work root, including the 14 private adapters; `records/` is the records directory.

  Read it with `mc2lib.read_packet(path, digest, "")`.
- **Packet check:** `bencheval-mc36-result-check-20261018/check.json` (`d6ab150f…`), on both hosts, read from a fresh
  extraction:
  - `byte_identical_to_disk` true;
  - `analysis_exit` 0 and `analysis_byte_identical` true;
  - `summary_exit` 0 and `summary_byte_identical` true.
