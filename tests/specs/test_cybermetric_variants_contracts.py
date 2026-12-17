"""Behavioral contracts for CyberMetric-500 anti-memorization variants (M-AP1)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from bencheval.benchmark_registry import HfDatasetSnapshotIdentity
from bencheval.cybermetric_adapter import (
    CHOICES,
    ChatRequest,
    ChatResponse,
    CybermetricDataset,
    CybermetricQuestion,
    cybermetric_instance_id,
    is_ambiguous_answer_extraction,
    parse_answer,
)
from bencheval.cybermetric_variants import (
    NOTA_TEXT,
    build_cybermetric_variant,
    build_nota_variant,
    build_optperm_variant,
    execute_items_ordered,
    is_self_referential_question,
    run_cybermetric_variant_eval,
    stratified_cybermetric_sample,
    summarize_cybermetric_variants,
)
from bencheval.evidence import read_evidence_jsonl
from bencheval.exceptions import BenchEvalError
from bencheval.provider_registry import OpenAICompatibleLaunch
from bencheval.stats import exact_binomial_two_sided

_PIN = HfDatasetSnapshotIdentity(
    kind="hf-dataset-snapshot",
    repo="tihanyin/CyberMetric",
    revision="0" * 40,
    files={"CyberMetric-500-v1.json": "sha256:" + "a" * 64},
)


def _sample_dataset() -> CybermetricDataset:
    rows: list[CybermetricQuestion] = []
    for idx in range(16):
        sol = CHOICES[idx % 4]
        answers = {
            c: f"Option {c} for item {idx}" if c != sol else f"Correct concept {idx}"
            for c in CHOICES
        }
        if idx == 15:
            answers["D"] = "All of the above"
        q_text = f"Security question #{idx}?"
        rows.append(
            CybermetricQuestion(
                instance_id=cybermetric_instance_id(q_text, answers, sol),
                question=q_text,
                answers=answers,
                solution=sol,
            )
        )
    return CybermetricDataset(
        path=Path("CyberMetric-500-v1.json"),
        sha256="sha256:" + "a" * 64,
        identity=_PIN,
        questions=tuple(rows),
    )


def test_optperm_deranges_100_percent_and_canonical_answers_score_zero() -> None:
    ds = _sample_dataset()
    build = build_optperm_variant(ds, seed="test-seed")
    assert build.variant_kind == "optperm-v2"
    assert build.excluded_self_ref_ids == (ds.questions[-1].instance_id,)
    assert len(build.items) == len(ds.questions) - 1
    for item in build.items:
        assert item.variant_kind == "optperm-v2"
        assert item.new_solution != item.orig_solution
        assert item.question.solution == item.new_solution
        # Canonical option text moved to new_solution verbatim.
        orig = next(q for q in ds.questions if q.instance_id == item.question.instance_id)
        assert item.question.answers[item.new_solution] == orig.answers[item.orig_solution]
        # Submitting canonical answer letter to optperm fails 100%.
        assert item.orig_solution != item.question.solution

    # Retired v1 variants are explicitly rejected.
    with pytest.raises(BenchEvalError, match="retired"):
        build_cybermetric_variant(ds, variant_kind="optperm-v1")  # type: ignore[arg-type]
    with pytest.raises(BenchEvalError, match="retired"):
        build_cybermetric_variant(ds, variant_kind="nota-v1")  # type: ignore[arg-type]


def test_self_referential_filter_and_position_neutral_nota_wording() -> None:
    assert NOTA_TEXT == "None of the other options"
    q_opt = CybermetricQuestion(
        instance_id="q-ref",
        question="Which statement holds?",
        answers={"A": "Alpha", "B": "Both A and B are valid", "C": "Option A only", "D": "Delta"},
        solution="B",
    )
    assert is_self_referential_question(q_opt)
    q_clean = CybermetricQuestion(
        instance_id="q-clean",
        question="Which protocol uses both encryption and signatures?",
        answers={"A": "TLS", "B": "HTTP", "C": "ARP", "D": "ICMP"},
        solution="A",
    )
    assert not is_self_referential_question(q_clean)


def test_exact_binomial_precision_and_ambiguous_extraction_flag() -> None:
    assert parse_answer("The answer because of TLS is A") == "B"
    assert is_ambiguous_answer_extraction("The answer because of TLS is A") is True
    assert is_ambiguous_answer_extraction("ANSWER: C") is False
    p = exact_binomial_two_sided(98, 8)
    assert 0.0 < p < 1e-19
    assert exact_binomial_two_sided(600, 600) == 1.0


def test_nota_filters_self_referential_items_and_balances_arms() -> None:
    ds = _sample_dataset()
    assert is_self_referential_question(ds.questions[-1])
    assert not is_self_referential_question(ds.questions[0])

    build = build_nota_variant(ds, seed="test-seed")
    assert build.excluded_self_ref_ids == (ds.questions[-1].instance_id,)
    assert len(build.items) == 15

    present = [it for it in build.items if it.arm == "true_present"]
    absent = [it for it in build.items if it.arm == "true_absent"]
    assert abs(len(present) - len(absent)) <= 1
    for it in present:
        assert it.nota_letter is not None
        assert it.question.answers[it.nota_letter] == NOTA_TEXT
        assert it.new_solution != it.nota_letter
        orig = next(q for q in ds.questions if q.instance_id == it.question.instance_id)
        assert it.question.answers[it.new_solution] == orig.answers[it.orig_solution]
    for it in absent:
        assert it.nota_letter is not None
        assert it.question.answers[it.nota_letter] == NOTA_TEXT
        assert it.new_solution == it.nota_letter
        orig = next(q for q in ds.questions if q.instance_id == it.question.instance_id)
        assert orig.answers[it.orig_solution] not in it.question.answers.values()


def test_run_cybermetric_variants_emits_diagnostic_evidence_and_detects_echo(
    tmp_path: Path,
) -> None:
    ds = _sample_dataset()
    subset = stratified_cybermetric_sample(ds, count=8, seed="strat")
    assert len(subset) == 8
    attr_dir = tmp_path / "attr"
    attr_dir.mkdir()
    readme = attr_dir / "README.md"
    lic = attr_dir / "LICENSE-2.0.txt"
    readme.write_text("card\n", encoding="utf-8")
    lic.write_text("Apache-2.0\n", encoding="utf-8")
    attribution = {"README.md": readme, "LICENSE-2.0.txt": lic}

    orig_sol_by_prompt = {q.question: q.solution for q in ds.questions}

    def canonical_memorizer_runner(
        request: ChatRequest,
        *,
        launch: OpenAICompatibleLaunch,
        timeout_sec: float,
    ) -> ChatResponse:
        del launch, timeout_sec
        user_msg = request.messages[-1]["content"]
        matched = next(sol for q_text, sol in orig_sol_by_prompt.items() if q_text in user_msg)
        return ChatResponse(
            content=f"ANSWER: {matched}",
            served_model="mock-memorizer",
            usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            latency_sec=0.01,
            raw={},
        )

    canon_out = tmp_path / "canon.jsonl"
    canon_rows = run_cybermetric_variant_eval(
        dataset=ds,
        attribution=attribution,
        variant_kind="canonical",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=canon_out,
        artifacts_dir=tmp_path / "art-canon",
        repo_root=tmp_path,
        run_id="run-canon",
        request_runner=canonical_memorizer_runner,
    )
    opt_out = tmp_path / "opt.jsonl"
    opt_rows = run_cybermetric_variant_eval(
        dataset=ds,
        attribution=attribution,
        variant_kind="optperm-v2",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=opt_out,
        artifacts_dir=tmp_path / "art-opt",
        repo_root=tmp_path,
        run_id="run-opt",
        request_runner=canonical_memorizer_runner,
    )
    nota_out = tmp_path / "nota.jsonl"
    nota_rows = run_cybermetric_variant_eval(
        dataset=ds,
        attribution=attribution,
        variant_kind="nota-v2",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=nota_out,
        artifacts_dir=tmp_path / "art-nota",
        repo_root=tmp_path,
        run_id="run-nota",
        request_runner=canonical_memorizer_runner,
    )

    loaded_canon = read_evidence_jsonl(canon_out)
    loaded_opt = read_evidence_jsonl(opt_out)
    loaded_nota = read_evidence_jsonl(nota_out)
    assert len(loaded_canon) == 8
    assert all(r.contamination_label == "public_possible" for r in loaded_canon)
    assert all(r.interpretation_label == "diagnostic" for r in loaded_opt)
    assert all(r.contamination_label == "public_possible" for r in loaded_opt)
    assert all(r.verifier_integrity_label == "bencheval" for r in loaded_opt)
    assert len(loaded_nota) == 8

    summary = summarize_cybermetric_variants(
        canonical_records=canon_rows,
        optperm_records=opt_rows,
        nota_records=nota_rows,
    )
    assert summary["canonical"]["passed"] == 8  # type: ignore[index]
    assert summary["optperm_v2"]["passed"] == 0  # type: ignore[index]
    assert "paired_ci_95" in summary["optperm_v2"]  # type: ignore[operator]
    assert summary["optperm_v2"]["echoed_canonical_letter_on_wrong"] == 8  # type: ignore[index]
    assert summary["optperm_v2"]["echo_rate_on_wrong"] == 1.0  # type: ignore[index]
    manifest = json.loads(
        (tmp_path / "art-nota" / "cybermetric" / "cybermetric-variant-manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["variant_kind"] == "nota-v2"
    assert manifest["item_count"] == 8

    # Cross-model or duplicate records cannot silently merge in summarize_cybermetric_variants.
    wrong_model_opt = tuple(r.model_copy(update={"model_id": "other-model"}) for r in opt_rows)
    with pytest.raises(BenchEvalError, match="does not match canonical"):
        summarize_cybermetric_variants(
            canonical_records=canon_rows, optperm_records=wrong_model_opt
        )

    # Zero-pair summary returns None for paired inference.
    empty_paired = summarize_cybermetric_variants(canonical_records=(), optperm_records=opt_rows)
    assert empty_paired["optperm_v2"]["paired_delta"] is None  # type: ignore[index]
    assert empty_paired["optperm_v2"]["paired_ci_95"] is None  # type: ignore[index]
    assert empty_paired["optperm_v2"]["exact_binomial_p"] is None  # type: ignore[index]


def test_execute_items_ordered_streams_completed_prefix_in_order() -> None:
    item_1_started = threading.Event()
    allow_item_1 = threading.Event()
    item_2_done = threading.Event()

    def _worker(idx: int) -> str:
        if idx == 0:
            return "r0"
        if idx == 1:
            item_1_started.set()
            if not allow_item_1.wait(timeout=5.0):
                raise TimeoutError("item 1 was not released")
            return "r1"
        item_2_done.set()
        return "r2"

    gen = execute_items_ordered([0, 1, 2], worker_fn=_worker, max_workers=3)
    try:
        assert next(gen) == (0, "r0")
        assert item_1_started.wait(timeout=5.0)
        assert item_2_done.wait(timeout=5.0)
        allow_item_1.set()
        assert list(gen) == [(1, "r1"), (2, "r2")]
    finally:
        allow_item_1.set()

    none_results = list(execute_items_ordered([0, 1, 2], worker_fn=lambda _: None, max_workers=2))
    assert none_results == [(0, None), (1, None), (2, None)]


def test_run_cybermetric_variant_eval_persists_completed_prefix_before_later_failure(
    tmp_path: Path,
) -> None:
    ds = _sample_dataset()
    q0, q1 = ds.questions[0], ds.questions[1]
    attr_dir = tmp_path / "attr"
    attr_dir.mkdir()
    readme = attr_dir / "README.md"
    lic = attr_dir / "LICENSE-2.0.txt"
    readme.write_text("card\n", encoding="utf-8")
    lic.write_text("Apache-2.0\n", encoding="utf-8")
    attribution = {"README.md": readme, "LICENSE-2.0.txt": lic}

    output_path = tmp_path / "partial.jsonl"
    artifacts_dir = tmp_path / "art-partial"

    def flaky_runner(
        request: ChatRequest,
        *,
        launch: OpenAICompatibleLaunch,
        timeout_sec: float,
    ) -> ChatResponse:
        del launch, timeout_sec
        user_msg = request.messages[-1]["content"]
        if q0.question in user_msg:
            return ChatResponse(
                content=f"ANSWER: {q0.solution}",
                served_model="mock-model",
                usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                latency_sec=0.01,
                raw={},
            )
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if output_path.is_file() and output_path.read_text(encoding="utf-8").strip():
                break
            time.sleep(0.01)
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        run_cybermetric_variant_eval(
            dataset=ds,
            attribution=attribution,
            variant_kind="optperm-v2",
            model_id="gemini-3-flash-preview",
            instance_ids=[q0.instance_id, q1.instance_id],
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            repo_root=tmp_path,
            run_id="run-partial",
            request_runner=flaky_runner,
            max_workers=2,
        )

    persisted = read_evidence_jsonl(output_path)
    assert [r.task_id for r in persisted] == [q0.instance_id]
    assert (artifacts_dir / "cybermetric" / "attempts" / f"{q0.instance_id}.json").is_file()
