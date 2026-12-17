"""Deterministic contracts for the optional local operator console.

SUBSTITUTE_JUSTIFICATION
- substitute: ``asgi_ok`` in ``test_capability_middleware_exchanges_cookie_and_rejects_remote``
- replaces: NiceGUI's downstream ASGI application after the BenchEval middleware boundary
- necessity: the assertion must deterministically observe whether a request reaches the downstream
  app without starting a network server; a live browser/server journey separately exercises NiceGUI
- real-option: the real server cannot expose a deterministic downstream-call counter
- proof-limit: this test does not prove NiceGUI rendering, browser cookie behavior, or WebSocket use
- real-proof: ``bencheval ui --no-open`` plus the browser acceptance scenario in the feature handoff

SUBSTITUTE_JUSTIFICATION
- substitute: locally constructed EvidenceRecord in the report and warehouse tests
- replaces: charged benchmark execution needed to create an evidence row
- necessity: exclusive report output handling needs deterministic valid input without provider cost
- real-option: a live benchmark is charged and would test the harness rather than exclusive output
- proof-limit: this test does not prove a benchmark harness or live evidence provenance
- real-proof: registered Tier-1 proofs documented in ``docs/ops/dev-box-pilot.md``

SUBSTITUTE_JUSTIFICATION
- substitute: per-instance ``proofs`` and ``runs`` method replacements in
  ``test_diagnostic_proof_does_not_claim_tier1``
- replaces: the permanent local proof index and append-only run manifest readers
- necessity: the classification needs a deterministic demoted diagnostic proof without mutating
  the operator's permanent proof store or live-run history
- real-option: the current operator store has such a SWE proof, but it is machine-local and cannot
  be safely added or removed by a portable regression
- proof-limit: proves readiness-state mapping only, not proof integrity or live qualification
- real-proof: the real local proof/readiness inventory exercised by the independent review
"""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations, PlanRequestDTO, ProofViewDTO
from bencheval.cli import main
from bencheval.evidence import EvidenceRecord
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.proof_bundle import list_private_proofs
from bencheval.ui.security import LoopbackCapabilityMiddleware


def test_core_import_does_not_load_nicegui() -> None:
    script = "import bencheval,sys;print('nicegui' in sys.modules)"
    result = __import__("subprocess").run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    assert result.stdout.strip() == "False"


def test_catalog_and_plan_use_real_registries() -> None:
    operations = OperatorOperations()
    catalog = operations.catalog()
    assert catalog.benchmark_count == 11
    assert catalog.executable_count == 5
    assert any(item.id == "momo" and item.status == "scaffold" for item in catalog.items)

    request = PlanRequestDTO(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        model_id="gpt-5.4-2026-03-05",
        provider_id="bytellm",
    )
    first = operations.plan(request)
    second = operations.plan(request)
    assert first.fingerprint == second.fingerprint
    assert first.instance_count == 2
    assert first.adapter_id == "gpqa"


def test_plan_preserves_cli_diagnostic_admission_boundary() -> None:
    operations = OperatorOperations()
    with pytest.raises(BenchEvalError, match="only valid for a demoted"):
        operations.plan(
            PlanRequestDTO(
                benchmark_id="gpqa-diamond",
                slice_id="smoke",
                model_id="gpt-5.4-2026-03-05",
                diagnostic=True,
            ),
        )
    with pytest.raises(BenchEvalError, match="no wired diagnostic lifecycle"):
        operations.plan(
            PlanRequestDTO(
                benchmark_id="cybergym",
                slice_id="smoke-5",
                model_id="gpt-5.4-2026-03-05",
                diagnostic=True,
            ),
        )
    diagnostic = operations.plan(
        PlanRequestDTO(
            benchmark_id="swe-bench-verified",
            slice_id="swe-bench-verified-diagnostic-1",
            model_id="gpt-5.4-2026-03-05",
            runtime_id="codex-cli",
            diagnostic=True,
        ),
    )
    assert diagnostic.diagnostic is True
    assert diagnostic.executable is False


def test_catalog_page_filters_and_binds_cursor_to_source() -> None:
    operations = OperatorOperations()
    first = operations.catalog_page(kind="benchmark", query="swe", limit=1)
    assert len(first.items) == 1
    assert first.next_cursor is not None
    second = operations.catalog_page(
        kind="benchmark",
        query="swe",
        cursor=first.next_cursor,
        limit=1,
    )
    assert second.items[0].id != first.items[0].id
    with pytest.raises(BenchEvalError, match="refresh required"):
        operations.catalog_page(kind="benchmark", query="gpqa", cursor=first.next_cursor, limit=1)


def test_report_is_exclusive_and_real(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence.jsonl"
    record = EvidenceRecord(
        run_id="run-test",
        task_id="task-1",
        model_id="gpt-5.4-2026-03-05",
        backend="inspect",
        execution_profile="E3",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=1.0,
        verifier_log_path=None,
        failure_labels=[],
        created_at=datetime.now(tz=UTC),
    )
    evidence.write_text(record.model_dump_json() + "\n", encoding="utf-8")
    output = tmp_path / "report.md"
    result = OperatorOperations().report(evidence, output)
    assert result.path == str(output.resolve())
    assert result.sha256.startswith("sha256:")
    assert "# BenchEval Evidence Report" in output.read_text(encoding="utf-8")
    with pytest.raises(BenchEvalError, match="exclusive output"):
        OperatorOperations().report(evidence, output)


def test_parquet_directory_is_returned_as_a_bounded_artifact(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence.jsonl"
    record = EvidenceRecord(
        run_id="run-test",
        task_id="task-1",
        model_id="gpt-5.4-2026-03-05",
        backend="inspect",
        execution_profile="E3",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=1.0,
        verifier_log_path=None,
        failure_labels=[],
        created_at=datetime.now(tz=UTC),
    )
    evidence.write_text(record.model_dump_json() + "\n", encoding="utf-8")
    result = OperatorOperations().warehouse(evidence, tmp_path / "parquet", fmt="parquet")
    assert Path(result.path).is_dir()
    assert result.size > 0
    assert result.sha256.startswith("sha256:")
    with pytest.raises(BenchEvalError, match="empty or missing"):
        OperatorOperations().warehouse(evidence, tmp_path / "parquet", fmt="parquet")

    redirected = tmp_path / "redirected"
    redirected.mkdir()
    symlink_output = tmp_path / "warehouse-link"
    symlink_output.symlink_to(redirected, target_is_directory=True)
    with pytest.raises(BenchEvalError, match="symlink"):
        OperatorOperations().warehouse(evidence, symlink_output, fmt="parquet")

    ancestor_target = tmp_path / "ancestor-target"
    ancestor_target.mkdir()
    ancestor_link = tmp_path / "ancestor-link"
    ancestor_link.symlink_to(ancestor_target, target_is_directory=True)
    with pytest.raises(BenchEvalError, match="symlink"):
        OperatorOperations().warehouse(
            evidence,
            ancestor_link / "warehouse",
            fmt="parquet",
        )


def test_run_detail_projects_history_evidence_and_qualification(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence.jsonl"
    record = EvidenceRecord(
        run_id="run-detail",
        task_id="task-1",
        model_id="gpt-5.4-2026-03-05",
        backend="inspect",
        execution_profile="E3",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=1.0,
        verifier_log_path=None,
        failure_labels=[],
        artifact_paths=["official.json"],
        created_at=datetime.now(tz=UTC),
    )
    evidence.write_text(record.model_dump_json() + "\n", encoding="utf-8")
    manifest = tmp_path / "runs.jsonl"
    append_live_run(
        manifest,
        LiveRunRecord(
            run_id="run-detail",
            host="local-test",
            model_id=record.model_id,
            status="completed",
            evidence_path=str(evidence),
            generated_at=datetime.now(tz=UTC),
        ),
    )
    detail = OperatorOperations().run_detail("run-detail", manifest)
    assert detail.summary.status == "completed"
    assert detail.history[0]["status"] == "completed"
    assert detail.evidence[0].artifacts == ("official.json",)
    assert detail.qualification is not None


def test_qualification_uses_slice_population_not_candidate_rows(tmp_path: Path) -> None:
    artifact = tmp_path / "result.json"
    artifact.write_text("official\n", encoding="utf-8")
    evidence = tmp_path / "partial.jsonl"
    record = EvidenceRecord(
        run_id="lane-run",
        task_id="fix-git",
        model_id="kimi-k2.7-code",
        execution_profile="E2",
        backend="harbor",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        latency_sec=1.0,
        artifact_paths=[str(artifact)],
        verifier_log_path=str(artifact),
        created_at=datetime.now(tz=UTC),
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1",
        slice_id="smoke-5",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.17.1",
        runtime_id="codex-cli",
        runtime_version="0.148.0",
        runtime_config_hash="sha256:test",
        provider_id="bytellm",
        provider_config_hash="sha256:provider",
        instance_id="fix-git",
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        attempt_validity="valid",
        counts_toward_pass_at_k=True,
        adapter_metadata={
            "producer_content_sha256": "sha256:" + ("a" * 64),
        },
    )
    evidence.write_text(record.model_dump_json() + "\n", encoding="utf-8")
    qualification = OperatorOperations().qualify(evidence)
    assert not qualification.ok
    assert any("expected" in reason or "population" in reason for reason in qualification.reasons)
    with pytest.raises(BenchEvalError, match="not live-proof qualified"):
        OperatorOperations().register(
            run_id=record.run_id,
            model_id=record.model_id,
            status="passed",
            benchmark_id="terminal-bench",
            slice_id="smoke-5",
            runtime_id="codex-cli",
            evidence_path=evidence,
            manifest_path=tmp_path / "runs.jsonl",
        )


@pytest.mark.parametrize(
    ("submitted_ids", "should_pass"),
    [
        pytest.param(("fix-git",), False, id="one-of-five"),
        pytest.param(
            (
                "fix-git",
                "overfull-hbox",
                "cobol-modernization",
                "modernize-scientific-stack",
                "log-summary-date-ranges",
            ),
            True,
            id="all-five-planned",
        ),
        pytest.param(
            (
                "fix-git",
                "overfull-hbox",
                "cobol-modernization",
                "modernize-scientific-stack",
                "unplanned-substituted-task",
            ),
            False,
            id="five-distinct-one-outside-plan",
        ),
        pytest.param(
            (
                "fix-git",
                "overfull-hbox",
                "cobol-modernization",
                "modernize-scientific-stack",
                "fix-git",
            ),
            False,
            id="five-rows-one-duplicate",
        ),
    ],
)
def test_sv0_console_registration_checks_exact_planned_population(
    tmp_path: Path,
    submitted_ids: tuple[str, ...],
    should_pass: bool,
) -> None:
    artifact = tmp_path / "result.json"
    artifact.write_text("official\n", encoding="utf-8")
    evidence = tmp_path / "evidence.jsonl"
    rows = [
        EvidenceRecord(
            run_id="sv0-console-run",
            task_id=f"terminal-bench/{iid}",
            model_id="kimi-k2.7-code",
            execution_profile="E2",
            backend="harbor",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=1.0,
            artifact_paths=[str(artifact)],
            verifier_log_path=str(artifact),
            created_at=datetime.now(tz=UTC),
            benchmark_id="terminal-bench",
            benchmark_version="terminal-bench@2.1",
            slice_id="smoke-5",
            adapter_id="terminal-bench-harbor",
            harness_kind="harbor",
            harness_version="harbor@0.17.1",
            runtime_id="codex-cli",
            runtime_version="0.148.0",
            runtime_config_hash="sha256:test",
            provider_id="bytellm",
            provider_config_hash="sha256:provider",
            instance_id=iid,
            interpretation_label="adapter_smoke",
            verifier_integrity_label="native",
            attempt_validity="valid",
            counts_toward_pass_at_k=True,
            adapter_metadata={"producer_content_sha256": "sha256:" + ("a" * 64)},
        )
        for iid in submitted_ids
    ]
    evidence.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
    ops = OperatorOperations()
    qual = ops.qualify(evidence)
    assert qual.ok is should_pass

    manifest = tmp_path / "runs.jsonl"
    ops.register(
        run_id="sv0-console-run",
        model_id="kimi-k2.7-code",
        status="running",
        benchmark_id="terminal-bench",
        slice_id="smoke-5",
        runtime_id="codex-cli",
        manifest_path=manifest,
    )
    before_bytes = manifest.read_bytes()
    if should_pass:
        summary = ops.register(
            run_id="sv0-console-run",
            model_id="kimi-k2.7-code",
            status="passed",
            benchmark_id="terminal-bench",
            slice_id="smoke-5",
            runtime_id="codex-cli",
            evidence_path=evidence,
            manifest_path=manifest,
        )
        assert summary.status == "passed"
    else:
        with pytest.raises(BenchEvalError, match="not live-proof qualified"):
            ops.register(
                run_id="sv0-console-run",
                model_id="kimi-k2.7-code",
                status="passed",
                benchmark_id="terminal-bench",
                slice_id="smoke-5",
                runtime_id="codex-cli",
                evidence_path=evidence,
                manifest_path=manifest,
            )
        assert manifest.read_bytes() == before_bytes


def _asgi_scope(*, host: str, query: bytes = b"", cookie: str = "") -> dict[str, object]:
    headers = [(b"host", host.encode())]
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    return {
        "type": "http",
        "method": "GET",
        "path": "/",
        "query_string": query,
        "headers": headers,
        "client": ("127.0.0.1", 51000),
    }


def test_capability_middleware_exchanges_cookie_and_rejects_remote() -> None:
    reached: list[bool] = []

    async def asgi_ok(scope, receive, send) -> None:
        reached.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def request(scope: dict[str, object]) -> list[dict[str, object]]:
        sent: list[dict[str, object]] = []

        async def send(message: dict[str, object]) -> None:
            sent.append(message)

        middleware = LoopbackCapabilityMiddleware(asgi_ok, capability="secret", port=8090)
        await middleware(scope, receive, send)
        return sent

    exchange = asyncio.run(request(_asgi_scope(host="127.0.0.1:8090", query=b"cap=secret")))
    assert exchange[0]["status"] == 200
    cookie_header = dict(exchange[0]["headers"])[b"set-cookie"].decode()
    assert "HttpOnly" in cookie_header and "SameSite=Strict" in cookie_header
    assert b"history.replaceState" in exchange[1]["body"]
    assert reached == []

    authorized = asyncio.run(
        request(_asgi_scope(host="127.0.0.1:8090", cookie="bencheval_ui=secret")),
    )
    assert authorized[0]["status"] == 200
    assert reached == [True]

    malformed_host = _asgi_scope(
        host="127.0.0.1:99999",
        cookie="bencheval_ui=secret",
    )
    malformed = asyncio.run(request(malformed_host))
    assert malformed[0]["status"] == 403

    for hostile_host in ("[::1", "[gggg]"):
        malformed_bracket = _asgi_scope(
            host=hostile_host,
            cookie="bencheval_ui=secret",
        )
        rejected_bracket = asyncio.run(request(malformed_bracket))
        assert rejected_bracket[0]["status"] == 403

    malformed_origin = _asgi_scope(
        host="127.0.0.1:8090",
        cookie="bencheval_ui=secret",
    )
    malformed_origin["headers"].append((b"origin", b"http://127.0.0.1:99999"))
    rejected_origin = asyncio.run(request(malformed_origin))
    assert rejected_origin[0]["status"] == 403

    for hostile_origin in (b"http://[::1", b"http://[gggg]"):
        malformed_bracket_origin = _asgi_scope(
            host="127.0.0.1:8090",
            cookie="bencheval_ui=secret",
        )
        malformed_bracket_origin["headers"].append((b"origin", hostile_origin))
        rejected_bracket_origin = asyncio.run(request(malformed_bracket_origin))
        assert rejected_bracket_origin[0]["status"] == 403

    denied = asyncio.run(request(_asgi_scope(host="attacker.invalid:8090")))
    assert denied[0]["status"] == 403
    assert reached == [True]

    forwarded = _asgi_scope(host="127.0.0.1:8090", cookie="bencheval_ui=secret")
    forwarded["headers"].append((b"x-forwarded-host", b"attacker.invalid"))
    rejected_proxy = asyncio.run(request(forwarded))
    assert rejected_proxy[0]["status"] == 403
    assert reached == [True]


def test_ui_rejects_privileged_port_without_starting_server(capsys) -> None:
    assert main(["ui", "--port", "80", "--no-open"]) == 1
    assert "UI port must be between" in capsys.readouterr().err


def test_empty_proof_store_is_a_valid_inventory(tmp_path: Path) -> None:
    assert list_private_proofs(tmp_path) == ()


def test_diagnostic_proof_does_not_claim_tier1(monkeypatch: pytest.MonkeyPatch) -> None:
    operations = OperatorOperations()
    proof = ProofViewDTO(
        proof_id="sha256:" + ("b" * 64),
        run_id="run-swe-diagnostic",
        path="/local/proof",
        classification="complete",
        classification_reason=None,
        verified=True,
        benchmark_id="swe-bench-verified",
    )
    monkeypatch.setattr(operations, "proofs", lambda store=None: (proof,))
    monkeypatch.setattr(operations, "runs", lambda manifest_path=None: ())
    readiness = {row.benchmark_id: row for row in operations.readiness()}
    assert readiness["swe-bench-verified"].tier1_state == "proof-present-not-tier1"


@pytest.mark.parametrize("decoded", ["null", "[1, 2]"])
def test_catalog_cursor_rejects_non_object_payload(decoded: str) -> None:
    import base64

    cursor = base64.urlsafe_b64encode(decoded.encode()).decode()
    with pytest.raises(BenchEvalError, match="catalog cursor is invalid"):
        OperatorOperations().catalog_page(cursor=cursor)


def test_sv1_console_run_detail_surfaces_native_units_for_hle_and_gpqa(tmp_path: Path) -> None:
    ops = OperatorOperations()
    manifest = tmp_path / "runs.jsonl"

    hle_ev = tmp_path / "hle-a.jsonl"
    hle_row = EvidenceRecord(
        run_id="sv1-hle-a",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        model_id="gpt-5.2-2025-12-11",
        execution_profile="E3",
        backend="inspect",
        primary_pass=False,
        partial_score=0.5,
        cost_usd=0.0,
        latency_sec=10.0,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        artifact_paths=[],
        verifier_log_path=None,
        native_score={"accuracy": 0.5, "correct": 1, "total": 2, "planned_sample_slots": 2},
        adapter_metadata={"evidence_shape": "aggregate_slice"},
        created_at=datetime.now(tz=UTC),
    )
    hle_ev.write_text(hle_row.model_dump_json() + "\n", encoding="utf-8")
    ops.register(
        run_id="sv1-hle-a",
        model_id="gpt-5.2-2025-12-11",
        status="failed",
        benchmark_id="hle",
        slice_id="smoke",
        evidence_path=hle_ev,
        manifest_path=manifest,
    )
    detail_a = ops.run_detail("sv1-hle-a", manifest_path=manifest)
    assert len(detail_a.native_score_summaries) == 1
    ns_a = detail_a.native_score_summaries[0]
    assert ns_a.score_status == "scored"
    assert ns_a.unit == "judgments"
    assert (ns_a.native_correct, ns_a.native_total) == (1, 2)
    assert ns_a.whole_slice_outcome == "failed"
    assert "1/2 judgments (50.00%)" in ns_a.summary_line

    hle_c_ev = tmp_path / "hle-c.jsonl"
    hle_c_rows = [
        EvidenceRecord(
            run_id="sv1-hle-c",
            task_id=f"limit-{i}",
            instance_id=f"limit-{i}",
            benchmark_id="hle",
            slice_id="smoke",
            adapter_id="hle",
            model_id="gpt-5.2-2025-12-11",
            execution_profile="E3",
            backend="inspect",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            latency_sec=0.1,
            failure_class="runtime_config_drift",
            failure_labels=["runtime_config_drift"],
            interpretation_label="adapter_smoke",
            verifier_integrity_label="native",
            counts_toward_pass_at_k=False,
            artifact_paths=[],
            verifier_log_path=None,
            native_score=None,
            adapter_metadata={},
            created_at=datetime.now(tz=UTC),
        )
        for i in (1, 2)
    ]
    hle_c_ev.write_text("".join(r.model_dump_json() + "\n" for r in hle_c_rows), encoding="utf-8")
    ops.register(
        run_id="sv1-hle-c",
        model_id="gpt-5.2-2025-12-11",
        status="failed",
        benchmark_id="hle",
        slice_id="smoke",
        evidence_path=hle_c_ev,
        manifest_path=manifest,
    )
    detail_c = ops.run_detail("sv1-hle-c", manifest_path=manifest)
    ns_c = detail_c.native_score_summaries[0]
    assert ns_c.score_status == "unavailable"
    assert ns_c.whole_slice_outcome == "no_verdict"
    assert ns_c.planned_slots == 2
    assert "Unavailable" in ns_c.summary_line


def test_sv13_console_proof_explain_binds_expected_and_refuses_symlinks(tmp_path: Path) -> None:
    import json

    from tests.specs.test_private_proof_v1_contracts import _export_hle_scored_proof

    judged = json.dumps(
        {
            "q1": {"response": "ok", "judge_response": {"correct": "yes"}},
            "q2": {"response": "", "judge_response": {"correct": "no"}},
        },
    ).encode("utf-8")
    proof_root, proof_id = _export_hle_scored_proof(
        tmp_path / "src",
        run_id="run-console-explain-1",
        judged_raw=judged,
        correct=1,
        total=2,
    )
    ops = OperatorOperations()
    dto = ops.proof_explain(proof_root, expected=proof_id)
    assert dto.proof_id == proof_id
    assert dto.score_status == "verified"
    assert (dto.native_correct, dto.native_total) == (1, 2)
    assert dto.observed_coverage["empty_or_whitespace_response_count"] == 1
    assert "1/2 judgments (50.00%)" in dto.summary_line

    link = tmp_path / "proof-link"
    link.symlink_to(proof_root)
    with pytest.raises(BenchEvalError, match="symlink"):
        ops.proof_explain(link, expected=proof_id)


def test_sv14_console_compare_refusal_survives_ui_redaction(tmp_path: Path) -> None:
    from bencheval.redaction import redact_string

    hle_a = tmp_path / "hle-a.jsonl"
    hle_b = tmp_path / "hle-b.jsonl"
    for path, rid, acc, correct in ((hle_a, "hle-a", 0.5, 1), (hle_b, "hle-b", 0.0, 0)):
        row = EvidenceRecord(
            run_id=rid,
            task_id="hle-smoke-aggregate",
            instance_id="hle-smoke-aggregate",
            benchmark_id="hle",
            slice_id="smoke",
            adapter_id="hle",
            model_id="gpt-5.2-2025-12-11",
            execution_profile="E3",
            backend="inspect",
            primary_pass=False,
            partial_score=acc,
            cost_usd=0.0,
            latency_sec=10.0,
            verifier_integrity_label="native",
            counts_toward_pass_at_k=True,
            artifact_paths=[],
            verifier_log_path=None,
            native_score={"accuracy": acc, "correct": correct, "total": 2},
            adapter_metadata={"evidence_shape": "aggregate_slice"},
            created_at=datetime.now(tz=UTC),
        )
        path.write_text(row.model_dump_json() + "\n", encoding="utf-8")

    out = tmp_path / "out.md"
    with pytest.raises(BenchEvalError) as exc_info:
        OperatorOperations().compare(hle_a, hle_b, out, output_format="markdown")
    assert not out.exists()
    redacted = redact_string(str(exc_info.value))
    assert "unsupported comparison unit" in redacted
    assert "bencheval report" in redacted
    assert "[redacted-path]" not in redacted


def test_sv24_console_protocol_diff_returns_settings_only_while_compare_refusal_holds(
    tmp_path: Path,
) -> None:
    hle_8k = tmp_path / "hle-8k.jsonl"
    hle_64k = tmp_path / "hle-64k.jsonl"
    for path, rid, cap, acc, correct in (
        (hle_8k, "hle-8k", "8192", 0.0, 0),
        (hle_64k, "hle-64k", "65536", 0.5, 1),
    ):
        row = EvidenceRecord(
            run_id=rid,
            task_id="hle-smoke-aggregate",
            instance_id="hle-smoke-aggregate",
            benchmark_id="hle",
            slice_id="smoke",
            adapter_id="hle",
            harness_kind="hle-native",
            harness_version="hle@73ae974",
            model_id="deepseek-v4-pro",
            execution_profile="E3",
            backend="inspect",
            primary_pass=False,
            partial_score=acc,
            cost_usd=0.0,
            latency_sec=10.0,
            verifier_integrity_label="native",
            counts_toward_pass_at_k=True,
            artifact_paths=[],
            verifier_log_path=None,
            native_score={
                "accuracy": acc,
                "correct": correct,
                "total": 2,
                "planned_sample_slots": 2,
            },
            adapter_metadata={
                "evidence_shape": "aggregate_slice",
                "hle_requested_max_completion_tokens": cap,
            },
            created_at=datetime.now(tz=UTC),
        )
        path.write_text(row.model_dump_json() + "\n", encoding="utf-8")

    ops = OperatorOperations()
    # 1. Settings-only protocol diff succeeds and exposes NO score delta.
    diff_dto = ops.protocol_diff(hle_8k, hle_64k)
    dumped = diff_dto.model_dump(mode="json")
    assert "pass_rate_delta" not in dumped
    by_field = {row["field"]: row for row in diff_dto.diffs}
    assert by_field["max_completion_tokens"]["status"] == "changed"
    assert by_field["max_completion_tokens"]["left_value"] == 8192
    assert by_field["max_completion_tokens"]["right_value"] == 65536
    assert by_field["model_id"]["status"] == "equal"
    assert by_field["temperature"]["status"] == "unknown"
    assert "exposure_controls" in diff_dto.disclosure

    # 2. ADR-SV-02 comparison refusal remains strictly in force.
    out = tmp_path / "refused.json"
    with pytest.raises(BenchEvalError, match="unsupported comparison unit"):
        ops.compare(hle_8k, hle_64k, out, output_format="json")
    assert not out.exists()
