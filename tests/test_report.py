from __future__ import annotations

from datetime import UTC, datetime

from bencheval.evidence import EvidenceRecord
from bencheval.report import generate_evidence_report


def _record(**overrides: object) -> EvidenceRecord:
    base: dict[str, object] = {
        "run_id": "run-001",
        "task_id": "be-core-c1-small-logic-patch",
        "model_id": "anthropic/claude-test",
        "execution_profile": "E1",
        "primary_pass": True,
        "partial_score": 0.8,
        "cost_usd": 0.5,
        "latency_sec": 30.0,
        "failure_labels": [],
        "artifact_paths": [],
        "verifier_log_path": None,
        "created_at": datetime(2026, 5, 29, tzinfo=UTC),
    }
    base.update(overrides)
    return EvidenceRecord(**base)


def test_report_contains_pass_rate_cost_failure_labels_and_warning() -> None:
    records = [
        _record(primary_pass=True),
        _record(
            task_id="be-core-a1-multi-file-repo-fix",
            primary_pass=False,
            failure_labels=["wrong_solution", "partial_solution"],
            cost_usd=1.0,
        ),
    ]
    md = generate_evidence_report(records)
    assert "Pass rate: 50.00% (1/2 eligible)" in md
    assert "Total cost (USD): 1.5000" in md
    assert "| wrong_solution | 1 |" in md
    assert "| be-core-c1-small-logic-patch |" in md
    assert "| local |" in md
    assert "Core-8" not in md
    assert "Core-16" not in md


def test_report_separates_eligible_pass_rate_from_execution_yield_and_zero_eligible() -> None:
    eligible_pass = _record(task_id="t1", primary_pass=True, adapter_id="gpqa-variants")
    eligible_fail = _record(
        task_id="t2",
        primary_pass=False,
        partial_score=0.0,
        failure_labels=["model_wrong_solution"],
        adapter_id="gpqa-variants",
    )
    excluded = _record(
        task_id="t3",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        failure_labels=["runtime_budget_exceeded"],
        counts_toward_pass_at_k=False,
        adapter_id="gpqa-variants",
    )
    mixed_md = generate_evidence_report([eligible_pass, eligible_fail, excluded])
    assert "Eligible attempts: 2 (excluded: 1)" in mixed_md
    assert "Pass rate: 50.00% (1/2 eligible)" in mixed_md
    assert "Execution yield (passed/attempted): 33.33% (1/3)" in mixed_md

    zero_elig_md = generate_evidence_report([excluded])
    assert "Pass rate: unavailable (0 eligible; 1/1 excluded)" in zero_elig_md
    assert "Total cost (USD): unavailable (unmetered)" in zero_elig_md
