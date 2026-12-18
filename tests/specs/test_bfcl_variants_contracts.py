"""Behavioral contracts for BFCL v4 anti-memorization variants and echo checks (M-AP1)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.benchmark_registry import BfclPackageDataIdentity
from bencheval.bfcl_package import REGISTRATION_FILE, BfclPackageSource
from bencheval.bfcl_variants import (
    _category_for_id,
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
from bencheval.evidence import EvidenceRecord
from bencheval.exceptions import BenchEvalError, EvidenceValidationError
from bencheval.model_binding import resolve_model_binding
from bencheval.stats import exact_binomial_two_sided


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
    assert var[0].adapter_metadata["echoed_canonical_tool"] == "true"
    assert var[0].adapter_metadata["echoed_orig_param"] == "true"
    summary = summarize_bfcl_variants(canonical_records=canon, variant_records=var)
    assert summary["tool_name_echo_count"] == 1
    assert summary["param_echo_count"] == 1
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


def test_sv23_bfcl_echo_denominators_count_only_eligible_observed_fields() -> None:
    from datetime import UTC, datetime

    from bencheval.evidence import EvidenceRecord

    ts = datetime(2026, 12, 17, tzinfo=UTC)

    def _mk(
        tid: str,
        *,
        eligible: bool = True,
        meta: dict[str, str] | None = None,
    ) -> EvidenceRecord:
        return EvidenceRecord(
            run_id="sv23-bfcl",
            task_id=tid,
            instance_id=tid,
            benchmark_id="bfcl-v4",
            slice_id="bfcl-variant",
            adapter_id="bfcl",
            model_id="m1",
            execution_profile="E0",
            backend="inspect",
            primary_pass=eligible,
            partial_score=1.0 if eligible else 0.0,
            cost_usd=0.0,
            latency_sec=0.1,
            failure_class=None if eligible else "remote_infra_failure",
            counts_toward_pass_at_k=eligible,
            artifact_paths=[],
            verifier_log_path=None,
            adapter_metadata=meta or {},
            created_at=ts,
        )

    # Reproduce exact SV2.3 denominators: 918 eligible attempts total:
    # - 358 tool-only observed, 101 both tool+param observed (overlap),
    # - 101 param-only observed, 358 neither echo field observed (e.g. tool-order),
    # plus 5 ineligible rows carrying stale echo flags that must be excluded!
    canonical: list[EvidenceRecord] = []
    variant: list[EvidenceRecord] = []
    idx = 0
    for _ in range(358):
        tid = f"t-{idx}"
        canonical.append(_mk(tid))
        variant.append(
            _mk(
                tid,
                meta={
                    "variant_kind": "bfcl-param-reinst-alias-v1",
                    "echoed_canonical_tool": "false",
                },
            )
        )
        idx += 1
    for _ in range(101):
        tid = f"t-{idx}"
        canonical.append(_mk(tid))
        variant.append(
            _mk(
                tid,
                meta={
                    "variant_kind": "bfcl-param-reinst-alias-v1",
                    "echoed_canonical_tool": "false",
                    "echoed_orig_param": "false",
                },
            )
        )
        idx += 1
    for _ in range(101):
        tid = f"t-{idx}"
        canonical.append(_mk(tid))
        variant.append(
            _mk(
                tid,
                meta={
                    "variant_kind": "bfcl-param-reinst-alias-v1",
                    "echoed_orig_param": "false",
                },
            )
        )
        idx += 1
    for _ in range(358):
        tid = f"t-{idx}"
        canonical.append(_mk(tid))
        variant.append(_mk(tid, meta={"variant_kind": "bfcl-param-reinst-alias-v1"}))
        idx += 1
    for _ in range(5):
        tid = f"t-inelig-{idx}"
        canonical.append(_mk(tid))
        variant.append(
            _mk(
                tid,
                eligible=False,
                meta={
                    "variant_kind": "bfcl-param-reinst-alias-v1",
                    "echoed_canonical_tool": "true",
                    "echoed_orig_param": "true",
                },
            )
        )
        idx += 1

    summary = summarize_bfcl_variants(canonical_records=canonical, variant_records=variant)
    assert summary["variant_total"] == 923
    assert summary["variant_eligible"] == 918
    assert summary["tool_name_echo_count"] == 0
    assert summary["tool_echo_observed_count"] == 459
    assert summary["param_echo_count"] == 0
    assert summary["param_echo_observed_count"] == 202
    assert summary["echo_overlap_count"] == 101
    assert summary["echo_any_observed_count"] == 560


def test_sv23_bfcl_null_or_missing_result_not_counted_as_observable_echo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reviewer F6: missing/null 'result' payloads never stamp negative echo flags."""
    from bencheval import bfcl_variants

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

    def _run_with_gen_row(label: str, gen_row: dict[str, object]) -> dict[str, str]:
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
                rdir = Path(cmd[cmd.index("--result-dir") + 1]) / model_arg / "non_live"
                rdir.mkdir(parents=True, exist_ok=True)
                (rdir / "BFCL_v4_simple_python_result.json").write_text(
                    json.dumps(gen_row) + "\n", encoding="utf-8"
                )
                return 0, "", "", 0.2
            sdir = Path(cmd[cmd.index("--score-dir") + 1]) / model_arg / "non_live"
            sdir.mkdir(parents=True, exist_ok=True)
            header = {"accuracy": 1.0, "correct_count": 1, "total_count": 1}
            (sdir / "BFCL_v4_simple_python_score.json").write_text(
                json.dumps(header) + "\n", encoding="utf-8"
            )
            return 0, "", "", 0.1

        rows = run_bfcl_variant_eval(
            variant_kind="bfcl-param-reinst-alias-v1",
            model_id="gemini-3-flash-preview-fc",
            instance_ids=("simple_python_134",),
            output_path=tmp_path / f"{label}.jsonl",
            artifacts_dir=tmp_path / f"art-{label}",
            repo_root=tmp_path,
            run_id=f"run-{label}",
            package_root=source.package_root,
            batch_runner=fake_batch,
        )
        return rows[0].adapter_metadata

    missing_meta = _run_with_gen_row("missing", {"id": "simple_python_134"})
    null_meta = _run_with_gen_row("null", {"id": "simple_python_134", "result": None})
    empty_meta = _run_with_gen_row("empty", {"id": "simple_python_134", "result": []})

    assert "echoed_canonical_tool" not in missing_meta
    assert "echoed_orig_param" not in missing_meta
    assert "echoed_canonical_tool" not in null_meta
    assert "echoed_orig_param" not in null_meta
    assert empty_meta["echoed_canonical_tool"] == "false"
    assert empty_meta["echoed_orig_param"] == "false"


@pytest.mark.parametrize("case", ["positive", "failed_id", "generation_id", "header"])
def test_fsv06_bfcl_batch_rejects_foreign_ids_and_inconsistent_score_headers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    """F-SV-06: batch variant runner enforces exact generation/failure IDs and header accuracy."""
    from bencheval import bfcl_variants

    source, _ = _fake_bfcl_package(tmp_path / "fixture")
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
    iid = "simple_python_134"
    gen = {"id": "simple_python_999" if case == "generation_id" else iid, "result": []}
    scores: list[dict[str, object]] = [
        {
            "accuracy": 0.0 if case in ("failed_id", "header") else 1.0,
            "correct_count": 0 if case == "failed_id" else 1,
            "total_count": 1,
        }
    ]
    if case == "failed_id":
        scores.append({"id": "simple_python_999", "valid": False})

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
        kind = "result" if cmd[1] == "generate" else "score"
        root = Path(cmd[cmd.index(f"--{kind}-dir") + 1]) / model_arg / "non_live"
        root.mkdir(parents=True)
        payload = [gen] if kind == "result" else scores
        (root / f"BFCL_v4_simple_python_{kind}.json").write_text(
            "".join(json.dumps(row) + "\n" for row in payload), encoding="utf-8"
        )
        return 0, "", "", 0.01

    out_path = tmp_path / f"{case}.jsonl"
    if case == "positive":
        rows = run_bfcl_variant_eval(
            variant_kind="bfcl-param-reinst-alias-v1",
            model_id="gemini-3-flash-preview-fc",
            instance_ids=(iid,),
            output_path=out_path,
            artifacts_dir=tmp_path / f"art-{case}",
            repo_root=tmp_path,
            run_id=f"run-{case}",
            package_root=source.package_root,
            batch_runner=fake_batch,
        )
        assert len(rows) == 1
        assert rows[0].primary_pass is True
    else:
        with pytest.raises(BenchEvalError):
            run_bfcl_variant_eval(
                variant_kind="bfcl-param-reinst-alias-v1",
                model_id="gemini-3-flash-preview-fc",
                instance_ids=(iid,),
                output_path=out_path,
                artifacts_dir=tmp_path / f"art-{case}",
                repo_root=tmp_path,
                run_id=f"run-{case}",
                package_root=source.package_root,
                batch_runner=fake_batch,
            )
        assert not out_path.exists()


def test_r8_03_and_r8_05_bfcl_variants_summary_order_replay_and_p_value() -> None:
    def _rows(rid: str, passed: bool, kind: str) -> list[EvidenceRecord]:
        return [
            EvidenceRecord(
                run_id=rid,
                task_id=f"multiple_{i}",
                instance_id=f"multiple_{i}",
                model_id="gpt-5.2-2025-12-11-FC",
                execution_profile="E3",
                backend="inspect",
                benchmark_id="bfcl-v4",
                benchmark_version=f"bfcl-v4@{kind}-default",
                slice_id=f"bfcl-{kind}",
                adapter_id="bfcl",
                harness_kind="bfcl-native",
                harness_version="bfcl-eval@2026.3.23",
                primary_pass=passed,
                partial_score=float(passed),
                normalized_score=float(passed),
                cost_usd=0.0,
                latency_sec=0.1,
                failure_labels=[] if passed else ["model_wrong_solution"],
                failure_class=None if passed else "model_wrong_solution",
                native_score={"official_pass": passed},
                adapter_metadata={"variant_kind": kind, "echoed_canonical_tool": "false"},
                verifier_integrity_label="native",
                contamination_label="public_possible",
                token_usage={"input_tokens": 50, "output_tokens": 10},
                created_at=datetime(2026, 12, 18, tzinfo=UTC),
            )
            for i in range(22)
        ]

    good = _rows("c1", True, "canonical")
    bad = _rows("c2", False, "canonical")
    var = _rows("v1", False, "bfcl-tool-alias-v1")

    for mixed in ([*good, *bad], [*bad, *good]):
        with pytest.raises(EvidenceValidationError, match="ambiguous repeated"):
            summarize_bfcl_variants(canonical_records=mixed, variant_records=var)

    one = summarize_bfcl_variants(canonical_records=good, variant_records=var)
    rep = summarize_bfcl_variants(canonical_records=[*good, *good], variant_records=[*var, *var])
    assert rep == one
    assert one["variant_eligible"] == 22
    assert one["tool_echo_observed_count"] == 22
    assert one["exact_binomial_p"] == pytest.approx(exact_binomial_two_sided(22, 0))
    assert one["exact_binomial_p"] > 0.0
