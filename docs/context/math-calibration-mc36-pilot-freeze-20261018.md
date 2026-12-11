# Snapshot math calibration: MC3.6 paired E/C mechanism pilot freeze — 2026-10-18

Status: **freeze candidate built and tested on CPU; not launched.** This is the preparation assigned in
peer#3's MC3.6 handoff (`.cursor/.workflow/math-mc36-preparation-20261018/handoff.json`). It is built over the accepted
[MC3.5 baseline](math-calibration-mc35-baseline-result-20261018.md). No training, likelihood call or generation has run
on the 7B route.

The rehearsal, baseline, train and evaluate stage bodies ran end to end on a constructed small model. The generate stage
was tested through its replay on constructed records. Its body, a loop over the reused MC3.5 generation path, first
runs in the stage itself.

**Question.** Does training on the exact O instances give an O advantage over training on the matched V instances, beyond
the T contrast, while B-relative damage on unexposed instances is accounted for?

## What is reused and what changed

The recipe, seeds, schedule, checkpoints, evaluation order, numerical checks and analysis rules are MC2.5/MC2.6's
predeclared choices (`mc24_freeze`), with no recipe or dose search. Exactly three things change:

1. **Loss: Choice 1.** Training and likelihood use the audited loss positions only: the value tokens and the first EOS.
   The marker is context and the trailing newline carries no loss. MC2.4 instead supervised everything after the prompt.
2. **Generation: the v3 profile.** The 2,048-token cap and the MC3.5 prompts, references, greedy configuration and v3
   scorer are used, bound through the MC3.5 bundle (`41bddd76…`).
3. **B state.** The accepted MC3.5 generations are reused by digest and not regenerated. Only the B likelihood rows are
   new; they are measured on the same prepared base before any training.

The cohort, roles, prepared base, prompt, scorer and limits are unchanged.

## Dev-spec (before implementation)

`spec/test_mc36_choice1_spec.py` (7 cases) checks:

- the training mask and denominator;
- newline invariance;
- the equal mean of example means;
- the q−1 alignment of the conditional likelihood;
- the separate generation and conditional prefixes;
- the O/V swapped-target foil;
- substitution offsets.

The rows are real audited Choice 1 rows (`1c0962ee…`). The model is a constructed float64 Qwen2 with random weights, and
the expected values are computed independently. Each case carries a guard that its discrimination margin exceeds the
tolerance.

| Run | Implementation | Result |
|---|---|---|
| RED | Retained entry points: `mc24lib.microstep` (`c57886eb`) and `mc22_screen.measure`/`substitute` (`646a33f0`). An adapter supplies only their row shape. | **0/7**. Each test fails at its intended assertion, after its guard passed: wrong supervised set, newline scored, wrong gradient, wrong positions, no conditional prefix, marker scored on the foil, prefix-relative offsets. |
| GREEN | `mc36lib` | **7/7**, spec bytes unchanged |

The retained adapter, optimizer, update, save, reload, row-check and agreement mechanics (`mc24lib`) are reused
unchanged; their existing checks stay valid.

## Recipe and schedule

| Setting | Bound choice |
|---|---|
| Seed pairs and order | `2026092801`, `2026092802`; descendants E1, C1, C2, E2 |
| Examples | E: the 12 trained components' O rows; C: the same components' V rows; no T or untouched training |
| Initialization | The pair's first descendant creates the LoRA under the seed and saves it; both descendants attach those bytes to a fresh base, and the digest is checked |
| Adapter | LoRA r 8, α 16, dropout 0, `q_proj`/`v_proj` |
| Optimizer | AdamW, lr 5e-5, betas (0.9, 0.999), ε 1e-8, no weight decay, clip 1.0 |
| Learning schedule | Constant, no warm-up |
| Batching | Microbatch 1, accumulation 2 |
| Length | 30 epochs, 180 updates per descendant |
| Training order | SHA-256 of seed, epoch and parent; the same order for E and C of a pair; exact prompt/value/supervised/total token parity per step |
| Checkpoints | Updates 12, 60 and **180 (primary)**; 12 and 60 are dose observations, never promoted |
| Rehearsal | `algebra/846.json:Oct` (MC1, outside the cohort and capacity). It runs 2 updates and 5 measurements, checks zero-adapter, reload and bitwise reset agreement, and checks that the first training loss equals the measured loss. The adapter is then discarded. |

## Stages and envelope

The stages run in order, each once. A stop after the first forward is final.

| Stage | Does | Wall ceiling | Expected |
|---|---|---:|---:|
| `rehearsal` | 3 loads, 5 measurements, 4 microsteps | 1,800 s | ~2 min |
| `baseline` | B likelihood: 78 rows and 441 substitution checks | 3,600 s | ~3 min |
| `train-1`…`train-4` | 360 microsteps, 180 updates and 3 saved checkpoints each | 2,400 s each | ~4 min each |
| `evaluate` | 12 checkpoints × (78 rows + 156 checks) | 3,600 s | ~12 min |
| `generate-1`…`generate-4` | 3 checkpoints × 54 generations each | 14,400 s each | ~40 min each |

The expected times come from MC3.5's measured rates: 30 tokens/s, about 14 s per response at B lengths and about 20 s
per load. The generation ceiling assumes every response reaches the 2,048-token cap at 25 tokens/s.

- **Totals:**
  - 720 updates plus 2 rehearsal updates;
  - 12 checkpoints;
  - 1,014 likelihood rows (13 states × 78);
  - 3,332 auxiliary forwards;
  - 648 new generations, with the 54 B generations reused;
  - at most 1,327,104 generated tokens.
- **GPU process time:** about 3.2 h expected, with a 21.2 h ceiling (the sum of the stage walls).
- **Host conditions:** 52% memory cap, at least 14 GiB free, health probes. There is no added concurrency and no
  eviction of the shared service.
- **Launcher:** `mc36_launch.sh` puts each stage under `timeout --signal=TERM --kill-after=60s <wall − 60 s>` inside the
  detached session. A test binds its walls to the freeze.

## Analysis (frozen)

The analysis is fixed before any pilot call, at the primary checkpoint, per seed pair.

- **Units:** the twelve trained components are the dependence units.
- **Strict contrasts:** `G_O = E(O) − C(O)`, `G_V`, `G_T` and `G_O − G_T`. Format failures stay in the denominators.
- **Transitions:** complete B-relative transitions per instance.
- **Likelihood:** value-token means give `d_O`, `d_V`, `d_T`, `d_O − d_T` and `d_T − d_V`, with changes from B and the
  separator token against the digit tokens.
- **Paired odds:** `ΔM_O = M_E(O) − M_C(O)` and `ΔM_V`, conditional on an empty derivation.
- **Flags:** direct-`FINAL` rates and sibling-target matches against B.

**Signature (MC2.6's follow-up rule), in both seed pairs:**

- G_O > 0 and G_O − G_T > 0;
- E(O) > B(O);
- B(O) ≤ C(O) ≤ 9;
- d_O > 0, d_V < 0, d_O − d_T > 0 and d_T − d_V > 0;
- reciprocal paired odds.

**False-positive classes, reported instead of success:**

- **damaged control:** C(O) < B(O);
- **association-only:** the likelihood signature holds without the generation contrast;
- **lost headroom:** C(O) > 9;
- **discordant seeds:** the two pairs' G_O signs differ;
- **null:** neither contrast appears.

A signature would be a reason to design confirmation, not acceptance.

## Code and checks

The scripts are in the work root's `scripts/`, beside the reused MC2/MC3.5 bytes (`mc22_screen`, `mc2lib`, `mc2pins`,
`mc24lib`, `mc35lib`, `mc35_verify`, `mc34_scoring`):

- `mc36lib.py`: the Choice 1 path and the analysis;
- `mc36_freeze.py`;
- `mc36_stage.py`;
- `mc36_verify.py`: the per-stage replay and the analysis mode;
- `mc36_launch.sh`;
- `tests/test_mc36.py`.

The tests run on CUDA-hidden CPU:

- freeze reproducibility and contents, and its refusals;
- stage refusals before any attempt;
- the rehearsal, baseline, train (pair sharing) and evaluate bodies, run end to end on a constructed small Qwen2 and
  replayed, with tamper refusals;
- the generate replay on constructed generation records;
- the analysis classes on literal outcomes;
- the launcher walls.

| File | SHA-256 |
|---|---|
| `mc36lib.py` | `152092d3…` |
| `mc36_freeze.py` | `37428c0c…` |
| `mc36_stage.py` | `b63438dd…`, bundle pin set |
| `mc36_verify.py` | `d8525656…` |
| `mc36_launch.sh` | `c7bde597…` |
| `tests/test_mc36.py` | `dabc7987…` |
| `spec/test_mc36_choice1_spec.py` | `d6e7fc2a…`, unchanged since RED |

| Run | Result |
|---|---|
| Dev copy r1 | 8/8 |
| Official freeze | `dd3d9fa7635544acf59ba9aec5aee8b11d98452f33387b7cf1efba81d84cbbec`, 9 members, 12:03:38–12:04:11Z, mode 444 |
| r2 on the launch bytes | **16/16**: the dev-spec 7/7 on the final `mc36lib` and the 9 tests. The code is unchanged across the run, and a fresh freeze reproduces `dd3d9fa7…` byte for byte. |
| Launch preflight | ok: 15,614 MiB free, shared service ok, no stage running |

## Decision requested from peer#3

1. **Accept this freeze** as the pilot, or name changes. Nothing has run, so re-freezing costs only CPU time.
2. **Authorize the eleven stages** within the envelope above, under the user's GPU authorization. After each stage come
   its CPU replay and retention; the analysis follows the last stage.

The main risk remains the one peer#3 named: the short target trains an answer after an empty derivation, while
generation reasons first. The pilot measures this through G, the d/ΔM contrasts and the flags, without rationale
training. The dose is MC2.5's predeclared modest one, so a null at update 180 does not exclude effects at larger doses.

## Packet

`/home/lizhao.1337/bencheval-math-mc36-pilot-freeze-20261018-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `1540337d0687ede5a52b9d0177471add77d144d2f7e42668b361400b426c791f`;
- 42 members, 125,594 bytes.

It holds:

- `work/`: the work root, with the bundle, scripts, spec, tests, the freeze console and r2;
- `records/`:
  - `FREEZE-LOG.md`;
  - the dev-spec RED and GREEN consoles, with the `mc36lib` bytes at GREEN;
  - the dev-copy r1;
  - the packet tools.

A fresh read matches every member to the disk (`bencheval-mc36-packet-check-20261018/check.json`). Read it with
`mc2lib.read_packet(path, digest, "")`.
