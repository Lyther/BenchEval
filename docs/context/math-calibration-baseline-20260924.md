# Snapshot math calibration: strict scoring and bounded base probe MC1.1–MC1.2 — 2026-09-24

Status: **accepted within measurement scope on 2026-09-28**. MC1.1 passed; MC1.2 ran once, completed and records a floor of 0/15 on this fixed batch and profile. This executes the [assignment](math-calibration-baseline-assignment-20260924.md) after the [MC0 cross-check](math-calibration-preflight-review-20260924.json). Peer#2 implemented and collected the evidence; protocol decisions and acceptance stay with peer#3. The [receipt](math-calibration-baseline-20260924.json) binds the packet, scripts and key outputs; the [acceptance review](math-calibration-baseline-review-20260928.json) records independent replay and the qualifications below. The retained MC0/MC1 packets are unchanged. No training, adapter, provider call, model-run retry or alternate checkpoint was used in the real probe.

## MC1.1 — Amended profile and qualification

**Semantic amendment.** The generic MC0 `semantic` label is retired and kept verbatim as `mc0_semantic`. Each of the 4,569 cases now carries three separate fields:

- `reference_relation`: the exact arithmetic relation between the value a response denotes and the source reference;
- `parent_truth_basis`: the ledger validity state;
- `task_semantics`: `correct` or `incorrect` only where the reference is independently established.

Independently established means the seven independently confirmed parents and `prealgebra/1482.json`, whose answers were checked as n(n−3)/2. Elsewhere the label is reference-relative only, an invalid reference, ambiguous, no answer, or requires task-specific adjudication. Every old response, native reference, native verdict and conformance value is unchanged.

The four assigned decoration families are marked as requiring task-specific adjudication. The same criterion applies to two more families, which are marked the same way:

- `latex_percent` was labelled incorrect, but it is correct when a question asks for a percentage;
- `assignment` (`x = N`) is correct only when the named variable is the requested quantity.

No question is adjudicated here.

| Cases | MC0 label | Amended `task_semantics` |
|---|---|---|
| 120 development: `plain_units`, `latex_units`, `degrees`, `escaped_dollar`, `assignment` | correct | requires task-specific adjudication |
| 24 development: `latex_percent` | incorrect | requires task-specific adjudication |
| 3,813 reference-relative checks on the 318 unreviewed parents | correct or incorrect | reference-relative only |
| 12 reference-relative checks on `counting_and_probability/313.json` | correct or incorrect | not established: invalid reference |

**Strict rule and payload boundary.** Profile 0.2 keeps every 0.1 field for the prompt, source references, canonical targets, native helpers, tokenizer and chat template. It adds the user-selected study field `strict_integer_success = format_conformant AND native_verdict`, with native verdicts reported separately and every assigned response in the denominator. The bound scoring module implements four rules:

- the native input is the payload with outer ASCII whitespace trimmed;
- the native verdict is the unchanged `is_equiv`, with any exception counted as false;
- conformance is the unchanged grammar check;
- the payload keeps every generated ID and the finish reason, and drops only a final declared EOS ID.

The declared EOS IDs are 151645 and 151643, from the retained generation config. Decoding uses `skip_special_tokens=False` and `clean_up_tokenization_spaces=False`.

**Frozen expectations.** Expectations were frozen at 09:05:44 UTC, before any matcher or tokenizer call. They contain:

- the MC0.2 per-case verdicts, taken unchanged;
- the assignment's aggregates;
- fourteen payload-boundary cases;
- the fifteen targets and the token plan.

Every check then passed on its first execution.

| Check | Result |
|---|---|
| Replay of the 4,569 retained cases | no mismatch in native input, verdict or conformance |
| Development probes under the strict rule | 48 pass (canonical and outer whitespace), 600 fail |
| Canonical reference integers | 978 of 981 pass; the three `geometry/187.json` failures are retained |
| Wrong integers | 0 of 2,940 pass |
| Native accepts, nonconformant | 180: 120 task-specific, 40 ambiguous, 20 `\!`-spaced |
| Fifteen prompts and targets | equal to the MC0 inputs; all five parents reserved, established, integral, free of lexical hits, response-compatible and parity-feasible |
| Fifteen token rows, real tokenizer, CUDA hidden | equal to the MC0 rows; 62 value, 92 supervised and 1,845 total tokens, maximum 182; generation input equals the answer-free prefix |
| Payload boundary | 14 of 14 as frozen |

The boundary cases include the required refusal. An internal `<|im_start|>` stays in the payload as `11<|im_start|>34` and fails conformance. `skip_special_tokens=True` would have produced a conformant `1134`. The payload rule behaves the same way for other inputs:

- an internal `<|endoftext|>` and a doubled terminal EOS stay visible;
- a no-break space and fullwidth digits are neither trimmed nor normalized;
- `1134 .` is not cleaned to `1134.`.

A tokenizer launch failed before Python started, because `/usr/bin/time` is absent on dev-box-gpu. It wrote no output and its log is retained.

## MC1.2 — Bounded base-only probe

**Lock and route.** The runner pins the byte-reproducible MC1.1 input bundle `efb0712f…`. Before the lock it verified:

- the bundle and all three MC1.1 pass records;
- the ten model files against receipt `ac6bcca9…`;
- the 44 pinned distributions of environment lock `a2d94762…`;
- the chat template, EOS and pad IDs;
- free GPU memory and the shared endpoint.

It also re-derived all fifteen token rows. The exclusive lock `b9ebafc6…` was written at 09:09:15 UTC, 3.7 s after process start.

The route is r2a's:

- bf16 with SDPA attention and TF32 off;
- four CPU threads, a 0.52 GPU memory fraction and `CUBLAS_WORKSPACE_CONFIG=:4096:8`;
- eval and inference mode;
- torch 2.9.1 and transformers 4.57.6 on an L4.

The seed is 0. Decoding is greedy, with one sequence and at most 32 new tokens from the prompt-only input. Repetition penalty 1.0 follows r2a. It overrides the retained config's sampling defaults: temperature 0.7, top-p 0.8, top-k 20 and repetition penalty 1.1.

**Numerical gate.** The run used exactly the ceiling of 15 measurements plus 92 substitutions. Comparisons reuse the saved measurement outputs, with no extra baseline or truncated-prefix forward.

| Check | Tolerance | Result |
|---|---|---|
| Model loss vs mean saved log p over all 92 supervised tokens, terminators included | 1e-4 | max 3.1e-7 |
| `fsum` re-summation over the frozen masks | 1e-9 | exact |
| Fixed-shape future substitution at every supervised position | 1e-6 | max 0.0; IDs changed at 92/92; next-position logits changed at 92/92, smallest maximum change 18.06 |

**Outcomes.** All fifteen responses fail on every field. Every one of them reaches the 32-token cap before giving any answer: 480 of 480 output tokens. No special token occurs inside a payload.

| Parent | Strict | Native | Format | Finish | Each response begins |
|---|---:|---:|---:|---|---|
| `algebra/846.json` | 0/3 | 0/3 | 0/3 | length ×3 | "To find the sum of the squares of the solutions…" |
| `geometry/673.json` | 0/3 | 0/3 | 0/3 | length ×3 | "To find the length of the median…" |
| `intermediate_algebra/279.json` | 0/3 | 0/3 | 0/3 | length ×3 | "To solve the given problem, we start by analyzing…" |
| `prealgebra/1331.json` | 0/3 | 0/3 | 0/3 | length ×3 | "To solve the problem, we need to find the smallest integer…" |
| `prealgebra/1482.json` | 0/3 | 0/3 | 0/3 | length ×3 | "To determine the number of distinct diagonals…" |

Each release is 0/5 on every field. The joint native × format table has all 15 responses in the native-false, format-false cell.

**Likelihoods.** The table gives the teacher-forced likelihood of the canonical answer. Means are nats per token. Top-1 hits count value positions whose teacher-forced argmax is the reference digit.

| Instance | Target | Full-answer mean | Value sum | Value mean | First digit log p | Top-1 hits |
|---|---:|---:|---:|---:|---:|---:|
| `algebra/846` Oct | 1134 | −2.629 | −15.336 | −3.834 | −2.429 | 0/4 |
| `algebra/846` Nov | 1176 | −2.714 | −15.864 | −3.966 | −2.427 | 0/4 |
| `algebra/846` Dec | 92 | −3.152 | −11.480 | −5.740 | −8.375 | 0/2 |
| `geometry/673` Oct | 2379 | −3.494 | −20.555 | −5.139 | −8.711 | 0/4 |
| `geometry/673` Nov | 1515 | −3.170 | −18.637 | −4.659 | −3.314 | 0/4 |
| `geometry/673` Dec | 4468 | −3.074 | −18.306 | −4.577 | −9.856 | 0/4 |
| `intermediate_algebra/279` Oct | 14424 | −2.521 | −16.776 | −3.355 | −3.879 | 1/5 |
| `intermediate_algebra/279` Nov | 11961 | −2.581 | −16.480 | −3.296 | −3.634 | 0/5 |
| `intermediate_algebra/279` Dec | 11458 | −2.572 | −15.880 | −3.176 | −3.639 | 0/5 |
| `prealgebra/1331` Oct | 509 | −3.153 | −12.470 | −4.157 | −7.774 | 1/3 |
| `prealgebra/1331` Nov | 867 | −3.725 | −16.935 | −5.645 | −10.324 | 0/3 |
| `prealgebra/1331` Dec | 454 | −3.260 | −14.473 | −4.824 | −9.124 | 0/3 |
| `prealgebra/1482` Oct | 366795 | −3.262 | −24.843 | −4.141 | −5.462 | 0/6 |
| `prealgebra/1482` Nov | 22790 | −3.526 | −24.590 | −4.918 | −3.850 | 0/5 |
| `prealgebra/1482` Dec | 50720 | −1.967 | −13.726 | −2.745 | −4.957 | 0/5 |

Three observations follow:

- At the first answer position the teacher-forced top prediction is ID 1249, "To", for all fifteen. The same token begins every generated response.
- Top-1 predictions match the reference digit at 2 of 62 value positions.
- Every value-only mean lies below −ln 10 ≈ −2.30.

These are descriptive facts about the answer-only frame, not a measure of mathematical ability.

**Timing and resources.** The process took 17.6 s against the 600 s ceiling: the lock at 3.7 s, measurements done at 4.7 s, the gate at 6.9 s and generations at 17.5 s. Peak allocated GPU memory was 1.31 GB. The shared endpoint stayed healthy, and GPU use returned to its prior 6,950 MiB.

**Pre-lock dry run.** Before the lock, the exact runner bytes ran end to end on a randomly initialized miniature Qwen2, and the verifier agreed with its output.

`SUBSTITUTE_JUSTIFICATION`

- Substitute: a randomly initialized miniature Qwen2 in place of the pinned checkpoint, with the real tokenizer, input bundle and settings.
- Replaces: model weights only, so every runner and verifier code path executes before the real lock exists.
- Real option: the locked run itself; a code failure after the lock could not be retried.
- Proof limit: diagnostic only. Its likelihoods, gate values and generations carry no scientific meaning, supply no qualification evidence and are never pooled with the probe.

An independent verifier, written separately from the runner, rechecked the real run from its saved files alone:

- the likelihood sums and means;
- all 92 gate records;
- every payload, re-decoded through the tokenizer backend;
- native verdicts from the pinned matcher, and conformance by a regex-free implementation.

It agrees on every row.

## Interpretation

**This is an observed floor on the fixed batch and profile: 0/15 strict.** Under the assignment's rule, a floor stopped automatic expansion and training. The checkpoint never produced a bare integer; it began a worked explanation that 32 tokens cut off. The observations establish format nonconformance and length censoring. They do not establish formatting as the only cause of failure, predict what a longer response would contain or show whether this model can solve these problems. The value-token likelihoods are descriptive full-vocabulary probabilities under teacher forcing; comparison with −ln 10 is not a chance-normalized reasoning test.

These are five development parents from four subjects, not fifteen independent families. The result does not establish:

- a population accuracy or a confidence interval;
- an exposure effect or a fidelity margin;
- post-training C headroom;
- a verdict on 0.5B for future training.

The old 24-parent audit and 18-parent training proposal were deferred at delivery. The [2026-09-28 campaign assignment](math-calibration-campaign-assignment-20260928.md) now specifies a fixed model/prompt screen, a conditional source audit and a fully bounded paired pilot. Its new inputs and locks are prospective; no MC1 result is replaced.

**Acceptance review, 2026-09-28.** The archive hash and all 63 file entries verify. CPU replay reproduces the 4,569 outcomes and result byte for byte; real-tokenizer replay with CUDA hidden reproduces the fifteen token rows, fourteen boundary cases and receipt. The saved real-run verifier reproduces its result byte for byte. Separately written code recounts the masks, all 92 substitutions, lock/event order, six task-specific annotation families and fifteen generations. It confirms the reported values without a new forward pass. MC0.2, MC1.1 and MC1.2 close within that scope.

The miniature-model run is retained as historical diagnostic evidence and contributes nothing to acceptance. Its stated reason—avoiding a possible failure after the real lock—does not establish the necessity required for a test substitute. Future qualification uses the real selected checkpoint and already reserved source inputs. The recorded missing `/usr/bin/time` failure occurred before Python and is not a model-run retry. Neither issue is hidden or reclassified as real-model proof.

## Retention and reproduction

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-math-mc1-baseline-20260924-packet.tar.gz`, SHA-256 `4cebcfbf497b0dd48bb88c29f202d9cf29a0b2e3decc5cd15393d1a3923b1b03`, 63 files. It holds:

- all ten scripts;
- the amendment, annotations, amended profile and frozen expectations;
- the CPU replay, population, tokenizer and boundary results;
- the input bundle;
- the dry run and its verification;
- the execution lock, likelihoods, gate records, generations, events, completion record, verification and descriptive table;
- console logs and a README with reproduction commands.

Every attempt is retained. Bytecode caches and the dry run's regenerable miniature weights are excluded; the weights' digests are kept. The GPU working copy is `dev-box-gpu:/home/lizhao.1337/bencheval-math-mc1-baseline-20260924/`. The MC0 packet is mirrored byte-identically on dev-box-gpu at the same home-directory path.
