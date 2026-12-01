"""Contracts for Milestone M-OC1 (operator decision clarity)."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations
from bencheval.benchmark_plan import plan_control_plane
from bencheval.cli import main
from bencheval.control_plane_executor import _evidence_from_outcome
from bencheval.evidence import (
    EvidenceRecord,
    aggregate_phase_timings,
    extract_record_diagnostics,
)
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.paths import repo_root
from bencheval.pricing import (
    estimate_record_cost,
    estimate_records_cost,
    extract_token_accounting,
    load_default_pricing,
)
from bencheval.product_compare import (
    assess_product_comparison_validity,
    compare_product_evidence,
    render_product_comparison_markdown,
)
from bencheval.report import (
    generate_evidence_report,
    generate_evidence_report_with_runtime_panel,
)
from bencheval.stats import aggregate_pass_hat_k, pass_at_k, pass_hat_k
from bencheval.terminal_bench_harbor import HarborCliResult, parse_harbor_instance_outcome
from bencheval.ui.pages import _evidence_table_rows, _format_operational_summary

_UNSET = object()


def _make_record(
    *,
    run_id: str = "run-1",
    task_id: str = "fix-git",
    instance_id: str | None = "fix-git",
    model_id: str = "gpt-5.2-2025-12-11",
    runtime_id: str | None = "codex-cli",
    runtime_version: str | None = "0.101.0",
    runtime_config_hash: object = _UNSET,
    provider_id: str | None = "bytellm",
    provider_config_hash: str | None = "sha256:prov",
    benchmark_id: str | None = "terminal-bench",
    benchmark_version: str | None = "terminal-bench@2.1+data-abc",
    slice_id: str | None = "smoke-5",
    adapter_id: str | None = "terminal-bench-harbor",
    harness_kind: str | None = "harbor",
    harness_version: str | None = "harbor@0.17.1",
    backend: str = "harbor",
    primary_pass: bool = True,
    partial_score: float = 1.0,
    cost_usd: float = 0.0,
    latency_sec: float = 10.0,
    failure_class: str | None = None,
    attempt_validity: str | None = "valid",
    counts_toward_pass_at_k: bool | None = None,
    logical_attempt_number: int | None = None,
    interpretation_label: str | None = "product_comparison",
    token_usage: dict[str, int] | None = None,
    native_score: dict[str, object] | None = None,
    adapter_metadata: dict[str, str] | None = None,
) -> EvidenceRecord:
    resolved_rt_hash = (
        ("sha256:rt" if runtime_id is not None else None)
        if runtime_config_hash is _UNSET
        else runtime_config_hash
    )
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=instance_id,
        model_id=model_id,
        runtime_id=runtime_id,
        runtime_version=runtime_version,
        runtime_config_hash=resolved_rt_hash,
        provider_id=provider_id,
        provider_config_hash=provider_config_hash,
        benchmark_id=benchmark_id,
        benchmark_version=benchmark_version,
        slice_id=slice_id,
        adapter_id=adapter_id,
        harness_kind=harness_kind,
        harness_version=harness_version,
        backend=backend,
        execution_profile="E2",
        primary_pass=primary_pass,
        partial_score=partial_score,
        cost_usd=cost_usd,
        latency_sec=latency_sec,
        failure_class=failure_class,
        attempt_validity=attempt_validity,
        counts_toward_pass_at_k=counts_toward_pass_at_k,
        logical_attempt_number=logical_attempt_number,
        interpretation_label=interpretation_label,
        token_usage=token_usage,
        native_score=native_score or {},
        adapter_metadata=adapter_metadata or {},
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


def _write_jsonl(path: Path, rows: list[EvidenceRecord]) -> None:
    path.write_text("".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8")


def _harbor_cli(returncode: int = 0, latency_sec: float = 185.0) -> HarborCliResult:
    return HarborCliResult(
        returncode=returncode,
        stdout="ok\n",
        stderr="",
        latency_sec=latency_sec,
        command=("harbor", "run"),
    )


def test_harbor_preserves_dual_outcome_redacted_exception_timings_and_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "custom-env-secret-xyz987")
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    result_payload = {
        "environment_setup": {
            "started_at": "2026-11-30T08:10:46.000Z",
            "finished_at": "2026-11-30T08:10:48.500Z",
        },
        "agent_setup": {
            "started_at": "2026-11-30T08:10:48.500Z",
            "finished_at": "2026-11-30T08:11:00.500Z",
        },
        "agent_execution": {
            "started_at": "2026-11-30T08:11:00.500Z",
            "finished_at": "2026-11-30T08:13:42.996Z",
        },
        "verifier": {
            "started_at": "2026-11-30T08:13:43.507Z",
            "finished_at": "2026-11-30T08:13:50.007Z",
        },
        "exception_info": {
            "exception_type": "UnknownApiError",
            "exception_message": (
                "API failed key=custom-env-secret-xyz987 token=sk-testsecret-1234567890abcdef"
            ),
            "exception_traceback": "Trace: Bearer custom-env-secret-xyz987",
            "occurred_at": "2026-11-30T08:13:42.996Z",
        },
        "agent_info": {"name": "claude-code", "version": "2.1.12"},
        "agent_result": {
            "n_input_tokens": 1500,
            "n_cache_tokens": 200,
            "n_output_tokens": 450,
            "cost_usd": 0.0123,
        },
        "verifier_result": {"rewards": {"reward": 1.0}},
    }
    (artifacts / "result.json").write_text(json.dumps(result_payload), encoding="utf-8")

    outcome = parse_harbor_instance_outcome(
        instance_id="fix-git",
        cli=_harbor_cli(),
        artifacts_dir=artifacts,
        repo_root=tmp_path,
        harness_version="harbor@0.17.1",
        expected_agent_name="claude-code",
        expected_agent_version="2.1.12",
    )

    assert outcome.primary_pass is False
    assert outcome.failure_class == "runtime_launch_failure"
    assert outcome.cost_usd == pytest.approx(0.0123)
    assert outcome.token_usage == {
        "prompt_tokens": 1500,
        "completion_tokens": 450,
        "cache_tokens": 200,
        "total_tokens": 1950,
    }
    assert outcome.native_score["verifier_reward"] == pytest.approx(1.0)
    assert outcome.native_score["dual_outcome_conflict"] == "runtime_error_with_verifier_pass"
    assert outcome.native_score["phase_timings_sec"] == {
        "environment_setup": 2.5,
        "agent_setup": 12.0,
        "agent_execution": 162.496,
        "verifier": 6.5,
    }

    exc_summary = outcome.native_score["runtime_exception"]
    assert isinstance(exc_summary, dict)
    assert exc_summary["exception_type"] == "UnknownApiError"
    assert "custom-env-secret-xyz987" not in exc_summary["exception_message"]
    assert "sk-testsecret-1234567890abcdef" not in exc_summary["exception_message"]

    raw_exc = outcome.native_score["exception_info"]
    assert isinstance(raw_exc, dict)
    assert "custom-env-secret-xyz987" not in raw_exc["exception_message"]
    assert "sk-testsecret-1234567890abcdef" not in raw_exc["exception_message"]
    assert "custom-env-secret-xyz987" not in raw_exc["exception_traceback"]

    plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="claude-code",
        model_id="kimi-k2.7-code",
    )
    record = _evidence_from_outcome(
        plan=plan,
        run_id="run-peer3-case",
        outcome=outcome,
        execution_profile="E2",
    )
    assert record.token_usage == outcome.token_usage
    diag = extract_record_diagnostics(record)
    assert diag.verifier_reward == pytest.approx(1.0)
    assert diag.dual_outcome_conflict == "runtime_error_with_verifier_pass"
    assert diag.runtime_exception_type == "UnknownApiError"
    assert diag.phase_timings_sec["agent_execution"] == pytest.approx(162.496)


def test_harbor_setup_timeout_step_fallback_and_inverted_timestamps(tmp_path: Path) -> None:
    timeout_dir = tmp_path / "timeout"
    timeout_dir.mkdir()
    timeout_payload = {
        "agent_setup": {
            "started_at": "2026-11-30T08:00:00Z",
            "finished_at": "2026-11-30T08:10:00Z",
        },
        "agent_execution": {
            "started_at": "2026-11-30T08:10:05Z",
            "finished_at": "2026-11-30T08:10:01Z",
        },
        "exception_info": {
            "exception_type": "AgentSetupTimeoutError",
            "exception_message": "Agent setup exceeded 600s",
            "occurred_at": "2026-11-30T08:10:00Z",
        },
        "agent_result": {},
        "step_results": [
            {
                "agent_result": {
                    "n_input_tokens": 100,
                    "n_output_tokens": 25,
                    "cost_usd": 0.002,
                },
            },
            {
                "agent_result": {
                    "n_input_tokens": 50,
                    "n_output_tokens": 10,
                    "cost_usd": 0.001,
                },
            },
        ],
    }
    (timeout_dir / "result.json").write_text(json.dumps(timeout_payload), encoding="utf-8")

    outcome = parse_harbor_instance_outcome(
        instance_id="fix-git",
        cli=_harbor_cli(returncode=1, latency_sec=600.0),
        artifacts_dir=timeout_dir,
        repo_root=tmp_path,
        harness_version="harbor@0.17.1",
    )
    assert outcome.primary_pass is False
    assert "dual_outcome_conflict" not in outcome.native_score
    assert "verifier_reward" not in outcome.native_score
    assert outcome.native_score["phase_timings_sec"] == {"agent_setup": 600.0}
    assert outcome.token_usage == {
        "prompt_tokens": 150,
        "completion_tokens": 35,
        "total_tokens": 185,
    }
    assert outcome.cost_usd == pytest.approx(0.003)


def test_dated_pricing_unattributed_tokens_and_bundle_export(tmp_path: Path) -> None:
    sheet = load_default_pricing()
    assert sheet is not None
    assert sheet.version == "2026-12-01"
    assert sheet.lookup_by_model("gpt-5.2-2025-12-11")[1].input_usd_per_mtok == Decimal("2.5")
    assert sheet.lookup_by_model("glm-5.2")[1].output_usd_per_mtok == Decimal("4.40")
    assert sheet.lookup_by_model("claude-sonnet-4-5")[1].input_usd_per_mtok == Decimal("3.0")
    assert sheet.lookup_by_model("gpt-4o")[1].output_usd_per_mtok == Decimal("10.0")
    kimi = sheet.lookup_by_model("kimi-k2-0711-preview")[1]
    assert kimi.input_usd_per_mtok is None and kimi.output_usd_per_mtok is None

    # CyberMetric-500 Gemini Flash example: 627 prompt, 602 visible completion, 7553 total.
    assert extract_token_accounting(
        {"prompt_tokens": 627, "completion_tokens": 602, "total_tokens": 7553},
    ) == (627, 602, 6926, 6324, 7553)

    gpt_row = _make_record(
        model_id="gpt-5.2-2025-12-11",
        cost_usd=0.0,
        token_usage={"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1700},
    )
    est_ref = estimate_record_cost(gpt_row, sheet)
    assert gpt_row.cost_usd == 0.0
    assert est_ref.basis == "reference_rate_estimate"
    assert est_ref.pricing_version == "2026-12-01"
    assert est_ref.unattributed_tokens == 500
    assert est_ref.output_tokens_billed == 700
    expected_gpt = float((Decimal(1000) * Decimal("2.5") + Decimal(700) * Decimal("15.0")) / 10**6)
    assert est_ref.estimated_usd == pytest.approx(expected_gpt)

    reported_row = _make_record(model_id="kimi-k2-0711-preview", cost_usd=0.025)
    unpriced_row = _make_record(
        model_id="kimi-k2-0711-preview",
        cost_usd=0.0,
        token_usage={"prompt_tokens": 500, "completion_tokens": 100, "total_tokens": 600},
    )
    assert estimate_records_cost([reported_row], sheet).basis == "provider_reported"
    assert estimate_records_cost([unpriced_row], sheet).basis == "unavailable"
    assert (
        estimate_records_cost([reported_row, unpriced_row], sheet).basis
        == "partial_provider_reported"
    )
    assert (
        estimate_records_cost([gpt_row, unpriced_row], sheet).basis == "partial_reference_estimate"
    )
    assert estimate_records_cost([reported_row, gpt_row], sheet).basis == "mixed"

    bundle_dir = tmp_path / "bundle"
    subprocess.run(
        [str(repo_root() / "scripts" / "export-config-bundle.sh"), str(bundle_dir)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (bundle_dir / "config" / "pricing" / "2026-12-01.yaml").is_file()
    bundled_sheet = load_default_pricing(bundle_dir)
    assert bundled_sheet is not None
    assert bundled_sheet.version == "2026-12-01"


def test_pass_hat_k_and_pass_at_k_contracts() -> None:
    assert pass_hat_k(3, 5, 2) == pytest.approx(0.3)
    assert pass_hat_k(1, 5, 2) == 0.0
    assert pass_hat_k(5, 5, 5) == 1.0
    assert pass_at_k(2, 5, 3) == pytest.approx(0.9)

    for bad_args in [(True, 2, 1), (3, 2, 1), (1, 0, 1), (1, 2, 0), (1, 2, 3)]:
        with pytest.raises(ValueError):
            pass_hat_k(*bad_args)

    records = [
        _make_record(run_id="run-1", task_id="t1", instance_id="t1", primary_pass=True),
        _make_record(run_id="run-2", task_id="t1", instance_id="t1", primary_pass=True),
        _make_record(run_id="run-3", task_id="t1", instance_id="t1", primary_pass=False),
        _make_record(
            run_id="run-4",
            task_id="t1",
            instance_id="t1",
            primary_pass=False,
            failure_class="remote_infra_failure",
            attempt_validity="invalid",
        ),
    ]
    agg = aggregate_pass_hat_k(records)
    assert agg[1][0] == pytest.approx(2 / 3)
    assert agg[2] == (pytest.approx(1 / 3), 1)
    assert agg[3] == (0.0, 1)


def test_product_comparison_mode_vs_strict_auto_drift(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    claude_row = _make_record(
        run_id="run-claude",
        model_id="claude-sonnet-4-5",
        runtime_id="claude-code",
        runtime_version="2.1.12",
        provider_id="bytellm",
        primary_pass=False,
        partial_score=0.0,
        failure_class="runtime_launch_failure",
        attempt_validity="invalid",
        latency_sec=185.0,
        token_usage={"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200},
        native_score={
            "verifier_reward": 1.0,
            "dual_outcome_conflict": "runtime_error_with_verifier_pass",
            "runtime_exception": {"exception_type": "UnknownApiError"},
            "phase_timings_sec": {"environment_setup": 2.0, "agent_execution": 175.0},
        },
    )
    codex_row = _make_record(
        run_id="run-codex",
        model_id="gpt-5.2-2025-12-11",
        runtime_id="codex-cli",
        runtime_version="0.101.0",
        provider_id="bytellm",
        primary_pass=True,
        partial_score=1.0,
        latency_sec=95.0,
        token_usage={"prompt_tokens": 800, "completion_tokens": 100, "total_tokens": 900},
        native_score={
            "verifier_reward": 1.0,
            "phase_timings_sec": {"environment_setup": 1.5, "agent_execution": 90.0},
        },
    )
    base_clean = _make_record(
        run_id="run-base",
        model_id="claude-sonnet-4-5",
        runtime_id="claude-code",
        runtime_version="2.1.12",
        provider_id="bytellm",
        primary_pass=True,
        partial_score=1.0,
        latency_sec=120.0,
        token_usage={"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200},
        native_score={
            "verifier_reward": 1.0,
            "phase_timings_sec": {"environment_setup": 2.0, "agent_execution": 110.0},
        },
    )
    base_path = tmp_path / "base.jsonl"
    cur_path = tmp_path / "cur.jsonl"
    asymm_path = tmp_path / "asymm.jsonl"
    _write_jsonl(base_path, [base_clean])
    _write_jsonl(cur_path, [codex_row])
    _write_jsonl(asymm_path, [claude_row])

    auto_out = tmp_path / "auto_should_not_exist.md"
    assert main(["compare", str(base_path), str(cur_path), "--output", str(auto_out)]) == 2
    assert not auto_out.exists()
    with pytest.raises(BenchEvalError, match="dual-axis drift"):
        OperatorOperations().compare(
            base_path,
            cur_path,
            tmp_path / "ops_auto.md",
            output_format="markdown",
        )

    prod_json_out = tmp_path / "prod.json"
    exit_code = main(
        [
            "compare",
            str(base_path),
            str(cur_path),
            "--mode",
            "product",
            "--format",
            "json",
            "--output",
            str(prod_json_out),
        ],
    )
    assert exit_code == 0
    cli_stdout = json.loads(capsys.readouterr().out)
    assert cli_stdout["mode"] == "product"
    assert cli_stdout["interpretation_label"] == "product_comparison"
    assert set(cli_stdout["varied_axes"]) == {"model_id", "runtime_id"}

    prod_payload = json.loads(prod_json_out.read_text(encoding="utf-8"))
    assert prod_payload["validity"]["valid"] is True
    assert prod_payload["baseline"]["cost_estimate"]["basis"] == "reference_rate_estimate"
    assert prod_payload["current"]["phase_timings_sec"]["agent_execution"] == pytest.approx(90.0)

    prod_md_out = tmp_path / "prod.md"
    assert (
        main(
            [
                "compare",
                str(base_path),
                str(cur_path),
                "--mode",
                "product",
                "--format",
                "markdown",
                "--output",
                str(prod_md_out),
            ],
        )
        == 0
    )
    capsys.readouterr()
    assert "# Product comparison" in prod_md_out.read_text(encoding="utf-8")

    ops_prod_out = tmp_path / "ops_prod.md"
    ops_artifact = OperatorOperations().compare(
        base_path,
        cur_path,
        ops_prod_out,
        output_format="markdown",
        mode="product",
    )
    assert ops_artifact.valid is True
    assert ops_prod_out.is_file()

    # Asymmetric shared instance keeps shared instance visible in instance_deltas while invalid.
    assert (
        main(
            [
                "compare",
                str(asymm_path),
                str(cur_path),
                "--mode",
                "product",
                "--output",
                str(tmp_path / "asymm.md"),
            ],
        )
        == 1
    )
    capsys.readouterr()
    asymm_report = compare_product_evidence([claude_row], [codex_row])
    assert asymm_report.validity.valid is False
    assert asymm_report.instance_count == 0
    assert len(asymm_report.instance_deltas) == 1
    assert asymm_report.instance_deltas[0].baseline_dual_outcome_conflict is True
    assert asymm_report.instance_deltas[0].baseline_runtime_exception_type == "UnknownApiError"
    asymm_md = render_product_comparison_markdown(asymm_report)
    assert "ineligible (0) [reward=1.00 conflict]" in asymm_md

    # Within-side mixed runtime_version invalidates comparison.
    mixed_rt = _make_record(
        run_id="run-base",
        task_id="t2",
        instance_id="t2",
        model_id="claude-sonnet-4-5",
        runtime_id="claude-code",
        runtime_version="2.1.99",
    )
    verdict = assess_product_comparison_validity([base_clean, mixed_rt], [codex_row])
    assert verdict.valid is False
    assert any("runtime_version must be constant" in r for r in verdict.reasons)


def test_report_dto_and_ui_helpers_operator_clarity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BYTELLM_API_KEY", "bytellm-secret-999")
    legacy_row = _make_record(
        run_id="legacy",
        model_id="gpt-5.2-2025-12-11",
        runtime_id=None,
        runtime_version=None,
        harness_kind="inspect",
        harness_version="inspect@0.3",
        interpretation_label=None,
    )
    legacy_md = generate_evidence_report([legacy_row])
    assert "## Operational diagnostics" not in legacy_md
    assert "- Tokens:" not in legacy_md
    assert "pass^" not in legacy_md

    rows = [
        _make_record(
            run_id="run-op",
            task_id="fix-git",
            instance_id="fix-git",
            logical_attempt_number=1,
            primary_pass=False,
            partial_score=0.0,
            failure_class="runtime_launch_failure",
            attempt_validity="invalid",
            latency_sec=180.0,
            token_usage={"prompt_tokens": 500, "completion_tokens": 100, "total_tokens": 700},
            native_score={
                "verifier_reward": 1.0,
                "dual_outcome_conflict": "runtime_error_with_verifier_pass",
                "runtime_exception": {
                    "exception_type": "UnknownApiError",
                    "exception_message": "bad token bytellm-secret-999",
                    "occurred_at": "2026-11-30T08:13:42Z",
                },
                "phase_timings_sec": {"environment_setup": 2.0, "agent_execution": 170.0},
            },
        ),
        _make_record(
            run_id="run-op",
            task_id="fix-git",
            instance_id="fix-git",
            logical_attempt_number=2,
            primary_pass=True,
            partial_score=1.0,
            latency_sec=90.0,
            token_usage={"prompt_tokens": 400, "completion_tokens": 100, "total_tokens": 500},
            native_score={
                "verifier_reward": 1.0,
                "phase_timings_sec": {"environment_setup": 1.0, "agent_execution": 85.0},
            },
        ),
        _make_record(
            run_id="run-op",
            task_id="fix-git",
            instance_id="fix-git",
            logical_attempt_number=3,
            primary_pass=True,
            partial_score=1.0,
            latency_sec=80.0,
            token_usage={"prompt_tokens": 300, "completion_tokens": 50, "total_tokens": 350},
            native_score={
                "verifier_reward": 1.0,
                "phase_timings_sec": {"environment_setup": 1.0, "agent_execution": 75.0},
            },
        ),
    ]
    report_md = generate_evidence_report_with_runtime_panel(rows)
    assert "- Tokens: 1,550 total (1,200 input, 250 output, 100 unattributed)" in report_md
    assert "reference_rate_estimate" in report_md
    assert "2026-12-01" in report_md
    assert "Repeat reliability (pass^k): pass^2=100.00% (tasks=1)" in report_md
    assert "## Operational diagnostics" in report_md
    assert "bytellm-secret-999" not in report_md
    assert aggregate_phase_timings(rows) == {"environment_setup": 4.0, "agent_execution": 330.0}

    # Verify OperationalSummaryDTO aggregates all >200 rows while evidence stays bounded to 200,
    # and excludes ineligible passing rows (counts_toward_pass_at_k=False) from pass_count.
    ineligible_pass = _make_record(
        run_id="run-op",
        task_id="inelig-pass",
        instance_id="inelig-pass",
        primary_pass=True,
        partial_score=1.0,
        counts_toward_pass_at_k=False,
        token_usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    )
    many_rows = (
        rows
        + [ineligible_pass]
        + [
            _make_record(
                run_id="run-op",
                task_id=f"extra-{idx}",
                instance_id=f"extra-{idx}",
                primary_pass=True,
                partial_score=1.0,
                token_usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            )
            for idx in range(202)
        ]
    )
    ev_path = tmp_path / "op_evidence.jsonl"
    manifest_path = tmp_path / "runs.jsonl"
    _write_jsonl(ev_path, many_rows)
    append_live_run(
        manifest_path,
        LiveRunRecord(
            run_id="run-op",
            host="local",
            model_id="gpt-5.2-2025-12-11",
            status="completed",
            evidence_path=str(ev_path),
            generated_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        ),
    )
    detail = OperatorOperations().run_detail("run-op", manifest_path)
    assert detail.evidence_truncated is True
    assert len(detail.evidence) == 200
    assert detail.operational_summary is not None
    assert detail.operational_summary.pass_count == 204
    assert detail.operational_summary.eligible_count == 204
    assert detail.operational_summary.invalid_count == 2
    assert detail.operational_summary.dual_outcome_conflict_count == 1
    assert detail.operational_summary.total_tokens == 1550 + 203 * 15
    assert "bytellm-secret-999" not in (detail.evidence[0].runtime_exception_message or "")

    summary_line = _format_operational_summary(detail.operational_summary)
    assert "est $" in summary_line
    table_rows = _evidence_table_rows(detail)
    assert table_rows[0]["row_key"] == "0:fix-git"
    assert table_rows[1]["row_key"] == "1:fix-git"
    assert table_rows[0]["conflict"] == "runtime_error_with_verifier_pass"
