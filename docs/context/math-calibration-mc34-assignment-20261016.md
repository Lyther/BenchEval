# Math calibration: terminal punctuation and fresh-development preflight — 2026-10-16

Status: **assigned; implementation and new prospective baseline not run**.
The user selected exactly one optional terminal ASCII period in a separately
named scoring profile. Peer#2 owns implementation, independent source review
coordination and evidence delivery. Peer#3 owns scientific choices and acceptance.

MC3.1 and [MC3.1b](math-calibration-mc31b-screen-20261016.md) are accepted fixed
non-qualifying screens. Both retain 13/15 literal-format conformance and 7/15
strict successes. MC2 remains closed. No old result, scorer or archive changes.

## Decision

Use profile **functional-math-derivation-final-v3**. Preserve the exact v2
prompt, retained Qwen2.5-7B-Instruct NF4 route, native matcher and decoding.
Only the terminal-line syntax changes. After the existing outer ASCII trim:

    FINAL: (0|-?[1-9][0-9]*)\.?

Capture the canonical integer, excluding the optional U+002E period. Keep the
unique-marker and control-token rules. Decimals, repeated periods, percentages,
fractions, units, noncanonical signs/zeros, other punctuation and trailing text
remain invalid. Format and extraction must be independent of the reference.

Report v3 grammar acceptance, native correctness of the captured integer, and
the retained whole-response native verdict separately. Also retain literal
v1/v2 grammar conformance and whether a period was used. The unchanged prompt
still asks for no punctuation; v3 parsing is not literal prompt compliance.

Bind both predecessor packet identities and this adaptive development decision
in the new freeze. Replaying old outputs characterizes the parser; it cannot
retrospectively qualify v1/v2 or supply an independent prospective screen.
Do not regenerate the old fifteen instances or start another prompt/model sweep.

## Peer#2 work packets

| Packet | Deliverable | Dependency |
|---|---|---|
| **MC3.4-A — Parser and CPU replay** | New named scorer, focused checks, retained-output diagnostics and independent CPU replay | Start now |
| **MC3.4-B — History and admission preparation** | Bounded regression fixes, finite history inventory and source-only candidate ledger | Start in parallel with A |
| **MC3.4-C — Fresh source audit and allocation** | At most 24 newly reserved parents; independent derivations; component map; 18-component allocation or explicit insufficiency | After B fixes history/eligibility rules; no model outcomes |
| **MC3.4-D — Training/likelihood interface and baseline proposal** | Compare two concrete measurement/training choices; propose the generation-only baseline | Start CPU design now; final proposal uses C's cohort |

Return A as soon as complete. B–D continue independently where inputs exist.
This packet authorizes CPU work, source review and preparation. It launches no
training, likelihood forward, new-parent generation or confirmation. Existing
GPU access remains available; the next model stage needs its actual cohort and
scientific protocol bound first.

## A: implement the narrow scoring change

Use dev-feature against the prepared dev-spec:

    /Users/bytedance/Documents/Projects/BenchEval/.cursor/.workflow/math-mc34-spec-20261016/

It contains SPEC.md, test_terminal_period.py and RED evidence. The real v2
scorer produces nine intended assertion failures across seven methods, with
zero setup errors. Accept-all, reject-all and last-number counterexamples are
detected through 46, 14 and 33 assertions respectively. This is specification
evidence, not a passing new implementation.

Work in a new editable research directory. Reuse payload/native helpers and
the current generation/replay machinery. Keep the scorer API and existing
outcome keys compatible; derive additional reporting flags in replay if simpler.
Do not add a general parser framework.

Run the focused contract and relevant preservation checks. Freeze the v3
parser, then independently replay both retained screens under it with CUDA
hidden and no weights loaded. Include all rows, parent/release counts, old
literal-format flags, period use, raw-native and new strict outcomes. Label
the complete result adaptive development diagnostics. Do not select a favorable
predecessor or use known cases as the prospective continuation test.

## B: complete the existing source-history corrections

Carry forward the bounded rules in the
[MC3 assignment](math-calibration-next-assignment-20260929.md): unresolved
history retains its reservation; current contrary review takes precedence;
clearance is content-bound; sibling closure spans work directories; and the
finite evidence inventory includes the known peer-session transcripts.
No recorded development use is not a claim about clean pretraining.

Write discriminating RED tests before remaining implementation changes
(dev-spec, then dev-fix). Reuse the completed MC3.2 repairs. Do not widen this
into an archive framework or reopen accepted MC2 accounting.

The old MC2 selector selected no cell. Do not fabricate a selected record or
make that failed screen pass to unlock source work. A v3 CPU-preflight entry
point binds the approved profile choice and this assignment; it permits source
audit only and supplies no model/profile qualification.

## C: a bounded prospective development cohort

Preserve source, lexical and raw-reference acceptance rules, deterministic
development order, exclusion-only policy and complete denominators. Recompute
profile-dependent token quantities with the real retained tokenizer on CPU.

Reserve the first **at most 24 new eligible parent paths** in the existing
bencheval-functional-math-development-order-20260924-v1 order. Freeze ordering
inputs and the full reservation before reading new mathematical content.
No replacement extends the cap. Unresolved reserved items keep their slots;
the unreviewed remainder stays reserved and cannot return to confirmation.

Seek **18 representatives in distinct semantic components, all newly audited
for this batch and outside previously model-screened development components**.
Exclude the five MC1 parents and linked siblings from this prospective baseline.
This supersedes the older preference to include those five in training.
Propagate new sibling links through prior development history before reporting
remaining confirmation capacity.

Derive all three answers from each question before comparing with references.
A separate reviewer repeats the mathematics. Retain domains, existence,
uniqueness, witnesses and disagreements. Exclude unresolved/defective parents;
never repair questions or answers. Stop review when an admissible allocation
is available within the reserved cap.

Prepare 12 trained and 6 untouched components, four trained components per
cyclic O/V/T role order, with no overlap or outcome-based selection. Final E/C
token parity depends on D's explicit training serialization; question or old
direct-answer token counts alone cannot prove it. Keep capacity conditional
until resolved. If the batch cannot support the allocation, report insufficiency;
do not lower counts, reuse old screened parents or change precision targets.

## D: make the baseline and pilot scientifically concrete

Prepare one **generation-only baseline over 54 instances** of the 18 new
components: v2 prompt, v3 scorer, greedy policy, 2,048-token response cap and
4,096-token prompt-plus-cap limit. Proposed ceilings are 54 generations,
110,592 generated tokens and 7,200 seconds including a 60-second finalization
reserve, retaining host-health, 52% memory and 14 GiB free-memory conditions.
No new profile search, repair prompt, retry, parent replacement or hidden
likelihood call belongs to it.

Carry the prior descriptive baseline criteria into the proposal:

- at least 51/54 v3-parseable responses;
- 3–9 strict successes on the 12 assigned O instances;
- at least three strict successes on the 12 trained-component T instances;
- at least three of the six untouched components have a strict success.

Report literal-format failures, period use, caps and all transitions. These
criteria provide development headroom and damage opportunities, not the
confirmation fidelity margin or post-training C headroom. Preserve B outputs
for later use rather than rerunning them.

Before binding the baseline, resolve the training/likelihood interface.
Compare at most two concrete choices on CPU: short canonical FINAL targets
with explicitly conditional likelihood diagnostics, and a derivation-aware
alternative with its source/target and parity evidence. Return exact target
serialization, loss/value masks, O/V foils, supported learning signatures,
limits and cost. Direct-integer teacher-forced likelihood is not the marginal
probability of a correct answer after arbitrary reasoning. Do not synthesize
or train on new rationales as an unannounced implementation detail.

Return one recommended protocol and the cohort-aware baseline freeze proposal
to peer#3. New-parent forwards wait for this material scientific choice and
the cohort; routine CPU fixes, copying and checks need no further permission.
Do not inherit MC2's automatic training transition or update budget. Training
and confirmation remain separate later decisions.

## Delivery

Return actual passed/failed/not-run checks, source/component denominators, the
reviewed cohort or bounded insufficiency, profile lineage, and the baseline/pilot
proposal. Retain private inputs and outputs on dev-box-cpu, mirrored to
dev-box-gpu. Keep raw corpus and model outputs out of Git.

Preserve the user's thirteen existing documentation edits. No production
adapter, dependency migration, push or PR belongs to these packets. Nits do
not delay independent work. Confirmation planning still needs persistence 1,
current capacity, a common allocation and shared-training null control;
the bounded MC3.3 repair does not complete those tasks.
