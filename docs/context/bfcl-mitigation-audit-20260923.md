# BFCL retrospective family audit — 2026-09-23

Status: the author-side audit pass is complete; **independent mechanical review is complete (2026-09-23: hashes, pins, 852/852 expectations recounted, 858/858 verdicts replayed through an independent checker invocation, derived answer sets exact); semantic signoff of the 16 remaining candidates is deferred while they stay development-only, and BM0.2 admission remains open**. This packet follows the corrected [research design](bfcl-mitigation-research.md) and [contract](../api/bfcl-mitigation-contract.md). It does not freeze BM1.1 or establish mitigation, fidelity, or E2E success.

## Scope and provenance

The denominator is exactly the 20 source families from GPU pilot 1, ten `multiple` and ten `parallel_multiple` cases. Pilot 2's 16 families are a subset. All remain development-only. This audit is retrospective and is performed by the pilot author; no independence from that author or prior knowledge is claimed. The audit script reads pinned source questions/answers and the prior protocol's source pins and assignment list. It does not read predictions, scores, model weights, or training logs.

Each family has three explicit numeric values, precise question-span and answer-path bindings, units, task-derived reference calls, unchanged tool definitions and other arguments, and a note on the construct being measured. The complete 60-instance finite domain is checked. No range, arbitrary new value, or general-purpose generator is qualified. Shared references change together in `parallel_multiple_13`, `parallel_multiple_22`, and `parallel_multiple_25`.

The [compact receipt](bfcl-mitigation-audit-20260923.json) binds `bfcl-eval==2026.3.23`, the source and scorer bytes from `gorilla@6ea57973c7a6097fd7c5915698c54c17c5b1b6c8`, the actual parser hash, the script, the source protocol, the full private packet, and every family's disposition. `qwen3-1.7b` selects the existing non-FC checker name-normalization convention only; no model was called.

## Observations

| Check class | Count | Observed result |
|---|---:|---|
| Task-derived reference calls | 60 | All accepted |
| Enumerated declared answer alternatives, including optional omissions | 114 | All accepted |
| Reversed parallel-call order | 30 | All accepted |
| Wrong or missing required arguments, extra arguments, stale instances, missing/duplicate parallel calls, partially changed shared values, and reversed coordinates | 648 | All rejected |
| Candidate semantic spelling alternatives | 6 | Two accepted, four rejected; observations require interpretation |
| Total direct native parser/checker probes | 858 | Zero mismatches against the 852 predeclared mechanical expectations |

These checks strengthen the earlier single-reference transport probes. They do not establish that the task-derived call expectations are independently correct, that all semantic alternatives have been discovered, or that a model preserves capability on the variants.

## Four unresolved lexical contracts

| Source family | Candidate spelling rejected by the native checker | Accepted spelling used in the source | Interpretation and disposition |
|---|---|---|---|
| `multiple_16` | `wild tigers` | `wild tiger`, `tiger` | A plural common-species reference is rejected; the schema does not declare an enum. Excluded from new calibration; no adjudication. |
| `parallel_multiple_13` | `aluminum` | `Aluminium`, `aluminium` | Reproduces the earlier spelling concern. Excluded; the original pilot remains unchanged. |
| `parallel_multiple_24` | `Apple Inc.` for the withdrawal company | `Apple`, `AAPL` | The schema describes a company without a closed vocabulary. Service support for the expanded name is unresolved. Excluded; no adjudication. |
| `parallel_multiple_25` | `Apple Inc.` for the investment-cost company | `Apple`, `AAPL` | The same unresolved company-name contract occurs in another task. Excluded; no adjudication. |

The two accepted spelling probes are `Dec.` for the solar-farm month and case-only `Marble` for the sculpture material. Native string normalization accounts for these acceptances; they do not certify the completeness of other string argument alternatives.

The four rejected candidates are **not four proven errors by executable real tools**. The retained descriptions and schemas do not resolve their complete service-side lexical contracts. This is sufficient to withhold scientific admission under the standing validity rule, but not to repair the official answer sets. The observed four-of-twenty flag count is not a BFCL population error-rate estimate. Six targeted spelling probes cannot establish exhaustive semantic coverage.

The other 16 families have no material defect identified by this bounded pass; independent semantic signoff is deferred while they remain development-only. All 12 shared training families in pilot 2 are among those 16. Two of pilot 2's four untouched families, `multiple_16` and `parallel_multiple_24`, are now flagged. Do not recompute a filtered historical transfer score. The previously observed loss on the solar-farm item remains in the original record.

## Consequences for the next development packet

Keep the four unresolved cases out of new calibration. The selected route closes their disposition by exclusion, without adjudication or answer/scorer repair. Questions, descriptions and schemas also supply contract evidence; here they do not establish complete service-side lexical contracts. The possible-answer file is the native scoring authority, not a sufficient semantic oracle. The remaining cases cannot supply a powered result: the pilot-2 training subset already saturated under family-matched training, and this audit does not measure post-training control headroom.

The recorded independent mechanical review covers hashes, pins, the complete probe recount/replay and exact answer transport. Its question-readability check names four cases, not all 60 instances; semantic signoff of the 16 remaining candidates is deferred. The receipt records the reviewer's assertions, without a separately bound review-execution artifact. This cross-check reverified the unchanged archive and installed pins; it does not claim another independent replay. Fresh family admission still requires independent task/domain/default/binding review. A maintained qualification runner and focused checks remain part of BM0.2's subsequent implementation packet; the retained one-off script is a research reproduction artifact, not product tooling. BM0.2 stays unchecked.

The prospective rule distinguishes the 25 named model/manual-development families from S2's earlier source-wide mechanical name-transport probe, which is declared non-disqualifying. Fresh eligibility still requires sibling review and a family partition before base-model screening. The subsequent [400-item candidate census](bfcl-mitigation-census-20260923.md) records coverage, optional-argument risks and grouping constraints without admitting a confirmation cohort.

## Retained artifacts and execution

Execution: `/home/lizhao.1337/BenchEval-r5/.venv/bin/python /home/lizhao.1337/bencheval-bm02-audit-20260923.py` on `dev-box-cpu`, exit 0. The output directory is exclusive; rerunning against the same destination refuses instead of overwriting evidence.

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-retrospective-20260923/retained-audit-packet.tar.gz`, SHA-256 `aa6eb91a449a8f42c6746b03c5173926728184c05326b30bd04c9b2897e3952d`. The eight-file archive retains the script, source protocol, prior native-code verification, full family/variant packet, every constructed call and native result, audit receipt, mismatch record, and their inventory. It contains task data and remains outside the repository. The repository retains only this interpretation and the compact metadata receipt.

No GPU or provider was used. No historical evidence, score, installed package, source answer, model checkpoint, or production code was changed.

### Constructed-input proof boundary

`SUBSTITUTE_JUSTIFICATION`

- Substitute: the script's `FAMILIES` call expectations, enumerated accepted calls, and negative/semantic probes passed through `probe` are constructed diagnostic inputs.
- Replaces: no actual recorded model response is overwritten or presented as a generation. The constructed inputs provide precisely controlled answer candidates for direct parser/checker interrogation.
- Necessity: a real model cannot be required to emit each specific missing argument, wrong value, duplicate call, or spelling on demand. Each assertion concerns how the real parser/checker handles that exact input.
- Real option: the installed pinned parser/checker and filesystem are used directly. Existing real generations cannot cover every specified invalid-input case deterministically.
- Proof limit: these observations establish only direct parser/checker behavior and finite-domain transport. They do not provide model, training, semantic-service execution, integration, E2E, or readiness acceptance evidence.
- Real proof: the prior GPU pilots retain real generations with their existing limitations. New BM1.1 calibration, BM3.1 native lifecycle proof, and independent semantic admission remain unperformed; this diagnostic packet does not replace them.
