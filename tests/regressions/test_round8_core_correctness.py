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
from bencheval.application.operations import OperatorOperations
from bencheval.benchmark_plan import plan_control_plane
from bencheval.benchmark_registry import load_benchmark_catalog
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink
from bencheval.exceptions import BenchEvalError, ComparisonError
from bencheval.live_proof import qualify_passed_registration_evidence
from bencheval.model_registry import (
    ModelRegistry,
    clear_model_registry_cache,
    load_model_registry,
)
from bencheval.provider_registry import load_provider_catalog
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.runtime_registry import load_runtime_catalog
from bencheval.score_summary import summarize_native_scores
from bencheval.stats import aggregate_pass_hat_k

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
