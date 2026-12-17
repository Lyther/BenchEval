from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from bencheval.cli import main
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink


def _write_evidence(path: Path) -> None:
    record = EvidenceRecord(
        run_id="run-report-001",
        task_id="be-core-t1-single-structured-call",
        model_id="local/harness",
        execution_profile="E0",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=0.0,
        failure_labels=[],
        artifact_paths=[],
        verifier_log_path=None,
        created_at=datetime(2026, 5, 29, tzinfo=UTC),
    )
    JsonlEvidenceSink().append_jsonl(path, record)


def test_report_cli_generates_markdown(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence.jsonl"
    output = tmp_path / "reports" / "run.md"
    _write_evidence(evidence)
    code = main(["report", str(evidence), "--output", str(output)])
    assert code == 0
    text = output.read_text(encoding="utf-8")
    assert "# BenchEval Evidence Report" in text
    assert "Pass rate: 100.00%" in text


def test_report_cli_rejects_malformed_evidence(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    code = main(["report", str(bad), "--output", str(tmp_path / "out.md")])
    assert code == 1


def test_sv1_report_cli_leads_with_native_units_for_hle_aggregate(tmp_path: Path) -> None:
    evidence = tmp_path / "hle-a.jsonl"
    record = EvidenceRecord(
        run_id="hle-a-cli",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        model_id="gpt-5.2-2025-12-11",
        execution_profile="E3",
        backend="inspect",
        primary_pass=False,
        partial_score=0.5,
        cost_usd=0.0,
        latency_sec=42.0,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        artifact_paths=[],
        verifier_log_path=None,
        native_score={"accuracy": 0.5, "correct": 1, "total": 2, "planned_sample_slots": 2},
        adapter_metadata={"evidence_shape": "aggregate_slice"},
        created_at=datetime(2026, 8, 26, tzinfo=UTC),
    )
    JsonlEvidenceSink().append_jsonl(evidence, record)
    output = tmp_path / "hle-a.md"
    code = main(["report", str(evidence), "--output", str(output)])
    assert code == 0
    text = output.read_text(encoding="utf-8")
    assert "## Native Score Summary" in text
    assert "1/2 judgments (50.00%)" in text
    assert "| Failed |" in text
