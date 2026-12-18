# Architecture Diagrams

Consolidated Mermaid diagrams for BenchEval. Source of truth: [docs/architecture.md](../architecture.md).

## 1. System overview and control-plane spine

```mermaid
flowchart LR
    CLI[bencheval CLI] --> APP[Application operations]
    UI[Loopback NiceGUI console<br/>127.0.0.1] --> APP

    subgraph Config [Typed YAML Config]
        BR[benchmarks.yaml]
        SM[slices/*.yaml]
        MR[models.yaml]
        PR[providers/*.yaml]
        RR[runtimes/*.yaml]
        AG[agents/*.yaml]
        ST[studies/*.yaml]
    end

    Config --> PLAN[Run planner & binding snapshots]
    APP --> PLAN
    PLAN --> DOC[Plan-aware doctor]
    DOC --> EXEC[Control-plane executor]

    EXEC --> A1[Terminal-Bench / Harbor]
    EXEC --> A2[GPQA / Inspect Evals]
    EXEC --> A3[HLE / CAIS scripts]
    EXEC --> A4[BFCL / bfcl-eval]
    EXEC --> A5[CyberMetric / HTTP]
    EXEC --> A6[SWE-bench Verified<br/>diagnostic only]

    A1 & A2 & A3 & A4 & A5 & A6 --> EV[EvidenceRecord JSONL<br/>+ owned raw artifacts]
    EV --> POP[PreparedEvidencePopulation<br/>score_summary.py]
    POP --> REP[Report / Compare / Export]
    EV --> PRF[private_proof_v1<br/>export / verify / explain]
    ST --> XS[Exposure study report & lock]
    PRF --> XS
```

## 2. Primary two-phase run sequence

```mermaid
sequenceDiagram
    actor Op as Operator (CLI or UI)
    participant Plan as benchmark_plan + bindings
    participant Doc as doctor.run_plan_doctor
    participant Exec as control_plane_executor
    participant Run as Official Runner / Scorer
    participant Store as results/ (JSONL + artifacts)

    Op->>Plan: run <bench>/<slice> --model ... [--runtime|--agent]
    Plan->>Plan: validate catalog, XOR axis, pins, budgets, bindings
    Plan-->>Op: frozen RunPlan envelope (dry-run stops here)
    Op->>Exec: confirm (-y or fingerprint match)
    Exec->>Doc: preflight resolved plan & credentials
    alt preflight fails
        Doc-->>Op: abort before output reservation (no EvidenceRecord)
    else preflight passes
        Exec->>Store: claim exclusive output paths & write run-plan.json
        Exec->>Run: invoke runner under monotonic wall-clock & process-group bounds
        Run-->>Exec: official score artifact + raw logs
        Exec->>Exec: verify artifact/pin integrity & normalize native score
        Exec->>Store: append EvidenceRecord JSONL & clean named transients
        Exec-->>Op: RunSummary
    end
```

## 3. Core data model

```mermaid
erDiagram
    BENCHMARK_ENTRY ||--o{ SLICE_MANIFEST : defines
    BENCHMARK_ENTRY ||--o{ RUN_PLAN : targets
    SLICE_MANIFEST ||--o{ RUN_PLAN : bounds
    MODEL_ENTRY ||--o{ RUN_PLAN : binds
    PROVIDER_PROFILE ||--o{ RUN_PLAN : routes
    RUNTIME_OR_AGENT ||--o{ RUN_PLAN : optional_actor
    RUN_PLAN ||--|{ EVIDENCE_RECORD : produces
    EVIDENCE_RECORD }o--|| PRIVATE_PROOF_V1 : archived_in
    LIVE_RUN_RECORD }o--|| PRIVATE_PROOF_V1 : indexed_by

    BENCHMARK_ENTRY {
        string id PK
        string adapter_id
        bool executable
        string default_slice
    }
    RUN_PLAN {
        string benchmark_id
        string slice_id
        string model_id
        string provider_id
        string runtime_id
        string agent_id
        string harness_kind
        int max_completion_tokens
    }
    EVIDENCE_RECORD {
        string run_id
        string task_id
        string instance_id
        string model_id
        bool primary_pass
        string attempt_validity
        bool counts_toward_pass_at_k
        string interpretation_label
        string failure_class
    }
    PRIVATE_PROOF_V1 {
        string proof_id PK
        string inventory_sha256
        string classification
    }
```

## 4. Attempt lifecycle and eligibility

```mermaid
stateDiagram-v2
    [*] --> Preflight
    Preflight --> Aborted: doctor or pin drift\n(no EvidenceRecord)
    Preflight --> Launching: preflight ok

    Launching --> Running: process started
    Launching --> Invalid: runtime_launch_failure

    Running --> Scoring: runner exited
    Running --> Invalid: runtime_budget_exceeded\nruntime_output_cap_reached\noperator_interrupted
    Running --> InfraFailure: remote_infra_failure\nharness_failure\nruntime_config_drift

    Scoring --> ValidPass: primary_pass=true\nattempt_validity=valid
    Scoring --> ValidFail: primary_pass=false\nmodel_wrong_solution / model_output_invalid
    Scoring --> InfraFailure: evidence_corrupt / artifact mismatch

    ValidPass --> Eligible: counts_toward_pass_at_k=true
    ValidFail --> Eligible: counts_toward_pass_at_k=true
    Invalid --> Excluded: reported, never dropped
    InfraFailure --> Excluded: reported, never dropped
```

## 5. Deployment topology (Tier 0 vs Tier 1)

```mermaid
flowchart TB
    subgraph Laptop [Developer Host — Tier 0]
        LCLI[bencheval CLI / UI<br/>uv sync --dev]
        LTEST[make check-production-v1<br/>no credentials, no Docker]
    end

    subgraph DevBox [Operator Host dev-box-cpu — Tier 1 / Tier 2]
        RCLI[bencheval CLI / pilot scripts<br/>uv sync --extra eval --group bfcl]
        CACHE[Host caches & datasets<br/>Harbor, HF/HLE, CyberMetric, Docker]
        GW[ByteLLM / Provider Gateway<br/>credentials in .env only]
        STORE[results/evidence, manifests, proofs/sha256]
        RCLI --> CACHE
        RCLI --> GW
        RCLI --> STORE
    end

    STORE -. portable private_proof_v1 copy .-> LCLI
```
