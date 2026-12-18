"""QA Round 8 core correctness regressions (R8-01, 02, 07, 08, 09, 10, 11)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from pydantic import ValidationError

from bencheval.agent_registry import load_agent_catalog
from bencheval.application.operations import OperatorOperations
from bencheval.benchmark_plan import plan_control_plane
from bencheval.benchmark_registry import load_benchmark_catalog
from bencheval.control_plane_executor import execute_control_plane_run
from bencheval.domain import RunPlan
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, read_evidence_jsonl
from bencheval.exceptions import AdapterFailureError, BenchEvalError, ComparisonError
from bencheval.external_agent_adapter import _default_process_runner as external_default_runner
from bencheval.hle_adapter import HleCliResult, run_hle_slice
from bencheval.live_proof import qualify_passed_registration_evidence
from bencheval.model_registry import (
    ModelRegistry,
    clear_model_registry_cache,
    load_model_registry,
)
from bencheval.provider_registry import load_provider_catalog
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.run_bundle import export_run_bundle
from bencheval.runtime_registry import load_runtime_catalog
from bencheval.score_summary import summarize_native_scores
from bencheval.stats import aggregate_pass_hat_k
from bencheval.terminal_bench_harbor import (
    HarborCliResult,
)
from bencheval.terminal_bench_harbor import (
    _default_process_runner as harbor_default_runner,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]


# --- R8-11: duplicate catalog IDs fail closed -------------------------------


def test_r8_11_model_registry_rejects_duplicate_ids_regardless_of_order(
    tmp_path: Path,
) -> None:
    entries = [
        {
            "id": "qa-ambiguous-model",
            "family": "openai",
            "display_name": f"Candidate {tag}",
            "provider_route": "bytellm",
            "api_model": f"actual-api-model-{tag}",
        }
        for tag in ("a", "b")
    ]
    for ordered in (entries, list(reversed(entries))):
        with pytest.raises(ValidationError, match="duplicate model id"):
            ModelRegistry.model_validate({"schema_version": 1, "models": ordered})

        models_path = tmp_path / f"models-{ordered[0]['api_model'][-1]}.yaml"
        models_path.write_text(
            yaml.safe_dump({"schema_version": 1, "models": ordered}),
            encoding="utf-8",
        )
        clear_model_registry_cache()
        with pytest.raises(BenchEvalError, match="duplicate model id"):
            load_model_registry(models_path)


def test_r8_11_cli_dry_run_rejects_duplicate_model_ids_in_bencheval_home(
    tmp_path: Path,
) -> None:
    shutil.copytree(_REPO_ROOT / "config", tmp_path / "config")
    choices = [
        {
            "id": "qa-ambiguous-model",
            "family": "openai",
            "display_name": f"Candidate {tag}",
            "provider_route": "bytellm",
            "api_model": f"actual-api-model-{tag}",
        }
        for tag in ("a", "b")
    ]
    for ordered in (choices, list(reversed(choices))):
        (tmp_path / "config" / "models.yaml").write_text(
            yaml.safe_dump({"schema_version": 1, "models": ordered}),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                str(Path(sys.executable).parent / "bencheval"),
                "run",
                "cybermetric-500",
                "--model",
                "qa-ambiguous-model",
                "--dry-run",
            ],
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "BENCHEVAL_HOME": str(tmp_path)},
            text=True,
            capture_output=True,
            check=False,
        )
        assert proc.returncode != 0, proc.stdout
        assert "duplicate model id" in proc.stderr


def test_r8_11_sibling_catalogs_enforce_unique_ids(tmp_path: Path) -> None:
    # Benchmarks
    bench_raw = yaml.safe_load((_REPO_ROOT / "config" / "benchmarks.yaml").read_text("utf-8"))
    bench_dup = {
        **bench_raw,
        "benchmarks": [bench_raw["benchmarks"][0], bench_raw["benchmarks"][0]],
    }
    bench_path = tmp_path / "benchmarks.yaml"
    bench_path.write_text(yaml.safe_dump(bench_dup), encoding="utf-8")
    with pytest.raises(BenchEvalError, match="duplicate benchmark id"):
        load_benchmark_catalog(bench_path)

    # Providers
    prov_dir = tmp_path / "providers"
    prov_dir.mkdir()
    src_prov = next((_REPO_ROOT / "config" / "providers").glob("*.yaml"))
    shutil.copyfile(src_prov, prov_dir / "a.yaml")
    shutil.copyfile(src_prov, prov_dir / "b.yaml")
    with pytest.raises(BenchEvalError, match="duplicate provider id"):
        load_provider_catalog(prov_dir)

    # Runtimes
    rt_dir = tmp_path / "runtimes"
    rt_dir.mkdir()
    src_rt = next((_REPO_ROOT / "config" / "runtimes").glob("*.yaml"))
    shutil.copyfile(src_rt, rt_dir / "a.yaml")
    shutil.copyfile(src_rt, rt_dir / "b.yaml")
    with pytest.raises(BenchEvalError, match="duplicate runtime id"):
        load_runtime_catalog(rt_dir)

    # Agents
    ag_dir = tmp_path / "agents"
    ag_dir.mkdir()
    src_ag = next((_REPO_ROOT / "config" / "agents").glob("*.yaml"))
    shutil.copyfile(src_ag, ag_dir / "a.yaml")
    shutil.copyfile(src_ag, ag_dir / "b.yaml")
    with pytest.raises(BenchEvalError, match="duplicate agent id"):
        load_agent_catalog(ag_dir)


# --- R8-02: CLI report/compare must never overwrite input evidence ----------


def _runtime_row(runtime_name: str) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=f"run-{runtime_name}",
        task_id="fix-git",
        instance_id="fix-git",
        model_id="runtime-default",
        execution_profile="E1",
        backend="harbor",
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1",
        slice_id="smoke-5",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@1",
        runtime_id=runtime_name,
        runtime_version=f"{runtime_name}@1",
        runtime_kind="cli_agent",
        runtime_config_hash=f"sha256:{runtime_name}",
        provider_id="bytellm",
        provider_config_hash="sha256:bytellm-test",
        interpretation_label="runtime_comparison",
        primary_pass=True,
        partial_score=1.0,
        failure_labels=[],
        cost_usd=0.1,
        latency_sec=10.0,
        created_at=datetime(2026, 12, 18, tzinfo=UTC),
        artifact_paths=[],
        verifier_log_path=None,
    )


def test_r8_02_cli_report_and_compare_reject_input_aliasing_and_allow_refresh(
    tmp_path: Path,
) -> None:
    exe = str(Path(sys.executable).parent / "bencheval")
    left = tmp_path / "left.jsonl"
    right = tmp_path / "right.jsonl"
    left.write_text(_runtime_row("claude-code").model_dump_json() + "\n", encoding="utf-8")
    right.write_text(_runtime_row("codex-cli").model_dump_json() + "\n", encoding="utf-8")
    left_bytes = left.read_bytes()
    right_bytes = right.read_bytes()

    hardlink_left = tmp_path / "hardlink-left.jsonl"
    os.link(left, hardlink_left)
    symlink_left = tmp_path / "symlink-left.jsonl"
    symlink_left.symlink_to(left)

    # Distinct new path succeeds and refreshing an existing unrelated output succeeds.
    report_out = tmp_path / "report.md"
    for _ in range(2):
        ok = subprocess.run(
            [exe, "report", str(left), "--output", str(report_out)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert ok.returncode == 0, ok.stderr
        assert report_out.read_text(encoding="utf-8").startswith("# BenchEval Evidence Report")

    compare_out = tmp_path / "compare.md"
    for mode in ("auto", "product"):
        for _ in range(2):
            ok = subprocess.run(
                [
                    exe,
                    "compare",
                    str(left),
                    str(right),
                    "--mode",
                    mode,
                    "--output",
                    str(compare_out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            assert ok.returncode == 0, ok.stderr
            assert compare_out.is_file()

    # Overwriting input directly, via hardlink, or via symlink is refused without modifying input.
    for bad_target in (left, hardlink_left, symlink_left):
        res_rep = subprocess.run(
            [exe, "report", str(left), "--output", str(bad_target)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_rep.returncode == 1, res_rep.stdout
        assert left.read_bytes() == left_bytes

        for mode in ("auto", "product"):
            res_cmp = subprocess.run(
                [
                    exe,
                    "compare",
                    str(left),
                    str(right),
                    "--mode",
                    mode,
                    "--output",
                    str(bad_target),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            assert res_cmp.returncode == 1, res_cmp.stdout
            assert left.read_bytes() == left_bytes
            assert right.read_bytes() == right_bytes

    # Compare also rejects aliasing current input.
    res_cur = subprocess.run(
        [exe, "compare", str(left), str(right), "--output", str(right)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_cur.returncode == 1, res_cur.stdout
    assert right.read_bytes() == right_bytes


# --- R8-01: BFCL category aggregates excluded from binary comparison/pass^k -


def _bfcl_category_rows(
    tmp_path: Path,
    *,
    run_id: str,
    misses: tuple[int, int, int, int, int],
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
    for (cat, total), miss in zip(categories, misses, strict=True):
        correct = total - miss
        acc = correct / total
        score_file = tmp_path / run_id / cat / f"BFCL_v4_{cat}_score.json"
        score_file.parent.mkdir(parents=True, exist_ok=True)
        score_file.write_text('{"accuracy": 1.0}\n', encoding="utf-8")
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
            primary_pass=(miss == 0),
            partial_score=acc,
            normalized_score=acc,
            native_score={
                "accuracy": acc,
                "correct_count": correct,
                "total_count": total,
                "generation_count": total,
                "generation_error_count": 0,
            },
            cost_usd=0.0,
            latency_sec=5.0,
            failure_labels=[] if miss == 0 else ["model_wrong_solution"],
            failure_class=None if miss == 0 else "model_wrong_solution",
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


def test_r8_01_bfcl_category_aggregates_rejected_in_compare_pass_hat_k_and_generic_rate(
    tmp_path: Path,
) -> None:
    rows_a, path_a = _bfcl_category_rows(tmp_path, run_id="bfcl-a", misses=(1, 1, 1, 1, 1))
    rows_b, path_b = _bfcl_category_rows(tmp_path, run_id="bfcl-b", misses=(100, 0, 0, 0, 0))

    assert summarize_native_scores(rows_a)[0].native_correct == 1235
    assert summarize_native_scores(rows_b)[0].native_correct == 1140

    # Category aggregates must never produce per-instance pass^k.
    assert aggregate_pass_hat_k(rows_a) == {}
    assert aggregate_pass_hat_k(rows_b) == {}

    # Reports must display native category counts without a misleading binary pass rate.
    report_a = generate_evidence_report_with_runtime_panel(rows_a)
    report_b = generate_evidence_report_with_runtime_panel(rows_b)
    assert "1235/1240 cases (99.60%)" in report_a
    assert "1140/1240 cases (91.94%)" in report_b
    assert "- Pass rate:" not in report_a
    assert "- Pass rate:" not in report_b
    assert "- All-correct categories: 0/5 eligible" in report_a
    assert "- All-correct categories: 4/5 eligible" in report_b

    # CLI compare (auto & product) and Console compare refuse category-level aggregates.
    exe = str(Path(sys.executable).parent / "bencheval")
    for mode in ("auto", "product"):
        out = tmp_path / f"cmp-{mode}.json"
        res = subprocess.run(
            [
                exe,
                "compare",
                str(path_a),
                str(path_b),
                "--mode",
                mode,
                "--format",
                "json",
                "--output",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 1, res.stdout
        assert "category-level aggregate evidence" in res.stderr
        assert not out.exists()

    with pytest.raises(ComparisonError, match="category-level aggregate evidence"):
        OperatorOperations().compare(
            path_a,
            path_b,
            tmp_path / "console-cmp.json",
            output_format="json",
            mode="product",
        )

    # Registration for bfcl-v4/smoke-5 still accepts all 5 planned categories and
    # rejects duplicates.
    err_ok = qualify_passed_registration_evidence(
        evidence_path=path_a,
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        run_id="bfcl-a",
        model_id="gpt-5.2-2025-12-11-FC",
        runtime_id=None,
        repo_root=tmp_path,
        artifacts_dir=tmp_path,
    )
    assert err_ok is None

    dup_path = tmp_path / "bfcl-a-dup.jsonl"
    dup_path.write_text(
        path_a.read_text(encoding="utf-8") + rows_a[0].model_dump_json() + "\n",
        encoding="utf-8",
    )
    err_dup = qualify_passed_registration_evidence(
        evidence_path=dup_path,
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        run_id="bfcl-a",
        model_id="gpt-5.2-2025-12-11-FC",
        runtime_id=None,
        repo_root=tmp_path,
        artifacts_dir=tmp_path,
    )
    assert err_dup is not None

    # Exact-case BFCL slice (exposure-plumbing-5) retains pass^k behavior.
    plan_exact = plan_control_plane(
        benchmark_id="bfcl-v4",
        slice_id="exposure-plumbing-5",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11-FC",
        provider_id="bytellm",
    )
    exact_rows = [
        rows_a[0].model_copy(
            update={
                "task_id": inst.instance_id,
                "instance_id": inst.instance_id,
                "slice_id": "exposure-plumbing-5",
                "primary_pass": True,
                "partial_score": 1.0,
                "adapter_metadata": {"adapter_id": "bfcl"},
            }
        )
        for inst in plan_exact.instances
    ]
    assert aggregate_pass_hat_k(exact_rows) == {1: (1.0, 5)}


# --- R8-07: HLE prediction filename uses effective API model ----------------


@pytest.mark.parametrize(
    ("model_id", "expected_api_basename"),
    [
        ("gemini-3-flash-preview-fc", "gemini-3-flash-preview"),
        ("ollama-qwen3.5-397b-fc", "qwen3.5:397b"),
    ],
)
def test_r8_07_hle_resolves_default_predictions_from_effective_api_model(
    tmp_path: Path,
    model_id: str,
    expected_api_basename: str,
) -> None:
    hle_home = tmp_path / "hle-home" / "hle_eval"
    hle_home.mkdir(parents=True)
    for name in ("run_model_predictions.py", "run_judge_results.py"):
        (hle_home / name).write_text("# offline hle alias stub\n", encoding="utf-8")

    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id=model_id,
    )
    phases: list[str] = []

    def runner(command, *, cwd, timeout_sec, env):
        del timeout_sec, env
        assert cwd is not None
        if "run_model_predictions.py" in command[1]:
            phases.append("predict")
            api_model = command[command.index("--model") + 1]
            assert os.path.basename(api_model) == expected_api_basename
            (cwd / f"hle_{os.path.basename(api_model)}.json").write_text("{}", encoding="utf-8")
        else:
            phases.append("judge")
            pred = Path(command[command.index("--predictions") + 1])
            assert pred.is_file()
            (cwd / f"judged_{pred.name}.json").write_text(
                json.dumps(
                    {
                        "q1": {"judge_response": {"correct": "yes"}},
                        "q2": {"judge_response": {"correct": "yes"}},
                    }
                ),
                encoding="utf-8",
            )
        return HleCliResult(0, "", "", 0.01, tuple(command))

    with patch.dict(os.environ, {"BENCHEVAL_HLE_HOME": str(hle_home.parent)}):
        outcomes = run_hle_slice(
            plan=plan,
            artifacts_dir=tmp_path / f"art-{model_id}",
            repo_root=tmp_path,
            process_runner=runner,
            run_id=f"run-{model_id}",
        )
    assert phases == ["predict", "judge"]
    assert len(outcomes) == 1
    assert outcomes[0].primary_pass is True


# --- R8-08: Whole-slice failures write per-slot failure logs ----------------


@pytest.mark.parametrize(
    ("benchmark_id", "slice_id", "runner_kwarg"),
    [
        ("gpqa-diamond", "smoke", "gpqa_process_runner"),
        ("hle", "smoke", "hle_process_runner"),
    ],
)
def test_r8_08_whole_slice_failure_records_per_slot_failure_artifact(
    tmp_path: Path,
    benchmark_id: str,
    slice_id: str,
    runner_kwarg: str,
) -> None:
    plan = plan_control_plane(
        benchmark_id=benchmark_id,
        slice_id=slice_id,
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )

    def fail(*args, **kwargs):
        del args, kwargs
        raise AdapterFailureError(
            "forced slice failure",
            failure_label="harness_failure",
            latency_sec=0.25,
            cost_usd=0.05,
        )

    out_path = tmp_path / f"{benchmark_id}.jsonl"
    kwargs: dict[str, object] = {runner_kwarg: fail}
    if benchmark_id == "hle":
        hle_home = tmp_path / "hle-home" / "hle_eval"
        hle_home.mkdir(parents=True, exist_ok=True)
        for name in ("run_model_predictions.py", "run_judge_results.py"):
            (hle_home / name).write_text("# stub\n", encoding="utf-8")
        with patch.dict(os.environ, {"BENCHEVAL_HLE_HOME": str(hle_home.parent)}):
            execute_control_plane_run(
                plan=plan,
                output_path=out_path,
                artifacts_dir=tmp_path / f"art-{benchmark_id}",
                run_id=f"fail-{benchmark_id}",
                **kwargs,  # type: ignore[arg-type]
            )
    else:
        execute_control_plane_run(
            plan=plan,
            output_path=out_path,
            artifacts_dir=tmp_path / f"art-{benchmark_id}",
            run_id=f"fail-{benchmark_id}",
            **kwargs,  # type: ignore[arg-type]
        )

    rows = read_evidence_jsonl(out_path)
    assert len(rows) == len(plan.instances) >= 2
    seen_paths: set[str] = set()
    for idx, row in enumerate(rows):
        assert row.verifier_log_path is not None
        seen_paths.add(row.verifier_log_path)
        payload = json.loads(Path(row.verifier_log_path).read_text(encoding="utf-8"))
        assert payload["instance_id"] == row.instance_id
        if idx == 0:
            assert row.latency_sec == pytest.approx(0.25)
            if benchmark_id == "gpqa-diamond":
                assert row.cost_usd == pytest.approx(0.05)
        else:
            assert row.latency_sec == 0.0
            assert row.cost_usd == 0.0
    assert len(seen_paths) == len(rows)


# --- R8-09: private legacy export-run fails closed on unreadable references -


def test_r8_09_private_export_rejects_unreadable_referenced_artifact_and_allows_unreferenced(
    tmp_path: Path,
) -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("chmod(0) remains readable under root")

    raw = tmp_path / "raw"
    referenced = raw / "task" / "result.json"
    referenced.parent.mkdir(parents=True)
    referenced.write_text('{"resolved": true}\n', encoding="utf-8")
    unreferenced = raw / "task" / "extra.tmp"
    unreferenced.write_text("optional\n", encoding="utf-8")

    evidence = tmp_path / "evidence.jsonl"
    row = EvidenceRecord(
        run_id="r8-09-probe",
        task_id="task",
        model_id="offline-model",
        execution_profile="E0",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=1.0,
        artifact_paths=["task/result.json"],
        verifier_log_path="task/result.json",
        created_at=datetime(2026, 12, 18, tzinfo=UTC),
    )
    evidence.write_text(row.model_dump_json() + "\n", encoding="utf-8")

    # Unreadable referenced artifact must fail closed with no archive published.
    bundle_bad = tmp_path / "bundle-bad"
    referenced.chmod(0)
    try:
        with pytest.raises(BenchEvalError, match=r"read|copy|artifact|referenced"):
            export_run_bundle(
                evidence_path=evidence,
                output_dir=bundle_bad,
                raw_dir=raw,
                redaction="private",
            )
        assert not (tmp_path / "bundle-bad.tar.gz").exists()
        assert not bundle_bad.exists() or not any(bundle_bad.iterdir())
    finally:
        referenced.chmod(0o600)

    # Unreadable unreferenced file stays skipped in raw_skipped.txt while export succeeds.
    bundle_ok = tmp_path / "bundle-ok"
    unreferenced.chmod(0)
    try:
        archive = export_run_bundle(
            evidence_path=evidence,
            output_dir=bundle_ok,
            raw_dir=raw,
            redaction="private",
        )
        assert archive.is_file()
        assert (bundle_ok / "raw" / "task" / "result.json").is_file()
        assert "task/extra.tmp" in (bundle_ok / "raw_skipped.txt").read_text(encoding="utf-8")
    finally:
        unreferenced.chmod(0o600)


# --- R8-10A: bounded process-group timeout terminates descendants -----------


@pytest.mark.parametrize(
    ("runner", "ignore_sigterm"),
    [
        (harbor_default_runner, False),
        (external_default_runner, False),
        (harbor_default_runner, True),
    ],
)
def test_r8_10a_process_group_timeout_terminates_descendants(
    tmp_path: Path,
    runner,
    ignore_sigterm: bool,
) -> None:
    marker = tmp_path / "after-timeout"
    pidfile = tmp_path / "child.pid"
    sig_setup = (
        "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); " if ignore_sigterm else ""
    )
    child = (
        f"{sig_setup}import time; from pathlib import Path; "
        f"time.sleep(2.8); Path({str(marker)!r}).write_text('escaped')"
    )
    parent = (
        "import subprocess, sys, time; from pathlib import Path; "
        f"p = subprocess.Popen([sys.executable, '-B', '-c', {child!r}], "
        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        f"Path({str(pidfile)!r}).write_text(str(p.pid)); "
        "time.sleep(30)"
    )
    with pytest.raises(AdapterFailureError) as exc_info:
        runner([sys.executable, "-B", "-c", parent], cwd=tmp_path, timeout_sec=0.5)
    assert exc_info.value.failure_label == "runtime_budget_exceeded"
    child_pid = int(pidfile.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(child_pid, 0)
    time.sleep(0.3)
    assert not marker.exists()


# --- R8-10B: tighter total wall budget clamps per-instance timeout ----------


def test_r8_10b_total_wall_clock_deadline_clamps_subsequent_instance_timeout(
    tmp_path: Path,
) -> None:
    base = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="smoke-5",
        runtime_id="claude-code",
        model_id="kimi-k2.7-code",
    )
    payload = base.model_dump(mode="json")
    payload.update(
        instances=payload["instances"][:2],
        max_wall_clock_sec=2,
        max_wall_clock_sec_per_instance=2,
    )
    plan = RunPlan.model_validate(payload)
    seen: list[int | float] = []

    def harness(command, *, cwd, timeout_sec):
        del cwd
        seen.append(timeout_sec)
        if len(seen) == 1:
            time.sleep(1.2)
            jobs = Path(command[command.index("--jobs-dir") + 1])
            jobs.mkdir(parents=True)
            actor = plan.actor_binding_snapshot
            assert actor is not None
            (jobs / "result.json").write_text(
                json.dumps(
                    {
                        "resolved": True,
                        "agent_info": {
                            "name": actor.harbor_agent,
                            "version": actor.agent_version_pin,
                        },
                    }
                ),
                encoding="utf-8",
            )
            return HarborCliResult(0, "", "", 1.2, tuple(command))
        raise AdapterFailureError(
            f"timed out after {timeout_sec}s",
            failure_label="runtime_budget_exceeded",
            latency_sec=float(timeout_sec),
        )

    summary = execute_control_plane_run(
        plan=plan,
        output_path=tmp_path / "evidence.jsonl",
        artifacts_dir=tmp_path / "artifacts",
        harbor_process_runner=harness,
        run_id="r8-10b-budget",
    )
    assert len(seen) == 2
    assert seen[0] == 2
    assert 0 < seen[1] <= 0.85
    assert summary.passed_count == 1
    assert summary.failed_count == 1
