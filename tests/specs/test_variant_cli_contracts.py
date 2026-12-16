"""Behavioral contracts for ``bencheval variant`` CLI subcommands and concurrency (M-AP1).

SUBSTITUTE_JUSTIFICATION
- substitute: temporary CSV/JSON corpora with monkeypatched identity/launch/runner hooks
- replaces: live external ByteLLM inference and installed BFCL/Harbor package data
- necessity: CLI argument parsing, concurrent order preservation, artifact isolation,
  and summary JSON emission must be tested offline cleanly
- real-option: full unmocked executions run against ByteLLM on dev-box-cpu
- proof-limit: proves CLI dispatch, fail-closed checks, concurrent determinism, and JSON
  output structure
- real-proof: dev-box-cpu Tier 1 evaluation runs
- covered tests: all tests in this module
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bencheval.benchmark_registry import HfDatasetSnapshotIdentity, InspectEvalsCsvIdentity
from bencheval.cli import main as cli_main
from bencheval.cybermetric_adapter import (
    CHOICES,
    ChatRequest,
    ChatResponse,
    CybermetricDataset,
    CybermetricQuestion,
    cybermetric_instance_id,
)
from bencheval.cybermetric_variants import run_cybermetric_variant_eval
from bencheval.provider_registry import OpenAICompatibleLaunch
from tests.specs.test_gpqa_variants_contracts import _write_gpqa_csv
from tests.specs.test_tb_variants_contracts import _write_common_harbor_shell


def test_cybermetric_concurrent_eval_preserves_item_order(tmp_path: Path) -> None:
    rows: list[CybermetricQuestion] = []
    for idx in range(8):
        sol = CHOICES[idx % 4]
        answers = {c: f"Option {c} {idx}" for c in CHOICES}
        q = f"Question {idx}?"
        rows.append(
            CybermetricQuestion(
                instance_id=cybermetric_instance_id(q, answers, sol),
                question=q,
                answers=answers,
                solution=sol,
            )
        )
    ds = CybermetricDataset(
        path=tmp_path / "CyberMetric-500-v1.json",
        sha256="sha256:" + "a" * 64,
        identity=HfDatasetSnapshotIdentity(
            kind="hf-dataset-snapshot",
            repo="tihanyin/CyberMetric",
            revision="0" * 40,
            files={"CyberMetric-500-v1.json": "sha256:" + "a" * 64},
        ),
        questions=tuple(rows),
    )
    attr_dir = tmp_path / "attr"
    attr_dir.mkdir()
    readme = attr_dir / "README.md"
    lic = attr_dir / "LICENSE-2.0.txt"
    readme.write_text("card\n", encoding="utf-8")
    lic.write_text("Apache-2.0\n", encoding="utf-8")

    def _runner(
        req: ChatRequest, *, launch: OpenAICompatibleLaunch, timeout_sec: float
    ) -> ChatResponse:
        del launch, timeout_sec
        return ChatResponse(
            content="ANSWER: A",
            served_model="gemini-3-flash",
            usage={"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
            latency_sec=0.01,
            raw={},
        )

    out_path = tmp_path / "cm.jsonl"
    recs = run_cybermetric_variant_eval(
        dataset=ds,
        attribution={"README.md": readme, "LICENSE-2.0.txt": lic},
        variant_kind="optperm-v2",
        model_id="gemini-3-flash-preview",
        output_path=out_path,
        artifacts_dir=tmp_path / "art",
        repo_root=tmp_path,
        run_id="run-conc",
        max_workers=4,
        request_runner=_runner,
    )
    assert [r.task_id for r in recs] == [q.instance_id for q in rows]


def test_cli_variant_gpqa_and_tb_mutate_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_path = tmp_path / "gpqa.csv"
    pin: InspectEvalsCsvIdentity = _write_gpqa_csv(csv_path, count=8)
    monkeypatch.setattr("bencheval.gpqa_variants.gpqa_identity_from_catalog", lambda: pin)
    monkeypatch.setattr(
        "bencheval.gpqa_variants.resolve_openai_compatible_launch",
        lambda provider_id, require_api_key=True: OpenAICompatibleLaunch(
            provider_id="bytellm",
            base_url="http://127.0.0.1:4000/v1",
            config_hash="sha256:" + "0" * 64,
            environment={},
        ),
    )
    monkeypatch.setattr(
        "bencheval.gpqa_variants.default_request_runner",
        lambda req, *, launch, timeout_sec: ChatResponse(
            content="ANSWER: B",
            served_model="deepseek-v4.1-flash",
            usage={"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10},
            latency_sec=0.01,
            raw={},
        ),
    )

    gpqa_out = tmp_path / "cli-gpqa"
    rc = cli_main(
        [
            "variant",
            "gpqa",
            "--variant",
            "all",
            "--model",
            "deepseek-v4.1-flash",
            "--sample-size",
            "4",
            "--max-workers",
            "4",
            "--csv-path",
            str(csv_path),
            "--output-dir",
            str(gpqa_out),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["benchmark"] == "gpqa-diamond"
    assert payload["arms"] == ["canonical", "optperm-v2", "nota-v2"]
    assert (gpqa_out / "summary.json").is_file()
    assert (gpqa_out / "nota-v2.evidence.jsonl").is_file()

    # Now exercise `bencheval variant tb-mutate`
    src_tb = tmp_path / "fix-git"
    _write_common_harbor_shell(src_tb, workdir="/app/personal-site")
    (src_tb / "environment" / "setup.sh").write_text("git checkout master\n", encoding="utf-8")
    (src_tb / "instruction.md").write_text("help find git changes", encoding="utf-8")
    (src_tb / "solution" / "solve.sh").write_text("git checkout master\n", encoding="utf-8")
    (src_tb / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")
    out_tb = tmp_path / "mutated-fix-git"
    rc2 = cli_main(
        [
            "variant",
            "tb-mutate",
            "--task-dir",
            str(src_tb),
            "--output-dir",
            str(out_tb),
            "--allowed-hosts",
            "10.37.89.91",
            "--use-prebuilt-base",
        ]
    )
    assert rc2 == 0
    tb_payload = json.loads(capsys.readouterr().out)
    assert tb_payload["task_kind"] == "fix-git"
    assert tb_payload["use_prebuilt_base"] is True
    assert tb_payload["allowed_hosts"] == ["10.37.89.91"]
    assert (out_tb / "tb-variant-manifest.json").is_file()


def test_cli_variant_bfcl_and_cybermetric_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord

    seen: dict[str, object] = {}

    def _fake_bfcl(**kwargs: object) -> tuple[EvidenceRecord, ...]:
        seen.update(kwargs)
        p = Path(str(kwargs["output_path"]))
        p.write_text("", encoding="utf-8")
        return (
            EvidenceRecord(
                run_id="r1",
                task_id="multiple_0",
                model_id="deepseek-v4.1-flash-fc",
                execution_profile="E3",
                backend="inspect",
                primary_pass=True,
                partial_score=1.0,
                cost_usd=0.0,
                latency_sec=0.1,
                created_at=datetime.now(tz=UTC),
                interpretation_label="diagnostic",
                counts_toward_pass_at_k=True,
            ),
        )

    monkeypatch.setattr("bencheval.bfcl_variants.run_bfcl_variant_eval", _fake_bfcl)
    bfcl_out = tmp_path / "cli-bfcl"
    rc = cli_main(
        [
            "variant",
            "bfcl",
            "--variant",
            "bfcl-tool-alias-v1",
            "--model",
            "deepseek-v4.1-flash-fc",
            "--instance-ids",
            "multiple_0,parallel_1",
            "--output-dir",
            str(bfcl_out),
        ]
    )
    assert rc == 0
    assert seen["variant_kind"] == "bfcl-tool-alias-v1"
    assert seen["instance_ids"] == ("multiple_0", "parallel_1")
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] == 1
    assert out["eligible"] == 1

    # Verify param-reinst without --instance-ids resolves default 17 recipe IDs via `.id`
    seen.clear()
    pr_out = tmp_path / "cli-bfcl-param-reinst"
    rc_pr = cli_main(
        [
            "variant",
            "bfcl",
            "--variant",
            "bfcl-param-reinst-v1",
            "--model",
            "deepseek-v4.1-flash-fc",
            "--output-dir",
            str(pr_out),
        ]
    )
    assert rc_pr == 0
    assert seen["variant_kind"] == "bfcl-param-reinst-v1"
    resolved_ids = seen["instance_ids"]
    assert isinstance(resolved_ids, tuple)
    assert len(resolved_ids) == 17
    capsys.readouterr()

    # Verify new Tier 2 BFCL variants dispatch cleanly via CLI parser with 1214 FC model
    for new_variant in ("bfcl-param-key-alias-v1", "bfcl-schema-alias-v1", "bfcl-tool-absent-v1"):
        seen.clear()
        v_out = tmp_path / f"cli-{new_variant}"
        rc_new = cli_main(
            [
                "variant",
                "bfcl",
                "--variant",
                new_variant,
                "--model",
                "deepseek-v4.1-flash-1214-fc",
                "--instance-ids",
                "multiple_0,multiple_1",
                "--output-dir",
                str(v_out),
            ]
        )
        assert rc_new == 0
        assert seen["variant_kind"] == new_variant
        assert seen["model_id"] == "deepseek-v4.1-flash-1214-fc"
        assert seen["instance_ids"] == ("multiple_0", "multiple_1")
        capsys.readouterr()

    from bencheval.model_binding import resolve_model_binding

    assert (
        resolve_model_binding("deepseek-v4.1-flash-1214", "bytellm").api_model
        == "deepseek-v4.1-flash-1214"
    )
    assert (
        resolve_model_binding("deepseek-v4.1-flash-1214-fc", "bytellm").api_model
        == "deepseek-v4.1-flash-1214"
    )
    assert resolve_model_binding("ollama-llama3.1-8b", "ollama-cloud").api_model == "llama3.1:8b"
    llama_fc = resolve_model_binding("ollama-llama3.1-8b-fc", "ollama-cloud")
    assert llama_fc.api_model == "llama3.1:8b"
    assert llama_fc.bfcl is not None and llama_fc.bfcl.mode == "configured"


def test_cli_variant_bfcl_rejects_mismatched_canonical_evidence_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F006: model/role/population mismatch on --canonical-evidence fails before running BFCL."""
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink

    launched = False

    def _should_not_run(**kwargs: object) -> tuple[EvidenceRecord, ...]:
        nonlocal launched
        launched = True
        raise AssertionError("candidate runner must not execute on invalid canonical baseline")

    monkeypatch.setattr("bencheval.bfcl_variants.run_bfcl_variant_eval", _should_not_run)
    ts = datetime(2026, 12, 10, tzinfo=UTC)
    sink = JsonlEvidenceSink()

    wrong_model = tmp_path / "wrong-model.jsonl"
    sink.append_jsonl(
        wrong_model,
        EvidenceRecord(
            run_id="r-other",
            task_id="multiple_0",
            model_id="gemini-4-carbon-fc",
            execution_profile="E3",
            backend="inspect",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=0.1,
            created_at=ts,
            benchmark_id="bfcl-v4",
            slice_id="bfcl-canonical",
            provider_id="bytellm",
            adapter_metadata={"variant_kind": "canonical"},
            counts_toward_pass_at_k=True,
        ),
    )
    rc1 = cli_main(
        [
            "variant",
            "bfcl",
            "--variant",
            "bfcl-tool-order-v1",
            "--model",
            "deepseek-v4.1-flash-fc",
            "--instance-ids",
            "multiple_0",
            "--canonical-evidence",
            str(wrong_model),
            "--output-dir",
            str(tmp_path / "out1"),
        ]
    )
    assert rc1 == 1
    assert launched is False
    assert not (tmp_path / "out1").exists()

    variant_as_canon = tmp_path / "variant-as-canon.jsonl"
    sink.append_jsonl(
        variant_as_canon,
        EvidenceRecord(
            run_id="r-var",
            task_id="multiple_0",
            model_id="deepseek-v4.1-flash-fc",
            execution_profile="E3",
            backend="inspect",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=0.1,
            created_at=ts,
            benchmark_id="bfcl-v4",
            slice_id="bfcl-tool-alias-v1",
            provider_id="bytellm",
            adapter_metadata={"variant_kind": "bfcl-tool-alias-v1"},
            counts_toward_pass_at_k=True,
        ),
    )
    rc2 = cli_main(
        [
            "variant",
            "bfcl",
            "--variant",
            "bfcl-tool-order-v1",
            "--model",
            "deepseek-v4.1-flash-fc",
            "--instance-ids",
            "multiple_0",
            "--canonical-evidence",
            str(variant_as_canon),
            "--output-dir",
            str(tmp_path / "out2"),
        ]
    )
    assert rc2 == 1
    assert launched is False


def test_cli_variant_swe_mutate_roundtrip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "swe_src"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "mod.py").write_text("class TargetCls:\n    pass\n", encoding="utf-8")
    gold = tmp_path / "gold.patch"
    test = tmp_path / "test.patch"
    stmt = tmp_path / "stmt.txt"
    gold.write_text("", encoding="utf-8")
    test.write_text("", encoding="utf-8")
    stmt.write_text("Bug in TargetCls (#12345)", encoding="utf-8")

    out_dir = tmp_path / "swe_out"
    rc = cli_main(
        [
            "variant",
            "swe-mutate",
            "--repo-dir",
            str(repo),
            "--output-dir",
            str(out_dir),
            "--instance-id",
            "demo__demo-12345",
            "--repo-name",
            "demo/demo",
            "--symbols",
            "TargetCls",
            "--gold-patch",
            str(gold),
            "--test-patch",
            str(test),
            "--problem-statement",
            str(stmt),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["instance_id"] == "demo__demo-12345"
    assert payload["token_replacements"] == 1
    assert payload["scrubbed_issue_refs"] == 1
    assert (out_dir / "swe-variant-manifest.json").is_file()
