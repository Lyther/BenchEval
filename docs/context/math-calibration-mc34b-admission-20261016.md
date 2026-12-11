# Snapshot math calibration: MC3.4-B history and admission corrections — 2026-10-16

Status: **the delivered corrections are accepted on 2026-10-16. The three remaining items are assigned under
[peer#3's rulings](math-calibration-mc34-review-rulings-20261016.md); official admission has not run.** Packet B of the
[MC3.4 assignment](math-calibration-mc34-assignment-20261016.md) was written as dev-spec first (failing tests), then
fixed. The work used CPU only: tokenizers were loaded for token counts, and no weights, forward pass, reservation,
review or fresh-question read took place.

## Approach

Two independent dev-specs were written against the unmodified code; the fix was then checked against both:

| Spec | Rules | RED on the old code |
|---|---|---|
| `gate/` | 5a–5d, 6, 7a–7b | 16 intended failures, 7 passing controls; anti-cheat 8/8 killed |
| `review/` | 1a, 1b, 1d, 2a–2b, 3a–3d, 4a–4d | 32 intended failures, 10 passing controls; anti-cheat 13/13 killed |

Both failed only through assertions or the specified refusals, never through setup errors.

## What changed

**History halt (1a, 1b, 1d).**

- A reserved parent whose history becomes `targeted_unresolved` keeps its slot and halts admission there. The halt
  allows no skipping and no replacement, and later parents stay reserved and not reviewed.
- Admission runs only on the latest ledger attempt of its work directory. It must be given the pinned a1 reservation
  digest (`--reservation-sha256`), and the ledger must reproduce that reservation.

**Attempt binding (2a, 2b).**

- Admission attempts are `<ledger work>/mc23-admission-a<n>`, numbered without gaps, and each keeps byte copies of its
  reviews and links.
- A later attempt may add evidence or resolve a disagreement, but may not drop:
  - a review;
  - a defect;
  - a disagreement item;
  - a link decision.

**Content-bound clearance (3a–3d).**

- Every skip record carries a content fingerprint:
  - the content SHA-256 of oversized files, members and unrecognized containers;
  - the target of a link;
  - a stat-only tree digest of a skipped directory.
- Unscanned home entries carry fingerprints too.
- Skip, error and unscanned-entry adjudications are keyed on these fingerprints, so changed content needs a new
  decision.
- A review citing another question digest or reservation is invalid. Under a bound reservation, a review that cites
  nothing is also invalid.

**Development closure (4a–4d).**

- For a ledger entered through the v3 preflight, admission builds the new cohort. No MC1 parent is considered, and a
  reserved parent in any component containing an MC1 or development-reserved parent is excluded. The component may be
  joined through unreserved parents.
- Admission recomputes the sibling scan from the pinned source packet instead of trusting a supplied copy.
- Admission reports `confirmation_capacity`: eligible new parents outside the development closure and outside withheld
  components, labelled conditional.

**Inventory pinned before use (5a–5d).**

- The declared surfaces are the repository, the two dev-box hosts and a new `transcripts` surface.
- Host scans must carry the pinned home and exact roots, so a scan under an overridden `HOME` is refused.
- Containers are recognized by content, not by suffix:
  - gzip, tar (plain or gzip-compressed) and zip are opened, and their member names are scanned too;
  - bz2, xz and zstd are recorded as adjudicable `unrecognized container` skips.
- The adjudication file must list the SHA-256 of every inventory file it adjudicates.

**v3 CPU-preflight entry point (6).**

- The ledger accepts a seven-key preflight record in place of the MC2 selection. The record binds:
  - the profile `functional-math-derivation-final-v3`;
  - the 7B route;
  - the assignment `1a43bb4d…`;
  - the parser bundle `2a139988…`;
  - `qualification: none (source audit only)`.
- The ledger refuses any other profile, route or digest, a `selected` or `status` field, and the P0/P1 profiles.
- The study prompt is the v2 system message with the verbatim question. A row whose prompt plus the 2,048-token cap
  exceeds 4,096 tokens stops the ledger; nothing is truncated.
- The result records `preflight` and never `selected`. P0 must still reproduce MC0, and the legacy selection gate is
  unchanged.

**Allocation provenance (7a, 7b).**

- Allocation accepts only the `candidates.json` of an admission directory written by the pinned review. A candidates
  file with a flipped `mc1` flag, or one outside such a directory, is refused.
- The result restates the admission's parity basis and labels its capacity conditional.

## Checks against the fix

Checked on dev-box-gpu with CUDA hidden, unless marked local:

| Check | Result |
|---|---|
| Gate spec | 23/23 |
| Gate anti-cheat | 8/8 killed |
| Review spec, function level, fixture-adapted | 24/24 |
| Review spec, CLI, unchanged | 20/20 |
| Review anti-cheat | all killed |
| Existing suites: select, review, ledger, allocate, siblings | 34/34 |
| History suite | 8/8: 7 local, including the real repository scan; the source-snapshot test on dev-box-gpu |
| MC3.2 contract | passes; anti-cheat killed; 376 watched input files unchanged |

The review spec's function-level tests predate the gate rules, so their synthetic inventories failed the new 5a/5b
checks. The adaptation touches fixtures only; no assertion changed. It:

- adds the pinned home and roots to host inventories;
- appends the `transcripts` surface;
- slices one precondition list to the original three surfaces.

Two existing tests were also adjusted, again without weakening an assertion:

- `test_mc23_history`: a gzip of plain text is now scanned as text, so the "archive that fails to open" case uses a
  gzip whose content claims a tar header that does not parse. The plain-text gzip is now checked for its mention.
- `test_mc23_ledger`: its fixtures carry the new fields. The real dev-box-gpu scan is still taken, with the pinned home
  and roots substituted, to check that the ledger consumes the scanner's real records and fingerprints.

## Choices beyond the specs

- **Container errors** carry a content fingerprint, like skips, so their adjudications also bind to content.
- **Link reversal:** a later attempt may resolve an `unresolved` link but may not turn `linked` into `not linked`. A
  unit test covers this.
- **Pending audits:** while an audit is pending (a missing review or a history halt), later parents stay reserved and
  not reviewed. They are no longer marked "beyond the stop point", which would have put them outside confirmation
  prematurely.
- **Wider capacity seed:** the CLI also seeds the capacity closure with MC0-inspected and targeted-unresolved parents.
  This seed is a superset of the specified one.
- **Missing parity basis:** a ledger that states no parity basis yields an admission without one, and the allocation
  refuses that admission.

## Remaining implementation after the rulings

- **1c** implements ruling 3: the resolved-excluded history state. The delivered code still halts on any unresolved flag.
- **5e** implements ruling 4: the bounded transcripts scanner and evidence-based event classification. Until it exists, no official
  ledger can run, because `transcripts` is a required surface.
- **7c** implements ruling 2: the parity basis of the study rows. The delivered ledger states the MC2.1 direct-answer
  rows under the v2 prompt and labels that basis provisional. Under Choice 1 it becomes the `FINAL: <integer>` rows.

## Before C's one-shot reservation

1. Implement 1c, 5e and 7c from the rulings, using dev-spec then dev-fix.
2. Retain and adjudicate the check directories. Some test files name real parents as fixture text; classify those
   mentions using the retained test code and commands. Deleting a directory does not erase its recorded history.
3. Re-pin `HOST_SCAN` in a reviewed edit immediately before the official scans.
4. Take the official scans, adjudicate them, write the preflight record and run the ledger once.

## Code and packet

| Item | SHA-256 |
|---|---|
| `mc23_history.py` | `bf004ab8…` |
| `mc23_ledger.py` | `6b5ca42f…` |
| `mc23_review.py` | `e8ab2834…` |
| `mc23_allocate.py` | `40682764…` |
| `mc23_siblings.py` | `57167b13…` |
| `mc2pins.py`, which holds these pins plus `HOST_SCAN` and the MC3.4 preflight pins | `180a2d7b…` |
| Packet `/home/lizhao.1337/bencheval-mc34b-admission-fix-20261016-packet.tar.gz` (43 members; dev-box-gpu and dev-box-cpu, mode 444; read with `mc2lib.read_packet(path, digest, "")`) | `9eceed352e60e22f70a8d9164b01ebef5fc2ed70588b45317b3d7119a5bd4c2f` |

The packet holds the code, tests, the fixture adaptation and its diff, every log, `run-all.sh`, the fix log and
`evidence.json` (`ca97dc66`).
