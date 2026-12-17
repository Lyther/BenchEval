"""RED contracts for durable live-run ``passed`` registration.

``passed`` is a proof-bearing status, not a synonym for "the JSONL parsed".
Non-passed lifecycle rows retain the existing permissive registration contract.

SUBSTITUTE_JUSTIFICATION
- substitute: ``_native_terminal_bench_record``/``_native_bfcl_record`` and the
  temporary native-verifier JSON/evidence JSONL files constructed by this module
- replaces: a real Terminal-Bench Harbor run, a real BFCL generate → evaluate
  lifecycle, their native verifier artifacts, and the evidence records emitted
  by the control-plane executor
- necessity: the assertions require deterministic identity mismatches and an
  infrastructure-failure-only row; a charged live run cannot safely guarantee
  those exact proof states on demand
- real-option: the provisioned dev-box Terminal-Bench pilot with Docker,
  Harbor, runtime/provider credentials, and native task images; it cannot
  deterministically manufacture every negative registration state
- proof-limit: proves only local ``evidence register --status passed``
  qualification, identity binding, and no-append failure behavior; it does not
  prove Harbor execution, verifier correctness, provider auth, or readiness
- real-proof: retained Terminal-Bench proofs
  ``sha256:fca2295d6844e4dda99799527561985885a90b59e01c865082510eaa63d90c06``
  (codex-cli) and
  ``sha256:afe6f655f7c3f4f940c83703a7c2f5231ae9a87fd998803fdf92ed04967b9592``
  (claude-code); registered BFCL passed run
  ``run-20260824-045622-854659-a46ae44d``. This module still does not prove
  those live harnesses; it only gates ``evidence register --status passed``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.cli import main
from bencheval.evidence import EvidenceRecord

_CREATED_AT = datetime(2026, 8, 18, 8, 0, tzinfo=UTC)


def _native_terminal_bench_record(
    verifier_path: Path,
    **overrides: object,
) -> EvidenceRecord:
    values: dict[str, object] = {
        "run_id": "tb-live-run",
        "task_id": "terminal-bench/fix-git",
        "model_id": "kimi-k2.7-code",
        "execution_profile": "E2",
        "backend": "harbor",
        "primary_pass": True,
        "partial_score": 1.0,
        "cost_usd": 0.01,
        "latency_sec": 12.0,
        "artifact_paths": [str(verifier_path.resolve())],
        "verifier_log_path": str(verifier_path.resolve()),
        "created_at": _CREATED_AT,
        "benchmark_id": "terminal-bench",
        "benchmark_version": "terminal-bench@2.1",
        "slice_id": "smoke-5",
        "adapter_id": "terminal-bench-harbor",
        "harness_kind": "harbor",
        "harness_version": "harbor@0.1.0",
        "runtime_id": "codex-cli",
        "runtime_version": "codex-cli@1.0.0",
        "runtime_kind": "cli_agent",
        "runtime_config_hash": "sha256:runtime-config",
        "provider_id": "bytellm",
        "provider_config_hash": "sha256:provider-config",
        "instance_id": "fix-git",
        "interpretation_label": "adapter_smoke",
        "verifier_integrity_label": "native",
        "attempt_validity": "valid",
        "counts_toward_pass_at_k": True,
        "adapter_metadata": {
            "producer_package_version": "0.0.0",
            "producer_content_sha256": (
                "sha256:1111111111111111111111111111111111111111111111111111111111111111"
            ),
        },
    }
    values.update(overrides)
    return EvidenceRecord(**values)


_TB_SMOKE5_IDS = (
    "fix-git",
    "overfull-hbox",
    "cobol-modernization",
    "modernize-scientific-stack",
    "log-summary-date-ranges",
)
_BFCL_SMOKE5_IDS = (
    "simple_python",
    "irrelevance",
    "parallel",
    "multiple",
    "parallel_multiple",
)


def _write_evidence(path: Path, *records: EvidenceRecord) -> None:
    path.write_text(
        "".join(record.model_dump_json() + "\n" for record in records),
        encoding="utf-8",
    )


def _register_passed(
    *,
    manifest: Path,
    evidence: Path | None,
    include_identity: bool = True,
    allow_missing: bool = False,
    run_id: str = "tb-live-run",
    model_id: str = "kimi-k2.7-code",
    runtime_id: str | None = "codex-cli",
    benchmark: str = "terminal-bench",
    slice_id: str = "smoke-5",
) -> int:
    argv = [
        "evidence",
        "register",
        "--run-id",
        run_id,
        "--model",
        model_id,
        "--status",
        "passed",
        "--host",
        "dev-box",
        "--manifest-path",
        str(manifest),
    ]
    if runtime_id is not None:
        argv.extend(["--runtime", runtime_id])
    if include_identity:
        argv.extend(["--benchmark", benchmark, "--slice", slice_id])
    if evidence is not None:
        argv.extend(["--evidence", str(evidence)])
    if allow_missing:
        argv.append("--allow-missing-artifacts")
    return main(argv)


def test_passed_registration_rejects_infrastructure_failure_only_evidence(
    tmp_path: Path,
) -> None:
    verifier = tmp_path / "native-verifier.json"
    verifier.write_text('{"resolved": false}\n', encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    _write_evidence(
        evidence,
        _native_terminal_bench_record(
            verifier,
            primary_pass=False,
            partial_score=0.0,
            failure_class="runtime_launch_failure",
            failure_labels=["runtime_launch_failure"],
            attempt_validity="invalid",
            counts_toward_pass_at_k=False,
        ),
    )
    manifest = tmp_path / "runs.jsonl"

    code = _register_passed(manifest=manifest, evidence=evidence)

    assert code == 1
    assert not manifest.exists()


@pytest.mark.parametrize(
    "record_override",
    [
        pytest.param({"run_id": "other-run"}, id="run-id"),
        pytest.param({"model_id": "other-model"}, id="model"),
        pytest.param({"benchmark_id": "hle"}, id="benchmark"),
        pytest.param({"slice_id": "other-slice"}, id="slice"),
        pytest.param({"runtime_id": "claude-code"}, id="runtime"),
    ],
)
def test_passed_registration_binds_cli_identity_to_evidence(
    tmp_path: Path,
    record_override: dict[str, object],
) -> None:
    verifier = tmp_path / "native-verifier.json"
    verifier.write_text('{"resolved": true}\n', encoding="utf-8")
    valid_evidence = tmp_path / "valid-evidence.jsonl"
    _write_evidence(
        valid_evidence,
        *(
            _native_terminal_bench_record(
                verifier,
                task_id=f"terminal-bench/{iid}",
                instance_id=iid,
            )
            for iid in _TB_SMOKE5_IDS
        ),
    )
    valid_manifest = tmp_path / "valid-runs.jsonl"

    # Anti-cheat control: the implementation must qualify a real native slice;
    # rejecting every passed registration cannot satisfy this contract.
    valid_code = _register_passed(manifest=valid_manifest, evidence=valid_evidence)
    assert valid_code == 0
    assert valid_manifest.is_file()

    evidence = tmp_path / "evidence.jsonl"
    _write_evidence(
        evidence,
        *(
            _native_terminal_bench_record(
                verifier,
                task_id=f"terminal-bench/{iid}",
                instance_id=iid,
                **record_override,
            )
            for iid in _TB_SMOKE5_IDS
        ),
    )
    manifest = tmp_path / "runs.jsonl"

    code = _register_passed(manifest=manifest, evidence=evidence)

    assert code == 1
    assert not manifest.exists()


def test_passed_registration_requires_explicit_benchmark_and_slice(tmp_path: Path) -> None:
    verifier = tmp_path / "native-verifier.json"
    verifier.write_text('{"resolved": true}\n', encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    _write_evidence(evidence, _native_terminal_bench_record(verifier))
    manifest = tmp_path / "runs.jsonl"

    code = _register_passed(
        manifest=manifest,
        evidence=evidence,
        include_identity=False,
    )

    assert code == 1
    assert not manifest.exists()


def test_passed_registration_cannot_bypass_evidence_with_dev_flag(tmp_path: Path) -> None:
    manifest = tmp_path / "runs.jsonl"

    code = _register_passed(
        manifest=manifest,
        evidence=tmp_path / "missing.jsonl",
        allow_missing=True,
    )

    assert code == 1
    assert not manifest.exists()


def _native_bfcl_record(score_path: Path, **overrides: object) -> EvidenceRecord:
    """bfcl-v4 row modeled on the registered live run's evidence shape."""
    values: dict[str, object] = {
        "run_id": "bfcl-live-run",
        "task_id": "irrelevance",
        "model_id": "gpt-5.2-2025-12-11",
        "execution_profile": "E1",
        "backend": "inspect",
        "primary_pass": True,
        "partial_score": 1.0,
        "cost_usd": 0.0,
        "latency_sec": 60.0,
        "artifact_paths": [str(score_path.resolve())],
        "verifier_log_path": str(score_path.resolve()),
        "created_at": _CREATED_AT,
        "benchmark_id": "bfcl-v4",
        "benchmark_version": "bfcl-v4@bfcl-eval-2026.3.23+data-79bb46df7e8c7d7b",
        "slice_id": "smoke-5",
        "adapter_id": "bfcl",
        "harness_kind": "bfcl-native",
        "harness_version": "bfcl-eval@2026.3.23",
        "provider_id": "bytellm",
        "provider_config_hash": "sha256:provider-config",
        "instance_id": "irrelevance",
        "interpretation_label": "diagnostic",
        "verifier_integrity_label": "native",
        "attempt_validity": "valid",
        "counts_toward_pass_at_k": True,
        "adapter_metadata": {
            "producer_package_version": "0.0.0",
            "producer_content_sha256": (
                "sha256:1111111111111111111111111111111111111111111111111111111111111111"
            ),
        },
    }
    values.update(overrides)
    return EvidenceRecord(**values)


def test_passed_registration_rejects_diagnostic_bfcl_row_on_executable_benchmark(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The diagnostic-interpretation disqualifier is the ONLY barrier for bfcl.

    bfcl-v4 is now catalog-executable, so the executable re-check no longer
    stops a diagnostic bfcl row; only the diagnostic label disqualifier in
    ``live_proof._row_disqualifiers`` keeps it from registering ``passed``.
    """
    score = tmp_path / "BFCL_v4_irrelevance_score.json"
    score.write_text('{"accuracy": 1.0, "correct_count": 1, "total_count": 1}\n', encoding="utf-8")

    # Anti-cheat control: the same full smoke-5 slice without the diagnostic label
    # must qualify — rejecting every bfcl passed registration cannot satisfy this.
    valid_evidence = tmp_path / "valid-evidence.jsonl"
    _write_evidence(
        valid_evidence,
        *(
            _native_bfcl_record(
                score,
                task_id=cat,
                instance_id=cat,
                interpretation_label="adapter_smoke",
            )
            for cat in _BFCL_SMOKE5_IDS
        ),
    )
    valid_manifest = tmp_path / "valid-runs.jsonl"
    valid_code = _register_passed(
        manifest=valid_manifest,
        evidence=valid_evidence,
        run_id="bfcl-live-run",
        model_id="gpt-5.2-2025-12-11",
        runtime_id=None,
        benchmark="bfcl-v4",
        slice_id="smoke-5",
    )
    assert valid_code == 0
    assert valid_manifest.is_file()

    evidence = tmp_path / "evidence.jsonl"
    _write_evidence(
        evidence,
        *(_native_bfcl_record(score, task_id=cat, instance_id=cat) for cat in _BFCL_SMOKE5_IDS),
    )
    manifest = tmp_path / "runs.jsonl"

    code = _register_passed(
        manifest=manifest,
        evidence=evidence,
        run_id="bfcl-live-run",
        model_id="gpt-5.2-2025-12-11",
        runtime_id=None,
        benchmark="bfcl-v4",
        slice_id="smoke-5",
    )

    assert code == 1
    assert not manifest.exists()
    assert "diagnostic-interpretation" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("submitted_ids", "expected_code"),
    [
        pytest.param(("fix-git",), 1, id="one-of-five-missing"),
        pytest.param(_TB_SMOKE5_IDS, 0, id="all-five-planned"),
        pytest.param(
            (*_TB_SMOKE5_IDS[:4], "unplanned-extra-task"),
            1,
            id="five-distinct-one-outside-plan",
        ),
        pytest.param(
            (*_TB_SMOKE5_IDS[:4], "fix-git"),
            1,
            id="five-rows-one-duplicate",
        ),
    ],
)
def test_sv0_cli_passed_registration_checks_exact_planned_population(
    tmp_path: Path,
    submitted_ids: tuple[str, ...],
    expected_code: int,
) -> None:
    verifier = tmp_path / "native-verifier.json"
    verifier.write_text('{"resolved": true}\n', encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    _write_evidence(
        evidence,
        *(
            _native_terminal_bench_record(
                verifier,
                task_id=f"terminal-bench/{iid}",
                instance_id=iid,
            )
            for iid in submitted_ids
        ),
    )
    manifest = tmp_path / "runs.jsonl"
    # Seed an existing non-passed record so refusal must preserve existing bytes.
    seed_code = main(
        [
            "evidence",
            "register",
            "--run-id",
            "tb-live-run",
            "--model",
            "kimi-k2.7-code",
            "--benchmark",
            "terminal-bench",
            "--slice",
            "smoke-5",
            "--runtime",
            "codex-cli",
            "--status",
            "running",
            "--host",
            "dev-box",
            "--manifest-path",
            str(manifest),
        ],
    )
    assert seed_code == 0
    before_bytes = manifest.read_bytes()

    code = _register_passed(manifest=manifest, evidence=evidence)
    assert code == expected_code
    if expected_code == 1:
        assert manifest.read_bytes() == before_bytes
    else:
        assert manifest.read_bytes() != before_bytes


def test_sv0_cli_passed_registration_validates_bound_aggregate_slot_count(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "gpqa-official-log.json"
    log_path.write_text('{"results": {}}\n', encoding="utf-8")
    base_kwargs: dict[str, object] = {
        "run_id": "gpqa-run",
        "task_id": "gpqa-diamond-smoke-aggregate",
        "instance_id": "gpqa-diamond-smoke-aggregate",
        "model_id": "kimi-k2.7-code",
        "execution_profile": "E3",
        "backend": "inspect",
        "primary_pass": True,
        "partial_score": 1.0,
        "cost_usd": 0.0,
        "latency_sec": 10.0,
        "artifact_paths": [str(log_path.resolve())],
        "verifier_log_path": str(log_path.resolve()),
        "created_at": _CREATED_AT,
        "benchmark_id": "gpqa-diamond",
        "benchmark_version": "gpqa-diamond@inspect-evals-0.8.0+eval-2-B+csv-41d1213cd7a49986",
        "slice_id": "smoke",
        "adapter_id": "gpqa",
        "harness_kind": "inspect-evals",
        "harness_version": "inspect-evals@0.8.0",
        "provider_id": "bytellm",
        "provider_config_hash": "sha256:provider-config",
        "interpretation_label": "adapter_smoke",
        "verifier_integrity_label": "native",
        "attempt_validity": "valid",
        "counts_toward_pass_at_k": True,
        "adapter_metadata": {
            "evidence_shape": "aggregate_slice",
            "producer_content_sha256": "sha256:" + ("1" * 64),
        },
    }

    valid_ev = tmp_path / "gpqa-valid.jsonl"
    _write_evidence(
        valid_ev,
        EvidenceRecord(**base_kwargs, native_score={"planned_sample_slots": 2, "accuracy": 1.0}),
    )
    assert (
        _register_passed(
            manifest=tmp_path / "valid-runs.jsonl",
            evidence=valid_ev,
            run_id="gpqa-run",
            model_id="kimi-k2.7-code",
            runtime_id=None,
            benchmark="gpqa-diamond",
            slice_id="smoke",
        )
        == 0
    )

    bad_ev = tmp_path / "gpqa-bad-slots.jsonl"
    _write_evidence(
        bad_ev,
        EvidenceRecord(**base_kwargs, native_score={"planned_sample_slots": 1, "accuracy": 1.0}),
    )
    bad_manifest = tmp_path / "bad-runs.jsonl"
    assert (
        _register_passed(
            manifest=bad_manifest,
            evidence=bad_ev,
            run_id="gpqa-run",
            model_id="kimi-k2.7-code",
            runtime_id=None,
            benchmark="gpqa-diamond",
            slice_id="smoke",
        )
        == 1
    )
    assert not bad_manifest.exists()


@pytest.mark.parametrize("entry", ["cli", "console"])
@pytest.mark.parametrize(
    ("case", "change", "should_pass"),
    [
        ("complete", {}, True),
        (
            "wrong-answer",
            {"primary_pass": False, "partial_score": 0.0, "failure_class": "model_wrong_solution"},
            True,
        ),
        ("wrong-adapter", {"adapter_id": "gpqa"}, False),
        ("wrong-harness", {"harness_kind": "inspect-evals"}, False),
        ("wrong-provider", {"provider_id": "ollama-cloud"}, False),
        ("extra-agent", {"agent_id": "terminus-2"}, False),
    ],
)
def test_sv0_registration_enforces_complete_plan_identity_matching_proof_export(
    tmp_path: Path,
    entry: str,
    case: str,
    change: dict[str, object],
    should_pass: bool,
) -> None:
    """F-SV0-01: registration and complete proof export must enforce identical plan axes."""
    from bencheval.application import OperatorOperations
    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.exceptions import BenchEvalError
    from bencheval.live_run_manifest import LiveRunRecord, append_live_run, read_live_runs
    from bencheval.proof_bundle import export_private_proof

    plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="smoke-5",
        model_id="kimi-k2.7-code",
        runtime_id="codex-cli",
    )
    planned = [item.instance_id for item in plan.instances]
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    rows: list[EvidenceRecord] = []
    for idx, task in enumerate(planned):
        artifact = raw / task / "result.json"
        artifact.parent.mkdir()
        kwargs: dict[str, object] = {"task_id": task, "instance_id": task}
        if idx == len(planned) - 1:
            kwargs.update(change)
        row = _native_terminal_bench_record(artifact, **kwargs)
        artifact.write_text(
            '{"resolved": true}\n' if row.primary_pass else '{"resolved": false}\n',
            encoding="utf-8",
        )
        rows.append(row)

    ev_path = tmp_path / "evidence.jsonl"
    _write_evidence(ev_path, *rows)
    manifest = tmp_path / "runs.jsonl"
    first = rows[0]
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=first.run_id,
            model_id=first.model_id,
            host="dev-box",
            benchmark=plan.benchmark_id,
            slice_id=plan.slice_id,
            runtime=plan.runtime_id,
            status="registered",
            generated_at=first.created_at,
        ),
    )
    before = manifest.read_bytes()

    if entry == "cli":
        accepted = _register_passed(manifest=manifest, evidence=ev_path) == 0
    else:
        try:
            OperatorOperations().register(
                status="passed",
                run_id=first.run_id,
                model_id=first.model_id,
                host="dev-box",
                benchmark_id=plan.benchmark_id,
                slice_id=plan.slice_id,
                runtime_id=plan.runtime_id,
                evidence_path=ev_path,
                manifest_path=manifest,
            )
        except BenchEvalError:
            accepted = False
        else:
            accepted = True

    if not should_pass:
        assert not accepted, f"{entry} unexpectedly accepted {case}"
        assert manifest.read_bytes() == before
        return

    assert accepted, f"{entry} unexpectedly rejected {case}"
    assert [row.status for row in read_live_runs(manifest)] == ["registered", "passed"]
    exported = export_private_proof(
        run_id=first.run_id,
        evidence_path=ev_path,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=tmp_path / "proof",
    )
    assert exported.classification == "complete"


@pytest.mark.parametrize("entry", ["cli", "console"])
def test_sv02_passed_registration_canonicalizes_benchmark_alias_for_proof_export(
    tmp_path: Path,
    entry: str,
) -> None:
    """Reviewer F5: alias 't-bench' canonicalizes to 'terminal-bench' so proof export passes."""
    from bencheval.application import OperatorOperations
    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.live_run_manifest import LiveRunRecord, append_live_run, read_live_runs
    from bencheval.proof_bundle import export_private_proof

    plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="smoke-5",
        runtime_id="codex-cli",
        model_id="kimi-k2.7-code",
    )
    planned = [item.instance_id for item in plan.instances]
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "run-plan.json").write_text(plan.model_dump_json() + "\n", encoding="utf-8")
    rows: list[EvidenceRecord] = []
    for task in planned:
        artifact = raw / task / "result.json"
        artifact.parent.mkdir()
        row = _native_terminal_bench_record(
            artifact,
            run_id=f"run-sv02-alias-{entry}",
            task_id=task,
            instance_id=task,
        )
        artifact.write_text('{"resolved": true}\n', encoding="utf-8")
        rows.append(row)
    ev_path = tmp_path / f"ev-alias-{entry}.jsonl"
    _write_evidence(ev_path, *rows)

    first = rows[0]
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id=first.run_id,
            host="dev-box",
            benchmark="terminal-bench",
            model_id=first.model_id,
            slice_id=plan.slice_id,
            runtime=plan.runtime_id,
            status="registered",
            generated_at=first.created_at,
        ),
    )

    if entry == "cli":
        rc = main(
            [
                "evidence",
                "register",
                "--run-id",
                first.run_id,
                "--benchmark",
                "t-bench",
                "--slice",
                plan.slice_id,
                "--model",
                first.model_id,
                "--runtime",
                plan.runtime_id or "",
                "--status",
                "passed",
                "--evidence",
                str(ev_path),
                "--manifest",
                str(manifest),
            ]
        )
        assert rc == 0
    else:
        OperatorOperations().register(
            status="passed",
            run_id=first.run_id,
            model_id=first.model_id,
            host="dev-box",
            benchmark_id="t-bench",
            slice_id=plan.slice_id,
            runtime_id=plan.runtime_id,
            evidence_path=ev_path,
            manifest_path=manifest,
        )

    persisted = read_live_runs(manifest)
    assert persisted[-1].status == "passed"
    assert persisted[-1].benchmark == "terminal-bench"
    exported = export_private_proof(
        run_id=first.run_id,
        evidence_path=ev_path,
        artifacts_dir=raw,
        manifest_path=manifest,
        output_dir=tmp_path / f"proof-alias-{entry}",
    )
    assert exported.classification == "complete"
