"""Regression tests for QA round-1 readiness findings (F001-F004, F006-F007, F009)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations
from bencheval.evidence import EvidenceRecord
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.pricing import load_default_pricing
from bencheval.product_compare import compare_product_evidence, render_product_comparison_markdown
from bencheval.report import generate_evidence_report


def _harbor_record(
    *,
    run_id: str,
    task_id: str = "fix-git",
    model_id: str = "kimi-k2.7-code",
    runtime_id: str | None = "claude-code",
    runtime_version: str | None = "2.1.235",
    runtime_config_hash: str | None = "sha256:rt",
    primary_pass: bool = True,
    physical_launch_id: str | None = None,
    logical_attempt_number: int | None = None,
    latency_sec: float = 120.0,
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=task_id,
        model_id=model_id,
        runtime_id=runtime_id,
        runtime_version=runtime_version,
        runtime_config_hash=runtime_config_hash if runtime_id is not None else None,
        agent_id=None,
        provider_id="bytellm",
        provider_config_hash="sha256:prov",
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1+data-abc",
        slice_id="tier1-one",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.17.1",
        backend="harbor",
        execution_profile="E2",
        primary_pass=primary_pass,
        partial_score=1.0 if primary_pass else 0.0,
        cost_usd=0.0,
        latency_sec=latency_sec,
        attempt_validity="valid",
        interpretation_label="product_comparison",
        physical_launch_id=physical_launch_id,
        logical_attempt_number=logical_attempt_number,
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


def test_f001_mixed_configs_and_replayed_rows_do_not_inflate_reliability() -> None:
    claude = _harbor_record(
        run_id="run-claude-1",
        runtime_id="claude-code",
        runtime_version="2.1.235",
        runtime_config_hash="sha256:claude-cfg",
    )
    codex = _harbor_record(
        run_id="run-codex-1",
        runtime_id="codex-cli",
        runtime_version="0.148.0",
        runtime_config_hash="sha256:codex-cfg",
    )

    # Mixed configurations across runtimes must never merge into per-task pass^2.
    mixed_report = generate_evidence_report([claude, codex])
    assert "pass^2" not in mixed_report
    assert "Repeat reliability (pass^k)" not in mixed_report

    # Replaying identical rows must leave attempt_count and Wilson lower bound unchanged.
    single = compare_product_evidence([claude], [codex])
    replayed = compare_product_evidence([claude, claude], [codex, codex])
    assert single.baseline.attempt_count == 1
    assert single.current.attempt_count == 1
    assert replayed.baseline.attempt_count == 1
    assert replayed.current.attempt_count == 1
    assert replayed.baseline.ci_low == pytest.approx(single.baseline.ci_low)
    assert replayed.current.ci_low == pytest.approx(single.current.ci_low)
    assert replayed.baseline.total_latency_sec == pytest.approx(single.baseline.total_latency_sec)
    assert 2 not in replayed.baseline.pass_hat_k

    # Distinct launches (different run_id / physical_launch_id) still count and yield pass^2.
    claude_second = _harbor_record(
        run_id="run-claude-2",
        runtime_id="claude-code",
        runtime_version="2.1.235",
        runtime_config_hash="sha256:claude-cfg",
    )
    codex_second = _harbor_record(
        run_id="run-codex-1",
        runtime_id="codex-cli",
        runtime_version="0.148.0",
        runtime_config_hash="sha256:codex-cfg",
        physical_launch_id="launch-2",
    )
    distinct = compare_product_evidence([claude, claude_second], [codex, codex_second])
    assert distinct.baseline.attempt_count == 2
    assert distinct.current.attempt_count == 2
    assert distinct.baseline.task_count == 1
    assert distinct.baseline.ci_low == pytest.approx(single.baseline.ci_low)
    assert distinct.baseline.pass_hat_k[2] == (pytest.approx(1.0), 1)
    assert distinct.current.pass_hat_k[2] == (pytest.approx(1.0), 1)

    # Same launch identity with different outcome invalidates comparison.
    conflicting = _harbor_record(
        run_id="run-claude-1",
        runtime_id="claude-code",
        runtime_version="2.1.235",
        runtime_config_hash="sha256:claude-cfg",
        primary_pass=False,
    )
    conflict_report = compare_product_evidence([claude, conflicting], [codex])
    assert conflict_report.validity.valid is False
    assert any("conflicting duplicate attempt key" in r for r in conflict_report.validity.reasons)


def test_f002_unequal_repeat_allocation_uses_equal_task_weights() -> None:
    base_rows = [
        _harbor_record(
            run_id="b-a1",
            task_id="task-a",
            runtime_id="claude-code",
            runtime_config_hash="sha256:b",
            primary_pass=True,
        ),
        _harbor_record(
            run_id="b-b1",
            task_id="task-b",
            runtime_id="claude-code",
            runtime_config_hash="sha256:b",
            primary_pass=False,
        ),
        _harbor_record(
            run_id="b-b2",
            task_id="task-b",
            runtime_id="claude-code",
            runtime_config_hash="sha256:b",
            primary_pass=False,
        ),
        _harbor_record(
            run_id="b-b3",
            task_id="task-b",
            runtime_id="claude-code",
            runtime_config_hash="sha256:b",
            primary_pass=False,
        ),
    ]
    cur_rows = [
        _harbor_record(
            run_id="c-a1",
            task_id="task-a",
            runtime_id="codex-cli",
            runtime_config_hash="sha256:c",
            primary_pass=True,
        ),
        _harbor_record(
            run_id="c-a2",
            task_id="task-a",
            runtime_id="codex-cli",
            runtime_config_hash="sha256:c",
            primary_pass=True,
        ),
        _harbor_record(
            run_id="c-a3",
            task_id="task-a",
            runtime_id="codex-cli",
            runtime_config_hash="sha256:c",
            primary_pass=True,
        ),
        _harbor_record(
            run_id="c-b1",
            task_id="task-b",
            runtime_id="codex-cli",
            runtime_config_hash="sha256:c",
            primary_pass=False,
        ),
    ]
    report = compare_product_evidence(base_rows, cur_rows)
    assert report.validity.valid is True
    assert report.baseline.task_count == 2
    assert report.current.task_count == 2
    assert report.baseline.attempt_count == 4
    assert report.current.attempt_count == 4
    assert report.baseline.pass_count == 1
    assert report.current.pass_count == 3
    assert report.baseline.pass_rate == pytest.approx(0.5)
    assert report.current.pass_rate == pytest.approx(0.5)
    assert report.pass_rate_delta == pytest.approx(0.0)
    assert "unequal_repeat_allocation" in report.caveats


def test_f003_product_comparison_rejects_runtime_config_drift_and_missing_hash() -> None:
    b1 = _harbor_record(
        run_id="b1",
        task_id="task-a",
        runtime_id="claude-code",
        runtime_config_hash="sha256:cfg-1",
    )
    b2_drift = _harbor_record(
        run_id="b1",
        task_id="task-b",
        runtime_id="claude-code",
        runtime_config_hash="sha256:cfg-2",
    )
    c1 = _harbor_record(
        run_id="c1",
        task_id="task-a",
        runtime_id="codex-cli",
        runtime_config_hash="sha256:cfg-codex",
    )
    c2 = _harbor_record(
        run_id="c1",
        task_id="task-b",
        runtime_id="codex-cli",
        runtime_config_hash="sha256:cfg-codex",
    )
    drifted = compare_product_evidence([b1, b2_drift], [c1, c2])
    assert drifted.validity.valid is False
    assert drifted.interpretation_label == "diagnostic_only"
    assert any("runtime_config_hash must be constant" in r for r in drifted.validity.reasons)

    b1_missing = _harbor_record(
        run_id="b1",
        task_id="task-a",
        runtime_id="claude-code",
        runtime_config_hash=None,
    )
    missing = compare_product_evidence([b1_missing], [c1])
    assert missing.validity.valid is False
    assert any("runtime_config_hash must be captured" in r for r in missing.validity.reasons)

    # Distinct but constant runtime_config_hash across baseline vs current stays valid.
    constant = compare_product_evidence([b1], [c1])
    assert constant.validity.valid is True


def test_f004_console_qualify_and_register_accept_bound_aggregate_native_evidence(
    tmp_path: Path,
) -> None:
    ops = OperatorOperations()
    for (
        benchmark_id,
        adapter_id,
        harness_kind,
        harness_version,
        judge_model_id,
        instance_id,
    ) in (
        (
            "gpqa-diamond",
            "gpqa",
            "inspect-evals",
            "inspect-evals@0.8.0",
            None,
            "gpqa-diamond-smoke-aggregate",
        ),
        (
            "hle",
            "hle",
            "hle-native",
            "hle@5a81",
            "gpt-5.3-chat-2026-03-03",
            "hle-smoke-aggregate",
        ),
    ):
        log_file = tmp_path / f"{adapter_id}.json"
        log_file.write_text('{"ok": true}\n', encoding="utf-8")
        ev_file = tmp_path / f"{adapter_id}_ev.jsonl"
        manifest = tmp_path / f"{adapter_id}_runs.jsonl"
        row = EvidenceRecord(
            run_id=f"run-{adapter_id}",
            task_id=instance_id,
            instance_id=instance_id,
            model_id="gpt-5.4-2026-03-05",
            execution_profile="E3",
            backend="inspect" if adapter_id == "gpqa" else "local",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=15.0,
            artifact_paths=[str(log_file)],
            verifier_log_path=str(log_file),
            benchmark_id=benchmark_id,
            benchmark_version=f"{benchmark_id}@1.0+data-abc",
            slice_id="smoke",
            adapter_id=adapter_id,
            harness_kind=harness_kind,
            harness_version=harness_version,
            provider_id="bytellm",
            provider_config_hash="sha256:prov",
            judge_model_id=judge_model_id,
            interpretation_label="adapter_smoke",
            verifier_integrity_label="native",
            attempt_validity="valid",
            counts_toward_pass_at_k=True,
            native_score={
                "planned_sample_slots": 2,
                "cost_basis": "unmeasured_no_provider_metering",
            },
            adapter_metadata={
                "evidence_shape": "aggregate_slice",
                "producer_content_sha256": "sha256:" + ("a" * 64),
            },
            created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        )
        ev_file.write_text(row.model_dump_json() + "\n", encoding="utf-8")

        qual = ops.qualify(ev_file)
        assert qual.ok is True, (adapter_id, qual.reasons)
        assert qual.eligible_count == 1
        registered = ops.register(
            run_id=row.run_id,
            model_id=row.model_id,
            status="passed",
            benchmark_id=benchmark_id,
            slice_id="smoke",
            evidence_path=ev_file,
            manifest_path=manifest,
        )
        assert registered.status == "passed"

        # Aggregate missing a planned sample must still fail.
        bad_row = row.model_copy(
            update={
                "native_score": {
                    "planned_sample_slots": 1,
                    "cost_basis": "unmeasured_no_provider_metering",
                },
            },
        )
        bad_ev = tmp_path / f"{adapter_id}_bad.jsonl"
        bad_ev.write_text(bad_row.model_dump_json() + "\n", encoding="utf-8")
        bad_qual = ops.qualify(bad_ev)
        assert bad_qual.ok is False
        with pytest.raises(BenchEvalError, match="not live-proof qualified"):
            ops.register(
                run_id=row.run_id,
                model_id=row.model_id,
                status="passed",
                benchmark_id=benchmark_id,
                slice_id="smoke",
                evidence_path=bad_ev,
                manifest_path=manifest,
            )


def test_f006_readiness_recognizes_route_scoped_tier2_approvals() -> None:
    by_id = {row.benchmark_id: row for row in OperatorOperations().readiness()}
    for approved in ("terminal-bench", "gpqa-diamond", "hle", "bfcl-v4"):
        item = by_id[approved]
        assert item.tier2_state == "route-scoped-approved"
        assert "Tier-2 is not claimed" not in item.blockers

    cybermetric = by_id["cybermetric-500"]
    assert cybermetric.tier2_state == "missing-ledger"
    assert "Tier-2 is not claimed" in cybermetric.blockers


def test_f007_historical_retired_route_run_detail_stays_readable(tmp_path: Path) -> None:
    ops = OperatorOperations()
    artifact = tmp_path / "harbor.json"
    artifact.write_text('{"ok": true}\n', encoding="utf-8")
    ev_path = tmp_path / "terminus.jsonl"
    manifest_path = tmp_path / "runs.jsonl"
    row = EvidenceRecord(
        run_id="run-20260908-150221-437459-86b913ba",
        task_id="fix-git",
        instance_id="fix-git",
        model_id="ollama-qwen3.5-397b-fc",
        agent_id="terminus-2",
        provider_id="ollama-cloud",
        provider_config_hash="sha256:prov",
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1+data-abc",
        slice_id="tier1-one",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.17.1",
        backend="harbor",
        execution_profile="E2",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=45.0,
        artifact_paths=[str(artifact)],
        verifier_log_path=str(artifact),
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        attempt_validity="valid",
        created_at=datetime(2026, 9, 8, 15, 2, tzinfo=UTC),
    )
    ev_path.write_text(row.model_dump_json() + "\n", encoding="utf-8")
    append_live_run(
        manifest_path,
        LiveRunRecord(
            run_id=row.run_id,
            host="dev-box-cpu",
            benchmark="terminal-bench",
            slice_id="tier1-one",
            runtime=None,
            model_id=row.model_id,
            status="passed",
            evidence_path=str(ev_path),
            generated_at=datetime(2026, 9, 8, 15, 2, tzinfo=UTC),
        ),
    )

    detail = ops.run_detail(row.run_id, manifest_path)
    assert detail.summary.status == "passed"
    assert len(detail.evidence) == 1
    assert detail.qualification is not None
    assert detail.qualification.ok is False
    assert "current launch admission unavailable" in detail.qualification.reasons[0]

    with pytest.raises(BenchEvalError, match="not live-proof qualified"):
        ops.register(
            run_id=row.run_id,
            model_id=row.model_id,
            status="passed",
            benchmark_id="terminal-bench",
            slice_id="tier1-one",
            evidence_path=ev_path,
            manifest_path=manifest_path,
        )


def test_f009_unmetered_cost_renders_unavailable_instead_of_zero() -> None:
    cyber_row = EvidenceRecord(
        run_id="run-cm",
        task_id="cybermetric-1",
        instance_id="cybermetric-1",
        model_id="gemini-3-flash-preview",
        provider_id="bytellm",
        provider_config_hash="sha256:prov",
        benchmark_id="cybermetric-500",
        benchmark_version="cybermetric-500@1.0+data-abc",
        slice_id="smoke-5",
        adapter_id="cybermetric",
        harness_kind="cybermetric-native",
        harness_version="cybermetric-evaluator-v1@d736",
        backend="local",
        execution_profile="E0",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=5.0,
        token_usage={"prompt_tokens": 627, "completion_tokens": 602, "total_tokens": 7553},
        adapter_metadata={"reported_cost_usd": "unavailable"},
        interpretation_label="adapter_smoke",
        verifier_integrity_label="bencheval",
        attempt_validity="valid",
        created_at=datetime(2026, 11, 30, 10, 16, tzinfo=UTC),
    )
    sheet = load_default_pricing()
    md = generate_evidence_report([cyber_row], pricing_sheet=sheet)
    assert "- Total cost (USD): unavailable (unmetered)" in md
    assert "- Total cost (USD): 0.0000" not in md
    assert "- Estimated cost (USD): `unavailable` (basis: `unavailable`)" in md

    b_row = _harbor_record(
        run_id="b",
        runtime_id="claude-code",
        runtime_config_hash="sha256:b",
    ).model_copy(
        update={
            "token_usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            "model_id": "gemini-3-flash-preview",
            "adapter_metadata": {"reported_cost_usd": "unavailable"},
        },
    )
    c_row = _harbor_record(
        run_id="c",
        runtime_id="codex-cli",
        runtime_config_hash="sha256:c",
    ).model_copy(
        update={
            "token_usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            "model_id": "gemini-3-flash-preview",
            "adapter_metadata": {"reported_cost_usd": "unavailable"},
        },
    )
    cmp_md = render_product_comparison_markdown(
        compare_product_evidence([b_row], [c_row], pricing_sheet=sheet),
    )
    assert "$0.0000 (unavailable)" not in cmp_md
    assert "| unavailable |" in cmp_md
