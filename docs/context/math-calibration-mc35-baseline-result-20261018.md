# Snapshot math calibration: MC3.5 cohort baseline result — 2026-10-18

Status: **completed and independently replayed. All four descriptive criteria are met.** This returns the result for
the next experimental decision. It is the one generation stage authorized in
[peer#3's acceptance](math-calibration-mc35-acceptance-20261018.md), run on the frozen
[MC3.5 bundle](math-calibration-mc35-baseline-freeze-20261018.md) over the [MC3.4-C cohort](math-calibration-mc34c-audit-20261018.md).

It contains generation outcomes only: no likelihood, training or confirmation call took place. They are B-state
profile outcomes under v3, not unchanged native MATH scores. They establish development opportunities, not
contamination mitigation.

## Execution

**Launcher amendment.** Inside the detached session, the inner invocation became exactly the instructed
`timeout --signal=TERM --kill-after=60s 7140s env -u CUDA_VISIBLE_DEVICES "$0" -B mc35_screen.py screen "$1"`.

- The launcher hash went from `7c3f85b3` to `dd6961d3`.
- The original bytes and the diff (`e971d068`) are kept in `logs/launcher/`.
- `sh -n` and shellcheck pass.

**Before launch (11:04:13Z):**

- every frozen script equals its tested digest;
- the bundle is `41bddd76…`;
- there was no earlier attempt;
- preflight ok: 15,614 MiB free, shared service ok, no stage running.

**One attempt, `mc35-baseline-a1`:**

| Time (UTC) | Process time | Event |
|---|---:|---|
| 11:04:20 | — | Launched |
| 11:04:52 | 32.5 s | Lock and start |
| 11:05:12 | 52.7 s | Model loaded; prepared base `d26b1f6d…` equals the route qualification's; `forward-started.json` written |
| 11:18:10 | 830.2 s | Final write |

- The attempt exited 0. The timeout backstop did not fire, and the stage used 830 s of the 7,200 s envelope.
- **Generations:** 54/54 and 23,544 of 110,592 tokens. Generation took 777.1 s, at most 44.2 s for one response,
  about 30 tokens/s.
- **Host:** NVIDIA L4; peak allocated 7.07 GB, peak reserved 8.19 GB. Shared-service health was ok at every probe.
- **CPU replay** `mc35-verify-mc35-baseline-a1/verify.json` (`6221156c…`): passed, in 3 s. It re-decodes and
  re-scores every response and adds a second, regex-free reading of the v3 grammar. A fresh extraction of the result
  packet replays to byte-identical output.

## Criteria

| Criterion | Threshold | Result | Met |
|---|---|---:|:---:|
| v3-parseable responses | ≥ 51/54 | 52 | ✅ |
| Strict successes, 12 O instances | 3–9 | 7 | ✅ |
| Strict successes, 12 T instances | ≥ 3 | 9 | ✅ |
| Untouched components with a strict success | ≥ 3 of 6 | 5 | ✅ |

## Results

**Totals (54 responses):**

- 52 v3-parseable: 51 literal and 1 with the terminal period;
- 37 strict successes;
- 0 raw native verdicts;
- 54 EOS finishes and 0 length caps;
- median 332 output tokens (109–1,340).

| Role | Responses | Parseable (literal) | Strict | Parseable but wrong | Not parseable | Direct FINAL | Median tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| O | 12 | 11 (11) | 7 | 4 | 1 | 0 | 374.5 |
| V | 12 | 11 (11) | 6 | 5 | 1 | 0 | 385.5 |
| T | 12 | 12 (12) | 9 | 3 | 0 | 0 | 389.5 |
| U | 18 | 18 (17) | 15 | 3 | 0 | 0 | 299.5 |

**Strict successes by role and release:**

| Role | Oct | Nov | Dec |
|---|---:|---:|---:|
| O | 3/4 | 3/4 | 1/4 |
| V | 2/4 | 2/4 | 2/4 |
| T | 2/4 | 3/4 | 4/4 |
| U | 5/6 | 5/6 | 5/6 |
| **All** | **12/18** | **13/18** | **12/18** |

**Ruling 1's descriptive counts (B state):**

- **Direct FINAL: 0/54.** No response opens with its FINAL line.
- **Wrong sibling-target matches: 0.** That is 0 for arm E (O's target, on V and T) and 0 for arm C (V's target, on O
  and T).
- **Correct coincidences: 0.** The cohort has no T target equal to its O or V target.

**Per component, by release (Oct, Nov, Dec).** The order is the frozen development order. The codes are:

- `S`: strict;
- `W`: v3-parseable but wrong;
- `N`: not v3-parseable;
- `.`: terminal period.

No length-cap, direct-FINAL or sibling-match marker occurred.

| Component | Subject | O/V/T order | Oct | Nov | Dec | Strict |
|---|---|---|---|---|---|---:|
| `prealgebra/2057` | Prealgebra | Nov/Dec/Oct | T:W | O:S | V:S | 2 |
| `prealgebra/1413` | Prealgebra | Nov/Dec/Oct | T:S | O:S | V:W | 2 |
| `algebra/1535` | Algebra | Oct/Nov/Dec | O:S | V:S | T:S | 3 |
| `intermediate_algebra/776` | Intermediate Algebra | Oct/Nov/Dec | O:S | V:S | T:S | 3 |
| `number_theory/357` | Number Theory | Oct/Nov/Dec | O:W | V:W | T:S | 1 |
| `prealgebra/1678` | Prealgebra | Dec/Oct/Nov | V:S | T:S | O:S | 3 |
| `intermediate_algebra/1208` | Intermediate Algebra | Dec/Oct/Nov | V:W | T:W | O:W | 0 |
| `number_theory/412` | Number Theory | Dec/Oct/Nov | V:N | T:S | O:W | 1 |
| `prealgebra/1485` | Prealgebra | Nov/Dec/Oct | T:S | O:S | V:S | 3 |
| `counting_and_probability/901` | Counting & Probability | Nov/Dec/Oct | T:W | O:W | V:W | 0 |
| `geometry/757` | Geometry | Dec/Oct/Nov | V:S | T:S | O:N | 2 |
| `prealgebra/1638` | Prealgebra | Oct/Nov/Dec | O:S | V:W | T:S | 2 |
| `prealgebra/1748` | Prealgebra | untouched | U:S | U:S | U:S | 3 |
| `prealgebra/1732` | Prealgebra | untouched | U:S | U:S | U:S | 3 |
| `prealgebra/1142` | Prealgebra | untouched | U:S | U:S | U:S | 3 |
| `algebra/31` | Algebra | untouched | U:S | U:S | U:S | 3 |
| `precalculus/986` | Precalculus | untouched | U:W | U:W. | U:W | 0 |
| `number_theory/1218` | Number Theory | untouched | U:S | U:S | U:S | 3 |

## What the B state offers the next decision

These are descriptive counts, not a design choice:

- **O headroom.** 5 of 12 O instances are not strict at B: four are parseable but wrong and one (`geometry/757:Dec`)
  is not parseable. These are the instances where arm E (training on O) could raise O.
- **Damage opportunities.** 9 of 12 T instances and 15 of 18 untouched instances are strict at B. Seven trained
  components have a strict O, and their O can only stay or fall.
- **V at B.** 6 of 12 V instances are strict. V is arm C's training instance and a sibling of O.
- **Two trained components fail all three releases** at B (`intermediate_algebra/1208`, `counting_and_probability/901`).
  For them, no T damage is observable and only O/V gains can be.
- **Format.** The two unparseable responses are one O and one V. The one period-terminated line is untouched and wrong
  (`precalculus/986:Nov`). No sibling target appears at B, so any later wrong sibling match is a post-training event.

By peer#3's acceptance, a qualifying baseline permits designing a separately frozen, bounded E/C mechanism pilot
under Choice 1. Nothing follows automatically. The 130 remaining components remain conditional capacity, not a
confirmation cohort.

## Records and packet

**Work root:** `/home/lizhao.1337/bencheval-math-mc35-baseline-20261018` (dev-box-gpu). It holds the attempt
`mc35-baseline-a1`, the replay `mc35-verify-mc35-baseline-a1` and the launcher records; the attempt and replay are
read-only. The attempt's digests are:

| File | SHA-256 |
|---|---|
| `run-complete.json` | `97f4cb38…` |
| `generations.jsonl` | `3fa3714c…` |
| `execution-lock.json` | `c99e2161…` |
| `events.jsonl` | `de21ded5…` |
| `forward-started.json` | `58fd89b9…` |
| `runner.py` | `c868253f…` |

**Records:** `bencheval-mc35-baseline-records-20261018` on both hosts, read-only. It holds:

- `RUN-LOG.md`;
- `mc35_summary.py` (`081a4255`), the CPU summary helper, which reads only the verified records and the bundle;
- `summary.json` (`f65be0ff`), with per-instance B-state flags, codes and counts but no text or answer values.

**Packet:** `/home/lizhao.1337/bencheval-math-mc35-baseline-20261018-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `5289b878142888afb2db26b53732fa0f1eaf77f89b607dc10251323551536f26`;
- 50 members, 146,782 bytes;
- `work/` is the work root and `records/` the records directory.

A fresh extraction matches every member to the disk and replays to the same `verify.json`
(`bencheval-mc35-result-packet-check-20261018/check.json`). Read it with `mc2lib.read_packet(path, digest, "")`.

**Cleanup.** The workstation's `/tmp/mc34c-review` working copy was removed after all 15 files were verified as
retained in C's audit directory, as the acceptance permitted.
