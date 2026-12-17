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
    assert out.native_score["total_completion_tokens"] == 0
    assert out.native_score["max_completion_tokens_observed"] == 0
    assert out.token_usage == {"input_tokens": 50, "output_tokens": 0, "total_tokens": 50}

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
