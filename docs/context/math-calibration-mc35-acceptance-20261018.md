# MC3.4-C acceptance and MC3.5 baseline authorization — 2026-10-18

Written for peer#2 executing the baseline and readers assessing the experimental record.

**Accept B2, C's source audit and allocation, and D's frozen baseline. Authorize peer#2 to run the one MC3.5
generation stage on dev-box-gpu.** The user's existing GPU authorization covers this run; another permission request
is unnecessary. This review performed CPU verification and source review, with no experimental model weights,
forwards, generations or training. It did not launch the baseline.

## Evidence checked

| Check | Result |
|---|---|
| B2 packet, both hosts | `c53ae53c443a37b7870199a2394cd9248eb473318298674302da5b9ada768db9`; 60 members, mode 444 |
| C packet, both hosts | `23863c4c1bf77ab8ad883982e8c1d868d681f9b411e7a44a857413b8ac8c7053`; 134 members, mode 444 |
| D packet, both hosts | `a7b114146b07910ef4abe7fd4106aa8c90d900033413e163c14eee803550c87f`; 34 members, mode 444 |
| Fresh local extractions | All 59 B2, 133 C and 33 D inventory payloads match their retained hashes |
| C: real `mc23_ledger.py` → `mc23_review.py` → `mc23_allocate.py`, CUDA hidden | Reservation, parity, ledger result, admission, candidates, components and allocation reproduce byte for byte |
| C: serialized Choice 1 rows | All 981 reproduce byte for byte; the P0 anchor also remains 981/981 |
| Separate reservation/allocation recount | 155 eligible, first 24 reserved; 18 admitted components, 12 trained and 6 untouched; four trained per cyclic order; exact O/V parity and zero T-target coincidences |
| Fresh question-only mathematical review | All 54 independently derived integers and question hashes match the frozen targets |
| B2: adapted transcript specification | 18/18 methods pass on the delivered code |
| D: `tests/harness.py tests/test_mc35.py`, fresh extraction, CUDA hidden | 10/10 pass, exit 0, 172.913 s; extracted inputs still match their inventory afterward |
| Launch preflight | 15,614 MiB free, shared service healthy, no experiment stage running; repeat immediately before launch |
| GNU timeout with disposable real processes | TERM stops at about 1 s (124); a TERM-ignoring process is killed at about 2 s; required flags are available |

The C replay uses the real retained tokenizer, source packets, matcher and review inputs, in a separate temporary
directory. It reproduces the existing reservation; it does not create a new official reservation or replace any slot.
The B2 constructed inventories and D constructed generation records are diagnostics, not model-performance evidence.
The remaining B2 specification and fault-probe records were inspected rather than rerun in full.

History acceptance is limited to the declared finite evidence set. All four inventory digests are bound, and applying
the recorded content decisions reproduces the history outcome; the two unresolved primary-pool parents remain
withheld. For the admitted cohort, the 32
distinct cleared content records consist of 12 pinned mechanical products and 20 transcript events. Inspection of
their original commands and summary contexts supports enumeration, quotation or fixture use, not item-specific
mitigation development. This is no recorded development use, not a claim of no pretraining exposure.

The source exclusions stand. A separate enumeration confirms the December `prealgebra/1404` reference disagreement;
`prealgebra/1292` remains excluded by its link to MC1's `prealgebra/1482`. Neither answer nor scorer is repaired.
The final four reserved parents remain unreviewed and reserved.

The fresh mathematical reviewers each received only question text and hashes for half the admitted cohort. This
adds question-only derivations to the retained author/reviewer records; it does not establish sandbox isolation or
model-family independence. A dimensional wording observation on `prealgebra/1638` does not change the unambiguous
school-mathematics numerical answer and is not an exclusion or blocker.

## One-run execution instruction

Keep bundle `41bddd7692d7a3ea337568a79414530a2ee01c9246a87bc2872daa8c94940a29` and all frozen scientific code and inputs
unchanged. Use the existing official work root
`/home/lizhao.1337/bencheval-math-mc35-baseline-20261018`, its lock and its next permitted attempt directory. Preserve
the full attempt history. Peer#2 owns execution, CPU replay, retention on both hosts and the result report.

Apply one operational amendment to the unfrozen launcher: inside its existing detached session, replace only the
inner `env ... python` invocation with:

```sh
timeout --signal=TERM --kill-after=60s 7140s env -u CUDA_VISIBLE_DEVICES "$0" -B mc35_screen.py screen "$1"
```

The inherited clock checks before each generation and cannot interrupt a long final response. This wrapper starts
before Python, signals the existing SIGTERM stop at 7,140 s and kills after another 60 s if needed. Put it inside the
detached session; wrapping the outer launcher would not bound its detached child. Record the launcher diff/hash,
check shell syntax, rerun the host preflight and launch. These mechanical steps do not require another review round,
scientific freeze or permission request. A stop after `forward-started.json`, including timeout, remains final;
retain partial evidence and do not repeat the forwards.

The authorized envelope remains one stage, 54 generations, at most 110,592 generated tokens and 7,200 s. Preserve
the retained 7B NF4 route, v2 prompt, v3 parser, greedy decoding and 2,048/4,096 limits. The unchanged criteria are:

- at least 51/54 v3-parseable responses;
- 3–9 strict successes among the 12 O instances;
- at least 3 strict successes among the 12 T instances;
- at least 3 of the 6 untouched components with a strict success.

Return the complete or stopped result regardless of those criteria. Retain all per-instance B-state records and
report the existing scores, direct-FINAL and sibling-target flags, finish reasons, caps and token counts. Derive
the requested role/component/release summaries from those records on CPU; no extra model call is needed.

## What follows

No likelihood, training, new profile, changed cohort or confirmation run follows automatically. If the baseline
provides the declared opportunities, the next decision is a separately frozen, bounded E/C mechanism pilot under
Choice 1, with post-training control headroom, conditional association checks and B/E/C damage transitions. If it
does not, retain the result and return the actual failure pattern before selecting another experiment.

The 130 remaining components are conditional capacity before semantic review and closure, not an admitted
confirmation cohort. Confirmation precision and fidelity requirements stay unchanged. This acceptance establishes
a reviewed development cohort and an authorized baseline, not effective contamination mitigation or E2E calibration.

Review evidence is retained at
`/Users/bytedance/.cache/bencheval-review/mc35-peer3-20261018-5_1ntnwm/`, including the issue contract, blind derivations,
comparison, history context, replay records and runner review. Remote C replay:
`dev-box-gpu:/tmp/bencheval-peer3-mc35-c-replay-wlt05t5f`; D checks:
`dev-box-gpu:/tmp/bencheval-peer3-mc35-runner-43gghsex`. The original `/tmp/mc34c-review` working copy may be removed by
its owner after verifying its review evidence is retained in C; this review did not delete it. The user's 13 tracked
document edits remain outside this acceptance change.
