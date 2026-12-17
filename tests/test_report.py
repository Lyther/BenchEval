from __future__ import annotations

from datetime import UTC, datetime

from bencheval.evidence import EvidenceRecord
from bencheval.report import generate_evidence_report


def _record(**overrides: object) -> EvidenceRecord:
    base: dict[str, object] = {
        "run_id": "run-001",
        "task_id": "be-core-c1-small-logic-patch",
        "model_id": "anthropic/claude-test",
        "execution_profile": "E1",
        "primary_pass": True,
        "partial_score": 0.8,
        "cost_usd": 0.5,
        "latency_sec": 30.0,
        "failure_labels": [],
        "artifact_paths": [],
        "verifier_log_path": None,
        "created_at": datetime(2026, 5, 29, tzinfo=UTC),
    }
    base.update(overrides)
    return EvidenceRecord(**base)


def test_report_contains_pass_rate_cost_failure_labels_and_warning() -> None:
    records = [
        _record(primary_pass=True),
        _record(
            task_id="be-core-a1-multi-file-repo-fix",
            primary_pass=False,
            failure_labels=["wrong_solution", "partial_solution"],
            cost_usd=1.0,
        ),
    ]
    md = generate_evidence_report(records)
    assert "Pass rate: 50.00% (1/2 eligible)" in md
    assert "Total cost (USD): 1.5000" in md
    assert "| wrong_solution | 1 |" in md
    assert "| be-core-c1-small-logic-patch |" in md
    assert "| local |" in md
    assert "Core-8" not in md
    assert "Core-16" not in md


def test_report_separates_eligible_pass_rate_from_execution_yield_and_zero_eligible() -> None:
    eligible_pass = _record(task_id="t1", primary_pass=True, adapter_id="gpqa-variants")
    eligible_fail = _record(
        task_id="t2",
        primary_pass=False,
        partial_score=0.0,
        failure_labels=["model_wrong_solution"],
        adapter_id="gpqa-variants",
    )
    excluded = _record(
        task_id="t3",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        failure_labels=["runtime_budget_exceeded"],
        counts_toward_pass_at_k=False,
        adapter_id="gpqa-variants",
    )
    mixed_md = generate_evidence_report([eligible_pass, eligible_fail, excluded])
    assert "Eligible attempts: 2 (excluded: 1)" in mixed_md
    assert "Pass rate: 50.00% (1/2 eligible)" in mixed_md
    assert "Execution yield (passed/attempted): 33.33% (1/3)" in mixed_md

    zero_elig_md = generate_evidence_report([excluded])
    assert "Pass rate: unavailable (0 eligible; 1/1 excluded)" in zero_elig_md
    assert "Total cost (USD): unavailable (unmetered)" in zero_elig_md


def test_sv1_native_score_summary_distinguishes_hle_a_b_cd_and_gpqa() -> None:
    hle_a = _record(
        run_id="hle-a",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        primary_pass=False,
        partial_score=0.5,
        cost_usd=0.0,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={
            "accuracy": 0.5,
            "correct": 1,
            "total": 2,
            "planned_sample_slots": 2,
            "judge_exit_interpretation": "known_post_artifact_small_slice_calibration_failure",
        },
        adapter_metadata={
            "evidence_shape": "aggregate_slice",
            "judge_exit_interpretation": "known_post_artifact_small_slice_calibration_failure",
        },
    )
    hle_b = _record(
        run_id="hle-b",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={"accuracy": 0.0, "correct": 0, "total": 2, "planned_sample_slots": 2},
        adapter_metadata={"evidence_shape": "aggregate_slice"},
    )
    hle_c_slots = [
        _record(
            run_id="hle-c",
            task_id=f"limit-{idx}",
            instance_id=f"limit-{idx}",
            benchmark_id="hle",
            slice_id="smoke",
            adapter_id="hle",
            primary_pass=False,
            partial_score=0.0,
            cost_usd=0.0,
            failure_class="runtime_config_drift",
            failure_labels=["runtime_config_drift"],
            interpretation_label="adapter_smoke",
            verifier_integrity_label="native",
            counts_toward_pass_at_k=False,
            native_score=None,
            adapter_metadata={},
        )
        for idx in (1, 2)
    ]
    gpqa = _record(
        run_id="gpqa-1",
        task_id="gpqa-diamond-smoke-aggregate",
        instance_id="gpqa-diamond-smoke-aggregate",
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        adapter_id="gpqa",
        primary_pass=True,
        partial_score=1.0,
        cost_usd=0.0,
        interpretation_label="adapter_smoke",
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={
            "accuracy": 1.0,
            "correct": 8,
            "total": 8,
            "unique_samples": 2,
            "epochs": 4,
            "planned_sample_slots": 2,
        },
        adapter_metadata={"evidence_shape": "aggregate_slice"},
    )

    md = generate_evidence_report([hle_a, hle_b, *hle_c_slots, gpqa])
    assert "## Native Score Summary" in md
    assert md.index("## Native Score Summary") < md.index("## Summary")
    assert "| hle-a | hle/smoke |" in md
    assert "1/2 judgments (50.00%)" in md
    assert "known_post_artifact_small_slice_calibration_failure" in md
    assert "| hle-b | hle/smoke |" in md
    assert "0/2 judgments (0.00%)" in md
    assert "| hle-c | hle/smoke |" in md
    assert "| Unavailable | No verdict |" in md
    assert "2 planned slots" in md
    assert "runtime_config_drift" in md
    assert "| gpqa-1 | gpqa-diamond/smoke |" in md
    assert "8/8 scored samples (100.00%) (2 unique x 4 epochs)" in md
    assert "| Passed |" in md


def test_sv1_native_score_summary_flags_conflicting_counts_and_mixed_authority() -> None:
    bad_hle = _record(
        run_id="hle-conflict",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        primary_pass=False,
        partial_score=0.5,
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={"accuracy": 0.9, "correct": 1, "total": 2, "planned_sample_slots": 2},
        adapter_metadata={"evidence_shape": "aggregate_slice"},
    )
    bad_gpqa = _record(
        run_id="gpqa-conflict",
        task_id="gpqa-diamond-smoke-aggregate",
        instance_id="gpqa-diamond-smoke-aggregate",
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        adapter_id="gpqa",
        primary_pass=True,
        partial_score=1.0,
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={
            "accuracy": 1.0,
            "correct": 5,
            "total": 5,
            "unique_samples": 2,
            "epochs": 4,
            "planned_sample_slots": 2,
        },
        adapter_metadata={"evidence_shape": "aggregate_slice"},
    )
    mixed_auth = [
        _record(run_id="mix-auth", task_id="t1", verifier_integrity_label="native"),
        _record(run_id="mix-auth", task_id="t2", verifier_integrity_label="bencheval"),
    ]

    md = generate_evidence_report([bad_hle, bad_gpqa, *mixed_auth])
    assert "accuracy_count_mismatch" in md
    assert "total_unique_epochs_mismatch" in md
    assert "mixed_scoring_authority" in md
    assert "Invalid/conflicting" in md


def test_sv1_aggregate_reports_never_pool_partial_scores_or_emit_pass_hat_k() -> None:
    from bencheval.stats import aggregate_pass_hat_k

    hle_a = _record(
        run_id="hle-a",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        primary_pass=False,
        partial_score=0.5,
        failure_class="model_wrong_solution",
        failure_labels=["model_wrong_solution"],
        verifier_integrity_label="native",
        counts_toward_pass_at_k=True,
        native_score={"accuracy": 0.5, "correct": 1, "total": 2, "planned_sample_slots": 2},
        adapter_metadata={"evidence_shape": "aggregate_slice"},
    )
    hle_b = hle_a.model_copy(
        update={
            "run_id": "hle-b",
            "partial_score": 0.0,
            "native_score": {"accuracy": 0.0, "correct": 0, "total": 2, "planned_sample_slots": 2},
        },
    )

    assert aggregate_pass_hat_k([hle_a, hle_b]) == {}
    combined_md = generate_evidence_report([hle_a, hle_b])
    assert "1/2 judgments (50.00%)" in combined_md
    assert "0/2 judgments (0.00%)" in combined_md
    assert "Repeat reliability (pass^k)" not in combined_md
    assert "Average partial score: 0.2500" not in combined_md
    assert "Tasks (attempts):" not in combined_md
    assert "not pooled across whole-slice records" in combined_md

    hle_c = [
        _record(
            run_id="hle-c",
            task_id=f"limit-{i}",
            instance_id=f"limit-{i}",
            benchmark_id="hle",
            slice_id="smoke",
            adapter_id="hle",
            primary_pass=False,
            partial_score=0.0,
            failure_class="runtime_config_drift",
            failure_labels=["runtime_config_drift"],
            verifier_integrity_label=None,
            counts_toward_pass_at_k=False,
            native_score=None,
            adapter_metadata={"adapter_id": "hle"},
        )
        for i in (1, 2)
    ]
    prelaunch_md = generate_evidence_report(hle_c)
    assert "Planned slots (prelaunch / unscored): 2 (0 executed attempts)" in prelaunch_md
    assert "Tasks (attempts):" not in prelaunch_md
    assert "Execution yield (passed/attempted):" not in prelaunch_md


def test_sv24_protocol_diff_and_disclosure_never_equate_unknowns_or_mask_partial_rows() -> None:
    """Reviewer F3: unknowns, fallback harness labels, and partial rows stay unverifiable."""
    from bencheval.score_summary import (
        ProtocolFieldValue,
        RunProtocolSnapshot,
        build_four_field_disclosure,
        diff_run_protocol_snapshots,
        extract_run_protocol_snapshots,
    )

    # 1. Explicit source="unknown" values never compare equal even with identical strings.
    s_left = RunProtocolSnapshot(
        run_id="r-left",
        benchmark_id="hle",
        slice_id="smoke",
        fields={
            "temperature": ProtocolFieldValue(
                "unknown", "unknown", "generation_config.generation_args.temperature"
            )
        },
        execution_outcomes={},
    )
    s_right = RunProtocolSnapshot(
        run_id="r-right",
        benchmark_id="hle",
        slice_id="smoke",
        fields={
            "temperature": ProtocolFieldValue(
                "unknown", "unknown", "generation_config.generation_args.temperature"
            )
        },
        execution_outcomes={},
    )
    diffs = diff_run_protocol_snapshots(s_left, s_right)
    assert diffs[0].status == "unknown"

    # 2. Uncaptured fallback/dirty harness labels, blank/"unknown" metadata, and partial
    # per-row metadata stay unknown and never compare equal or claim pinned provenance.
    r1a = _record(
        run_id="r1",
        task_id="t1",
        harness_version="bfcl-native-smoke",
        retrieval_audit="no_retrieval_observed",
        egress_control="blocked",
        adapter_metadata={"temperature": "0.0", "parser_version": "unknown"},
    )
    r1b = _record(
        run_id="r1",
        task_id="t2",
        harness_version="bfcl-native-smoke",
        retrieval_audit=None,
        egress_control=None,
        adapter_metadata={},
    )
    r2a = _record(
        run_id="r2",
        task_id="t1",
        harness_version="bfcl-native-smoke",
        adapter_metadata={"temperature": "0.0", "parser_version": "unknown"},
    )
    r2b = _record(
        run_id="r2",
        task_id="t2",
        harness_version="bfcl-native-smoke",
        adapter_metadata={},
    )
    snaps = extract_run_protocol_snapshots([r1a, r1b, r2a, r2b])
    assert len(snaps) == 2
    assert snaps[0].fields["harness_version"].source == "unknown"
    assert snaps[0].fields["temperature"].source == "unknown"
    assert snaps[0].fields["parser_version"].source == "unknown"

    pair_diffs = {d.field: d for d in diff_run_protocol_snapshots(snaps[0], snaps[1])}
    assert pair_diffs["harness_version"].status == "unknown"
    assert pair_diffs["temperature"].status == "unknown"
    assert pair_diffs["parser_version"].status == "unknown"

    disc = build_four_field_disclosure([r1a, r1b])
    assert "partial coverage 1/2 rows" in disc.exposure_controls["evaluation_time_exposure"]
    assert (
        "observed: retrieval_audit=no_retrieval_observed"
        not in disc.exposure_controls["evaluation_time_exposure"]
    )
    assert "pinned harness identity" not in disc.generation_provenance
