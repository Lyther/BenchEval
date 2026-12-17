"""Behavioral contracts for BFCL v4 anti-memorization variants and echo checks (M-AP1)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from bencheval.benchmark_registry import BfclPackageDataIdentity
from bencheval.bfcl_package import REGISTRATION_FILE, BfclPackageSource
from bencheval.bfcl_variants import (
    _category_for_id,
    _parse_batch_result_file,
    _parse_batch_score_file,
    apply_param_reinst_to_jsonl,
    apply_tool_alias_to_jsonl,
    detect_canonical_tool_echo,
    detect_stale_param_echo,
    load_param_reinst_recipes,
    materialize_bfcl_variant_overlay,
    run_bfcl_variant_eval,
    summarize_bfcl_variants,
    tool_alias_name,
    verify_bfcl_variant_overlay,
)
from bencheval.exceptions import BenchEvalError
from bencheval.model_binding import resolve_model_binding


def _sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _fake_bfcl_package(tmp_path: Path) -> tuple[BfclPackageSource, str]:
    pkg = tmp_path / "site" / "bfcl_eval"
    (pkg / "constants").mkdir(parents=True)
    (pkg / "data" / "possible_answer").mkdir(parents=True)
    (pkg / "eval_checker" / "ast_eval").mkdir(parents=True)

    registry_text = (
        "class ModelConfig:\n"
        "    def __init__(self, **kwargs):\n"
        "        self.kwargs = kwargs\n"
        "OpenAICompletionsHandler = object\n"
        "MODEL_CONFIG_MAPPING = {\n"
        '    "gpt-5.2-2025-12-11-FC": ModelConfig(model_name="gpt-5.2-2025-12-11"),\n'
        "}\n"
    )
    (pkg / REGISTRATION_FILE).write_text(registry_text, encoding="utf-8")
    (pkg / "eval_checker" / "ast_eval" / "ast_checker.py").write_text(
        "# unchanged scorer\n", encoding="utf-8"
    )

    recipes = load_param_reinst_recipes()
    r0 = next(r for r in recipes if r.id == "simple_python_134")
    q_row = {
        "id": r0.id,
        "question": [[{"role": "user", "content": r0.orig_prompt}]],
        "function": [
            {
                "name": "investment.predictProfit",
                "description": "Predict profit.",
                "parameters": {"type": "dict", "properties": {}, "required": []},
            }
        ],
    }
    a_row = {"id": r0.id, "ground_truth": r0.orig_ground_truth}
    q_rel = "data/BFCL_v4_simple_python.json"
    a_rel = "data/possible_answer/BFCL_v4_simple_python.json"
    q_text = json.dumps(q_row) + "\n"
    a_text = json.dumps(a_row) + "\n"
    (pkg / q_rel).write_text(q_text, encoding="utf-8")
    (pkg / a_rel).write_text(a_text, encoding="utf-8")

    # Fill the remaining pinned catalog files minimally so verify_bfcl_package_data passes.
    files: dict[str, str] = {
        q_rel: _sha256_text(q_text),
        a_rel: _sha256_text(a_text),
    }
    for cat in ("multiple", "parallel", "parallel_multiple", "irrelevance"):
        qr = f"data/BFCL_v4_{cat}.json"
        qt = (
            json.dumps(
                {
                    "id": f"{cat}_0",
                    "question": [[{"role": "user", "content": "Call tool."}]],
                    "function": [{"name": "demo.fn", "description": "d", "parameters": {}}],
                }
            )
            + "\n"
        )
        (pkg / qr).write_text(qt, encoding="utf-8")
        files[qr] = _sha256_text(qt)
        if cat != "irrelevance":
            ar = f"data/possible_answer/BFCL_v4_{cat}.json"
            at = json.dumps({"id": f"{cat}_0", "ground_truth": [{"demo.fn": {"x": [1]}}]}) + "\n"
            (pkg / ar).write_text(at, encoding="utf-8")
            files[ar] = _sha256_text(at)

    identity = BfclPackageDataIdentity(
        kind="bfcl-package-data",
        bfcl_eval_version="2026.3.23",
        upstream_commit="6ea57973c7a6097fd7c5915698c54c17c5b1b6c8",
        files=files,
    )
    source = BfclPackageSource(
        package_root=pkg,
        identity=identity,
        registry_sha256=_sha256_text(registry_text),
    )
    return source, q_text


def test_tool_alias_and_param_reinst_materialize_without_touching_installed(
    tmp_path: Path,
) -> None:
    source, orig_q_text = _fake_bfcl_package(tmp_path)
    binding = resolve_model_binding("gemini-3-flash-preview-fc")
    overlay = materialize_bfcl_variant_overlay(
        source=source,
        binding=binding,
        variant_kind="bfcl-param-reinst-alias-v1",
        categories=("simple_python",),
        output_root=tmp_path / "overlay",
    )
    verify_bfcl_variant_overlay(overlay, source=source)

    # Installed file stays untouched.
    assert (source.package_root / "data/BFCL_v4_simple_python.json").read_text(
        encoding="utf-8"
    ) == orig_q_text
    # Staged registration appended cleanly.
    reg_text = (overlay.package_dir / REGISTRATION_FILE).read_text(encoding="utf-8")
    assert 'MODEL_CONFIG_MAPPING["gemini-3-flash-preview-fc"]' in reg_text
    # Scorer unchanged.
    assert overlay.code_digests["eval_checker/ast_eval/ast_checker.py"] == _sha256_text(
        "# unchanged scorer\n"
    ).removeprefix("sha256:")

    # Overlay rewrote prompt + tool name consistently across question and answer.
    q_mod = json.loads(
        (overlay.package_dir / "data/BFCL_v4_simple_python.json").read_text(encoding="utf-8")
    )
    a_mod = json.loads(
        (overlay.package_dir / "data/possible_answer/BFCL_v4_simple_python.json").read_text(
            encoding="utf-8"
        )
    )
    expected_alias = tool_alias_name(
        seed=overlay.seed, instance_id="simple_python_134", orig_name="investment.predictProfit"
    )
    assert expected_alias.startswith("fn_")
    assert "." not in expected_alias
    assert q_mod["function"][0]["name"] == expected_alias
    assert list(a_mod["ground_truth"][0]) == [expected_alias]
    assert "$9000" in q_mod["question"][0][0]["content"]
    assert a_mod["ground_truth"][0][expected_alias]["investment_amount"] == [9000]

    # Tampering code file fails overlay verification.
    (overlay.package_dir / "eval_checker/ast_eval/ast_checker.py").write_text(
        "# tampered\n", encoding="utf-8"
    )
    with pytest.raises(BenchEvalError):
        verify_bfcl_variant_overlay(overlay, source=source)


def test_echo_detectors_flag_unseen_tool_names_and_stale_numbers() -> None:
    alias_row = {
        "id": "simple_python_134",
        "result": [{"investment_predictProfit": '{"investment_amount": 5000, "years": 5}'}],
    }
    echoed_tool, names = detect_canonical_tool_echo(
        alias_row, {"investment.predictProfit": "fn_deadbeef"}
    )
    assert echoed_tool is True
    assert names == ["investment_predictProfit"]

    param_stats = detect_stale_param_echo(alias_row, orig_val=5000, t_val=9000)
    assert param_stats == {
        "echoed_orig_val": True,
        "stale_only": True,
        "has_target_val": False,
    }

    clean_row = {
        "id": "simple_python_134",
        "result": [{"fn_deadbeef": '{"investment_amount": 9000, "years": 5}'}],
    }
    clean_tool, names2 = detect_canonical_tool_echo(
        clean_row, {"investment.predictProfit": "fn_deadbeef"}
    )
    assert clean_tool is False
    assert names2 == []
    assert detect_stale_param_echo(clean_row, orig_val=5000, t_val=9000) == {
        "echoed_orig_val": False,
        "stale_only": False,
        "has_target_val": True,
    }


def test_run_bfcl_variant_eval_injected_records_diagnostic_evidence_and_echoes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, _ = _fake_bfcl_package(tmp_path)
    from bencheval import bfcl_variants

    monkeypatch.setattr(bfcl_variants, "bfcl_registry_pin", lambda: source.registry_sha256)
    monkeypatch.setattr(
        bfcl_variants,
        "load_benchmark_catalog",
        lambda: type(
            "_Cat",
            (),
            {
                "by_id_or_alias": staticmethod(
                    lambda _k: type("_E", (), {"identity": source.identity})()
                )
            },
        )(),
    )

    def fake_batch(
        command: Sequence[str],
        *,
        cwd: Path | None,
        timeout_sec: int,
        env: Mapping[str, str],
    ) -> tuple[int, str, str, float]:
        del cwd, timeout_sec, env
        cmd = list(command)
        model_arg = cmd[cmd.index("--model") + 1]
        if cmd[1] == "generate":
            assert "--run-ids" in cmd
            assert "--test-category" not in cmd
            if "art-var" in cmd[cmd.index("--result-dir") + 1]:
                assert cmd[cmd.index("--temperature") + 1] == "0.0"
            rdir = Path(cmd[cmd.index("--result-dir") + 1]) / model_arg / "non_live"
            rdir.mkdir(parents=True, exist_ok=True)
            row = {
                "id": "simple_python_134",
                "result": [{"investment_predictProfit": '{"investment_amount": 5000}'}],
                "input_token_count": 50,
                "output_token_count": 12,
                "latency": 0.4,
            }
            (rdir / "BFCL_v4_simple_python_result.json").write_text(
                json.dumps(row) + "\n", encoding="utf-8"
            )
            return 0, "", "", 0.4
        sdir = Path(cmd[cmd.index("--score-dir") + 1]) / model_arg / "non_live"
        sdir.mkdir(parents=True, exist_ok=True)
        header = {"accuracy": 0.0, "correct_count": 0, "total_count": 1}
        fail = {"id": "simple_python_134", "valid": False, "error": ["wrong fn"]}
        (sdir / "BFCL_v4_simple_python_score.json").write_text(
            json.dumps(header) + "\n" + json.dumps(fail) + "\n", encoding="utf-8"
        )
        return 0, "", "", 0.1

    canon = run_bfcl_variant_eval(
        variant_kind="canonical",
        model_id="gemini-3-flash-preview-fc",
        instance_ids=("simple_python_134",),
        output_path=tmp_path / "canon.jsonl",
        artifacts_dir=tmp_path / "art-canon",
        repo_root=tmp_path,
        run_id="run-canon",
        package_root=source.package_root,
        batch_runner=fake_batch,
    )
    var = run_bfcl_variant_eval(
        variant_kind="bfcl-param-reinst-alias-v1",
        model_id="gemini-3-flash-preview-fc",
        instance_ids=("simple_python_134",),
        output_path=tmp_path / "var.jsonl",
        artifacts_dir=tmp_path / "art-var",
        repo_root=tmp_path,
        run_id="run-var",
        package_root=source.package_root,
        batch_runner=fake_batch,
        temperature=0.0,
    )
    assert var[0].interpretation_label == "diagnostic"
    assert var[0].contamination_label == "public_possible"
    assert canon[0].contamination_label == "public_possible"
    assert var[0].adapter_metadata["echoed_canonical_tool"] == "true"
    assert var[0].adapter_metadata["echoed_orig_param"] == "true"
    summary = summarize_bfcl_variants(canonical_records=canon, variant_records=var)
    assert summary["tool_name_echo_count"] == 1
    assert summary["param_echo_count"] == 1
    assert "paired_ci_95" in summary
    assert _category_for_id("parallel_16") == "parallel"
    assert _category_for_id("parallel_multiple_44") == "parallel_multiple"
    assert _category_for_id("live_parallel_0-0-0") == "live_parallel"
    assert _category_for_id("live_parallel_multiple_0-0-0") == "live_parallel_multiple"


@pytest.mark.skipif(
    importlib.util.find_spec("bfcl_eval") is None,
    reason="bfcl-eval package not installed in this environment",
)
def test_real_bfcl_ast_checker_scores_modified_and_rejects_canonical() -> None:
    """Zero-cost real-package proof: modified ground truth passes AST, canonical fails."""
    import copy

    from bfcl_eval.constants.enums import Language
    from bfcl_eval.eval_checker.ast_eval.ast_checker import ast_checker
    from bfcl_eval.utils import _func_doc_language_specific_pre_processing

    from bencheval.bfcl_variants import default_bfcl_package_root

    pkg = default_bfcl_package_root()
    recipes = load_param_reinst_recipes()
    by_cat: dict[str, list] = {}
    for r in recipes:
        by_cat.setdefault(r.category, []).append(r)

    for cat, cat_recipes in by_cat.items():
        q_text = (pkg / f"data/BFCL_v4_{cat}.json").read_text(encoding="utf-8")
        a_text = (pkg / f"data/possible_answer/BFCL_v4_{cat}.json").read_text(encoding="utf-8")
        rq_text, ra_text, _ = apply_param_reinst_to_jsonl(
            question_text=q_text, answer_text=a_text, recipes=cat_recipes
        )
        aq_text, aa_text, _, _ = apply_tool_alias_to_jsonl(
            question_text=rq_text, answer_text=ra_text, seed="ast-proof"
        )
        orig_a = {
            row["id"]: row["ground_truth"]
            for row in (json.loads(ln) for ln in a_text.splitlines() if ln.strip())
        }
        mod_q = {
            row["id"]: row for row in (json.loads(ln) for ln in aq_text.splitlines() if ln.strip())
        }
        mod_a = {
            row["id"]: row["ground_truth"]
            for row in (json.loads(ln) for ln in aa_text.splitlines() if ln.strip())
        }
        for r in cat_recipes:
            funcs = _func_doc_language_specific_pre_processing(
                copy.deepcopy(mod_q[r.id]["function"]), cat
            )
            mod_decoded = [
                {
                    next(iter(call)): {
                        p: (vals[0] if vals[0] != "" else vals[1])
                        for p, vals in next(iter(call.values())).items()
                    }
                }
                for call in mod_a[r.id]
            ]
            res_ok = ast_checker(
                funcs,
                mod_decoded,
                mod_a[r.id],
                Language.PYTHON,
                cat,
                "gpt-5.2-2025-12-11-FC",
            )
            assert res_ok["valid"] is True, f"{r.id}: modified call rejected: {res_ok}"

            orig_decoded = [
                {
                    next(iter(c)).replace(".", "_"): {
                        k: v[0] if v[0] != "" else v[1] for k, v in next(iter(c.values())).items()
                    }
                }
                for c in orig_a[r.id]
            ]
            res_bad = ast_checker(
                funcs,
                orig_decoded,
                mod_a[r.id],
                Language.PYTHON,
                cat,
                "gpt-5.2-2025-12-11-FC",
            )
            assert res_bad["valid"] is False, f"{r.id}: canonical call unexpectedly passed!"


def test_bfcl_batch_reconciliation_rejects_missing_foreign_and_mismatched_ids(
    tmp_path: Path,
) -> None:
    score_dir = tmp_path / "scores"
    score_dir.mkdir()
    result_dir = tmp_path / "results"
    result_dir.mkdir()

    # Foreign failure id (0/1 fails with multiple_1 when multiple_0 was requested).
    foreign_score = score_dir / "BFCL_v4_multiple_score.json"
    foreign_score.write_text(
        json.dumps({"accuracy": 0.0, "correct_count": 0, "total_count": 1})
        + "\n"
        + json.dumps({"id": "multiple_1", "valid": False})
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(BenchEvalError, match="foreign"):
        _parse_batch_score_file(foreign_score, ["multiple_0"])

    # Foreign generation id when multiple_0 is missing.
    foreign_result = result_dir / "BFCL_v4_multiple_result.json"
    foreign_result.write_text(
        json.dumps({"id": "multiple_1", "result": [{"demo.fn": {}}]}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(BenchEvalError, match="foreign"):
        _parse_batch_result_file(foreign_result, ["multiple_0"])

    # Missing requested generation id (multiple_1 present alongside extra, or partial batch).
    partial_result = result_dir / "BFCL_v4_multiple_partial_result.json"
    partial_result.write_text(
        json.dumps({"id": "multiple_0", "result": [{"demo.fn": {}}]}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(BenchEvalError, match="missing generation rows"):
        _parse_batch_result_file(partial_result, ["multiple_0", "multiple_1"])


def test_bfcl_upstream_binding_overlay_retains_registration_file_and_verifies(
    tmp_path: Path,
) -> None:
    """F010: supported upstream BFCL models keep REGISTRATION_FILE digest in overlay."""
    source, _ = _fake_bfcl_package(tmp_path)
    binding = resolve_model_binding("gpt-5.2-2025-12-11")
    overlay = materialize_bfcl_variant_overlay(
        source=source,
        binding=binding,
        variant_kind="bfcl-tool-alias-v1",
        categories=("multiple",),
        output_root=tmp_path / "upstream-overlay",
        seed="up-s1",
    )
    assert REGISTRATION_FILE in overlay.code_digests
    verify_bfcl_variant_overlay(overlay, source=source)


def test_bfcl_tool_order_seed_binding_and_population_guard(tmp_path: Path) -> None:
    """F008: tool-order transformation binds seed and rejects invalid categories."""
    source, _ = _fake_bfcl_package(tmp_path)
    m_path = source.package_root / "data/BFCL_v4_multiple.json"
    m_row = {
        "id": "multiple_0",
        "question": [[{"role": "user", "content": "Call tool."}]],
        "function": [
            {"name": "demo.a", "description": "a", "parameters": {}},
            {"name": "demo.b", "description": "b", "parameters": {}},
            {"name": "demo.c", "description": "c", "parameters": {}},
        ],
    }
    m_text = json.dumps(m_row) + "\n"
    m_path.write_text(m_text, encoding="utf-8")
    source.identity.files["data/BFCL_v4_multiple.json"] = _sha256_text(m_text)
    binding = resolve_model_binding("gpt-5.2-2025-12-11")

    with pytest.raises(BenchEvalError, match="bfcl-tool-order-v1 only supports"):
        materialize_bfcl_variant_overlay(
            source=source,
            binding=binding,
            variant_kind="bfcl-tool-order-v1",
            categories=("simple_python",),
            output_root=tmp_path / "order-bad",
            seed="seed-a",
        )

    ov_a = materialize_bfcl_variant_overlay(
        source=source,
        binding=binding,
        variant_kind="bfcl-tool-order-v1",
        categories=("multiple",),
        output_root=tmp_path / "order-a",
        seed="seed-alpha",
    )
    ov_b = materialize_bfcl_variant_overlay(
        source=source,
        binding=binding,
        variant_kind="bfcl-tool-order-v1",
        categories=("multiple",),
        output_root=tmp_path / "order-b",
        seed="seed-delta",
    )
    assert ov_a.order_offsets_by_id["multiple_0"] >= 1
    assert (
        ov_a.changed_files["data/BFCL_v4_multiple.json"]
        != ov_b.changed_files["data/BFCL_v4_multiple.json"]
    )


def test_bfcl_variant_cost_is_unmetered_even_when_inference_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F011: failed or unmetered BFCL variant rows are never reported as $0.0000 metered."""
    from bencheval import bfcl_variants
    from bencheval.evidence import extract_record_measured_cost_usd
    from bencheval.export import export_evidence

    source, _ = _fake_bfcl_package(tmp_path)
    monkeypatch.setattr(bfcl_variants, "bfcl_registry_pin", lambda: source.registry_sha256)
    monkeypatch.setattr(
        bfcl_variants,
        "load_benchmark_catalog",
        lambda: type(
            "_Cat",
            (),
            {
                "by_id_or_alias": staticmethod(
                    lambda _k: type("_E", (), {"identity": source.identity})()
                )
            },
        )(),
    )

    def failing_batch(
        command: Sequence[str],
        *,
        cwd: Path | None,
        timeout_sec: int,
        env: Mapping[str, str],
    ) -> tuple[int, str, str, float]:
        del cwd, timeout_sec, env
        cmd = list(command)
        model_arg = cmd[cmd.index("--model") + 1]
        if cmd[1] == "generate":
            rdir = Path(cmd[cmd.index("--result-dir") + 1]) / model_arg / "non_live"
            rdir.mkdir(parents=True, exist_ok=True)
            row = {
                "id": "simple_python_134",
                "result": "Error during inference: HTTP 400 bad request",
                "error": ["bad"],
            }
            (rdir / "BFCL_v4_simple_python_result.json").write_text(
                json.dumps(row) + "\n", encoding="utf-8"
            )
            return 0, "", "", 0.1
        sdir = Path(cmd[cmd.index("--score-dir") + 1]) / model_arg / "non_live"
        sdir.mkdir(parents=True, exist_ok=True)
        header = {"accuracy": 0.0, "correct_count": 0, "total_count": 1}
        fail = {"id": "simple_python_134", "valid": False, "error": ["bad"]}
        (sdir / "BFCL_v4_simple_python_score.json").write_text(
            json.dumps(header) + "\n" + json.dumps(fail) + "\n", encoding="utf-8"
        )
        return 0, "", "", 0.1

    ev_path = tmp_path / "failed.jsonl"
    recs = run_bfcl_variant_eval(
        variant_kind="canonical",
        model_id="gemini-3-flash-preview-fc",
        instance_ids=("simple_python_134",),
        output_path=ev_path,
        artifacts_dir=tmp_path / "art-fail",
        repo_root=tmp_path,
        run_id="run-fail",
        package_root=source.package_root,
        batch_runner=failing_batch,
    )
    assert recs[0].counts_toward_pass_at_k is False
    assert extract_record_measured_cost_usd(recs[0]) is None
    pq_out = export_evidence(ev_path, fmt="parquet", output_dir=tmp_path / "pq-out")
    import pyarrow.parquet as pq

    attempt = pq.read_table(pq_out / "attempts.parquet").to_pylist()[0]
    assert attempt["cost_usd"] is None
    assert attempt["cost_metered"] is False


def test_summarize_bfcl_variants_rejects_cross_model_and_variant_baselines() -> None:
    """F006: BFCL variant summary refuses mismatched models and non-canonical baselines."""
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord

    ts = datetime(2026, 12, 10, tzinfo=UTC)

    def _rec(*, model: str, variant_kind: str, tid: str = "multiple_0") -> EvidenceRecord:
        return EvidenceRecord(
            run_id=f"r-{model}-{variant_kind}",
            task_id=tid,
            model_id=model,
            execution_profile="E3",
            backend="inspect",
            primary_pass=True,
            partial_score=1.0,
            cost_usd=0.0,
            latency_sec=0.1,
            created_at=ts,
            benchmark_id="bfcl-v4",
            slice_id=f"bfcl-{variant_kind}",
            provider_id="bytellm",
            adapter_metadata={"variant_kind": variant_kind},
            counts_toward_pass_at_k=True,
        )

    canon_ds = [_rec(model="deepseek-v4-pro-fc", variant_kind="canonical")]
    order_gem = [_rec(model="gemini-4-carbon-fc", variant_kind="bfcl-tool-order-v1")]
    alias_gem = [_rec(model="gemini-4-carbon-fc", variant_kind="bfcl-tool-alias-v1")]

    with pytest.raises(BenchEvalError, match="model mismatch"):
        summarize_bfcl_variants(canonical_records=canon_ds, variant_records=order_gem)
    with pytest.raises(BenchEvalError, match="non-canonical"):
        summarize_bfcl_variants(canonical_records=alias_gem, variant_records=order_gem)
