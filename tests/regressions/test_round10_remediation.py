"""QA Round 10 remediation regressions (R10-01 through R10-10).

Covers single-resolution Console start, subprocess spawn/cleanup signal
shielding, collision-free pilot preflight receipts, replay-invariant conflicted
operational summaries, warm planner slice-index coherence, runtime-backed model
comparison actor-binding drift, BFCL off-family dataset identity gating, AP1
errata reconciliation, single-run variant arm identity, and lifecycle
contextmanager return annotations.
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

import bencheval.application.operations as ops_module
import bencheval.bfcl_variants as bfcl_variants
import bencheval.lifecycle as lifecycle
from bencheval.application.dto import PlanRequestDTO
from bencheval.application.operations import OperatorOperations
from bencheval.benchmark_plan import plan_control_plane
from bencheval.cli import main as cli_main
from bencheval.config_cache import clear_config_loader_caches
from bencheval.control_plane_executor import execute_control_plane_run
from bencheval.cybermetric_adapter import ChatResponse
from bencheval.cybermetric_variants import (
    run_cybermetric_variant_eval,
    summarize_cybermetric_variants,
)
from bencheval.evidence import EvidenceRecord, read_evidence_jsonl
from bencheval.exceptions import AdapterFailureError, BenchEvalError, EvidenceValidationError
from bencheval.model_compare import compare_model_evidence
from bencheval.terminal_bench_harbor import HarborCliResult
from bencheval.ui.pages import _format_operational_summary
from tests.specs.test_bfcl_variants_contracts import _fake_bfcl_package
from tests.specs.test_cybermetric_variants_contracts import _sample_dataset

_REPO_ROOT = Path(__file__).resolve().parents[2]
_HAS_BFCL = importlib.util.find_spec("bfcl_eval") is not None


# --- R10-01: Console start resolves once and dispatches the confirmed plan ---


def test_r10_01_console_start_resolves_once_and_executes_confirmed_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shutil.copytree(_REPO_ROOT / "config", tmp_path / "config")
    monkeypatch.setenv("BENCHEVAL_HOME", str(tmp_path))
    clear_config_loader_caches()
    try:
        operator = OperatorOperations()
        slice_file = tmp_path / "config" / "slices" / "terminal-bench-tier1-one.yaml"
        initial = slice_file.read_text(encoding="utf-8")
        edited = initial.replace("    - fix-git", "    - overfull-hbox")
        assert edited != initial

        req1 = PlanRequestDTO(
            benchmark_id="terminal-bench",
            slice_id="tier1-one",
            model_id="kimi-k2.7-code",
            runtime_id="codex-cli",
            output_path=str(tmp_path / "first.jsonl"),
            artifacts_dir=str(tmp_path / "first"),
        )
        approved1 = operator.plan(req1)

        dispatched: list[tuple[list[str], bool]] = []
        real_exec = ops_module.execute_control_plane_run

        def innocuous_runner(command, *, cwd, timeout_sec):
            del cwd, timeout_sec
            assert "--jobs-dir" in command
            raise AdapterFailureError(
                "offline boundary reached",
                failure_label="runtime_launch_failure",
            )

        def capture_exec(**kw):
            plan = kw["plan"]
            dispatched.append(
                (
                    [inst.instance_id for inst in plan.instances],
                    ops_module._plan_fingerprint(plan, current_req) == current_fp,
                )
            )
            return real_exec(harbor_process_runner=innocuous_runner, **kw)

        current_req = req1
        current_fp = approved1.fingerprint
        with patch.object(ops_module, "execute_control_plane_run", side_effect=capture_exec):
            # Pre-start edit must be refused.
            slice_file.write_text(edited, encoding="utf-8")
            with pytest.raises(BenchEvalError, match="run plan changed"):
                operator.start(req1, expected_fingerprint=approved1.fingerprint)
            assert dispatched == []

            # Restore and approve a second request, then mutate slice mid-start
            # during output-path symlink validation.
            slice_file.write_text(initial, encoding="utf-8")
            clear_config_loader_caches()
            req2 = req1.model_copy(
                update={
                    "output_path": str(tmp_path / "second.jsonl"),
                    "artifacts_dir": str(tmp_path / "second"),
                }
            )
            approved2 = operator.plan(req2)
            current_req = req2
            current_fp = approved2.fingerprint

            real_symlink = ops_module._symlink_component
            mutated = False

            def mutating_symlink(path: Path) -> Path | None:
                nonlocal mutated
                if not mutated:
                    mutated = True
                    slice_file.write_text(edited, encoding="utf-8")
                return real_symlink(path)

            with patch.object(ops_module, "_symlink_component", side_effect=mutating_symlink):
                operator.start(req2, expected_fingerprint=approved2.fingerprint)

        assert mutated is True
        assert dispatched == [(["fix-git"], True)]
        frozen = tmp_path / "second" / "run-plan.json"
        assert frozen.is_file()
        persisted = [row["instance_id"] for row in json.loads(frozen.read_text())["instances"]]
        assert persisted == ["fix-git"]
    finally:
        clear_config_loader_caches()


# --- R10-02: Spawn-window cancellation and timeout-cleanup SIGINT shielding ---


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_r10_02_spawn_window_cancel_and_timeout_cleanup_sigint_leave_no_survivor(
    tmp_path: Path,
) -> None:
    spawn_script = tmp_path / "probe_spawn_window.py"
    spawn_script.write_text(
        textwrap.dedent(
            """\
            import contextlib
            import inspect
            import json
            import os
            import signal
            import sys
            import time
            from pathlib import Path

            import bencheval.lifecycle as lifecycle
            from bencheval.application import operations
            from bencheval.application.dto import PlanRequestDTO
            from bencheval.terminal_bench_harbor import _default_process_runner
            from bencheval.ui.session import RunSessionController

            ROOT = Path(sys.argv[1])
            PHASE = sys.argv[2]
            real_execute = operations.execute_control_plane_run

            lines, first = inspect.getsourcelines(lifecycle.run_bounded_subprocess_group)
            needle = (
                '_notify_subprocess_group("start"'
                if PHASE == "before_notify"
                else "stdout_b, stderr_b = proc.communicate("
            )
            target = first + next(i for i, line in enumerate(lines) if needle in line)

            def trace(frame, event, arg):
                if (
                    event == "line"
                    and frame.f_code is lifecycle.run_bounded_subprocess_group.__code__
                    and frame.f_lineno == target
                ):
                    proc = frame.f_locals["proc"]
                    (ROOT / "barrier.json").write_text(json.dumps({"pid": proc.pid}))
                    while not (ROOT / "release").exists():
                        time.sleep(0.01)
                return trace

            def with_benign_harbor(**kw):
                child = (
                    "import os, sys, time; from pathlib import Path; d = Path(sys.argv[1]); "
                    "(d / 'child.pid').write_text(str(os.getpid())); time.sleep(2.5); "
                    "(d / 'late-write').write_text('survived')"
                )

                def fake_cmd(command, *, cwd, timeout_sec):
                    assert "--jobs-dir" in command
                    sys.settrace(trace)
                    try:
                        return _default_process_runner(
                            [sys.executable, "-B", "-c", child, str(ROOT)],
                            cwd=cwd,
                            timeout_sec=timeout_sec,
                        )
                    finally:
                        sys.settrace(None)

                return real_execute(harbor_process_runner=fake_cmd, **kw)

            operations.execute_control_plane_run = with_benign_harbor

            if __name__ == "__main__":
                ROOT.mkdir(parents=True, exist_ok=True)
                ctrl = RunSessionController()
                req = PlanRequestDTO(
                    benchmark_id="terminal-bench",
                    slice_id="tier1-one",
                    runtime_id="codex-cli",
                    model_id="kimi-k2.7-code",
                    output_path=str(ROOT / "evidence.jsonl"),
                    artifacts_dir=str(ROOT / "raw"),
                )
                fp = operations.OperatorOperations().plan(req).fingerprint
                pgid = None
                try:
                    ctrl.start(req, fingerprint=fp)
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        if (ROOT / "barrier.json").exists() and (ROOT / "child.pid").exists():
                            try:
                                pgid = int((ROOT / "child.pid").read_text())
                            except ValueError:
                                pass
                            if pgid is not None:
                                break
                        if ctrl.snapshot().state != "running":
                            raise RuntimeError(repr(ctrl.snapshot()))
                        time.sleep(0.01)
                    assert pgid is not None, "child did not reach barrier"
                    view = ctrl.cancel()
                    alive = False
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(pgid, 0)
                        alive = True
                    wait_end = time.monotonic() + 3.0
                    while (
                        alive
                        and not (ROOT / "late-write").exists()
                        and time.monotonic() < wait_end
                    ):
                        time.sleep(0.02)
                    print(
                        json.dumps(
                            {
                                "phase": PHASE,
                                "state": view.state,
                                "alive": alive,
                                "late_write": (ROOT / "late-write").exists(),
                            }
                        ),
                        flush=True,
                    )
                finally:
                    (ROOT / "release").touch()
                    ctrl.cancel()
                    if pgid is not None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(pgid, signal.SIGKILL)
            """
        ),
        encoding="utf-8",
    )

    env = {
        **os.environ,
        "BENCHEVAL_HOME": str(_REPO_ROOT),
        "PYTHONPATH": str(_REPO_ROOT / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for phase in ("before_notify", "after_notify"):
        proc = subprocess.run(
            [sys.executable, "-B", str(spawn_script), str(tmp_path / phase), phase],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        obs = json.loads(proc.stdout.strip().splitlines()[-1])
        assert obs["state"] == "cancelled", obs
        assert obs["alive"] is False, obs
        assert obs["late_write"] is False, obs

    cleanup_script = tmp_path / "probe_cleanup_interrupt.py"
    cleanup_script.write_text(
        textwrap.dedent(
            """\
            import contextlib
            import inspect
            import json
            import os
            import signal
            import sys
            import time
            from pathlib import Path

            import bencheval.lifecycle as lifecycle
            from bencheval.terminal_bench_harbor import _default_process_runner

            root = Path(sys.argv[1])
            root.mkdir(parents=True, exist_ok=True)
            child = (
                "import os, signal, sys, time; from pathlib import Path; "
                "signal.signal(signal.SIGTERM, signal.SIG_IGN); d = Path(sys.argv[1]); "
                "(d / 'child.pid').write_text(str(os.getpid())); time.sleep(2.2); "
                "(d / 'late-write').write_text('survived')"
            )
            lines, first = inspect.getsourcelines(lifecycle._terminate_process_group)
            target = first + next(
                i for i, line in enumerate(lines) if "deadline = time.monotonic() + max(" in line
            )
            hits = []

            def trace(frame, event, arg):
                if (
                    event == "line"
                    and frame.f_code is lifecycle._terminate_process_group.__code__
                    and frame.f_lineno == target
                    and not hits
                ):
                    hits.append(target)
                    os.kill(os.getpid(), signal.SIGINT)
                return trace

            caught_interrupt = False
            try:
                sys.settrace(trace)
                try:
                    _default_process_runner(
                        [sys.executable, "-B", "-c", child, str(root)],
                        cwd=root,
                        timeout_sec=0.4,
                    )
                except KeyboardInterrupt:
                    caught_interrupt = True
                finally:
                    sys.settrace(None)
                assert hits and (root / "child.pid").exists()
                child_pid = int((root / "child.pid").read_text())
                alive = False
                with contextlib.suppress(ProcessLookupError):
                    os.kill(child_pid, 0)
                    alive = True
                deadline = time.monotonic() + 2.6
                while alive and not (root / "late-write").exists() and time.monotonic() < deadline:
                    time.sleep(0.03)
                print(
                    json.dumps(
                        {
                            "caught_interrupt": caught_interrupt,
                            "alive": alive,
                            "late_write": (root / "late-write").exists(),
                        }
                    ),
                    flush=True,
                )
            finally:
                if (root / "child.pid").exists():
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(int((root / "child.pid").read_text()), signal.SIGKILL)
            """
        ),
        encoding="utf-8",
    )
    proc_cleanup = subprocess.run(
        [sys.executable, "-B", str(cleanup_script), str(tmp_path / "cleanup")],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc_cleanup.returncode == 0, proc_cleanup.stdout + proc_cleanup.stderr
    obs_cleanup = json.loads(proc_cleanup.stdout.strip().splitlines()[-1])
    assert obs_cleanup["caught_interrupt"] is True, obs_cleanup
    assert obs_cleanup["alive"] is False, obs_cleanup
    assert obs_cleanup["late_write"] is False, obs_cleanup


# --- R10-03: Colliding pilot attempts preserve earlier preflight receipts ----


def test_r10_03_pilot_preflight_collision_preserves_prior_receipts(tmp_path: Path) -> None:
    for rel in (
        "scripts/write_preflight.py",
        "scripts/run-live-pilot-matrix.sh",
        "config/models.yaml",
    ):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_REPO_ROOT / rel, dest)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    date_shim = bin_dir / "date"
    date_shim.write_text("#!/bin/bash\nset -eu\necho 20261218T230000Z\n", encoding="utf-8")
    date_shim.chmod(0o700)

    uv_shim = bin_dir / "uv"
    uv_shim.write_text(
        "#!/bin/bash\n"
        "set -eu\n"
        'case "$*" in\n'
        '  "run --no-sync bencheval doctor "*) exit 1 ;;\n'
        "  *write_preflight.py*)\n"
        '    if [[ "$FAIL" == 1 ]]; then exit 1; fi\n'
        '    exec "$PYBIN" -B "${@:4}" ;;\n'
        "  *) exit 99 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    uv_shim.chmod(0o700)

    base_env = {
        "PYBIN": sys.executable,
        "PYTHONPATH": str(_REPO_ROOT / "src"),
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "BENCHEVAL_HOME": str(tmp_path),
        "BENCHEVAL_ALLOW_PREFLIGHT_ONLY": "1",
        "HOME": str(tmp_path),
    }

    r1 = subprocess.run(
        ["bash", "scripts/run-live-pilot-matrix.sh"],
        cwd=tmp_path,
        env={**base_env, "FAIL": "0"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r1.returncode == 0, r1.stdout + r1.stderr
    preflight_dir = tmp_path / "results" / "preflight"
    first_receipts = {p.name: p.read_bytes() for p in preflight_dir.glob("*.json")}
    assert len(first_receipts) == 2
    assert all(json.loads(raw)["ok"] is False for raw in first_receipts.values())

    r2 = subprocess.run(
        ["bash", "scripts/run-live-pilot-matrix.sh"],
        cwd=tmp_path,
        env={**base_env, "FAIL": "1"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r2.returncode != 0, r2.stdout + r2.stderr
    after_fail = {p.name: p.read_bytes() for p in preflight_dir.glob("*.json")}
    assert after_fail == first_receipts

    r3 = subprocess.run(
        ["bash", "scripts/run-live-pilot-matrix.sh"],
        cwd=tmp_path,
        env={**base_env, "FAIL": "0"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r3.returncode == 0, r3.stdout + r3.stderr
    after_third = {p.name: p.read_bytes() for p in preflight_dir.glob("*.json")}
    assert len(after_third) == 4
    for name, payload in first_receipts.items():
        assert after_third[name] == payload


# --- R10-04: Conflicting operational summaries stay replay-invariant ---------


def test_r10_04_conflicting_evidence_operational_summary_is_replay_invariant(
    tmp_path: Path,
) -> None:
    def _row(task: str, passed: bool, *, latency: float, cost: float) -> EvidenceRecord:
        return EvidenceRecord(
            run_id="replay-conflict",
            task_id=task,
            instance_id=task,
            model_id="kimi-k2.7-code",
            execution_profile="E2",
            backend="harbor",
            primary_pass=passed,
            partial_score=float(passed),
            latency_sec=latency,
            cost_usd=cost,
            benchmark_id="terminal-bench",
            benchmark_version="terminal-bench@2.1",
            slice_id="smoke-5",
            adapter_id="terminal-bench-harbor",
            harness_kind="harbor",
            harness_version="harbor@0.17.1",
            runtime_id="codex-cli",
            runtime_version="0.148.0",
            provider_id="bytellm",
            provider_config_hash="sha256:provider",
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
        )

    conflict = [
        _row("fix-git", True, latency=10.0, cost=0.1),
        _row("fix-git", False, latency=10.0, cost=0.1),
    ]
    healthy = _row("overfull-hbox", True, latency=20.0, cost=0.2)
    operator = OperatorOperations()

    summaries = {}
    rendered = {}
    for label, records in (
        ("original", [*conflict, healthy]),
        ("replay_healthy", [*conflict, healthy, healthy]),
        ("replay_both", [*conflict, conflict[0], healthy, healthy]),
    ):
        run_dir = tmp_path / label
        run_dir.mkdir()
        ev = run_dir / "evidence.jsonl"
        ev.write_text("".join(r.model_dump_json() + "\n" for r in records), encoding="utf-8")
        manifest = run_dir / "runs.jsonl"
        operator.register(
            run_id="replay-conflict",
            model_id="kimi-k2.7-code",
            status="completed",
            benchmark_id="terminal-bench",
            slice_id="smoke-5",
            runtime_id="codex-cli",
            evidence_path=ev,
            manifest_path=manifest,
        )
        detail = operator.run_detail("replay-conflict", manifest)
        assert detail.qualification is not None and detail.qualification.ok is False
        assert detail.evidence_total == len(records)
        assert detail.operational_summary is not None
        op = detail.operational_summary
        assert op.pass_count is None
        assert op.eligible_count is None
        assert op.total_latency_sec is None
        assert op.estimated_cost_usd is None
        assert op.estimated_cost_basis == "conflict_suppressed"
        assert op.phase_timings_sec == {}
        assert op.total_tokens == 0
        line = _format_operational_summary(op)
        assert "conflicting duplicate attempts" in line
        assert "provider_reported" not in line
        summaries[label] = op
        rendered[label] = line

    assert summaries["replay_healthy"] == summaries["original"]
    assert summaries["replay_both"] == summaries["original"]
    assert rendered["replay_healthy"] == rendered["original"]
    assert rendered["replay_both"] == rendered["original"]


# --- R10-05: Warm planner slice-index stays coherent across in-place renames -


def test_r10_05_warm_planner_rejects_stale_renamed_slice_and_resolves_new_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shutil.copytree(_REPO_ROOT / "config", tmp_path / "config")
    monkeypatch.setenv("BENCHEVAL_HOME", str(tmp_path))
    clear_config_loader_caches()
    try:
        slice_file = tmp_path / "config" / "slices" / "terminal-bench-tier1-one.yaml"
        initial = slice_file.read_text(encoding="utf-8")
        renamed = initial.replace("tier1-one", "replacement").replace("fix-git", "overfull-hbox")

        warm = plan_control_plane(
            benchmark_id="terminal-bench",
            slice_id="tier1-one",
            runtime_id="codex-cli",
            model_id="kimi-k2.7-code",
        )
        assert warm.slice_id == "tier1-one"

        # Case A: rename in place, query old name while warm.
        slice_file.write_text(renamed, encoding="utf-8")
        with pytest.raises(BenchEvalError, match="slice 'tier1-one' not found"):
            plan_control_plane(
                benchmark_id="terminal-bench",
                slice_id="tier1-one",
                runtime_id="codex-cli",
                model_id="kimi-k2.7-code",
            )
        assert (
            plan_control_plane(
                benchmark_id="terminal-bench",
                slice_id="replacement",
                runtime_id="codex-cli",
                model_id="kimi-k2.7-code",
            ).slice_id
            == "replacement"
        )

        # Case B: warm under original name, rename in place, query NEW name first while warm.
        slice_file.write_text(initial, encoding="utf-8")
        clear_config_loader_caches()
        assert (
            plan_control_plane(
                benchmark_id="terminal-bench",
                slice_id="tier1-one",
                runtime_id="codex-cli",
                model_id="kimi-k2.7-code",
            ).slice_id
            == "tier1-one"
        )
        slice_file.write_text(renamed, encoding="utf-8")
        new_warm = plan_control_plane(
            benchmark_id="terminal-bench",
            slice_id="replacement",
            runtime_id="codex-cli",
            model_id="kimi-k2.7-code",
        )
        assert new_warm.slice_id == "replacement"
        assert [i.instance_id for i in new_warm.instances] == ["overfull-hbox"]
    finally:
        clear_config_loader_caches()


# --- R10-06: Runtime-backed model comparison enforces actor_binding_sha256 ---


def test_r10_06_runtime_backed_model_comparison_rejects_actor_binding_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shutil.copytree(_REPO_ROOT / "config", tmp_path / "config")
    monkeypatch.setenv("BENCHEVAL_HOME", str(tmp_path))
    clear_config_loader_caches()
    try:
        slices = tmp_path / "config" / "slices"
        text = (slices / "terminal-bench-tier1-one.yaml").read_text(encoding="utf-8")
        (slices / "study.yaml").write_text(
            text.replace("tier1-one", "fixed-study").replace("adapter_smoke", "model_comparison"),
            encoding="utf-8",
        )
        runtime_cfg = tmp_path / "config" / "runtimes" / "codex-cli.yaml"
        profile = runtime_cfg.read_text(encoding="utf-8")

        def _run(
            label: str, model: str, multiplier: int, reward: float
        ) -> tuple[EvidenceRecord, Path]:
            runtime_cfg.write_text(
                profile.replace(
                    "setup_timeout_multiplier: 8", f"setup_timeout_multiplier: {multiplier}"
                ),
                encoding="utf-8",
            )
            clear_config_loader_caches()
            plan = plan_control_plane(
                benchmark_id="terminal-bench",
                slice_id="fixed-study",
                runtime_id="codex-cli",
                model_id=model,
            )

            def runner(command, *, cwd, timeout_sec):
                del cwd, timeout_sec
                jobs = Path(command[command.index("--jobs-dir") + 1]) / "job" / "fix-git__one"
                jobs.mkdir(parents=True)
                actor = plan.actor_binding_snapshot
                assert actor is not None
                (jobs / "result.json").write_text(
                    json.dumps(
                        {
                            "agent_info": {
                                "name": actor.harbor_agent,
                                "version": actor.agent_version_pin,
                            },
                            "verifier_result": {"rewards": {"reward": reward}},
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                return HarborCliResult(0, "", "", 1.0, tuple(command))

            evidence = tmp_path / f"{label}.jsonl"
            execute_control_plane_run(
                plan=plan,
                output_path=evidence,
                artifacts_dir=tmp_path / label,
                harbor_process_runner=runner,
                run_id=f"offline-{label}",
            )
            return read_evidence_jsonl(evidence)[0], evidence

        base_row, base_path = _run("baseline", "kimi-k2.7-code", 8, 1.0)
        eq_row, eq_path = _run("equal", "glm-4.7", 8, 0.0)
        drift_row, drift_path = _run("drift", "glm-4.7", 2, 0.0)

        assert base_row.runtime_config_hash == drift_row.runtime_config_hash
        assert (
            base_row.adapter_metadata["actor_binding_sha256"]
            != drift_row.adapter_metadata["actor_binding_sha256"]
        )

        # Control: 8 vs 8 stays valid in library and CLI.
        eq_report = compare_model_evidence([base_row], [eq_row])
        assert eq_report.validity.valid is True
        buf_eq = io.StringIO()
        with contextlib.redirect_stdout(buf_eq):
            rc_eq = cli_main(
                ["compare", str(base_path), str(eq_path), "--output", str(tmp_path / "eq.json")]
            )
        assert rc_eq == 0
        assert json.loads(buf_eq.getvalue())["comparison_valid"] is True

        # Drift: 8 vs 2 must fail validity in both library and CLI.
        drift_report = compare_model_evidence([base_row], [drift_row])
        assert drift_report.validity.valid is False
        assert any("actor_binding_sha256" in r for r in drift_report.validity.reasons)
        buf_drift = io.StringIO()
        with contextlib.redirect_stdout(buf_drift):
            rc_drift = cli_main(
                [
                    "compare",
                    str(base_path),
                    str(drift_path),
                    "--output",
                    str(tmp_path / "drift.json"),
                ]
            )
        assert rc_drift != 0 or json.loads(buf_drift.getvalue())["comparison_valid"] is False

        # Partial presence on runtime rows must also invalidate.
        partial_row = eq_row.model_copy(
            update={
                "adapter_metadata": {
                    k: v for k, v in eq_row.adapter_metadata.items() if k != "actor_binding_sha256"
                }
            }
        )
        partial_verdict = compare_model_evidence([base_row], [partial_row]).validity
        assert partial_verdict.valid is False
        assert any("actor_binding_sha256" in r for r in partial_verdict.reasons)

        # Model-only comparison remains valid without an actor binding.
        m_base = base_row.model_copy(
            update={
                "runtime_id": None,
                "runtime_version": None,
                "runtime_config_hash": None,
                "agent_id": None,
                "adapter_metadata": {},
            }
        )
        m_cur = eq_row.model_copy(
            update={
                "runtime_id": None,
                "runtime_version": None,
                "runtime_config_hash": None,
                "agent_id": None,
                "adapter_metadata": {},
            }
        )
        assert compare_model_evidence([m_base], [m_cur]).validity.valid is True
    finally:
        clear_config_loader_caches()


# --- R10-07: BFCL variants reject off-family categories before dispatch ------


def test_r10_07_bfcl_variants_reject_off_family_categories_before_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Always test via synthetic package so guard runs regardless of bfcl_eval availability.
    source, _ = _fake_bfcl_package(tmp_path / "synth")
    monkeypatch.setattr(bfcl_variants, "bfcl_registry_pin", lambda: source.registry_sha256)
    monkeypatch.setattr(
        bfcl_variants,
        "load_benchmark_catalog",
        lambda: type(
            "_Cat",
            (),
            {
                "by_id_or_alias": staticmethod(
                    lambda _k: type("_E", (), {"identity": source.identity})()
                )
            },
        )(),
    )
    calls: list[str] = []

    def fail_if_called(cmd, *, cwd, timeout_sec, env):
        del cwd, timeout_sec, env
        calls.append(cmd[1])
        raise AssertionError("batch_runner must not be invoked for off-family BFCL items")

    for kind, iid in (
        ("live", "multiple_0"),
        ("canonical", "live_multiple_0-0-0"),
        ("bfcl-tool-alias-v1", "live_multiple_0-0-0"),
    ):
        with pytest.raises(BenchEvalError):
            bfcl_variants.run_bfcl_variant_eval(
                variant_kind=kind,
                model_id="glm-4.7-fc",
                instance_ids=[iid],
                output_path=tmp_path / f"synth-{kind}-{iid}.jsonl",
                artifacts_dir=tmp_path / f"synth-{kind}-{iid}",
                repo_root=_REPO_ROOT,
                run_id=f"synth-{kind}",
                package_root=source.package_root,
                batch_runner=fail_if_called,
            )
    assert calls == []

    if not _HAS_BFCL:
        return

    monkeypatch.undo()
    pkg = bfcl_variants.default_bfcl_package_root()

    def _first_id(category: str) -> str:
        return json.loads((pkg / f"data/BFCL_v4_{category}.json").read_text().splitlines()[0])["id"]

    # Valid family controls still succeed.
    for kind, category in (("live", "live_multiple"), ("canonical", "multiple")):
        iid = _first_id(category)
        tag = f"real-{kind}-{category}"
        seen: list[str] = []

        def simulate(cmd, *, cwd, timeout_sec, env, _cat=category, _iid=iid, _seen=seen):
            del cwd, timeout_sec, env
            _seen.append(cmd[1])
            reg = cmd[cmd.index("--model") + 1].replace("/", "_")
            role = "result" if cmd[1] == "generate" else "score"
            sub = "live" if _cat.startswith("live_") else "non_live"
            target = (
                Path(cmd[cmd.index(f"--{role}-dir") + 1])
                / reg
                / sub
                / f"BFCL_v4_{_cat}_{role}.json"
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            content = (
                {"id": _iid, "result": [], "input_token_count": 10, "output_token_count": 3}
                if role == "result"
                else {"accuracy": 1.0, "correct_count": 1, "total_count": 1}
            )
            target.write_text(json.dumps(content) + "\n", encoding="utf-8")
            return 0, "offline", "", 0.01

        rows = bfcl_variants.run_bfcl_variant_eval(
            variant_kind=kind,
            model_id="glm-4.7-fc",
            instance_ids=[iid],
            output_path=tmp_path / f"{tag}.jsonl",
            artifacts_dir=tmp_path / tag,
            repo_root=_REPO_ROOT,
            run_id=tag,
            batch_runner=simulate,
        )
        assert len(rows) == 1 and seen == ["generate", "evaluate"]


# --- R10-08: AP1 errata counts reconcile with post-exclusion deltas ----------


def test_r10_08_errata_docs_reconcile_post_exclusion_strata_and_bfcl_denominators() -> None:
    text = (
        _REPO_ROOT / "docs" / "context" / "anti-pollution-evaluation-results-20261207.md"
    ).read_text(encoding="utf-8")
    expected_rows = [
        ("gemini-3-flash-preview", 130, -15.38, 1, 1, 0, 20),
        ("glm-4.7", 129, -13.18, 4, 2, 1, 20),
        ("openai_qwen3-next-80b-a3b-instruct", 128, -17.97, 2, 2, 0, 23),
    ]
    for model, shared_n, delta_pp, tp_up, tp_dn, ta_up, ta_dn in expected_rows:
        pattern = (
            rf"\|\s*`{re.escape(model)}`\s*\|\s*`{delta_pp:.2f} pp`\s*\(`{shared_n}`\)\s*\|"
            rf"[^|]+\|[^|]+\|\s*`{tp_up} / {tp_dn}`\s*\|\s*`{ta_up} / {ta_dn}`\s*\|"
        )
        assert re.search(pattern, text), f"missing reconciled row for {model}"
        recomputed = round(100.0 * ((tp_up + ta_up) - (tp_dn + ta_dn)) / shared_n, 2)
        assert recomputed == delta_pp

    assert "45/180" in text
    assert "44/178" in text
    assert "44/180" not in text


# --- R10-09: Variant summarizers reject disjoint multi-run / multi-seed arms -


def test_r10_09_variant_summarizers_reject_disjoint_multi_run_or_multi_seed_arms(
    tmp_path: Path,
) -> None:
    dataset = _sample_dataset()
    ids = [q.instance_id for q in dataset.questions[:8]]

    def reply(request, *, launch, timeout_sec):
        del request, launch, timeout_sec
        return ChatResponse(
            content="ANSWER: A",
            served_model="offline",
            usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            latency_sec=0.01,
            raw={},
        )

    def _run_cm(name: str, items: list[str], kind: str = "nota-v1", seed: str = "fixed"):
        return run_cybermetric_variant_eval(
            variant_kind=kind,
            dataset=dataset,
            instance_ids=items,
            attribution={},
            model_id="gemini-3-flash-preview",
            seed=seed,
            run_id=name,
            repo_root=tmp_path,
            output_path=tmp_path / f"{name}.jsonl",
            artifacts_dir=tmp_path / name,
            request_runner=reply,
        )

    canon_cm = _run_cm("cm-base", ids, "canonical")
    bulk_nota = _run_cm("cm-bulk", ids)
    s_single = summarize_cybermetric_variants(canonical_records=canon_cm, nota_records=bulk_nota)
    s_replay = summarize_cybermetric_variants(
        canonical_records=canon_cm,
        nota_records=(*bulk_nota, *bulk_nota),
    )
    assert s_single == s_replay
    assert s_single["nota_v1"]["true_present_n"] == 4  # type: ignore[index]
    assert s_single["nota_v1"]["true_absent_n"] == 4  # type: ignore[index]

    split_seeds = (
        *_run_cm("cm-partA", ids[:4], seed="first"),
        *_run_cm("cm-partB", ids[4:], seed="second"),
    )
    for ordered in (split_seeds, tuple(reversed(split_seeds))):
        with pytest.raises(EvidenceValidationError):
            summarize_cybermetric_variants(canonical_records=canon_cm, nota_records=ordered)

    singletons = tuple(r for i, iid in enumerate(ids) for r in _run_cm(f"cm-s{i}", [iid]))
    with pytest.raises(EvidenceValidationError):
        summarize_cybermetric_variants(canonical_records=canon_cm, nota_records=singletons)

    # BFCL summarizer: reject disjoint runs / seeds in both orders, keep replay & tool-order valid.
    def _bfcl_row(
        run_id: str,
        iid: str,
        *,
        kind: str,
        seed: str,
        effective_seed: str | None = None,
        campaign_seed: str | None = None,
    ) -> EvidenceRecord:
        meta: dict[str, str] = {
            "variant_kind": kind,
            "variant_seed": seed,
            "api_model": "glm-4.7-fc",
            "bfcl_registry_id": "glm-4.7-fc",
            "model_binding_sha256": "sha256:binding",
        }
        if effective_seed is not None:
            meta["effective_transformation_seed"] = effective_seed
        if campaign_seed is not None:
            meta["campaign_seed"] = campaign_seed
        return EvidenceRecord(
            run_id=run_id,
            task_id=iid,
            instance_id=iid,
            model_id="glm-4.7-fc",
            execution_profile="E3",
            backend="inspect",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=0.1,
            artifact_paths=[],
            verifier_log_path=None,
            adapter_metadata=meta,
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
            benchmark_id="bfcl-v4",
            benchmark_version=f"bfcl-v4@{kind}-{seed}",
            slice_id=f"bfcl-{kind}",
            adapter_id="bfcl",
            harness_kind="bfcl-native",
            harness_version="bfcl-eval@2026.3.23",
            provider_id="bytellm",
            interpretation_label="diagnostic",
            verifier_integrity_label="native",
            counts_toward_pass_at_k=True,
        )

    c_bfcl = [
        _bfcl_row("c-run", "multiple_0", kind="canonical", seed="campaign-x"),
        _bfcl_row("c-run", "multiple_1", kind="canonical", seed="campaign-x"),
    ]
    v_bfcl = [
        _bfcl_row(
            "v-run",
            "multiple_0",
            kind="bfcl-tool-alias-v1",
            seed="first",
            effective_seed="first",
            campaign_seed="campaign-x",
        ),
        _bfcl_row(
            "v-run",
            "multiple_1",
            kind="bfcl-tool-alias-v1",
            seed="first",
            effective_seed="first",
            campaign_seed="campaign-x",
        ),
    ]
    assert bfcl_variants.summarize_bfcl_variants(
        canonical_records=c_bfcl, variant_records=v_bfcl
    ) == bfcl_variants.summarize_bfcl_variants(
        canonical_records=c_bfcl, variant_records=[*v_bfcl, *v_bfcl]
    )

    # Disjoint two-seed runs must fail in both input orders.
    split_bfcl = [
        _bfcl_row(
            "partA", "multiple_0", kind="bfcl-tool-alias-v1", seed="first", effective_seed="first"
        ),
        _bfcl_row(
            "partB", "multiple_1", kind="bfcl-tool-alias-v1", seed="second", effective_seed="second"
        ),
    ]
    for ordered in (split_bfcl, list(reversed(split_bfcl))):
        with pytest.raises(EvidenceValidationError):
            bfcl_variants.summarize_bfcl_variants(canonical_records=c_bfcl, variant_records=ordered)

    # Disjoint same-seed runs with different run_ids must also fail.
    split_runs = [
        _bfcl_row(
            "partA", "multiple_0", kind="bfcl-tool-alias-v1", seed="first", effective_seed="first"
        ),
        _bfcl_row(
            "partB", "multiple_1", kind="bfcl-tool-alias-v1", seed="first", effective_seed="first"
        ),
    ]
    with pytest.raises(EvidenceValidationError):
        bfcl_variants.summarize_bfcl_variants(canonical_records=c_bfcl, variant_records=split_runs)

    # Cross-arm canonical vs bfcl-tool-order-v1 (effective vs campaign seed) stays valid.
    order_bfcl = [
        _bfcl_row(
            "order-run",
            "multiple_0",
            kind="bfcl-tool-order-v1",
            seed="bfcl-tool-order-v1",
            effective_seed="bfcl-tool-order-v1",
            campaign_seed="campaign-x",
        ),
        _bfcl_row(
            "order-run",
            "multiple_1",
            kind="bfcl-tool-order-v1",
            seed="bfcl-tool-order-v1",
            effective_seed="bfcl-tool-order-v1",
            campaign_seed="campaign-x",
        ),
    ]
    res_order = bfcl_variants.summarize_bfcl_variants(
        canonical_records=c_bfcl, variant_records=order_bfcl
    )
    assert res_order["shared_eligible"] == 2


# --- R10-10: lifecycle contextmanagers use Generator[None] annotation --------


def test_r10_10_observe_subprocess_groups_uses_generator_return_annotation() -> None:
    src = (_REPO_ROOT / "src" / "bencheval" / "lifecycle.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    cm_funcs: dict[str, str | None] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            has_cm = any(
                (isinstance(d, ast.Attribute) and d.attr == "contextmanager")
                or (isinstance(d, ast.Name) and d.id == "contextmanager")
                for d in node.decorator_list
            )
            if has_cm:
                cm_funcs[node.name] = (
                    ast.unparse(node.returns) if node.returns is not None else None
                )
    assert "observe_subprocess_groups" in cm_funcs
    for name, ret in cm_funcs.items():
        assert ret == "Generator[None]", f"{name} should return Generator[None], got {ret!r}"
    assert lifecycle.observe_subprocess_groups.__annotations__["return"] == "Generator[None]"
