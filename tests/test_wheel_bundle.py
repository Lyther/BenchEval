"""Wheel install + BENCHEVAL_HOME bundle (release prove path)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from bencheval.paths import repo_root, validate_config_bundle


def _copy_control_plane_bundle(src_repo: Path, dest: Path) -> None:
    for sub in ("runtimes", "providers", "agents", "slices", "studies"):
        shutil.copytree(src_repo / "config" / sub, dest / "config" / sub, dirs_exist_ok=True)
    for name in ("benchmarks.yaml", "models.yaml", "bfcl-v4-supported-models.yaml"):
        src = src_repo / "config" / name
        if src.is_file():
            shutil.copy2(src, dest / "config" / name)


def test_bencheval_home_wheel_cli_reads_catalog(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    bundle = tmp_path / "bundle"
    (bundle / "config").mkdir(parents=True)
    _copy_control_plane_bundle(repo, bundle)
    validate_config_bundle(bundle)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from bencheval.benchmark_registry import load_benchmark_catalog; "
            "c=load_benchmark_catalog(); assert len(c.benchmarks) > 0",
        ],
        env={**os.environ, "BENCHEVAL_HOME": str(bundle)},
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_bencheval_home_supports_dry_run_planner(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    bundle = tmp_path / "bundle"
    (bundle / "config").mkdir(parents=True)
    _copy_control_plane_bundle(repo, bundle)
    dry_run_cmd = (
        "from bencheval.cli import main; "
        "raise SystemExit(main(['run', 'gpqa-diamond/smoke', "
        "'--model', 'kimi-k2.7-code', '--dry-run']))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", dry_run_cmd],
        env={**os.environ, "BENCHEVAL_HOME": str(bundle)},
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_repo_root_matches_checkout_marker() -> None:
    root = repo_root()
    assert (root / "config" / "benchmarks.yaml").is_file()


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync required by bundle exporter")
def test_exported_config_bundle_contains_bfcl_supported_models(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    bundle = tmp_path / "bundle"
    proc = subprocess.run(
        [str(repo / "scripts" / "export-config-bundle.sh"), str(bundle)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    validate_config_bundle(bundle)
    command = (
        "from bencheval.bfcl_native_adapter import bfcl_supported_models; "
        "from bencheval.exposure_study import load_exposure_study; "
        "assert 'gpt-5.2-2025-12-11-FC' in bfcl_supported_models(); "
        "assert load_exposure_study('bfcl-v4-live-vs-non-live').kind "
        "== 'freshness_contrast'"
    )
    run = subprocess.run(
        [sys.executable, "-c", command],
        cwd=tmp_path,
        env={**os.environ, "BENCHEVAL_HOME": str(bundle)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr


def _build_wheel(repo: Path, wheel_dir: Path) -> Path:
    build = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(wheel_dir)],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr
    wheels = list(wheel_dir.glob("*.whl"))
    assert wheels, "no wheel was built"
    return wheels[0]


def _wheel_run(
    wheel: Path,
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    extra_with: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    cmd = ["uv", "run", "--no-project", "--with", str(wheel)]
    for pkg in extra_with:
        cmd.extend(["--with", pkg])
    cmd.extend(args)
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv required to build/install the wheel")
def test_wheel_install_is_self_contained_without_bencheval_home(tmp_path: Path) -> None:
    """F003 acceptance: from a clean cwd, installed wheel only, no BENCHEVAL_HOME —
    ``bencheval benchmark list`` works because config ships as package data."""
    repo = Path(__file__).resolve().parents[1]
    wheel_dir = tmp_path / "wheels"
    wheel_dir.mkdir()
    wheel = _build_wheel(repo, wheel_dir)

    workdir = tmp_path / "elsewhere"
    workdir.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "BENCHEVAL_HOME"}
    run = _wheel_run(
        wheel,
        [
            "bencheval",
            "benchmark",
            "list",
            "--execution-support",
            "executable_adapter",
            "--format",
            "json",
        ],
        cwd=workdir,
        env=env,
    )
    assert run.returncode == 0, run.stderr
    payload = json.loads(run.stdout)
    ids = {b["id"] for b in payload["benchmarks"]}
    assert ids  # non-empty: the bundled catalog resolved
    assert all(b["execution_support"] == "executable_adapter" for b in payload["benchmarks"])
    assert {"terminal-bench", "gpqa-diamond", "hle"} <= ids

    bfcl = _wheel_run(
        wheel,
        [
            "python",
            "-c",
            "from bencheval.bfcl_native_adapter import bfcl_supported_models; "
            "from bencheval.exposure_study import load_exposure_study; "
            "assert 'gpt-5.2-2025-12-11-FC' in bfcl_supported_models(); "
            "assert load_exposure_study('bfcl-v4-live-vs-non-live').kind "
            "== 'freshness_contrast'",
        ],
        cwd=workdir,
        env=env,
    )
    assert bfcl.returncode == 0, bfcl.stderr


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv required to build/install the wheel")
def test_wheel_workspaces_isolate_results_and_duckdb_views_succeed(tmp_path: Path) -> None:
    """F005 + F008 acceptance: installed wheel uses cwd/results and ships DuckDB SQL views."""
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord

    repo = Path(__file__).resolve().parents[1]
    wheel_dir = tmp_path / "wheels"
    wheel_dir.mkdir()
    wheel = _build_wheel(repo, wheel_dir)

    ws_a = tmp_path / "ws_a"
    ws_b = tmp_path / "ws_b"
    ws_a.mkdir()
    ws_b.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "BENCHEVAL_HOME"}

    raw_a = ws_a / "raw"
    raw_a.mkdir()
    artifact = raw_a / "result.json"
    artifact.write_text('{"ok": true}\n', encoding="utf-8")
    ev_a = ws_a / "ev.jsonl"
    record = EvidenceRecord(
        run_id="run-wheel-a",
        task_id="fix-git",
        instance_id="fix-git",
        model_id="kimi-k2.7-code",
        runtime_id="codex-cli",
        runtime_version="0.148.0",
        runtime_config_hash="sha256:rt",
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
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=12.0,
        artifact_paths=[str(artifact)],
        verifier_log_path=str(artifact),
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )
    ev_a.write_text(record.model_dump_json() + "\n", encoding="utf-8")

    # 1. doctor reports ws_a/results (resolve() handles /var -> /private/var on macOS).
    doc_proc = _wheel_run(
        wheel,
        [
            "bencheval",
            "doctor",
            "terminal-bench/tier1-one",
            "--runtime",
            "codex-cli",
            "--model",
            "kimi-k2.7-code",
        ],
        cwd=ws_a,
        env=env,
    )
    assert doc_proc.returncode in (0, 1), doc_proc.stderr
    doc_payload = json.loads(doc_proc.stdout)
    assert doc_payload["host"]["config_source"] == "wheel"
    assert Path(doc_payload["host"]["results_root"]).resolve() == (ws_a / "results").resolve()

    # 2. evidence register / list write under ws_a/results, isolated from ws_b & site-packages.
    reg_proc = _wheel_run(
        wheel,
        [
            "bencheval",
            "evidence",
            "register",
            "--run-id",
            record.run_id,
            "--model",
            record.model_id,
            "--status",
            "completed",
            "--evidence",
            str(ev_a),
        ],
        cwd=ws_a,
        env=env,
    )
    assert reg_proc.returncode == 0, reg_proc.stderr
    reg_payload = json.loads(reg_proc.stdout)
    expected_manifest = (ws_a / "results" / "manifests" / "runs.jsonl").resolve()
    assert Path(reg_payload["manifest_path"]).resolve() == expected_manifest
    assert expected_manifest.is_file()

    list_a = _wheel_run(
        wheel,
        ["bencheval", "evidence", "list", "--current"],
        cwd=ws_a,
        env=env,
    )
    assert list_a.returncode == 0, list_a.stderr
    assert json.loads(list_a.stdout)["count"] == 1

    list_b_empty = _wheel_run(
        wheel,
        ["bencheval", "evidence", "list", "--current"],
        cwd=ws_b,
        env=env,
    )
    assert list_b_empty.returncode == 1
    assert str((ws_b / "results" / "manifests" / "runs.jsonl").resolve()) in str(
        Path(
            list_b_empty.stderr.strip()
            .removeprefix("error: cannot read runs manifest ")
            .split(":", 1)[0]
        ).resolve()
        if "cannot read runs manifest" in list_b_empty.stderr
        else list_b_empty.stderr,
    )

    reg_b = _wheel_run(
        wheel,
        [
            "bencheval",
            "evidence",
            "register",
            "--run-id",
            "run-wheel-b",
            "--model",
            record.model_id,
            "--status",
            "completed",
            "--evidence",
            str(ev_a),
        ],
        cwd=ws_b,
        env=env,
    )
    assert reg_b.returncode == 0, reg_b.stderr
    assert (
        Path(json.loads(reg_b.stdout)["manifest_path"]).resolve()
        == (ws_b / "results" / "manifests" / "runs.jsonl").resolve()
    )

    list_b = _wheel_run(
        wheel,
        ["bencheval", "evidence", "list", "--current"],
        cwd=ws_b,
        env=env,
    )
    assert list_b.returncode == 0, list_b.stderr
    runs_b = json.loads(list_b.stdout)["runs"]
    assert [row["run_id"] for row in runs_b] == ["run-wheel-b"]

    # 3. proof export + proof import install into ws_a/results/proofs, not site-packages.
    exported_dir = ws_a / "exported_proof"
    exp_proof = _wheel_run(
        wheel,
        [
            "bencheval",
            "proof",
            "export",
            "--run-id",
            record.run_id,
            "--evidence",
            str(ev_a),
            "--artifacts",
            str(raw_a),
            "--manifest",
            str(expected_manifest),
            "--output",
            str(exported_dir),
        ],
        cwd=ws_a,
        env=env,
    )
    assert exp_proof.returncode == 0, exp_proof.stderr
    imp_proof = _wheel_run(
        wheel,
        ["bencheval", "proof", "import", str(exported_dir)],
        cwd=ws_a,
        env=env,
    )
    assert imp_proof.returncode == 0, imp_proof.stderr
    installed_path = Path(json.loads(imp_proof.stdout)["installed"]).resolve()
    assert str(installed_path).startswith(str((ws_a / "results" / "proofs").resolve()))

    site_check = _wheel_run(
        wheel,
        [
            "python",
            "-c",
            "import bencheval, pathlib; "
            "pkg = pathlib.Path(bencheval.__file__).resolve().parent; "
            "assert not (pkg / '_bundled' / 'results').exists()",
        ],
        cwd=ws_a,
        env=env,
    )
    assert site_check.returncode == 0, site_check.stderr

    # 4. DuckDB export from installed wheel includes all 3 SQL views.
    wh_dir = ws_a / "warehouse"
    exp_duck = _wheel_run(
        wheel,
        ["bencheval", "export", str(ev_a), "--format", "duckdb", "--output", str(wh_dir)],
        cwd=ws_a,
        env=env,
        extra_with=("duckdb", "pyarrow"),
    )
    assert exp_duck.returncode == 0, exp_duck.stderr
    db_path = Path(json.loads(exp_duck.stdout)["output"])
    assert db_path.is_file()

    views_check = _wheel_run(
        wheel,
        [
            "python",
            "-c",
            "import duckdb; "
            f"con = duckdb.connect({str(db_path)!r}, read_only=True); "
            "assert con.execute('SELECT COUNT(*) FROM attempt_scores').fetchone()[0] == 1; "
            "assert con.execute('SELECT COUNT(*) FROM cost_latency').fetchone()[0] == 1; "
            "assert con.execute('SELECT COUNT(*) FROM runtime_comparison').fetchone()[0] == 1; "
            "con.close()",
        ],
        cwd=ws_a,
        env=env,
        extra_with=("duckdb",),
    )
    assert views_check.returncode == 0, views_check.stderr

    # 5. Wheel includes Tier-2 ledgers so readiness() reports all 4 route-scoped approvals (F006).
    readiness_check = _wheel_run(
        wheel,
        [
            "python",
            "-c",
            "from bencheval.application import OperatorOperations; "
            "by_id = {r.benchmark_id: r for r in OperatorOperations().readiness()}; "
            "assert all(by_id[b].tier2_state == 'route-scoped-approved' and "
            "by_id[b].blockers == () for b in "
            "('terminal-bench', 'gpqa-diamond', 'hle', 'bfcl-v4'))",
        ],
        cwd=ws_a,
        env=env,
    )
    assert readiness_check.returncode == 0, readiness_check.stderr


def test_source_install_with_exported_bencheval_home_exports_duckdb_views(tmp_path: Path) -> None:
    """F012 + F006: source install with exported BENCHEVAL_HOME exports views and readiness."""
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord

    repo = Path(__file__).resolve().parents[1]
    bundle = tmp_path / "bundle"
    (bundle / "config").mkdir(parents=True)
    _copy_control_plane_bundle(repo, bundle)
    validate_config_bundle(bundle)

    workdir = tmp_path / "workdir"
    workdir.mkdir()
    ev_path = workdir / "ev.jsonl"
    row = EvidenceRecord(
        run_id="run-bundle-export",
        task_id="fix-git",
        instance_id="fix-git",
        model_id="kimi-k2.7-code",
        runtime_id="codex-cli",
        runtime_version="0.148.0",
        runtime_config_hash="sha256:rt",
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
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=10.0,
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )
    ev_path.write_text(row.model_dump_json() + "\n", encoding="utf-8")

    env = {**os.environ, "BENCHEVAL_HOME": str(bundle)}
    wh_dir = workdir / "warehouse"
    exp = subprocess.run(
        [
            sys.executable,
            "-c",
            "from bencheval.cli import main; "
            f"raise SystemExit(main(['export', {str(ev_path)!r}, "
            f"'--format', 'duckdb', '--output', {str(wh_dir)!r}]))",
        ],
        cwd=str(workdir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert exp.returncode == 0, exp.stderr
    db_path = Path(json.loads(exp.stdout)["output"])
    assert db_path.is_file()

    views_and_readiness = subprocess.run(
        [
            sys.executable,
            "-c",
            "import duckdb; "
            "from bencheval.application import OperatorOperations; "
            f"con = duckdb.connect({str(db_path)!r}, read_only=True); "
            "assert con.execute('SELECT COUNT(*) FROM attempt_scores').fetchone()[0] == 1; "
            "assert con.execute('SELECT COUNT(*) FROM cost_latency').fetchone()[0] == 1; "
            "assert con.execute('SELECT COUNT(*) FROM runtime_comparison').fetchone()[0] == 1; "
            "con.close(); "
            "by_id = {r.benchmark_id: r for r in OperatorOperations().readiness()}; "
            "assert all(by_id[b].tier2_state == 'route-scoped-approved' and "
            "by_id[b].blockers == () for b in "
            "('terminal-bench', 'gpqa-diamond', 'hle', 'bfcl-v4'))",
        ],
        cwd=str(workdir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert views_and_readiness.returncode == 0, views_and_readiness.stderr
