# BenchEval Concept Zero

BenchEval answers one operational question: given two benchmark results, should an operator change a model, fix a run, question the benchmark, or gather better evidence?

Start by showing what was scored, on which items, under which protocol and access conditions. Keep the official native result visible at every step. Only after scoring, completion, settings, and item quality hold up should a study test why scores moved.

## Product boundary

BenchEval stays a single local Python process with a stable CLI and an optional loopback browser console (`127.0.0.1`). Operators supply external runners, datasets, containers, and credentials. Durable state lives in YAML config, append-only JSONL, and permanent local `private_proof_v1` directories.

Verdict boundary: Verdict owns investigation evidence and its revisions; BenchEval owns evaluation runs and scoring provenance against frozen cases and independently prepared answer keys.

## Goals

- **Official execution and provenance.** Run admitted benchmarks through declared generation and scoring paths, keeping official upstream artifacts authoritative (and local `cybermetric-evaluator-v1` explicitly labeled `bencheval`).
- **Config-first onboarding.** Add models and providers on supported protocols, or profiles on existing Harbor drivers, through typed YAML without per-model source patches.
- **Controlled comparisons and honest units.** Separate native accuracy, whole-slice success flags, category aggregates, and missing outcomes; compare only shared eligible per-instance populations under matched non-varied axes.
- **Portable offline proof.** Export, verify, and explain `private_proof_v1` bundles from copied bytes alone without the original host or source checkout.
- **Bounded exposure studies.** Measure benchmark-specific dependence across fresh or representation-equivalent populations while recording effective launch access, observation coverage, and explicit non-claims.
- **CLI and console parity.** Expose every interactive workflow through shared typed application operations so browser actions match CLI validation and outputs.

## Non-goals

- **Provider-enforced dollar shutoffs.** Wall-clock limits are enforced; dollar caps are planning estimates and cost telemetry is observational.
- **Hosted or multi-user service.** No remote bind, auth/RBAC layer, database, durable queue, object-store transport, signing PKI, or proof deletion/TTL.
- **Clean-model verdicts or universal adjusted scores.** BenchEval never certifies a closed model uncontaminated, attributes provider intent, or replaces native scores with a decontaminated score.
- **Generic transform platform or scorer forks.** No benchmark-wide rewrite engine, plugin DSL, patched runtime, or BenchEval-owned egress allow-list. The sole package-copy exception (`C-10`) is a digest-bound BFCL model-registration entry or declared data overlay applied identically across study arms.
- **Dual-use exploit execution in v1.** `cybergym` and `exploitgym` stay catalog-only; `momo` stays a scaffold; `swe-bench-verified` stays diagnostic-only.
- **Statistical rankings from smoke slices.** Smoke slices verify plumbing and lifecycle contracts only.

## Key constraints

- **Axis exclusivity.** Runtime XOR admitted agent; omit both for model-only benchmarks.
- **Secrets stay in environment variables.** Never commit credentials or pass them through config YAML, process `argv`, logs, or public exports.
- **Permanent local proofs.** Finalized `private_proof_v1` objects have no delete or overwrite path in BenchEval.
- **Separate observational axes.** Requested `network_policy` is planning intent, not proof of blocked egress. Effective access (`access_control_source`, `egress_control`, `repository_history`) and optional `retrieval_audit` are recorded separately; absence of retrieval evidence is limited to inspected material.
- **Orthogonal study properties.** Relation class (`fresh_parallel`, `representation_equivalent`, `counterfactual_same_construct`), behavioral fidelity, verifier integrity, access conditions, and observation coverage never silently upgrade one another.
- **Preserve historical evidence.** New schema fields are additive. Revised keys, later audits, or changed protocols create new identities rather than rewriting older verdicts.

## Unacceptable outcomes

| Failure | Guard |
| --- | --- |
| Local or stale file grants an official pass | Official artifact is sole authority; fail-closed schema, digest, and identity checks |
| Scored bytes differ from exported proof bytes | Retain scored bytes under run-owned paths and bind digests before descriptor release |
| Prelaunch failure or empty response looks like a scored zero | Separate failure stage, unavailable score status, and empty-response counts |
| Whole-slice or category aggregate enters per-instance comparison | Unit classifier refuses aggregate and category rows before pairing (`ADR-SV-02`) |
| Incomplete or substituted slice registers `passed` | CLI and Console share exact planned-population and plan-axis qualification (`SV0`) |
| Infrastructure failures distort comparison deltas | Shared eligible intersection, missing-outcome coverage, and nonzero exit on invalid comparisons |
| Diagnostic run inherits admission or registers `passed` | `diagnostic` label permanently blocks `passed` registration |
| Browser tab refresh duplicates or cancels a charged run | Single in-process `RunSession`, explicit cancel only, no automatic mutation retry |
| Secrets leak into `argv` or public bundles | Environment-only keys, mode-0600 temp files unlinked after launch, redaction and file denylists |
| Score gap presented as proof of contamination or cheating | Exposure reports emit explicit `forbidden_claims` and bounded interpretation only |

## Glossary

| Term | Meaning |
| --- | --- |
| **Tier 0 / Tier 1 / Tier 2** | Software gate / at least one qualified live run / full benchmark-specific readiness ledger ([production-readiness.md](production-readiness.md)). |
| **Diagnostic** | Real or local run deliberately ineligible for `passed` registration or admission inheritance. |
| **Official authority** | Upstream result artifact or judge that alone determines the native verdict. |
| **Native score** | The benchmark's own metric, unit (`judgments`, `scored_samples`, `cases`, `tasks`), denominator, and authority. |
| **Private proof (`private_proof_v1`)** | Content-addressed, offline-verifiable local directory binding plan, evidence, history, report, official results, and artifacts by `inventory.json` SHA-256. |
| **Access condition** | Effective model-visible egress and repository-history state captured from the concrete launch (distinct from plan-time `network_policy`). |
| **Observation coverage** | How many planned or executed units supplied usable material for a named measurement (such as trajectories for retrieval audit or generation records for echo counts). |
| **Benchmark-specific advantage** | Performance tied to benchmark items, solutions, formats, verifier quirks, or runtime retrieval rather than general transfer; describes observed dependence, not provider intent. |
| **Retention / reliance / inflation** | Having seen an item, using that memory to answer, and changing the score because of it are separate causal claims requiring separate controls. |
| **Exposure study** | Source-bound comparison preserving both canonical and candidate native scores alongside population rules, uncertainty, access conditions, and forbidden claims. |
