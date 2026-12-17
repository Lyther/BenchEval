from __future__ import annotations

import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

from bencheval.cli import main
from bencheval.doctor import (
    OPERATOR_DOCTOR_BACKENDS,
    PILOT_DOCTOR_BACKEND,
    run_doctor,
    run_pilot_doctor,
)
from bencheval.domain import ExecutionProfile

# SUBSTITUTE_JUSTIFICATION
# - substitute: pytest monkeypatch controls for binary discovery, version/command probes,
#   Docker availability, Inspect import state, and credential environment
# - replaces: host PATH binaries, Docker daemon state, provider env, and Inspect import
# - necessity: covered tests deterministically exercise present, absent, broken, and
#   credential-missing states that one real host cannot expose simultaneously and safely
# - real-option: real doctor commands cannot force every negative state without mutating
#   the operator host
# - proof-limit: proves doctor decision logic only, not real host/provider availability
# - real-proof: BLOCKED until scripts/doctor-pilot.sh runs on the provisioned dev-box
# - covered tests: test_pilot_doctor_all_present,
#   test_pilot_doctor_ignores_bfcl_dependency,
#   test_pilot_doctor_ignores_broken_bfcl_cli,
#   test_pilot_doctor_ignores_demoted_swe_dependency,
#   test_pilot_doctor_missing_harbor, test_pilot_doctor_docker_unavailable,
#   test_pilot_doctor_version_probe_failure_still_pass,
#   test_pilot_doctor_bytellm_route_credentials,
#   test_pilot_doctor_bytellm_route_missing_key, test_pilot_doctor_model_credentials_fail,
#   test_pilot_doctor_requires_provider_credentials, test_cli_doctor_profile_pilot_json,
#   test_cli_doctor_pilot_requires_no_backend, and
#   test_run_doctor_provider_check_unchanged_after_refactor,
#   test_inspect_doctor_docker_requirement_matches_profile

_PILOT_BINARIES = ("harbor",)


def test_operator_doctor_backends_include_native_harnesses() -> None:
    assert OPERATOR_DOCTOR_BACKENDS == (
        "inspect",
        "harbor",
        "bfcl-native",
        "hle-native",
        "swebench-native",
    )


def _patch_binaries(
    monkeypatch: pytest.MonkeyPatch,
    *,
    present: set[str],
    versions: dict[str, str] | None = None,
) -> None:
    versions = versions or {}
    monkeypatch.setattr(
        "bencheval.doctor.binary_on_path",
        lambda name: name in present,
    )
    monkeypatch.setattr(
        "bencheval.doctor._version_line",
        lambda binary: versions.get(binary),
    )


def _patch_pilot_host(
    monkeypatch: pytest.MonkeyPatch,
    *,
    present: set[str] | None = None,
    docker_ok: bool = True,
    versions: dict[str, str] | None = None,
) -> None:
    if present is None:
        present = set(_PILOT_BINARIES)
    versions = versions or {}
    _patch_binaries(monkeypatch, present=present, versions=versions)

    monkeypatch.setattr("bencheval.doctor.docker_available", lambda: docker_ok)


def test_pilot_doctor_all_present(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(
        monkeypatch,
        versions={"harbor": "0.9.0"},
    )
    report = run_pilot_doctor()
    assert report.backend == PILOT_DOCTOR_BACKEND
    assert report.ok is True
    assert [c.name for c in report.checks] == ["harbor_cli", "docker"]


def test_pilot_doctor_ignores_bfcl_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_pilot_host(monkeypatch, present={"harbor"})
    report = run_pilot_doctor()
    assert all(c.name != "bfcl_eval" for c in report.checks)
    assert report.ok is True


def test_pilot_doctor_ignores_demoted_swe_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_pilot_host(monkeypatch, present={"harbor"})
    report = run_pilot_doctor()
    assert all(c.name != "mini_extra" for c in report.checks)
    assert report.ok is True


def test_pilot_doctor_missing_harbor(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch, present=set())
    report = run_pilot_doctor()
    harbor = next(c for c in report.checks if c.name == "harbor_cli")
    assert harbor.status == "fail"
    assert report.ok is False


def test_pilot_doctor_docker_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch, docker_ok=False)
    report = run_pilot_doctor()
    docker = next(c for c in report.checks if c.name == "docker")
    assert docker.status == "fail"
    assert report.ok is False


def test_pilot_doctor_version_probe_failure_still_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    # On PATH but --version unavailable must not be a failure (lenient gate).
    _patch_pilot_host(monkeypatch, versions={})
    report = run_pilot_doctor()
    harbor = next(c for c in report.checks if c.name == "harbor_cli")
    assert harbor.status == "pass"
    assert "PATH" in harbor.message
    assert report.ok is True


def test_pilot_doctor_bytellm_route_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("BYTELLM_API_KEY", "sk-test")
    report = run_pilot_doctor(model_id="glm-5.2")
    cred = next(c for c in report.checks if c.name == "provider_credentials")
    assert cred.status == "pass"
    assert "BYTELLM_API_KEY" in cred.message
    assert "sk-test" not in cred.message
    assert report.ok is True


def test_pilot_doctor_bytellm_route_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch)
    monkeypatch.delenv("BYTELLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    report = run_pilot_doctor(model_id="glm-5.2")
    cred = next(c for c in report.checks if c.name == "provider_credentials")
    assert cred.status == "fail"
    assert "BYTELLM_API_KEY" in cred.message
    assert report.ok is False


def test_pilot_doctor_model_credentials_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    report = run_pilot_doctor(model_id="anthropic/claude-test")
    cred = next(c for c in report.checks if c.name == "provider_credentials")
    assert cred.status == "fail"
    assert report.ok is False


def test_pilot_doctor_requires_provider_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch)
    # kimi-k2.7-code routes to bytellm: its credential must be absent too, or a
    # credentialed operator shell turns this negative case into a pass.
    monkeypatch.delenv("BYTELLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    report = run_pilot_doctor(model_id="kimi-k2.7-code")
    cred = next(c for c in report.checks if c.name == "provider_credentials")
    assert cred.status == "fail"
    assert report.ok is False


def test_cli_doctor_profile_pilot_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(
        monkeypatch,
        versions={"harbor": "0.9.0"},
    )
    monkeypatch.setenv("BYTELLM_API_KEY", "sk-test")
    buf = StringIO()
    with redirect_stdout(buf):
        code = main(["doctor", "--profile", "pilot", "--model", "kimi-k2.7-code"])
    assert code == 0
    payload = json.loads(buf.getvalue())
    assert payload["backend"] == PILOT_DOCTOR_BACKEND
    assert payload["ok"] is True
    names = [c["name"] for c in payload["checks"]]
    assert names == ["harbor_cli", "docker", "provider_credentials"]


def test_cli_doctor_pilot_requires_no_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_pilot_host(monkeypatch)
    monkeypatch.setenv("BYTELLM_API_KEY", "sk-test")
    buf = StringIO()
    with redirect_stdout(buf):
        code = main(["doctor", "--profile", "pilot", "--model", "kimi-k2.7-code"])
    assert code in (0, 1)
    payload = json.loads(buf.getvalue())
    assert payload["backend"] == PILOT_DOCTOR_BACKEND


def test_cli_doctor_requires_backend_without_pilot() -> None:
    buf = StringIO()
    with redirect_stderr(buf):
        code = main(["doctor", "--model", "kimi-k2.7-code"])
    assert code == 2
    assert "--backend" in buf.getvalue()


def test_run_doctor_provider_check_unchanged_after_refactor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("bencheval.doctor._try_import_inspect_ai", lambda: ("0.3.0", None))
    monkeypatch.setattr("bencheval.doctor.docker_available", lambda: True)
    monkeypatch.setenv("BYTELLM_API_KEY", "sk-test")
    report = run_doctor("inspect", model_id="kimi-k2.7-code")
    cred = next(c for c in report.checks if c.name == "provider_credentials")
    assert cred.status == "pass"
    assert report.backend == "inspect"


@pytest.mark.parametrize(
    ("profile", "expected_status"),
    [("E0", "skip"), ("E1", "fail"), ("E3", "skip"), ("E4", "fail")],
)
def test_inspect_doctor_docker_requirement_matches_profile(
    monkeypatch: pytest.MonkeyPatch,
    profile: ExecutionProfile,
    expected_status: str,
) -> None:
    monkeypatch.setattr("bencheval.doctor._try_import_inspect_ai", lambda: ("0.3.0", None))
    monkeypatch.setattr("bencheval.doctor.docker_available", lambda: False)

    report = run_doctor("inspect", execution_profile=profile)

    docker = next(check for check in report.checks if check.name == "docker")
    assert docker.status == expected_status


def test_sv21_plan_doctor_exposes_hle_max_completion_tokens_and_omits_on_non_hle() -> None:
    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.doctor import plan_selection, run_plan_doctor

    hle_plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    assert hle_plan.max_completion_tokens == 8192
    hle_sel = plan_selection(hle_plan)
    assert hle_sel["max_completion_tokens"] == 8192
    hle_report = run_plan_doctor(hle_plan)
    cap_check = next(c for c in hle_report.checks if c.name == "hle_max_completion_tokens")
    assert cap_check.status == "pass"
    assert "8192" in cap_check.message

    legacy_hle_plan = hle_plan.model_copy(update={"max_completion_tokens": None})
    legacy_report = run_plan_doctor(legacy_hle_plan)
    legacy_cap_check = next(
        c for c in legacy_report.checks if c.name == "hle_max_completion_tokens"
    )
    assert legacy_cap_check.status == "fail"
    assert legacy_report.ok is False

    tb_plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    )
    assert tb_plan.max_completion_tokens is None
    assert "max_completion_tokens" not in plan_selection(tb_plan)


def test_sv21_non_hle_plan_with_max_completion_tokens_fails_closed_everywhere(
    tmp_path: Path,
) -> None:
    import json

    from pydantic import ValidationError

    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.bfcl_native_adapter import run_bfcl_instance
    from bencheval.control_plane_executor import execute_control_plane_run
    from bencheval.doctor import run_plan_doctor
    from bencheval.domain import RunPlan
    from bencheval.exceptions import BenchEvalError
    from bencheval.gpqa_adapter import run_gpqa_slice
    from bencheval.terminal_bench_harbor import run_terminal_bench_instance

    gpqa_plan = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    # 1. Deserializing a non-HLE RunPlan carrying max_completion_tokens is rejected.
    tampered_json = json.loads(gpqa_plan.model_dump_json())
    tampered_json["max_completion_tokens"] = 4096
    with pytest.raises(ValidationError, match="does not consume or bind max_completion_tokens"):
        RunPlan.model_validate_json(json.dumps(tampered_json))

    # 2. Even if bypassed via model_copy(update=...), doctor, executor, and direct
    # adapters fail closed without writing outputs.
    copied_gpqa = gpqa_plan.model_copy(update={"max_completion_tokens": 4096})
    doc = run_plan_doctor(copied_gpqa)
    assert doc.ok is False
    cap_check = next(c for c in doc.checks if c.name == "max_completion_tokens")
    assert cap_check.status == "fail"

    out_path = tmp_path / "gpqa.jsonl"
    with pytest.raises(BenchEvalError, match="does not consume or bind max_completion_tokens"):
        execute_control_plane_run(plan=copied_gpqa, output_path=out_path)
    assert not out_path.exists()

    with pytest.raises(BenchEvalError, match="does not consume or bind max_completion_tokens"):
        run_gpqa_slice(plan=copied_gpqa, artifacts_dir=tmp_path / "art", repo_root=tmp_path)

    bfcl_plan = plan_control_plane(
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
    ).model_copy(update={"max_completion_tokens": 4096})
    with pytest.raises(BenchEvalError, match="does not consume or bind max_completion_tokens"):
        run_bfcl_instance(
            plan=bfcl_plan,
            instance_id="simple_python",
            artifacts_dir=tmp_path / "art-bfcl",
            repo_root=tmp_path,
        )

    tb_plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    ).model_copy(update={"max_completion_tokens": 4096})
    with pytest.raises(BenchEvalError, match="does not consume or bind max_completion_tokens"):
        run_terminal_bench_instance(
            plan=tb_plan,
            instance_id="fix-git",
            artifacts_dir=tmp_path / "art-tb",
            repo_root=tmp_path,
        )
