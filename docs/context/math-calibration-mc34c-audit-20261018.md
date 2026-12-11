# Snapshot math calibration: MC3.4-C official source audit and allocation — 2026-10-18

Status: **accepted** in the [MC3.5 acceptance record](math-calibration-mc35-acceptance-20261018.md).
These are the source audit, reservation, review,
sibling closure and allocation assigned as item 2 of the
[MC3.4 rulings](math-calibration-mc34-review-rulings-20261016.md). They ran after the
[B2 checks](math-calibration-mc34b2-completion-20261018.md) passed, on the B2 code bytes.

No model weights were loaded and nothing was forwarded or trained. The pinned tokenizer was used only for the Choice 1
parity rows. No question text was read before the reservation; the review then read the reserved questions.

## Code and directories

- **Code:** the B2 fix copy plus the executed MC2 scripts, by digest:

  | File | SHA-256 |
  |---|---|
  | `mc23_history.py` | `7bba6e06…` |
  | `mc23_ledger.py` | `f3f3ef0f…` |
  | `mc23_review.py` | `dc35ede8…` |
  | `mc23_allocate.py` | `80930115…` |
  | `mc23_siblings.py` | `57167b13…` |
  | `mc2pins.py`, with `HOST_SCAN` re-pinned on 10-18 | `3cc03503…` |

- **Audit directory:** `/home/lizhao.1337/bencheval-math-mc34c-audit-20261018/` on dev-box-gpu, mirrored to
  dev-box-cpu. Both copies hold the same 109 files (manifest `c87b2938…`).
- **Timeline (UTC):**

  | Time | Step |
  |---|---|
  | 09:25 | Pins and inputs |
  | 09:26–09:32 | Inventories; the transcript cutoff was 09:28:04 |
  | 09:42 | Manual-history file and preflight |
  | 09:43:28–09:43:33 | Reservation |
  | 09:44–09:46 | Sibling scan and link decisions |
  | 09:47–09:55 | Reviews |
  | 09:56 | Admission and allocation |

## Inventories and adjudication

| Surface | Records | Errors | SHA-256 |
|---|---:|---:|---|
| dev-box-cpu | 628 | 53 | `0dec21a3…` |
| dev-box-gpu | 1,089 | 0 | `0e749338…` |
| Repository | 80 | 0 | `41fa9e67…` |
| Transcripts (31 pinned roots, 703 files, no trailing bytes) | 1,210 | 0 | `c2ef8380…` |

The manual-history file (`b19d2119…`) binds all four inventory digests. Each decision cites its rule and evidence.
All of them were fixed before the reservation, with event context shown with prose masked.

**Errors, skips and unscanned entries: 260 decisions plus 2 unscanned-home decisions.**

- **25 zip errors.** These are Inspect AI `.eval` logs from the product pilots, whose members use Zstandard, which
  the dev-box Python cannot decode. The 16 distinct archives were decoded on the workstation with the pinned scanner:
  no mention and no error.
- **28 permission errors.** These are root-owned Terminal-Bench agent session directories. A one-time, read-only
  `sudo` listing on dev-box-cpu read all 16 directories (54 files) and found no parent-pattern match. This is the
  only use of elevated rights.
- **Skips:** bytecode, dependency trees, base and adapter weights, Git stores and symlinks. The 156 commits reachable
  in the dev-box clones all exist in the repository surface. The generic temporary directories held no parent
  pattern (16,442 files).

**Discovery hits on the 259-parent pool: 82 content decisions, each bound to the exact bytes.**

| Decision | Contents | Evidence |
|---|---:|---|
| Verified mechanical producer | 12 | 11 are members of the pinned MC0/MC1 packets and one is the source packet's census, matched by digest |
| Deterministic enumeration or tokenization | 28 | The producing command |
| Quoted handoff | 34 | The producing event |
| Engineering fixture text | 8 | The test or fixture path |

There were no development-use decisions, so `resolved_excluded` is empty. Two parents stay withheld as unresolved
exploration-ledger records. Each had its reference value displayed during MC0 (session `ddfa1692`):

- `algebra/1022.json`, during the input build, following the MC2.3 precedent;
- `algebra/512.json`, during the reference-format exploration (event 37076).

`prealgebra/1292.json` had only enumeration, fixture and quotation mentions, so its history was cleared like any other
parent. Its MC1 sibling link is decided in the review below.

## Reservation

The ledger attempt `mc23-ledger-a1` reserved the first 24 eligible new parents in the development order, using the
Choice 1 parity basis.

| Ledger chain | Parents |
|---|---:|
| Ledger | 401 |
| Integral | 327 |
| Lexical primary | 267 |
| Response compatible | 266 |
| Valid | 265 |
| Parity feasible | 162 |
| MC0 development reserve | 5 |
| Targeted history (the two above) | 2 |
| Resolved excluded | 0 |
| **Eligible new** | **155** |
| **Reserved** | **24** |

The outputs are `result.json` `bfe65de8…` and `reservation.json` `cfa9bba8…`. The P0 anchor passed. The census
matches D's: 162 parity feasible, and 155 eligible once the two withheld parents are removed from the 157.

## Review and sibling closure

**Method.** Each batch of six parents had a separate author and reviewer. Each was an independent model subagent
with its own context. Each derived the answers to all three releases from a batch file holding only the questions. Its
instructions allowed no other file, no references, no network and no access to the other deriver's output. This was
enforced by instruction, not by a sandbox. The same subagent never both derived and reviewed a parent.

Each derivation records:

- the answer;
- the derivation, its assumptions, domain and units;
- why a solution exists and is unique;
- a witness;
- any defect.

`assemble_reviews.py` compares each answer with the published canonical integer only after both derivations exist.
Each review record cites the reservation digest and each question digest.

**Outcomes, processed in reservation order up to the first admissible allocation:**

| Positions | Parents | Outcome |
|---|---:|---|
| 1–15, 17–19 (wave 1) | 18 | 17 agree on all three releases with no defects. `prealgebra/1404.json` does not (below). |
| 16 | 1 | `prealgebra/1292.json` is linked to MC1 parent `prealgebra/1482.json`, so it is not admitted as a previously model-screened development component |
| 20 (wave 2) | 1 | `number_theory/1218.json` agrees |
| 21–24 | 4 | Reserved and not reviewed; outside the cohort |

- **`prealgebra/1404.json`.** On the Dec release, the author and the reviewer agree with each other but not with the
  published integer. It is recorded as an unresolved disagreement, so the parent is not admitted (`invalid`). Neither
  the question nor the reference was repaired. It may be a source defect; the values are in the review record.
- **Sibling links.** The mechanical scan (`siblings.json` `e383d7ec…`) gives 274 candidate links, recomputed from the
  source packet by the review. The six links touching the closure were decided (`links-a1.json` `fb5b0d46…`):
  - `prealgebra/1292`–`prealgebra/1482` is `linked`: Jaccard 1.0, with identical number-masked tokens in all three
    releases.
  - Five links that join withheld history parents to unreserved parents are `unresolved`, because no question was
    read outside the reservation. Their four components are withheld from capacity; none touches the cohort.

**Admission a1** (`admission.json` `84830a60…`, `candidates.json` `7a5cfc90…`):

- 18 representatives in 18 distinct components;
- 20 reviewed, none beyond the stop;
- conditional confirmation capacity of 130 components and 130 parents, pending semantic review, history and component
  closure.

## Allocation

`mc23-allocation-a1.json` (`236bfede…`) is feasible:

- 12 trained, four per cyclic order (Oct/Nov/Dec, Nov/Dec/Oct, Dec/Oct/Nov);
- 6 untouched;
- 0 unallocated;
- no MC1 parent;
- no T target equal to its O or V target.

| Subjects | Trained | Untouched |
|---|---:|---:|
| Prealgebra | 5 | 3 |
| Number Theory | 2 | 1 |
| Intermediate Algebra | 2 | 0 |
| Algebra | 1 | 1 |
| Counting & Probability | 1 | 0 |
| Geometry | 1 | 0 |
| Precalculus | 0 | 1 |

The cohort-aware baseline freeze over these 54 instances is
[MC3.5](math-calibration-mc35-baseline-freeze-20261018.md).

## Notes

- **Reviews by model subagents.** The independent derivations are model subagents, not human mathematicians.
  Agreement of two independent derivations with the published integer is the admission evidence. A shared failure
  mode across instances of one model family is not excluded.
- **Workstation working copies.** The review batches, which hold the question text, and the derivations were staged in
  the workstation's `/tmp/mc34c-review`. The derivations are copied byte for byte into the audit directory; the
  batches are subsets of the copied `questions-wave*.json`. The working copy is outside Git and can be deleted after
  acceptance.
- **Transcript surface.** This C session was appended after the 09:28:04 cutoff. A later audit must snapshot it again.

## Packet

`/home/lizhao.1337/bencheval-math-mc34c-audit-20261018-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `23863c4c1bf77ab8ad883982e8c1d868d681f9b411e7a44a857413b8ac8c7053`;
- 134 members, 1,316,176 bytes;
- written by the MC3.1 packet script (`bf6da0dc`).

It holds:

- `work/`: the audit directory, all 109 files;
- `records/helpers/`, the workstation adjudication helpers and notes:
  - `decide.py`, `workbench.py` and its masked rows;
  - the plan, the adjudication notes and the root-discovery notes;
  - the host-scan pins and the inventory consoles;
- `records/tools/`: the packet script and the MC2 library and pins it imports.

A fresh read matches every member to the bytes on disk (`bencheval-mc34c-packet-check-20261018/check.json`). The
records directory `bencheval-mc34c-records-20261018` is mirrored on both hosts. Read the packet with
`mc2lib.read_packet(path, digest, "")`.
