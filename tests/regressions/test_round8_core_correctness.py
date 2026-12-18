"""QA Round 8 core correctness regressions (R8-01, 02, 07, 08, 09, 10, 11)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from bencheval.agent_registry import load_agent_catalog
from bencheval.benchmark_registry import load_benchmark_catalog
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
