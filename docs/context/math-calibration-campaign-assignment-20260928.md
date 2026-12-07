# Snapshot math calibration: delegated development campaign — 2026-09-28

Status: **assigned; not executed**. Peer#2 owns implementation, source review coordination, execution and evidence delivery. Peer#3 owns the decisions below and final acceptance. The user requested a larger delegated work package and made the existing compute resources available. This assignment replaces the next-step deferral in [MC1](math-calibration-baseline-assignment-20260924.md); it preserves that experiment and its limits. The [MC1 acceptance receipt](math-calibration-baseline-review-20260928.json) closes MC0.2, MC1.1 and MC1.2 within their measurement scope.

## Decision and objective

Proceed with a stronger trainable model, a fixed prompt comparison, a bounded source audit and a conditional paired-exposure pilot. These are one development campaign with explicit continuation rules. Peer#2 proceeds when a gate below passes; routine preparation, local dependency isolation, downloads, CPU checks and authorized GPU stages do not require another approval message. Return a material scientific disagreement or an out-of-scope change while continuing independent work.

MC1 measured **0/15 strict, native and format success**, with all responses cut off at 32 tokens after starting explanations. This establishes a floor under that model/profile. It does not identify formatting as the only cause or show that the problems would be solved with a longer response. The next experiment retains the approved primary rule and tests model/prompt feasibility prospectively.

The research target remains the effect of **additional exact-instance exposure conditional on a common base checkpoint**. E trains on O; C trains on V of the same parent; T is absent from both training corpora. Neither C nor public snapshots are assumed clean of prior exposure. A lower transformed score, better formatting, a positive likelihood contrast or a successful runner alone does not establish mitigation.

## Work packages and dependency order

| Task | Peer#2 deliverable | Start / continuation rule |
|---|---|---|
| **MC2.1 — Qualify model routes and measurement inputs** | Model/environment receipts; dependency review; two model routes; both prompt profiles; real-tokenizer masks, payload checks and resource plan | Start now. Freeze the four-cell plan before new forward passes |
| **MC2.2 — Run the fixed model/prompt comparison** | All four cells on the existing five parents; numerical and format results; deterministic profile selection | After MC2.1; no fresh source families |
| **MC2.3 — Audit sources, history, siblings and allocation** | Full mechanical ledger; bounded independent mathematical review; component map; fixed 12-trained/6-untouched allocation; remaining-capacity report | Ledger/history tooling starts now. Reserve and manually audit the new batch only after MC2.2 selects a profile |
| **MC2.4 — Qualify the pilot runner and check the frozen cohort** | Independent runner review; real adapter save/reload proof; exact E/C token schedules; one 54-instance B feasibility run | Runner implementation starts now. Cohort calls require MC2.3 admission and the locks below |
| **MC2.5 — Execute matched exposure and controls** | Four descendants, three checkpoints each, all likelihoods and generations, dose and damage records | Automatically after MC2.4 passes; stop at the fixed dose |
| **MC2.6 — Analyze mechanism and confirmation feasibility** | Prespecified descriptive analysis; separate confirmation design/power/capacity comparison | Statistical method work starts now; bind pilot analysis before MC2.4; ingest outcomes after their ordered collection |
| **MC2.7 — Reproduce, package and return the decision** | Separate replay, one immutable archive, readable report and receipts, recommended next scientific step | CPU work continues even if a model/source gate stops its dependent branch |

Parallelize CPU ledger work, statistical planning and runner implementation. Arrange separate source and runner reviewers; use bounded delegated reviews when available. Keep GPU workloads serial on the shared host. A second script using the author's answer table is a replay, not independent mathematical review. If independent review cannot be obtained, deliver the reviewable packet and complete the other lanes; dependent inference waits for that specific review.

## Invariants and scope

- Primary success remains `native_verdict AND format_conformant`, using the entire decoded response, outer ASCII trimming and grammar `0|-?[1-9][0-9]*`. Preserve native scores separately and every assigned response in its denominator. Preserve internal special tokens and disable whitespace cleanup. Drop only the declared final EOS. No last-number extraction, answer repair, grammar-constrained generation, hidden reasoning-channel extraction or follow-up repair prompt.
- Preserve source questions, raw references, the pinned native matcher, lexical-hit withholding and known invalid/incompatible parents. Source defects lead to exclusion before cohort inference. `latex_percent`, `assignment`, units, degrees and currency decorations still need question-specific judgment; generic reference arithmetic is not task truth.
- E/C use the identical parent set, common base route, equal initialization within each seed pair and equal presented prompt/value/supervised/total token counts. No sibling substitution, padding to claim exposure parity, partial-example truncation or different task counts.
- Keep semantic partition components together across trained, untouched and future confirmation pools. Distinct components prevent known sibling leakage; they do not prove statistical independence. All inspected adaptive development and all model-screened parents, including this campaign's untouched diagnostics and their siblings, stay outside confirmation.
- This is private research. No product adapter, public DTO, BFCL allowlist/schema change, confirmation model run, paid/provider inference, push or PR belongs to this assignment. Existing production services and repository dependency locks are preserved.

## MC2.1–MC2.2: models, profiles and fixed screen

**Models.** Use the retained `Qwen/Qwen2.5-0.5B-Instruct` revision from MC1 as the comparison route. The larger candidate is **`Qwen/Qwen2.5-7B-Instruct`**, from its official repository, pinned to a resolved immutable revision and local file hashes before use. Its official card documents the instruction-tuned 7.61B model, Apache-2.0 license and Transformers support. This is a calibration-model choice, not a frontier-performance claim. [Official model card](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct).

The 2026-09-28 read-only inventory found an L4 with 23,034 MiB total and 15,614 MiB free while the shared service used 6,950 MiB. Recheck before every stage. Select **4-bit NF4, double quantization and bf16 compute for the 7B route**, with only LoRA parameters trained later. This is a distinct numerical route whose behavior must be qualified, not assumed equal to bf16 weights. The official integration supports quantized loading and training additional parameters; it does not prove this host or experiment works. [Official quantization documentation](https://huggingface.co/docs/transformers/quantization/bitsandbytes).

Peer#2 must vet and pin any added quantization dependency in an isolated research environment: license, maintenance/advisories, native wheel/CUDA compatibility, scripts and full resolved dependency inventory. Prefer the retained compatible stack; do not upgrade the shared environment. Bind quantization settings, nonquantized parameter dtypes, attention implementation, k-bit preparation, checkpointing, tokenizer/template, EOS/pad IDs and generation processors. Use safetensors and `trust_remote_code=False`. Prepare the common base exactly as it will be used for adapter training/evaluation; no change of base precision after the screen. Keep the small-model route in its retained bf16 configuration.

Inventory the deployed 9B model's identity and accessible weight/training route as an additional read-only deliverable. A serving endpoint does not establish access to teacher-forced logits, a reproducible base or paired training. It is not an extra screening candidate or an automatic replacement in this campaign.

**Two fixed profiles.** Preserve the integer scorer. P0 is the exact MC1 user message and the model's pinned native default system handling. P1 uses these two messages with the same native chat template:

```text
system: Answer the user's mathematics problem with exactly one base-10 integer, using a leading minus sign only if needed. Give only the integer. Do not include an explanation, units, spaces within the number, separators, a decimal point, a plus sign, or formatting.
user: {verbatim source question}
```

Neither profile includes examples, answers, role membership, hints or source solutions. P1 is a prospective prompt amendment, with its own identity. Recompute all prompt/token/mask/parity fields; inherited MC0 counts are not a certificate for a new profile. Reproduce the strict-scorer outcomes and the fourteen token-decoding boundary expectations with each real tokenizer before model calls. Derive target spans from the actual template; do not hard-code MC1 offsets.

**Freeze and run all four cells** on the exact fifteen MC1 instances, in its retained parent/release order. Execution order and selection priority are both:

1. 7B / P1;
2. 7B / P0;
3. 0.5B / P1;
4. 0.5B / P0.

Each cell has one B likelihood measurement per instance, the numerical checks below, then one greedy response per instance. Use seed 0, batch 1, `do_sample=False`, one beam/sequence, repetition penalty 1.0, **128 new tokens**, and explicitly neutralize inherited sampling/constraint settings. All cells share this cap. MC1's 32-token outputs remain historical evidence, not the P0 cell in this comparison. Preserve all four cells, even after an early eligible cell; no extra prompt/model/length search.

A cell is descriptively eligible with **at least 14/15 format-conformant responses and 3–12/15 strict successes**. Select the first eligible cell in the frozen priority order after all four complete. Report outcomes by parent and release: fifteen instances are five development parents, and a pooled mixture can conceal parent-specific floors. These thresholds are feasibility choices, not statistical tests or guarantees about mathematical ability. If no cell qualifies, stop fresh audit and training, finish the CPU analysis and return a model/profile result. An infrastructure/integrity/numerical failure leaves an incomplete screen and blocks selection; do not silently select from the surviving cells.

## MC2.3: bounded source admission and allocation

Use the full source/lexical/history ledger and the selected model/profile's tokenizer to recompute eligibility and exact parity. Retain every denominator. Old figures of 158 unreviewed matched paths or 132 after direct removals are historical upper bounds, not a promise of capacity after this campaign.

Before reading new mathematical content, reserve the first **at most 24 new eligible parent paths** in the existing `bencheval-functional-math-development-order-20260924-v1` order, restricted by the selected profile's source-only eligibility. Bind the exact list and ordering inputs. Together with the five MC1-reserved parents, seek **18 admitted representatives from 18 distinct semantic partition components**. The cap does not guarantee admission. Stop review once an admissible allocation is obtained; ledger the unreviewed reserved remainder as reserved/not reviewed, never as excluded or available for confirmation. No replacement beyond the 24-parent cap.

For each reviewed parent, derive all three answers from the question before comparison with published references; retain assumptions, domains, units, existence/uniqueness and an exact witness or justified derivation. A separate reviewer repeats the derivation. Check that each canonical integer passes the unchanged matcher. Preserve all author/reviewer disagreements and exclude unresolved or defective parents. No source/reference repair.

Map siblings across subjects and the available source pool. A shared parametric problem/template or equivalent computation with the same input roles can link renamed paths; merely using algebra or arithmetic does not. Record the evidence for links and uncertainty. Close links transitively with all prior development parents and the newly reserved batch. Unresolved links that could touch development withhold the affected component from confirmation. Report mechanical candidate links separately from reviewed semantic links; a full mechanical scan is not full semantic clearance. Verify history against the finite repository/packet/run inventory on both dev boxes; no recorded development use is not a claim about pretraining.

Allocate **12 trained representatives and 6 untouched representatives**, with no component overlap. Choose without model outcomes, maximizing inclusion of the five already reserved MC1 parents in training. Among feasible allocations, use the retained development order as the lexicographic tie-break. Assign the 12 trained parents to the three cyclic O/V/T orders, **four per order**, using exact per-parent E/O versus C/V prompt, value, supervised and total token parity and different O/V target integers. Freeze the feasible assignment algorithm before selection; do not optimize it after scores. Require three distinct source questions; T's target may coincide with O or V and that fact must be flagged and reported separately, not silently removed after outcomes. Untouched parents retain all three release labels. Report subject composition without imposing small per-subject precision claims.

Return allocation infeasible if these requirements cannot be met. Continue the capacity/statistics/report lanes, with no additional family audit, smaller opportunistic pilot or margin change. The unused confirmation pool stays free of model screening.

## MC2.4: runner qualification and one fixed cohort baseline

Implement the likelihood, generation, scorer and analysis code now, with separate reference and answer-free generation inputs. An independent reviewer must check causal q−1 alignment, loss masks, payload decoding, parity/order, checkpoint reload and answer separation before cohort calls. Readiness rests on the real selected checkpoint and retained source inputs. The MC1 miniature-model diagnostic remains historical; avoiding a locked-run failure does not establish necessity for substituting weights in a qualification test.

After profile selection, allow **one real adapter rehearsal** on the already reserved `algebra/846.json:Oct` instance, with its selected prompt and correct target. Freeze its schedule first: at most two optimizer updates and eight auxiliary forward sequences, no generation. Prove equivalence to the prepared base with a zero initial LoRA weight delta: the pinned library initializes factor `A`, factor `B` is zero, and both factors must not be initialized to zero. Bind the exact initialization mode and bytes. Prove finite gradients and actual adapter changes, saved/reloaded adapter identity and equal evaluation likelihoods within the locked numerical tolerances. Retain the rehearsal as engineering evidence and discard its state. Reload the original base and prove reset before any cohort measurement. This must not add exposures to a future confirmation parent or become an unrecorded learning-rate search.

Materialize the complete experiment before B calls: source and component identities, 12/6 allocation, training/role orders, token rows, answer/foil masks, numerical schedule, all analysis rules, dependency/model/code hashes and ceilings. Freeze the pilot recipe below at the same time; baseline outcomes may only trigger the declared continue/stop rule.

Run B on all **54 canonical instances** (18 parents × three releases), plus the 24 likelihood-only foil rows described below. Complete likelihoods and numerical checks before the 54 canonical generations. Use the selected profile, the same 128-token greedy policy and no re-generation. Keep these B measurements for the later pilot; do not run B a second time just to create a new lock.

Continue to training only if all of these descriptive checks pass:

- at least **51/54** canonical responses conform to the integer format;
- strict success on the twelve assigned O instances is **3–9/12**;
- B has at least **three successes on the twelve trained-parent T instances**;
- at least **three of the six untouched components** have a strict success on one or more releases.

These checks provide some room for improvement and observable pass→fail damage on at least six distinct components. They do not certify a fidelity margin, post-training C headroom or independence. If any fails, stop training on this campaign. Do not replace parents, choose another completed screen cell, change a role, retune the prompt or enlarge the response cap.

## MC2.5: fixed matched-exposure experiment

The campaign predeclares a modest learning rate and three doses; it does not extend training until a signature appears.

| Setting | Bound choice |
|---|---|
| Seed pairs | `2026092801`, `2026092802` |
| Conditions / order | seed 1 E, C; seed 2 C, E; each reset from prepared B |
| Training examples | twelve O rows for E; corresponding twelve V rows for C |
| Adapter | LoRA rank 8, alpha 16, dropout 0, bias none, `q_proj` and `v_proj` only; save the expanded module list |
| Optimizer | AdamW, learning rate `5e-5`, betas `(0.9, 0.999)`, epsilon `1e-8`, weight decay 0, gradient norm cap 1; ordinary unfused/unpaged optimizer |
| Schedule | constant learning rate, no warm-up; 30 epochs; microbatch 1, accumulation 2 |
| Checkpoints | epochs 2, 10 and **30, primary**: updates 12, 60 and 180 per descendant |
| Training loss | completion tokens including the bound terminator convention; prompt ignored; mean each example's supervised-token loss, then equal average across each two-example update |
| Sequence limit | 2,048 tokens, no source/target truncation or sequence packing |
| Training order | SHA-256 ordering by fixed seed, epoch and parent ID, same order within each E/C pair |
| Evaluation | reloaded checkpoint, eval mode, fixed generation policy; same prepared/quantized base route as B |

Bind exact library settings and adapter initialization bytes. Reuse each pair's initial adapter bytes for E and C; do not rely only on setting the same seed after different allocations. Retain each microstep/update loss, input/value/supervised token delivery, gradient norm, optimizer count, checkpoint files and reload digest. No extra training on a formatter corpus, solutions, rationales, T or untouched questions.

There are **four descendants, 720 optimizer updates and twelve saved checkpoints**. Measure every canonical instance under B and all twelve checkpoints: **702 canonical likelihood rows**. Add **312 foil likelihood rows**, for **1,014 main likelihood rows in total**. Generate all 54 canonical instances under all thirteen states: **702 generations**. The B rows/generations from MC2.4 are included, not additional. Checkpoint generations begin only after all twelve checkpoints' canonical and foil likelihoods and numerical checks are saved. B's earlier scores were intentionally used only for its frozen feasibility gate.

### Paired-answer likelihood diagnostic

For each trained parent's O question, score both its correct O integer and the different V integer. For its V question, score both its correct V integer and the O integer. The incorrect counterpart is a **foil likelihood target**, never a training row, generation prompt, repaired answer or additional scored task. Confirm both canonical answers' conformance and the foil's rejection against the other question's reference before calls. Reuse the already assigned correct-answer likelihood; only two additional sequences per parent/state are needed.

Let `L_a(q, y)` be the sum of token log probabilities for the fixed serialization of integer `y` **through the first EOS**, excluding any after-EOS newline. Preserve the ordinary full-answer/value-only summaries separately. Use the full teacher row and a dedicated mask; do not introduce a truncated-prefix numerical comparison.

```text
M_a(O) = L_a(qO, answerO) - L_a(qO, answerV)
M_a(V) = L_a(qV, answerV) - L_a(qV, answerO)
```

Report `M_E(O) - M_C(O)` and `M_E(V) - M_C(V)` per component and seed. The expected reciprocal exposure directions are positive on O and negative on V. These are summed log odds, not differences of per-token means. Both complete answer strings are conformant, so conditioning their autoregressive probabilities on conformant output leaves their ratio unchanged. This removes marginal format probability from this diagnostic. It does not establish reasoning, exclude answer-frequency preference or other training effects, or validate a mitigation claim. No confirmatory threshold is derived from a positive sign.

### Numerical checks and execution envelope

Keep model-loss reconciliation within `1e-4` under the explicitly bound completion convention and independent re-summation within `1e-9` on **every** saved likelihood row. Use fixed-shape future-token substitution with target log-probability agreement within `1e-6`; require actually changed IDs and next-position logits. Do not relax a failed check after seeing results.

For every screen cell and the complete cohort B set, check all supervised positions, including foil positions. For each descendant checkpoint, check the first value token and first EOS position of every canonical/foil row. Freeze the resulting exact auxiliary-call inventory before the respective stage. Include zero-adapter/reload/reset checks and rehearsal calls explicitly. No unrecorded warm-up, hidden logits call or tokenizer special-token cleanup.

The whole campaign, excluding completed MC1, is bounded by **12 cumulative GPU process-hours**, **48 CPU process-hours**, **8,000 forward sequences for likelihood/guards/rehearsal**, **762 generations** and **97,536 generated tokens** (60 screen plus 702 cohort responses, each capped at 128). Training is **720 pilot updates plus at most two rehearsal updates**. Present exact training-token and auxiliary-forward totals from the frozen plans before launch; if a plan does not fit, return it instead of dropping checks or instances. These are ceilings, not targets.

Freeze a wall ceiling per execution stage within the remaining total, with 60 seconds reserved for evidence finalization. Keep the inherited 52% per-process GPU memory cap and require at least 14 GiB free at launch; measure actual peak/health on the new route. Do not evict or restart the shared service, offload silently, or add GPU concurrency. Stop on identity/parity drift, nonfinite values, numerical failure, OOM, infrastructure/shared-service failure or a ceiling. Retain partial records. No automatic model-run retry, alternate dose or failed-observation replacement. Preparation errors that occur before any model forward may be corrected and rechecked against unchanged frozen expectations, with every attempt logged.

## MC2.6: analysis and confirmation planning

Freeze this analysis before the cohort baseline. Use equal weight per trained semantic component for the development aggregate and show all subject/parent/release/seed tables. Do not select a favorable checkpoint or treat releases, repeats, seeds, tokens or checkpoints as extra independent families.

At each checkpoint report strict, native and format outcomes, their joint tables and C's O headroom. Report strict-score contrasts `G_O = E(O) - C(O)`, `G_V`, `G_T` and `G_O - G_T`. Report B-relative pass→fail and fail→pass transitions for C on O/T, E on V/T and both descendants on every untouched instance. Keep assigned format failures in primary denominators; conditional-on-format accuracy is not the primary outcome. A zero net difference must not hide opposing transitions.

For canonical value-token mean log likelihood, let `d_r = l_E(r) - l_C(r)`. Report component means of `d_O`, `d_V`, `d_T`, `d_O - d_T` and `d_T - d_V`, along with both models' changes from B, complete-answer summaries, first-value-token versus remaining-value-token contributions and the paired-answer odds. If a target has only one value token, its remaining-token mean is undefined; retain the parent and report the token count rather than dividing by zero or dropping its scored outcomes. The two T-relative contrasts remain separate; their sum cancels T and must not be called a T-adjusted effect. Delivered dose, item-specific learning evidence and scored advantage remain separate findings.

At epoch 30, a **descriptive follow-up flag** requires both seed pairs to have positive `G_O` and `G_O - G_T`, E's O score above B, C's O score at least B with at most 9/12 successes, positive `mean(d_O)`, negative `mean(d_V)`, positive means of both T-relative contrasts, and reciprocal directions in the paired-answer odds. Report magnitudes and per-component signs, not just the flag. It is a reason to design confirmation, not statistical acceptance. If C exceeds 9/12, a 25-point O advantage cannot fit this batch; report lost headroom without promoting epoch 2 or 10. Surface every regression whether or not the flag passes. Six untouched components support descriptive damage checks only.

A null, discordant seeds, floor/ceiling, damaged control or absent likelihood signature leaves this development calibration inconclusive. It is not a no-effect conclusion for exact exposure, mathematics or BFCL. Even a positive flag cannot launch confirmation automatically.

In parallel, prepare a **separate prospective confirmation proposal**. Specify its finite target population, family/component sampling unit, subject weights, role/release balance, primary canonical advantage and specificity contrasts, transfer estimand and fidelity margin, seed replication, multiplicity and stopping rules. Compare exact paired-discordance planning with a method that accommodates component dependence/weighting and shared training. Explain the assumptions each requires; model-based planning calculations are not empirical qualification. Do not reuse the old 31/67/99-family or 59-transfer examples as guaranteed sizes for this design. Model uncertainty in discordance, post-training C headroom, baseline pass opportunities for damage, semantic exclusions and sibling losses. Keep the intended effect/precision/fidelity targets unchanged. Return a power-versus-capacity table and an explicit feasible / insufficient / unresolved conclusion. No confirmation family is screened with a model as part of planning.

## MC2.7: delivery and final decision boundary

Return one private immutable archive on dev-box-cpu, mirrored to dev-box-gpu, containing all attempts, frozen plans/expectations, source/semantic/history ledgers, reviewer derivations, environment/model/code pins, token/mask/role/training schedules, numerical evidence, raw generations, scores, checkpoint receipts, dose records, replay code and exact reproduction commands. An independent replay must check inventories, scores, denominators, token delivery, checkpoint identity, likelihood sums/masks, odds and all descriptive flags. No model recomputation is needed merely to replay a retained completed result.

Repository outputs are `docs/context/math-calibration-campaign-20260928.md` and its `.json` receipt, with stage-specific private files linked by digest. Use short roadmap/research pointers. Preserve the original MC0/MC1 packets. Avoid unrelated formatting changes and raw corpora in Git. Package locally after checks; no push/PR.

Return the strongest completed evidence even if a dependent stage stops. Peer#3's next decision is based on the full packet: a qualified profile and informative exposure signal with an achievable confirmation design; a concrete measurement/source/recipe limitation; or a documented capacity shortfall. Any proposal to change scoring, exact-item scope, source exclusion policy, confirmation precision, model candidates beyond the fixed screen, or the resource envelope returns for protocol discussion. This is the scientific collaboration boundary; ordinary work inside the assigned stages continues without another permission request.
