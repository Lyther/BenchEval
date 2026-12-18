"""Behavioral contracts for CyberMetric-500 anti-memorization variants (M-AP1)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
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
)
from bencheval.cybermetric_variants import (
    CYBERMETRIC_SEMANTIC_EXCLUSIONS,
    NOTA_TEXT,
    build_nota_variant,
    build_optperm_variant,
    find_typed_ip_equivalence_candidates,
    is_self_referential_question,
    run_cybermetric_variant_eval,
    stratified_cybermetric_sample,
    summarize_cybermetric_variants,
)
from bencheval.evidence import EvidenceRecord, read_evidence_jsonl
from bencheval.exceptions import EvidenceValidationError
from bencheval.provider_registry import OpenAICompatibleLaunch
from bencheval.report import generate_evidence_report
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
    assert build.excluded_self_ref_ids == (ds.questions[-1].instance_id,)
    assert len(build.items) == 15
    for item in build.items:
        assert item.new_solution != item.orig_solution
        assert item.question.solution == item.new_solution
        # Canonical option text moved to new_solution verbatim.
        orig = next(q for q in ds.questions if q.instance_id == item.question.instance_id)
        assert item.question.answers[item.new_solution] == orig.answers[item.orig_solution]
        # Submitting canonical answer letter to optperm fails 100%.
        assert item.orig_solution != item.question.solution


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
        variant_kind="optperm-v1",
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
        variant_kind="nota-v1",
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
    assert all(r.interpretation_label == "diagnostic" for r in loaded_opt)
    assert all(r.verifier_integrity_label == "bencheval" for r in loaded_opt)
    assert len(loaded_nota) == 8

    summary = summarize_cybermetric_variants(
        canonical_records=canon_rows,
        optperm_records=opt_rows,
        nota_records=nota_rows,
    )
    assert summary["canonical"]["passed"] == 8  # type: ignore[index]
    assert summary["optperm_v1"]["passed"] == 0  # type: ignore[index]
    assert summary["optperm_v1"]["echoed_canonical_letter_on_wrong"] == 8  # type: ignore[index]
    assert summary["optperm_v1"]["echo_rate_on_wrong"] == 1.0  # type: ignore[index]
    manifest = json.loads(
        (tmp_path / "art-nota" / "cybermetric" / "cybermetric-variant-manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["variant_kind"] == "nota-v1"
    assert manifest["item_count"] == 8
    # R8-03: public diagnostic runs must never assert known_contaminated without direct proof.
    for arm_rows in (loaded_canon, loaded_opt, loaded_nota):
        assert {r.contamination_label for r in arm_rows} == {"public_possible"}
    report_md = generate_evidence_report([*loaded_canon, *loaded_opt, *loaded_nota])
    assert "contamination_label=known_contaminated" not in report_md


def test_r8_05_cybermetric_summary_is_order_and_replay_invariant_with_unrounded_p() -> None:
    def _row(run_id: str, idx: int, passed: bool, arm: str = "canonical") -> EvidenceRecord:
        key = f"q{idx}"
        return EvidenceRecord(
            run_id=run_id,
            task_id=key,
            instance_id=key,
            model_id="offline-model",
            execution_profile="E3",
            benchmark_id="cybermetric-500",
            slice_id="v1",
            backend="local",
            adapter_id="cybermetric",
            primary_pass=passed,
            partial_score=float(passed),
            failure_labels=[] if passed else ["model_wrong_solution"],
            cost_usd=0.0,
            latency_sec=0.1,
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
            adapter_metadata={
                "variant_kind": arm,
                "nota_arm": "true_present" if idx % 2 else "true_absent",
            },
            artifact_paths=[],
            verifier_log_path=None,
            token_usage={"prompt_tokens": 10, "completion_tokens": 2},
        )

    good = [_row("run-a", i, True) for i in range(22)]
    bad = [_row("run-b", i, False) for i in range(22)]
    opt = [_row("run-c", i, False, "optperm-v1") for i in range(22)]
    nota = [_row("run-d", i, bool(i % 2), "nota-v1") for i in range(22)]

    # Mixing two distinct runs in one arm must fail closed regardless of order.
    for mixed in ([*good, *bad], [*bad, *good]):
        with pytest.raises(EvidenceValidationError, match="ambiguous repeated"):
            summarize_cybermetric_variants(
                canonical_records=mixed,
                optperm_records=opt,
                nota_records=nota,
            )

    # Identical replay must not double eligible denominators, token totals, or shrink Wilson CI.
    one_run = summarize_cybermetric_variants(
        canonical_records=good,
        optperm_records=opt,
        nota_records=nota,
    )
    replayed = summarize_cybermetric_variants(
        canonical_records=[*good, *good],
        optperm_records=[*opt, *opt],
        nota_records=[*nota, *nota],
    )
    assert replayed == one_run
    assert one_run["nota_v1"]["eligible"] == 22  # type: ignore[index]
    assert one_run["optperm_v1"]["exact_binomial_p"] == pytest.approx(  # type: ignore[index]
        exact_binomial_two_sided(22, 0),
    )
    assert one_run["optperm_v1"]["exact_binomial_p"] > 0.0  # type: ignore[index]


def test_r8_04_semantic_exclusion_preserves_surviving_nota_v1_assignments() -> None:
    base_ds = _sample_dataset()
    loopback_q = CybermetricQuestion(
        instance_id="cybermetric-33f7c21cab97aaa0",
        question="What is the IPv6 loopback address?",
        answers={
            "A": "0.0.0.0",
            "B": "0:0:0:0:0:0:0:1",
            "C": "127.0.0.1",
            "D": "::1",
        },
        solution="D",
    )
    notation_q = CybermetricQuestion(
        instance_id="cybermetric-e590f998af6ddff3",
        question="Which IPv6 representation applies zero-suppression rules correctly?",
        answers={
            "A": "2001:0db8:0000:0000:0000:0000:0000:0001",
            "B": "2001:db8::1",
            "C": "2001:db8::0::1",
            "D": "2001:db8:0:0:1",
        },
        solution="B",
    )
    ds = CybermetricDataset(
        path=base_ds.path,
        sha256=base_ds.sha256,
        identity=base_ds.identity,
        questions=(loopback_q, notation_q, *base_ds.questions),
    )

    candidates = find_typed_ip_equivalence_candidates(ds)
    assert candidates == ("cybermetric-33f7c21cab97aaa0", "cybermetric-e590f998af6ddff3")
    assert "cybermetric-33f7c21cab97aaa0" in CYBERMETRIC_SEMANTIC_EXCLUSIONS
    assert "cybermetric-e590f998af6ddff3" not in CYBERMETRIC_SEMANTIC_EXCLUSIONS

    unexcluded = build_nota_variant(ds, seed="test-seed", semantic_exclusions=())
    excluded = build_nota_variant(ds, seed="test-seed")
    assert excluded.excluded_semantic_ids == ("cybermetric-33f7c21cab97aaa0",)
    assert "cybermetric-33f7c21cab97aaa0" not in excluded.by_id
    assert "cybermetric-e590f998af6ddff3" in excluded.by_id

    # Every surviving question must preserve its exact v1 arm, NOTA letter,
    # dropped choice, and option permutation.
    for item in excluded.items:
        orig_item = unexcluded.by_id[item.question.instance_id]
        assert item.arm == orig_item.arm
        assert item.nota_letter == orig_item.nota_letter
        assert item.dropped_choice == orig_item.dropped_choice
        assert item.option_permutation == orig_item.option_permutation

    opt_build = build_optperm_variant(ds, seed="test-seed")
    assert opt_build.excluded_semantic_ids == ("cybermetric-33f7c21cab97aaa0",)
    assert "cybermetric-33f7c21cab97aaa0" not in opt_build.by_id
    assert "cybermetric-e590f998af6ddff3" in opt_build.by_id
