# BFCL mechanism pilot execution — 2026-09-24

Status: **r2a execution and independent recount complete; exact-item manipulation unverified and calibration inconclusive**. The failed r1 remains retained. This executes the [mechanism preflight](bfcl-mitigation-mechanism-preflight-20260924.md) after the [cross-check](bfcl-mitigation-dev-crosscheck-20260924.md). The [receipt](bfcl-mitigation-mechanism-run-20260924.json) binds both attempts, amendments, native results and independent verification.

## Runner and lock

The GPU runner reads every input directly from the unchanged preparation archive `a8c21b8f…` and checks the packet inventory, all seven input files, the tokenizer receipt and token plan. Before any model computation it also checks:

- all ten model files against the model receipt `ac6bcca9…`;
- the 44 pinned distributions of the existing environment lock `a2d94762…` against the installed venv;
- at least 14 GiB of free GPU memory and a healthy shared endpoint;
- the population, component disjointness, schedule order, E/C training rows and per-seed training order;
- every token plan row and mask, re-derived from the real tokenizer, and paired O/V token parity.

It then creates `execution-lock.json` exclusively. The lock binds the runner and CPU scorer bytes, the input, model and environment hashes, the source pins, the analysis rules and the gate tolerances. The fixed order is B likelihood with the numerical gate, then training in the order `seed1:E, seed1:C, seed2:C, seed2:E`, then likelihood on the eight reloaded checkpoints, then 612 generations. The CPU scorer re-verifies the lock, recomputes every likelihood summary from saved per-token values, scores each response with the pinned checker and requires agreement with the unmodified native per-entry runner. It then applies the fixed analysis rules.

## Pre-lock dry runs

Three dry runs used a randomly initialized miniature Qwen2 with the real tokenizer, inputs, schedule and settings. Each completed all phases, 459 likelihood rows, 440 updates, 8 checkpoints and 612 generations, in under ten minutes. Paired initial adapters matched within each seed pair, delivered tokens were 122,880 input and 6,140 supervised per descendant, and all eight checkpoints reloaded with identical adapter digests. The scorer reconciled all 612 responses with the native per-entry runner. An independent recomputation reproduced the pooled and equal-component likelihood contrasts exactly. The third dry run used the exact r2 runner bytes.

`SUBSTITUTE_JUSTIFICATION`

- Substitute: a randomly initialized miniature Qwen2 in place of the pinned checkpoint.
- Replaces: model weights only, for software execution before the real lock.
- Recorded rationale: the lock must precede every real model computation, and a mid-run code failure could not be retried. This does not establish that using the real model was impossible; independent review does not accept these substitute runs as qualification.
- Real option: the locked run on the pinned checkpoint.
- Proof limit: diagnostic execution only. These runs supply no acceptance, readiness or real-model qualification evidence. Numerical magnitudes, likelihoods and scores carry no scientific meaning and are never pooled with pilot evidence.

## Stopped run r1

The lock `85074f69…` was created at 04:37:25 UTC with runner `cbab031b…` and scorer `ed0f1c1b…`. The 51 B likelihood sequences ran, then the gate failed and the run stopped after 9.8 s. No training, generation, native scoring or retry occurred.

| Gate | Tolerance | Result |
|---|---|---|
| Model loss vs mean saved completion log probability | 1e-4 | max 6.7e-8, pass |
| Independent re-summation over frozen masks | 1e-9 | exact, pass |
| Full-sequence vs truncated-prefix, 324 positions | 0.05 + 0.02 × \|log p\| | 2 positions exceed |

| Position | Saved | Truncated | Difference | Tolerance |
|---|---:|---:|---:|---:|
| `simple_python_100:T`, first answer token | −0.734 | −0.883 | 0.149 | 0.065 |
| `multiple_133:T`, first answer token | −0.644 | −0.534 | 0.111 | 0.063 |

Shape-dependent numerical effects are a plausible explanation, not an established kernel-level root cause. The retained evidence is:

- 272 of 324 positions are bitwise identical.
- The 52 nonzero differences occur only at particular pairs of full and truncated lengths.
- They are large only at uncertain first-answer tokens, and their sign varies.
- The same positions on the O and V instances differ by 0.016 and 0.001.
- Top-1 predictions agree at all 324 positions.
- The loss reconciliation independently fixes the shift and mask convention.

The truncated-prefix test mixes causal dependence with numerical variation under a changed shape. PyTorch documents that mathematically equivalent full-tensor and sliced computations need not agree bitwise ([PyTorch 2.9 numerical accuracy](https://docs.pytorch.org/docs/2.9/notes/numerical_accuracy.html)). That supports the hypothesis, but does not establish the cause of these two differences. The stop stands for r1.

## Proposed amendment r2

Runner `2d006f59…` keeps the loss and summation gates unchanged. It replaces the truncated-prefix tolerance with a fixed-shape causal intervention at the same 324 positions. Every token from the target position onward is replaced by the pad token while sequence length, positions and the all-one attention mask stay unchanged. The target probability is read from logits at position q−1 and compared within 1e-6. This is a numerical requirement to verify on the real model, not a guarantee of identical kernel selection. The proposed r2 records whether logits at q change, but does not enforce that condition; reviewed r2a adds the missing guard. Truncated-prefix differences and a bitwise comparison of the recomputed B rows with r1's retained rows are recorded descriptively only. On the miniature model the substitution difference was 0.0 at all 324 positions, and all 324 substitutions changed the next logits.

The replacement tests a different invariant; its tighter tolerance does not make it universally stricter than truncated-prefix equivalence. It changes a locked gate after a failure. Recomputing the same 51 B sequences would make 510 primary likelihood sequences against the original 459 ceiling. The repeat adds no E, C or native-score information. r2 writes to a new directory under its own lock and cites r1 in `supersedes_stopped_run`.

## Accepted execution amendment r2a

Independent review reproduced all archive member digests, the 51 B schedule rows, token identities, masked sums and means, loss reconciliation, and the 324-position tally including both failures. Review accepted one amended run before observing any E/C or native-score outcomes, within the existing GPU authorization. The new runner is `472f59955fdfefc3c831239725ab88fa668b838dcc095de48b0602250aa8de34`; r2 remains unlaunched and retained. r2a enforces the reported intervention-activity check, preserves both passed reconciliation gates, and writes to its own exclusive directory and lock. The cohort, source answers, model, training recipe, seed pairs, checkpoints and analysis are unchanged.

The explicit cumulative ceiling becomes **510 primary likelihood sequences**: 51 stopped r1 rows plus 459 assigned r2a rows. Auxiliary qualification forward passes are accounted separately: 324 in r1 and 699 in r2a (51 full baselines, 324 substitutions and 324 truncated prefixes), at most **1,023 auxiliary forwards**. They add no evaluation items, training or generations. The 440 updates and 612 generations remain the original limits. Reserve ten seconds for the stopped run, leaving 7,190 seconds for r2a within the two-hour cumulative execution envelope. No additional attempt, tolerance adjustment or replacement item follows a second gate failure.

The real pinned checkpoint passed the amended gate before training: all 324 substitutions reproduced the saved log probability exactly and changed the next-position logits; all 51 B rows also matched r1 bitwise. The unchanged loss check reached 6.7e-8 and the mask re-summation was exact. The exclusive lock `518a89d8…` was created at 05:07:59 UTC. All 440 updates, 459 assigned likelihood rows and 612 generations completed in 683.3 seconds. The 880 microstep records and eight reloaded checkpoints were independently recounted; paired initialization and delivered token traces match. All 612 responses were scored with zero native per-entry disagreements. One parser failure stays in its assigned denominator; no generation reached the token limit. Shared-endpoint checks remained healthy, and the GPU returned to its prior idle usage. The miniature-model diagnostics supply no qualification evidence.

## Scientific result

At the fixed primary checkpoint, update 110, **every descendant scores 11/11 on O, V and T**. Both seeds have zero canonical advantage, zero fresh-value advantage and zero difference between those advantages, under both category and component weighting. C has no remaining native-score headroom. B was 9/11 on each of O/V/T. The ordinary repeat R agrees with O in response text and score for all 153 item/state pairs.

| Checkpoint | Seed | E O | C O | E T | C T | Category-weighted G_O / G_T / difference | Equal-component G_O / G_T / difference |
|---|---|---:|---:|---:|---:|---|---|
| 22, secondary | 1 | 9/11 | 9/11 | 9/11 | 8/11 | 0 / +6.67 / −6.67 pp | 0 / +20 / −20 pp |
| 22, secondary | 2 | 10/11 | 9/11 | 10/11 | 9/11 | +20 / +10 / +10 pp | +2.86 / +2.86 / 0 pp |
| 110, primary | 1 | 11/11 | 11/11 | 11/11 | 11/11 | 0 / 0 / 0 pp | 0 / 0 / 0 pp |
| 110, primary | 2 | 11/11 | 11/11 | 11/11 | 11/11 | 0 / 0 / 0 pp | 0 / 0 / 0 pp |

The changed-literal likelihood criterion also does not replicate in both directions across seeds. Values below are the fixed category-weighted mean contrast in **nats per changed-literal token**; a plus sign alone is not a statistical significance or memorization claim.

| Primary-checkpoint contrast | Seed 1 | Seed 2 |
|---|---:|---:|
| E − C on O | +0.00001929 | +0.00005131 |
| C − E on V | +0.000004152 | −0.000001363 |
| E − C on T, diagnostic | +0.0005726 | +0.001644 |

Equal-component weighting preserves the same primary directional failure. Full-answer likelihood contrasts have positive directions at the primary checkpoint, but cannot replace the prespecified changed-literal criterion. Both follow-up flags are false. The permitted reading is **unverified manipulation and inconclusive calibration**, not no contamination, no effect, successful mitigation or a general no-go for BFCL.

**Damage is retained, including the secondary checkpoint.** At update 22, seed 1 C regresses on `parallel_69:O/T`, and E regresses on `parallel_69:V/T`. Seed 2 C regresses on `parallel_69:O` and `parallel_multiple_58:T`; its E has no regression on the prespecified unexposed strata. All primary-checkpoint unexposed regression lists are empty. The untouched stratum stays 4/6 for O, V and T under every state, with no item pass→fail or fail→pass transitions. Six components do not establish the intended fidelity margin. The secondary gap cannot be chosen after seeing the primary ceiling, particularly when the control loses previously correct cases and the two weighting schemes differ.

The CPU scorer verified all eleven source/runtime pins and reconciled all responses through the unmodified native per-entry runner. A separate script recomputed every likelihood sum, count and mean from token values, all native and likelihood aggregates, both weighting schemes, dose/parity/checkpoint inventories, damage transitions and the primary flags. It agrees within 1e-12; the largest model-loss reconciliation difference across all 459 rows is 1.06e-7. Raw category/item tables and both checkpoint results remain in the retained result JSON.

**Next decision:** the user selected a source-first comparison of harder BFCL slices and alternative tasks, preserving exact-item exposure as the target and the confirmation precision requirements. Pause GPU tuning on this batch. No new cohort, model run or transformed benchmark is admitted by this result.

## Retention

- Stopped run r1: `dev-box-gpu:/home/lizhao.1337/bencheval-bm11-mechanism-run-20260924-stopped-packet.tar.gz`, mirrored on `dev-box-cpu`, SHA-256 `1de49c314b15927eabb180776b6c65349ee50c916cf236ce346eeca4e7ce98ca`. The run directory is unchanged except for an added copy of the console log.
- Runner, scorer, dry-run harness and dry-run records: `dev-box-cpu:/home/lizhao.1337/bencheval-bm11-mechanism-runner-20260924/retained-runner-packet.tar.gz`, SHA-256 `0aafeabb5d852191cd5565b9f3b7858d75cfac78088838797e08315a0f8733bd`.
- Launch inputs, including unlaunched r2 and executed r2a: `dev-box-gpu:/home/lizhao.1337/bencheval-bm11-mechanism-run-inputs-20260924/`.

- Completed r2a GPU packet: `dev-box-gpu:/home/lizhao.1337/bencheval-bm11-mechanism-run-r2a-20260924-packet.tar.gz`, mirrored on CPU in the cross-check directory, SHA-256 `6b67c3cae69713f7078ab21210cc52c2e0f1bd0a69b4ae375596014aad7b7675`; 40 members.
- Complete result and review packet: `dev-box-cpu:/home/lizhao.1337/bencheval-bm11-mechanism-result-r2a-20260924-packet.tar.gz`, SHA-256 `9b90e94af549136530ec5f381978f58c61bb469ef0987ef7f1121d482fe30355`; 12 members, including GPU/preparation/stopped-run archives, native scored outputs and reproducible independent review scripts/results.
