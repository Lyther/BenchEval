"""F009: HLE outputs are run-isolated under artifacts_dir; timeout is cumulative."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bencheval.benchmark_plan import plan_control_plane
from bencheval.hle_adapter import (
    HleCliResult,
    build_hle_run_commands,
    hle_output_stem,
    hle_run_paths,
    remaining_timeout_sec,
    run_hle_slice,
)


def _install_hle_scripts(home: Path) -> None:
    eval_dir = home / "hle_eval"
    eval_dir.mkdir(parents=True)
    (eval_dir / "run_model_predictions.py").write_text("# stub\n", encoding="utf-8")
    (eval_dir / "run_judge_results.py").write_text("# stub\n", encoding="utf-8")


def test_hle_commands_target_artifacts_work_dir_with_run_and_model_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "hle-home"
    _install_hle_scripts(home)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(home))

    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
        provider_id="bytellm",
    )
    # Full identity must retain provider + model_id (not basename-only). The
    # copy drops the binding snapshot: a plan without one launches the logical
    # id verbatim (legacy rule), which is what this identity check exercises.
    plan = plan.model_copy(
        update={"model_id": "org/kimi-k2.7-code", "model_binding_snapshot": None}
    )
    artifacts = tmp_path / "art" / "run-artifacts"
    run_id = "run-abc-123"
    pred_cmd, judge_cmd = build_hle_run_commands(
        plan=plan,
        max_samples=2,
        artifacts_dir=artifacts,
        run_id=run_id,
    )
    paths = hle_run_paths(
        artifacts_dir=artifacts,
        run_id=run_id,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )
    stem = hle_output_stem(
        run_id=run_id,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )
    assert "run-abc-123" in stem
    assert "bytellm" in stem
    assert "org_kimi-k2.7-code" in stem
    assert paths.work_dir == artifacts.resolve() / "hle-work"
    assert paths.predictions_path.parent == paths.work_dir
    assert paths.predictions_path.name == f"hle_{stem}.json"
    assert paths.judged_path.name == f"judged_hle_{stem}.json.json"
    assert Path(judge_cmd[judge_cmd.index("--predictions") + 1]) == paths.predictions_path
    assert pred_cmd[pred_cmd.index("--model") + 1] == "org/kimi-k2.7-code"


def test_remaining_timeout_sec_is_cumulative() -> None:
    assert remaining_timeout_sec(1000.0, now_monotonic=900.0) == 100
    assert remaining_timeout_sec(1000.0, now_monotonic=1000.0) == 0
    assert remaining_timeout_sec(1000.0, now_monotonic=1000.4) == 0
    assert remaining_timeout_sec(1000.0, now_monotonic=999.1) == 1


def test_run_hle_slice_writes_under_artifacts_and_passes_remaining_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "hle-home"
    _install_hle_scripts(home)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(home))

    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
        provider_id="bytellm",
    )
    artifacts = tmp_path / "art"
    run_id = "iso-run-1"
    paths = hle_run_paths(
        artifacts_dir=artifacts,
        run_id=run_id,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )
    seen_timeouts: list[int] = []
    clock = {"t": 1_000.0}

    def mono() -> float:
        return clock["t"]

    def fake(command, *, cwd: Path | None, timeout_sec: int, env=None) -> HleCliResult:
        # SUBSTITUTE_JUSTIFICATION
        # - substitute: injected process_runner + monotonic_clock
        # - replaces: real CAIS predict/judge subprocesses and wall clock
        # - necessity: prove artifact paths and cumulative timeout without live HF/API calls
        # - real-option: live HLE smoke; requires BENCHEVAL_HLE_HOME + credentials
        # - proof-limit: diagnostic for path/timeout wiring only
        # - real-proof: BLOCKED until live HLE pilot under docs/ops/dev-box-pilot.md
        assert cwd == paths.work_dir
        seen_timeouts.append(timeout_sec)
        if "run_model_predictions.py" in " ".join(command):
            paths.default_predictions_path.write_text("{}", encoding="utf-8")
            clock["t"] += 40.0
            return HleCliResult(0, "pred-ok", "", 40.0, tuple(command))
        assert Path(command[command.index("--predictions") + 1]) == paths.predictions_path
        assert paths.predictions_path.is_file()
        paths.judged_path.write_text(
            json.dumps(
                {
                    "q1": {"judge_response": {"correct": "yes"}},
                    "q2": {"judge_response": {"correct": "yes"}},
                },
            ),
            encoding="utf-8",
        )
        clock["t"] += 5.0
        return HleCliResult(0, "Accuracy: 100.0% | n = 2\n", "", 5.0, tuple(command))

    outcomes = run_hle_slice(
        plan=plan,
        artifacts_dir=artifacts,
        repo_root=tmp_path,
        process_runner=fake,
        timeout_sec=100,
        run_id=run_id,
        monotonic_clock=mono,
    )
    assert seen_timeouts == [100, 60]
    assert paths.predictions_path.is_file()
    assert paths.judged_path.is_file()
    assert paths.judged_path.is_relative_to(artifacts.resolve())
    assert outcomes[0].partial_score == pytest.approx(1.0)
    assert str(paths.judged_path) in (outcomes[0].native_score.get("score_source") or "")


def test_sv21_max_completion_tokens_preserves_unrelated_plan_bytes_and_varies_hle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from decimal import Decimal

    from pydantic import ValidationError

    from bencheval.application.dto import PlanRequestDTO
    from bencheval.application.operations import _plan_fingerprint
    from bencheval.benchmark_plan import run_plan_to_dry_run_dict
    from bencheval.domain import RunPlan, SliceBudget
    from bencheval.exceptions import BenchEvalError

    # 1. Unrelated Terminal-Bench plan omits unset max_completion_tokens while
    # preserving pre-existing None fields (byte-identical to pre-SV2.1 serialization).
    tb_plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    )
    tb_dump = tb_plan.model_dump(mode="json", exclude_none=False)
    assert "max_completion_tokens" not in tb_dump
    assert "agent_id" in tb_dump and tb_dump["agent_id"] is None
    assert "judge_model_id" in tb_dump and tb_dump["judge_model_id"] is None
    assert "max_completion_tokens" not in tb_plan.model_dump_json()
    assert "max_completion_tokens" not in run_plan_to_dry_run_dict(tb_plan)

    # 2. Reject 0, negative, and boolean max_completion_tokens.
    for bad in (0, -1, True, False):
        with pytest.raises(ValidationError):
            SliceBudget(
                max_instances=2,
                max_wall_clock_sec_per_instance=60,
                max_total_cost_usd=Decimal("1"),
                max_completion_tokens=bad,  # type: ignore[arg-type]
            )
        with pytest.raises(ValidationError):
            RunPlan.model_validate({**tb_dump, "max_completion_tokens": bad})

    # 3. Historical plan JSON without max_completion_tokens still validates cleanly.
    reloaded = RunPlan.model_validate_json(tb_plan.model_dump_json())
    assert reloaded.max_completion_tokens is None

    # 4. Varying HLE max_completion_tokens changes fingerprint, dry-run dict,
    # prediction argv, and saved evidence while leaving judge command untouched.
    _install_hle_scripts(tmp_path)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(tmp_path))
    plan_8k = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    assert plan_8k.max_completion_tokens == 8192
    plan_16k = plan_8k.model_copy(update={"max_completion_tokens": 16384})
    req = PlanRequestDTO(benchmark_id="hle", slice_id="smoke", model_id="kimi-k2.7-code")
    assert _plan_fingerprint(plan_8k, req) != _plan_fingerprint(plan_16k, req)
    assert run_plan_to_dry_run_dict(plan_16k)["max_completion_tokens"] == 16384

    pred_16k, judge_16k = build_hle_run_commands(
        plan=plan_16k,
        artifacts_dir=tmp_path / "art-16k",
        run_id="r-16k",
        max_samples=2,
    )
    pred_8k, judge_8k = build_hle_run_commands(
        plan=plan_8k,
        artifacts_dir=tmp_path / "art-16k",
        run_id="r-16k",
        max_samples=2,
    )
    assert pred_8k[pred_8k.index("--max_completion_tokens") + 1] == "8192"
    assert pred_16k[pred_16k.index("--max_completion_tokens") + 1] == "16384"
    assert judge_16k == judge_8k

    # 5. Launching an older HLE RunPlan with max_completion_tokens=None fails closed.
    legacy_hle = plan_8k.model_copy(update={"max_completion_tokens": None})
    with pytest.raises(BenchEvalError, match="max_completion_tokens"):
        build_hle_run_commands(
            plan=legacy_hle,
            artifacts_dir=tmp_path / "art-legacy",
            run_id="r-legacy",
            max_samples=2,
        )
    with pytest.raises(BenchEvalError, match="max_completion_tokens"):
        run_hle_slice(
            plan=legacy_hle,
            artifacts_dir=tmp_path / "art-legacy",
            repo_root=tmp_path,
            process_runner=lambda *a, **k: HleCliResult(0, "", "", 0.1, ()),
        )


def test_sv21_hle_adapter_captures_budget_zero_usage_empty_responses_and_prelaunch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bencheval.exceptions import AdapterFailureError, BenchEvalError

    _install_hle_scripts(tmp_path)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(tmp_path))
    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    ).model_copy(update={"max_completion_tokens": 12288})

    # Run 1: explicit zero usage + empty response scored as model_wrong_solution (not infra cap).
    artifacts = tmp_path / "art-zero"
    run_id = "run-sv21-zero"
    paths = hle_run_paths(
        artifacts_dir=artifacts,
        run_id=run_id,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )

    def runner_zero(command, *, cwd, timeout_sec, env):
        assert cwd == paths.work_dir
        if "run_model_predictions.py" in command[1]:
            assert command[command.index("--max_completion_tokens") + 1] == "12288"
            paths.default_predictions_path.write_text("{}", encoding="utf-8")
            return HleCliResult(0, "pred ok", "", 1.0, tuple(command))
        paths.judged_path.write_text(
            json.dumps(
                {
                    "q1": {
                        "response": "",
                        "usage": {"prompt_tokens": 50, "completion_tokens": 0, "total_tokens": 50},
                        "judge_response": {"correct": "no"},
                    },
                    "q2": {
                        "response": "valid text",
                        "judge_response": {"correct": "yes"},
                    },
                },
            ),
            encoding="utf-8",
        )
        return HleCliResult(0, "judge ok", "", 1.0, tuple(command))

    outcomes = run_hle_slice(
        plan=plan,
        artifacts_dir=artifacts,
        repo_root=tmp_path,
        process_runner=runner_zero,
        run_id=run_id,
    )
    out = outcomes[0]
    assert out.counts_toward_pass_at_k is True
    assert out.failure_class == "model_wrong_solution"
    assert out.adapter_metadata["hle_requested_max_completion_tokens"] == "12288"
    assert "--max_completion_tokens 12288" in out.adapter_metadata["hle_prediction_command"]
    assert "run_judge_results.py" in out.adapter_metadata["hle_judge_command"]
    assert out.native_score["requested_max_completion_tokens"] == 12288
    assert out.native_score["empty_or_whitespace_response_count"] == 1
    assert out.native_score["non_empty_response_count"] == 1
    assert out.native_score["missing_response_count"] == 0
    assert out.native_score["usable_usage_row_count"] == 1
    assert out.native_score["prompt_tokens_row_count"] == 1
    assert out.native_score["completion_tokens_row_count"] == 1
    assert out.native_score["total_tokens_row_count"] == 1
    assert out.native_score["total_prompt_tokens"] == 50
    assert out.native_score["total_completion_tokens"] == 0
    assert out.native_score["max_completion_tokens_observed"] == 0
    assert out.adapter_metadata["hle_token_usage_coverage"] == "partial"
    # Partial usage (1 of 2 items) stays in diagnostic native_score and never promotes to
    # aggregate token_usage (which pricing would otherwise bill as complete slice usage).
    assert out.token_usage is None

    # Full per-field coverage (2 of 2 items) exports aggregate token_usage and prices cleanly;
    # stored partial-usage records still refuse misleading reference_rate_estimate pricing.
    from datetime import UTC, datetime
    from decimal import Decimal

    from bencheval.evidence import EvidenceRecord
    from bencheval.pricing import (
        ModelPrice,
        PricingSheet,
        estimate_record_cost,
        estimate_records_cost,
    )

    artifacts_full = tmp_path / "art-full-usage"
    run_id_full = "run-sv21-full-usage"
    paths_full = hle_run_paths(
        artifacts_dir=artifacts_full,
        run_id=run_id_full,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )

    def runner_full_usage(command, *, cwd, timeout_sec, env):
        assert cwd == paths_full.work_dir
        if "run_model_predictions.py" in command[1]:
            paths_full.default_predictions_path.write_text("{}", encoding="utf-8")
            return HleCliResult(0, "pred ok", "", 1.0, tuple(command))
        paths_full.judged_path.write_text(
            json.dumps(
                {
                    "q1": {
                        "response": "",
                        "usage": {"prompt_tokens": 50, "completion_tokens": 0, "total_tokens": 50},
                        "judge_response": {"correct": "no"},
                    },
                    "q2": {
                        "response": "valid text",
                        "usage": {
                            "prompt_tokens": 70,
                            "completion_tokens": 20,
                            "total_tokens": 90,
                        },
                        "judge_response": {"correct": "yes"},
                    },
                },
            ),
            encoding="utf-8",
        )
        return HleCliResult(0, "judge ok", "", 1.0, tuple(command))

    full_out = run_hle_slice(
        plan=plan,
        artifacts_dir=artifacts_full,
        repo_root=tmp_path,
        process_runner=runner_full_usage,
        run_id=run_id_full,
    )[0]
    assert full_out.adapter_metadata["hle_token_usage_coverage"] == "complete"
    assert full_out.adapter_metadata["hle_token_usage_scope"] == "prediction_only_judge_unmetered"
    assert full_out.native_score["token_usage_scope"] == "prediction_only_judge_unmetered"
    assert full_out.token_usage == {"input_tokens": 120, "output_tokens": 20, "total_tokens": 140}

    from bencheval.application.operations import _build_operational_summary
    from bencheval.report import generate_evidence_report

    sheet = PricingSheet(
        version="2026-12-17",
        providers={
            "openai": [
                ModelPrice(
                    id=plan.model_id,
                    input_usd_per_mtok=Decimal("10"),
                    output_usd_per_mtok=Decimal("20"),
                )
            ]
        },
    )
    complete_rec = EvidenceRecord(
        run_id=run_id_full,
        task_id=full_out.instance_id,
        instance_id=full_out.instance_id,
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        model_id=plan.model_id,
        judge_model_id=plan.judge_model_id,
        execution_profile="E3",
        backend="inspect",
        primary_pass=False,
        partial_score=0.5,
        cost_usd=0.0,
        latency_sec=2.0,
        token_usage=full_out.token_usage,
        native_score=dict(full_out.native_score),
        adapter_metadata=dict(full_out.adapter_metadata),
        created_at=datetime(2026, 12, 17, tzinfo=UTC),
    )
    complete_est = estimate_record_cost(complete_rec, sheet)
    assert complete_est.basis == "partial_reference_estimate"
    assert complete_est.pricing_version == "2026-12-17"
    assert complete_est.estimated_usd is not None and complete_est.estimated_usd > 0.0
    assert complete_est.priced_records == 1
    assert estimate_records_cost([complete_rec], sheet).basis == "partial_reference_estimate"
    complete_md = generate_evidence_report([complete_rec], pricing_sheet=sheet)
    assert "basis: `partial_reference_estimate`" in complete_md
    assert "prediction-only, excludes unmetered judge phase" in complete_md
    assert "prediction-only, judge usage unmetered" in complete_md

    archived_partial_rec = complete_rec.model_copy(
        update={
            "run_id": "run-sv21-archived-partial",
            "token_usage": {"input_tokens": 50, "output_tokens": 0, "total_tokens": 50},
            "native_score": {
                "total": 2,
                "usable_usage_row_count": 1,
                "total_prompt_tokens": 50,
                "total_completion_tokens": 0,
            },
            "adapter_metadata": {"hle_usage_rows_present": "1"},
        }
    )
    partial_est = estimate_record_cost(archived_partial_rec, sheet)
    assert partial_est.basis == "unavailable"
    assert partial_est.estimated_usd is None
    assert partial_est.priced_records == 0
    assert partial_est.unpriced_records == 1
    assert partial_est.prompt_tokens == 50
    assert partial_est.total_tokens == 50

    archived_md = generate_evidence_report([archived_partial_rec], pricing_sheet=sheet)
    assert "- Tokens: 50 total" in archived_md
    assert "- Tokens: 0 total" not in archived_md
    assert "partial item usage coverage" in archived_md
    op_summary = _build_operational_summary([archived_partial_rec], pricing_sheet=sheet)
    assert op_summary is not None
    assert op_summary.total_tokens == 50
    assert op_summary.estimated_cost_usd is None
    assert op_summary.estimated_cost_basis == "unavailable"

    combined_est = estimate_records_cost([complete_rec, archived_partial_rec], sheet)
    assert combined_est.basis == "partial_reference_estimate"
    assert combined_est.priced_records == 1
    assert combined_est.unpriced_records == 1
    assert combined_est.prompt_tokens == 170

    # Run 2: prelaunch drift (divergent dataset env) must NOT stamp requested cap.
    monkeypatch.setenv("BENCHEVAL_HLE_DATASET", "untrusted/mirror")
    with pytest.raises(AdapterFailureError) as exc_info:
        run_hle_slice(
            plan=plan,
            artifacts_dir=tmp_path / "art-prelaunch",
            repo_root=tmp_path,
            process_runner=runner_zero,
            run_id="run-sv21-prelaunch",
        )
    assert exc_info.value.failure_label == "runtime_config_drift"
    assert "hle_requested_max_completion_tokens" not in exc_info.value.adapter_metadata
    monkeypatch.delenv("BENCHEVAL_HLE_DATASET")

    # Run 3: planner rejects setting max_completion_tokens on non-HLE slices or omitting on HLE.
    from bencheval import benchmark_plan as bp

    real_load = bp.load_slice_manifest

    def _inject_cap(path: Path):
        loaded = real_load(path)
        return loaded.model_copy(
            update={"budget": loaded.budget.model_copy(update={"max_completion_tokens": 4096})},
        )

    monkeypatch.setattr(bp, "load_slice_manifest", _inject_cap)
    with pytest.raises(BenchEvalError, match="does not consume or bind max_completion_tokens"):
        plan_control_plane(
            benchmark_id="gpqa-diamond",
            slice_id="smoke",
            runtime_id=None,
            model_id="kimi-k2.7-code",
        )

    def _drop_cap(path: Path):
        loaded = real_load(path)
        return loaded.model_copy(
            update={"budget": loaded.budget.model_copy(update={"max_completion_tokens": None})},
        )

    monkeypatch.setattr(bp, "load_slice_manifest", _drop_cap)
    with pytest.raises(
        BenchEvalError,
        match=r"must declare positive budget\.max_completion_tokens",
    ):
        plan_control_plane(
            benchmark_id="hle",
            slice_id="smoke",
            runtime_id=None,
            model_id="kimi-k2.7-code",
        )


def test_fsv04_fsv09_hle_phase_attribution_and_reasoning_at_limit_telemetry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-SV-04 & F-SV-09: phase-accurate failure attribution and reasoning/at-limit usage counts."""
    from datetime import UTC, datetime

    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.cli import main
    from bencheval.control_plane_executor import execute_control_plane_run
    from bencheval.evidence import read_evidence_jsonl
    from bencheval.exceptions import AdapterFailureError
    from bencheval.hle_adapter import (
        HleCliResult,
        decode_hle_judged_bytes,
        hle_run_paths,
        run_hle_slice,
    )
    from bencheval.live_run_manifest import LiveRunRecord, append_live_run
    from bencheval.proof_bundle import explain_private_proof, export_private_proof

    # 1. F-SV-09: decode_hle_judged_bytes captures reasoning tokens (including 0) and at-limit hits.
    judged_payload = {
        "q1": {
            "response": "",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 8192,
                "total_tokens": 8292,
                "completion_tokens_details": {"reasoning_tokens": 8192},
            },
            "judge_response": {"correct": "no"},
        },
        "q2": {
            "response": "42",
            "usage": {
                "prompt_tokens": 80,
                "completion_tokens": 120,
                "total_tokens": 200,
                "completion_tokens_details": {"reasoning_tokens": 0},
            },
            "judge_response": {"correct": "yes"},
        },
    }
    dec = decode_hle_judged_bytes(
        json.dumps(judged_payload).encode("utf-8"),
        max_samples=2,
        requested_max_completion_tokens=8192,
    )
    assert dec.reasoning_tokens_row_count == 2
    assert dec.total_reasoning_tokens == 8192
    assert dec.completion_tokens_at_limit_count == 1
    assert dec.completion_tokens_at_limit_denominator == 2

    # 2. F-SV-04: completed predictor + judge timeout accumulates latency, keeps prediction cap,
    # and report does not say "(0 executed attempts)".
    hle_home = tmp_path / "hle-home"
    _install_hle_scripts(hle_home)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(hle_home))
    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
        cleanup_policy="never",
    )
    art = tmp_path / "raw-jto"
    ev_path = tmp_path / "ev-jto.jsonl"
    paths = hle_run_paths(
        artifacts_dir=art,
        run_id="run-jto",
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )

    def _judge_timeout_runner(command, *, cwd, timeout_sec, env):
        del cwd, timeout_sec, env
        script = Path(command[1]).name
        if script == "run_model_predictions.py":
            paths.default_predictions_path.parent.mkdir(parents=True, exist_ok=True)
            paths.default_predictions_path.write_text("{}", encoding="utf-8")
            return HleCliResult(0, "", "", 0.35, tuple(command))
        raise AdapterFailureError(
            "hle harness timed out after 1s",
            failure_label="runtime_budget_exceeded",
            latency_sec=1.0,
            adapter_metadata={"hle_command": " ".join(command)},
        )

    execute_control_plane_run(
        plan=plan,
        output_path=ev_path,
        artifacts_dir=art,
        hle_process_runner=_judge_timeout_runner,
        run_id="run-jto",
    )
    jto_rows = read_evidence_jsonl(ev_path)
    assert jto_rows[0].failure_class == "runtime_budget_exceeded"
    assert jto_rows[0].latency_sec == pytest.approx(1.35)
    assert jto_rows[0].adapter_metadata["hle_failed_phase"] == "judge"
    assert jto_rows[0].adapter_metadata["hle_prediction_completed"] == "true"
    assert jto_rows[0].adapter_metadata["hle_requested_max_completion_tokens"] == "8192"
    rep_md = tmp_path / "rep-jto.md"
    assert main(["report", str(ev_path), "--output", str(rep_md)]) == 0
    rep_text = rep_md.read_text(encoding="utf-8")
    assert "(0 executed attempts)" not in rep_text
    assert "physical_calls=unknown" in rep_text

    # 3. F-SV-04: predictor nonzero exit (rc=7) is NOT attributed to judge_returncode.
    art_exit = tmp_path / "raw-pexit"
    ev_exit = tmp_path / "ev-pexit.jsonl"

    def _predict_exit_runner(command, *, cwd, timeout_sec, env):
        del cwd, timeout_sec, env
        return HleCliResult(7, "", "predictor failed\n", 0.1, tuple(command))

    execute_control_plane_run(
        plan=plan,
        output_path=ev_exit,
        artifacts_dir=art_exit,
        hle_process_runner=_predict_exit_runner,
        run_id="run-pexit",
    )
    manifest = tmp_path / "manifest.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id="run-pexit",
            host="test-host",
            benchmark="hle",
            slice_id="smoke",
            runtime=None,
            model_id=plan.model_id,
            evidence_path=str(ev_exit),
            status="failed",
            generated_at=datetime.now(UTC),
        ),
    )
    proof = export_private_proof(
        run_id="run-pexit",
        evidence_path=ev_exit,
        artifacts_dir=art_exit,
        manifest_path=manifest,
        output_dir=tmp_path / "proof-pexit",
    )
    exp = explain_private_proof(proof.root)
    assert exp.score_status == "unavailable"
    assert exp.protocol_capture["judge_returncode"] is None
    assert exp.protocol_capture["prediction_returncode"] == 7
    assert "nonzero_judge_exit_unscored" not in exp.reason_codes
    assert "nonzero_prediction_exit_unscored" in exp.reason_codes

    # 4. F-SV-09 end-to-end: scored run stamps reasoning & at-limit usage in metadata.
    art_ok = tmp_path / "raw-ok"
    paths_ok = hle_run_paths(
        artifacts_dir=art_ok,
        run_id="run-fsv09",
        provider_id=plan.provider_id,
        model_id=plan.model_id,
    )

    def _ok_runner(command, *, cwd, timeout_sec, env):
        del cwd, timeout_sec, env
        if Path(command[1]).name == "run_model_predictions.py":
            paths_ok.default_predictions_path.parent.mkdir(parents=True, exist_ok=True)
            paths_ok.default_predictions_path.write_text("{}", encoding="utf-8")
        else:
            paths_ok.judged_path.write_text(json.dumps(judged_payload), encoding="utf-8")
        return HleCliResult(0, "", "", 0.05, tuple(command))

    (out_ok,) = run_hle_slice(
        plan=plan,
        artifacts_dir=art_ok,
        repo_root=tmp_path,
        process_runner=_ok_runner,
        run_id="run-fsv09",
    )
    assert out_ok.native_score["total_reasoning_tokens"] == 8192
    assert out_ok.native_score["reasoning_tokens_row_count"] == 2
    assert out_ok.native_score["completion_tokens_at_limit_count"] == 1
    assert out_ok.adapter_metadata["hle_reasoning_tokens_sum"] == "8192"
    assert out_ok.adapter_metadata["hle_reasoning_tokens_rows_present"] == "2"
    assert out_ok.adapter_metadata["hle_completion_tokens_at_limit_count"] == "1"
    assert out_ok.adapter_metadata["hle_completion_tokens_at_limit_denominator"] == "2"


def test_r2_04_r2_05_exec_launch_boundaries_and_single_slice_latency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R2-04 & R2-05: pre-exec spawn failures stay unlaunched; slice latency is charged once."""
    import sys
    from datetime import UTC, datetime

    from bencheval import terminal_bench_harbor as tb
    from bencheval.application import OperatorOperations
    from bencheval.cli import main
    from bencheval.control_plane_executor import execute_control_plane_run
    from bencheval.evidence import read_evidence_jsonl
    from bencheval.exceptions import AdapterFailureError
    from bencheval.hle_adapter import _default_process_runner
    from bencheval.live_run_manifest import LiveRunRecord, append_live_run
    from bencheval.proof_bundle import explain_private_proof, export_private_proof
    from bencheval.score_summary import extract_run_protocol_snapshots
    from tests.specs import test_bfcl_derived_run_contracts as derived

    # 1. HLE pre-exec OSError on predict vs judge preserves only actually launched phases.
    home = tmp_path / "hle-home"
    scripts = home / "hle_eval"
    scripts.mkdir(parents=True)
    monkeypatch.setenv("BENCHEVAL_HLE_HOME", str(home))
    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
        cleanup_policy="never",
    )
    empty_path = tmp_path / "empty-path"
    empty_path.mkdir()
    for phase in ("predict", "judge"):
        art = tmp_path / f"raw-{phase}"
        ev = tmp_path / f"ev-{phase}.jsonl"
        rid = f"r2-exec-{phase}"
        paths = hle_run_paths(
            artifacts_dir=art, run_id=rid, provider_id=plan.provider_id, model_id=plan.model_id
        )
        pred_target = str(paths.default_predictions_path)
        (scripts / "run_model_predictions.py").write_text(
            f"from pathlib import Path\nPath({pred_target!r}).write_text('{{}}')\n",
            encoding="utf-8",
        )
        (scripts / "run_judge_results.py").write_text(
            "raise AssertionError('should not run')\n", encoding="utf-8"
        )

        def _spawn_runner(command, *, cwd, timeout_sec, env, _phase=phase):
            name = "judge" if "--judge" in command else "predict"
            exe = tuple(command) if name == _phase else (sys.executable, *command[1:])
            return _default_process_runner(
                exe, cwd=cwd, timeout_sec=4, env={"PATH": str(empty_path)}
            )

        execute_control_plane_run(
            plan=plan,
            output_path=ev,
            artifacts_dir=art,
            hle_process_runner=_spawn_runner,
            run_id=rid,
        )
        rows = read_evidence_jsonl(ev)
        snap = extract_run_protocol_snapshots(rows)[0]
        m = tmp_path / f"manifest-{phase}.jsonl"
        append_live_run(
            m,
            LiveRunRecord(
                run_id=rid,
                host="offline",
                benchmark="hle",
                slice_id="smoke",
                runtime=None,
                model_id=plan.model_id,
                evidence_path=str(ev),
                status="failed",
                generated_at=datetime.now(UTC),
            ),
        )
        pf = export_private_proof(
            run_id=rid,
            evidence_path=ev,
            artifacts_dir=art,
            manifest_path=m,
            output_dir=tmp_path / f"proof-{phase}",
        )
        expl = explain_private_proof(pf.root)
        assert expl.protocol_capture["failed_phase"] == phase
        assert expl.protocol_capture["judge_launched"] is False
        assert expl.protocol_capture["prediction_completed"] == (phase == "judge")
        if phase == "predict":
            assert (
                expl.protocol_capture["requested_max_completion_tokens_status"]
                == "declared_in_plan_not_launched"
            )
            assert snap.execution_outcomes["physical_calls"] == 0
            assert snap.fields["provider_config_hash"].source == "requested"
        else:
            assert (
                expl.protocol_capture["requested_max_completion_tokens_status"]
                == "captured_from_launch_and_plan"
            )

    # 2. Harbor OSError spawn failure: 0 physical calls, 1 prelaunch rejection, requested hash.
    monkeypatch.setenv("OLLAMA_API_KEY", "offline-test-placeholder")
    tb_plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id=None,
        agent_id="terminus-2",
        model_id="ollama-qwen3.5-397b-fc",
        diagnostic=True,
    )
    tb_ev = tmp_path / "tb-exec-fail.jsonl"

    def _harbor_exec_fail(command, *, cwd, timeout_sec):
        return tb._default_process_runner(
            (str(tmp_path / "missing-harbor"), *command[1:]), cwd=cwd, timeout_sec=timeout_sec
        )

    execute_control_plane_run(
        plan=tb_plan,
        output_path=tb_ev,
        artifacts_dir=tmp_path / "tb-raw",
        harbor_process_runner=_harbor_exec_fail,
        run_id="r2-tb-exec",
    )
    tb_snap = extract_run_protocol_snapshots(read_evidence_jsonl(tb_ev))[0]
    assert tb_snap.execution_outcomes["physical_calls"] == 0
    assert tb_snap.execution_outcomes["prelaunch_rejected_slots"] == 1
    assert tb_snap.fields["provider_config_hash"].source == "requested"

    # 3. BFCL post-generation drift marks executed instance as launched (not prelaunch).
    bfcl_src = derived._source(tmp_path / "bfcl-src")
    bfcl_plan = derived._plan()
    bfcl_ev = tmp_path / "bfcl-drift.jsonl"

    def _mutate_during(root: Path) -> None:
        (root / "bfcl_eval" / "data" / "BFCL_v4_multiple.json").write_text("{}\n", encoding="utf-8")

    execute_control_plane_run(
        plan=bfcl_plan,
        output_path=bfcl_ev,
        artifacts_dir=tmp_path / "bfcl-raw",
        bfcl_process_runner=derived._runner([], during_generate=_mutate_during),
        bfcl_derived_source=bfcl_src,
        run_id="r2-bfcl-during",
    )
    bfcl_snap = extract_run_protocol_snapshots(read_evidence_jsonl(bfcl_ev))[0]
    assert bfcl_snap.execution_outcomes["prelaunch_rejected_slots"] == 1
    assert bfcl_snap.execution_outcomes["physical_calls"] is None

    # 4. R2-05: HLE failed slice charges combined elapsed latency once on CLI report and Console.
    art_lat = tmp_path / "raw-lat"
    ev_lat = tmp_path / "ev-lat.jsonl"
    paths_lat = hle_run_paths(
        artifacts_dir=art_lat, run_id="r2-lat", provider_id=plan.provider_id, model_id=plan.model_id
    )

    def _lat_runner(command, *, cwd, timeout_sec, env):
        del cwd, timeout_sec, env
        if "--judge" not in command:
            paths_lat.default_predictions_path.write_text("{}", encoding="utf-8")
            return HleCliResult(0, "", "", 0.35, tuple(command))
        raise AdapterFailureError(
            "hle harness timed out after 1s",
            failure_label="runtime_budget_exceeded",
            latency_sec=1.0,
            adapter_metadata={"hle_command": " ".join(command)},
        )

    execute_control_plane_run(
        plan=plan,
        output_path=ev_lat,
        artifacts_dir=art_lat,
        hle_process_runner=_lat_runner,
        run_id="r2-lat",
    )
    rep_lat = tmp_path / "rep-lat.md"
    assert main(["report", str(ev_lat), "--output", str(rep_lat)]) == 0
    lat_lines = [
        s for s in rep_lat.read_text(encoding="utf-8").splitlines() if "Total latency (sec)" in s
    ]
    assert len(lat_lines) == 1 and float(lat_lines[0].rsplit(":", 1)[-1]) == pytest.approx(1.35)
    m_lat = tmp_path / "manifest-lat.jsonl"
    append_live_run(
        m_lat,
        LiveRunRecord(
            run_id="r2-lat",
            host="offline",
            benchmark="hle",
            slice_id="smoke",
            runtime=None,
            model_id=plan.model_id,
            evidence_path=str(ev_lat),
            status="failed",
            generated_at=datetime.now(UTC),
        ),
    )
    op_lat = OperatorOperations().run_detail("r2-lat", manifest_path=m_lat).operational_summary
    assert op_lat is not None and op_lat.total_latency_sec == pytest.approx(1.35)
