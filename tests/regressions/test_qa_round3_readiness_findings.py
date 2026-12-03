"""Regression tests for QA round-3 merge blockers (F001, F009)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations
from bencheval.cli import main as cli_main
from bencheval.evidence import EvidenceRecord, extract_record_measured_cost_usd
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.model_compare import compare_model_evidence
from bencheval.pricing import load_default_pricing
from bencheval.product_compare import compare_product_evidence
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.runtime_compare import compare_runtime_evidence, render_runtime_comparison_markdown


def _harbor_row(
    *,
    run_id: str,
    runtime_id: str,
    primary_pass: bool = True,
    latency_sec: float = 120.0,
    physical_launch_id: str | None = None,
    logical_attempt_number: int | None = None,
    native_score: dict[str, object] | None = None,
    token_usage: dict[str, int] | None = None,
    interpretation_label: str = "adapter_smoke",
    model_id: str = "kimi-k2.7-code",
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id="fix-git",
        instance_id="fix-git",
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


def _claude_metered_row(
    *,
    run_id: str = "run-claude-1",
    with_explicit_tokens: bool = False,
) -> EvidenceRecord:
    return _harbor_row(
        run_id=run_id,
        runtime_id="claude-code",
        latency_sec=120.0,
        token_usage=(
            {"prompt_tokens": 92672, "completion_tokens": 725, "total_tokens": 93397}
            if with_explicit_tokens
            else None
        ),
        native_score={
            "verifier_result": {"rewards": {"reward": 1.0}},
            "agent_result": {
                "n_input_tokens": 92672,
                "n_cache_tokens": 53504,
                "n_output_tokens": 725,
                "cost_usd": 0.321428,
            },
        },
    )


def _codex_unmetered_row(*, run_id: str = "run-codex-1") -> EvidenceRecord:
    return _harbor_row(
        run_id=run_id,
        runtime_id="codex-cli",
        primary_pass=False,
        latency_sec=90.0,
        native_score={
            "verifier_result": {"rewards": {"reward": 0.0}},
            "agent_result": {
                "n_input_tokens": 50000,
                "n_output_tokens": 600,
                "cost_usd": None,
            },
        },
    )


def _write_jsonl(path: Path, rows: list[EvidenceRecord]) -> None:
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")


def test_f001_report_handles_replayed_and_extra_distinct_harbor_runs(tmp_path: Path) -> None:
    claude_1 = _claude_metered_row(run_id="run-claude-1")
    claude_2 = _claude_metered_row(run_id="run-claude-2")
    codex_1 = _codex_unmetered_row(run_id="run-codex-1")

    base_ev = tmp_path / "base.jsonl"
    base_md = tmp_path / "base.md"
    _write_jsonl(base_ev, [claude_1, codex_1])
    assert cli_main(["report", str(base_ev), "--output", str(base_md)]) == 0
    base_text = base_md.read_text(encoding="utf-8")
    assert "# Runtime comparison" in base_text

    # Exact duplicate row must produce the exact same report and runtime panel.
    replay_ev = tmp_path / "replay.jsonl"
    replay_md = tmp_path / "replay.md"
    _write_jsonl(replay_ev, [claude_1, claude_1, codex_1])
    assert cli_main(["report", str(replay_ev), "--output", str(replay_md)]) == 0
    assert replay_md.read_text(encoding="utf-8") == base_text

    # Third distinct retained run still renders full report even when 1:1 pairing is not unique.
    three_ev = tmp_path / "three.jsonl"
    three_md = tmp_path / "three.md"
    _write_jsonl(three_ev, [claude_1, claude_2, codex_1])
    assert cli_main(["report", str(three_ev), "--output", str(three_md)]) == 0
    three_text = three_md.read_text(encoding="utf-8")
    assert "- Tasks (attempts): 3" in three_text
    assert "Repeat reliability (pass^k): pass^2=100.00% (tasks=1)" in three_text
    assert "# Runtime comparison" not in three_text

    # Conflicting duplicate launch outcome still fails closed without writing report output.
    claude_conflict = _claude_metered_row(run_id="run-claude-1").model_copy(
        update={"primary_pass": False, "partial_score": 0.0},
    )
    conflict_ev = tmp_path / "conflict.jsonl"
    conflict_md = tmp_path / "conflict.md"
    _write_jsonl(conflict_ev, [claude_1, claude_conflict, codex_1])
    assert cli_main(["report", str(conflict_ev), "--output", str(conflict_md)]) == 1
    assert not conflict_md.exists()


def test_f001_run_detail_deduplicates_replayed_attempts_and_preserves_native_cost(
    tmp_path: Path,
) -> None:
    claude = _claude_metered_row(run_id="run-claude-dup", with_explicit_tokens=True)
    ev_path = tmp_path / "replayed-claude.jsonl"
    _write_jsonl(ev_path, [claude, claude])

    manifest_path = tmp_path / "runs.jsonl"
    append_live_run(
        manifest_path,
        LiveRunRecord(
            run_id="run-claude-dup",
            model_id="kimi-k2.7-code",
            host="test-host",
            status="completed",
            benchmark="terminal-bench",
            evidence_path=str(ev_path),
            generated_at=datetime(2026, 8, 25, 17, 45, tzinfo=UTC),
        ),
    )

    detail = OperatorOperations().run_detail("run-claude-dup", manifest_path=manifest_path)
    assert len(detail.evidence) == 1
    assert detail.evidence_total == 1
    assert detail.evidence_truncated is False
    assert detail.evidence[0].cost_usd == pytest.approx(0.321428)
    assert detail.operational_summary is not None
    assert detail.operational_summary.eligible_count == 1
    assert detail.operational_summary.pass_count == 1
    assert detail.operational_summary.total_latency_sec == pytest.approx(120.0)
    assert detail.operational_summary.total_tokens == 93397
    assert detail.operational_summary.estimated_cost_usd == pytest.approx(0.321428)


def test_f009_harbor_native_cost_and_unmetered_runtime_panel_consistency() -> None:
    claude = _claude_metered_row(with_explicit_tokens=True)
    codex = _codex_unmetered_row()
    assert extract_record_measured_cost_usd(claude) == pytest.approx(0.321428)
    assert extract_record_measured_cost_usd(codex) is None

    sheet = load_default_pricing()
    full_md = generate_evidence_report_with_runtime_panel([claude, codex], pricing_sheet=sheet)

    assert "- Total cost (USD): 0.3214 (partial: 1/2 metered, 1 unmetered)" in full_md
    assert "| fix-git | kimi-k2.7-code | harbor | yes | 1.0000 | 0.3214 |" in full_md
    assert "| fix-git | kimi-k2.7-code | harbor | no | 0.0000 | unavailable |" in full_md

    # Runtime panel must show 0.3214 for Claude Code, unavailable for Codex, and unavailable delta.
    panel_section = full_md.split("# Runtime comparison", maxsplit=1)[1]
    assert "| claude-code |" in panel_section
    assert " 0.3214 |" in panel_section
    assert "| codex-cli |" in panel_section
    assert " unavailable |" in panel_section
    assert "| fix-git | True | False | unavailable |" in panel_section
    assert "0.0000" not in panel_section

    rt_report = compare_runtime_evidence([claude], [codex])
    assert rt_report.baseline_total_cost_usd == pytest.approx(0.321428)
    assert rt_report.current_total_cost_usd is None
    assert rt_report.baseline_cost_unmetered_count == 0
    assert rt_report.current_cost_unmetered_count == 1

    # When both sides are metered via native agent_result cost_usd, Δ cost is numeric.
    codex_metered = _claude_metered_row(run_id="run-codex-metered").model_copy(
        update={
            "runtime_id": "codex-cli",
            "native_score": {
                "verifier_result": {"rewards": {"reward": 1.0}},
                "agent_result": {"n_input_tokens": 1000, "n_output_tokens": 100, "cost_usd": 0.1},
            },
        },
    )
    metered_rt = compare_runtime_evidence([claude], [codex_metered])
    assert metered_rt.current_total_cost_usd == pytest.approx(0.1)
    assert "-0.2214" in render_runtime_comparison_markdown(metered_rt)

    # Product and model comparisons also recover native Harbor cost_usd and keep unmetered None.
    prod_cmp = compare_product_evidence([claude], [codex])
    assert prod_cmp.baseline.total_cost_usd == pytest.approx(0.321428)
    assert prod_cmp.baseline.cost_metered_count == 1
    assert prod_cmp.baseline.cost_unmetered_count == 0
    assert prod_cmp.current.total_cost_usd is None
    assert prod_cmp.current.cost_metered_count == 0
    assert prod_cmp.current.cost_unmetered_count == 1
    assert prod_cmp.instance_deltas[0].baseline_cost_usd == pytest.approx(0.321428)
    assert prod_cmp.instance_deltas[0].current_cost_usd is None

    mc_claude = claude.model_copy(
        update={"model_id": "model-a", "interpretation_label": "model_comparison"},
    )
    mc_codex = codex.model_copy(
        update={
            "model_id": "model-b",
            "runtime_id": "claude-code",
            "runtime_version": "2.1.235",
            "runtime_config_hash": "sha256:claude-code-cfg",
            "interpretation_label": "model_comparison",
        },
    )
    model_cmp = compare_model_evidence([mc_claude], [mc_codex])
    assert model_cmp.baseline_total_cost_usd == pytest.approx(0.321428)
    assert model_cmp.baseline_cost_metered_count == 1
    assert model_cmp.baseline_cost_unmetered_count == 0
    assert model_cmp.current_total_cost_usd is None
    assert model_cmp.current_cost_metered_count == 0
    assert model_cmp.current_cost_unmetered_count == 1
