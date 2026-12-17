"""Pure interpretation of stored native scoring units, counts, and comparison units.

This module never touches the filesystem, invokes an adapter or grader, or
imports UI dependencies. It interprets already-loaded :class:`EvidenceRecord`
rows and separates native accuracy, whole-slice pass flags, unavailable
judgments, and conflicting metadata (architecture §25.2–§25.3).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from bencheval.evidence import EvidenceRecord, eligible_for_pass_at_k
from bencheval.exceptions import ComparisonError, EvidenceValidationError
from bencheval.stats import _evaluated_config_key, deduplicate_attempt_records

ScoreStatus = Literal["scored", "unavailable", "invalid_or_conflicting"]
ScoreUnit = Literal["judgments", "scored_samples", "tasks", "unknown"]
WholeSliceOutcome = Literal["passed", "failed", "no_verdict", "not_applicable"]
EvidenceShapeKind = Literal["aggregate_slice", "per_instance", "prelaunch_or_unscored", "mixed"]

_AGGREGATE_ADAPTER_IDS = frozenset({"gpqa", "hle"})
_ACCURACY_TOL = 1e-9


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _as_finite_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    return fval if math.isfinite(fval) else None


def _as_positive_int(value: object) -> int | None:
    if _is_int(value) and int(value) > 0:  # type: ignore[arg-type]
        return int(value)  # type: ignore[arg-type]
    return None


def _as_non_negative_int(value: object) -> int | None:
    if _is_int(value) and int(value) >= 0:  # type: ignore[arg-type]
        return int(value)  # type: ignore[arg-type]
    return None


def _unit_for_adapter(adapter_id: str | None) -> ScoreUnit:
    if adapter_id == "hle":
        return "judgments"
    if adapter_id == "gpqa":
        return "scored_samples"
    if adapter_id is not None:
        return "tasks"
    return "tasks"


def is_aggregate_evidence_record(record: EvidenceRecord) -> bool:
    """Return True when a record represents or belongs to a whole-slice aggregate lane.

    Detects aggregate shape even when metadata is incomplete by checking the
    known aggregate adapters (``gpqa``, ``hle``), explicit ``evidence_shape``,
    or aggregate task/instance identifier suffixes.
    """
    if record.adapter_id in _AGGREGATE_ADAPTER_IDS:
        return True
    meta = record.adapter_metadata
    if isinstance(meta, Mapping) and meta.get("evidence_shape") == "aggregate_slice":
        return True
    if record.instance_id is not None and record.instance_id.endswith("-aggregate"):
        return True
    return record.task_id.endswith("-aggregate")


def require_per_instance_comparison_unit(
    baseline: Sequence[EvidenceRecord],
    current: Sequence[EvidenceRecord],
    *,
    baseline_label: str | None = None,
    current_label: str | None = None,
) -> None:
    """Refuse per-instance comparisons when either side holds whole-slice evidence.

    Implements ADR-SV-02: prevents comparing whole-slice ``primary_pass`` flags
    as if they were per-question outcomes, directing the operator to inspect
    each run's native report instead.
    """
    base_agg = any(is_aggregate_evidence_record(row) for row in baseline)
    cur_agg = any(is_aggregate_evidence_record(row) for row in current)
    if not (base_agg or cur_agg):
        return

    adapters = sorted(
        {
            row.adapter_id
            for row in (*baseline, *current)
            if row.adapter_id is not None and is_aggregate_evidence_record(row)
        },
    )
    adapter_desc = ", ".join(adapters) if adapters else "aggregate_slice"
    base_cmd = (
        f"bencheval report {baseline_label}"
        if baseline_label
        else "bencheval report <baseline-evidence.jsonl>"
    )
    cur_cmd = (
        f"bencheval report {current_label}"
        if current_label
        else "bencheval report <current-evidence.jsonl>"
    )
    raise ComparisonError(
        f"unsupported comparison unit: whole-slice aggregate evidence ({adapter_desc}) cannot be "
        "compared with per-instance pass-rate deltas; inspect each native report separately: "
        f"`{base_cmd}` and `{cur_cmd}`",
    )


@dataclass(frozen=True, slots=True)
class RunNativeScoreSummary:
    """Native score interpretation for one distinct ``(run_id, config)`` group."""

    run_id: str
    benchmark_id: str | None
    slice_id: str | None
    benchmark_version: str | None
    adapter_id: str | None
    model_id: str
    judge_model_id: str | None
    interpretation_label: str | None
    scoring_authority: str
    evidence_shape: EvidenceShapeKind
    score_status: ScoreStatus
    unit: ScoreUnit
    planned_slots: int | None
    native_correct: int | None
    native_total: int | None
    native_accuracy: float | None
    whole_slice_outcome: WholeSliceOutcome
    unique_samples: int | None = None
    epochs: int | None = None
    eligible_rows: int = 0
    total_rows: int = 0
    failure_classes: tuple[str, ...] = ()
    caveats: tuple[str, ...] = ()
    reason_codes: tuple[str, ...] = ()
    diagnostic_raw_values: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "benchmark_id": self.benchmark_id,
            "slice_id": self.slice_id,
            "benchmark_version": self.benchmark_version,
            "adapter_id": self.adapter_id,
            "model_id": self.model_id,
            "judge_model_id": self.judge_model_id,
            "interpretation_label": self.interpretation_label,
            "scoring_authority": self.scoring_authority,
            "evidence_shape": self.evidence_shape,
            "score_status": self.score_status,
            "unit": self.unit,
            "planned_slots": self.planned_slots,
            "native_correct": self.native_correct,
            "native_total": self.native_total,
            "native_accuracy": self.native_accuracy,
            "whole_slice_outcome": self.whole_slice_outcome,
            "unique_samples": self.unique_samples,
            "epochs": self.epochs,
            "eligible_rows": self.eligible_rows,
            "total_rows": self.total_rows,
            "failure_classes": list(self.failure_classes),
            "caveats": list(self.caveats),
            "reason_codes": list(self.reason_codes),
            "diagnostic_raw_values": dict(self.diagnostic_raw_values),
        }


def _collect_failures(rows: Sequence[EvidenceRecord]) -> tuple[str, ...]:
    labels: set[str] = set()
    for row in rows:
        if row.failure_class:
            labels.add(row.failure_class)
        for lbl in row.failure_labels:
            if lbl:
                labels.add(lbl)
    return tuple(sorted(labels))


def _resolve_authority(rows: Sequence[EvidenceRecord]) -> tuple[str, bool]:
    labels = {
        row.verifier_integrity_label for row in rows if row.verifier_integrity_label is not None
    }
    if len(labels) > 1 and "native" in labels and "bencheval" in labels:
        return ("mixed", True)
    if len(labels) == 1:
        return (next(iter(labels)), False)
    if labels:
        return (",".join(sorted(labels)), False)
    return ("unknown", False)


def _summarize_aggregate_row(
    row: EvidenceRecord,
    *,
    authority: str,
    group_size: int,
    failure_classes: tuple[str, ...],
) -> RunNativeScoreSummary:
    adapter_id = row.adapter_id
    unit: ScoreUnit = (
        "judgments"
        if adapter_id == "hle"
        else ("scored_samples" if adapter_id == "gpqa" else "unknown")
    )
    meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
    native = row.native_score if isinstance(row.native_score, Mapping) else None
    planned_slots = _as_positive_int(native.get("planned_sample_slots")) if native else None
    caveats: list[str] = []
    if row.interpretation_label == "adapter_smoke":
        caveats.append("smoke slice: descriptive only, not for model ranking")

    judge_interp = meta.get("judge_exit_interpretation") or (
        native.get("judge_exit_interpretation") if native else None
    )
    if judge_interp == "known_post_artifact_small_slice_calibration_failure":
        caveats.append(
            "known_post_artifact_small_slice_calibration_failure: "
            "post-judging calibration exception applies",
        )

    is_elig = eligible_for_pass_at_k(row)
    eligible_count = 1 if is_elig else 0

    if not is_elig or native is None or native.get("accuracy") is None:
        reasons = ["no_native_judgment"]
        if failure_classes:
            reasons.extend(f"failure:{lbl}" for lbl in failure_classes)
        return RunNativeScoreSummary(
            run_id=row.run_id,
            benchmark_id=row.benchmark_id,
            slice_id=row.slice_id,
            benchmark_version=row.benchmark_version,
            adapter_id=adapter_id,
            model_id=row.model_id,
            judge_model_id=row.judge_model_id,
            interpretation_label=row.interpretation_label,
            scoring_authority=authority,
            evidence_shape="aggregate_slice",
            score_status="unavailable",
            unit=unit,
            planned_slots=planned_slots,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=eligible_count,
            total_rows=group_size,
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=tuple(dict.fromkeys(reasons)),
        )

    raw_acc = native.get("accuracy")
    raw_correct = native.get("correct")
    raw_total = native.get("total")
    raw_unique = native.get("unique_samples")
    raw_epochs = native.get("epochs")
    raw_diag: dict[str, object] = {
        "accuracy": raw_acc,
        "correct": raw_correct,
        "total": raw_total,
        "primary_pass": row.primary_pass,
        "partial_score": row.partial_score,
    }
    if raw_unique is not None:
        raw_diag["unique_samples"] = raw_unique
    if raw_epochs is not None:
        raw_diag["epochs"] = raw_epochs
    if planned_slots is not None:
        raw_diag["planned_sample_slots"] = planned_slots

    conflicts: list[str] = []
    acc = _as_finite_float(raw_acc)
    if acc is None or not (0.0 <= acc <= 1.0):
        conflicts.append("invalid_native_accuracy")
    total = _as_positive_int(raw_total)
    if total is None:
        conflicts.append("invalid_native_total")
    correct = _as_non_negative_int(raw_correct)
    if correct is None or (total is not None and correct > total):
        conflicts.append("invalid_native_correct")

    if acc is not None and total is not None and correct is not None:
        if abs((correct / total) - acc) > _ACCURACY_TOL:
            conflicts.append("accuracy_count_mismatch")
        if abs(row.partial_score - acc) > _ACCURACY_TOL:
            conflicts.append("partial_score_accuracy_mismatch")
        expected_whole_pass = correct == total
        if row.primary_pass != expected_whole_pass:
            conflicts.append("primary_pass_count_mismatch")

    unique_samples: int | None = None
    epochs: int | None = None
    if adapter_id == "hle":
        if planned_slots is not None and total is not None and total != planned_slots:
            conflicts.append("total_planned_slots_mismatch")
    elif adapter_id == "gpqa":
        if raw_unique is not None:
            unique_samples = _as_positive_int(raw_unique)
            if unique_samples is None:
                conflicts.append("invalid_unique_samples")
        if raw_epochs is not None:
            epochs = _as_positive_int(raw_epochs)
            if epochs is None:
                conflicts.append("invalid_epochs")
        if (
            unique_samples is not None
            and planned_slots is not None
            and unique_samples != planned_slots
        ):
            conflicts.append("unique_samples_planned_slots_mismatch")
        if (
            unique_samples is not None
            and epochs is not None
            and total is not None
            and total != unique_samples * epochs
        ):
            conflicts.append("total_unique_epochs_mismatch")
        elif (
            unique_samples is not None
            and epochs is None
            and total is not None
            and total < unique_samples
        ):
            conflicts.append("total_less_than_unique_samples")
        elif (
            unique_samples is None
            and epochs is None
            and planned_slots is not None
            and total is not None
            and total != planned_slots
        ):
            conflicts.append("total_planned_slots_mismatch")

    if conflicts:
        return RunNativeScoreSummary(
            run_id=row.run_id,
            benchmark_id=row.benchmark_id,
            slice_id=row.slice_id,
            benchmark_version=row.benchmark_version,
            adapter_id=adapter_id,
            model_id=row.model_id,
            judge_model_id=row.judge_model_id,
            interpretation_label=row.interpretation_label,
            scoring_authority=authority,
            evidence_shape="aggregate_slice",
            score_status="invalid_or_conflicting",
            unit=unit,
            planned_slots=planned_slots,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            unique_samples=unique_samples,
            epochs=epochs,
            eligible_rows=eligible_count,
            total_rows=group_size,
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=tuple(dict.fromkeys(conflicts)),
            diagnostic_raw_values=raw_diag,
        )

    assert correct is not None and total is not None and acc is not None
    return RunNativeScoreSummary(
        run_id=row.run_id,
        benchmark_id=row.benchmark_id,
        slice_id=row.slice_id,
        benchmark_version=row.benchmark_version,
        adapter_id=adapter_id,
        model_id=row.model_id,
        judge_model_id=row.judge_model_id,
        interpretation_label=row.interpretation_label,
        scoring_authority=authority,
        evidence_shape="aggregate_slice",
        score_status="scored",
        unit=unit,
        planned_slots=planned_slots,
        native_correct=correct,
        native_total=total,
        native_accuracy=acc,
        whole_slice_outcome="passed" if row.primary_pass else "failed",
        unique_samples=unique_samples,
        epochs=epochs,
        eligible_rows=eligible_count,
        total_rows=group_size,
        failure_classes=failure_classes,
        caveats=tuple(caveats),
        reason_codes=(),
    )


def _summarize_group(group: Sequence[EvidenceRecord]) -> RunNativeScoreSummary:
    first = group[0]
    authority, mixed_authority = _resolve_authority(group)
    failure_classes = _collect_failures(group)
    eligible = [row for row in group if eligible_for_pass_at_k(row)]

    if mixed_authority:
        return RunNativeScoreSummary(
            run_id=first.run_id,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            benchmark_version=first.benchmark_version,
            adapter_id=first.adapter_id,
            model_id=first.model_id,
            judge_model_id=first.judge_model_id,
            interpretation_label=first.interpretation_label,
            scoring_authority="mixed",
            evidence_shape="mixed",
            score_status="invalid_or_conflicting",
            unit="unknown",
            planned_slots=None,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=len(eligible),
            total_rows=len(group),
            failure_classes=failure_classes,
            reason_codes=("mixed_scoring_authority",),
        )

    agg_rows = [
        row
        for row in group
        if (
            isinstance(row.adapter_metadata, Mapping)
            and row.adapter_metadata.get("evidence_shape") == "aggregate_slice"
        )
        or (row.instance_id is not None and row.instance_id.endswith("-aggregate"))
        or row.task_id.endswith("-aggregate")
    ]
    is_agg_adapter = first.adapter_id in _AGGREGATE_ADAPTER_IDS

    if agg_rows:
        if len(group) == 1:
            return _summarize_aggregate_row(
                group[0],
                authority=authority,
                group_size=1,
                failure_classes=failure_classes,
            )
        return RunNativeScoreSummary(
            run_id=first.run_id,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            benchmark_version=first.benchmark_version,
            adapter_id=first.adapter_id,
            model_id=first.model_id,
            judge_model_id=first.judge_model_id,
            interpretation_label=first.interpretation_label,
            scoring_authority=authority,
            evidence_shape="mixed",
            score_status="invalid_or_conflicting",
            unit=_unit_for_adapter(first.adapter_id),
            planned_slots=None,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=len(eligible),
            total_rows=len(group),
            failure_classes=failure_classes,
            reason_codes=("multiple_aggregate_or_mixed_rows",),
        )

    if is_agg_adapter and not eligible:
        # Prelaunch / launch-time failure across planned slots (e.g. HLE C & D):
        # no native judgment was produced, even when partial_score == 0.0.
        reasons = ["no_native_judgment"]
        if failure_classes:
            reasons.extend(f"failure:{lbl}" for lbl in failure_classes)
        return RunNativeScoreSummary(
            run_id=first.run_id,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            benchmark_version=first.benchmark_version,
            adapter_id=first.adapter_id,
            model_id=first.model_id,
            judge_model_id=first.judge_model_id,
            interpretation_label=first.interpretation_label,
            scoring_authority=authority,
            evidence_shape="prelaunch_or_unscored",
            score_status="unavailable",
            unit=_unit_for_adapter(first.adapter_id),
            planned_slots=len(group),
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=0,
            total_rows=len(group),
            failure_classes=failure_classes,
            reason_codes=tuple(dict.fromkeys(reasons)),
        )

    if is_agg_adapter:
        # Eligible rows for an aggregate adapter without aggregate_slice metadata.
        return RunNativeScoreSummary(
            run_id=first.run_id,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            benchmark_version=first.benchmark_version,
            adapter_id=first.adapter_id,
            model_id=first.model_id,
            judge_model_id=first.judge_model_id,
            interpretation_label=first.interpretation_label,
            scoring_authority=authority,
            evidence_shape="mixed",
            score_status="invalid_or_conflicting",
            unit=_unit_for_adapter(first.adapter_id),
            planned_slots=None,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=len(eligible),
            total_rows=len(group),
            failure_classes=failure_classes,
            reason_codes=("missing_aggregate_slice_shape",),
        )

    # Ordinary per-instance adapter / legacy records.
    caveats: list[str] = []
    excluded = len(group) - len(eligible)
    if excluded > 0:
        caveats.append(f"{excluded}/{len(group)} attempts ineligible and excluded from native rate")
    if first.interpretation_label == "adapter_smoke":
        caveats.append("smoke slice: descriptive only, not for model ranking")

    if not eligible:
        reasons = ["zero_eligible_attempts"]
        if failure_classes:
            reasons.extend(f"failure:{lbl}" for lbl in failure_classes)
        return RunNativeScoreSummary(
            run_id=first.run_id,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            benchmark_version=first.benchmark_version,
            adapter_id=first.adapter_id,
            model_id=first.model_id,
            judge_model_id=first.judge_model_id,
            interpretation_label=first.interpretation_label,
            scoring_authority=authority,
            evidence_shape="per_instance",
            score_status="unavailable",
            unit="tasks",
            planned_slots=None,
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="not_applicable",
            eligible_rows=0,
            total_rows=len(group),
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=tuple(dict.fromkeys(reasons)),
        )

    passed = sum(1 for row in eligible if row.primary_pass)
    total = len(eligible)
    return RunNativeScoreSummary(
        run_id=first.run_id,
        benchmark_id=first.benchmark_id,
        slice_id=first.slice_id,
        benchmark_version=first.benchmark_version,
        adapter_id=first.adapter_id,
        model_id=first.model_id,
        judge_model_id=first.judge_model_id,
        interpretation_label=first.interpretation_label,
        scoring_authority=authority,
        evidence_shape="per_instance",
        score_status="scored",
        unit="tasks",
        planned_slots=None,
        native_correct=passed,
        native_total=total,
        native_accuracy=passed / total,
        whole_slice_outcome="not_applicable",
        eligible_rows=total,
        total_rows=len(group),
        failure_classes=failure_classes,
        caveats=tuple(caveats),
        reason_codes=(),
    )


def summarize_native_scores(
    records: Sequence[EvidenceRecord],
) -> tuple[RunNativeScoreSummary, ...]:
    """Summarize native scores per distinct ``(run_id, config)`` without pooling runs."""
    if not records:
        return ()
    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
        )
    grouped: dict[tuple[str, tuple[object, ...]], list[EvidenceRecord]] = {}
    order: list[tuple[str, tuple[object, ...]]] = []
    for row in deduped:
        key = (row.run_id, _evaluated_config_key(row))
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(row)
    return tuple(_summarize_group(grouped[key]) for key in order)


def _unit_display(unit: ScoreUnit) -> str:
    if unit == "scored_samples":
        return "scored samples"
    return unit


def _whole_slice_display(outcome: WholeSliceOutcome) -> str:
    return {
        "passed": "Passed",
        "failed": "Failed",
        "no_verdict": "No verdict",
        "not_applicable": "N/A (per-instance)",
    }[outcome]


def format_native_score_line(summary: RunNativeScoreSummary) -> str:
    """Concise single-line native score summary suitable for console and Markdown."""
    if summary.score_status == "scored":
        assert summary.native_correct is not None
        assert summary.native_total is not None
        assert summary.native_accuracy is not None
        unit_text = _unit_display(summary.unit)
        base = (
            f"Native accuracy: {summary.native_correct}/{summary.native_total} "
            f"{unit_text} ({summary.native_accuracy:.2%})"
        )
        if summary.unique_samples is not None and summary.epochs is not None:
            base += f" [{summary.unique_samples} unique questions x {summary.epochs} epochs]"
        elif summary.unique_samples is not None:
            base += f" [{summary.unique_samples} unique questions, epochs unknown]"
        if summary.whole_slice_outcome != "not_applicable":
            base += f" | Whole slice: {_whole_slice_display(summary.whole_slice_outcome)}"
        return base
    if summary.score_status == "unavailable":
        failure_note = f" ({', '.join(summary.failure_classes)})" if summary.failure_classes else ""
        slot_note = (
            f" across {summary.planned_slots} planned slots"
            if summary.planned_slots is not None
            else ""
        )
        whole = (
            f" | Whole slice: {_whole_slice_display(summary.whole_slice_outcome)}"
            if summary.whole_slice_outcome != "not_applicable"
            else ""
        )
        return f"Native accuracy: Unavailable{slot_note}{failure_note}{whole}"
    reasons = ", ".join(summary.reason_codes) if summary.reason_codes else "conflict"
    return f"Native accuracy: Invalid/conflicting ({reasons}) | Whole slice: No verdict"


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def render_native_score_summary_markdown(
    summaries: Sequence[RunNativeScoreSummary],
) -> list[str]:
    """Render per-run native score summaries ahead of operational totals."""
    if not summaries:
        return []
    lines = [
        "## Native Score Summary",
        "",
        "| Run | Benchmark / Slice | Model | Authority "
        "| Recorded native accuracy | Whole slice | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summaries:
        bench_slice = (
            f"{s.benchmark_id}/{s.slice_id}"
            if s.benchmark_id and s.slice_id
            else (s.benchmark_id or "legacy")
        )
        if s.score_status == "scored":
            assert s.native_correct is not None
            assert s.native_total is not None
            assert s.native_accuracy is not None
            acc_cell = (
                f"{s.native_correct}/{s.native_total} {_unit_display(s.unit)} "
                f"({s.native_accuracy:.2%})"
            )
            if s.unique_samples is not None and s.epochs is not None:
                acc_cell += f" ({s.unique_samples} unique x {s.epochs} epochs)"
            elif s.unique_samples is not None:
                acc_cell += f" ({s.unique_samples} unique, epochs unknown)"
        elif s.score_status == "unavailable":
            acc_cell = "Unavailable"
        else:
            acc_cell = "Invalid/conflicting"

        note_parts: list[str] = []
        if s.planned_slots is not None and s.score_status == "unavailable":
            note_parts.append(f"{s.planned_slots} planned slots")
        if s.failure_classes:
            note_parts.append(f"failures: {', '.join(s.failure_classes)}")
        if s.reason_codes:
            note_parts.append(f"reasons: {', '.join(s.reason_codes)}")
        if s.caveats:
            note_parts.extend(s.caveats)
        if s.diagnostic_raw_values:
            raw_bits = ", ".join(f"{k}={v}" for k, v in sorted(s.diagnostic_raw_values.items()))
            note_parts.append(f"raw: {raw_bits}")
        notes_cell = "; ".join(note_parts) if note_parts else "-"
        lines.append(
            f"| {_md_cell(s.run_id)} | {_md_cell(bench_slice)} | {_md_cell(s.model_id)} | "
            f"{_md_cell(s.scoring_authority)} | {_md_cell(acc_cell)} | "
            f"{_md_cell(_whole_slice_display(s.whole_slice_outcome))} | {_md_cell(notes_cell)} |",
        )
    lines.append("")
    return lines


__all__ = [
    "EvidenceShapeKind",
    "RunNativeScoreSummary",
    "ScoreStatus",
    "ScoreUnit",
    "WholeSliceOutcome",
    "format_native_score_line",
    "is_aggregate_evidence_record",
    "render_native_score_summary_markdown",
    "require_per_instance_comparison_unit",
    "summarize_native_scores",
]
