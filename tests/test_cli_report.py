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


def test_sv24_report_cli_renders_two_run_protocol_diff_outcomes_and_disclosure(
    tmp_path: Path,
) -> None:
    ts = datetime(2026, 12, 17, tzinfo=UTC)
    sink = JsonlEvidenceSink()
    combined = tmp_path / "two-runs.jsonl"

    # Run 1: HLE at 8192 with 1 scored empty response and 1 non-empty response.
    run1 = EvidenceRecord(
        run_id="hle-8k",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        benchmark_version="hle@5a81a4+data-6d0ee0",
        adapter_id="hle",
        harness_kind="hle-native",
        harness_version="hle@73ae974",
        provider_id="bytellm",
        model_id="deepseek-v4-pro",
        judge_model_id="gpt-5.3-chat-2026-03-03",
        execution_profile="E3",
        backend="inspect",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=20.0,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        artifact_paths=[],
        verifier_log_path=None,
        native_score={
            "accuracy": 0.0,
            "correct": 0,
            "total": 2,
            "planned_sample_slots": 2,
            "empty_or_whitespace_response_count": 1,
            "non_empty_response_count": 1,
            "missing_response_count": 0,
            "requested_max_completion_tokens": 8192,
        },
        adapter_metadata={
            "evidence_shape": "aggregate_slice",
            "hle_requested_max_completion_tokens": "8192",
            "effective_model_id": "deepseek-v4-pro",
        },
        created_at=ts,
    )
    # Run 2: same model/harness, changed max_completion_tokens=65536.
    run2 = run1.model_copy(
        update={
            "run_id": "hle-64k",
            "partial_score": 0.5,
            "native_score": {
                "accuracy": 0.5,
                "correct": 1,
                "total": 2,
                "planned_sample_slots": 2,
                "empty_or_whitespace_response_count": 0,
                "non_empty_response_count": 2,
                "missing_response_count": 0,
                "requested_max_completion_tokens": 65536,
            },
            "adapter_metadata": {
                "evidence_shape": "aggregate_slice",
                "hle_requested_max_completion_tokens": "65536",
                "effective_model_id": "deepseek-v4-pro",
            },
        }
    )
    sink.append_jsonl(combined, run1)
    sink.append_jsonl(combined, run2)

    out_two = tmp_path / "two-runs.md"
    assert main(["report", str(combined), "--output", str(out_two)]) == 0
    md = out_two.read_text(encoding="utf-8")
    assert "## Protocol Configuration Comparison" in md
    assert "`max_completion_tokens`" in md
    assert "`generation_config.generation_args.max_tokens`" in md
    assert "`8192` (dispatched)" in md
    assert "`65536` (dispatched)" in md
    assert "`changed`" in md
    assert "`equal`" in md
    # Missing temperature on BOTH sides stays `unknown` (never `equal`).
    expected_temp_row = (
        "| `temperature` | `generation_config.generation_args.temperature` "
        "| unknown | unknown | `unknown` |"
    )
    assert expected_temp_row in md
    assert "scored_empty=1" in md
    assert "## Evaluation Disclosure" in md
    assert "Strata, sizes & uncertainty" in md
    assert "Harness, budget, attempts & resolution" in md
    assert "Exposure controls" in md
    assert "Generation provenance" in md
    assert "never certifies cleanliness" in md

    # Per-instance mixed execution outcomes: prelaunch rejection, parse failure, retry, unobserved.
    outcomes_path = tmp_path / "outcomes.jsonl"
    rows = [
        # Prelaunch rejection -> 0 physical calls.
        EvidenceRecord(
            run_id="run-outcomes",
            task_id="q1",
            instance_id="q1",
            benchmark_id="cybermetric-500",
            slice_id="smoke-5",
            adapter_id="cybermetric",
            model_id="glm-5.2",
            execution_profile="E0",
            backend="inspect",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            latency_sec=0.0,
            failure_class="runtime_config_drift",
            failure_labels=["runtime_config_drift"],
            counts_toward_pass_at_k=False,
            artifact_paths=[],
            verifier_log_path=None,
            native_score=None,
            adapter_metadata={},
            created_at=ts,
        ),
        # Parse failure with 3 retries used (attempt_count=3 -> 2 retries, 3 physical calls).
        EvidenceRecord(
            run_id="run-outcomes",
            task_id="q2",
            instance_id="q2",
            benchmark_id="cybermetric-500",
            slice_id="smoke-5",
            adapter_id="cybermetric",
            model_id="glm-5.2",
            execution_profile="E0",
            backend="inspect",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            latency_sec=1.2,
            failure_class="model_output_invalid",
            failure_labels=["model_output_invalid"],
            counts_toward_pass_at_k=True,
            artifact_paths=[],
            verifier_log_path=None,
            native_score={"attempt_count": 3},
            adapter_metadata={"empty_response": "true"},
            created_at=ts,
        ),
        # Unobserved remote infra failure.
        EvidenceRecord(
            run_id="run-outcomes",
            task_id="q3",
            instance_id="q3",
            benchmark_id="cybermetric-500",
            slice_id="smoke-5",
            adapter_id="cybermetric",
            model_id="glm-5.2",
            execution_profile="E0",
            backend="inspect",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            latency_sec=5.0,
            failure_class="remote_infra_failure",
            failure_labels=["remote_infra_failure"],
            counts_toward_pass_at_k=False,
            artifact_paths=[],
            verifier_log_path=None,
            native_score={},
            adapter_metadata={},
            created_at=ts,
        ),
    ]
    for row in rows:
        sink.append_jsonl(outcomes_path, row)

    out_outcomes = tmp_path / "outcomes.md"
    assert main(["report", str(outcomes_path), "--output", str(out_outcomes)]) == 0
    omd = out_outcomes.read_text(encoding="utf-8")
    assert "unique_items=3" in omd
    assert "physical_calls=4" in omd
    assert "prelaunch_rejected=1" in omd
    assert "scored_empty=1" in omd
    assert "parse_failures=1" in omd
    assert "retries=2" in omd
    assert "unobserved_calls=1" in omd
