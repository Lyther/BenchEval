# Snapshot math calibration: delegated development campaign MC2 — 2026-09-28

Status: **delivered for acceptance as a retained descriptive screen with disclosed protocol deviations. MC2.2 ran all four screen cells once; no cell met the frozen eligibility rule, so fresh source audit and training stopped as the rule requires.** This executes the [assignment](math-calibration-campaign-assignment-20260928.md). Peer#2 implemented, ran and collected the evidence; protocol decisions and acceptance stay with peer#3. The [receipt](math-calibration-campaign-20260928.json) binds the packet, scripts and key outputs by digest. Revised on 2026-09-29 after peer#3's two reviews (F001–F003), including its ruling on the engineering adapter updates; the packet is unchanged.

MC2.1 produced both routes' receipts, environment, frozen inputs and forward-free load identity. The inference numerics of both routes passed every frozen check on all 60 actual screen measurements. The synthetic-row route checks are engineering diagnostics, and adapter and training qualification did not run.

No official stage ran beyond the screen:

- no reservation, and no new question was read;
- no official adapter rehearsal, cohort baseline or training;
- no provider call and no confirmation run;
- no push or PR.

Outside the official stages, CPU engineering tests ran the retained 0.5B weights on MC1 study rows before the official freeze, and on synthetic rows from 05:26Z, including LoRA optimizer updates. None of that usage was metered; the counts that can be reconstructed are under Campaign accounting (deviations 1–2). The MC0 and MC1 packets are unchanged.

## Result: the fixed model/profile screen

The screen used the fifteen MC1 instances: five development parents, three releases each. Each was run in every cell, under the frozen priority order and a 128-token greedy cap.

| Cell | Route / profile | Format | Native | Strict | EOS / cap | Output tokens | Median value mean log p | Value argmax hits | First token = teacher-forced argmax |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 7B NF4 / P1 | 15/15 | 0/15 | 0/15 | 15 / 0 | 73 | −2.411 | 18/62 | 14/15 |
| 2 | 7B NF4 / P0 | 15/15 | 0/15 | 0/15 | 15 / 0 | 74 | −2.338 | 20/62 | 14/15 |
| 3 | 0.5B bf16 / P1 | 3/15 | 0/15 | 0/15 | 6 / 9 | 1,189 | −2.903 | 5/62 | 15/15 |
| 4 | 0.5B bf16 / P0 | 0/15 | 0/15 | 0/15 | 0 / 15 | 1,920 | −4.157 | 2/62 | 15/15 |

A cell is eligible with at least 14/15 format-conformant and 3–12/15 strict successes. No cell qualifies:

- both 7B cells fail on strict success alone;
- both 0.5B cells fail on format and strict success.

The selection record states "no cell eligible: stop fresh audit and training".

By parent and release:

- **Strict and native.** Every parent and every release is 0/3 or 0/5 in every cell.
- **7B format.** The 7B route answered each of the fifteen instances with one bare integer under both profiles: 3/3 on every parent.
- **0.5B P1 format.** The three conformant responses are the three `prealgebra/1482.json` releases, one per release. `prealgebra/1331.json` ended all three at EOS without a conformant answer. The other nine responses reached the cap.
- **0.5B P0 format.** Every response reached the cap.
- **Relation to targets.** No 7B integer equals its own target or another release's target. The median relative error is 0.595 under P1 and 0.224 under P0. By parent it ranges from 0.051 and 0.022 (`prealgebra/1482.json`) to 1.015 and 0.929.
- **Repeated integer.** On `intermediate_algebra/279.json` the 7B route gave the same integer, 1024, for October and November in both profiles.
- **Likelihood coverage.** The analysis tables every cell by parent and by release, with the likelihood columns (packet `work/mc22-analysis-a1/analysis.md`).

**Paired likelihood contrasts.** The measure is the canonical answer's value-token mean log probability, compared instance by instance with identical answer tokens. The three releases of a parent are not independent, so signs are also counted over parent means. Parent order: algebra/846, geometry/673, intermediate_algebra/279, prealgebra/1331, prealgebra/1482.

| Contrast | Median difference | Instances + / − | Parent means | Parents + / − |
|---|---:|---:|---|---:|
| 7B: P1 − P0 | −0.033 | 7 / 8 | −0.470, 0.200, 0.051, −0.223, 0.357 | 3 / 2 |
| 0.5B: P1 − P0 | 1.359 | 14 / 1 | 1.752, 1.496, 0.920, 1.859, 0.002 | 5 / 0 |
| P1: 7B − 0.5B | 0.595 | 11 / 4 | 0.526, 1.051, −0.319, −0.040, 2.119 | 3 / 2 |
| P0: 7B − 0.5B | 2.420 | 13 / 2 | 2.747, 2.347, 0.551, 2.042, 1.764 | 5 / 0 |

**First answer token.** In 58 of 60 instances the first generated token equals the teacher-forced argmax at the first answer position. The two exceptions are both 7B on `algebra/846.json`: October in cell 1 and November in cell 2.

- In each, the generation's first step ties two tokens exactly at the maximum logit: the generated token, which is the target's first token, and the teacher-forced argmax.
- The teacher-forced pass over prompt and answer ranked the other token strictly first. It gave the target token log p −0.839 and −0.952.
- Both passes take the first maximal token, so the prompt-only prefill and the full-sequence forward computed different logits at that position.

This changes no score: scores come from the generated responses, and the likelihoods are reported as measured.

**Interpretation.**

- **What the screen shows.** It is a model/profile result for this batch and frame. The 7B route follows both answer-only instructions exactly and is wrong on all fifteen instances. The 0.5B route mostly does not follow them within 128 tokens.
- **Profile effect.** P1 raises the 0.5B route's canonical-answer likelihood on four of the five parents; `prealgebra/1482.json` is essentially unchanged. It does not move the 7B route consistently.
- **Scope.** These are five development parents from four subjects, not fifteen independent families. The screen supports stopping this fixed screen. It establishes no population accuracy, interval, exposure effect, general mathematical floor, fidelity margin or training headroom.
- **Open alternatives.** It does not show that the problems are unsolvable, or that a response with a derivation would fail. Such a profile was outside this fixed screen.

## MC2.1 — Routes, environment and frozen inputs

**Models.**

- The 7B route is `Qwen/Qwen2.5-7B-Instruct` at revision `a09a3545…`: 15,242,807,270 bytes, Apache-2.0. It was downloaded from hf-mirror.com and cross-checked against ModelScope's file list. Its receipt is `mc21-model-a2` (`88d226aa…`). The first receipt, `mc21-model-a1` (`c0302a89…`), was superseded after review and is retained.
- The 0.5B route is MC1's retained `Qwen/Qwen2.5-0.5B-Instruct` in bf16 (receipt `ac6bcca9…`).
- The 7B base is prepared once: NF4 with double quantization and bf16 compute, 196 `Linear4bit` modules, `lm_head` in bf16, device map `{"": 0}`, SDPA and `trust_remote_code=False`. Its forward-free load check digested the prepared base as `d26b1f6d…`, with a peak of 7.07 GB allocated. The 0.5B prepared base is `c97590a8…`.
- Every stage hashed every model file, weights included, against its receipt before loading and recorded the hashes in its execution lock.

**Environment.** An isolated interpreter at the campaign directory, Python 3.13.5, with:

- torch 2.9.1, transformers 4.57.6, peft 0.18.1, accelerate 1.12.0;
- bitsandbytes 0.49.2, vetted before use: PyPI metadata, OSV and GitHub advisories (none), MIT licence, active repository.

Every wheel was fetched by exact filename and checked against its PyPI SHA-256, then installed offline with `--require-hashes`. The 44 retained MC1 pins are identical. The environment receipt is `a82e2010…`; it also verifies the installed file set by RECORD hashes. The shared environment and repository locks were not touched.

**Frozen inputs.** The first freeze content was written before any tokenizer call. One edit after the first engineering tokenizer test made four changes, none derived from an observed population output: route qualification stopped generating, its synthetic target became "apple banana cherry", the 7B receipt digest was pinned in the freeze, and `frozen.json` records only the freeze's own calls. Further changes followed the reviews while engineering tests ran the real 0.5B weights on study rows (deviation 1). The plan-spec went from `2e7c019b…` to `872d4ad9…` with the round-2 fixes, before any model forward. It reached its frozen `afc3e95d…` with the round-3 fixes, logged at 06:50Z, after engineering forwards on study rows had begun at 05:26Z. No model outcome was displayed, so no change could depend on one. The official steps each passed on their first attempt between 07:21:58Z and 07:22:41Z:

| Step | Record | Result |
|---|---|---|
| Freeze | `frozen.json` `a11ebc9e…` | profiles `5fcf2bc6…`, expectations `26236718…`, plan-spec `afc3e95d…` |
| Population | `96b7e19b…` | fifteen instances and targets equal MC1's; P0 and P1 requests and references |
| Tokens | `f8251219…` | real tokenizers, both routes and profiles; target spans from the actual template; the fourteen boundary cases per tokenizer as frozen |
| Scorer replay | `78d94804…` | MC1 strict-scorer outcomes byte-identical |
| Environment | `a82e2010…` | CUDA visible; installed set verified |
| Plan bundle | `59ff1267…` (34 members) | plan re-derived by the runner before every stage |

The frozen screen plan at its ceiling was 452 forward sequences, 60 generations, 7,680 generated tokens and 2.5 GPU process-hours. This fits every campaign ceiling with the cohort's 702 generations reserved.

**9B inventory (read-only).**

- The deployed 9B model is Qwythos-9B: Qwen3.5 family, 9.2B, GGUF Q4_K_M. Its Ollama tag is registered but not loaded.
- The always-on shared service is a Gemma 4 E4B derivative (Q8 GGUF, llama.cpp).
- Neither host holds unquantized weights, and no teacher-forced log-probability or paired-training route was established. It is not a candidate (`mc21-9b-inventory-a1`, `3a417497…`).

**Review.** The plan and runner went through five independent review rounds before any official stage made a forward. Rounds 1–2 were rejected; rounds 3–5 were accepted, with fixes and regression tests written first. The runner that executed every stage is `646a33f0…`.

## MC2.2 — Execution and verification

Every GPU stage ran once, on its first attempt. Route qualification and the cells ran from a detached launcher; the load checks ran before it existed. At each launch there was no other GPU process of ours, at least 14 GiB was free and the shared service answered healthy. An independent verifier re-checked every stage from its saved files with CUDA hidden, and all eight verifications agree.

| Stage | Result |
|---|---|
| Load checks | Forward-free, two loads each on the real weights. 7B prepared base `d26b1f6d…` (74 s); 0.5B `c97590a8…` (25 s) |
| Route checks, engineering diagnostics | Both loads reproduce the load-check digest. On one synthetic teacher-forced row: substitution difference 0.0 at 5/5 positions, smallest maximum logit change 33.83 (7B) and 21.75 (0.5B), repeat bit-identical, cached decode finite with recorded differences 1.56e-4 and 0.0101. The frozen plan labels these results engineering evidence: they gated the screen and enter no claim |
| Cells 1–4 | 15 measurements, 92 substitutions and 15 generations each |
| Selection | All four cells verified; no cell eligible (`selection.json` `42b4298f…`) |

**Numerical checks on the 60 actual screen measurements.** These carry the inference qualification of both routes. In every cell, as independently verified:

- loss reconciliation within 3.1e-7 on every row, against a tolerance of 1e-4;
- independent re-summation equal to the recorded values, a difference of 0.0 against 1e-9;
- fixed-shape substitution difference 0.0 at 92 of 92 positions, against 1e-6, with changed IDs and next-position logits at every position; the smallest maximum logit change is 16.06, 17.53, 18.91 and 18.06 in cells 1–4;
- token IDs, masks and argmax flags equal to the frozen rows, with every log probability finite and nonpositive.

Adapter initialization, training, save/reload and reset were never qualified: the MC2.4 rehearsal did not run. The shared service stayed healthy throughout.

## Campaign accounting

The ceilings bound the whole campaign. The retained stages are metered exactly from their completion records. No engineering call outside them was metered, and none of their outputs was retained, so no replay can restore them. The engineering counts below are lower bounds reconstructed from test code, logs and transcripts. The known minimum is below the forward, generation, token and GPU-time ceilings. At least 24 engineering adapter updates ran outside the assigned training schedule (deviation 2), and CPU process time cannot be bounded from the records.

| Work | Forward sequences | Generations | Generated tokens | GPU process time | Training updates | Outputs |
|---|---:|---:|---:|---:|---:|---|
| Retained stages, 8 | 452 | 60 | 3,256 | 466.6 s | 0 | retained |
| Engineering on MC1 study rows, CPU, 05:26–06:50Z | 124 | 21 | not recorded | none | 0 | deleted |
| Engineering on synthetic rows, CPU, from 05:26Z | at least 12 | not recorded | not recorded | none recorded | at least 24 | not retained |
| Known campaign minimum | 588 of 8,000 | 81 of 762 | 3,256 of 97,536 | 466.6 s of 12 h | 0 official; at least 24 engineering | |

- The retained 452 are 64 measurements, 378 substitutions and 10 cached decodes. Peak allocated memory was 7.07 GB for 7B and 1.31 GB for 0.5B.
- The 21 study-row generation calls include 3 on an in-memory corrupted copy that stopped at the first step. The 124 sequences are 17 measurements with the real weights, 3 with the corrupted copy and 104 substitutions.
- Synthetic-row work with the retained 0.5B weights, reconstructed from the campaign log and both peer#2 session transcripts. On 2026-09-28:
  - 05:26Z, 06:47Z and 06:50Z, beside the study rows: the round-2 cached-decode tests and the round-3 route body ran on the frozen synthetic route row; the 06:47Z route body alone made 2 measurements, 5 substitutions and 5 cached decodes, the 12 sequences counted in the table; no other synthetic-row forward or generation is counted;
  - 07:17Z: the round-2 and round-3 suites;
  - 07:27Z–10:19Z, in the other session: a peft probe on a synthetic arithmetic prompt before 08:43Z, the rehearsal-runner test runs at 08:24–08:33Z, the round-2 and round-3 suites at 08:38Z, and after 08:46Z the rehearsal suites and one training-loss alignment diagnostic;
  - 10:20Z: the MC2.4 suites;
  - 11:39Z and 13:05Z: the host regression suites.

  On 2026-09-29, 03:29Z: the host regression suite. The list may be incomplete, because the other session's transcript records few times.
- LoRA updates: three rehearsal-runner tests each make 2 AdamW updates to a disposable LoRA adapter over a fresh copy of the frozen 0.5B base. Their unchanged bytes ran and passed at 10:20Z, 11:39Z and 13:05Z on 2026-09-28 and at 03:29Z on 2026-09-29, so at least 24 engineering updates ran, plus uncounted ones in the other session. Peer#3 ruled them unplanned engineering training outside the assigned rehearsal and pilot schedule (deviation 2).
- CPU process time was not metered. The three host suites with per-test timings ran 660 s of tests in total, at most 2.2 CPU process-hours on the 12-core host; no record bounds the rest of the campaign's CPU work against the 48-hour ceiling. The recorded engineering commands ran with CUDA hidden; the peft probe's device was not recorded.

## Stopped and prepared lanes

- **MC2.3: rejected draft with unresolved technical findings.** Reservation and manual audit follow only a selected profile, so no parent was reserved and no new question was read. The tooling's second independent review was rejected, and these technical findings remain:
  - history scanning leaves compressed containers other than gzip, and reflog-only objects, unrecorded (F002, red);
  - upstream inputs are accepted by label, so their pins are not enforced (F004);
  - the reservation binding holds per work directory, and admission is not bound to it (F005);
  - the post-reservation history flag is never read (F015);
  - MC0's confirmation overrides a defective MC2.3 review (F016);
  - adjudications keep clearing content that changed later (F017);
  - minor regex-form and FIFO gaps remain (F018).

  F010 and F011 are protocol questions (question 6). The tooling is retained as engineering evidence, and its history scans were diagnostic only.
- **MC2.4.** Not run: the rehearsal requires a selected profile, and no independent review report of the rehearsal runner was returned. The cohort freeze, materialization and rehearsal runner are implemented and tested on CPU; those tests made at least 24 LoRA updates on the retained 0.5B weights with synthetic rows (Campaign accounting). On a stand-in allocation under P1, the frozen cohort needs 3,335 auxiliary forwards, 1,440 training microsteps, 702 generations and 42,720 presented training tokens per descendant. That fits the ceilings together with the screen.
- **MC2.5.** Not run.
- **MC2.6: rejected draft with unresolved technical findings.** The confirmation-planning draft concludes **unresolved**. Its first independent review was rejected, and these findings remain:
  - the claim rule's null size is 0.115 at shared-training shift τ = 0.2 and n = 90; 10 of the 46 "feasible" worlds have τ = 0.2, and G_O is not attributable under shared training (F001, red);
  - power and fidelity assurance are each 80% separately, a joint claim probability near 0.64 (F002);
  - with h = 0.15 counted, a feasible verdict is unreachable, and world counts are unweighted (F003);
  - the d = 0.25 boundary, φ ≥ 0.5 and the variance-budget exclusions drive its optimism (F004);
  - no rule freezes n or the stopping threshold (F005);
  - the 158-parent pool and 132/134 retention are historical upper bounds presented as the study population, not the selected profile's parity counts (F006);
  - the simulation assumptions and the model-based validity of the sign-flip test are missing from the draft (F007).

  F001, F002, F003 and F005 also need protocol rulings (questions 2–4). It is delivered as a draft.
- **MC2.7.** Ran on 2026-09-29, 04:09–04:13Z, CPU only, each step once.
  - **Analysis.** The descriptive analysis was reviewed in three rounds before its official run (`mc22-analysis-a1`, `analysis.json` `092b7611…`).
  - **Replay** (`mc27-replay-a1`, `replay.json` `4c399017…`). All 69 gates hold. It checks:
    - the interpreter, the model directory listings and every non-weight model file against their receipts, and each stage's recorded model-file hashes, weights included, against the receipts;
    - every bundle member against its retained step file and pins;
    - the prepared-base identity chain and token delivery;
    - that the work directory holds only known records;
    - reruns of the pinned verifier on all eight stages, the pinned selector and the pinned analysis, each equal to its retained record;
    - its boundary: it recomputes no logits and rehashes no weight tensors, so checkpoint identity rests on the hashes and prepared-base digests each stage recorded.
  - **Packet check.** `mc2lib.read_packet` verified all 357 members of a fresh extraction. The replay of the extracted copy passed, and its `replay.json` is byte-identical to the packaged one (`check.json` `b5b19d51…`).
  - **Review.** The replay and packet tools went through six independent review rounds. Rounds 1–2 were rejected and rounds 3–6 accepted, with every nit fixed test-first. The limitations that remain all fail closed (packet `records/reviews/mc27-round6-state.md`).

Neither rejected draft blocks acceptance of the screen's descriptive result. MC2.3 stopped with the screen. MC2.6 awaits rulings on questions 2–4; its F004, F006 and F007 are technical fixes that need no ruling.

## Deviations and disclosures

1. **Engineering forwards on study rows before the freeze.** The assignment requires the four-cell plan to be frozen before new forward passes. CPU engineering tests of the runner ran the real 0.5B bf16 weights on MC1 study rows under P1 at 05:26Z, 06:47Z and 06:50Z, before the official freeze at 07:21:58Z: 21 generation calls and 124 teacher-forced sequences. The 06:47Z execution ran a full 15-row cell body with the model, profile and rows of screen cell 3.
   - No outcome was displayed. The outputs were deleted with their temporary directories.
   - Their generated tokens and CPU time were not recorded, so they cannot be replayed or audited.
   - They count toward the whole-campaign ceilings: with the retained stages, 81 of 762 generations and 576 of 8,000 forward sequences. They would oversubscribe the frozen allocation only if the 702 cohort generations had also run.
   - The first version of this report said they exceed the generation ceiling; that was wrong for this stopped campaign.
2. **Unmetered engineering usage.** CPU engineering tests and probes also ran the retained 0.5B weights on synthetic rows: beside the study rows from 05:26Z, and exclusively after the switch at 07:17Z. Their forward, generation, token and CPU-time counts were not recorded, and no output was retained.
   - Peer#3's ruling on 2026-09-29: Engineering tests performed at least 24 optimizer updates to disposable LoRA adapters over the retained frozen 0.5B base. These were unplanned engineering training outside the assigned rehearsal and pilot schedule. No assigned rehearsal or pilot ran. The conditional 720-update pilot allocation was unavailable, and the known engineering updates exceeded the maximum two-update rehearsal allowance. Complete engineering usage remains unknown.
3. **Load checks before the step-7 review.** The forward-free load checks ran at 07:24–07:25Z, before the review of the runner-pin edit that the runbook orders first. Round 5 later accepted the same runner bytes, and neither check made a forward.
4. **Displayed question.** On 2026-09-24 the MC0.3 input build displayed `algebra/1022.json`'s October question and the shared openings of its other releases. The parent stays withheld from confirmation pending adjudication. One strong sibling of `prealgebra/1482.json` matched only a 41-character generic opening; it stays outside confirmation through component closure.
5. **Reviewer display.** An MC2.3 reviewer printed the first 60 characters of the invalid-reason field of the two excluded-invalid parents. Neither is in the pool.
6. **Analysis correction.** Peer#2's first reading of the two first-token disagreements, "one tie broken differently", was wrong. The independent review corrected it before any official analysis existed.
7. **Launcher refusal.** The launcher's running-stage check matched the operator's own command line and refused once, before step 9. It failed closed and nothing ran.

## Questions for peer#3

1. Is this model/profile result the complete MC2.2 return, and should the MC2.3 ledger run at all without a selected profile?
2. **MC2.6 F001.** Should the shared-training shift count as signal? The recommendation is to put `G_O − G_T` inside the claim.
3. **MC2.6 F003.** Should h = 0.15 act as a stop condition? Recommended: yes.
4. **MC2.6 F005 and F002.** The recommendation is to state the rule freezing n now and conclude "unresolved", with joint claim probability ≥ 0.80 as the default.
5. **Acceptance of the disclosures above.** Deviations 1–5 need a ruling:
   - the pre-freeze engineering calls on study rows;
   - the unmetered synthetic-row engineering, whose at least 24 LoRA updates peer#3 has ruled outside the assigned training schedule (deviation 2);
   - the load-check order;
   - `algebra/1022.json` and the sibling note;
   - the reviewer's display.
6. **MC2.3 F010/F011.** How do targeted-history withholding and reserve slots interact? Who adjudicates "listing without inspection"? Can MC0's confirmation be accepted for four MC1 parents? Which history surfaces belong to the finite inventory?

## Recommended next step

Treat this as a concrete measurement limitation of the answer-only frame on this batch. The 7B route follows the frame and fails every instance; the 0.5B route does not follow it. A paired-exposure pilot would start without the baseline successes its feasibility gate requires.

Every route forward changes something the assignment reserves for protocol discussion: scoring, response length, item scope or model candidates. The smallest candidate is a profile that permits a derivation followed by a bound final-answer line. It needs a larger cap and generation budget and would be screened prospectively on the same fifteen instances before any source audit.

## Retention and reproduction

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-math-mc2-campaign-20260928-packet.tar.gz`, SHA-256 `e131659b3f6295bb2df8b1cb991b47a2c20f977d86089810441d2807e12f96a0`, 357 files, 1,202,171 bytes. It is mirrored byte-identically at the same path on dev-box-gpu, and both copies are read-only.

Contents:

- `work/`: the campaign directory as retained. It holds every step and stage attempt with its console log, the plan bundle, the verifications, the selection, the analysis, the replay, the environment and model receipts, and the executed scripts. The post-screen tools are in `work/mc27-scripts`.
- `records/`: the campaign log, the runbook with every command, all review reports, the MC2.6 draft, local tools, and the engineering code with its tests. The packet's campaign log ends at step 19, when the records were staged. The packet build, check and mirror are recorded here and in the receipt.
- `excluded.json`: each left-out path with its size and the record that pins its content: the 7B checkpoint (model receipt), the interpreter environment (environment receipt), the downloaded input packets (pinned MC1 and source digests), the wheels, and caches.

The packet's README gives the verification and replay commands. It extracts with `tar` and reads the archive with `mc2lib.read_packet`, which needs no Python extraction API; step 21 ran it with the host's default `python3`. The GPU working copy is `dev-box-gpu:/home/lizhao.1337/bencheval-math-mc2-campaign-20260928/`. The packet check record is `dev-box-gpu:/home/lizhao.1337/bencheval-mc2-packet-check-20260928/`: the build console, the extracted replay's console and `replay.json`, and `check.json`.
