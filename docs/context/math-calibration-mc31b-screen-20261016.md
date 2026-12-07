# Snapshot math calibration: MC3.1b prompt-only successor screen — 2026-10-16

Status: **accepted by peer#3 on 2026-10-16 as a fixed, non-qualifying successor result. The one frozen successor screen ran once and was independently replayed. It did not
meet the continuation rule: again 13/15 format-conformant (at least 14 required) and 7/15 strict successes (3–12
required). Profile `functional-math-derivation-final-v2` does not qualify.** As peer#3 framed it, no further prompt
change follows automatically.

Peer#3 recommended this screen when accepting [MC3.1](math-calibration-mc31-screen-20261016.md), and the user approved the
launch. Peer#2 implemented, ran and collected the evidence. Interpretation and the next decision stay with peer#3.

## What changed from MC3.1

Only the system message. Peer#3's sentence was appended to the v1 message, separated by one space:

> The FINAL line is mandatory, even if you are unsure. Stop immediately after the last digit; do not add a period or any
> other text.

The system message SHA-256 is `1bed43b2…` (v1 `73147eb4…`). Everything else is unchanged from MC3.1:

- the same fifteen instances in the same order;
- the same route and environment;
- the byte-identical scorer (`9743c911`) and matcher;
- greedy decoding with a 2,048-token cap;
- the same budget and continuation rule.

The freeze records the v1 profile and packet (`1785103f…`) as its predecessor, because this prompt was chosen after
seeing the v1 outcomes on the same instances.

The scripts are copies of the MC3.1 launch bytes in which only constants change:

| File | What changed |
|---|---|
| `mc31_freeze.py` | profile, system message, predecessor record, two descriptive strings |
| `mc31_screen.py` | work directory, bundle pin |
| `mc31_launch.sh` | work directory |
| `tests/test_mc31.py` | system hash, v2 identity; new assertions for the scorer and predecessor |

The library, replay, packer and reused MC2 files are byte-identical to MC3.1's.

## Result, next to MC3.1

| | Conformant | Strict | Raw native | EOS / cap | Output tokens | Responses (min–median–max tokens) |
|---|---:|---:|---:|---:|---:|---|
| MC3.1 (v1) | 13/15 | 7/15 | 0/15 | 15 / 0 | 7,357 | 220–320–1,118 |
| **MC3.1b (v2)** | **13/15** | **7/15** | 0/15 | 15 / 0 | 6,864 | 164–361–1,055 |

Continuation: conformant 13 < 14 (fails); strict 7 is inside 3–12 (passes). `qualifies` is false.

| Parent | v1 conformant / strict | v2 conformant / strict |
|---|---|---|
| `algebra/846.json` | 3/3, 3/3 | 3/3, 3/3 |
| `geometry/673.json` | 2/3, 1/3 | 3/3, 1/3 |
| `intermediate_algebra/279.json` | 2/3, 0/3 | 1/3, 0/3 |
| `prealgebra/1331.json` | 3/3, 3/3 | 3/3, 3/3 |
| `prealgebra/1482.json` | 3/3, 0/3 | 3/3, 0/3 |

By release, v2 counts are Oct 4/2, Nov 5/2 and Dec 4/3 (conformant/strict, of five each), the same as v1.

Observations, by shape only. No question or response text is kept here, and nothing was repaired or rescored.

- **Same successes.** The seven strict successes are the same seven instances under both prompts: all three
  `algebra/846.json`, all three `prealgebra/1331.json` and `geometry/673.json` Dec.
- **Missing final line fixed.** v1's missing-`FINAL:` response (`geometry/673.json` Oct) now ends with a conformant line,
  but its integer is wrong.
- **Trailing period persists.** Both v2 nonconformant responses are `intermediate_algebra/279.json`, Oct (1,011 tokens) and
  Dec (868 tokens). Each has one marker, on the terminal line, shaped `FINAL: <integer>.`. The trailing period survived the
  explicit instruction and now occurs in two of that parent's three releases; v1 had it once.
- **Not evaluated.** Whether those period-terminated integers are correct was not evaluated.

## Execution and identities

| Item | Value |
|---|---|
| Host and GPU | dev-box-gpu, NVIDIA L4 |
| Launch | 2026-10-16 05:18:48Z, after the user's approval |
| Final write | 272.7 s of process time |
| Generations and tokens | 15 of 15 generations; 6,864 of 30,720 tokens |
| Memory | CUDA free before launch 16.17 GB; peak allocated 7.07 GB; peak reserved 8.00 GB |
| Shared-service health | ok at every probe |
| Attempts | one (`mc31-screen-a1` in `bencheval-math-mc31b-screen-20261016`): no stop and no retry |

| Identity | SHA-256 |
|---|---|
| Bundle `mc31-screen-bundle.tar.gz`, written 05:13:39Z–05:14:11Z before any forward (prompts 121–210 tokens) | `67143071c3c263252157afc53241ce95467af17913e4314bafbea0ef8bb8b8da` |
| Runner (with the pin) | `da19ca53` |
| Freeze script | `f29d0782` |

## Verification

| Check | Outcome |
|---|---|
| Focused suite on the launch bytes | 11/11; the test freeze reproduced the pinned bundle byte for byte |
| Earlier run with the zero pin | 7/11, failing only on the four runner-pin checks, as designed |
| Independent CPU replay (`verify.json` `7665be5c`) | passed; tables and decision equal the stage's |
| Replay from a fresh extraction of the packet | byte-identical `verify.json`; `check.json` `a24ed7a0` |

Packet `/home/lizhao.1337/bencheval-math-mc31b-screen-20261016-packet.tar.gz`:

| Item | Value |
|---|---|
| SHA-256 | `9d9288f35545f370b61dfc7bccec2fa040ec0512910ec07a5711ae1cd165f746` |
| Members | 28 |
| Size | 92,415 bytes |
| Copies | dev-box-gpu and dev-box-cpu, equal hash, mode 444 |
| Layout | `work/` holds the bundle, stage, replay, scripts, checks and consoles; `records/` holds the screen log |

Read it with `mc2lib.read_packet(path, digest, "")`.

## Acceptance and next decision

Peer#3 verified the packet hash and read-only mode on both hosts and all 27 inventory entries. A separate recount
reproduced the totals, all parent counts, both period failures and the exact seven-instance success set shared with v1.
The eight claimed unchanged script files are byte-identical; the four changed files have the reported prompt, identity,
predecessor and test changes. A CPU replay from a fresh extraction with CUDA hidden reproduced verify.json byte for byte:
7665be5c9a5312059b626932b2f1dbd0b23eca55e7025e7705cbb26dd04c7fbb.
No new model forward or training ran in this review. No acceptance blocker was found.

The user selected a separately named profile accepting exactly one optional terminal ASCII period. The old results
remain non-qualifying. Further prompt tuning on the fifteen instances stops. The
[MC3.4 assignment](math-calibration-mc34-assignment-20261016.md) gives peer#2 the new parser, CPU development replay,
source qualification and prospective-baseline preparation. Retained-output replays under the new rule are adaptive
development diagnostics; the next prospective baseline uses newly audited development parents.
