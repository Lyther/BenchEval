# Snapshot math calibration: MC3.4-B remaining items (1c, 5e, 7c) — 2026-10-18

Status: **accepted** in the [MC3.5 acceptance record](math-calibration-mc35-acceptance-20261018.md).
These are the three B items assigned in the
[MC3.4 rulings](math-calibration-mc34-review-rulings-20261016.md). Each was specified first by a separate dev-spec
writer on its own check copy, then fixed. Only CPU work took place: tokenizers were loaded, but no weights, forward
passes, reservation, review or fresh-question reads.

## What changed

**7c, Choice 1 rows.**

- `encode_final` renders `FINAL: <canonical integer>` with the native template.
- It records the generation prefix and the conditional prefix (prefix + M) separately, plus explicit marker, value and
  loss positions. The loss covers V and the first EOS, and the denominator is n + 1.
- It refuses boundary, marker, terminator or non-canonical-target drift.
- The v3 ledger computes parity on these rows and states a `Choice 1…` basis together with its serialization identity.
- The P0 anchor and the legacy path are unchanged.
- On the real packets, the v3 CLI reproduces D's census: 162 parity-feasible parents, 157 eligible new, and cyclic
  orders 103/121/41. The old basis gave 163.

**1c, `resolved_excluded`.**

- A `development use` decision, per mention or as a manual record, excludes its parent. It must cite an inventory
  record that names that parent.
- In the reservation, an excluded parent consumes its slot, admission continues without a replacement, and its
  sibling closure is excluded. An unresolved flag still halts.
- Each ledger attempt keeps byte copies of its manual file and inventories, recorded in `result.json`. A later
  attempt must keep every earlier decision unchanged and keeps every earlier inventory item. Deleting evidence
  therefore cannot clear a parent.

**5e, transcripts and use-based classification.**

- A new `transcripts` scanner mode streams the pinned roots event by event, with no size skip:
  - JSONL lines, with any bytes after the last newline counted as post-cutoff and not scanned;
  - Markdown blocks between `---` lines;
  - otherwise the whole file.
- The ledger refuses another workstation or root list, and any unreadable in-scope transcript.
- On every surface, every record that names parents is a discovery hit. A record labelled mechanical is included;
  parent counts clear nothing.
- Hits are cleared only by:
  - an exact per-mention decision, which for transcript events cites the event and evidence;
  - or a content decision for a verified producer or duplicated bytes.

## Checks

The final run (r4) ran on dev-box-gpu, with CUDA hidden, on the packet's code bytes:

| Suite | Result |
|---|---|
| 7c spec | 13/13, including the real CLI census |
| 7c anti-cheat | 14/15 faults killed; 10/10 satisfiable |
| 1c spec, function and CLI | 18/18 and 7/7 |
| 1c anti-cheat | 21/21 killed |
| 5e spec, adapted | 18/18 |
| 5e probe | 13/14 killed; 16/16 satisfiable |
| B1 gate spec, adapted | 23/23; probe 8/8 |
| B1 review spec, function (adapted) and CLI | 24/24 and 20/20; anti-cheat killed |
| Existing suites, history snapshot test | 34/34 and 1/1; locally 7/8, the 8th needing the dev-box source packet |
| MC3.2 contract | passes; anti-cheat killed |

**Probe survivors.** Each is masked by a correct fix, and both were killed on the accepted code:

- The 5e "unchecked roots" flaw hands its check to the real pin check.
- The 7c census rewrite writes back the true census.

**Adaptations.**

- *Fixtures:* the earlier specs gained the pinned transcript fields, and `test_mc23_ledger`'s real-scan fixture
  clears mechanical-labelled records by test-only content decisions.
- *One oracle reconciliation:* the 5e spec's "development use does not clear" subcase now counts the parent as
  `resolved_excluded` (Ruling 3) rather than withheld. Unadapted, that is the only failure, 17/18.

The diffs are in the packet.

## Transcript inventory pinned for C

There are 31 roots on workstation `KRHW1CJW23`: Ruling 4's four locations plus 27 explicitly identified BenchEval
session artifacts. Each has its reason in `transcript-roots.json`.

**Additional roots:**

- this peer#2 Claude session, its subagents, tool results and task outputs;
- the supplied session's tool results;
- a second BenchEval Cursor session;
- 17 BenchEval Codex sessions with math-calibration content, including peer#3's;
- the Factory Droid sessions described below;
- the Claude file-history of the three BenchEval sessions;
- Cursor's BenchEval workspace state.

**Screened out, with counts or reasons:**

- 36 BenchEval Codex sessions with no math-calibration keyword or parent ID;
- Claude session `51e587da`;
- 22 Cursor sessions;
- Gemini and Kilo;
- two cross-project stores (Codex's thread index and Cursor's global state). Their BenchEval sessions are covered by
  the session files themselves.

**Research cache.** The workstation research cache (`~/.cache/bencheval-review`) is not a declared surface. Its only
mentions of eligible-pool parents outside copied packets are two parents in non-mechanical records. C carries both
as exploration-ledger records in the manual-history file, with their evidence retained.

## Process note

Partway through, this Claude session hit its usage limit. A Factory Droid session continued as peer#2 from the
handoff files, from 16:40 to 17:38 on 10-16. It implemented the scanner, ran three test rounds and identified more
stores; its sessions are now transcript roots.

The three spec writers' transcripts stop at about 16:10, but their files show the work continued until 17:26. That
work used only synthetic fixtures (parents 90000+), so the missing transcript tail holds no history evidence.

## Packet

`/home/lizhao.1337/bencheval-mc34b2-admission-fix-20261018-packet.tar.gz` is on both dev boxes, mode 444:

- SHA-256 `c53ae53c443a37b7870199a2394cd9248eb473318298674302da5b9ada768db9`;
- 60 members: code, tests, adaptations, round 4 logs, the run script, the fix log, the root reasons and
  `evidence.json` (`7384a757`).

Read it with `mc2lib.read_packet(path, digest, "")`.
