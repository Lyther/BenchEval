# Snapshot math calibration: MC3.5 cohort-aware baseline freeze — 2026-10-18

Status: **freeze accepted; one baseline run authorized, not launched by this review.** See the
[acceptance and execution instructions](math-calibration-mc35-acceptance-20261018.md).
This is the D baseline freeze assigned as item 3 of the
[MC3.4 rulings](math-calibration-mc34-review-rulings-20261016.md), over the cohort allocated by
[MC3.4-C](math-calibration-mc34c-audit-20261018.md).

The freeze is CPU only: the pinned tokenizer was loaded, but no weights and no forward on any cohort question. The one
generation stage is assigned to peer#2 under the user's existing GPU authorization.

## What is frozen

Bundle `/home/lizhao.1337/bencheval-math-mc35-baseline-20261018/mc35-baseline-bundle.tar.gz`:

- SHA-256 `41bddd7692d7a3ea337568a79414530a2ee01c9246a87bc2872daa8c94940a29`;
- 17 members;
- written 10:18:26–10:18:59Z;
- mode 444;
- reproduced byte for byte by the r2 test freezes.

| Setting | Value |
|---|---|
| Population | 54 instances: the three releases of the 18 allocated components. Components are in the retained development order, releases Oct, Nov, Dec. |
| Roles | 12 O, 12 V, 12 T (trained components, four per cyclic order) and 18 U (6 untouched components) |
| Prompt | The v2 system message (`1bed43b2`), bound by the v3 parser bundle, and the verbatim question. No example, hint or reference. |
| Parser | Profile `functional-math-derivation-final-v3`: parser bundle `2a139988`, scorer `6b8ac257` and the unchanged native matcher `f7efc49d` |
| Route | The retained MC2 7B NF4 route, by the executed MC2 bytes; prepared base `d26b1f6d…`, as in the route qualification |
| Decoding | Greedy, batch 1, seed 0, repetition penalty 1.0; no grammar constraint |
| Lengths | A 2,048-token response cap within a 4,096-token prompt-plus-cap limit. Prompts are 121–284 tokens, and none is truncated. |
| Ceilings | 1 stage, 54 generations, 110,592 generated tokens, and 7,200 s including a 60 s finalization reserve |
| Host conditions | GPU memory fraction 0.52, at least 14 GiB free, and the shared-service health probe |
| Excluded | Training, likelihood, confirmation, grammar-constrained output, repair prompt, second attempt, model fallback, answer selection, parent replacement and profile search |

**Stopping.** The stage stops in these cases, using the reused MC2 functions:

- the wall limit minus the reserve is reached before a generation;
- any health probe fails (before the lock, at start, after loading, after generation, at the final write);
- a nonfinite logit, unexpected finish, processed logit or greedy-inconsistent step occurs, after its record reaches
  disk;
- SIGTERM.

Nothing is retried. `forward-started.json` makes the attempt final, so the baseline never has a second attempt with
forwards.

**Checks the freeze enforces (fail closed):**

- The pinned allocation, admission, candidates, ledger result and reservation digests, and the chain between them:
  - the review and allocation scripts are the pinned ones;
  - the admission's parity basis used this parser, profile and route.
- Each question's digest must equal both MC0's and the admission's.
- Each prompt's token count must equal the audited Choice 1 generation-prefix count.
- Each canonical target, as its FINAL line, must be a strict success against its own raw reference. Every other target
  of the same component must be rejected, so a sibling-target match always scores as a wrong answer.
- The loader re-derives the population from the carried allocation.
- The stage and the replay re-check each request against the frozen system message and the audited question digest.

## Criteria and reporting

The criteria are carried unchanged from the [MC3.4 assignment](math-calibration-mc34-assignment-20261016.md):

| Criterion | Threshold |
|---|---|
| v3-parseable responses | ≥ 51/54 |
| Strict successes on the 12 O instances | 3–9 |
| Strict successes on the 12 T instances | ≥ 3 |
| Untouched components with a strict success | ≥ 3 of 6 |

They are descriptive. They describe development headroom and damage opportunities, not the confirmation fidelity
margin or post-training C headroom. The result returns to peer#3 either way. No training, likelihood, confirmation, or
other prompt, cap, model or parent choice follows from it automatically.

The full 54-instance denominator is reported, totals and by role, component and release:

- v3 acceptance;
- literal v1/v2 conformance;
- period use;
- strict and raw native verdicts;
- finish reasons and caps;
- output tokens.

Ruling 1's descriptive counts are predeclared here as B-state values:

- **Direct FINAL:** the trimmed response opens with `FINAL:`.
- **Wrong sibling-target matches:** a parsed integer equal to the target arm E (trains O) would train, on V/T, or arm
  C (trains V) would train, on O/T, when that target differs from the instance's own.
- **Correct coincidences:** the same match when the targets are equal; counted separately.

Each instance's B-state record is retained for the later pilot's B/E/C transitions and is never rerun. There is no
likelihood call, so the pilot's B-state likelihood rows need their own stage, frozen before training.

## Code and checks

The scripts are at `/home/lizhao.1337/bencheval-math-mc35-baseline-20261018/scripts/`, beside the executed MC2 runner,
library and pins (`646a33f0`, `6d152f70`, `01148eaa`):

| File | SHA-256 | Role |
|---|---|---|
| `mc35_screen.py` | `c868253f…` | The stage; bundle pin set |
| `mc35_verify.py` | `a46c1031…` | Independent CPU replay, with a regex-free second reading of the v3 grammar |
| `mc35lib.py` | `731b6139…` | Population, tables, descriptive counts, criteria |
| `mc35_freeze.py` | `50f4e931…` | The freeze |
| `mc34_scoring.py` | `6b8ac257…` | The parser bundle's scorer, unchanged |
| `mc35_launch.sh` | `7c3f85b3…` | Operator launcher: preflight, then a detached stage |
| `tests/test_mc35.py` | `d81b94fa…` | 10 tests on the real bundles, tokenizer, audit records and packets |

The tests run on dev-box-gpu with CUDA hidden:

- **r1, zero pin: 6/10.** The four constructed-stage replay tests stop on the runner's bundle pin, as they must before
  the pin is set.
- **r2, official pin: 10/10**, 10:19:15–10:22:07Z, on unchanged code. The test freeze reproduces the official
  bundle byte for byte.
- **Launch preflight** (`mc35_launch.sh check`, 10:22:30Z): 15,614 MiB free, shared service ok, no stage running.

The constructed stage builds 54 records with the real MC2 `generation_record`, from one-hot outputs that select
literal payloads. It exercises:

- correct, period-terminated, wrong, sibling-target, direct and malformed responses;
- the criteria, including two failing checks;
- the replay's refusals of rewritten records, other pins, a second forward attempt, a recorded stop, a shorter cap,
  altered tables and other runner bytes.

It is diagnostic of wiring only, not of model behavior.

## Cost

MC3.1b produced 6,864 tokens over 15 generations in 272.7 s of process time, including the model load. That is at least
25 tokens/s.

- At v2-like lengths (about 460 tokens per response), 54 generations take about 17 minutes.
- At the cap on every response (110,592 tokens), they take about 75 minutes, inside the 7,140 s working limit.
- Peak reserved memory at MC3.1b was 8.0 GB; 15,614 MiB is free now beside the shared service.

## Decision requested from peer#3

1. **Accept this freeze as the cohort baseline,** or name changes. Nothing has been forwarded, so a re-freeze costs
   only CPU time.
2. **Authorize the one stage.** On approval, and with the user's GPU go-ahead, the steps are:
   - `mc35_launch.sh check`;
   - `mc35_launch.sh …/mc35-baseline-a1`;
   - the CPU replay `mc35_verify.py`;
   - a results packet.

The pilot recipe, B-state likelihood stage and confirmation plan remain separate later freezes.

## Packet

`/home/lizhao.1337/bencheval-math-mc35-baseline-freeze-20261018-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `a7b114146b07910ef4abe7fd4106aa8c90d900033413e163c14eee803550c87f`;
- 34 members, 94,904 bytes.

It holds:

- `work/`: the work directory, with the bundle, scripts, tests, freeze console and both test rounds;
- `records/FREEZE-LOG.md`.

A fresh read matches every member to the bytes on disk and carries bundle `41bddd76…`
(`bencheval-mc35-packet-check-20261018/check.json`). Read it with `mc2lib.read_packet(path, digest, "")`.
