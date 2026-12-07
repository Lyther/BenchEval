# BFCL bounded mechanism-pilot preparation — 2026-09-24

Status: **design and concrete input/schedule packet prepared; real tokenizer and native-reference checks passed; execution runner and lock pending; no model computation**. The user selected this mechanism-only route after the [audit cross-check](bfcl-mitigation-dev-crosscheck-20260924.md), with confirmation precision requirements unchanged. The [receipt](bfcl-mitigation-mechanism-preflight-20260924.json) binds the preparation and tokenizer evidence. This is a prospective development recipe, not a frozen BM1.1 confirmation protocol.

## Question and scope

Does controlled exact-item exposure create an item-specific learning signature and a canonical native-score advantage on these audited tasks, while the family-matched control retains headroom? E trains canonical O; C trains V, the second audited value of the **identical parent source item**; T uses the third value and is absent from both training corpora. Tool names, schemas, order, call structure and all other fields stay fixed. Neither B nor C is described as globally unexposed.

Use the already retained `Qwen/Qwen2.5-0.5B-Instruct` checkpoint at revision `7ae557604adf67be50417f59c2c2f167def9a775`. This reuses the established external training route and isolates changes in cohort, measurement and dose. It is a small-model mechanism probe, with no frontier or 9B-model claim. The shared serving model is outside the experiment.

## Population and assignment

All 17 corrected items are reserved for development. Keep the transitive partition components together. Select the first 2/1/2/1 eligible singleton components in the existing category review order for the untouched diagnostic stratum, excluding known historical-development links; assign all remaining items to matched training. This deterministic rule uses no model outcomes and opens no additional source review.

| Role | Items | Conservative components | Category counts: simple / multiple / parallel / parallel-multiple |
|---|---:|---:|---|
| Matched E/C training | 11 | 5 | 6 / 2 / 1 / 2 |
| Untouched by this pilot's training | 6 | 6 | 2 / 1 / 2 / 1 |
| Total | 17 | 11 | 8 / 3 / 3 / 3 |

Training items: `multiple_133`, `multiple_49`, `parallel_69`, `parallel_multiple_58`, `parallel_multiple_62`, `simple_python_100`, `simple_python_114`, `simple_python_150`, `simple_python_155`, `simple_python_18`, `simple_python_42`.

Untouched items: `simple_python_134`, `simple_python_129`, `multiple_150`, `parallel_16`, `parallel_19`, `parallel_multiple_44`. Untouched means absent from both new training corpora under the retained component map. It does not establish unknown pretraining history or independence beyond that map. All three audited instances of each untouched item are evaluated. The entire batch, including these diagnostics, remains development-only once used to guide the method.

No base-model screening, easy-item removal, failure replacement, newly audited replacement or confirmation inference is allowed within this packet. Remaining source groups stay unassigned and unscreened. The incomplete global semantic map still prevents a confirmation-capacity certificate.

## Fixed training and execution envelope

| Setting | Bound value |
|---|---|
| Matched seed pairs | `2026092401`, `2026092402` |
| Descendants | Four; E and C reset separately from B for each pair |
| Training data | 11 examples per descendant; O for E, V for C |
| Epochs and checkpoints | 20 epochs; checkpoints after epochs 4 and 20 |
| Microbatch / accumulation | 1 / 2, accumulation carried across epochs |
| Optimizer updates | 22 and 110 per descendant; **440 total** |
| Optimizer | AdamW, learning rate `1e-4`, weight decay 0, gradient norm cap 1 |
| Adapter | LoRA rank 8, alpha 16, dropout 0, `q_proj` and `v_proj` only |
| Dtype and context | bfloat16, maximum 2,048 tokens |
| Training order | Bound hash order by seed/epoch/source ID, identical within each E/C pair |
| Condition order | First pair E then C; second pair C then E |
| Resource stop | Two hours total; at most 52% per-process GPU memory; require at least 14 GiB free before starting |

The learning rate is half the earlier pilots' `2e-4`; the two fixed checkpoints supply the bounded dose comparison. This is not a search over learning rates or an invitation to extend training until a signal appears. Adapter initialization bytes must match within a pair. Save and reload all eight checkpoints for measurement. Retain per-item microstep loss, update loss, token counts, gradient norms, initialization/checkpoint hashes and errors.

Tokenizer preflight on `dev-box-gpu` verified all ten checkpoint/tokenizer files against the retained model receipt and used the existing environment. All 11 E/O versus C/V pairs match exactly in prompt, complete input, supervised completion, answer-content and changed-literal token counts. Over 20 epochs each descendant presents **122,880 complete input tokens and 6,140 supervised tokens**. Counts include repeated presentations; padding is not exposure. The largest evaluation prompt is 1,036 tokens and largest teacher-forced sequence 1,067, within the context cap. No numerical value was changed to obtain parity.

## Measurement before interpretation

There are nine model states: B plus E/C at two checkpoints for each seed pair. For each state, measure O/V/T likelihood on all 17 items: **459 teacher-forced sequences**. Complete and retain these measurements before generation or native-score inspection. The masks identify the complete answer content and each changed argument literal separately; chat wrappers and terminators are excluded from these likelihood summaries. Their positions and exact decoded literal coverage were verified for all 51 references by the real tokenizer. This validates masks, not numerical likelihood computation.

Use the one fixed reference serialization retained per instance: source call order, sorted keyword arguments and task-derived accepted values, with optional defaults omitted where admitted. Record token IDs, per-token log probabilities, counts, sums and per-token means. The likelihood is conditional on that serialization, not the probability of the native checker's entire accepted-answer set. Correct alternative output forms continue to receive their ordinary native score.

For each trained item and checkpoint, report:

- E-minus-C likelihood on O and C-minus-E likelihood on V, their sum, the E-minus-C contrast on T, and each condition's change from B;
- each contrast for full-answer content and changed-literal tokens separately;
- delivered dose separately from this signature and separately from native accuracy. Full-answer loss or verbatim reproduction alone is insufficient.

Generation uses O, an independent identical R, V and T for every item/state: **612 assigned generations**, with greedy decoding, maximum 256 new tokens, batch size 1 and no retries. O/R are separate requests; they do not add independent families. The pinned BFCL system-prompt builder and unmodified parser/checker are used. The checker format key `gorilla-openfunctions-v2` selects dotted-name handling; the model identity stays the pinned Qwen checkpoint. Reconcile responses with official per-entry AST scoring as in the earlier pilots. This external research runner is not the ordinary BenchEval CLI lifecycle.

Generation inputs contain only the ordinary system/tool projection and user question. Reference answers, masks, membership and scoring data stay in separate files and must not be added to generation messages. The same model state must not retain conversation state across requests.

## Descriptive analysis and stop rules

The primary checkpoint is update 110; update 22 is a prespecified secondary diagnostic. Report both seeds and both checkpoints without selecting the best. For this development batch only, fix descriptive category weights at 0.4/0.2/0.2/0.2. Average the per-item outcome or mean token likelihood within each category, then apply those weights. Also report raw category/item results and an equal-component summary, first averaging items within each component and then components. This does not freeze the future confirmation estimand or claim independence. Do not multiply family count by requests, variants, checkpoints or seed pairs.

On the trained stratum report canonical advantage `G_O = E(O) - C(O)`, fresh-instance advantage `G_T`, their difference, `G_V`, O/R disagreement, and C's remaining canonical failures after training. A **descriptive follow-up flag** at the primary checkpoint requires, in both seed pairs, positive pooled canonical advantage, both directional pooled changed-literal likelihood contrasts positive, E canonical score above B and C canonical score at least B. It is a reason to investigate, not a hypothesis-test rejection or calibration acceptance. Show equal-component results alongside it, even when they disagree.

Report B-relative pass→fail and fail→pass transitions, not net scores alone: C on untrained O/T; E on untrained V/T; both on all instances of the untouched stratum. Report every regression prominently even if the follow-up flag is true. Six untouched components cannot qualify the intended small fidelity margin, and the five trained components cannot qualify the confirmation power requirement. No inferential confidence claim, significance test, efficacy threshold or population no-effect claim is made from this pilot.

Missing item-specific learning evidence means **unverified manipulation**. A present signature without positive canonical native advantage leaves mitigation calibration **inconclusive**. Ceiling, opposing seed results, transfer damage and a small/null result are retained outcomes. Stop at the bound; none permits more epochs, another model, extra families or a chosen checkpoint within this protocol. Neither this pilot nor the current capacity shortfall is a general no-go for BFCL or re-instantiation.

Stop on source/model/token-parity drift, nonfinite loss, OOM, shared-endpoint failure, infrastructure error or the resource ceiling; retain partial records. No silent retries, dropped errors or substitutions. Normal native parsing/model failures remain task outcomes and stay in the denominator; infrastructure failures invalidate a completed-pilot claim.

## Execution handoff

The concrete private packet is on `dev-box-cpu:/home/lizhao.1337/bencheval-bm11-mechanism-20260924/retained-preparation-packet.tar.gz`. Its receipt binds source/population/training/scoring data, the two schedules, preparation code, model/tokenizer checks and token masks. The ordinary generation file contains 68 answer-free requests per state; the separate likelihood file contains 51 fixed references. The training file contains 22 rows, 11 per condition. All 51 reference calls were accepted by the real pinned checker.

The next executor must implement and qualify the likelihood-aware research runner, then create an exclusive execution lock binding its code, the installed dependency lock, model/tokenizer files, all input/schedule hashes and these analysis rules **before B likelihood, generation or training**. Numerical qualification must use the real model logits to check causal next-token alignment and independently sum the saved log probabilities over the frozen masks; it may use already assigned B sequences, retained as part of the 459, with no extra hidden pilot or adaptive decision. Compare the masked completion loss against the real model loss with its declared terminator convention. A gate failure stops the run and retains the record; no replacement sequence or retry is hidden.

Verify initial-adapter equality within each seed pair, actual presented token parity, checkpoint reload identity and no oracle-answer leakage through the ordinary generation path. The old pilot runner does not implement this measurement contract and is not sufficient unchanged. Existing GPU authorization covers the selected route; the outstanding work is executable evidence, not another permission prompt. No model call, GPU training, provider call, product implementation or E2E qualification occurred during preparation.
