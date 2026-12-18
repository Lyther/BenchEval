"""C1 contract tests: PreparedEvidencePopulation and single-parse registration."""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from bencheval.application.operations import OperatorOperations
from bencheval.cli import main as cli_main
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, read_evidence_jsonl
from bencheval.exceptions import EvidenceValidationError
from bencheval.live_proof import qualify_passed_registration_evidence
from bencheval.product_compare import compare_product_evidence
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.score_summary import (
    classify_evidence_unit,
    prepare_evidence_population,
)
from bencheval.stats import deduplicate_attempt_records


def _count_code_calls(target_code: object, fn: Callable[[], Any]) -> tuple[Any, int]:
    """Count every invocation of ``target_code`` regardless of import binding."""
    calls = 0

    def _profiler(frame: Any, event: str, _arg: object) -> None:
        nonlocal calls
        if event == "call" and frame.f_code is target_code:
            calls += 1

    prev = sys.getprofile()
    sys.setprofile(_profiler)
    try:
        result = fn()
    finally:
        sys.setprofile(prev)
    return result, calls


def _bfcl_smoke5_rows(
    tmp_path: Path,
    *,
    run_id: str,
) -> tuple[list[EvidenceRecord], Path]:
    categories = (
        ("simple_python", 400),
        ("irrelevance", 240),
        ("parallel", 200),
        ("multiple", 200),
        ("parallel_multiple", 200),
    )
    rows: list[EvidenceRecord] = []
    evidence_path = tmp_path / f"{run_id}.jsonl"
    sink = JsonlEvidenceSink()
    for cat, total in categories:
        score_file = tmp_path / run_id / cat / f"BFCL_v4_{cat}_score.json"
        score_file.parent.mkdir(parents=True, exist_ok=True)
        score_file.write_text('{"accuracy": 0.99}\n', encoding="utf-8")
        row = EvidenceRecord(
            run_id=run_id,
            task_id=cat,
            instance_id=cat,
            model_id="gpt-5.2-2025-12-11-FC",
            execution_profile="E0",
            backend="inspect",
            benchmark_id="bfcl-v4",
            benchmark_version="bfcl-v4@bfcl-eval-2026.3.23+data-79bb46df7e8c7d7b",
            slice_id="smoke-5",
            adapter_id="bfcl",
            harness_kind="bfcl-native",
            harness_version="bfcl-eval@2026.3.23",
            runtime_id=None,
            provider_id="bytellm",
            provider_config_hash="sha256:bytellm-test",
            primary_pass=False,
            partial_score=(total - 1) / total,
            normalized_score=(total - 1) / total,
            native_score={
                "accuracy": (total - 1) / total,
                "correct_count": total - 1,
                "total_count": total,
                "generation_count": total,
                "generation_error_count": 0,
            },
            cost_usd=0.0,
            latency_sec=4.0,
            failure_labels=["model_wrong_solution"],
            failure_class="model_wrong_solution",
            artifact_paths=[str(score_file)],
            verifier_log_path=str(score_file),
            interpretation_label="adapter_smoke",
            contamination_label="public_possible",
            verifier_integrity_label="native",
            counts_toward_pass_at_k=True,
            adapter_metadata={
                "adapter_id": "bfcl",
                "evidence_shape": "category_aggregate",
                "producer_content_sha256": f"sha256:{'a' * 64}",
                "producer_git_commit": "0" * 40,
            },
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
        )
        rows.append(row)
        sink.append_jsonl(evidence_path, row)
    return rows, evidence_path


def _tb_instance_row(
    *,
    run_id: str,
    task_id: str,
    model_id: str = "gpt-5.2",
    runtime_id: str = "codex-cli",
    primary_pass: bool = True,
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=task_id,
        model_id=model_id,
        execution_profile="E1",
        backend="harbor",
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.0",
        slice_id="smoke-5",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.1.45",
        runtime_id=runtime_id,
        runtime_version="0.114.0",
        provider_id="bytellm",
        provider_config_hash="sha256:bytellm-test",
        primary_pass=primary_pass,
        partial_score=1.0 if primary_pass else 0.0,
        normalized_score=1.0 if primary_pass else 0.0,
        cost_usd=0.01,
        latency_sec=3.0,
        failure_labels=[] if primary_pass else ["model_wrong_solution"],
        failure_class=None if primary_pass else "model_wrong_solution",
        interpretation_label="adapter_smoke",
        contamination_label="public_possible",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        created_at=datetime(2026, 12, 18, tzinfo=UTC),
    )


def test_c1_report_deduplicates_once_across_all_sections(tmp_path: Path) -> None:
    bfcl_rows, _ = _bfcl_smoke5_rows(tmp_path, run_id="bfcl-c1")
    report_bfcl, bfcl_calls = _count_code_calls(
        deduplicate_attempt_records.__code__,
        lambda: generate_evidence_report_with_runtime_panel(bfcl_rows),
    )
    assert bfcl_calls == 1
    assert "1235/1240 cases (99.60%)" in report_bfcl
    assert "- Pass rate:" not in report_bfcl

    # Include an identical replay row to ensure deduplication still executes once and collapses it.
    tb_row = _tb_instance_row(run_id="tb-c1", task_id="fix-git", primary_pass=True)
    tb_rows = [
        tb_row,
        tb_row.model_copy(deep=True),
        _tb_instance_row(run_id="tb-c1", task_id="build-cython-ext", primary_pass=False),
    ]
    report_tb, tb_calls = _count_code_calls(
        deduplicate_attempt_records.__code__,
        lambda: generate_evidence_report_with_runtime_panel(tb_rows),
    )
    assert tb_calls == 1
    assert "- Pass rate: 50.00% (1/2 eligible)" in report_tb


def test_c1_registration_parses_once_and_preserves_raw_duplicate_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, evidence_path = _bfcl_smoke5_rows(tmp_path, run_id="bfcl-reg-c1")

    err_ok, qualify_reads = _count_code_calls(
        read_evidence_jsonl.__code__,
        lambda: qualify_passed_registration_evidence(
            evidence_path=evidence_path,
            benchmark_id="bfcl-v4",
            slice_id="smoke-5",
            run_id="bfcl-reg-c1",
            model_id="gpt-5.2-2025-12-11-FC",
            runtime_id=None,
            repo_root=tmp_path,
            artifacts_dir=tmp_path,
        ),
    )
    assert err_ok is None
    assert qualify_reads == 1

    # CLI evidence register --status passed must parse JSONL once end-to-end.
    manifest_path = tmp_path / "runs.jsonl"
    monkeypatch.setattr("bencheval.live_proof.default_repo_root", lambda: tmp_path)
    monkeypatch.setattr("bencheval.live_proof.default_results_root", lambda: tmp_path)
    rc_ok, cli_reads = _count_code_calls(
        read_evidence_jsonl.__code__,
        lambda: cli_main(
            [
                "evidence",
                "register",
                "--run-id",
                "bfcl-reg-c1",
                "--model",
                "gpt-5.2-2025-12-11-FC",
                "--benchmark",
                "bfcl-v4",
                "--slice",
                "smoke-5",
                "--status",
                "passed",
                "--evidence",
                str(evidence_path),
                "--manifest-path",
                str(manifest_path),
            ]
        ),
    )
    assert rc_ok == 0
    assert cli_reads == 1

    # Console register/qualify reuse bounded _read_console_evidence and never re-parse via
    # read_evidence_jsonl.
    ops = OperatorOperations()
    qual_view, console_qual_reads = _count_code_calls(
        read_evidence_jsonl.__code__,
        lambda: ops.qualify(evidence_path),
    )
    assert qual_view.ok is True
    assert console_qual_reads == 0

    reg_view, console_reg_reads = _count_code_calls(
        read_evidence_jsonl.__code__,
        lambda: ops.register(
            run_id="bfcl-reg-c1",
            model_id="gpt-5.2-2025-12-11-FC",
            status="passed",
            benchmark_id="bfcl-v4",
            slice_id="smoke-5",
            evidence_path=evidence_path,
            manifest_path=tmp_path / "console-runs.jsonl",
        ),
    )
    assert reg_view.status == "passed"
    assert console_reg_reads == 0

    # Appending an identical duplicate row MUST still fail registration (never pre-deduplicated).
    dup_path = tmp_path / "bfcl-reg-c1-dup.jsonl"
    lines = evidence_path.read_text(encoding="utf-8").splitlines()
    dup_path.write_text("\n".join([*lines, lines[0]]) + "\n", encoding="utf-8")

    err_dup = qualify_passed_registration_evidence(
        evidence_path=dup_path,
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        run_id="bfcl-reg-c1",
        model_id="gpt-5.2-2025-12-11-FC",
        runtime_id=None,
        repo_root=tmp_path,
        artifacts_dir=tmp_path,
    )
    assert err_dup is not None
    assert "1/6 rows failed qualification" in err_dup

    rc_dup = cli_main(
        [
            "evidence",
            "register",
            "--run-id",
            "bfcl-reg-c1",
            "--model",
            "gpt-5.2-2025-12-11-FC",
            "--benchmark",
            "bfcl-v4",
            "--slice",
            "smoke-5",
            "--status",
            "passed",
            "--evidence",
            str(dup_path),
            "--manifest-path",
            str(tmp_path / "runs-dup.jsonl"),
        ]
    )
    assert rc_dup == 1


def test_c1_prepare_evidence_population_policy_and_unit_classifier(tmp_path: Path) -> None:
    bfcl_rows, _ = _bfcl_smoke5_rows(tmp_path, run_id="bfcl-unit")
    assert classify_evidence_unit(bfcl_rows[0]) == "category_aggregate"

    exact_bfcl = bfcl_rows[0].model_copy(
        update={
            "task_id": "simple_python_0",
            "instance_id": "simple_python_0",
            "slice_id": "exposure-plumbing-5",
            "adapter_metadata": {"adapter_id": "bfcl"},
        }
    )
    assert classify_evidence_unit(exact_bfcl) == "per_instance"

    hle_agg = _tb_instance_row(run_id="hle-1", task_id="hle-smoke-aggregate").model_copy(
        update={"adapter_id": "hle", "benchmark_id": "hle", "runtime_id": None}
    )
    assert classify_evidence_unit(hle_agg) == "aggregate_slice"

    # Two distinct models sharing (run_id, task_id):
    # - scope_by_config=True keeps both groups cleanly
    # - scope_by_config=False detects a conflict (used by product_compare per side)
    row_a = _tb_instance_row(run_id="shared-run", task_id="fix-git", model_id="m-a")
    row_b = _tb_instance_row(run_id="shared-run", task_id="fix-git", model_id="m-b")

    scoped = prepare_evidence_population([row_a, row_b], scope_by_config=True)
    assert scoped.conflicts == ()
    assert len(scoped.groups) == 2
    assert len(scoped.eligible_per_instance_records) == 2

    unscoped = prepare_evidence_population(
        [row_a, row_b],
        scope_by_config=False,
        allow_conflicts=True,
    )
    assert unscoped.conflicts == ("fix-git",)

    with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
        prepare_evidence_population([row_a, row_b], scope_by_config=False, allow_conflicts=False)

    # Product compare preserves per-side scope_by_config=False conflict invalidation.
    current_row = _tb_instance_row(run_id="cur-run", task_id="fix-git", model_id="m-c")
    cmp = compare_product_evidence([row_a, row_b], [current_row])
    assert cmp.validity.valid is False
    assert any("conflicting duplicate" in reason for reason in cmp.validity.reasons)
