from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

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


def test_fsv03_fsv07_physical_calls_retries_aggregate_units_and_plan_only_provenance() -> None:
    """F-SV-03 & F-SV-07: CyberMetric retries, budget-skip zeros, GPQA unknown calls, prelaunch."""
    from bencheval.benchmark_plan import plan_control_plane
    from bencheval.control_plane_executor import (
        _execution_profile_for_plan,
        _record_budget_skip,
    )
    from bencheval.score_summary import (
        build_paired_item_accounting,
        extract_run_protocol_snapshots,
    )

    # 1. CyberMetric native_score['attempts'] counts retries accurately.
    cm_rows = [
        _record(
            run_id="cm-1",
            task_id=f"q{i}",
            instance_id=f"q{i}",
            benchmark_id="cybermetric-500",
            adapter_id="cybermetric",
            native_score={"attempts": att, "parsed": True},
        )
        for i, att in enumerate((5, 2, 1, 1, 1))
    ]
    cov, _ = build_paired_item_accounting(cm_rows, cm_rows)
    (cm_snap,) = extract_run_protocol_snapshots(cm_rows)
    assert cov.baseline_physical_calls == 10
    assert cm_snap.execution_outcomes["physical_calls"] == 10
    assert cm_snap.execution_outcomes["retries_observed"] == 5

    # 2. Executor budget-skip row records 0 physical calls and prelaunch_rejected_slots=1.
    plan = plan_control_plane(
        benchmark_id="terminal-bench",
        slice_id="smoke-5",
        runtime_id="claude-code",
        model_id="kimi-k2.7-code",
    )
    skip_row = _record_budget_skip(
        plan=plan,
        run_id="skip-run",
        instance_id=plan.instances[0].instance_id,
        execution_profile=_execution_profile_for_plan(plan),
        spent_cost_usd=plan.max_cost_usd,
        spent_wall_sec=0.0,
    )
    (skip_snap,) = extract_run_protocol_snapshots([skip_row])
    assert skip_snap.execution_outcomes["physical_calls"] == 0
    assert skip_snap.execution_outcomes["prelaunch_rejected_slots"] == 1

    # 3. GPQA aggregate without request telemetry: unique_items=2, physical_calls=None (unknown).
    gpqa_agg = _record(
        run_id="gpqa-agg",
        task_id="gpqa-diamond-smoke-aggregate",
        instance_id="gpqa-diamond-smoke-aggregate",
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        adapter_id="gpqa",
        primary_pass=True,
        partial_score=1.0,
        verifier_integrity_label="native",
        interpretation_label="adapter_smoke",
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
    (gpqa_snap,) = extract_run_protocol_snapshots([gpqa_agg])
    assert gpqa_snap.execution_outcomes["unique_items"] == 2
    assert gpqa_snap.execution_outcomes["scored_items"] == 8
    assert gpqa_snap.execution_outcomes["physical_calls"] is None

    # 4. Prelaunch drift with plan-copied provider_config_hash and provisional benchmark_version
    # never claims "dispatched" or "observed".
    prelaunch = _record(
        run_id="pre-1",
        task_id="limit-1",
        instance_id="limit-1",
        benchmark_id="hle",
        benchmark_version="provisional:hle",
        slice_id="smoke",
        adapter_id="hle",
        provider_config_hash="sha256:" + "1" * 64,
        primary_pass=False,
        partial_score=0.0,
        failure_class="runtime_config_drift",
        failure_labels=["runtime_config_drift"],
        counts_toward_pass_at_k=False,
        native_score=None,
        adapter_metadata={"adapter_id": "hle"},
    )
    (pre_snap,) = extract_run_protocol_snapshots([prelaunch])
    assert pre_snap.execution_outcomes["physical_calls"] == 0
    assert pre_snap.fields["provider_config_hash"].source == "requested"
    assert pre_snap.fields["benchmark_version"].source == "provisional"


def test_r3_02_hle_judge_provenance_tracks_judge_phase_independently() -> None:
    """R3-02: predictor launch without judge marks effective judge requested, not dispatched."""
    from bencheval.score_summary import extract_run_protocol_snapshots

    pred_only_fail = _record(
        run_id="hle-pred-fail",
        task_id="hle-smoke-aggregate",
        instance_id="hle-smoke-aggregate",
        benchmark_id="hle",
        benchmark_version="hle@5a81a4c7271a2a2a+data-6d0ee0602e8aea6b",
        slice_id="smoke",
        adapter_id="hle",
        model_id="gpt-5.2-2025-12-11",
        judge_model_id="gpt-5.3-chat-2026-03-03",
        primary_pass=False,
        partial_score=0.0,
        failure_class="harness_failure",
        failure_labels=["harness_failure"],
        counts_toward_pass_at_k=False,
        native_score={
            "prediction_returncode": 7,
            "judge_launched": False,
            "effective_judge_model_id": "gpt-5.3-chat-2026-03-03",
            "requested_max_completion_tokens": 8192,
        },
        adapter_metadata={
            "adapter_id": "hle",
            "process_launched": "true",
            "hle_prediction_launched": "true",
            "hle_prediction_completed": "false",
            "hle_judge_launched": "false",
            "hle_failed_phase": "predict",
            "hle_requested_max_completion_tokens": "8192",
            "effective_model_id": "gpt-5.2-2025-12-11",
            "effective_judge_model_id": "gpt-5.3-chat-2026-03-03",
        },
    )
    (snap_fail,) = extract_run_protocol_snapshots([pred_only_fail])
    assert snap_fail.fields["max_completion_tokens"].source == "dispatched"
    assert snap_fail.fields["effective_model_id"].source == "dispatched"
    assert snap_fail.fields["effective_judge_model_id"].source == "requested"
    md = generate_evidence_report([pred_only_fail])
    assert "effective_judge_model_id=gpt-5.3-chat-2026-03-03 (requested)" in md

    # Control: when judge actually launched, effective_judge_model_id is dispatched.
    judged_ok = pred_only_fail.model_copy(
        update={
            "run_id": "hle-judged-ok",
            "primary_pass": True,
            "partial_score": 1.0,
            "failure_class": None,
            "failure_labels": [],
            "counts_toward_pass_at_k": True,
            "native_score": {
                "accuracy": 1.0,
                "correct": 2,
                "total": 2,
                "judge_launched": True,
                "effective_judge_model_id": "gpt-5.3-chat-2026-03-03",
                "requested_max_completion_tokens": 8192,
            },
            "adapter_metadata": {
                **pred_only_fail.adapter_metadata,
                "evidence_shape": "aggregate_slice",
                "hle_prediction_completed": "true",
                "hle_judge_launched": "true",
            },
        }
    )
    (snap_ok,) = extract_run_protocol_snapshots([judged_ok])
    assert snap_ok.fields["effective_judge_model_id"].source == "dispatched"


def test_r5_01_retrieval_disclosure_requires_explicit_usable_coverage() -> None:
    """R5-01 / ADR-SV-04: negative disclosure requires explicit usable coverage metadata."""
    from bencheval.score_summary import build_four_field_disclosure

    legacy_fail = _record(
        run_id="legacy-fail",
        task_id="fix-git",
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        adapter_id="terminal-bench-harbor",
        primary_pass=False,
        partial_score=0.0,
        failure_class="runtime_launch_failure",
        counts_toward_pass_at_k=False,
        egress_control="uncontrolled",
        retrieval_audit="no_retrieval_observed",
        adapter_metadata={"retrieval_audit_sha256": "abc123"},
    )
    legacy_real = legacy_fail.model_copy(
        update={
            "run_id": "legacy-real",
            "failure_class": "model_wrong_solution",
            "counts_toward_pass_at_k": True,
        }
    )
    current_usable = legacy_real.model_copy(
        update={
            "run_id": "current-usable",
            "adapter_metadata": {
                "retrieval_audit_sha256": "def456",
                "retrieval_audit_coverage": "usable",
            },
        }
    )
    current_not_run = legacy_fail.model_copy(
        update={
            "run_id": "current-not-run",
            "retrieval_audit": "not_run",
            "adapter_metadata": {
                "retrieval_audit_sha256": "ghi789",
                "retrieval_audit_coverage": "no_agent_material",
            },
        }
    )
    current_alert_usable = current_usable.model_copy(
        update={
            "run_id": "current-alert",
            "retrieval_audit": "retrieval_observed",
        }
    )
    current_alert_incomplete = legacy_fail.model_copy(
        update={
            "run_id": "current-alert-incomplete",
            "retrieval_audit": "retrieval_observed",
            "adapter_metadata": {
                "retrieval_audit_sha256": "jkl012",
                "retrieval_audit_coverage": "no_agent_material",
            },
        }
    )
    legacy_alert = legacy_real.model_copy(
        update={
            "run_id": "legacy-alert",
            "retrieval_audit": "retrieval_observed",
        }
    )
    model_only = _record(
        run_id="hle-model-only",
        task_id="hle-smoke-aggregate",
        benchmark_id="hle",
        slice_id="smoke",
        adapter_id="hle",
        egress_control="not_applicable",
        retrieval_audit="not_run",
        adapter_metadata={},
    )
    inconsistent_usable = current_not_run.model_copy(
        update={
            "run_id": "inconsistent-usable",
            "adapter_metadata": {"retrieval_audit_coverage": "usable"},
        }
    )

    # 1. Historical negative verdicts lacking coverage stay unverifiable and keep recorded verdict.
    for row in (legacy_fail, legacy_real):
        ev_ctrl = build_four_field_disclosure([row]).exposure_controls["evaluation_time_exposure"]
        assert not ev_ctrl.startswith("observed:"), ev_ctrl
        assert "unverifiable" in ev_ctrl
        assert "no_retrieval_observed" in ev_ctrl
        assert "observation coverage unknown: 0/1 usable, 1/1 missing coverage metadata" in ev_ctrl
        assert ev_ctrl in generate_evidence_report([row])

    # 2. Mixed legacy + current usable reports partial coverage with usable denominator.
    mixed_ctrl = build_four_field_disclosure([legacy_fail, current_usable]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert not mixed_ctrl.startswith("observed:"), mixed_ctrl
    assert "unverifiable" in mixed_ctrl
    assert "partial observation coverage: 1/2 usable, 1/2 missing coverage metadata" in mixed_ctrl

    # 3. Current all-usable negative survives as observed.
    usable_ctrl = build_four_field_disclosure([current_usable]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert usable_ctrl.startswith("observed: retrieval_audit=no_retrieval_observed")
    assert "coverage=usable (1/1 rows)" in usable_ctrl
    assert "unverifiable" not in usable_ctrl

    # 4. Current not_run and mixed current usable + not_run stay unverifiable with coverage detail.
    not_run_ctrl = build_four_field_disclosure([current_not_run]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert not not_run_ctrl.startswith("observed:")
    assert "unverifiable" in not_run_ctrl
    assert "non-usable=no_agent_material" in not_run_ctrl

    cur_partial_ctrl = build_four_field_disclosure(
        [current_usable, current_not_run]
    ).exposure_controls["evaluation_time_exposure"]
    assert not cur_partial_ctrl.startswith("observed:")
    assert (
        "partial observation coverage: 1/2 usable, non-usable=no_agent_material" in cur_partial_ctrl
    )

    # 5. Positive alerts always survive; incomplete or legacy coverage discloses the limitation.
    alert_ok = build_four_field_disclosure([current_alert_usable]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert alert_ok == "alert: retrieval_observed in trial audit"

    alert_inc = build_four_field_disclosure([current_alert_incomplete]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert alert_inc.startswith("alert: retrieval_observed in trial audit")
    assert "0/1 usable" in alert_inc
    assert "non-usable=no_agent_material" in alert_inc
    assert alert_inc in generate_evidence_report([current_alert_incomplete])

    alert_leg = build_four_field_disclosure([legacy_alert]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert alert_leg.startswith("alert: retrieval_observed in trial audit")
    assert "observation coverage unknown: 0/1 usable, 1/1 missing coverage metadata" in alert_leg

    # 6. Model-only not_applicable stays unchanged; inconsistent not_run+usable fails closed.
    assert (
        build_four_field_disclosure([model_only]).exposure_controls["evaluation_time_exposure"]
        == "not_applicable (model-only host lane; no container agent)"
    )

    inconsistent_ctrl = build_four_field_disclosure([inconsistent_usable]).exposure_controls[
        "evaluation_time_exposure"
    ]
    assert not inconsistent_ctrl.startswith("observed:")
    assert "inconsistent:not_run" in inconsistent_ctrl


def test_r6_01_disclosure_deduplicates_replayed_rows_across_report_and_protocol_diff(
    tmp_path: Path,
) -> None:
    """R6-01: replayed JSONL rows never inflate disclosure coverage; conflicts stay refused."""
    from bencheval.application.operations import OperatorOperations
    from bencheval.exceptions import EvidenceValidationError
    from bencheval.score_summary import (
        build_four_field_disclosure,
        extract_run_protocol_snapshots,
        summarize_native_scores,
    )

    cur_usable = _record(
        run_id="run-cur",
        task_id="fix-git",
        instance_id="fix-git",
        benchmark_id="terminal-bench",
        slice_id="tier1-one",
        adapter_id="terminal-bench-harbor",
        primary_pass=False,
        partial_score=0.0,
        failure_class="model_wrong_solution",
        counts_toward_pass_at_k=True,
        egress_control="uncontrolled",
        retrieval_audit="no_retrieval_observed",
        adapter_metadata={"retrieval_audit_coverage": "usable"},
    )
    leg_missing = cur_usable.model_copy(
        update={
            "run_id": "run-leg",
            "adapter_metadata": {},
        }
    )
    cur_alert = cur_usable.model_copy(
        update={
            "run_id": "run-alert",
            "retrieval_audit": "retrieval_observed",
            "adapter_metadata": {"retrieval_audit_coverage": "usable"},
        }
    )

    def _write_rows(path: Path, rows: list[EvidenceRecord]) -> None:
        path.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")

    def _extract_eval_time(markdown: str) -> str:
        return next(
            line.split("evaluation_time_exposure=", 1)[1]
            for line in markdown.splitlines()
            if "evaluation_time_exposure=" in line
        )

    ops = OperatorOperations()

    # 1. Exact replay invariance: [1x, 1x], [3x, 1x], and [1x, 3x] agree across all surfaces.
    for idx, (left_n, right_n) in enumerate(((1, 1), (3, 1), (1, 3))):
        left_rows = [cur_usable] * left_n
        right_rows = [leg_missing] * right_n
        left_path = tmp_path / f"left-{idx}.jsonl"
        right_path = tmp_path / f"right-{idx}.jsonl"
        _write_rows(left_path, left_rows)
        _write_rows(right_path, right_rows)

        report_ctrl = _extract_eval_time(generate_evidence_report(left_rows + right_rows))
        direct_ctrl = build_four_field_disclosure(left_rows + right_rows).exposure_controls[
            "evaluation_time_exposure"
        ]
        diff_ctrl = ops.protocol_diff(left_path, right_path).disclosure["exposure_controls"][
            "evaluation_time_exposure"
        ]
        assert report_ctrl.startswith("unverifiable")
        assert "1/2 usable, 1/2 missing coverage metadata" in report_ctrl
        assert direct_ctrl == report_ctrl
        assert diff_ctrl == report_ctrl

    # 2. Positive alert replay preserves alert and deduplicated 1/2 usable denominator.
    alert_left = tmp_path / "alert-left.jsonl"
    alert_right = tmp_path / "alert-right.jsonl"
    alert_rows = [cur_alert] * 3
    _write_rows(alert_left, alert_rows)
    _write_rows(alert_right, [leg_missing])
    alert_report = _extract_eval_time(generate_evidence_report([*alert_rows, leg_missing]))
    alert_diff = ops.protocol_diff(alert_left, alert_right).disclosure["exposure_controls"][
        "evaluation_time_exposure"
    ]
    assert alert_report.startswith("alert:")
    assert "1/2 usable" in alert_report
    assert alert_diff == alert_report

    # 3. Two distinct physical launches of the same item remain independently counted (2/3 usable).
    launch_1 = cur_usable.model_copy(
        update={"logical_attempt_number": 1, "physical_launch_id": "trial-1"}
    )
    launch_2 = cur_usable.model_copy(
        update={"logical_attempt_number": 2, "physical_launch_id": "trial-2"}
    )
    two_left = tmp_path / "two-launches.jsonl"
    one_right = tmp_path / "one-legacy.jsonl"
    _write_rows(two_left, [launch_1, launch_2])
    _write_rows(one_right, [leg_missing])
    two_report = _extract_eval_time(generate_evidence_report([launch_1, launch_2, leg_missing]))
    two_diff = ops.protocol_diff(two_left, one_right).disclosure["exposure_controls"][
        "evaluation_time_exposure"
    ]
    assert "2/3 usable" in two_report
    assert two_diff == two_report

    # 4. Conflicting duplicate attempt records are refused across all three entry points.
    conflicting = cur_usable.model_copy(update={"latency_sec": cur_usable.latency_sec + 1.0})
    conflict_left = tmp_path / "conflict-left.jsonl"
    _write_rows(conflict_left, [cur_usable, conflicting])
    with pytest.raises(EvidenceValidationError, match="conflicting duplicate attempt"):
        ops.protocol_diff(conflict_left, one_right)
    with pytest.raises(EvidenceValidationError, match="conflicting duplicate attempt"):
        extract_run_protocol_snapshots([cur_usable, conflicting])
    precomputed = summarize_native_scores([cur_usable])
    with pytest.raises(EvidenceValidationError, match="conflicting duplicate attempt"):
        build_four_field_disclosure([cur_usable, conflicting], summaries=precomputed)


def test_codex_pr30_bfcl_category_aggregates_preserve_native_metric_and_case_counts(
    tmp_path: Path,
) -> None:
    """PR #30 review: BFCL category rows preserve case counts/accuracy instead of 0/1 tasks."""
    import json

    from bencheval.bfcl_native_adapter import BfclCliResult, parse_bfcl_instance_outcome
    from bencheval.score_summary import (
        extract_run_protocol_snapshots,
        format_native_score_line,
        summarize_native_scores,
    )

    # 1. Fresh category outcome parsed from official BFCL score artifact (198/200 = 99%).
    art = tmp_path / "bfcl-cat"
    score_dir = art / "scores"
    score_file = score_dir / "gpt-5.2-2025-12-11" / "non_live" / "BFCL_v4_simple_python_score.json"
    score_file.parent.mkdir(parents=True)
    score_file.write_text(
        "\n".join(
            [
                json.dumps({"accuracy": 0.99, "correct_count": 198, "total_count": 200}),
                json.dumps({"id": "simple_python_1", "valid": False}),
                json.dumps({"id": "simple_python_2", "valid": False}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    out = parse_bfcl_instance_outcome(
        instance_id="simple_python",
        cli=BfclCliResult(0, "", "", 5.0, ("bfcl", "evaluate", "--test-category", "simple_python")),
        artifacts_dir=art,
        repo_root=tmp_path,
        harness_version="bfcl-eval@2026.3.23",
        score_dir=score_dir,
        model_id="gpt-5.2-2025-12-11",
    )
    assert out.primary_pass is False
    assert out.partial_score == pytest.approx(0.99)
    assert out.native_score["correct_count"] == 198
    assert out.native_score["total_count"] == 200
    assert out.adapter_metadata["evidence_shape"] == "category_aggregate"

    fresh_row = _record(
        run_id="bfcl-cat-fresh",
        task_id="simple_python",
        instance_id="simple_python",
        benchmark_id="bfcl-v4",
        slice_id="smoke-5",
        adapter_id="bfcl",
        harness_kind="bfcl-native",
        harness_version="bfcl-eval@2026.3.23",
        model_id="gpt-5.2-2025-12-11",
        backend="inspect",
        primary_pass=out.primary_pass,
        partial_score=out.partial_score,
        failure_class=out.failure_class,
        counts_toward_pass_at_k=True,
        verifier_integrity_label="native",
        interpretation_label="adapter_smoke",
        native_score=dict(out.native_score),
        adapter_metadata=dict(out.adapter_metadata),
    )
    (fresh_summary,) = summarize_native_scores([fresh_row])
    assert fresh_summary.evidence_shape == "category_aggregate"
    assert fresh_summary.score_status == "scored"
    assert fresh_summary.unit == "cases"
    assert (fresh_summary.native_correct, fresh_summary.native_total) == (198, 200)
    assert fresh_summary.native_accuracy == pytest.approx(0.99)
    assert fresh_summary.whole_slice_outcome == "failed"
    assert (
        format_native_score_line(fresh_summary)
        == "Native accuracy: 198/200 cases (99.00%) | Whole slice: Failed"
    )
    (fresh_snap,) = extract_run_protocol_snapshots([fresh_row])
    assert fresh_snap.execution_outcomes["unique_items"] == 200
    assert fresh_snap.execution_outcomes["scored_items"] == 200
    assert fresh_snap.execution_outcomes["physical_calls"] is None
    fresh_md = generate_evidence_report([fresh_row])
    assert "198/200 cases (99.00%)" in fresh_md
    assert "0/1 tasks (0.00%)" not in fresh_md
    assert "unique_items=200, physical_calls=unknown, scored_items=200" in fresh_md

    # 2. Historical count-less BFCL category row (only native_score.accuracy=0.99).
    hist_row = fresh_row.model_copy(
        update={
            "run_id": "bfcl-cat-hist",
            "native_score": {"returncode": 0, "backend": "inspect", "accuracy": 0.99},
            "adapter_metadata": {"adapter_id": "bfcl", "harness_kind": "bfcl-native"},
        }
    )
    (hist_summary,) = summarize_native_scores([hist_row])
    assert hist_summary.evidence_shape == "category_aggregate"
    assert hist_summary.score_status == "scored"
    assert hist_summary.unit == "categories"
    assert hist_summary.native_correct is None
    assert hist_summary.native_total is None
    assert hist_summary.native_accuracy == pytest.approx(0.99)
    assert hist_summary.whole_slice_outcome == "failed"
    hist_line = format_native_score_line(hist_summary)
    assert "99.00%" in hist_line and "0/1 tasks" not in hist_line
    (hist_snap,) = extract_run_protocol_snapshots([hist_row])
    assert hist_snap.execution_outcomes["unique_items"] is None
    assert hist_snap.execution_outcomes["scored_items"] is None
    assert hist_snap.execution_outcomes["physical_calls"] is None
    hist_md = generate_evidence_report([hist_row])
    assert "99.00% (1 category; case counts uncaptured)" in hist_md
    assert "unique_items=unknown, physical_calls=unknown, scored_items=unknown" in hist_md

    # 3. Exact-case BFCL row stays per-instance (1 task, 1 scored item, 1 physical call).
    exact_row = hist_row.model_copy(
        update={
            "run_id": "bfcl-exact-case",
            "task_id": "simple_python_0",
            "instance_id": "simple_python_0",
            "slice_id": "exposure-plumbing-5",
            "primary_pass": False,
            "partial_score": 0.0,
            "native_score": {"returncode": 0, "backend": "inspect", "accuracy": 0.0},
        }
    )
    (exact_summary,) = summarize_native_scores([exact_row])
    assert exact_summary.evidence_shape == "per_instance"
    assert exact_summary.unit == "tasks"
    assert (exact_summary.native_correct, exact_summary.native_total) == (0, 1)
    assert exact_summary.whole_slice_outcome == "not_applicable"
    (exact_snap,) = extract_run_protocol_snapshots([exact_row])
    assert exact_snap.execution_outcomes["unique_items"] == 1
    assert exact_snap.execution_outcomes["scored_items"] == 1
    assert exact_snap.execution_outcomes["physical_calls"] == 1
