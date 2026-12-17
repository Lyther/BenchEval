"""Round-13 RED regression: BFCL cost_basis honesty stamp (review F005).

BFCL outcomes carry ``cost_usd=0.0`` because the ``bfcl`` CLI reports no cost;
without the ``cost_basis`` stamp a reader cannot distinguish "no metering" from
"zero spend". The stamp must survive into the EvidenceRecord and the PRIVATE
run-bundle export; the PUBLIC bundle redacts ``native_score`` wholesale by
design (pinned here so the retention claim stays precise).

SUBSTITUTE_JUSTIFICATION
- substitute: injected ``process_runner`` callable (subprocess boundary)
- replaces: the real ``bfcl`` CLI subprocess
- necessity: a real launch is a charged external effect, and the assertion is
  which metadata BenchEval stamps on the outcome, not bfcl behavior; the
  fabricated score artifact is real tmp_path content in the pinned layout
- real-option: live dev-box run of ``bfcl generate`` → ``bfcl evaluate``
- proof-limit: proves the stamp and its export retention only, not bfcl
  execution, scorer correctness, or live readiness
- real-proof: run-20260824-045622-854659-a46ae44d (registered `passed` real
  lifecycle; the diagnostic-labeled run-20260824-040631-228703-4756f857 ran the
  same lifecycle earlier)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.benchmark_plan import plan_control_plane
from bencheval.bfcl_native_adapter import BfclCliResult
from bencheval.control_plane_executor import execute_control_plane_run
from bencheval.evidence import (
    EvidenceRecord,
    JsonlEvidenceSink,
    extract_record_measured_cost_usd,
    read_evidence_jsonl,
)
from bencheval.export import export_evidence
from bencheval.report import generate_evidence_report
from bencheval.run_bundle import export_run_bundle
from tests.factories import write_stub_bfcl_category_artifacts

_MODEL = "gpt-5.2-2025-12-11"
_BFCL_IDENTITY = "bfcl-v4@bfcl-eval-2026.3.23+data-79bb46df7e8c7d7b"


def _runner(
    command: Sequence[str],
    *,
    cwd: Path | None,
    timeout_sec: int,
    env: Mapping[str, str],
) -> BfclCliResult:
    del cwd, timeout_sec, env
    call = tuple(command)
    write_stub_bfcl_category_artifacts(call, model_dir=_MODEL)
    return BfclCliResult(0, "", "", 0.1, call)


def _bfcl_evidence(tmp_path: Path) -> Path:
    base_plan = plan_control_plane(
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        runtime_id=None,
        model_id=_MODEL,
    )
    plan = base_plan.model_copy(update={"instances": base_plan.instances[:1]})
    evidence = tmp_path / "evidence.jsonl"
    execute_control_plane_run(
        plan=plan,
        output_path=evidence,
        artifacts_dir=tmp_path / "artifacts",
        run_id="bfcl-cost-basis",
        bfcl_process_runner=_runner,
        bfcl_benchmark_identity=_BFCL_IDENTITY,
    )
    return evidence


def test_bfcl_evidence_stamps_unmeasured_cost_basis(tmp_path: Path) -> None:
    evidence = _bfcl_evidence(tmp_path)

    rows = read_evidence_jsonl(evidence)

    assert len(rows) == 1
    assert rows[0].cost_usd == 0.0
    assert rows[0].native_score is not None
    assert rows[0].native_score["cost_basis"] == "unmeasured_no_provider_metering"


def test_bfcl_cost_basis_survives_private_bundle_export(tmp_path: Path) -> None:
    evidence = _bfcl_evidence(tmp_path)

    export_run_bundle(
        evidence_path=evidence,
        output_dir=tmp_path / "bundle-private",
        redaction="private",
    )

    exported = read_evidence_jsonl(tmp_path / "bundle-private" / "evidence.jsonl")
    assert len(exported) == 1
    assert exported[0].native_score is not None
    assert exported[0].native_score["cost_basis"] == "unmeasured_no_provider_metering"


def test_public_bundle_redaction_still_strips_native_score(tmp_path: Path) -> None:
    """Public bundles zero ``native_score`` by design; the stamp must not leak."""
    evidence = _bfcl_evidence(tmp_path)

    export_run_bundle(
        evidence_path=evidence,
        output_dir=tmp_path / "bundle-public",
        redaction="public",
    )

    exported = read_evidence_jsonl(tmp_path / "bundle-public" / "evidence.jsonl")
    assert len(exported) == 1
    assert exported[0].native_score == {}
    assert "cost_basis" not in (tmp_path / "bundle-public" / "evidence.jsonl").read_text(
        encoding="utf-8",
    )


def test_public_bundle_export_preserves_unmetered_cost_status(tmp_path: Path) -> None:
    """Fresh BFCL evidence keeps unmetered status after public native_score stripping."""
    evidence = _bfcl_evidence(tmp_path)
    bundle_dir = tmp_path / "bundle-public"

    export_run_bundle(
        evidence_path=evidence,
        output_dir=bundle_dir,
        redaction="public",
    )

    public_jsonl = (bundle_dir / "evidence.jsonl").read_text(encoding="utf-8")
    exported = read_evidence_jsonl(bundle_dir / "evidence.jsonl")
    assert len(exported) == 1
    assert exported[0].native_score == {}
    assert "cost_basis" not in public_jsonl
    assert extract_record_measured_cost_usd(exported[0]) is None
    report = generate_evidence_report(exported)
    assert "Total cost (USD): unavailable (unmetered)" in report
    assert "Total cost (USD): 0.0000" not in report


def test_legacy_bfcl_public_bundle_preserves_unmetered_cost_in_report_and_warehouse(
    tmp_path: Path,
) -> None:
    """Legacy BFCL rows with cost_basis only in native_score must stay unmetered after export."""
    try:
        import pyarrow.parquet as pq
    except ImportError:
        pytest.skip("analytics extra not installed")

    legacy_row = EvidenceRecord(
        run_id="bfcl-legacy-run",
        task_id="simple_python",
        model_id=_MODEL,
        execution_profile="E3",
        backend="local",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=0.5,
        adapter_metadata={},
        native_score={"cost_basis": "unmeasured_no_provider_metering"},
        created_at=datetime(2026, 8, 24, tzinfo=UTC),
        benchmark_id="bfcl-v4",
        benchmark_version=_BFCL_IDENTITY,
        slice_id="smoke-5",
        adapter_id="bfcl",
        harness_kind="bfcl-native",
        harness_version="bfcl-eval@2026.3.23",
        provider_id="bytellm",
        instance_id="simple_python",
        interpretation_label="adapter_smoke",
        attempt_validity="valid",
        counts_toward_pass_at_k=True,
    )
    evidence = tmp_path / "legacy-evidence.jsonl"
    JsonlEvidenceSink().append_jsonl(evidence, legacy_row)

    bundle_dir = tmp_path / "bundle-public"
    export_run_bundle(
        evidence_path=evidence,
        output_dir=bundle_dir,
        redaction="public",
    )

    public_evidence = bundle_dir / "evidence.jsonl"
    assert "cost_basis" not in public_evidence.read_text(encoding="utf-8")
    exported = read_evidence_jsonl(public_evidence)
    assert len(exported) == 1
    assert exported[0].native_score == {}
    assert extract_record_measured_cost_usd(exported[0]) is None
    report = generate_evidence_report(exported)
    assert "Total cost (USD): unavailable (unmetered)" in report

    warehouse_dir = export_evidence(public_evidence, fmt="parquet", output_dir=tmp_path / "wh")
    attempts_rows = pq.read_table(warehouse_dir / "attempts.parquet").to_pylist()
    assert len(attempts_rows) == 1
    assert attempts_rows[0]["cost_metered"] is False
    assert attempts_rows[0]["cost_usd"] is None
