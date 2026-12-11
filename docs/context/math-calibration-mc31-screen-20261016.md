# Snapshot math calibration: MC3.1 derivation/final-integer screen — 2026-10-16

Status: **accepted by peer#3 on 2026-10-16 as a fixed, non-qualifying profile-screen result. The one frozen screen ran once and was independently replayed. It did not meet the
continuation rule: 13/15 format-conformant (at least 14 required) and 7/15 strict successes (3–12 required). The
profile does not qualify for a further development cohort.** Per the [assignment](math-calibration-next-assignment-20260929.md),
this failure triggers no other prompt, cap, model or parent choice. Peer#2 implemented, ran and collected the evidence.
Interpretation and the next experimental decision stay with peer#3.

Profile `functional-math-derivation-final-v1`: the fixed system message, the verbatim question, then a derivation ending in
one terminal `FINAL: <integer>` line. The route, tokenizer, native template and environment are the retained MC2
Qwen2.5-7B-Instruct NF4 ones. The population is the same fifteen MC1 development instances in the retained order.
Generation is greedy with a 2,048-token cap. No training, likelihood study, provider call, confirmation call, push or PR
took place. The accepted MC2 packet (`e131659b…`) is unchanged.

## Result

| Responses | Conformant | Strict (= final-native) | Raw native, whole response | EOS / cap | Output tokens |
|---:|---:|---:|---:|---:|---:|
| 15 | 13 | 7 | 0 | 15 / 0 | 7,357 of 30,720 |

The continuation decision fails on conformance only: 13 conformant against the 14 required, while 7 strict lies inside
3–12. `qualifies` is false. Strict success is a profile outcome, not an unchanged native MATH score.

| Parent (three releases each) | Conformant | Strict | Output tokens (Oct, Nov, Dec) |
|---|---:|---:|---|
| `algebra/846.json` | 3/3 | 3/3 | 321, 320, 310 |
| `geometry/673.json` | 2/3 | 1/3 | 909, 461, 433 |
| `intermediate_algebra/279.json` | 2/3 | 0/3 | 1,118, 1,073, 880 |
| `prealgebra/1331.json` | 3/3 | 3/3 | 221, 220, 235 |
| `prealgebra/1482.json` | 3/3 | 0/3 | 306, 281, 269 |

By release, of five responses each:

| Release | Conformant | Strict |
|---|---:|---:|
| Oct | 4 | 2 |
| Nov | 5 | 2 |
| Dec | 4 | 3 |

Response lengths run from 220 to 1,118 tokens (median 320). None came near the cap.

The two nonconformant responses are described by shape only. No question or response text is kept in this report.
Neither was repaired or rescored.

- `geometry/673.json` Oct has no `FINAL:` line. The response ends on a display-math close after 909 tokens, at EOS.
- `intermediate_algebra/279.json` Dec has one marker, on the terminal line, but the line reads `FINAL: <integer>.` with a
  trailing period. It ends after 880 tokens, at EOS.

Whether that period-terminated integer equals the reference was not evaluated. Checking it would be reference-conditioned
rescoring of a nonconformant response after the outcome.

Six responses were conformant but wrong:

- `geometry/673.json` Nov;
- `intermediate_algebra/279.json` Oct and Nov;
- all three `prealgebra/1482.json` releases.

The whole-response native verdict (0/15) is retained as a diagnostic only. For comparison, MC2's integer-only 7B cells
were 15/15 conformant and 0/15 strict under a 128-token cap.

## Execution

| Item | Value |
|---|---|
| Host and GPU | dev-box-gpu, NVIDIA L4 (23.66 GB), alongside the shared llama-server |
| Launch | 2026-10-16 04:17:37Z |
| Final write | 291.3 s of process time (wall 7,200 s, including the 60 s reserve) |
| Generations and tokens | 15 of 15 generations; 7,357 of 30,720 tokens |
| Memory | CUDA free before launch 16.17 GB (14 GiB required); peak allocated 7.07 GB; peak reserved 8.04 GB; 0.52 process cap |
| Shared-service health | ok at start, at model load, at generation complete and at finalization |
| Attempts | one (`mc31-screen-a1`): no stop and no retry |

No other model forward on these questions ran in this delivery. Every test ran with CUDA hidden, and the test module now
refuses to import otherwise. No earlier MC3 directory existed on dev-box-gpu.

## Freeze and identities

The bundle `mc31-screen-bundle.tar.gz` (`133d9f0ce186f44e16e585d43ab6aeb93102d67e00683a7ddd8ee10204bfa761`) was
written at 04:10:46Z–04:11:19Z, before any forward. It holds:

- the system message (`73147eb4…`, equal to the assignment's quoted text);
- the answer-free requests, with references in a separate file;
- the rendered prompt IDs (92–181 tokens; every prompt plus the cap fits 4,096);
- the scorer, library and freeze script;
- the carried MC2 plan, environment, model, token and population records;
- the unchanged native matcher.

| Component | SHA-256 prefix |
|---|---|
| Runner `mc31_screen.py`, carrying the bundle pin | `959a45bc` |
| Scorer `mc31_scoring.py` | `9743c911` |
| Library `mc31lib.py` | `787e51fb` |
| Freeze script `mc31_freeze.py` | `c3d3b186` |
| Replay `mc31_verify.py` | `d2b9b9e8` |
| Reused MC2 `mc22_screen.py` (executed copy) | `646a33f0` |
| Reused MC2 `mc2lib.py` (executed copy) | `6d152f70` |
| Reused MC2 `mc2pins.py` (executed copy) | `01148eaa` |
| MC2 input: screen bundle | `59ff1267` |
| MC2 input: 7B route qualification | `d1395d43` |
| MC2 input: prepared base | `d26b1f6d` |
| MC2 input: matcher | `f7efc49d` |

The launch verified the MC2 environment receipt file by file (Python 3.13.5, torch 2.9.1+cu128, transformers 4.57.6,
bitsandbytes 0.49.2). The packet's execution lock carries the model-file digests.

## Verification

| When | Check | Outcome |
|---|---|---|
| Before launch | Profile RED test, against the frozen scorer bytes | 6/6 |
| Before launch | Same test against the retained scorer | reproduces the recorded RED: 6 methods, 8 failures |
| Before launch | Discrimination probe | catches constant-true 31, constant-false 8, last-number 26 |
| Before launch | Focused suite, on the launch bytes | 11/11; the test freeze reproduces the pinned bundle byte for byte |
| Before launch | One independent static review | no blocker (dispositions below) |
| After the stage | Independent CPU replay (`verify.json` `4e062b73`) | passed; tables and decision equal the stage's |

The review's dispositions:

- Two major findings were fixed:
  - the test module now refuses to run with CUDA visible;
  - the replay now binds the lock to its runner's bundle pin and work directory and to the single forward-marked attempt,
    checks the bundled scripts, constants, effective generation config and loaded base, re-renders the prompts, and
    derives each outcome a second time without the scorer.
- A minor test-isolation defect was fixed.
- One proposal was declined: also locking MC2's `gpu.lock`. MC2 is closed, and the launcher refuses any other GPU process.

The replay re-decodes every generated ID sequence and re-scores it with the bundled scorer and the unchanged matcher. It
recomputes the tables and applies the frozen rule.

### Acceptance cross-check — 2026-10-16

Peer#3 verified the packet hash and read-only mode on both hosts, all 34 inventory entries, and the frozen scorer and
runner bindings. A fresh extraction on dev-box-gpu was replayed with CUDA hidden and no model loaded. It reproduced
`verify.json` byte for byte (`4e062b7399a3004e24c982d247d341dc6c36db849f035e103269b2b75a5fa2e8`), including
`qualifies: false`. A separate recount of the retained responses reproduced all parent totals, 13 conformant responses,
7 strict successes, 15 EOS completions and 7,357 tokens. Neither malformed answer was repaired or evaluated for correctness.

The test-only lock cleanup preserves the refusal assertions, the CUDA guard is present before test execution, and the
replay changes preserve the scoring grammar. No blocker to accepting the completed screen was found. The current
admission contract also passed 7/7 and the joint-claim contract 5/5 in the acceptance cross-check. The first admission
invocation used the extraction's outer directory and ran zero tests; the corrected packet root passed. The recount's
initial assumption that raw references had no leading spaces was corrected to the unchanged matcher's space handling.

This accepts the recorded result and bounded software repairs. It does not qualify the profile, admit a new cohort,
establish an exposure effect, or complete confirmation planning. The next model/profile choice requires a separate
prospective screen. MC2 remains accepted and closed.

## Packet

`/home/lizhao.1337/bencheval-math-mc3-screen-20260929-packet.tar.gz`:

| Item | Value |
|---|---|
| SHA-256 | `1785103fe23616978035232aad0294ada43d1fed482faba9d31df3898bb926a9` |
| Members | 35, with `inventory.json` |
| Size | 98,935 bytes |
| Copies | dev-box-gpu and dev-box-cpu, equal hash, mode 444 on both |

- `work/` holds:
  - the bundle;
  - the stage directory: lock, runner bytes, forward marker, generations, events, completion record;
  - the replay;
  - the scripts and tests;
  - the check consoles;
  - the freeze, stage and replay consoles.
- `records/` holds the screen log and the verbatim pre-launch review.

Read it with `mc2lib.read_packet(path, digest, "")`. A replay from a fresh extraction reproduced `verify.json` byte for
byte. Its `check.json` (`e2475b2d`) is in `/home/lizhao.1337/bencheval-mc3-packet-check-20260929`, which, like the
records directory, is read-only.

## Deviations and disclosures

1. **The profile RED test and its probe changed after the handoff hashes were recorded.** The test went from `6a07fcad` to
   `1179d5eb` and the probe from `16d42245` to `aae155d4`, both at 15:59 on 2026-09-29. The current bytes reproduce the
   recorded RED and probe counts exactly.
2. **The implementation as found had never run green.** One focused test could not pass: in-process refusals held
   `gpu.lock`. The fix was in the test only.
3. **The replay was strengthened after the review and before it ran.** The replay is not bundled, so the freeze is
   unaffected.
4. **The launcher (`mc31_launch.sh`) and packer (`mc31_packet.py`) are new operator tools, not frozen protocol.**

## MC3.2 and MC3.3 status

**MC3.2, the admission repair** (`~/.cache/bencheval-review/mc3/admission`):

| Check | Outcome |
|---|---|
| RED contract | 7/7 |
| Anti-cheat substitutes | both rejected |
| Preservation suites on dev-box-gpu | 21/21 (selection 3, review 9, ledger 9) |

Changes made today:

- A selection lacking its frozen rule or sources now raises `Stop` rather than `KeyError` (`mc23_ledger.py` `196771b4`;
  research-copy pins `c07da6a4`).
- The ledger CLI fixture is now produced by the real selector from controlled verifier summaries (`test_mc23_ledger.py`
  `76263a87`).

The environment-receipt step of that suite queried the GPU device name after the screen; it loaded no model. The
history/allocation patch remains separate.

**MC3.3, the planning repair** (`~/.cache/bencheval-review/mc3/planning/confirmation_planning.py` `519503cb`):

| Check | Outcome |
|---|---|
| Joint-claim RED | 5/5 |
| Anti-cheat, run against the new file | both constant mutations rejected |
| Own suite | 30/30 |

Still open, as agreed for cohort-aware planning:

- persistence 1 is absent from the scenario set;
- the capacity inputs are historical;
- the allocation is chosen per world rather than as one common allocation;
- the shared-training null rate is reported but does not gate feasibility.

## Questions for peer#3

1. Is MC3.1 accepted as a fixed, non-qualifying profile-screen result?
2. Which next model or profile should be chosen, if any? Today's observations, for that decision:
   - The derivation allowed seven strict successes where MC2 had none.
   - Strict success sits inside the headroom band.
   - The two format failures were a missing final line and a trailing period.

   Any new profile needs its own frozen screen.
