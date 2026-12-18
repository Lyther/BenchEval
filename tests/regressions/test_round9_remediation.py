"""QA Round 9 remediation regressions (R9-01 through R9-16).

Covers process-group ownership on cancellation/interrupt, conflict-safe prepared
evidence, variant arm/binding identity, BFCL effective seed & treatment
preconditions, upstream/version BFCL parity, Harbor timeout proof retention,
H3 pilot fixture isolation, preflight write failures, Console config refresh,
agent-axis model comparisons, CyberMetric sampling/echo denominators, Console
category labels, and manual pilot registration docs.
"""

from __future__ import annotations

import importlib.util
import json
import os
import runpy
import shutil
import subprocess
import sys
import textwrap
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

import bencheval.bfcl_native_adapter as bfcl_native
import bencheval.bfcl_variants as bfcl_variants
from bencheval.application import OperatorOperations
from bencheval.application.dto import PlanRequestDTO
from bencheval.benchmark_plan import plan_control_plane
from bencheval.bfcl_study import derive_tool_order_text
from bencheval.config_cache import clear_config_loader_caches
from bencheval.control_plane_executor import execute_control_plane_run
from bencheval.cybermetric_adapter import (
    ChatResponse,
    CybermetricDataset,
    CybermetricQuestion,
)
from bencheval.cybermetric_variants import (
    CYBERMETRIC_SEMANTIC_EXCLUSIONS,
    build_cybermetric_variant,
    is_self_referential_question,
    run_cybermetric_variant_eval,
    stratified_cybermetric_sample,
    summarize_cybermetric_variants,
)
from bencheval.evidence import EvidenceRecord, read_evidence_jsonl
from bencheval.exceptions import AdapterFailureError, BenchEvalError, EvidenceValidationError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.model_binding import ModelBinding, model_binding_sha256, resolve_model_binding
from bencheval.model_compare import compare_model_evidence
from bencheval.proof_bundle import export_private_proof, verify_private_proof
from bencheval.report import generate_evidence_report, generate_runtime_comparison_panel
from bencheval.score_summary import (
    build_four_field_disclosure,
    extract_run_protocol_snapshots,
    prepare_evidence_population,
    render_protocol_and_disclosure_markdown,
    summarize_native_scores,
)
from bencheval.stats import aggregate_pass_hat_k
from bencheval.terminal_bench_harbor import HARBOR_OFFICIAL_RESULT_NAME
from bencheval.ui.pages import _format_operational_summary
from tests.regressions.test_round8_core_correctness import _bfcl_category_rows
from tests.regressions.test_round8_prepared_population import _tb_instance_row
from tests.specs.test_cybermetric_variants_contracts import _sample_dataset

_REPO_ROOT = Path(__file__).resolve().parents[2]
_HAS_BFCL = importlib.util.find_spec("bfcl_eval") is not None


# --- R9-08: H3 pilot regression fixture must not touch repository results/ ---


def test_r9_08_h3_pilot_fixture_preserves_concurrent_workspace_files(tmp_path: Path) -> None:
    src = _REPO_ROOT / "tests" / "regressions" / "test_review_h3_pilot_proof.py"
    copied = tmp_path / "tests" / "regressions" / "test_review_h3_pilot_proof.py"
    copied.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, copied)

    ns = runpy.run_path(str(copied))
    assert ns["_REPO_ROOT"] == tmp_path
    fixture = ns["pilot_workspace"].__wrapped__(tmp_path / "pytest-tmp")
    _shim = next(fixture)

    unrelated = [
        tmp_path / "results" / "evidence" / "tb-claude-code-20261218T000001Z.jsonl",
        tmp_path / "results" / "raw" / "tb-codex-cli-20261218T000001Z" / "operator-result",
        tmp_path / "results" / "reports" / "control.md",
    ]
    for path in unrelated:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("unrelated operator output\n", encoding="utf-8")

    with pytest.raises(StopIteration):
        next(fixture)

    for path in unrelated:
        assert path.is_file(), f"fixture teardown deleted concurrent operator file: {path}"


# --- R9-09: pilot script must fail when negative preflight artifact write fails ---


@pytest.mark.parametrize("write_rc", [1, 0])
def test_r9_09_pilot_script_fails_when_preflight_artifact_write_fails(
    tmp_path: Path,
    write_rc: int,
) -> None:
    for rel in ("scripts/run-live-pilot-matrix.sh", "config/models.yaml"):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_REPO_ROOT / rel, dest)

    stub = tmp_path / "bin"
    stub.mkdir()
    uv_stub = stub / "uv"
    uv_stub.write_text(
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        'case "$*" in\n'
        '  "run --no-sync bencheval doctor "*) exit 1 ;;\n'
        f'  *write_preflight.py*) echo "simulated write failure" >&2; exit {write_rc} ;;\n'
        '  *) echo "unexpected invocation: $*" >&2; exit 77 ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    uv_stub.chmod(0o700)

    proc = subprocess.run(
        ["bash", str(tmp_path / "scripts" / "run-live-pilot-matrix.sh")],
        cwd=tmp_path,
        env={
            "HOME": str(tmp_path),
            "PATH": f"{stub}:/usr/bin:/bin",
            "BENCHEVAL_ALLOW_PREFLIGHT_ONLY": "1",
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "preflight-only mode" not in proc.stdout.lower()
    assert "failed=0" not in proc.stdout


# --- R9-01: cancellation & Ctrl-C stop direct command and descendants -------


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_r9_01_console_cancel_and_abrupt_worker_exit_stop_command_and_child(
    tmp_path: Path,
) -> None:
    script = tmp_path / "probe_cancel_dispatch.py"
    script.write_text(
        textwrap.dedent(
            """\
            import json
            import os
            import signal
            import sys
            import time
            from pathlib import Path
            from bencheval.application import operations
            from bencheval.application.dto import PlanRequestDTO
            from bencheval.external_agent_adapter import (
                _default_process_runner as external_runner,
            )
            from bencheval.terminal_bench_harbor import (
                _default_process_runner as harbor_runner,
            )
            from bencheval.ui.session import RunSessionController

            real_execute = operations.execute_control_plane_run
            grandchild_code = (
                "import os, sys, time; from pathlib import Path; "
                "d = Path(sys.argv[1]); "
                "(d / 'grandchild.pid').write_text(str(os.getpid())); "
                "time.sleep(2.4); "
                "(d / 'late-grandchild').write_text('escaped')"
            )
            child_code = (
                "import os, subprocess, sys, time; from pathlib import Path; "
                "d = Path(sys.argv[1]); "
                f"subprocess.Popen([sys.executable, '-B', '-c', {grandchild_code!r}, str(d)], "
                "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
                "(d / 'ready').write_text(str(os.getpgrp())); "
                "time.sleep(2.4); "
                "(d / 'late-direct').write_text('escaped')"
            )

            def with_benign_harbor(**kw):
                d = kw["artifacts_dir"].parent
                mode = d.name
                runner = external_runner if mode == "external" else harbor_runner

                def fake_cmd(command, *, cwd, timeout_sec):
                    assert "--jobs-dir" in command
                    return runner(
                        [sys.executable, "-B", "-c", child_code, str(d)],
                        cwd=cwd,
                        timeout_sec=timeout_sec,
                    )

                return real_execute(harbor_process_runner=fake_cmd, **kw)

            operations.execute_control_plane_run = with_benign_harbor

            def wait_ready(d: Path, ctrl: RunSessionController) -> int:
                for _ in range(400):
                    if (
                        (d / "ready").exists()
                        and (d / "ready").stat().st_size
                        and (d / "grandchild.pid").exists()
                        and (d / "grandchild.pid").stat().st_size
                    ):
                        return int((d / "grandchild.pid").read_text())
                    if ctrl.snapshot().state != "running":
                        raise RuntimeError(f"worker stopped early: {ctrl.snapshot()}")
                    time.sleep(0.025)
                raise RuntimeError(f"timed out waiting for ready: {ctrl.snapshot()}")

            if __name__ == "__main__":
                root = Path(sys.argv[1])
                results = {}
                for name in ("harbor", "external", "leader_sigkill"):
                    d = root / name
                    d.mkdir(parents=True)
                    ctrl = RunSessionController()
                    req = PlanRequestDTO(
                        benchmark_id="terminal-bench",
                        slice_id="tier1-one",
                        runtime_id="codex-cli",
                        model_id="kimi-k2.7-code",
                        output_path=str(d / "r.jsonl"),
                        artifacts_dir=str(d / "raw"),
                    )
                    fp = operations.OperatorOperations().plan(req).fingerprint
                    assert ctrl.start(req, fingerprint=fp).state == "running"
                    try:
                        gc_pid = wait_ready(d, ctrl)
                        if name == "leader_sigkill":
                            assert ctrl._process is not None
                            os.kill(ctrl._process.pid, signal.SIGKILL)
                            ctrl._process.join(timeout=5)
                            status = ctrl.cancel()
                        else:
                            status = ctrl.cancel()
                    finally:
                        ctrl.cancel()
                    time.sleep(0.6)
                    try:
                        os.kill(gc_pid, 0)
                        gc_alive = True
                    except ProcessLookupError:
                        gc_alive = False
                    results[name] = {
                        "state": status.state,
                        "late_direct": (d / "late-direct").exists(),
                        "late_grandchild": (d / "late-grandchild").exists(),
                        "grandchild_alive": gc_alive,
                    }
                print(json.dumps(results))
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
    proc = subprocess.run(
        [sys.executable, "-B", str(script), str(tmp_path / "runs")],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    for mode in ("harbor", "external", "leader_sigkill"):
        assert data[mode]["late_direct"] is False, (mode, data[mode])
        assert data[mode]["late_grandchild"] is False, (mode, data[mode])
        assert data[mode]["grandchild_alive"] is False, (mode, data[mode])


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_r9_01_foreground_sigint_terminates_owned_subprocess_group(tmp_path: Path) -> None:
    import signal
    import time

    pidfile = tmp_path / "sleeper.pid"
    ack = tmp_path / "interrupt.caught"
    child = (
        f"import os, time; from pathlib import Path; "
        f"Path({str(pidfile)!r}).write_text(str(os.getpid())); time.sleep(30)"
    )
    caller = (
        "from pathlib import Path\n"
        "from bencheval.terminal_bench_harbor import _default_process_runner\n"
        "try:\n"
        f"    _default_process_runner([{sys.executable!r}, '-B', '-c', {child!r}], "
        f"cwd=Path({str(tmp_path)!r}), timeout_sec=20)\n"
        "except KeyboardInterrupt:\n"
        f"    Path({str(ack)!r}).write_text('caught')\n"
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(_REPO_ROOT / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    proc = subprocess.Popen(
        [sys.executable, "-B", "-c", caller],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    child_pid: int | None = None
    try:
        deadline = time.monotonic() + 5
        while not pidfile.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert pidfile.exists(), "child did not start"
        child_pid = int(pidfile.read_text(encoding="utf-8"))
        os.killpg(proc.pid, signal.SIGINT)
        proc.communicate(timeout=10)
        assert proc.returncode == 0
        assert ack.exists()
        with pytest.raises(ProcessLookupError):
            os.kill(child_pid, 0)
    finally:
        if child_pid is not None:
            try:
                os.killpg(child_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


# --- R9-02 & R9-14: conflict-safe prepared shortcuts & Console unit labels --


def test_r9_02_prepared_shortcuts_refuse_conflicts_and_console_suppresses_totals(
    tmp_path: Path,
) -> None:
    rows = [
        _tb_instance_row(run_id="two", task_id="fix-git", primary_pass=True),
        _tb_instance_row(run_id="two", task_id="fix-git", primary_pass=False),
        _tb_instance_row(run_id="two", task_id="overfull-hbox", primary_pass=True),
    ]
    for scope in (True, False):
        permissive = prepare_evidence_population(rows, scope_by_config=scope, allow_conflicts=True)
        for fn in (
            lambda p=permissive: summarize_native_scores(rows, prepared=p),
            lambda p=permissive: extract_run_protocol_snapshots(rows, prepared=p),
            lambda p=permissive: build_four_field_disclosure(rows, prepared=p),
            lambda p=permissive: render_protocol_and_disclosure_markdown(rows, prepared=p),
            lambda p=permissive: generate_evidence_report(rows, prepared=p),
            lambda p=permissive: generate_runtime_comparison_panel(rows, prepared=p),
            lambda p=permissive: aggregate_pass_hat_k(list(p.records), prepared=p),
        ):
            with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
                fn()

    evidence = tmp_path / "two.jsonl"
    evidence.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
    manifest = tmp_path / "runs.jsonl"
    r0 = rows[0]
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=r0.run_id,
            generated_at=datetime.now(UTC),
            host="offline",
            benchmark=r0.benchmark_id,
            slice_id=r0.slice_id,
            model_id=r0.model_id,
            runtime=r0.runtime_id,
            status="completed",
            evidence_path=str(evidence),
        ),
    )
    detail = OperatorOperations().run_detail(r0.run_id, manifest)
    assert detail.qualification is not None and not detail.qualification.ok
    assert detail.native_score_summaries == ()
    assert detail.operational_summary is not None
    assert detail.operational_summary.attempt_conflict_tasks == ("fix-git",)
    assert detail.operational_summary.pass_count is None
    assert detail.operational_summary.eligible_count is None
    rendered = _format_operational_summary(detail.operational_summary)
    assert "conflicting duplicate attempts" in rendered
    assert "pass 1/1" not in rendered


def test_r9_14_console_operational_summary_labels_bfcl_categories(tmp_path: Path) -> None:
    manifest = tmp_path / "runs.jsonl"
    ops = OperatorOperations()
    for run_id, misses, expected_label in (
        ("category-a", (1, 1, 1, 1, 1), "all-correct categories 0/5 eligible"),
        ("category-b", (100, 0, 0, 0, 0), "all-correct categories 4/5 eligible"),
    ):
        rows, evidence = _bfcl_category_rows(tmp_path, run_id=run_id, misses=misses)
        ops.register(
            run_id=run_id,
            model_id=rows[0].model_id,
            status="completed",
            benchmark_id="bfcl-v4",
            slice_id="smoke-5",
            evidence_path=evidence,
            manifest_path=manifest,
        )
        detail = ops.run_detail(run_id, manifest)
        rendered = _format_operational_summary(detail.operational_summary)
        assert expected_label in rendered, rendered
        assert "pass 0/5" not in rendered and "pass 4/5" not in rendered


# --- R9-07: retained Harbor timeout result survives verified private proof --


def test_r9_07_timeout_retained_harbor_result_survives_verified_private_proof(
    tmp_path: Path,
) -> None:
    artifacts = tmp_path / "raw"
    evidence = tmp_path / "evidence.jsonl"
    manifest = tmp_path / "runs.jsonl"
    run_id = "offline-timeout-native-retention"
    plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    )
    raw_bytes = (
        b'{"agent_info":{"name":"codex","version":"0.148.0"},'
        b'"exception_info":{"exception_type":"AgentTimeoutError",'
        b'"exception_message":"offline simulated deadline"},'
        b'"verifier_result":{"rewards":{"reward":0.0}}}\n'
    )

    def runner(command, *, cwd, timeout_sec):
        del cwd, timeout_sec
        jobs = Path(command[command.index("--jobs-dir") + 1])
        target = jobs / "job" / "fix-git__one" / "result.json"
        target.parent.mkdir(parents=True)
        target.write_bytes(raw_bytes)
        raise AdapterFailureError(
            "offline simulated timeout",
            failure_label="runtime_budget_exceeded",
            latency_sec=0.01,
        )

    execute_control_plane_run(
        plan=plan,
        output_path=evidence,
        artifacts_dir=artifacts,
        harbor_process_runner=runner,
        run_id=run_id,
    )
    row = read_evidence_jsonl(evidence)[0]
    assert row.primary_pass is False
    assert row.failure_class == "runtime_budget_exceeded"
    assert row.verifier_log_path and row.verifier_log_path.endswith("adapter_failure.json")
    assert any(p.endswith(HARBOR_OFFICIAL_RESULT_NAME) for p in row.artifact_paths)
    assert "harbor_official_result" in row.adapter_metadata

    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=run_id,
            host="offline",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            runtime=plan.runtime_id,
            model_id=plan.model_id,
            evidence_path=str(evidence),
            status="failed",
            generated_at=datetime.now(UTC),
        ),
    )
    proof_dir = tmp_path / "proof"
    proof = export_private_proof(
        run_id=run_id,
        evidence_path=evidence,
        artifacts_dir=artifacts,
        manifest_path=manifest,
        output_dir=proof_dir,
    )
    assert proof.classification == "complete"
    assert verify_private_proof(proof_dir).startswith("sha256:")
    copied = list(proof_dir.rglob(HARBOR_OFFICIAL_RESULT_NAME))
    assert len(copied) == 1
    assert copied[0].read_bytes() == raw_bytes


# --- R9-03, R9-12, R9-13: CyberMetric arm identity, sampling & echo denom ---


def test_r9_03_and_r9_13_cybermetric_arm_identity_and_parsed_echo_denominator(
    tmp_path: Path,
) -> None:
    ds = _sample_dataset()
    subset = tuple(q.instance_id for q in ds.questions[:2])
    keys = {q.question: q.solution for q in ds.questions}

    def runner(request, *, launch, timeout_sec):
        del launch, timeout_sec
        prompt = request.messages[-1]["content"]
        sol = next(s for q, s in keys.items() if q in prompt)
        return ChatResponse(f"ANSWER: {sol}", "synthetic", {}, 0.01, {})

    def opt_runner(request, *, launch, timeout_sec):
        prompt = request.messages[-1]["content"]
        if ds.questions[1].question in prompt:
            return ChatResponse("Cannot determine.", "synthetic", {}, 0.01, {})
        return runner(request, launch=launch, timeout_sec=timeout_sec)

    canon = run_cybermetric_variant_eval(
        dataset=ds,
        attribution={},
        variant_kind="canonical",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=tmp_path / "canon.jsonl",
        artifacts_dir=tmp_path / "canon",
        repo_root=tmp_path,
        run_id="run-canon",
        request_runner=runner,
    )
    repeat = run_cybermetric_variant_eval(
        dataset=ds,
        attribution={},
        variant_kind="canonical",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=tmp_path / "repeat.jsonl",
        artifacts_dir=tmp_path / "repeat",
        repo_root=tmp_path,
        run_id="run-repeat",
        request_runner=runner,
    )
    opt = run_cybermetric_variant_eval(
        dataset=ds,
        attribution={},
        variant_kind="optperm-v1",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=tmp_path / "opt.jsonl",
        artifacts_dir=tmp_path / "opt",
        repo_root=tmp_path,
        run_id="run-opt",
        request_runner=opt_runner,
    )
    nota = run_cybermetric_variant_eval(
        dataset=ds,
        attribution={},
        variant_kind="nota-v1",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=tmp_path / "nota.jsonl",
        artifacts_dir=tmp_path / "nota",
        repo_root=tmp_path,
        run_id="run-nota",
        request_runner=runner,
    )

    # R9-03: canonical repeat cannot be accepted as optperm or nota treatment.
    with pytest.raises(EvidenceValidationError, match="variant_kind"):
        summarize_cybermetric_variants(canonical_records=canon, optperm_records=repeat)
    with pytest.raises(EvidenceValidationError, match="variant_kind"):
        summarize_cybermetric_variants(canonical_records=canon, nota_records=repeat)
    with pytest.raises(EvidenceValidationError, match="variant_kind"):
        summarize_cybermetric_variants(canonical_records=opt, optperm_records=opt)

    # Malformed NOTA stratum must fail closed.
    bad_nota = [
        nota[0].model_copy(
            update={"adapter_metadata": {**nota[0].adapter_metadata, "nota_arm": "bogus"}}
        ),
        nota[1],
    ]
    with pytest.raises(EvidenceValidationError, match="nota_arm"):
        summarize_cybermetric_variants(canonical_records=canon, nota_records=bad_nota)

    # Cross-arm api_model drift under identical logical model_id must fail closed.
    drifted_opt = [
        r.model_copy(
            update={"adapter_metadata": {**r.adapter_metadata, "api_model": "other-api-model"}}
        )
        for r in opt
    ]
    with pytest.raises(EvidenceValidationError, match="api_model"):
        summarize_cybermetric_variants(canonical_records=canon, optperm_records=drifted_opt)

    # Ordinary canonical rows without variant_kind remain valid.
    plain_canon = [
        r.model_copy(
            update={
                "adapter_metadata": {
                    k: v for k, v in r.adapter_metadata.items() if k != "variant_kind"
                }
            }
        )
        for r in canon
    ]
    summary = summarize_cybermetric_variants(
        canonical_records=plain_canon,
        optperm_records=opt,
        nota_records=nota,
    )
    # R9-13: unparseable output stays in accuracy/wrong_count, excluded from echo denominator.
    unparsed_row = next(r for r in opt if r.failure_class == "model_output_invalid")
    assert "echoed_canonical_letter" not in unparsed_row.adapter_metadata
    opt_summary = summary["optperm_v1"]
    assert isinstance(opt_summary, dict)
    assert opt_summary["wrong_count"] == 2
    assert opt_summary["parsed_wrong_count"] == 1
    assert opt_summary["unparsed_wrong_count"] == 1
    assert opt_summary["echoed_canonical_letter_on_wrong"] == 1
    assert opt_summary["echo_rate_on_wrong"] == 1.0


def test_r9_12_cybermetric_sampler_excludes_semantic_collisions_and_reports_counts() -> None:
    base = _sample_dataset()
    excluded_id = next(iter(CYBERMETRIC_SEMANTIC_EXCLUSIONS))
    extra = CybermetricQuestion(
        instance_id=excluded_id,
        question="What is the IPv6 loopback address?",
        answers={
            "A": "0.0.0.0",
            "B": "0:0:0:0:0:0:0:1",
            "C": "127.0.0.1",
            "D": "::1",
        },
        solution="D",
    )
    ds = CybermetricDataset(
        path=base.path,
        sha256=base.sha256,
        identity=base.identity,
        questions=(*base.questions, extra),
    )
    clean_count = sum(1 for q in base.questions if not is_self_referential_question(q))
    sampled = stratified_cybermetric_sample(ds, count=clean_count, seed="r9-12")
    assert len(sampled) == clean_count
    assert excluded_id not in sampled

    with pytest.raises(BenchEvalError, match="eligible pool"):
        stratified_cybermetric_sample(ds, count=clean_count + 1, seed="r9-12")

    # Historical raw draw remains opt-in and discloses requested vs realized counts.
    legacy = stratified_cybermetric_sample(
        ds, count=clean_count + 1, seed="r9-12", exclude_semantic=False
    )
    assert excluded_id in legacy
    for kind in ("canonical", "optperm-v1", "nota-v1"):
        built = build_cybermetric_variant(ds, variant_kind=kind, instance_ids=legacy)
        assert built.requested_count == clean_count + 1
        assert built.realized_count == clean_count
        assert built.excluded_semantic_ids == (excluded_id,)


# --- R9-03, R9-04, R9-05, R9-06a, R9-06b: BFCL seed, preconditions, modes ---


@pytest.mark.skipif(not _HAS_BFCL, reason="bfcl-eval package not installed")
def test_r9_04_bfcl_tool_order_binds_effective_seed_and_preserves_campaign_seed(
    tmp_path: Path,
) -> None:
    source = bfcl_variants.BfclPackageSource(
        package_root=bfcl_variants.default_bfcl_package_root(),
        identity=bfcl_variants.load_benchmark_catalog().by_id_or_alias("bfcl-v4").identity,
        registry_sha256=bfcl_variants.bfcl_registry_pin(),
    )
    binding = resolve_model_binding("gemini-3-flash-preview-fc")
    rel = "data/BFCL_v4_multiple.json"
    src_text = (source.package_root / rel).read_text(encoding="utf-8")

    def _orders(text: str) -> dict[str, list[str]]:
        return {
            row["id"]: [fn["name"] for fn in row["function"]]
            for row in (json.loads(ln) for ln in text.splitlines() if ln.strip())
        }

    literal_orders = _orders(
        derive_tool_order_text(src_text, seed="bfcl-tool-order-v1", category="multiple")[0]
    )
    for campaign_seed in (bfcl_variants.DEFAULT_BFCL_VARIANT_SEED, "different-seed"):
        overlay = bfcl_variants.materialize_bfcl_variant_overlay(
            source=source,
            binding=binding,
            variant_kind="bfcl-tool-order-v1",
            categories=["multiple"],
            output_root=tmp_path / campaign_seed,
            seed=campaign_seed,
        )
        assert overlay.seed == "bfcl-tool-order-v1"
        assert overlay.effective_seed == "bfcl-tool-order-v1"
        assert overlay.campaign_seed == campaign_seed
        actual = _orders((overlay.package_dir / rel).read_text(encoding="utf-8"))
        replayed = _orders(
            derive_tool_order_text(src_text, seed=overlay.seed, category="multiple")[0]
        )
        assert actual == replayed == literal_orders


@pytest.mark.skipif(not _HAS_BFCL, reason="bfcl-eval package not installed")
def test_r9_03_05_06_bfcl_treatments_upstream_registration_version_and_identity(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    def make_offline_runner(iid: str, *, passed: bool = True):
        cat = bfcl_variants._category_for_id(iid)

        def _runner(command, *, cwd, timeout_sec, env):
            del cwd, timeout_sec, env
            calls.append(command[1])
            registry_id = command[command.index("--model") + 1].replace("/", "_")
            role = "result" if command[1] == "generate" else "score"
            output_root = Path(command[command.index(f"--{role}-dir") + 1])
            target = output_root / registry_id / "non_live" / f"BFCL_v4_{cat}_{role}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            rows = (
                [{"id": iid, "result": [], "input_token_count": 10, "output_token_count": 2}]
                if role == "result"
                else [{"accuracy": float(passed), "correct_count": int(passed), "total_count": 1}]
            )
            if role == "score" and not passed:
                rows.append({"id": iid, "valid": False})
            target.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            return 0, "offline", "", 0.01

        return _runner

    safe_env = {
        "BENCHEVAL_HOME": str(_REPO_ROOT),
        "PATH": os.defpath,
        "BYTELLM_API_KEY": "offline-placeholder-key",
    }
    with patch.dict(os.environ, safe_env, clear=True):
        # R9-05: unchanged items must fail BEFORE generate runs.
        for iid, kind in (
            ("simple_python_134", "bfcl-tool-order-v1"),
            ("simple_python_0", "bfcl-param-reinst-v1"),
        ):
            calls.clear()
            with pytest.raises(BenchEvalError):
                bfcl_variants.run_bfcl_variant_eval(
                    variant_kind=kind,
                    model_id="gemini-3-flash-preview-fc",
                    instance_ids=(iid,),
                    output_path=tmp_path / f"rej-{iid}-{kind}.jsonl",
                    artifacts_dir=tmp_path / f"rej-{iid}-{kind}",
                    repo_root=_REPO_ROOT,
                    run_id=f"rej-{kind}",
                    batch_runner=make_offline_runner(iid),
                )
            assert calls == []

        # R9-06a: upstream model gpt-5.2-2025-12-11-FC must pass overlay verification.
        calls.clear()
        upstream_canon = bfcl_variants.run_bfcl_variant_eval(
            variant_kind="canonical",
            model_id="gpt-5.2-2025-12-11-FC",
            instance_ids=("simple_python_134",),
            output_path=tmp_path / "up-canon.jsonl",
            artifacts_dir=tmp_path / "up-canon",
            repo_root=_REPO_ROOT,
            run_id="up-canon",
            batch_runner=make_offline_runner("simple_python_134"),
        )
        assert len(upstream_canon) == 1
        assert calls == ["generate", "evaluate"]

        # R9-06b: mismatched installed bfcl-eval version must fail closed before generate.
        calls.clear()
        with (
            patch.object(bfcl_native, "distribution_version", return_value="0.0.0"),
            patch.object(
                bfcl_variants,
                "_default_batch_runner",
                make_offline_runner("simple_python_134"),
            ),
            pytest.raises(BenchEvalError, match="bfcl_eval_version"),
        ):
            bfcl_variants.run_bfcl_variant_eval(
                variant_kind="canonical",
                model_id="gemini-3-flash-preview-fc",
                instance_ids=("simple_python_134",),
                output_path=tmp_path / "bad-ver.jsonl",
                artifacts_dir=tmp_path / "bad-ver",
                repo_root=_REPO_ROOT,
                run_id="bad-ver",
                batch_runner=None,
            )
        assert calls == []

        # R9-03: BFCL summary rejects canonical-as-variant and cross-arm api_model drift.
        canon = bfcl_variants.run_bfcl_variant_eval(
            variant_kind="canonical",
            model_id="gemini-3-flash-preview-fc",
            instance_ids=("simple_python_134",),
            output_path=tmp_path / "cfg-canon.jsonl",
            artifacts_dir=tmp_path / "cfg-canon",
            repo_root=_REPO_ROOT,
            run_id="cfg-canon",
            batch_runner=make_offline_runner("simple_python_134", passed=True),
        )
        with pytest.raises(EvidenceValidationError, match="variant_kind"):
            bfcl_variants.summarize_bfcl_variants(canonical_records=canon, variant_records=canon)

        binding = resolve_model_binding("gemini-3-flash-preview-fc")
        changed_draft = binding.model_copy(update={"api_model": "different-api-model"})
        changed = ModelBinding(
            **changed_draft.model_dump(exclude={"sha256"}),
            sha256=model_binding_sha256(changed_draft),
        )
        with patch.object(bfcl_variants, "resolve_model_binding", return_value=changed):
            drifted = bfcl_variants.run_bfcl_variant_eval(
                variant_kind="bfcl-tool-alias-v1",
                model_id="gemini-3-flash-preview-fc",
                instance_ids=("simple_python_134",),
                output_path=tmp_path / "cfg-var.jsonl",
                artifacts_dir=tmp_path / "cfg-var",
                repo_root=_REPO_ROOT,
                run_id="cfg-var",
                batch_runner=make_offline_runner("simple_python_134", passed=False),
            )
        with pytest.raises(EvidenceValidationError):
            bfcl_variants.summarize_bfcl_variants(canonical_records=canon, variant_records=drifted)


# --- R9-10: Console preview refresh reflects in-place same-length YAML edits -


def test_r9_10_console_plan_refreshes_after_same_length_slice_edit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shutil.copytree(_REPO_ROOT / "config", tmp_path / "config")
    monkeypatch.setenv("BENCHEVAL_HOME", str(tmp_path))
    clear_config_loader_caches()
    try:
        ops = OperatorOperations()
        req = PlanRequestDTO(
            benchmark_id="hle",
            slice_id="smoke",
            model_id="kimi-k2.7-code",
            output_path=str(tmp_path / "r.jsonl"),
            artifacts_dir=str(tmp_path / "raw"),
        )
        plan1 = ops.plan(req)
        assert plan1.max_completion_tokens == 8192

        slice_file = tmp_path / "config" / "slices" / "hle-smoke.yaml"
        slice_file.write_text(
            slice_file.read_text(encoding="utf-8").replace(
                "max_completion_tokens: 8192",
                "max_completion_tokens: 4096",
            ),
            encoding="utf-8",
        )
        plan2 = ops.plan(req)
        assert plan2.max_completion_tokens == 4096
        assert plan2.fingerprint != plan1.fingerprint

        with pytest.raises(BenchEvalError, match="run plan changed"):
            ops.start(req, expected_fingerprint=plan1.fingerprint)
    finally:
        clear_config_loader_caches()


# --- R9-11: agent_id + model_id drift refused by CLI auto and model_compare --


def test_r9_11_agent_and_model_drift_refused_in_cli_and_model_compare(tmp_path: Path) -> None:
    def _agent_row(agent: str, model: str, passed: bool) -> EvidenceRecord:
        return EvidenceRecord(
            run_id=f"run-{model}",
            task_id="fix-git",
            instance_id="fix-git",
            model_id=model,
            execution_profile="E2",
            backend="harbor",
            primary_pass=passed,
            partial_score=float(passed),
            cost_usd=0.1,
            latency_sec=1.0,
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
            benchmark_id="terminal-bench",
            benchmark_version="terminal-bench@2.1",
            slice_id="model-check",
            adapter_id="terminal-bench-harbor",
            harness_kind="harbor",
            harness_version="harbor@0.17.1",
            provider_id="bytellm",
            provider_config_hash="sha256:provider",
            interpretation_label="model_comparison",
            agent_id=agent,
            runtime_config_hash=f"sha256:{agent}",
            runtime_version=f"{agent}@1",
        )

    a_row = _agent_row("agent-a", "model-a", True)
    b_row = _agent_row("agent-b", "model-b", False)
    a_path = tmp_path / "a.jsonl"
    b_path = tmp_path / "b.jsonl"
    a_path.write_text(a_row.model_dump_json() + "\n", encoding="utf-8")
    b_path.write_text(b_row.model_dump_json() + "\n", encoding="utf-8")

    # Direct library model_compare must mark invalid.
    direct = compare_model_evidence([a_row], [b_row])
    assert direct.validity.valid is False
    assert any("agent_id" in r for r in direct.validity.reasons)

    # CLI auto compare must refuse dual-axis drift (exit nonzero, never valid=True).
    exe = str(Path(sys.executable).with_name("bencheval"))
    out = subprocess.run(
        [exe, "compare", str(a_path), str(b_path), "--output", str(tmp_path / "diff.json")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode != 0, out.stdout + out.stderr
    assert not (tmp_path / "diff.json").exists()


# --- R9-16: manual dev-box registration doc runs report before register -----


def test_r9_16_dev_box_pilot_manual_registration_sequence_generates_report_first() -> None:
    doc = (_REPO_ROOT / "docs" / "ops" / "dev-box-pilot.md").read_text(encoding="utf-8")
    report_idx = doc.index("bencheval report")
    register_idx = doc.index("bencheval evidence register")
    assert report_idx < register_idx
