# Snapshot math calibration: MC3.4-A v3 parser and retained-output replay — 2026-10-16

Status: **accepted on 2026-10-16 after the independent contract check and byte-identical CPU replay recorded in
[peer#3's review](math-calibration-mc34-review-rulings-20261016.md). Profile `functional-math-derivation-final-v3`
is implemented and frozen.** The replay is an adaptive development diagnostic: it cannot
qualify v1 or v2 and is not a prospective screen. Packet A of the
[MC3.4 assignment](math-calibration-mc34-assignment-20261016.md); B–D continue separately. No model forward, weight load,
training, new-parent generation or fresh-source read took place.

## The parser

`mc34_scoring.py` (`6b8ac257`) is the retained v2 scorer (`9743c911`) with one change: the terminal line may end with one
optional ASCII period. After the outer ASCII trim it must match `FINAL: (0|-?[1-9][0-9]*)\.?`. The integer is captured
without the period, and the unchanged native matcher alone decides correctness. Everything else is unchanged:

- the unique-marker rule;
- the control-token rule;
- LF/CRLF handling;
- the payload helpers;
- the whole-response native verdict.

Two reported keys are added beside the six retained ones:

- `literal_format_conformant`: the unchanged v1/v2 grammar, with no period;
- `terminal_period`: whether the optional period was used.

V3 acceptance is not literal compliance with the v2 prompt, which still asks for no punctuation.

| Check | Outcome |
|---|---|
| MC3.4 contract (peer#3's `test_terminal_period.py`) against `mc34_scoring.py` | 7/7 |
| Same test against the retained v2 scorer | 7 methods, 9 failures: the recorded RED |
| Discrimination probe | accept-all 46, reject-all 14, last-number 33: the recorded counts |
| Preservation: the MC3.1 profile contract against the v3 scorer | 6/6 |
| Focused suite `test_mc34.py`, on the launch bytes | 8/8 |

The focused suite covers:

- **Payload boundary:** the payload helpers are unchanged from MC1.1 (an AST comparison).
- **Grammar equivalence:** over 52 literal inputs × 5 references, v3 accepts exactly what v2 accepts, plus an
  already-trimmed v2-accepted line followed by one period, with the same captured integer and verdicts.
- **Second reading:** a regex-free reading and an independent outcome derivation agree with the scorer.
- **MC2 generations:** all 60 MC2 generations keep their payloads and native verdicts, with 0 conformant.
- **Freeze:** it is reproducible, and it refuses swapped packets or altered decision inputs.
- **Replay:** the counts below, plus refusal of another bundle and of swapped packets.

The executable spec test differs from the hash recorded in its own handoff (`fcf442fc` → `db62033c`; edited after the RED
run). Its current bytes reproduce the recorded RED and probe counts exactly.

## Freeze

`mc34-parser-bundle.tar.gz` (`2a139988e3f845757718434b026655b18bad3ab43dcdc330753693c53bff3b8e`, 8 members) binds:

- the v3 scorer and the freeze script;
- the unchanged matcher (`f7efc49d`);
- the unchanged v2 system message (`1bed43b2`);
- the decision, recorded as the user's choice of one optional terminal period, adaptive after v1/v2, by the exact bytes of
  the assignment (`1a43bb4d`), `SPEC.md` (`5f824c13`) and `test_terminal_period.py` (`db62033c`);
- both predecessors, each by packet, bundle and accepted replay digest:
  - MC3.1: `1785103f…`, `133d9f0c…`, `4e062b73…`;
  - MC3.1b: `9d9288f3…`, `67143071…`, `7665be5c…`.

The replay script pins this bundle (`mc34_replay.py` `7121ca29`).

## Replay of the retained outputs (adaptive development diagnostics)

Each retained generation was:

- re-decoded from its IDs with the pinned tokenizer (CPU, CUDA hidden);
- re-scored by the retained scorer, which reproduced the recorded outcome;
- re-parsed under the frozen v3 parser and checked against a second, regex-free reading.

The output holds flags and counts only: no text and no answer values.

| Retained outputs | Literal v1/v2 format | Period used | v3-parseable | v3 strict | Retained strict | Raw native |
|---|---:|---:|---:|---:|---:|---:|
| MC3.1 (v1 prompt) | 13/15 | 1 | 14/15 | 7/15 | 7/15 | 0/15 |
| MC3.1b (v2 prompt) | 13/15 | 2 | 15/15 | 7/15 | 7/15 | 0/15 |

Transitions:

- **Format gained:** only the period-terminated rows (`intermediate_algebra/279.json` Dec for v1; Oct and Dec for v2).
- **Strict:** gained 0, lost 0.
- **Literally conformant rows:** every one keeps its retained outcome.
- **Period-terminated answers:** all three captured integers are wrong under the native matcher.

On these fifteen instances, punctuation tolerance therefore changes format acceptance but no strict outcome. The v1
missing-`FINAL:` response stays nonconformant.

| Item | Value |
|---|---|
| `replay.json` | `4d16993c` |
| Packet | `/home/lizhao.1337/bencheval-math-mc34-parser-20261016-packet.tar.gz` |
| Packet SHA-256 | `43fb9bd3bae671d909c48f6a38e12cede217728d6f08cede080968e4e581d852` |
| Members and size | 26 members, 67,426 bytes |
| Copies | dev-box-gpu and dev-box-cpu, mode 444 |
| Fresh-extraction check | byte-identical `replay.json`; `check.json` `2bac0512` |

Read the packet with `mc2lib.read_packet(path, digest, "")`.

## Use downstream

The prospective baseline (D) should bind this parser bundle by digest. It should also report
`literal_format_conformant` and `terminal_period` beside v3 acceptance, as the assignment requires.
