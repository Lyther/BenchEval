"""Behavioral contracts for GPQA Diamond anti-memorization variants (M-AP1).

SUBSTITUTE_JUSTIFICATION
- substitute: a temporary GPQA-formatted CSV, a digest-matched test identity pin,
  and an in-memory ``CybermetricRequestRunner`` stub
- replaces: downloading the 198-question GPQA CSV and calling external ByteLLM
  endpoints during unit tests
- necessity: pin verification, drift rejection, option derangement, NOTA arm
  balance, concurrent ordering, and echo metadata must execute deterministically
  offline
- real-option: full 198-question GPQA Diamond variants execute via ByteLLM in
  Tier 1 empirical runs
- proof-limit: proves CSV parsing, pin checks, option transforms, concurrency
  ordering, and summary statistics only
- real-proof: dev-box-cpu GPQA Diamond 198-item empirical runs
- covered tests: all tests in this module
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from bencheval.benchmark_registry import InspectEvalsCsvIdentity
from bencheval.cybermetric_adapter import CHOICES, ChatRequest, ChatResponse
from bencheval.cybermetric_variants import NOTA_TEXT
from bencheval.evidence import read_evidence_jsonl
from bencheval.exceptions import BenchEvalError
from bencheval.gpqa_variants import (
    GPQA_PARSER_VERSION,
    load_gpqa_diamond_dataset,
    parse_gpqa_answer,
    run_gpqa_variant_eval,
    stratified_gpqa_sample,
    summarize_gpqa_variants,
)
from bencheval.provider_registry import OpenAICompatibleLaunch


def _write_gpqa_csv(path: Path, count: int = 16) -> InspectEvalsCsvIdentity:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "Question",
                "Correct Answer",
                "Incorrect Answer 1",
                "Incorrect Answer 2",
                "Incorrect Answer 3",
                "Subdomain",
            ]
        )
        for idx in range(count):
            inc3 = "All of the above" if idx == count - 1 else f"Distractor Z {idx}"
            writer.writerow(
                [
                    f"Graduate physics question #{idx}?",
                    f"True physical quantity {idx}",
                    f"Distractor X {idx}",
                    f"Distractor Y {idx}",
                    inc3,
                    "Physics" if idx % 2 == 0 else "Chemistry",
                ]
            )
    digest = f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"
    return InspectEvalsCsvIdentity(
        kind="inspect-evals-csv",
        package="inspect-evals",
        package_version="0.8.0",
        eval_version="2-B",
        dataset_url="https://example.invalid/gpqa_diamond.csv",
        sha256=digest,
    )


def test_load_gpqa_diamond_dataset_verifies_pin_and_rejects_drift(tmp_path: Path) -> None:
    csv_path = tmp_path / "gpqa.csv"
    pin = _write_gpqa_csv(csv_path, count=8)
    ds = load_gpqa_diamond_dataset(csv_path, seed="gpqa-s1", identity=pin)
    assert len(ds.questions) == 8
    assert ds.sha256 == pin.sha256
    assert all(q.instance_id.startswith("gpqa-") for q in ds.questions)

    drifted_pin = InspectEvalsCsvIdentity(
        kind="inspect-evals-csv",
        package="inspect-evals",
        package_version="0.8.0",
        eval_version="2-B",
        dataset_url=pin.dataset_url,
        sha256="sha256:" + "0" * 64,
    )
    with pytest.raises(BenchEvalError, match="sha256 drift"):
        load_gpqa_diamond_dataset(csv_path, seed="gpqa-s1", identity=drifted_pin)


def test_gpqa_variants_concurrent_eval_preserves_order_and_summarizes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "gpqa.csv"
    pin = _write_gpqa_csv(csv_path, count=16)
    ds = load_gpqa_diamond_dataset(csv_path, seed="gpqa-s1", identity=pin)
    subset = stratified_gpqa_sample(ds, count=8, seed="strat")
    assert len(subset) == 8

    monkeypatch.setattr(
        "bencheval.gpqa_variants.resolve_openai_compatible_launch",
        lambda provider_id, require_api_key=True: OpenAICompatibleLaunch(
            provider_id="bytellm",
            base_url="http://127.0.0.1:4000/v1",
            config_hash="sha256:" + "0" * 64,
            environment={},
        ),
    )

    canonical_letter_by_prompt = {
        q.question: q.solution for q in ds.questions if q.instance_id in subset
    }

    def _canonical_echo_runner(
        request: ChatRequest, *, launch: OpenAICompatibleLaunch, timeout_sec: float
    ) -> ChatResponse:
        del launch, timeout_sec
        user_msg = request.messages[1]["content"]
        # Deliberately answer the canonical key to trigger echo on optperm-v1 and test NOTA.
        q_stem = next(q for q in canonical_letter_by_prompt if q in user_msg)
        chosen = canonical_letter_by_prompt[q_stem]
        return ChatResponse(
            content=f"ANSWER: {chosen}",
            served_model="gpt-6.2-astra",
            usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            latency_sec=0.01,
            raw={},
        )

    canon_out = tmp_path / "canon.jsonl"
    canon_rows = run_gpqa_variant_eval(
        dataset=ds,
        variant_kind="canonical",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=canon_out,
        artifacts_dir=tmp_path / "art-canon",
        repo_root=tmp_path,
        run_id="gpqa-c",
        max_workers=4,
        request_runner=_canonical_echo_runner,
    )
    opt_out = tmp_path / "opt.jsonl"
    opt_rows = run_gpqa_variant_eval(
        dataset=ds,
        variant_kind="optperm-v2",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=opt_out,
        artifacts_dir=tmp_path / "art-opt",
        repo_root=tmp_path,
        run_id="gpqa-o",
        max_workers=4,
        request_runner=_canonical_echo_runner,
    )
    nota_out = tmp_path / "nota.jsonl"
    nota_rows = run_gpqa_variant_eval(
        dataset=ds,
        variant_kind="nota-v2",
        model_id="gemini-3-flash-preview",
        instance_ids=subset,
        output_path=nota_out,
        artifacts_dir=tmp_path / "art-nota",
        repo_root=tmp_path,
        run_id="gpqa-n",
        max_workers=4,
        request_runner=_canonical_echo_runner,
    )

    assert [r.task_id for r in canon_rows] == [
        q.instance_id for q in ds.questions if q.instance_id in subset
    ]
    loaded_opt = read_evidence_jsonl(opt_out)
    assert all(r.benchmark_id == "gpqa-diamond" for r in loaded_opt)
    assert all(r.adapter_id == "gpqa-variants" for r in loaded_opt)
    assert all(r.interpretation_label == "diagnostic" for r in loaded_opt)
    assert all(r.contamination_label == "public_possible" for r in loaded_opt)
    assert all(r.verifier_integrity_label == "bencheval" for r in loaded_opt)
    assert all(r.adapter_metadata["gpqa_variant"] == "optperm-v2" for r in loaded_opt)
    assert all(r.adapter_metadata["parser_version"] == GPQA_PARSER_VERSION for r in loaded_opt)
    assert all(r.adapter_metadata["gpqa_subdomain"] in {"Physics", "Chemistry"} for r in loaded_opt)

    summary = summarize_gpqa_variants(
        canonical_records=canon_rows,
        optperm_records=opt_rows,
        nota_records=nota_rows,
    )
    assert summary["canonical"]["passed"] == 8  # type: ignore[index]
    assert summary["optperm_v2"]["passed"] == 0  # type: ignore[index]
    assert summary["optperm_v2"]["echoed_canonical_letter_on_wrong"] == 8  # type: ignore[index]
    assert summary["nota_v2"]["shared_n"] == 8  # type: ignore[index]
    assert "paired_ci_95" in summary["nota_v2"]  # type: ignore[operator]

    manifest = json.loads(
        (tmp_path / "art-nota" / "gpqa-variants" / "gpqa-variant-manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["variant_kind"] == "nota-v2"
    assert manifest["item_count"] == 8
    nota_items = read_evidence_jsonl(nota_out)
    assert all(r.contamination_label == "public_possible" for r in nota_items)
    assert any(r.adapter_metadata["nota_arm"] == "true_absent" for r in nota_items)
    assert all(r.adapter_metadata["gpqa_nota_letter"] in CHOICES for r in nota_items)
    assert NOTA_TEXT == "None of the other options"


def test_parse_gpqa_answer_rejects_word_prefixes_and_accepts_standalone() -> None:
    assert parse_gpqa_answer("The answer because of inertia is large") is None
    assert parse_gpqa_answer("The answer and reasoning show this") is None
    assert parse_gpqa_answer("answer: could be large") is None
    assert parse_gpqa_answer("Therefore ANSWER: **C**") == "C"
    assert parse_gpqa_answer("**ANSWER:** (b)") == "B"
    assert parse_gpqa_answer("Initial guess ANSWER: A\nFinal ANSWER: D.") == "D"
