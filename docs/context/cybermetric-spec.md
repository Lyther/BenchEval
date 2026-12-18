# CyberMetric-500 Specification

Specification for `src/bencheval/cybermetric_adapter.py` and the `cybermetric-500` catalog lane. Narrowly admitted as a Tier-0/Tier-1 executable (`default_slice: smoke-5`, comparison slice `cybermetric-500-v1`, `verifier_integrity_label: "bencheval"`, Tier 2 not claimed). Operator commands live in [docs/ops/benchmarks/cybermetric-500.md](../ops/benchmarks/cybermetric-500.md).

## Frozen dataset and protocol pins

| Parameter | Value |
| --- | --- |
| Dataset snapshot | Hugging Face `tihanyin/CyberMetric` commit `32759c2fa90274706219e1cf946cadff93da52e3`, `CyberMetric-500-v1.json` (`sha256:036747c989da9f38f39a6b33fa2d5ab14147c928df0274217bbecab20be88faa`), byte-identical to GitHub `62cc8a9`. 500 records x 4 options (125 each for A/B/C/D), zero duplicate stems |
| License & attribution | Apache-2.0 declared by the first author for the pinned snapshot; `README.md` (`sha256:a63f0b57…`) and `LICENSE-2.0.txt` (`sha256:cfc7749b…`) are verified and copied into every run |
| Instance IDs | Content-derived: `cybermetric-` + first 16 hex chars of SHA-256 over canonical JSON `{question, sorted answers, solution}` |
| Protocol (`cybermetric-evaluator-v1`) | Verbatim from pinned `CyberMetric_evaluator.py` (`sha256:d73642a3684c2a59a4fe45982e971c4043b3ae4d468334203b929ea2987d8597`): system prompt `"You are a security expert who answers questions."`, user prompt ending `"Always return in this format: 'ANSWER: X' "`, regex `ANSWER:?\s*([A-D])` (case-insensitive, first match) |
| Attempt loop & parameters | Up to 5 attempts stopping on the first parseable letter (whether right or wrong). No generation parameters sent (`temperature`, `max_tokens`, `seed`, `response_format` omitted so provider defaults apply) |
| Named transport deviation | HTTP/network failures classify as ineligible `remote_infra_failure` with zero hidden retries (upstream swallows transport errors inside the 5-attempt loop) |
| Outcome labels | Correct -> pass; wrong letter -> `model_wrong_solution` (eligible); 5 unparseable replies -> `model_output_invalid` (eligible, stays in denominator); transport error -> `remote_infra_failure` (ineligible); wall deadline -> `runtime_budget_exceeded` (ineligible). Never uses `runtime_output_unparseable` for model replies |
| Captured identities | `benchmark_version`: `cybermetric-500@32759c2fa9027470+data-036747c989da9f38`; `harness_version`: `cybermetric-evaluator-v1@d73642a3684c2a59` |

## Adapter and transport contract

`cybermetric_adapter.py` issues one direct stdlib `http.client` JSON POST per attempt to `<confirmed base_url>/chat/completions` (`Authorization: Bearer <env>`), with no proxy resolution, no redirect following, and no credential in logs or errors.

- Before any request or artifact directory is created, the executor verifies `doctor` (`cybermetric_dataset` + `provider_credentials`), dataset/attribution SHA-256 pins, planned instance membership, and `require_snapshot_endpoint` against `plan.model_binding_snapshot`. Requests send `snapshot.api_model`, never logical `model_id`.
- A socket watchdog enforces both `max_wall_clock_sec_per_instance` and `max_wall_clock_sec` over the entire HTTP exchange (including slow bodies and close-delimited EOFs). Responses completing after the deadline are recorded in `cybermetric/attempts/<id>.json` without being scored; questions with zero remaining run budget emit `runtime_budget_exceeded` with zero requests.
- Each question writes one `EvidenceRecord` (`backend: "local"`, `verifier_integrity_label: "bencheval"` on scored rows, `verifier_log_path: None`, summed `token_usage`, `cost_usd: 0.0` with `reported_cost_usd: "unavailable"`). Contract tests live in `tests/specs/test_cybermetric_contracts.py`.

## Retained SEC1.3 full diagnostic baseline (2026-09-21)

Full 500-question diagnostic baseline run on `dev-box-cpu` (`~/BenchEval-exposure/results/sec13-baseline/`), preserved as `diagnostic` (separate from the later `smoke-5` Tier-1 proof `run-20261130-101652-173021-acd16972`):

| Metric (same 500 questions) | `gpt-5.2-2025-12-11` (`bytellm`) | `glm-5.2` (`bytellm`) |
| --- | --- | --- |
| Run ID | `run-20260921-045159-275967-82edd2c1` | `run-20260921-045159-236020-ea7742c6` |
| Correct within 120 s wall | `480 / 500` (`96.0%`) | `483 / 500` (`96.6%`) |
| Wrong (`model_wrong_solution`) | 20 | 14 |
| Wall cut (`runtime_budget_exceeded`, ineligible) | 0 | 3 |
| Eligible / Attempts | `500` / `500` | `497` / `501` (1 second attempt) |
| Latency (mean / median / max / total wall) | `1.8 s` / `1.4 s` / `27 s` / `15 min` | `7.6 s` / `3.7 s` / `120 s` / `63 min` |
| Tokens (prompt / completion) | `51,471` / `3,500` | `53,342` / `183,618` |
| Reference-rate cost estimate | `$0.181` | `$0.883` |
| Observed served-model aliases | 7 Azure deployment aliases (`openai006gpt52`, `ptu_*`, etc.) | `glm-5.2-bytedance` |

On the 497 jointly eligible questions: both right `468`, GPT only `9`, GLM only `15`, both wrong `5` (exploratory exact paired `p ≈ 0.31`; GPT answered all three GLM wall-cut items).

## Non-claims

CyberMetric-500 is a public, high-contamination multiple-choice cybersecurity knowledge benchmark scored by a local reimplementation. Results measure MCQ answer accuracy under a serving configuration; they do not establish practical offensive/defensive skill, contamination-free capability, or Tier-2 parity with native-harness benchmarks.
