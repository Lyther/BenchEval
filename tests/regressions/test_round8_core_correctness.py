"""QA Round 8 core correctness regressions (R8-01, 02, 07, 08, 09, 10, 11)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from bencheval.agent_registry import load_agent_catalog
from bencheval.benchmark_registry import load_benchmark_catalog
from bencheval.evidence import EvidenceRecord
from bencheval.exceptions import BenchEvalError
from bencheval.model_registry import (
    ModelRegistry,
    clear_model_registry_cache,
    load_model_registry,
)
from bencheval.provider_registry import load_provider_catalog
from bencheval.runtime_registry import load_runtime_catalog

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
