"""Regression tests for QA round-4 readiness findings (F001, F009, F014)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations
from bencheval.evidence import (
    EvidenceRecord,
    extract_harbor_token_usage,
    extract_record_measured_cost_usd,
    summarize_measured_cost_usd,
)
from bencheval.evidence_compare import compare_evidence_runs, render_comparison_json
from bencheval.exceptions import EvidenceValidationError
from bencheval.export import export_evidence
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.model_compare import compare_model_evidence, render_model_comparison_json
from bencheval.pricing import load_default_pricing
from bencheval.product_compare import (
    compare_product_evidence,
    render_product_comparison_json,
    render_product_comparison_markdown,
)
from bencheval.runtime_compare import compare_runtime_evidence, render_runtime_comparison_json
from bencheval.ui.pages import _evidence_table_rows


def _harbor_row(
    *,
    run_id: str,
    runtime_id: str,
    task_id: str = "fix-git",
    model_id: str = "kimi-k2.7-code",
    primary_pass: bool = True,
    latency_sec: float = 285.523,
    native_score: dict[str, object] | None = None,
    token_usage: dict[str, int] | None = None,
    interpretation_label: str = "adapter_smoke",
    physical_launch_id: str | None = None,
    logical_attempt_number: int | None = None,
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=task_id,
        model_id=model_id,
        execution_profile="E2",
        backend="harbor",
        primary_pass=primary_pass,
        partial_score=1.0 if primary_pass else 0.0,
        cost_usd=0.0,
        latency_sec=latency_sec,
        attempt_validity="valid",
        interpretation_label=interpretation_label,
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1",
        slice_id="tier1-one",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="0.17.1",
        runtime_id=runtime_id,
        runtime_version="2.1.235" if runtime_id == "claude-code" else "0.148.0",
        runtime_kind="cli_agent",
        runtime_config_hash=f"sha256:{runtime_id}-cfg",
        provider_id="bytellm",
        provider_config_hash="sha256:bytellm",
        token_usage=token_usage,
        native_score=native_score,
        physical_launch_id=physical_launch_id,
        logical_attempt_number=logical_attempt_number,
        created_at=datetime(2026, 8, 25, 17, 40, tzinfo=UTC),
    )


def _claude_row(*, run_id: str = "run-claude-1", task_id: str = "fix-git") -> EvidenceRecord:
    return _harbor_row(
        run_id=run_id,
        runtime_id="claude-code",
        task_id=task_id,
        latency_sec=285.523,
        token_usage={"prompt_tokens": 188000, "completion_tokens": 1796, "total_tokens": 189796},
        native_score={
            "verifier_result": {"rewards": {"reward": 1.0}},
            "agent_result": {
                "n_input_tokens": 188000,
                "n_output_tokens": 1796,
                "cost_usd": 0.321428,
            },
        },
    )


def _codex_row(*, run_id: str = "run-codex-1", task_id: str = "fix-git") -> EvidenceRecord:
    return _harbor_row(
        run_id=run_id,
        runtime_id="codex-cli",
        task_id=task_id,
        latency_sec=227.252,
        token_usage={"prompt_tokens": 88000, "completion_tokens": 1188, "total_tokens": 89188},
        native_score={
            "verifier_result": {"rewards": {"reward": 1.0}},
            "agent_result": {
                "n_input_tokens": 88000,
                "n_output_tokens": 1188,
                "cost_usd": None,
            },
        },
    )


def _write_jsonl(path: Path, rows: list[EvidenceRecord]) -> None:
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")


def test_f014_run_detail_binds_to_selected_run_id_in_combined_files(tmp_path: Path) -> None:
    ops = OperatorOperations()
    claude = _claude_row(run_id="run-claude-1")
    codex = _codex_row(run_id="run-codex-1")

    combined_harbor = tmp_path / "combined-harbor.jsonl"
    _write_jsonl(combined_harbor, [claude, codex])
    harbor_manifest = tmp_path / "harbor-runs.jsonl"
    for run_id, runtime in (("run-claude-1", "claude-code"), ("run-codex-1", "codex-cli")):
        append_live_run(
            harbor_manifest,
            LiveRunRecord(
                run_id=run_id,
                model_id="kimi-k2.7-code",
                runtime=runtime,
                benchmark="terminal-bench",
                slice_id="tier1-one",
                host="test-host",
                status="completed",
                evidence_path=str(combined_harbor),
                generated_at=datetime(2026, 8, 25, 17, 45, tzinfo=UTC),
            ),
        )

    codex_detail = ops.run_detail("run-codex-1", manifest_path=harbor_manifest)
    assert len(codex_detail.evidence) == 1
    assert codex_detail.evidence_total == 1
    assert codex_detail.evidence_truncated is False
    assert codex_detail.evidence[0].cost_usd is None
    assert codex_detail.operational_summary is not None
    assert codex_detail.operational_summary.pass_count == 1
    assert codex_detail.operational_summary.eligible_count == 1
    assert codex_detail.operational_summary.total_tokens == 89188
    assert codex_detail.operational_summary.total_latency_sec == pytest.approx(227.252)
    assert codex_detail.operational_summary.estimated_cost_usd is None
    assert codex_detail.qualification is not None
    assert codex_detail.qualification.ok is False
    assert codex_detail.qualification.eligible_count == 0
    assert any("run_id" in reason for reason in codex_detail.qualification.reasons)
    assert any("run-claude-1" in reason for reason in codex_detail.qualification.reasons)
    codex_rows = _evidence_table_rows(codex_detail)
    assert codex_rows[0]["tokens"] == "89,188"
    assert codex_rows[0]["cost"] == "unavailable"

    claude_detail = ops.run_detail("run-claude-1", manifest_path=harbor_manifest)
    assert len(claude_detail.evidence) == 1
    assert claude_detail.evidence_total == 1
    assert claude_detail.evidence_truncated is False
    assert claude_detail.evidence[0].cost_usd == pytest.approx(0.321428)
    assert claude_detail.operational_summary is not None
    assert claude_detail.operational_summary.pass_count == 1
    assert claude_detail.operational_summary.eligible_count == 1
    assert claude_detail.operational_summary.total_tokens == 189796
    assert claude_detail.operational_summary.total_latency_sec == pytest.approx(285.523)
    assert claude_detail.operational_summary.estimated_cost_usd == pytest.approx(0.321428)
    assert claude_detail.qualification is not None
    assert claude_detail.qualification.ok is False
    assert claude_detail.qualification.eligible_count == 0
    assert any("run-codex-1" in reason for reason in claude_detail.qualification.reasons)

    # Independent control: GPQA (1/1) + HLE (0/1) in one combined file must keep HLE at 0/1.
    gpqa_log = tmp_path / "gpqa.json"
    hle_log = tmp_path / "hle.json"
    gpqa_log.write_text('{"ok": true}\n', encoding="utf-8")
    hle_log.write_text('{"ok": true}\n', encoding="utf-8")
    gpqa_row = EvidenceRecord(
        run_id="run-gpqa-1",
        task_id="gpqa-diamond-smoke-aggregate",
        instance_id="gpqa-diamond-smoke-aggregate",
        model_id="gpt-5.4-2026-03-05",
        execution_profile="E3",
        backend="inspect",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=12.0,
        artifact_paths=[str(gpqa_log)],
        verifier_log_path=str(gpqa_log),
        benchmark_id="gpqa-diamond",
        benchmark_version="gpqa-diamond@1.0+data-abc",
        slice_id="smoke",
        adapter_id="gpqa",
        harness_kind="inspect-evals",
        harness_version="inspect-evals@0.8.0",
        provider_id="bytellm",
        provider_config_hash="sha256:prov",
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        attempt_validity="valid",
        native_score={"planned_sample_slots": 2, "cost_basis": "unmeasured_no_provider_metering"},
        adapter_metadata={
            "evidence_shape": "aggregate_slice",
            "producer_content_sha256": "sha256:" + ("a" * 64),
        },
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )
    hle_row = EvidenceRecord(
        run_id="run-hle-1",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        model_id="gpt-5.4-2026-03-05",
        execution_profile="E3",
        backend="local",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=18.0,
        artifact_paths=[str(hle_log)],
        verifier_log_path=str(hle_log),
        benchmark_id="hle",
        benchmark_version="hle@1.0+data-def",
        slice_id="smoke",
        adapter_id="hle",
        harness_kind="hle-native",
        harness_version="hle@5a81",
        provider_id="bytellm",
        provider_config_hash="sha256:prov",
        judge_model_id="gpt-5.3-chat-2026-03-03",
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        attempt_validity="valid",
        native_score={"planned_sample_slots": 2, "cost_basis": "unmeasured_no_provider_metering"},
        adapter_metadata={
            "evidence_shape": "aggregate_slice",
            "producer_content_sha256": "sha256:" + ("b" * 64),
        },
        created_at=datetime(2026, 12, 1, 12, 5, tzinfo=UTC),
    )
    combined_native = tmp_path / "combined-gpqa-hle.jsonl"
    _write_jsonl(combined_native, [gpqa_row, hle_row])
    native_manifest = tmp_path / "native-runs.jsonl"
    append_live_run(
        native_manifest,
        LiveRunRecord(
            run_id="run-hle-1",
            model_id="gpt-5.4-2026-03-05",
            benchmark="hle",
            slice_id="smoke",
            host="test-host",
            status="completed",
            evidence_path=str(combined_native),
            generated_at=datetime(2026, 12, 1, 12, 6, tzinfo=UTC),
        ),
    )
    hle_detail = ops.run_detail("run-hle-1", manifest_path=native_manifest)
    assert len(hle_detail.evidence) == 1
    assert hle_detail.evidence_total == 1
    assert hle_detail.evidence[0].task_id == "hle-smoke-aggregate"
    assert hle_detail.operational_summary is not None
    assert hle_detail.operational_summary.pass_count == 0
    assert hle_detail.operational_summary.eligible_count == 1
    assert hle_detail.qualification is not None
    assert hle_detail.qualification.ok is False
    assert hle_detail.qualification.eligible_count == 0
    assert any("run-gpqa-1" in reason for reason in hle_detail.qualification.reasons)

    # Foreign evidence file containing no matching run_id must withhold per-run headline.
    foreign_ev = tmp_path / "foreign.jsonl"
    _write_jsonl(foreign_ev, [claude])
    foreign_manifest = tmp_path / "foreign-runs.jsonl"
    append_live_run(
        foreign_manifest,
        LiveRunRecord(
            run_id="run-unmatched",
            model_id="kimi-k2.7-code",
            benchmark="terminal-bench",
            slice_id="tier1-one",
            host="test-host",
            status="completed",
            evidence_path=str(foreign_ev),
            generated_at=datetime(2026, 12, 1, 12, 10, tzinfo=UTC),
        ),
    )
    unmatched = ops.run_detail("run-unmatched", manifest_path=foreign_manifest)
    assert unmatched.evidence == ()
    assert unmatched.evidence_total == 0
    assert unmatched.evidence_truncated is False
    assert unmatched.operational_summary is None
    assert unmatched.qualification is not None
    assert unmatched.qualification.ok is False
    assert any("run-unmatched" in reason for reason in unmatched.qualification.reasons)
    assert all(not act.allowed for act in unmatched.actions if act.id != "evidence.register")


def test_f001_duckdb_parquet_and_run_detail_deduplicate_exact_replays(tmp_path: Path) -> None:
    try:
        import duckdb
        import pyarrow.parquet as pq
    except ImportError:
        pytest.skip("analytics extra not installed")

    claude = _claude_row(run_id="run-claude-1")
    codex = _codex_row(run_id="run-codex-1")

    base_ev = tmp_path / "base.jsonl"
    replay_ev = tmp_path / "replay.jsonl"
    _write_jsonl(base_ev, [claude, codex])
    _write_jsonl(replay_ev, [claude, claude, codex])

    base_db = export_evidence(base_ev, fmt="duckdb", output_dir=tmp_path / "wh-base")
    replay_db = export_evidence(replay_ev, fmt="duckdb", output_dir=tmp_path / "wh-replay")
    replay_pq = export_evidence(replay_ev, fmt="parquet", output_dir=tmp_path / "pq-replay")
    assert len(pq.read_table(replay_pq / "attempts.parquet").to_pylist()) == 2

    query = """
        SELECT runtime_id, attempt_count, pass_count, total_cost_usd, total_latency_sec,
               cost_metered_count, cost_unmetered_count
        FROM runtime_comparison
        ORDER BY runtime_id
    """
    con_base = duckdb.connect(str(base_db), read_only=True)
    con_replay = duckdb.connect(str(replay_db))
    try:
        base_rows = con_base.execute(query).fetchall()
        replay_rows = con_replay.execute(query).fetchall()
        assert base_rows == replay_rows
        assert len(replay_rows) == 2
        assert replay_rows[0][:3] == ("claude-code", 1, 1)
        assert replay_rows[0][3] == pytest.approx(0.321428)
        assert replay_rows[0][4] == pytest.approx(285.523)
        assert replay_rows[0][5:] == (1, 0)
        assert replay_rows[1][:3] == ("codex-cli", 1, 1)
        assert replay_rows[1][3] is None
        assert replay_rows[1][4] == pytest.approx(227.252)
        assert replay_rows[1][5:] == (0, 1)

        # Direct SQL duplicate inserts into attempts must not double SQL view results.
        con_replay.execute(
            "INSERT INTO attempts SELECT * FROM attempts WHERE runtime_id = 'claude-code'",
        )
        assert con_replay.execute(query).fetchall() == replay_rows
        assert (
            con_replay.execute(
                "SELECT COUNT(*) FROM attempt_scores WHERE run_id = 'run-claude-1'",
            ).fetchone()[0]
            == 1
        )
        assert (
            con_replay.execute(
                "SELECT COUNT(*) FROM cost_latency WHERE run_id = 'run-claude-1'",
            ).fetchone()[0]
            == 1
        )

        # Conflicting duplicate inserts sharing launch_key must be excluded across all SQL views.
        con_replay.execute(
            """
            INSERT INTO attempts
            SELECT * REPLACE (FALSE AS primary_pass, 0.99 AS cost_usd)
            FROM attempts
            WHERE runtime_id = 'claude-code'
            LIMIT 1
            """,
        )
        remaining = con_replay.execute(query).fetchall()
        assert len(remaining) == 1
        assert remaining[0][0] == "codex-cli"
        assert (
            con_replay.execute(
                "SELECT COUNT(*) FROM attempt_scores WHERE run_id = 'run-claude-1'",
            ).fetchone()[0]
            == 0
        )
        assert (
            con_replay.execute(
                "SELECT COUNT(*) FROM cost_latency WHERE run_id = 'run-claude-1'",
            ).fetchone()[0]
            == 0
        )
    finally:
        con_base.close()
        con_replay.close()

    # Conflicting duplicate launch keys fail closed in export.
    claude_conflict = claude.model_copy(update={"primary_pass": False, "partial_score": 0.0})
    conflict_ev = tmp_path / "conflict.jsonl"
    _write_jsonl(conflict_ev, [claude, claude_conflict])
    with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
        export_evidence(conflict_ev, fmt="duckdb", output_dir=tmp_path / "wh-conflict")
    with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
        export_evidence(conflict_ev, fmt="parquet", output_dir=tmp_path / "pq-conflict")

    # Three distinct native launches for the same task remain 3 attempts.
    three_ev = tmp_path / "three.jsonl"
    _write_jsonl(
        three_ev,
        [
            _claude_row(run_id="run-claude-1"),
            _claude_row(run_id="run-claude-2"),
            _claude_row(run_id="run-claude-3"),
        ],
    )
    three_db = export_evidence(three_ev, fmt="duckdb", output_dir=tmp_path / "wh-three")
    con_three = duckdb.connect(str(three_db), read_only=True)
    try:
        total_attempts = con_three.execute(
            "SELECT SUM(attempt_count) FROM runtime_comparison",
        ).fetchone()[0]
        assert total_attempts == 3
    finally:
        con_three.close()

    # Run Detail truncation reflects deduplicated rows rather than raw replay count.
    single_replay_ev = tmp_path / "single-replay.jsonl"
    _write_jsonl(single_replay_ev, [claude, claude])
    manifest = tmp_path / "replay-runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id="run-claude-1",
            model_id="kimi-k2.7-code",
            benchmark="terminal-bench",
            host="test-host",
            status="completed",
            evidence_path=str(single_replay_ev),
            generated_at=datetime(2026, 8, 25, 17, 45, tzinfo=UTC),
        ),
    )
    detail = OperatorOperations().run_detail("run-claude-1", manifest_path=manifest)
    assert len(detail.evidence) == 1
    assert detail.evidence_total == 1
    assert detail.evidence_truncated is False


def test_f009_machine_readable_and_warehouse_costs_preserve_null_and_coverage(
    tmp_path: Path,
) -> None:
    try:
        import duckdb
        import pyarrow.parquet as pq
    except ImportError:
        pytest.skip("analytics extra not installed")

    claude_t1 = _claude_row(run_id="run-claude-1", task_id="fix-git")
    codex_t1 = _codex_row(run_id="run-codex-1", task_id="fix-git")
    claude_t2_unmetered = _codex_row(run_id="run-claude-1", task_id="task-2").model_copy(
        update={
            "runtime_id": "claude-code",
            "runtime_version": "2.1.235",
            "runtime_config_hash": "sha256:claude-code-cfg",
        },
    )
    codex_t2_unmetered = _codex_row(run_id="run-codex-1", task_id="task-2")

    # 1. Product comparison JSON: unmetered side returns null; partial side shows coverage.
    prod_report = compare_product_evidence(
        [claude_t1],
        [codex_t1],
        pricing_sheet=load_default_pricing(),
    )
    prod_json = json.loads(render_product_comparison_json(prod_report))
    assert prod_json["baseline"]["total_cost_usd"] == pytest.approx(0.321428)
    assert prod_json["baseline"]["cost_metered_count"] == 1
    assert prod_json["baseline"]["cost_unmetered_count"] == 0
    assert prod_json["current"]["total_cost_usd"] is None
    assert prod_json["current"]["cost_metered_count"] == 0
    assert prod_json["current"]["cost_unmetered_count"] == 1
    assert prod_json["instance_deltas"][0]["baseline_cost_usd"] == pytest.approx(0.321428)
    assert prod_json["instance_deltas"][0]["current_cost_usd"] is None
    assert prod_json["instance_deltas"][0]["current_cost_unmetered_count"] == 1

    prod_partial = compare_product_evidence(
        [claude_t1, claude_t2_unmetered],
        [codex_t1, codex_t2_unmetered],
        pricing_sheet=load_default_pricing(),
    )
    prod_partial_json = json.loads(render_product_comparison_json(prod_partial))
    assert prod_partial_json["baseline"]["total_cost_usd"] == pytest.approx(0.321428)
    assert prod_partial_json["baseline"]["cost_metered_count"] == 1
    assert prod_partial_json["baseline"]["cost_unmetered_count"] == 1
    assert prod_partial_json["current"]["total_cost_usd"] is None
    assert prod_partial_json["current"]["cost_unmetered_count"] == 2
    assert "partial_provider_reported, 1/2 priced" in render_product_comparison_markdown(
        prod_partial,
    )

    # 2. Model comparison JSON: unmetered side -> null; partial side -> subtotal + coverage.
    mc_b1 = claude_t1.model_copy(
        update={"model_id": "model-a", "interpretation_label": "model_comparison"},
    )
    mc_b2 = claude_t2_unmetered.model_copy(
        update={"model_id": "model-a", "interpretation_label": "model_comparison"},
    )
    mc_c1 = codex_t1.model_copy(
        update={
            "model_id": "model-b",
            "runtime_id": "claude-code",
            "runtime_version": "2.1.235",
            "runtime_config_hash": "sha256:claude-code-cfg",
            "interpretation_label": "model_comparison",
        },
    )
    mc_c2 = codex_t2_unmetered.model_copy(
        update={
            "model_id": "model-b",
            "runtime_id": "claude-code",
            "runtime_version": "2.1.235",
            "runtime_config_hash": "sha256:claude-code-cfg",
            "interpretation_label": "model_comparison",
        },
    )
    model_partial = compare_model_evidence([mc_b1, mc_b2], [mc_c1, mc_c2])
    model_json = json.loads(render_model_comparison_json(model_partial))
    assert model_json["baseline_total_cost_usd"] == pytest.approx(0.321428)
    assert model_json["baseline_cost_metered_count"] == 1
    assert model_json["baseline_cost_unmetered_count"] == 1
    assert model_json["current_total_cost_usd"] is None
    assert model_json["current_cost_metered_count"] == 0
    assert model_json["current_cost_unmetered_count"] == 2

    # 3. Runtime comparison JSON preserves metered and unmetered counts for partial coverage.
    rt_partial = compare_runtime_evidence(
        [claude_t1, claude_t2_unmetered],
        [codex_t1, codex_t2_unmetered],
    )
    rt_json = json.loads(render_runtime_comparison_json(rt_partial))
    assert rt_json["baseline_total_cost_usd"] == pytest.approx(0.321428)
    assert rt_json["baseline_cost_metered_count"] == 1
    assert rt_json["baseline_cost_unmetered_count"] == 1
    assert rt_json["current_total_cost_usd"] is None
    assert rt_json["current_cost_metered_count"] == 0
    assert rt_json["current_cost_unmetered_count"] == 2

    # 4. Legacy evidence_compare JSON recovers measured cost and marks unmetered delta null.
    legacy_report = compare_evidence_runs([claude_t1], [codex_t1], mode="legacy")
    legacy_json = json.loads(render_comparison_json(legacy_report))
    assert legacy_json["task_deltas"][0]["baseline_cost_usd"] == pytest.approx(0.321428)
    assert legacy_json["task_deltas"][0]["current_cost_usd"] is None
    assert legacy_json["task_deltas"][0]["delta_cost_usd"] is None

    # 5. Warehouse Parquet + DuckDB preserve measured amounts, NULL unmetered rows, and coverage.
    partial_ev = tmp_path / "partial-warehouse.jsonl"
    _write_jsonl(partial_ev, [claude_t1, claude_t2_unmetered, codex_t1])
    pq_out = export_evidence(partial_ev, fmt="parquet", output_dir=tmp_path / "pq-partial")
    pq_attempts = pq.read_table(pq_out / "attempts.parquet").to_pylist()
    by_key = {(row["runtime_id"], row["task_id"]): row for row in pq_attempts}
    assert by_key[("claude-code", "fix-git")]["cost_usd"] == pytest.approx(0.321428)
    assert by_key[("claude-code", "fix-git")]["cost_metered"] is True
    assert by_key[("claude-code", "task-2")]["cost_usd"] is None
    assert by_key[("claude-code", "task-2")]["cost_metered"] is False
    assert by_key[("codex-cli", "fix-git")]["cost_usd"] is None
    assert by_key[("codex-cli", "fix-git")]["cost_metered"] is False

    duck_out = export_evidence(partial_ev, fmt="duckdb", output_dir=tmp_path / "duck-partial")
    con = duckdb.connect(str(duck_out), read_only=True)
    try:
        rows = con.execute(
            "SELECT runtime_id, total_cost_usd, cost_metered_count, cost_unmetered_count "
            "FROM runtime_comparison ORDER BY runtime_id",
        ).fetchall()
        assert rows[0][0] == "claude-code"
        assert rows[0][1] == pytest.approx(0.321428)
        assert rows[0][2:] == (1, 1)
        assert rows[1] == ("codex-cli", None, 0, 1)
    finally:
        con.close()


def test_bugbot_partial_step_costs_require_complete_step_metering() -> None:
    claude = _claude_row(run_id="run-claude-1", task_id="fix-git")
    partial_steps = _harbor_row(
        run_id="run-partial-steps",
        runtime_id="claude-code",
        task_id="fix-git",
        native_score={
            "verifier_result": {"rewards": {"reward": 1.0}},
            "agent_result": {},
            "step_results": [
                {
                    "agent_result": {
                        "n_input_tokens": 1000,
                        "n_output_tokens": 100,
                        "cost_usd": 0.10,
                    },
                },
                {
                    "agent_result": {
                        "n_input_tokens": 2000,
                        "n_output_tokens": 200,
                        "cost_usd": None,
                    },
                },
            ],
        },
    )
    usage, step_cost = extract_harbor_token_usage(partial_steps.native_score or {})
    assert usage == {"prompt_tokens": 3000, "completion_tokens": 300, "total_tokens": 3300}
    assert step_cost is None
    assert extract_record_measured_cost_usd(partial_steps) is None
    assert summarize_measured_cost_usd([partial_steps]) == (None, 0, 1)
    assert summarize_measured_cost_usd([claude, partial_steps]) == (
        pytest.approx(0.321428),
        1,
        1,
    )

    # Top-level agent_result.cost_usd remains authoritative when present alongside uncosted steps.
    rolled_up = _harbor_row(
        run_id="run-rollup",
        runtime_id="claude-code",
        task_id="fix-git",
        native_score={
            "verifier_result": {"rewards": {"reward": 1.0}},
            "agent_result": {
                "n_input_tokens": 3000,
                "n_output_tokens": 300,
                "cost_usd": 0.321428,
            },
            "step_results": [
                {
                    "agent_result": {
                        "n_input_tokens": 1000,
                        "n_output_tokens": 100,
                        "cost_usd": None,
                    },
                },
            ],
        },
    )
    assert extract_record_measured_cost_usd(rolled_up) == pytest.approx(0.321428)
