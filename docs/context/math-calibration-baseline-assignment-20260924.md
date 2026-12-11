# Snapshot math calibration: strict scoring and bounded base probe — 2026-09-24

Status: **executed on 2026-09-24; accepted within measurement scope on 2026-09-28**. The [baseline report](math-calibration-baseline-20260924.md) and [acceptance receipt](math-calibration-baseline-review-20260928.json) record the result. The prospective instructions below are retained as the executed protocol; the [next campaign](math-calibration-campaign-assignment-20260928.md) owns subsequent work. Peer#2 owns implementation and evidence; peer#3 owns protocol decisions and acceptance. This follows the [MC0 preflight](math-calibration-measurement-preflight-20260924.md) and its [cross-check receipt](math-calibration-preflight-review-20260924.json). This original assignment did not adopt the proposed 18-parent training study.

## Decisions and evidence boundary

MC0.1 and MC0.3 are accepted within their source/tokenizer scope. The seven CPU scripts reproduce twelve retained artifacts byte for byte; the real tokenizer replay reproduces all 981 token rows and its receipt. A separate count from token IDs and masks reproduces 265 primary candidates, 163 with parity, and 158 unreviewed with parity. An independent matching calculation confirms a balanced cyclic capacity of 156 parent paths. These are not independently admitted families.

MC0.2's native verdicts and conformance predictions reproduce, including all 648 development probes, 978/981 canonical round-trips and 2,940/2,940 wrong-integer rejections. Its generic semantic labels for arbitrary units, degrees and dollar decorations are not qualified: a preserved numeric payload does not prove correctness for the question's units or requested quantity. Publish an annotation amendment before model execution. Keep the original packet and receipt unchanged.

**USER_DECISION, 2026-09-24:** for the separately named snapshot calibration, primary success requires both acceptance by the unchanged native matcher and compliance with the declared integer-only response format. Retain native scores unchanged as a separate result. This explicitly changes the study measurement rule; it is not an official MATH/BFCL score or a patch to the native matcher.

Let `s` be the entire decoded response payload with only outer ASCII whitespace removed. Bind:

```text
format_conformant = fullmatch("0|-?[1-9][0-9]*", s)
native_verdict = unchanged_native_matcher(s, raw_source_reference)
strict_integer_success = format_conformant AND native_verdict
```

Every completed assigned response stays in the denominator. A blank, explanation, decimal, fraction, interior whitespace or other nonconformant response scores zero on the primary rule even when its native verdict is true. Record both fields and their joint table. Do not extract a last number, repair an answer, normalize internal text, discard format failures or relabel them as infrastructure errors. Genuine infrastructure/integrity failures retain partial results and prevent a completed-probe claim. Later E/C studies must report format behavior separately so a format-only change is not presented as improved mathematical reasoning or an exposure-specific value-learning signature.

Keep `geometry/187.json` withheld as response-incompatible. Its decimal references remain unchanged. The 60 lexical-hit parents also stay outside the primary population. The parity losses are observed token-count mismatches; changes in digit length explain some cases, but the packet does not establish one cause for every prompt mismatch.

**Do not consume the proposed 24-parent audit reserve yet.** After exactly those 24 direct removals, 134 raw unreviewed matched paths would remain and only 132 fit balanced cyclic roles, before any semantic sibling or validity losses. Neither number guarantees usable confirmation capacity. The next probe uses only the five already reserved and reviewed parents below, preserving the current unreviewed pool. The 18-parent / 12-trained / 6-untouched design remains a proposal.

## MC1.1 — Amend and qualify the strict measurement profile

**Owner:** peer#2. **Execution:** CPU/native matcher and real tokenizer only. This must pass before MC1.2.

1. Retain the MC0 packet as immutable evidence. Produce a versioned amendment that identifies the four generic decoration families (`plain_units`, `latex_units`, `degrees`, `escaped_dollar`) as requiring task-specific semantic adjudication; do not label all of them correct. Distinguish exact reference-relative arithmetic from independently established task truth. Preserve every old input and native verdict.
2. Materialize the user-selected primary rule as a separate study field. Keep the existing prompt, source references, canonical targets, native helper bytes, tokenizer and chat template unchanged. Bind the amended profile and scorer/extractor code by digest. No product schema, benchmark configuration or native code changes.
3. Freeze expectations before executing the amended CPU checks. Replay the retained 4,569 cases, with all old native/conformance verdicts unchanged. On the 648 development cases, exactly 48 canonical/outer-whitespace cases satisfy the strict rule; the other 600 fail. Reference-relative checks yield 978 accepted canonical strings and no accepted wrong integer. These checks do not admit unreviewed source answers. Explicitly retain the `geometry/187` failures and nonconformant native accepts.
4. Specify the response payload from generated token IDs. Retain all generated IDs and the finish reason; remove only the declared terminal EOS marker, then decode without discarding internal special tokens. The native-input operation remains outer ASCII trimming only. Verify this boundary with the real retained tokenizer, including an internal-special-token refusal, before inference. Do not hide a malformed generation through a general special-token cleanup.
5. Re-materialize the fifteen prompts/targets below and prove equality with the corresponding MC0 input and token rows. Generation requests contain the prompt only; likelihood references are separate. The five-parent set, all three releases and their order are fixed before model results.

**Acceptance to execute MC1.2:** retained amendment, frozen expectations, complete matching CPU outcomes, unchanged source/native/tokenizer pins, and exact prompt/token equality. A failed CPU check blocks model execution. Retain the failure; implementation-only corrections may be rechecked against the same frozen oracles before the model lock. A source/profile incompatibility or a proposed oracle change returns for protocol review. MC0.2's formal closeout follows review of the returned amendment; execution is governed by the explicit checks above, without an additional approval step.

## MC1.2 — Execute one bounded base-only feasibility probe

**Owner:** peer#2. Existing GPU authorization covers this development probe. Proceed after the MC1.1 checks pass; another permission request is not required. No training, adapters, provider calls or fresh family audit.

Use the retained `Qwen/Qwen2.5-0.5B-Instruct` revision `7ae557604adf67be50417f59c2c2f167def9a775`, model receipt `ac6bcca9400a042ead16b68ba0e1281f46fc012ba6668ea542c82d4bc375a4d8`, and the [executed r2a](bfcl-mitigation-mechanism-run-20260924.md) environment/precision/attention route. Verify actual files and settings before the execution lock. This diagnoses the existing small-model profile; it does not select a future training model or establish frontier difficulty. Do not substitute the shared 9B model or another checkpoint after a result.

The complete population is these parents in the order shown, each in `Oct`, `Nov`, `Dec` order:

| Parent | Exact canonical targets, Oct / Nov / Dec |
|---|---|
| `algebra/846.json` | 1134 / 1176 / 92 |
| `geometry/673.json` | 2379 / 1515 / 4468 |
| `intermediate_algebra/279.json` | 14424 / 11961 / 11458 |
| `prealgebra/1331.json` | 509 / 867 / 454 |
| `prealgebra/1482.json` | 366795 / 22790 / 50720 |

These are five development parents from four subjects, fifteen instances, not fifteen independent families. All source questions stay verbatim. The references in this assignment belong only in the likelihood/scoring inputs, never in the generation prompts.

Freeze an exclusive run lock containing the population/order, all input/profile/code/model/environment hashes, numerical checks and tolerances, generation settings, resource ceilings and failure rules before any forward pass. Bind the inherited r2a model/runtime settings; undeclared drift requires a pre-execution amendment, not a silent fallback. The seed, generation length and check schedule are explicitly selected here: use evaluation/inference mode, a fixed recorded seed of 0 and one greedy generation per instance (`do_sample=False`, `max_new_tokens=32`, one returned sequence). Bind native EOS and pad IDs from the retained tokenizer/config. Do not use grammar-constrained decoding or a follow-up instruction to repair a response.

**Ordered execution and ceiling:**

1. Complete the fifteen teacher-forced base measurements before any generation. Save token log probabilities and full-answer/value-only sums and means, with the same q−1 causal alignment as r2a. The token plan has 62 value positions, 92 supervised positions including terminators, 1,845 total teacher-forced input tokens, and maximum sequence length 182.
2. Retain the r2a numerical invariants: model-loss reconciliation with its declared terminator convention within 1e-4, independent re-summation within 1e-9, and fixed-shape future-token substitution with actual changed IDs/logits and agreement of the predicted target log probability within 1e-6. Check all 92 supervised positions, at most one additional sequence per position. Thus the ceiling is **15 measurement sequences + 92 causal-check sequences = 107 likelihood/check sequences**. Reuse the original measurement outputs for each comparison; do not import r2a's extra baseline/truncated-prefix schedule. Loss reconciliation and re-summation use saved outputs; no extra unrecorded warm-up or truncation experiment. Failure stops before generation and retains the incomplete attempt.
3. Generate exactly fifteen responses, at most 32 new tokens each (**480 output tokens maximum**), using the prompt-only inputs. Keep raw payload, generated IDs, finish reason, native input/verdict, conformance and strict success. Hitting the token cap is an ordinary observed generation outcome; do not retry, extend the cap or change the primary rule.

The wall ceiling is **600 seconds from process start including loading and verification**, with a fixed 30-second reservation for final evidence writes. Use the isolated existing research route on dev-box-gpu, preserving the shared service. Stop on source/model/profile drift, failed numerical checks, nonfinite values, resource exhaustion, infrastructure failure or the ceiling. Record every attempt and incomplete result; no automatic retry, alternate checkpoint, prompt change or new task substitution. No optimizer, training update or paid/provider request is part of this assignment.

## Interpretation, delivery and next decision

Report per-parent and per-release native/format/strict outcomes, their joint table, length-limit outcomes, value/full-answer likelihoods and all numerical evidence. This is a descriptive profile check; do not infer a population accuracy, confidence interval over fifteen independent samples, exposure effect or fidelity margin.

If all fifteen strict outcomes fail, record an observed floor on this fixed batch/profile; if all pass, record a ceiling. Either endpoint stops automatic expansion or training. A mixture only makes a larger development audit worth reconsidering; it does not establish post-training C headroom, useful damage sensitivity or independence. For any outcome, return for protocol review. Do not execute the 24-parent source audit or the 18-parent training proposal in the same run.

Deliver one immutable private packet with the amendment, scripts, CPU expectations/outcomes, population/prompt/token plans, execution lock, environment/model pins, numerical measurements/checks, raw generations, scores, logs and a reproduction command. Preserve failures alongside the original packet. Repository outputs are `docs/context/math-calibration-baseline-20260924.md` and its `.json` receipt, with short pointers in `docs/roadmap.md` and `docs/context/bfcl-mitigation-research.md`. No push or PR. Peer#3 reviews the returned evidence and decides the next source audit/model/profile step. Confirmation precision, sibling partition requirements and the exact-instance exposure target remain unchanged.
