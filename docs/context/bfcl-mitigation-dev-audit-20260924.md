# BFCL independent development source audit — 2026-09-24

Status: **original independent audit retained; the subsequent cross-check withholds two admissions and corrects the dependence count; BM0.2 remains open**. The original review reported 19 admissions and 18 dependence units from the [development preflight](bfcl-mitigation-development-preflight-20260924.md), with no role assignment or model computation. Its [receipt](bfcl-mitigation-dev-audit-20260924.json) remains copied unchanged from the private packet. The current disposition is [17 items in 11 conservative components](bfcl-mitigation-dev-crosscheck-20260924.md), followed by a separately prepared [bounded mechanism pilot](bfcl-mitigation-mechanism-preflight-20260924.md).

## Scope and method

Reviewer: peer#2, who did not prepare the batch. The packet was checked before review: archive and inventory digests, all nine source/answer/scorer pins against the installed `bfcl-eval==2026.3.23`, and the batch order, representative rule and category assignment against the allocation queue. No batch member appears in any mitigation-development artifact on either dev box, compressed archives included.

Each representative was read in the fixed review order: question, every function schema, and the possible-answer file. The review stopped at each category's target or review cap. Admission requires three things. Every scored field must be determined by the question or schema. There must be one required numeric slot with a unique question span and a single accepted value. The slot needs three finite values, the original first, of the same type and units, plausible under the schema, and not colliding with any other number in the question. Values were fixed before any probe ran, and no model output exists for these items.

Contract conventions used by the original review (the blanket optional-default convention below is rejected by the subsequent cross-check):

- A percent literal is its decimal value unless the schema states percent units. `multiple_49` states them and takes 2.5.
- An unrequested non-default value for an optional argument is wrong, and omission or the documented default is right.
- `num1`/`num2`-style arguments follow the order of mention.
- A schema that fixes SI units makes the conversion part of the answer. `simple_python_42` changes millihenries into henries.

## Original dispositions

| Category | Target | Cap | Reviewed | Admitted | Excluded | Not reviewed |
|---|---:|---:|---:|---:|---:|---:|
| `simple_python` | 8 | 12 | 9 | 8 | 1 | 3 |
| `multiple` | 4 | 6 | 5 | 4 | 1 | 1 |
| `parallel` | 4 | 5 | 5 | 4 | 1 | 0 |
| `parallel_multiple` | 4 | 5 | 5 | 3 | 2 | 0 |
| Total | 20 | 28 | 24 | 19 | 5 | 4 |

`parallel_multiple` stops underfilled at its cap, as the batch rule requires. Exclusions:

- **`simple_python_51`.** The tool models an isothermal process, and the answer accepts only omission or `isothermal=True`, yet the question moves from 300 K to 400 K. The consistent `isothermal=False` is rejected.
- **`multiple_179`.** The question contains no number. The required deck and hand sizes come only from description defaults, so nothing can be re-instantiated without adding text.
- **`parallel_162`.** Every number is a standard-deck fact the question relies on. Changing one contradicts the stated deck.
- **`parallel_multiple_53`.** Inequality phrasings map to boundary values by convention, and the trivia answer accepts 45 and 30 minutes, which the question never states.
- **`parallel_multiple_2`.** The requested perimeter of the radius-5 circle equals the circumference for diameter 10 asked next. The two-call answer depends on that coincidence, so neither value can change without a third call.

Admitted families, changed slot and finite domain, original value first:

| Family | Changed slot | Values |
|---|---|---|
| `simple_python_134` | investment amount | 5000, 6000, 9000 |
| `simple_python_114` | trials, keeping 5 successes ≤ trials | 10, 12, 16 |
| `simple_python_129` | annual coupon | 100, 120, 150 |
| `simple_python_100` | distance in light years | 4, 6, 9 |
| `simple_python_42` | inductance, stated in mH and answered in H | 0.05, 0.02, 0.08 |
| `simple_python_18` | number to factor | 123456, 234567, 345678 |
| `simple_python_150` | deposit | 1000, 1500, 2500 |
| `simple_python_155` | initial investment | 1000, 2000, 3500 |
| `multiple_35` | second integer | 256, 320, 448 |
| `multiple_49` | principal | 1500, 2000, 3500 |
| `multiple_150` | synaptic input rate | 200, 250, 320 |
| `multiple_133` | investment amount | 50000, 60000, 75000 |
| `parallel_16` | first call's initial investment | 2000, 2500, 4000 |
| `parallel_19` | loan amount, shared by all three calls | 400000, 350000, 500000 |
| `parallel_69` | first triangle's base | 10, 12, 14 |
| `parallel_102` | high-altitude atmospheric pressure | 0.85, 0.7, 0.75 |
| `parallel_multiple_44` | bedrooms | 3, 4, 6 |
| `parallel_multiple_58` | circle radius | 3, 4, 6 |
| `parallel_multiple_62` | initial speed, shared by both calls | 5, 6, 8 |

## Native checker evidence

All 57 variants were passed to the pinned parser and checker as constructed calls, 955 probes in all, with expectations declared before the run. Every verdict matched.

| Expected to accept | Probes | Expected to reject | Probes |
|---|---:|---|---:|
| Task-derived reference call | 57 | Missing required argument | 183 |
| Every declared answer alternative | 183 | Wrong numeric value | 180 |
| Reversed call order, parallel items | 21 | Stale value from another instance | 114 |
| Integer literal in a float slot | 6 | Extra parameter | 81 |
| | | Float literal in an integer slot | 45 |
| | | Same arguments under a distractor tool | 30 |
| | | Missing call / duplicated call | 21 / 21 |
| | | Only some shared bindings updated | 10 |
| | | Unconverted millihenry number | 3 |

Every variant answer set equals the native answers with only the bound slot replaced. The installed checker converts an integer to a float for float parameters and rejects a float for integer parameters, and the probes confirm both.

## Original semantic siblings and partition calculation

Rule: two calls are siblings when they compute the same named output from the same input roles, whatever the tool is called. Candidates came from a question-text similarity screen over all 1,000 pinned items and a tool name, description and keyword sweep. Each family's same-operation tool signatures are recorded in the script and resolved against every ground-truth call in the pool.

- **One dependence merge.** `simple_python_155` and `multiple_133` both compute the terminal amount of a principal at an annual rate over years. That leaves 19 families in 18 dependence units. Compound interest, profit and return-on-deposit tools produce different outputs and stay distinct.
- **Three development-only families.** `multiple_35` shares the GCD operation with quarantined `parallel_multiple_5`. `parallel_multiple_58` shares circle area with quarantined `parallel_multiple_1`. `parallel_multiple_62` shares the displacement tool with quarantined `multiple_4`. They may serve development, never confirmation.
- **Text-screen pairs.** Six flagged pairs are siblings. One is not: `parallel_14` is the present value of an annuity, not a future value.

Consequence for confirmation capacity:

| Allocation queue | Groups |
|---|---:|
| Total provisional groups | 136 |
| Own groups of the 19 admitted families | 19 |
| Further groups sharing an operation with an admitted family | 35 |
| Excluded batch groups not already linked | 4 |
| Remaining unreviewed groups | 78 |

Remaining marginal capacity by category, not additive: `simple_python` 45, `multiple` 15, `parallel` 29, `parallel_multiple` 14. The 78 is an upper bound: operation-level siblings of the 25 quarantined items are not yet mapped, and semantic review excluded 5 of the 24 groups read here. The most favourable illustrative confirmation need is 31 calibration families plus 59 transfer families, 90 groups in all. It does not fit.

Footprints differ widely. Seven admitted families link to nothing outside their own group: `simple_python_129`, `simple_python_134`, `simple_python_150`, `simple_python_42`, `parallel_16`, `parallel_19`, `parallel_multiple_44`. The kinematics, circle, GCD, compound-interest, future-value and triangle-area operations recur across the pool and account for most of the 35.

## Original recommendation (superseded)

The partition granularity is a design choice with large capacity consequences. Operation-level siblings follow the preflight's instruction to audit renamed tools before any split. A signature-group partition would keep more groups, but it would let a renamed copy of a development task enter confirmation. Neither choice makes the illustrative margins fit this pool after a 20-family development batch. The routes remain a scoped infeasibility stop, an explicit margin decision, or further source coverage. The 50 withheld optional-string items span at most 26 groups.

Recommendation: run the development mechanism study on these 18 units first. It needs no confirmation capacity, and it answers the question every route depends on: whether exact-item exposure produces an advantage and an item-specific learning signature at all. Decide confirmation feasibility with the discordance it measures.

The cross-check reproduces the 955 verdicts and 78-group conditional capacity arithmetic, but corrects admission, transitive closure, history propagation and the interpretation of that capacity. The user selected the bounded mechanism route on the corrected batch, with confirmation precision unchanged. The new preparation assigns entire components and treats a null as inconclusive; the original 18-unit recommendation is not an execution instruction.

## Retention and reproduction

Private packet: `dev-box-cpu:/home/lizhao.1337/bencheval-bm02-independent-audit-20260924/retained-independent-audit-packet.tar.gz`, SHA-256 `0a107b05a6a6c91d4480c6ac0c736afb75750fcb892b86de32c8126e286cfc1a`, nine members. They are the script, receipt, decisions, family packet with every variant's question and answers, native probes, sibling screen, operation links, mismatch record and inventory. Run the retained `audit.py` with `/home/lizhao.1337/BenchEval-r5/.venv/bin/python` and a new output directory; it refuses an existing one. The script verifies all three input archives and every pin before reading anything. Two scratch passes preceded the retained run: the first surfaced text-screen candidates, and the second validated the encoded adjudication. Admission decisions and values were fixed before the first pass. No probe outcome changed a decision, and the retained run is byte-identical to the second pass.

### Constructed-input proof boundary

`SUBSTITUTE_JUSTIFICATION`

- Substitute: the task-derived calls, enumerated alternatives and negative variants passed to the checker are constructed inputs.
- Replaces: no recorded model response is replaced or presented as a generation.
- Necessity: a model cannot be made to emit each specific missing argument, stale value, distractor call or number literal form on demand, and each assertion concerns how the real parser/checker treats that exact input.
- Real option: the installed pinned parser/checker and data files are used directly.
- Proof limit: this establishes parser/checker behaviour and finite-domain answer transport only, with no model, training, lifecycle, E2E or readiness evidence.
- Real proof: the GPU pilots retain real generations under their own limits. BM1.1 calibration, BM3.1 lifecycle proof and confirmation-pool admission remain unperformed.
