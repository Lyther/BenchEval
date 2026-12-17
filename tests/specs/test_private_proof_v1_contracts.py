"""Implementation-phase contracts for ``private_proof_v1``.

SUBSTITUTE_JUSTIFICATION
- substitute: constructed EvidenceRecord / LiveRunRecord rows and disposable
  artifact trees (`_write_source`, `_tb_evidence`, `_tb_history`)
- replaces: private evidence, run history, and raw output from a charged native
  benchmark run
- necessity: missing references, archive traversal, conflicting stores, mixed
  identities, sibling-run substitution, corrupt indexes, and source-checkout
  removal must be forced without mutating operator proof
- real-option: an operator proof cannot safely be rewritten into these negative
  states; a charged rerun cannot guarantee them
- proof-limit: diagnostic completeness/import/identity-coherence behavior only;
  it does not prove creator authenticity, benchmark truth, or live readiness
- real-proof: operator-host Terminal-Bench Codex
  `run-20260825-171829-685914-aa08dd1d` proof
  `sha256:fca2295d6844e4dda99799527561985885a90b59e01c865082510eaa63d90c06`
  and GPQA `run-20260825-160511-036214-304c2cee` proof
  `sha256:aa19d02b7d1457d0f43d9588b3d08c042e967a981ed8537068412e1797ff0eda`
  remain externally retained on the operator host, not in this checkout
- covered tests: every test in this module
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from bencheval.benchmark_plan import plan_control_plane
from bencheval.cli import main
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, read_evidence_jsonl
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.proof_bundle import (
    InventoryEntry,
    _canonical_inventory_bytes,
    _write_inventory,
    explain_private_proof,
    export_private_proof,
    import_private_proof,
    verify_private_proof,
)
from bencheval.run_bundle import export_run_bundle

_RUN_ID = "run-private-proof-v1"
_TS = datetime(2026, 8, 25, 12, 0, tzinfo=UTC)


def _tb_plan():
    return plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    )


def _tb_evidence(artifact_paths: list[str]) -> EvidenceRecord:
    plan = _tb_plan()
    return EvidenceRecord(
        run_id=_RUN_ID,
        task_id="fix-git",
        model_id=plan.model_id,
        execution_profile="E2",
        backend="harbor",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=1.0,
        artifact_paths=artifact_paths,
        created_at=_TS,
        benchmark_id=plan.benchmark_id,
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        runtime_id=plan.runtime_id,
        provider_id=plan.provider_id,
        instance_id="fix-git",
    )


def _tb_history(evidence_path: Path) -> LiveRunRecord:
    plan = _tb_plan()
    return LiveRunRecord(
        run_id=_RUN_ID,
        host="dev-box-cpu",
        benchmark=plan.benchmark_id,
        slice_id=plan.slice_id,
        runtime=plan.runtime_id,
        model_id=plan.model_id,
        evidence_path=str(evidence_path),
        status="completed",
        generated_at=_TS,
    )


def _write_source(root: Path, *, with_plan: bool = True) -> dict[str, Path]:
    raw = root / "raw"
    source = raw / "task" / "official.json"
    source.parent.mkdir(parents=True)
    source.write_text('{"resolved": false}\n', encoding="utf-8")
    evidence = root / "evidence.jsonl"
    JsonlEvidenceSink().append_jsonl(evidence, _tb_evidence(["task/official.json"]))
    if with_plan:
        (raw / "run-plan.json").write_text(_tb_plan().model_dump_json() + "\n", encoding="utf-8")
    manifest = root / "runs.jsonl"
    append_live_run(manifest, _tb_history(evidence))
    return {"raw": raw, "evidence": evidence, "manifest": manifest}


def test_export_resolves_repo_relative_paths_inside_raw_root(tmp_path: Path) -> None:
    repo = tmp_path / "checkout"
    raw = repo / "results" / "raw" / "tb-codex-cli-tag"
    official = raw / "fix-git" / "result.json"
    official.parent.mkdir(parents=True)
    official.write_text('{"resolved": false}\n', encoding="utf-8")
    evidence = repo / "results" / "evidence" / "tb.jsonl"
    evidence.parent.mkdir(parents=True)
    JsonlEvidenceSink().append_jsonl(
        evidence,
        _tb_evidence(["results/raw/tb-codex-cli-tag/fix-git/result.json"]),
    )
    (raw / "run-plan.json").write_text(_tb_plan().model_dump_json() + "\n", encoding="utf-8")
    manifest = repo / "results" / "manifests" / "runs.jsonl"
    manifest.parent.mkdir(parents=True)
    append_live_run(manifest, _tb_history(evidence))

    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=evidence,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=tmp_path / "proof",
    )
    assert exported.classification == "complete"
    retained = read_evidence_jsonl(exported.root / "evidence.jsonl")[0].artifact_paths[0]
    assert retained.startswith("artifacts/")
    assert (exported.root / retained).is_file()


@pytest.mark.parametrize(
    "artifact_path",
    [
        "../secret.json",
        "nested/../result.json",
        "results/raw/tb-codex-cli-tag/../../../secret.json",
        "results/raw/other-tag/result.json",
        "results/raw/other-tag/fix-git/result.json",
    ],
)
def test_export_rejects_parent_and_sibling_suffix_paths(
    tmp_path: Path,
    artifact_path: str,
) -> None:
    repo = tmp_path / "checkout"
    raw = repo / "results" / "raw" / "tb-codex-cli-tag"
    raw.mkdir(parents=True)
    (raw / "result.json").write_text('{"sibling": true}\n', encoding="utf-8")
    nested = raw / "fix-git"
    nested.mkdir()
    (nested / "result.json").write_text('{"current": true}\n', encoding="utf-8")
    secret = repo / "secret.json"
    secret.write_text('{"secret": true}\n', encoding="utf-8")
    evidence = repo / "results" / "evidence" / "tb.jsonl"
    evidence.parent.mkdir(parents=True)
    JsonlEvidenceSink().append_jsonl(evidence, _tb_evidence([artifact_path]))
    (raw / "run-plan.json").write_text(_tb_plan().model_dump_json() + "\n", encoding="utf-8")
    manifest = repo / "results" / "manifests" / "runs.jsonl"
    manifest.parent.mkdir(parents=True)
    append_live_run(manifest, _tb_history(evidence))

    with pytest.raises(BenchEvalError, match=r"missing referenced artifact|outside"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=evidence,
            artifacts_dir=raw,
            manifest_path=manifest,
            output_dir=tmp_path / "proof",
        )


def test_export_verifies_after_source_checkout_disappears(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    assert exported.proof_id.startswith("sha256:")
    assert exported.classification == "complete"
    assert (exported.root / "inventory.json").is_file()
    assert (exported.root / "run-plan.json").is_file()
    retained = read_evidence_jsonl(exported.root / "evidence.jsonl")[0].artifact_paths[0]
    assert retained.startswith("artifacts/")
    assert (exported.root / retained).is_file()

    for path in source.values():
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file():
                    child.unlink()

    assert verify_private_proof(exported.root, expected_proof_id=exported.proof_id) == (
        exported.proof_id
    )


def test_import_is_idempotent_and_preserves_a_conflicting_proof(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    first = import_private_proof(exported.root, store_root=store)
    second = import_private_proof(exported.root, store_root=store)
    assert first == second
    index = (store / "proofs.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(index) == 1

    occupant = first / "report.md"
    original = occupant.read_bytes()
    occupant.write_text("tampered\n", encoding="utf-8")
    with pytest.raises(BenchEvalError, match=r"conflict|existing proof"):
        import_private_proof(exported.root, store_root=store)
    assert occupant.read_bytes() == b"tampered\n"
    occupant.write_bytes(original)


def test_import_rejects_archive_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "evil.tar.gz"
    payload = b"escaped\n"
    info = tarfile.TarInfo(name="../escape.txt")
    info.size = len(payload)
    with tarfile.open(archive, "w:gz") as handle:
        handle.addfile(info, io.BytesIO(payload))
    with pytest.raises(BenchEvalError, match=r"archive|traversal|unsafe"):
        import_private_proof(archive, store_root=tmp_path / "store")
    assert not (tmp_path / "escape.txt").exists()


def test_verify_rejects_a_public_run_bundle(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    bundle = tmp_path / "public"
    export_run_bundle(
        evidence_path=source["evidence"],
        output_dir=bundle,
        raw_dir=source["raw"],
        redaction="public",
    )
    with pytest.raises(BenchEvalError, match=r"private_proof|public|redacted"):
        verify_private_proof(bundle)
    with pytest.raises(BenchEvalError, match=r"private_proof|public|redacted"):
        import_private_proof(bundle, store_root=tmp_path / "store")


def test_missing_run_plan_exports_as_legacy_unverifiable(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src", with_plan=False)
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    assert exported.classification == "legacy_unverifiable"
    assert exported.classification_reason == "run_plan_missing_legacy"
    assert not (exported.root / "run-plan.json").exists()
    assert verify_private_proof(exported.root) == exported.proof_id
    proof = json.loads((exported.root / "proof.json").read_text(encoding="utf-8"))
    assert proof["run_id"] == _RUN_ID
    assert proof["classification"] == "legacy_unverifiable"
    assert proof["classification_reason"] == "run_plan_missing_legacy"


def test_cli_proof_export_verify_import(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    proof = tmp_path / "proof"
    store = tmp_path / "store"
    export_code = main(
        [
            "proof",
            "export",
            "--run-id",
            _RUN_ID,
            "--evidence",
            str(source["evidence"]),
            "--artifacts",
            str(source["raw"]),
            "--manifest",
            str(source["manifest"]),
            "--output",
            str(proof),
        ],
    )
    assert export_code == 0
    verify_code = main(["proof", "verify", str(proof)])
    assert verify_code == 0
    import_code = main(["proof", "import", str(proof), "--store", str(store)])
    assert import_code == 0
    assert any((store / "sha256").iterdir())


def _rewrite_classification(root: Path, classification: str, reason: str | None) -> None:
    payload = json.loads((root / "proof.json").read_text(encoding="utf-8"))
    payload["classification"] = classification
    payload["classification_reason"] = reason
    (root / "proof.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _write_inventory(root)


def test_verify_rejects_extra_missing_digest_and_symlink(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    link = exported.root / "artifacts" / "raw" / "task" / "link.json"
    link.symlink_to("official.json")
    with pytest.raises(BenchEvalError, match=r"symlink"):
        verify_private_proof(exported.root)
    link.unlink()
    extra = exported.root / "extra.txt"
    extra.write_text("nope\n", encoding="utf-8")
    with pytest.raises(BenchEvalError, match=r"file-set|extra"):
        verify_private_proof(exported.root)
    extra.unlink()
    (exported.root / "report.md").write_text("tampered-report\n", encoding="utf-8")
    with pytest.raises(BenchEvalError, match=r"digest mismatch"):
        verify_private_proof(exported.root)
    (exported.root / "report.md").unlink()
    with pytest.raises(BenchEvalError, match=r"file-set|missing"):
        verify_private_proof(exported.root)


def test_verify_requires_report_after_canonical_inventory_rewrite(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    (exported.root / "report.md").unlink()
    _write_inventory(exported.root)

    with pytest.raises(BenchEvalError, match=r"required|report"):
        verify_private_proof(exported.root)


def test_verify_rejects_unknown_classification_and_expected_digest(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    with pytest.raises(BenchEvalError, match=r"expected"):
        verify_private_proof(exported.root, expected_proof_id="sha256:" + ("0" * 64))
    _rewrite_classification(exported.root, "forged", None)
    with pytest.raises(BenchEvalError, match=r"classification"):
        verify_private_proof(exported.root)


def test_export_rejects_symlink_run_plan_and_directory_escape(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    plan = source["raw"] / "run-plan.json"
    real_plan = tmp_path / "plan-elsewhere.json"
    real_plan.write_bytes(plan.read_bytes())
    plan.unlink()
    plan.symlink_to(real_plan)
    with pytest.raises(BenchEvalError, match=r"symlink"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=source["evidence"],
            artifacts_dir=source["raw"],
            manifest_path=source["manifest"],
            output_dir=tmp_path / "proof-symlink-plan",
        )

    escaped = tmp_path / "escaped"
    escaped.mkdir()
    (escaped / "official.json").write_text('{"escaped": true}\n', encoding="utf-8")
    leak = _write_source(tmp_path / "src-leak")
    task = leak["raw"] / "task"
    for child in task.iterdir():
        child.unlink()
    task.rmdir()
    task.symlink_to(escaped)
    with pytest.raises(BenchEvalError, match=r"outside|root|symlink"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=leak["evidence"],
            artifacts_dir=leak["raw"],
            manifest_path=leak["manifest"],
            output_dir=tmp_path / "proof-escape",
        )


def test_import_does_not_replay_history_into_local_runs(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    original = source["manifest"].read_text(encoding="utf-8")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    import_private_proof(exported.root, store_root=store)
    assert not (store / "runs.jsonl").exists()
    assert source["manifest"].read_text(encoding="utf-8") == original


def test_export_rejects_mixed_plan_evidence_history_identities(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    official = raw / "task" / "official.json"
    official.parent.mkdir(parents=True)
    official.write_text('{"resolved": false}\n', encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    JsonlEvidenceSink().append_jsonl(evidence, _tb_evidence(["task/official.json"]))
    gpqa = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    (raw / "run-plan.json").write_text(gpqa.model_dump_json() + "\n", encoding="utf-8")
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=_RUN_ID,
            host="dev-box-cpu",
            benchmark="hle",
            slice_id="smoke",
            model_id="gpt-5.4-2026-03-05",
            evidence_path=str(evidence),
            status="completed",
            generated_at=_TS,
        ),
    )
    with pytest.raises(BenchEvalError, match=r"axis|disagrees|identity"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=evidence,
            artifacts_dir=raw,
            manifest_path=manifest,
            output_dir=tmp_path / "proof",
        )


def test_verify_rejects_complete_proof_after_plan_swap(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    gpqa = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    (exported.root / "run-plan.json").write_text(gpqa.model_dump_json() + "\n", encoding="utf-8")
    _write_inventory(exported.root)
    with pytest.raises(BenchEvalError, match=r"axis|disagrees|identity"):
        verify_private_proof(exported.root)


def test_export_rejects_nested_sibling_run_artifact(tmp_path: Path) -> None:
    repo = tmp_path / "checkout"
    raw = repo / "results" / "raw" / "current-tag"
    planted = raw / "fix-git" / "result.json"
    planted.parent.mkdir(parents=True)
    planted.write_text("CURRENT-RUN-BYTES\n", encoding="utf-8")
    evidence = repo / "results" / "evidence" / "tb.jsonl"
    evidence.parent.mkdir(parents=True)
    JsonlEvidenceSink().append_jsonl(
        evidence,
        _tb_evidence(["results/raw/other-tag/fix-git/result.json"]),
    )
    (raw / "run-plan.json").write_text(_tb_plan().model_dump_json() + "\n", encoding="utf-8")
    manifest = repo / "results" / "manifests" / "runs.jsonl"
    manifest.parent.mkdir(parents=True)
    append_live_run(manifest, _tb_history(evidence))
    with pytest.raises(BenchEvalError, match=r"missing referenced artifact|outside"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=evidence,
            artifacts_dir=raw,
            manifest_path=manifest,
            output_dir=tmp_path / "proof",
        )


def test_import_rejects_corrupt_index_without_installing(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "src")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    store.mkdir()
    (store / "proofs.jsonl").write_text("{bad\n", encoding="utf-8")
    with pytest.raises(BenchEvalError, match=r"proof index|corrupt|index"):
        import_private_proof(exported.root, store_root=store)
    sha_root = store / "sha256"
    assert not sha_root.exists() or not any(sha_root.iterdir())


@pytest.mark.parametrize("record_count", [1, 2])
def test_complete_proof_requires_every_planned_instance_exactly_once(
    tmp_path: Path,
    record_count: int,
) -> None:
    plan = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    assert len(plan.instances) == 2
    raw = tmp_path / "raw"
    artifact = raw / "task" / "official.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_text('{"accuracy": 0.0}\n', encoding="utf-8")
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    instance_id = plan.instances[0].instance_id
    record = EvidenceRecord(
        run_id=_RUN_ID,
        task_id=instance_id,
        model_id=plan.model_id,
        execution_profile="E0",
        backend="inspect",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=1.0,
        artifact_paths=["task/official.json"],
        created_at=_TS,
        benchmark_id=plan.benchmark_id,
        benchmark_version=plan.benchmark_version,
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        provider_id=plan.provider_id,
        instance_id=instance_id,
    )
    for _ in range(record_count):
        JsonlEvidenceSink().append_jsonl(evidence, record)
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=_RUN_ID,
            host="dev-box-cpu",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            model_id=plan.model_id,
            evidence_path=str(evidence),
            status="completed",
            generated_at=_TS,
        ),
    )

    with pytest.raises(BenchEvalError, match=r"planned population|missing planned|duplicate"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=evidence,
            artifacts_dir=raw,
            manifest_path=manifest,
            output_dir=tmp_path / "proof",
        )


def test_complete_proof_accepts_an_exactly_bound_aggregate_population(tmp_path: Path) -> None:
    plan = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    raw = tmp_path / "raw"
    artifact = raw / "task" / "official.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_text('{"accuracy": 0.0}\n', encoding="utf-8")
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    aggregate_id = f"{plan.benchmark_id}-{plan.slice_id}-aggregate"
    JsonlEvidenceSink().append_jsonl(
        evidence,
        EvidenceRecord(
            run_id=_RUN_ID,
            task_id=aggregate_id,
            model_id=plan.model_id,
            execution_profile="E0",
            backend="inspect",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            latency_sec=1.0,
            artifact_paths=["task/official.json"],
            adapter_metadata={"evidence_shape": "aggregate_slice"},
            native_score={"planned_sample_slots": len(plan.instances)},
            created_at=_TS,
            benchmark_id=plan.benchmark_id,
            benchmark_version=plan.benchmark_version,
            slice_id=plan.slice_id,
            adapter_id=plan.adapter_id,
            harness_kind=plan.harness_kind,
            provider_id=plan.provider_id,
            instance_id=aggregate_id,
        ),
    )
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=_RUN_ID,
            host="dev-box-cpu",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            model_id=plan.model_id,
            evidence_path=str(evidence),
            status="completed",
            generated_at=_TS,
        ),
    )

    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=evidence,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=tmp_path / "proof",
    )

    assert verify_private_proof(exported.root, expected_proof_id=exported.proof_id) == (
        exported.proof_id
    )


def test_complete_proof_accepts_later_history_rows_with_omitted_axes(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    append_live_run(
        source["manifest"],
        LiveRunRecord(
            run_id=_RUN_ID,
            host="dev-box-cpu",
            model_id=_tb_plan().model_id,
            status="archived",
            generated_at=_TS + timedelta(minutes=1),
        ),
    )

    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )

    assert exported.classification == "complete"
    assert verify_private_proof(exported.root, expected_proof_id=exported.proof_id) == (
        exported.proof_id
    )


def test_failed_export_leaves_no_partial_private_payload_and_can_retry(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    plan_path = source["raw"] / "run-plan.json"
    valid_plan = plan_path.read_text(encoding="utf-8")
    wrong_plan = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    plan_path.write_text(wrong_plan.model_dump_json() + "\n", encoding="utf-8")
    output = tmp_path / "proof"

    with pytest.raises(BenchEvalError, match=r"disagrees|identity|axis"):
        export_private_proof(
            run_id=_RUN_ID,
            evidence_path=source["evidence"],
            artifacts_dir=source["raw"],
            manifest_path=source["manifest"],
            output_dir=output,
        )
    assert not output.exists() or not any(output.iterdir())

    plan_path.write_text(valid_plan, encoding="utf-8")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=output,
    )
    assert verify_private_proof(exported.root) == exported.proof_id


def test_export_replaces_an_existing_empty_output_directory(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    output = tmp_path / "proof"
    output.mkdir()

    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=output,
    )

    assert exported.root == output
    assert verify_private_proof(output) == exported.proof_id


def test_import_invalid_archive_uses_concise_cli_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    archive = tmp_path / "broken.tar.gz"
    archive.write_bytes(b"not a gzip archive")

    assert main(["proof", "import", str(archive), "--store", str(tmp_path / "store")]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ")
    assert "Traceback" not in captured.err


def test_import_rejects_semantically_corrupt_index_row(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    store.mkdir()
    forged = {
        "installed_path": "../../outside",
        "proof_id": exported.proof_id,
        "run_id": "wrong-run",
        "schema_version": "evil",
    }
    (store / "proofs.jsonl").write_text(json.dumps(forged) + "\n", encoding="utf-8")

    with pytest.raises(BenchEvalError, match=r"proof index|schema|installed_path"):
        import_private_proof(exported.root, store_root=store)
    sha_root = store / "sha256"
    assert not sha_root.exists() or not any(sha_root.iterdir())


def test_import_rejects_a_conflicting_index_row_before_installing(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    digest = exported.proof_id.removeprefix("sha256:")
    store = tmp_path / "store"
    store.mkdir()
    conflicting = {
        "installed_path": f"sha256/{digest}",
        "proof_id": exported.proof_id,
        "run_id": "different-run",
        "schema_version": "proof_index_v1",
    }
    (store / "proofs.jsonl").write_text(json.dumps(conflicting) + "\n", encoding="utf-8")

    with pytest.raises(BenchEvalError, match=r"proof index|conflict|run_id|installed proof"):
        import_private_proof(exported.root, store_root=store)
    assert not (store / "sha256" / digest).exists()


def test_import_rejects_an_unrelated_dangling_index_row(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    dangling_digest = "0" * 64
    assert exported.proof_id != f"sha256:{dangling_digest}"
    store = tmp_path / "store"
    store.mkdir()
    dangling = {
        "installed_path": f"sha256/{dangling_digest}",
        "proof_id": f"sha256:{dangling_digest}",
        "run_id": "missing-run",
        "schema_version": "proof_index_v1",
    }
    (store / "proofs.jsonl").write_text(json.dumps(dangling) + "\n", encoding="utf-8")

    with pytest.raises(BenchEvalError, match=r"proof index|missing|installed proof"):
        import_private_proof(exported.root, store_root=store)
    imported_digest = exported.proof_id.removeprefix("sha256:")
    assert not (store / "sha256" / imported_digest).exists()


def test_import_rejects_a_symlinked_object_directory_without_writing_outside(
    tmp_path: Path,
) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    outside = tmp_path / "outside"
    store.mkdir()
    outside.mkdir()
    (store / "sha256").symlink_to(outside, target_is_directory=True)

    with pytest.raises(BenchEvalError, match=r"sha256|object|symlink|store"):
        import_private_proof(exported.root, store_root=store)
    assert not any(outside.iterdir())


def test_import_rejects_a_symlinked_index_lock_without_touching_its_target(
    tmp_path: Path,
) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    store.mkdir()
    outside_lock = tmp_path / "outside.lock"
    outside_lock.write_text("outside-owner\n", encoding="utf-8")
    outside_lock.chmod(0o644)
    (store / "proofs.jsonl.lock").symlink_to(outside_lock)

    with pytest.raises(BenchEvalError, match=r"lock|symlink"):
        import_private_proof(exported.root, store_root=store)
    assert outside_lock.read_text(encoding="utf-8") == "outside-owner\n"
    assert stat.S_IMODE(outside_lock.stat().st_mode) == 0o644
    assert not (store / "sha256").exists()


def test_import_rejects_a_hardlinked_index_without_mutating_its_peer(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    store = tmp_path / "store"
    store.mkdir()
    outside_index = tmp_path / "outside-index.jsonl"
    outside_index.write_bytes(b"")
    os.link(outside_index, store / "proofs.jsonl")

    with pytest.raises(BenchEvalError, match=r"index|hardlink|owned regular"):
        import_private_proof(exported.root, store_root=store)
    assert outside_index.read_bytes() == b""
    assert not (store / "sha256").exists()


def test_verify_rejects_duplicate_inventory_path(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    inventory_path = exported.root / "inventory.json"
    payload = json.loads(inventory_path.read_text(encoding="utf-8"))
    entries = [InventoryEntry(**entry) for entry in payload["files"]]
    entries.append(entries[0])
    inventory_path.write_bytes(_canonical_inventory_bytes(entries))

    with pytest.raises(BenchEvalError, match=r"duplicate|collision"):
        verify_private_proof(exported.root)


def test_import_reverifies_the_exact_copied_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # SUBSTITUTE_JUSTIFICATION
    # - substitute: monkeypatch wrapper around `proof_bundle.shutil.copytree`
    # - replaces: nondeterministic thread scheduling at the source-verify/copy boundary
    # - necessity: the exact mutation interleaving cannot be scheduled reliably in CI;
    #   the source files, copy operation, staged proof, verifier, and store remain real
    # - real-option: a polling thread was reproduced against the real filesystem in
    #   review, but storage speed makes that timing unsuitable as a deterministic test
    # - proof-limit: proves the staged-copy re-verification boundary, not arbitrary
    #   hostile filesystem scheduling
    # - real-proof: a post-fix real-thread disposable-directory probe mutated the
    #   source during copy; import rejected it and installed no proof
    # - covered tests: test_import_reverifies_the_exact_copied_snapshot
    source = _write_source(tmp_path / "source")
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "proof",
    )
    real_copytree = shutil.copytree
    mutated = False

    def mutate_then_copy(source_root: Path, destination: Path, *args: object, **kwargs: object):
        nonlocal mutated
        if not mutated and Path(source_root) == exported.root:
            metadata_path = Path(source_root) / "proof.json"
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            metadata["schema_version"] = "tampered-after-verify"
            metadata_path.write_text(json.dumps(metadata) + "\n", encoding="utf-8")
            mutated = True
        return real_copytree(source_root, destination, *args, **kwargs)

    monkeypatch.setattr("bencheval.proof_bundle.shutil.copytree", mutate_then_copy)
    with pytest.raises(BenchEvalError, match=r"digest|private_proof|proof"):
        import_private_proof(exported.root, store_root=tmp_path / "store")


# --- SV1.3 verified offline proof explain contracts ---------------------------

_HLE_CAL_STDERR = (
    "Traceback (most recent call last):\n"
    '  File "/opt/hle/hle_eval/run_judge_results.py", line 142, in dump_metrics\n'
    "    ece = calib_err(confidence, correct, p='2', beta=100)\n"
    '  File "/opt/hle/hle_eval/run_judge_results.py", line 78, in calib_err\n'
    "    bins[-1] += 1\n"
    "IndexError: list index out of range\n"
)


def _rebuild_consistent_proof_inventory(proof_root: Path) -> str:
    """Rebuild canonical inventory.json after mutating a disposable proof copy."""
    _write_inventory(proof_root)
    return verify_private_proof(proof_root)


def _export_hle_scored_proof(
    root: Path,
    *,
    run_id: str,
    judged_raw: bytes,
    correct: int,
    total: int,
    returncode: int = 1,
    stderr_text: str = _HLE_CAL_STDERR,
    judge_exit_interpretation: str | None = "known_post_artifact_small_slice_calibration_failure",
    hle_command: str = (
        "/usr/bin/python3 /opt/hle/hle_eval/run_judge_results.py --dataset cais/hle --num_workers 2"
    ),
    historical_unknown_cap: bool = True,
) -> tuple[Path, str]:
    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
    )
    if historical_unknown_cap:
        plan = plan.model_copy(update={"max_completion_tokens": None})
    raw = root / "raw"
    work = raw / "hle-work"
    work.mkdir(parents=True)
    judged_path = work / f"judged_hle_{run_id}.json.json"
    judged_path.write_bytes(judged_raw)
    stdout_path = raw / "stdout.log"
    stderr_path = raw / "stderr.log"
    stdout_path.write_text("judge stdout\n", encoding="utf-8")
    stderr_path.write_text(stderr_text, encoding="utf-8")
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")

    accuracy = correct / total
    primary_pass = correct == total
    native: dict[str, object] = {
        "returncode": returncode,
        "planned_sample_slots": len(plan.instances),
        "effective_model_id": plan.model_id,
        "judge_model_id": plan.judge_model_id,
        "accuracy": accuracy,
        "correct": correct,
        "total": total,
        "score_source": "/host/private/secret-path/judged.json",
        "work_dir": "/host/private/secret-path/work",
        "cost_basis": "unmeasured_no_provider_metering",
    }
    meta: dict[str, str] = {
        "adapter_id": "hle",
        "harness_kind": "hle-native",
        "hle_command": hle_command,
        "interpretation": "adapter_smoke",
        "score_source": "official",
        "evidence_shape": "aggregate_slice",
        "effective_model_id": plan.model_id,
        "judge_model_id": str(plan.judge_model_id),
        "hle_dataset": "cais/hle",
        "harness_version": "hle@73ae974b1844c3ffa64c3f4343d9f1f259575700+scripts-f4140a1479c381b8",
        "benchmark_version": str(plan.benchmark_version),
    }
    if judge_exit_interpretation is not None:
        native["judge_exit_interpretation"] = judge_exit_interpretation
        meta["judge_exit_interpretation"] = judge_exit_interpretation
    if not historical_unknown_cap and plan.max_completion_tokens is not None:
        meta["hle_requested_max_completion_tokens"] = str(plan.max_completion_tokens)
        native["requested_max_completion_tokens"] = plan.max_completion_tokens

    record = EvidenceRecord(
        run_id=run_id,
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id=plan.benchmark_id,
        slice_id=plan.slice_id,
        benchmark_version=plan.benchmark_version,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
        judge_model_id=plan.judge_model_id,
        execution_profile="E3",
        backend="inspect",
        primary_pass=primary_pass,
        partial_score=accuracy,
        cost_usd=0.0,
        latency_sec=12.5,
        failure_class=None if primary_pass else "model_wrong_solution",
        failure_labels=[] if primary_pass else ["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        artifact_paths=[
            str(judged_path.relative_to(raw)),
            "stdout.log",
            "stderr.log",
        ],
        verifier_log_path=str(judged_path.relative_to(raw)),
        native_score=native,
        adapter_metadata=meta,
        created_at=_TS,
    )
    ev_path = root / "evidence.jsonl"
    JsonlEvidenceSink().append_jsonl(ev_path, record)
    manifest = root / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=run_id,
            host="dev-box-cpu",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            runtime=None,
            model_id=plan.model_id,
            evidence_path=str(ev_path),
            status="completed",
            generated_at=_TS,
        ),
    )
    exported = export_private_proof(
        run_id=run_id,
        evidence_path=ev_path,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=root / "proof",
    )
    return exported.root, exported.proof_id


def _export_hle_prelaunch_proof(root: Path, *, run_id: str) -> tuple[Path, str]:
    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
    )
    raw = root / "raw"
    raw.mkdir(parents=True)
    (raw / "adapter_failure.json").write_text(
        json.dumps({"error": "dataset cache missing", "failure_class": "runtime_config_drift"})
        + "\n",
        encoding="utf-8",
    )
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    ev_path = root / "evidence.jsonl"
    for inst in plan.instances:
        JsonlEvidenceSink().append_jsonl(
            ev_path,
            EvidenceRecord(
                run_id=run_id,
                task_id=inst.instance_id,
                instance_id=inst.instance_id,
                benchmark_id=plan.benchmark_id,
                slice_id=plan.slice_id,
                benchmark_version="provisional:hle/cais",
                adapter_id=plan.adapter_id,
                harness_kind=plan.harness_kind,
                provider_id=plan.provider_id,
                model_id=plan.model_id,
                judge_model_id=plan.judge_model_id,
                execution_profile="E3",
                backend="inspect",
                primary_pass=False,
                partial_score=0.0,
                cost_usd=0.0,
                latency_sec=0.1,
                failure_class="runtime_config_drift",
                failure_labels=["runtime_config_drift"],
                interpretation_label="adapter_smoke",
                verifier_integrity_label=None,
                counts_toward_pass_at_k=False,
                artifact_paths=[],
                verifier_log_path="adapter_failure.json",
                native_score=None,
                adapter_metadata={"adapter_id": "hle"},
                created_at=_TS,
            ),
        )
    manifest = root / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=run_id,
            host="dev-box-cpu",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            runtime=None,
            model_id=plan.model_id,
            evidence_path=str(ev_path),
            status="failed",
            generated_at=_TS,
        ),
    )
    exported = export_private_proof(
        run_id=run_id,
        evidence_path=ev_path,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=root / "proof",
    )
    return exported.root, exported.proof_id


def test_sv13_proof_explain_hle_verified_relocated_and_no_text_leak(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    judged = json.dumps(
        {
            "q-alpha": {
                "response": "SECRET_MODEL_ANSWER_ALPHA",
                "usage": {"prompt_tokens": 100, "completion_tokens": 42, "total_tokens": 142},
                "judge_response": {
                    "correct": "yes",
                    "reasoning": "SECRET_JUDGE_RATIONALE_ALPHA",
                },
            },
            "q-beta": {
                "response": "   ",
                "usage": {"prompt_tokens": 80, "completion_tokens": 0, "total_tokens": 80},
                "judge_response": {
                    "correct": "no",
                    "reasoning": "SECRET_JUDGE_RATIONALE_BETA",
                },
            },
        },
    ).encode("utf-8")
    proof_root, proof_id = _export_hle_scored_proof(
        tmp_path / "src",
        run_id="run-sv13-hle-a",
        judged_raw=judged,
        correct=1,
        total=2,
    )
    relocated = tmp_path / "relocated-proof"
    shutil.copytree(proof_root, relocated)
    shutil.rmtree(tmp_path / "src")

    explained = explain_private_proof(relocated, expected_proof_id=proof_id)
    assert explained.proof_id == proof_id
    assert explained.score_status == "verified"
    assert explained.unit == "judgments"
    assert (explained.native_correct, explained.native_total) == (1, 2)
    assert explained.native_accuracy == pytest.approx(0.5)
    assert explained.whole_slice_outcome == "failed"
    assert explained.observed_coverage["planned_sample_slots"] == 2
    assert explained.observed_coverage["planned_item_identity"] == "unknown_limit_slots"
    assert explained.observed_coverage["observed_native_ids_count"] == 2
    assert explained.observed_coverage["non_empty_response_count"] == 1
    assert explained.observed_coverage["empty_or_whitespace_response_count"] == 1
    assert explained.observed_coverage["missing_response_count"] == 0
    assert explained.observed_coverage["usable_usage_row_count"] == 2
    assert explained.observed_coverage["total_completion_tokens"] == 42
    assert explained.protocol_capture["calibration_exception_verified"] is True
    assert explained.protocol_capture["requested_max_completion_tokens"] is None
    assert (
        explained.protocol_capture["requested_max_completion_tokens_status"]
        == "unknown_not_captured"
    )
    assert explained.protocol_capture["stderr_scope_note"] is not None

    # Post-SV2.1 proof with captured max_completion_tokens reports exact launch+plan capture.
    sv21_root, sv21_id = _export_hle_scored_proof(
        tmp_path / "src-sv21",
        run_id="run-sv21-hle-cap",
        judged_raw=judged,
        correct=1,
        total=2,
        historical_unknown_cap=False,
    )
    sv21_explained = explain_private_proof(sv21_root, expected_proof_id=sv21_id)
    assert sv21_explained.protocol_capture["requested_max_completion_tokens"] == 8192
    assert (
        sv21_explained.protocol_capture["requested_max_completion_tokens_status"]
        == "captured_from_launch_and_plan"
    )
    assert explained.source_artifact_sha256 is not None
    assert explained.stderr_artifact_sha256 is not None

    rc = main(["proof", "explain", str(relocated), "--expected", proof_id])
    assert rc == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["score_status"] == "verified"
    assert payload["native_correct"] == 1
    assert payload["native_total"] == 2
    for forbidden in (
        "SECRET_MODEL_ANSWER_ALPHA",
        "SECRET_JUDGE_RATIONALE_ALPHA",
        "SECRET_JUDGE_RATIONALE_BETA",
        "/host/private/secret-path",
    ):
        assert forbidden not in out


def test_sv13_proof_explain_hle_prelaunch_unavailable(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    proof_root, proof_id = _export_hle_prelaunch_proof(
        tmp_path / "src-c",
        run_id="run-sv13-hle-c",
    )
    rc = main(["proof", "explain", str(proof_root), "--expected", proof_id])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["score_status"] == "unavailable"
    assert payload["whole_slice_outcome"] == "no_verdict"
    assert payload["planned_slots"] == 2
    assert payload["native_correct"] is None
    assert payload["native_total"] is None
    assert "runtime_config_drift" in payload["failure_classes"]
    assert payload["observed_coverage"]["observed_native_ids_count"] == 0


def test_sv13_proof_explain_rejects_wrong_expected_digest_and_missing_artifact(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    judged = json.dumps(
        {
            "q1": {"response": "ans1", "judge_response": {"correct": "no"}},
            "q2": {"response": "ans2", "judge_response": {"correct": "no"}},
        },
    ).encode("utf-8")
    proof_root, proof_id = _export_hle_scored_proof(
        tmp_path / "src-b",
        run_id="run-sv13-hle-b",
        judged_raw=judged,
        correct=0,
        total=2,
    )
    wrong_id = "sha256:" + ("0" * 64)
    rc = main(["proof", "explain", str(proof_root), "--expected", wrong_id])
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.out == ""

    # Delete referenced judged artifact -> verification and explanation must fail.
    vpath = read_evidence_jsonl(proof_root / "evidence.jsonl")[0].verifier_log_path
    assert vpath is not None
    (proof_root / vpath).unlink()
    with pytest.raises(BenchEvalError, match=r"mismatch|missing|inventoried"):
        explain_private_proof(proof_root, expected_proof_id=proof_id)


def test_sv13_proof_explain_rejects_duplicate_json_keys_with_consistent_inventory(
    tmp_path: Path,
) -> None:
    judged = (
        b'{"q1": {"response": "a", "judge_response": {"correct": "yes"}}, '
        b'"q1": {"response": "b", "judge_response": {"correct": "no"}}, '
        b'"q2": {"response": "c", "judge_response": {"correct": "yes"}}}'
    )
    proof_root, _ = _export_hle_scored_proof(
        tmp_path / "src-dup",
        run_id="run-sv13-hle-dup",
        judged_raw=judged,
        correct=1,
        total=2,
    )
    with pytest.raises(BenchEvalError, match=r"duplicate JSON key"):
        explain_private_proof(proof_root)


def test_sv13_proof_explain_rejects_conflicting_totals_with_consistent_inventory(
    tmp_path: Path,
) -> None:
    judged = json.dumps(
        {
            "q1": {"response": "a", "judge_response": {"correct": "yes"}},
            "q2": {"response": "b", "judge_response": {"correct": "no"}},
        },
    ).encode("utf-8")
    proof_root, _ = _export_hle_scored_proof(
        tmp_path / "src-conflict",
        run_id="run-sv13-hle-conflict",
        judged_raw=judged,
        correct=1,
        total=2,
    )
    # Tamper judged artifact to 2/2 while keeping evidence.jsonl at 1/2, then rebuild inventory.
    vpath = read_evidence_jsonl(proof_root / "evidence.jsonl")[0].verifier_log_path
    assert vpath is not None
    (proof_root / vpath).write_text(
        json.dumps(
            {
                "q1": {"response": "a", "judge_response": {"correct": "yes"}},
                "q2": {"response": "b", "judge_response": {"correct": "yes"}},
            },
        ),
        encoding="utf-8",
    )
    rebuilt_id = _rebuild_consistent_proof_inventory(proof_root)
    with pytest.raises(BenchEvalError, match=r"correct count.*disagrees"):
        explain_private_proof(proof_root, expected_proof_id=rebuilt_id)


def test_sv13_proof_explain_invalidates_when_calibration_marker_removed_or_judge_unrelated(
    tmp_path: Path,
) -> None:
    judged = json.dumps(
        {
            "q1": {"response": "a", "judge_response": {"correct": "yes"}},
            "q2": {"response": "b", "judge_response": {"correct": "no"}},
        },
    ).encode("utf-8")
    proof_root, _ = _export_hle_scored_proof(
        tmp_path / "src-cal",
        run_id="run-sv13-hle-cal",
        judged_raw=judged,
        correct=1,
        total=2,
        returncode=1,
        stderr_text=_HLE_CAL_STDERR,
    )
    assert explain_private_proof(proof_root).protocol_capture["calibration_exception_verified"]

    # Remove ONE required marker (`bins[-1]`) and rebuild a consistent inventory.
    stderr_file = proof_root / "artifacts" / "raw" / "stderr.log"
    stderr_file.write_text(
        _HLE_CAL_STDERR.replace("bins[-1]", "bins_removed"),
        encoding="utf-8",
    )
    rebuilt_id = _rebuild_consistent_proof_inventory(proof_root)
    with pytest.raises(BenchEvalError, match=r"missing required calibration traceback markers"):
        explain_private_proof(proof_root, expected_proof_id=rebuilt_id)

    # Unrelated failed judge (nonzero exit without calibration exception, claiming score).
    unrelated_root, unrelated_id = _export_hle_scored_proof(
        tmp_path / "src-unrelated",
        run_id="run-sv13-hle-unrelated",
        judged_raw=judged,
        correct=1,
        total=2,
        returncode=1,
        stderr_text="RuntimeError: upstream judge HTTP 500\n",
        judge_exit_interpretation=None,
    )
    with pytest.raises(BenchEvalError, match=r"calibration exception"):
        explain_private_proof(unrelated_root, expected_proof_id=unrelated_id)


def test_sv13_proof_explain_refuses_unsupported_gpqa_leaving_verify_intact(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = plan_control_plane(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="kimi-k2.7-code",
    )
    raw = tmp_path / "raw"
    raw.mkdir(parents=True)
    (raw / "gpqa-official-log.json").write_text('{"status": "success"}\n', encoding="utf-8")
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    ev_path = tmp_path / "gpqa.jsonl"
    JsonlEvidenceSink().append_jsonl(
        ev_path,
        EvidenceRecord(
            run_id="run-sv13-gpqa",
            task_id="gpqa-diamond-smoke-aggregate",
            instance_id="gpqa-diamond-smoke-aggregate",
            benchmark_id=plan.benchmark_id,
            slice_id=plan.slice_id,
            benchmark_version=plan.benchmark_version,
            adapter_id=plan.adapter_id,
            harness_kind=plan.harness_kind,
            provider_id=plan.provider_id,
            model_id=plan.model_id,
            execution_profile="E3",
            backend="inspect",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=8.0,
            interpretation_label="adapter_smoke",
            verifier_integrity_label="native",
            counts_toward_pass_at_k=True,
            artifact_paths=["gpqa-official-log.json"],
            verifier_log_path="gpqa-official-log.json",
            native_score={
                "returncode": 0,
                "planned_sample_slots": 2,
                "accuracy": 1.0,
                "correct": 8,
                "total": 8,
                "unique_samples": 2,
                "epochs": 4,
            },
            adapter_metadata={"adapter_id": "gpqa", "evidence_shape": "aggregate_slice"},
            created_at=_TS,
        ),
    )
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id="run-sv13-gpqa",
            host="dev-box-cpu",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            runtime=None,
            model_id=plan.model_id,
            evidence_path=str(ev_path),
            status="completed",
            generated_at=_TS,
        ),
    )
    exported = export_private_proof(
        run_id="run-sv13-gpqa",
        evidence_path=ev_path,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=tmp_path / "gpqa-proof",
    )
    # Ordinary proof verify still passes.
    assert verify_private_proof(exported.root, expected_proof_id=exported.proof_id) == (
        exported.proof_id
    )
    # proof explain refuses unsupported GPQA cleanly with exit 1 and no stdout payload.
    rc = main(["proof", "explain", str(exported.root), "--expected", exported.proof_id])
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.out == ""
    assert "not supported for adapter 'gpqa'" in captured.err


def test_sv13_parse_hle_official_score_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    from bencheval.hle_adapter import parse_hle_official_score

    judged = tmp_path / "judged_hle_dup.json"
    judged.write_bytes(
        b'{"q1": {"judge_response": {"correct": "yes"}}, '
        b'"q1": {"judge_response": {"correct": "no"}}, '
        b'"q2": {"judge_response": {"correct": "yes"}}}',
    )
    assert (
        parse_hle_official_score(
            eval_dir=tmp_path,
            model_id="gpt-5.2-2025-12-11",
            judge_stdout="",
            max_samples=2,
            work_dir=tmp_path,
            judged_path=judged,
        )
        is None
    )


def test_sv13_proof_explain_rejects_legacy_proof_without_run_plan(tmp_path: Path) -> None:
    source = _write_source(tmp_path / "legacy-src", with_plan=False)
    exported = export_private_proof(
        run_id=_RUN_ID,
        evidence_path=source["evidence"],
        artifacts_dir=source["raw"],
        manifest_path=source["manifest"],
        output_dir=tmp_path / "legacy-proof",
    )
    assert exported.classification == "legacy_unverifiable"
    assert verify_private_proof(exported.root) == exported.proof_id
    with pytest.raises(BenchEvalError, match=r"legacy_unverifiable|complete proof"):
        explain_private_proof(exported.root)


@pytest.mark.parametrize("change", ["aligned", "judge", "cap"])
def test_fsv02_hle_proof_explain_and_registration_reconcile_judge_and_budget(
    tmp_path: Path,
    change: str,
) -> None:
    """F-SV-02: contradictory HLE judge or requested budget fails proof explain and registration."""
    from bencheval.application import OperatorOperations
    from bencheval.proof_bundle import _write_inventory
    from tests.specs.test_remaining_live_registration_contracts import _register_passed

    judged = {f"q{i}": {"response": "ans", "judge_response": {"correct": "yes"}} for i in (1, 2)}
    p, _ = _export_hle_scored_proof(
        tmp_path / "proof-src",
        run_id="fsv02-run",
        judged_raw=json.dumps(judged).encode("utf-8"),
        correct=2,
        total=2,
        returncode=0,
        judge_exit_interpretation=None,
        stderr_text="",
        historical_unknown_cap=False,
    )
    ev_in_proof = p / "evidence.jsonl"
    row = json.loads(ev_in_proof.read_text(encoding="utf-8"))
    if change == "judge":
        row["judge_model_id"] = "glm-5.2"
        row["adapter_metadata"]["judge_model_id"] = "glm-5.2"
        row["native_score"]["judge_model_id"] = "glm-5.2"
    elif change == "cap":
        row["native_score"]["requested_max_completion_tokens"] = 16384
    ev_in_proof.write_text(json.dumps(row) + "\n", encoding="utf-8")
    digest = _write_inventory(p)

    if change == "aligned":
        explained = explain_private_proof(p, expected_proof_id=digest)
        assert explained.score_status == "verified"
        assert explained.native_correct == 2
    else:
        with pytest.raises(BenchEvalError, match=r"disagrees"):
            explain_private_proof(p, expected_proof_id=digest)

    # Also verify CLI and Console passed registration enforce judge & cap identically.
    reg_row = json.loads(ev_in_proof.read_text(encoding="utf-8"))
    reg_row["benchmark_version"] = "hle@5a81a4c7271a2a2a+data-6d0ee0602e8aea6b"
    reg_row["harness_version"] = reg_row["adapter_metadata"]["harness_version"]
    reg_row["adapter_metadata"]["benchmark_version"] = reg_row["benchmark_version"]
    reg_row["provider_config_hash"] = "sha256:" + "2" * 64
    reg_row["artifact_paths"] = [str(p / a) for a in reg_row["artifact_paths"]]
    reg_row["verifier_log_path"] = str(p / reg_row["verifier_log_path"])
    reg_row["adapter_metadata"]["producer_content_sha256"] = "sha256:" + "1" * 64
    if change == "cap":
        reg_row["adapter_metadata"]["hle_requested_max_completion_tokens"] = "16384"
    reg_ev = tmp_path / "reg.jsonl"
    reg_ev.write_text(json.dumps(reg_row) + "\n", encoding="utf-8")

    for entry in ("cli", "console"):
        manifest = tmp_path / f"manifest-{entry}.jsonl"
        if entry == "cli":
            ok = (
                _register_passed(
                    manifest=manifest,
                    evidence=reg_ev,
                    benchmark="hle",
                    slice_id="smoke",
                    run_id=reg_row["run_id"],
                    model_id=reg_row["model_id"],
                    runtime_id=None,
                )
                == 0
            )
        else:
            try:
                OperatorOperations().register(
                    status="passed",
                    host="dev-box",
                    benchmark_id="hle",
                    slice_id="smoke",
                    run_id=reg_row["run_id"],
                    model_id=reg_row["model_id"],
                    runtime_id=None,
                    evidence_path=reg_ev,
                    manifest_path=manifest,
                )
            except BenchEvalError:
                ok = False
            else:
                ok = True
        assert ok is (change == "aligned")
        if not ok:
            assert not manifest.exists() or not manifest.read_bytes()


@pytest.mark.parametrize("conflict", ["none", "native_score", "adapter_metadata", "both"])
def test_r2_03_effective_judge_bound_across_proof_registration_and_protocol_diff(
    tmp_path: Path,
    conflict: str,
) -> None:
    """R2-03: effective_judge_model_id is reconciled on proof explain, registration, and diff."""
    from bencheval.application import OperatorOperations
    from bencheval.hle_adapter import hle_effective_model_ids

    plan = plan_control_plane(
        benchmark_id="hle",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.2-2025-12-11",
    )
    actual_judge = hle_effective_model_ids(plan)[1]
    judged = json.dumps(
        {
            "q0": {"response": "ok", "judge_response": {"correct": "yes"}},
            "q1": {"response": "ok", "judge_response": {"correct": "yes"}},
        }
    ).encode("utf-8")
    p, _ = _export_hle_scored_proof(
        tmp_path / "proof-src",
        run_id="run-r2-03",
        judged_raw=judged,
        correct=2,
        total=2,
        returncode=0,
        stderr_text="",
        judge_exit_interpretation=None,
        historical_unknown_cap=False,
    )
    ev_path = p / "evidence.jsonl"
    row = json.loads(ev_path.read_text(encoding="utf-8"))
    row["native_score"]["effective_judge_model_id"] = actual_judge
    row["adapter_metadata"]["effective_judge_model_id"] = actual_judge
    for bucket in ("native_score", "adapter_metadata"):
        if conflict in (bucket, "both"):
            row[bucket]["effective_judge_model_id"] = "rebound-judge-api"
    ev_path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    digest = _write_inventory(p)
    assert verify_private_proof(p, expected_proof_id=digest) == digest

    if conflict == "none":
        explained = explain_private_proof(p, expected_proof_id=digest)
        assert explained.score_status == "verified"
        assert explained.effective_judge_model_id == actual_judge
    else:
        with pytest.raises(BenchEvalError, match="disagrees"):
            explain_private_proof(p, expected_proof_id=digest)

    # Protocol diff surfaces effective_judge_model_id changes even when logical judge matches.
    if conflict == "both":
        ev_orig = tmp_path / "orig.jsonl"
        orig_row = json.loads(ev_path.read_text(encoding="utf-8"))
        orig_row["run_id"] = "run-r2-03-orig"
        orig_row["native_score"]["effective_judge_model_id"] = actual_judge
        orig_row["adapter_metadata"]["effective_judge_model_id"] = actual_judge
        ev_orig.write_text(json.dumps(orig_row) + "\n", encoding="utf-8")
        diff_dto = OperatorOperations().protocol_diff(ev_orig, ev_path)
        by_field = {d["field"]: d for d in diff_dto.diffs}
        assert by_field["judge_model_id"]["status"] == "equal"
        assert by_field["effective_judge_model_id"]["status"] == "changed"
        assert by_field["effective_judge_model_id"]["left_value"] == actual_judge
        assert by_field["effective_judge_model_id"]["right_value"] == "rebound-judge-api"
