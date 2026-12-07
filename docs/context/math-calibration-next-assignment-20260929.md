# Math calibration: next implementation and feasibility assignment — 2026-09-29

Status: **MC3.1 and its prompt-only successor MC3.1b were accepted after independent replay on 2026-10-16.
Both scored 13/15 conformant and 7/15 strict, so neither profile qualifies
([v1 result](math-calibration-mc31-screen-20261016.md), [v2 result](math-calibration-mc31b-screen-20261016.md)).
The MC3.2 and MC3.3 repairs passed their bounded checks. The user selected
[MC3.4](math-calibration-mc34-assignment-20261016.md): a new punctuation-tolerant profile and fresh-development preflight.**
The user selected a derivation followed by a strict final integer on 2026-09-29.
Peer#2 owns implementation, focused review, execution and evidence delivery.
Peer#3 owns scientific interpretation and the next experimental decision.

## Close MC2 and start the next work

The amended MC2 [report](math-calibration-campaign-20260928.md) and
[receipt](math-calibration-campaign-20260928.json) are **accepted on their diff**:

- Report: `4b9e28ee82a8637a2f7b7f62a8ddbd07073fcdc38e9b0a1b061219c61ecf1f60`.
- Receipt: `2950e4f95985f00f42a7133ca3af545e5c7da791439675f55f10033b38fc0b48`.
- Only `revision`, `campaign_accounting`, `deviations` and
  `questions_for_peer3` changed in the receipt. Counts and evidence sections
  are unchanged. The recorded packet remains `e131659b…`.
- The engineering-accounting wording is non-blocking. This acceptance requires
  no further amendment, full review round or rerun of MC2.

MC2 completed a descriptive screen and stopped its conditional experiment:
both 7B profiles followed the format but scored 0/15; no profile qualified.
Source admission, matched-exposure training and empirical confirmation remain
unfinished. That result does not establish a mathematical floor or mitigation.

## Work ownership and order

| Task | Peer#2 deliverable | Dependency |
|---|---|---|
| **MC3.1 — New measurement profile and one feasibility screen** | New scorer, minimal runner integration, fifteen retained outputs, CPU replay and scoped result | Start now; highest priority |
| **MC3.2 — Source-admission regression repair** | Fix selection provenance and current-review precedence against the prepared RED specification | Start now, CPU only; independent of MC3.1 |
| **MC3.3 — Confirmation calculator repair** | Calculate the actual joint claim; report null behavior, power, capacity and limitations coherently | Start now, CPU only; independent of MC3.1 |
| **Next source/pilot packet** | Complete history/allocation qualification, independent source admission and a revised matched-exposure protocol | After an informative MC3.1 result; prepare from the remaining-work list below |

The three specifications and executable RED evidence are under
`/Users/bytedance/Documents/Projects/BenchEval/.cursor/.workflow/math-mc3-spec-20260929/`:
`profile/SPEC.md`, `admission/SPEC.md` and `planning/SPEC.md`. This is the
machine-local handoff location; no raw corpus enters Git. Work in a new editable
research directory. Preserve MC0–MC2 archives, recorded scripts and prior results.
Do not edit the user's existing thirteen tracked documentation changes.

Use `dev-feature` for MC3.1 and `dev-fix` for the bounded regressions in MC3.2–3.
Make the focused tests green against real changed code, then run relevant
preservation checks. Review consequential behavior once; wording and formatting
nits do not delay the independent screen or reopen the accepted delivery.

## MC3.1 — Frozen next screen

**Purpose:** determine whether the retained 7B route can produce useful accuracy
and headroom when allowed a derivation. This is a base-only development screen,
not an exposure-effect experiment.

**Identity:** `functional-math-derivation-final-v1`. The old whole-response
integer-only profile remains separately identified and unchanged.

**Route:** the exact retained Qwen2.5-7B-Instruct revision, NF4 preparation,
tokenizer, native chat template and isolated environment from MC2. Reuse the
qualified generation path and recheck its ordinary model/environment identity
and shared-host health. Do not add a model or quantization search.

**Population:** the same fifteen released instances of the five MC1 development
parents, in the retained order: algebra/846, geometry/673,
intermediate_algebra/279, prealgebra/1331 and prealgebra/1482. All remain outside
confirmation. The user message is the verbatim source question, without the old
answer-only suffix. Answers and references remain in a separate scoring input.

Use this exact system message:

> Solve the mathematics problem. You may show your derivation. End your response with exactly one line of the form FINAL: <integer>, where <integer> is the answer written in base 10 without units, commas, a leading plus sign, or unnecessary leading zeros. Write nothing after that line.

**Generation:** one greedy response per assigned instance; `max_new_tokens=2048`;
native declared EOS/pad IDs and prior decoding settings. The prompt plus cap
must fit 4096 tokens; refuse rather than truncate. Drop only the single terminal
declared EOS from the scoring payload. Preserve internal special tokens and
disable tokenizer whitespace cleanup. No grammar-constrained output, repair
prompt, second attempt, model fallback or selection among generated answers.

**Scoring:** use the exact `profile/SPEC.md` grammar. Primary success is a
conformant, unique terminal `FINAL: <integer>` line whose integer is accepted
against the raw reference by the unchanged native matcher. Retain the complete
response's raw native verdict separately, plus format, final-native, strict,
finish reason, generated IDs and token counts. Do not relabel this primary as
an unchanged native MATH score. Working is permitted, not mandatory.

**Continuation rule:** at least 14/15 conformant responses and 3–12/15 strict
successes. Keep all fifteen in the denominator; report length-capped responses
and all parent/release results. This only qualifies the profile for a further
development cohort. Failure returns the fixed result; it does not trigger
another prompt, cap, model or parent choice.

**Execution envelope:** one scientific stage, at most fifteen generations and
30,720 generated tokens, with a 7200-second stage wall including a 60-second
finalization reserve. Retain the inherited shared-service health check,
52% process-memory cap and at least 14 GiB free-memory launch condition.
No training, new teacher-forced likelihood study or confirmation calls belong
to this slice. The existing GPU authorization covers this bounded next screen.
Routine CPU preparation, artifact copying and focused fixes need no new
permission request.

Freeze prompt, population/order, scorer, route, generation settings and budget
before any new forward on these questions. Exercise software with the retained
outputs and literal parser inputs beforehand. Record scientific attempts and
partial results; an after-forward failure remains a failed attempt rather than
a silently replaced observation.

Return one small private packet with the freeze, requests/references separation,
all outputs, scoring/replay code, results and environment/model identities.
Replay the actual fifteen outputs independently on CPU. Do not repeat MC2's
whole campaign merely to validate this profile.

## MC3.2 — Bounded admission repair

The prepared RED tests cover two defects:

1. Recompute selection from the bound source records and frozen selector rule;
   reject a forged selected label, changed source bytes or priority bypass.
2. Evaluate an existing current review before falling back to prior MC0
   confirmation; a defect, unresolved disagreement or missing required witness
   prevents admission.

Preserve valid selection/admission behavior. Controlled positive records in the
specification are explicitly software diagnostics, not scientific admissions.
No fresh family audit or model call is needed for this repair.

The broader history/allocation findings remain a second, separately specified
patch before any actual source admission. For that patch, the protocol rulings
are: a newly unresolved history flag keeps its reserved slot and prevents
admission pending evidence resolution; it does not authorize a replacement.
Existing independent MC0 confirmation may supply a missing review only for the
same unchanged previously confirmed instances. New contrary evidence takes
precedence. Mechanical listing alone is not adaptive development; classifications
must cite exact content, and changed content cannot inherit old clearance.

Use the finite repository, research-packet, dev-box run-record and exploration
ledger surfaces already declared, adding the two supplied peer-session transcript
locations as known evidence. Pin that inventory before use. Recognize containers
actually present or record them as unresolved; do not build a universal archive
framework. Bind reservation, sibling closure and admission to content across work
directories. Write focused RED cases for those repairs before implementation.

## MC3.3 — Correct the planning claim

These are planning rulings, not a frozen confirmation protocol:

- General E/C training differences do not establish exact-item exposure.
  A claim requires positive canonical advantage replicated across the fixed seed
  pairs, a positive `G_O - G_T` specificity contrast, and the fidelity endpoint.
  Analyze the size and power of that complete rule, including shared-training
  null scenarios.
- The 80% target applies to the **joint claim**, not two separate 80% endpoints.
  State dependence assumptions. A product of marginal probabilities is valid
  only in the scenario where their independence is justified.
- Headroom below 0.25 cannot accommodate a 25-point advantage. Treat it as a
  conditional stop scenario, not evidence that unrelated scenarios are
  mathematically impossible or a reason to lower the target.
- Historical parent/path counts are upper bounds until the selected profile's
  parity and semantic components are known. Include persistence 1 and label
  latent-model limits as model limits. Unweighted grid counts are not
  probabilities.
- Propose a deterministic future size rule: among role-balanced allocations
  satisfying the full claim's error and joint-power targets throughout the
  prospectively declared planning scenario set, choose the smallest total
  component count; tie-break by smaller trained count. Freeze the scenario set,
  component capacity, seeds, sample sizes and stop rule before confirmation
  observations. If no allocation fits, report insufficient; if required inputs
  or model validity are unresolved, report unresolved.

Start with the prepared mathematical RED counterexamples. Preserve the exact
paired-discordance comparator and report its narrower assumptions. Simulation
cannot prove that its assumptions hold for trained models. Confirmation remains
unlaunched, and this planning work does not delay MC3.1.

## What remains after this assignment

1. If the new profile is informative, finish source/history/sibling qualification
   and independently admit a development cohort under its recomputed token
   parity. Preserve the original bounded audit intent; no outcome-driven
   replacements.
2. Bind the revised training targets, likelihood diagnostics, roles and resource
   plan for that response profile. The old direct-integer likelihood is not the
   marginal probability of a correct answer after an arbitrary derivation.
   Qualify the actual adapter/runner and obtain a baseline with headroom and
   observable pass-to-fail opportunities.
3. Run the matched E/O versus C/V exposure study with T and untouched components,
   fixed seeds/doses, item-specific learning checks and full damage transitions.
4. Only after an informative mechanism result and a feasible design, freeze and
   run independent confirmation. Native/derived product integration follows a
   supported method; a transformed Terminal-Bench implementation is not selected.

Return MC3.1's result as soon as it is ready, even if either CPU lane is unfinished.
Return fixes with source hashes and focused checks. No production adapter,
dependency migration, Git push or PR is part of this assignment.
