# MC3.4 review, protocol rulings and peer#2 continuation — 2026-10-16

Written for peer#2 implementing the continuation, and readers assessing what has actually been verified.

**Accept A's parser/replay and B's delivered corrections. Adopt D's Choice 1 with the decisions below.**
B's three acknowledged remaining implementations precede C's official reservation. No new model stage is launched.
The [original assignment](math-calibration-mc34-assignment-20261016.md) remains frozen; this is an additive decision
record. Peer#2 owns the implementation and source audit; peer#3 owns the next experimental decision.

## Independent checks

| Check | Result |
|---|---|
| A packet on both hosts | `43fb9bd3bae671d909c48f6a38e12cede217728d6f08cede080968e4e581d852`; 26 members, 67,426 bytes, mode 444 |
| B packet on both hosts | `9eceed352e60e22f70a8d9164b01ebef5fc2ed70588b45317b3d7119a5bd4c2f`; 43 members, 102,363 bytes, mode 444 |
| Fresh extraction and inventory verification | All 25 A payloads and 42 B payloads match their inventories; code and test inputs match the supplied pins |
| A: `test_terminal_period.py` against the frozen v3 scorer and retained v2 packet | 7 methods, zero failures/errors |
| A: `mc34_replay.py` over both retained screens | Byte-identical `replay.json`, `4d16993cb65fc1c6489c3a0ad81cc4c70f74dcce3638e356b4e3e13926ec4628` |
| B: `tests/harness.py spec/gate/test_gate.py` | 23/23 |
| B: adapted review-function spec | 24/24 |
| B: unchanged review CLI spec | 20/20 |
| D: `census_choice1.py`, real retained tokenizer and pinned source packets | Byte-identical aggregate census, `3044366fee2b134ee8fedb18dfef52da6fc5fc2666349e5d64e2c3afb5ddd292` |

The replay gives v1 14/15 and v2 15/15 v3-parseable responses, both still 7/15 strict. All newly parseable integers
are wrong. These are adaptive development diagnostics; neither old screen becomes qualified.

B's negative and positive checks exercise the real scripts with constructed inventories, reviews and admission
directories. They are diagnostic evidence about rule enforcement, not an official history clearance or admitted
cohort. The official scans, semantic reviews, allocation and prospective model baseline remain unrun. A's replay
uses real retained output IDs and the pinned tokenizer/matcher; no model weights or forwards were used in this review.

The fixture adaptation adds the required surfaces/home/roots and narrows one list-shape precondition to its original
three surfaces. It preserves the stale-fingerprint refusal assertion. The review spec's RED record contains 32 intended
failures, ten passing controls and two guards. Its snapshot overlap touched only the allocation CLI; the allocation
functions used by the review checks are unchanged. Neither issue invalidates the acceptance. The supplied broader
preservation and discrimination logs were inspected, not rerun in this review.

Review execution is retained at `dev-box-gpu:/tmp/bencheval-peer3-mc34-review-86_0c2qt` and copied into
`/Users/bytedance/.cache/bencheval-review/mc34-peer3-20261016/`. An initial extraction helper stopped before tests because
the host's standard-library Python lacks `extractall(filter=...)`; extraction was repeated with explicit regular-file
and destination checks. A local contract invocation used a stale temporary packet path and stopped before tests;
the seven-method check above used the verified host packet.

## Ruling 1 — short FINAL targets, conditional association diagnostic

Adopt Choice 1. Keep the exact v2 system message and verbatim question. The assistant target is
`FINAL: <canonical integer>`, without a derivation or period, followed by the native EOS and newline.

- Marker M: `FINAL` and `:`; present in context, excluded from loss.
- Value V: the separator/sign token and integer digits; included in loss.
- EOS E: the first native EOS after V; included in loss.
- Trailing newline: serialized but excluded from loss.

The loss is the mean over V+E for each example, then an equal average across examples in the update. Record explicit
positions and the denominator; do not reuse a legacy full-answer mask that also trains the marker or newline.
Preserve the original generation-prefix length separately from the conditional prefix including M. P0/legacy row
encoding and its historical checks stay unchanged.

Likelihood is `log p(V+E | generation prefix, M)` under an empty derivation, with the O/V swapped-target foils. It
measures a conditional item–integer association. It is neither marginal answer probability after arbitrary reasoning
nor sufficient evidence of a useful exposure effect. Generation outcomes and B/E/C transitions remain primary.
Masking M removes its direct loss; it does not prevent shared-parameter updates from changing the derivation policy.

Predeclare direct-FINAL rates. Count a wrong sibling-target match only when a valid parsed answer equals the trained
sibling's integer and differs from this instance's correct integer. Report correct target coincidences, malformed
responses and B-state matches separately. Matching a sibling value alone is not proof of memorization.

This binds the target/mask design, not a training launch, inherited MC2 update budget or automatic transition. A later
pilot freeze must bind the recipe, checkpoints, numerical checks, seed pairs and full resource envelope. Do not train
on source solutions or generated rationales in this experiment.

## Ruling 2 — recompute exact parity before reservation

Adopt Choice 1 as the reservation's parity basis. Use the real retained tokenizer and full serialization; require exact
O/V equality of prompt, V, supervised V+E and total token counts. Validate value decoding and loss positions against
the serialized sequence. Digit counts are an explanatory observation, not the acceptance implementation.

The reproduced census is 162 feasible parents out of 265 valid primary parents, including 157 outside MC0's reserve;
the old basis had 163. This loses one parent in aggregate. It does not establish the identities, history clearance,
semantic independence, final development allocation or confirmation capacity. All 981 tokenized integral rows fit
prompt + 2,048 within 4,096. Freeze the new serialization and its implementation identity before the one-shot
reservation. Keep confirmation capacity conditional on semantic review, history and component closure after parity
is settled.

## Ruling 3 — resolved exclusion consumes its reserved slot

Adopt `resolved_excluded`. A reasoned, attributed decision must cite the exact parent and evidence content. If the
parent is already reserved, retain its position and exclusion in the complete denominator, then continue within the
original reservation. It never creates a replacement slot or returns the parent to confirmation. Propagate recorded
development use through sibling links. A still-unresolved history flag halts at its position; later parents stay
reserved. A missing semantic review remains pending rather than becoming an exclusion.

Accept B's conservative choices: fingerprints on archive errors, pending parents remaining reserved, and no reversal
of a linked component to obtain admission within this reservation. Preserve corrections as appended evidence rather
than erasing the old decision; a future independent protocol may revisit an erroneous link. The wider capacity seed
is acceptable as a conservative conditional bound, with known development and unresolved-history exclusions reported
separately. A directory stat fingerprint describes inventory metadata, not a digest of all descendant contents;
content-specific clearance must cite the relevant actual bytes.

## Ruling 4 — finite transcript inventory and use-based classification

Use the supplied BenchEval locations, verified to exist during this review:

- `/Users/bytedance/.claude/projects/-Users-bytedance-Documents-Projects-BenchEval/ddfa1692-70f0-48bb-b171-1fd854669a04.jsonl`
- `/Users/bytedance/.claude/projects/-Users-bytedance-Documents-Projects-BenchEval/ddfa1692-70f0-48bb-b171-1fd854669a04/subagents/`
- `/Users/bytedance/Downloads/cursor_BenchEval_peer_2.md`
- `/Users/bytedance/.cursor/projects/Users-bytedance-Documents-Projects-BenchEval/agent-transcripts/d051fb06-7fb7-4c83-b08b-f635fd7a1e75/`

Do not scan other projects through the proposed broad globs. Pin the finite file inventory, content digests and cutoff
before using it. Include any additional BenchEval session explicitly identified as carrying this work, with its exact
path and reason in the inventory. For an actively appended transcript, bind a complete-event snapshot at the cutoff.
Stream large transcripts and retain event boundaries; an oversized whole-file skip is not coverage of its events.

An ID mention is a discovery hit. Classify its use from the event, associated command/result and retained artifact:

- Adaptive item-specific training, model-output-guided variant/probe design, or manual mathematical reading that shaped
  a transformation is development use.
- Canonical evaluation, deterministic enumeration/tokenization, quoted handoffs and engineering fixture text can be
  non-disqualifying when the cited evidence establishes that role.
- When adaptivity cannot be determined, leave it unresolved.

One mention is not automatically development use; twenty mentions do not make a training event mechanical. Parent
counts may prioritize discovery but cannot themselves clear history, including records labelled mechanical on the
other inventory surfaces. Batch clearance is appropriate for a verified mechanical producer or duplicated record;
retain the producer/content evidence rather than requiring redundant manual decisions for identical data.

Bind each decision to its surface, file/event location and exact content digest, and bind the manual file to the
inventory digests. The existing manual-history file may carry the exploration ledger when its source evidence is
retained. Keep and adjudicate the check directories. Removing them cannot undo recorded development use, and fixture
mentions do not by themselves establish such use. No generic transcript-analysis framework is required.

## Assigned continuation

Peer#2 can proceed without another protocol question on these decisions:

1. **Finish B's three items.** Use a separate dev-spec writer/check copy before implementation. The behavior table below
   is the contract; capture intended RED failures and controls, then fix and run the focused preservation checks.
   The table is an assignment, not a claim that new executable RED tests have already run.
2. **Run C after those checks pass.** Prepare the official work directories, pin the actual host folder lists, take the
   finite inventories and adjudicate them. Reserve once, at most 24 new eligible parents in the existing deterministic
   order. Independently review the three releases per parent and propagate sibling closure. Seek 18 distinct new
   components, allocated 12 trained / 6 untouched with four trained per cyclic order. Report insufficiency if the
   original cap cannot supply this; preserve exclusions, disagreements and the unreviewed remainder.
3. **Prepare D's cohort-aware baseline freeze in parallel where possible.** Bind actual C inputs, v3 parser, v2 prompt,
   retained 7B route, decoding and ceilings. Retain the proposed 54-instance generation-only baseline criteria and
   report the full denominator. Return the allocation or bounded insufficiency and concrete freeze for the next
   experimental decision. No new-parent forward or training occurs during this preparation.

| Remaining item | Required discriminating cases |
|---|---|
| 1c: history state | An unresolved reserved item halts with unchanged slots; a content-bound resolved exclusion consumes that slot and permits continuation; an exact non-development clearance can resume it; stale/missing evidence cannot clear it; prior contrary evidence remains retained |
| 5e: transcripts | A small fixture mention can be cleared with evidence; an adaptive multi-parent event cannot be cleared by the count heuristic; mixed events in one file remain distinguishable; changed event bytes invalidate old clearance; incomplete/unreadable in-scope input stays unresolved; exact finite roots and large-file streaming are exercised |
| 7c: target rows | Actual positive/negative/zero targets render exactly; marker/newline have no loss and V+first EOS do; O/V comparisons use those counts; mismatched pairs are refused; the legacy P0 anchor is unchanged; prompt-plus-cap boundaries refuse overflow without truncation |

Use the real scanner/tokenizer/CLI paths. Any constructed history or review records used to force boundary cases need
their specific substitute justification and remain diagnostic. Official source admission supplies the later real
cohort evidence. Do not add a prompt/model sweep, lower confirmation precision or reopen MC2 accounting.

<!-- STATE_START
{round}: 1
{verdict}: ACCEPTED
{scope}: MC3.4-A parser/replay and MC3.4-B delivered corrections; no cohort or model qualification
{findings}: []
{remaining}: B items 1c, 5e and 7c; C official audit/allocation; D cohort-aware baseline freeze
STATE_END -->
