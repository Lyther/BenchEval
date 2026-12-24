"""Pure interpretation of stored native scoring units, counts, and comparison units.

This module never touches the filesystem, invokes an adapter or grader, or
imports UI dependencies. It interprets already-loaded :class:`EvidenceRecord`
rows and separates native accuracy, whole-slice pass flags, unavailable
judgments, and conflicting metadata (architecture §25.2–§25.3).
"""

from __future__ import annotations

import math
import shlex
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from bencheval.evidence import EvidenceRecord, eligible_for_pass_at_k
from bencheval.exceptions import ComparisonError, EvidenceValidationError
from bencheval.provenance_gates import (
    is_captured_harness_version,
    is_provisional_benchmark_version,
)
from bencheval.stats import (
    _evaluated_config_key,
    deduplicate_attempt_records,
    exact_binomial_two_sided,
    format_exact_p_value,
    horowitz_manski_diff_bounds,
    horowitz_manski_rate_bounds,
)

ScoreStatus = Literal["scored", "unavailable", "invalid_or_conflicting"]
ScoreUnit = Literal["judgments", "scored_samples", "cases", "categories", "tasks", "unknown"]
WholeSliceOutcome = Literal["passed", "failed", "no_verdict", "not_applicable"]
EvidenceShapeKind = Literal[
    "aggregate_slice",
    "category_aggregate",
    "per_instance",
    "prelaunch_or_unscored",
    "mixed",
]
EvidenceUnitKind = Literal["aggregate_slice", "category_aggregate", "per_instance"]

_AGGREGATE_ADAPTER_IDS = frozenset({"gpqa", "hle"})
_BFCL_CATEGORY_IDS = frozenset(
    {
        "live_parallel_multiple",
        "parallel_multiple",
        "live_irrelevance",
        "live_relevance",
        "live_multiple",
        "live_parallel",
        "simple_python",
        "irrelevance",
        "live_simple",
        "multiple",
        "parallel",
    }
)
_ACCURACY_TOL = 1e-9


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _as_finite_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    return fval if math.isfinite(fval) else None


def _as_positive_int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def _as_non_negative_int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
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


def is_bfcl_category_record(record: EvidenceRecord) -> bool:
    """Return True when a record summarizes a whole BFCL category rather than one case."""
    meta = record.adapter_metadata if isinstance(record.adapter_metadata, Mapping) else {}
    if meta.get("evidence_shape") == "category_aggregate":
        return True
    if record.adapter_id is not None and record.adapter_id != "bfcl":
        return False
    if record.benchmark_id is not None and not record.benchmark_id.startswith("bfcl-"):
        return False
    is_bfcl = (
        record.adapter_id == "bfcl"
        or (record.benchmark_id is not None and record.benchmark_id.startswith("bfcl-"))
        or meta.get("adapter_id") == "bfcl"
        or record.harness_kind == "bfcl-native"
        or meta.get("harness_kind") == "bfcl-native"
        or "bfcl_command" in meta
    )
    if not is_bfcl:
        return False
    target_id = record.instance_id or record.task_id
    return target_id in _BFCL_CATEGORY_IDS


def classify_evidence_unit(record: EvidenceRecord) -> EvidenceUnitKind:
    """Single canonical evidence-unit classifier shared by reports, stats, and comparisons."""
    if is_aggregate_evidence_record(record):
        return "aggregate_slice"
    if is_bfcl_category_record(record):
        return "category_aggregate"
    return "per_instance"


def is_non_instance_aggregate_record(record: EvidenceRecord) -> bool:
    """Return True when a record summarizes a slice or BFCL category rather than one item."""
    return classify_evidence_unit(record) != "per_instance"


@dataclass(frozen=True, slots=True)
class PreparedEvidencePopulation:
    """Immutable analytical evidence view prepared once under an explicit deduplication policy.

    Retains ``raw_records`` alongside deduplicated analytical ``records`` so
    provenance/call accounting and reporting never re-deduplicate, while
    registration validation continues inspecting un-deduplicated raw rows.
    """

    raw_records: tuple[EvidenceRecord, ...]
    records: tuple[EvidenceRecord, ...]
    conflicts: tuple[str, ...]
    scope_by_config: bool
    groups: tuple[tuple[tuple[str, tuple[object, ...]], tuple[EvidenceRecord, ...]], ...]
    eligible_records: tuple[EvidenceRecord, ...]
    per_instance_records: tuple[EvidenceRecord, ...]
    eligible_per_instance_records: tuple[EvidenceRecord, ...]
    all_aggregate_slice: bool
    all_bfcl_category: bool
    all_non_instance: bool
    any_non_instance: bool


def prepare_evidence_population(
    records: Sequence[EvidenceRecord] | PreparedEvidencePopulation,
    *,
    scope_by_config: bool = True,
    allow_conflicts: bool = False,
) -> PreparedEvidencePopulation:
    """Prepare one deduplicated, grouped, unit-classified analytical population."""
    if isinstance(records, PreparedEvidencePopulation):
        if records.scope_by_config == scope_by_config:
            if records.conflicts and not allow_conflicts:
                raise EvidenceValidationError(
                    "conflicting duplicate attempt records for task(s): "
                    f"{', '.join(records.conflicts)}",
                )
            return records
        raw_tuple = records.raw_records
    else:
        raw_tuple = tuple(records)

    deduped, conflicts = deduplicate_attempt_records(
        raw_tuple,
        scope_by_config=scope_by_config,
    )
    if conflicts and not allow_conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
        )
    deduped_tuple = tuple(deduped)
    grouped: dict[tuple[str, tuple[object, ...]], list[EvidenceRecord]] = {}
    order: list[tuple[str, tuple[object, ...]]] = []
    eligible: list[EvidenceRecord] = []
    per_instance: list[EvidenceRecord] = []
    eligible_per_instance: list[EvidenceRecord] = []
    units: list[EvidenceUnitKind] = []
    for row in deduped_tuple:
        key = (row.run_id, _evaluated_config_key(row))
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(row)
        unit = classify_evidence_unit(row)
        units.append(unit)
        is_elig = eligible_for_pass_at_k(row)
        if is_elig:
            eligible.append(row)
        if unit == "per_instance":
            per_instance.append(row)
            if is_elig:
                eligible_per_instance.append(row)

    has_rows = bool(deduped_tuple)
    return PreparedEvidencePopulation(
        raw_records=raw_tuple,
        records=deduped_tuple,
        conflicts=conflicts,
        scope_by_config=scope_by_config,
        groups=tuple((key, tuple(grouped[key])) for key in order),
        eligible_records=tuple(eligible),
        per_instance_records=tuple(per_instance),
        eligible_per_instance_records=tuple(eligible_per_instance),
        all_aggregate_slice=has_rows and all(u == "aggregate_slice" for u in units),
        all_bfcl_category=has_rows and all(u == "category_aggregate" for u in units),
        all_non_instance=has_rows and all(u != "per_instance" for u in units),
        any_non_instance=any(u != "per_instance" for u in units),
    )


def _bfcl_category_case_total(record: EvidenceRecord) -> int | None:
    """Return the total case count of a BFCL category record when explicitly recorded."""
    native = record.native_score if isinstance(record.native_score, Mapping) else {}
    for key in ("total_count", "total", "generation_count"):
        val = _as_positive_int(native.get(key))
        if val is not None:
            return val
    return None


def require_per_instance_comparison_unit(
    baseline: Sequence[EvidenceRecord],
    current: Sequence[EvidenceRecord],
    *,
    baseline_label: str | None = None,
    current_label: str | None = None,
) -> None:
    """Refuse per-instance comparisons when either side holds aggregate evidence.

    Implements ADR-SV-02: prevents comparing whole-slice or BFCL category-level
    ``primary_pass`` flags as if they were per-question outcomes, directing the
    operator to inspect each run's native report or use an exact-case slice.
    """
    base_agg = any(is_aggregate_evidence_record(row) for row in baseline)
    cur_agg = any(is_aggregate_evidence_record(row) for row in current)
    base_cat = any(is_bfcl_category_record(row) for row in baseline)
    cur_cat = any(is_bfcl_category_record(row) for row in current)
    if not (base_agg or cur_agg or base_cat or cur_cat):
        return

    base_cmd = (
        f"bencheval report {shlex.quote(baseline_label)} --output baseline-report.md"
        if baseline_label
        else "bencheval report <baseline-evidence.jsonl> --output baseline-report.md"
    )
    cur_cmd = (
        f"bencheval report {shlex.quote(current_label)} --output current-report.md"
        if current_label
        else "bencheval report <current-evidence.jsonl> --output current-report.md"
    )
    if base_agg or cur_agg:
        adapters = sorted(
            {
                row.adapter_id
                for row in (*baseline, *current)
                if row.adapter_id is not None and is_aggregate_evidence_record(row)
            },
        )
        adapter_desc = ", ".join(adapters) if adapters else "aggregate_slice"
        raise ComparisonError(
            f"unsupported comparison unit: whole-slice aggregate evidence ({adapter_desc}) "
            "cannot be compared with per-instance pass-rate deltas; inspect each native report "
            f"separately: `{base_cmd}` and `{cur_cmd}`",
        )
    cat_adapters = sorted(
        {
            row.adapter_id
            for row in (*baseline, *current)
            if row.adapter_id is not None and is_bfcl_category_record(row)
        },
    )
    cat_desc = ", ".join(cat_adapters) if cat_adapters else "bfcl"
    raise ComparisonError(
        f"unsupported comparison unit: category-level aggregate evidence ({cat_desc}) cannot be "
        "compared with per-instance pass-rate deltas; use an exact-case slice or inspect each "
        f"native report separately: `{base_cmd}` and `{cur_cmd}`",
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


def _summarize_bfcl_category_group(
    group: Sequence[EvidenceRecord],
    *,
    eligible: Sequence[EvidenceRecord],
    authority: str,
    failure_classes: tuple[str, ...],
) -> RunNativeScoreSummary:
    first = group[0]
    caveats: list[str] = []
    excluded = len(group) - len(eligible)
    if excluded > 0:
        caveats.append(f"{excluded}/{len(group)} categories ineligible and excluded from rate")
    if first.interpretation_label == "adapter_smoke":
        caveats.append("smoke slice: descriptive only, not for model ranking")

    if not eligible:
        all_unlaunched = all(is_prelaunch_or_unlaunched_record(r) for r in group)
        shape: EvidenceShapeKind = (
            "prelaunch_or_unscored" if all_unlaunched else "category_aggregate"
        )
        reasons = ["no_native_judgment" if all_unlaunched else "zero_eligible_attempts"]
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
            evidence_shape=shape,
            score_status="unavailable",
            unit="categories",
            planned_slots=len(group),
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=0,
            total_rows=len(group),
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=tuple(dict.fromkeys(reasons)),
        )

    conflicts: list[str] = []
    accs: list[float] = []
    row_counts: list[tuple[int, int]] = []
    for row in eligible:
        native = row.native_score if isinstance(row.native_score, Mapping) else {}
        acc: float | None
        if "accuracy" in native:
            acc = _as_finite_float(native.get("accuracy"))
            if acc is None or not (0.0 <= acc <= 1.0):
                conflicts.append("invalid_native_accuracy")
            elif abs(acc - row.partial_score) > _ACCURACY_TOL:
                conflicts.append("partial_score_mismatch")
        else:
            acc = row.partial_score

        if acc is not None:
            accs.append(acc)
            if row.primary_pass != (abs(acc - 1.0) <= _ACCURACY_TOL):
                conflicts.append("primary_pass_accuracy_mismatch")

        has_correct = "correct_count" in native or "correct" in native
        has_total = "total_count" in native or "total" in native
        if has_correct or has_total:
            c_raw = (
                native.get("correct_count") if "correct_count" in native else native.get("correct")
            )
            t_raw = native.get("total_count") if "total_count" in native else native.get("total")
            c_val = _as_non_negative_int(c_raw)
            t_val = _as_positive_int(t_raw)
            if c_val is None:
                conflicts.append("invalid_native_correct")
            if t_val is None:
                conflicts.append("invalid_native_total")
            if c_val is not None and t_val is not None:
                if c_val > t_val:
                    conflicts.append("correct_exceeds_total")
                elif acc is not None and abs(acc - (c_val / t_val)) > _ACCURACY_TOL:
                    conflicts.append("accuracy_count_mismatch")
                if "generation_count" in native:
                    gen_n = _as_positive_int(native.get("generation_count"))
                    if gen_n != t_val:
                        conflicts.append("generation_count_mismatch")
                row_counts.append((c_val, t_val))
        elif (
            "generation_count" in native
            and _as_positive_int(native.get("generation_count")) is None
        ):
            conflicts.append("invalid_generation_count")

    if conflicts:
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
            evidence_shape="category_aggregate",
            score_status="invalid_or_conflicting",
            unit="cases" if row_counts else "categories",
            planned_slots=len(group),
            native_correct=None,
            native_total=None,
            native_accuracy=None,
            whole_slice_outcome="no_verdict",
            eligible_rows=len(eligible),
            total_rows=len(group),
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=tuple(dict.fromkeys(conflicts)),
        )

    all_correct_cats = sum(1 for row in eligible if row.primary_pass)
    whole_outcome: WholeSliceOutcome = (
        "passed"
        if (len(eligible) == len(group) and all_correct_cats == len(eligible))
        else "failed"
    )
    mean_cat_acc = sum(accs) / len(accs)
    if len(row_counts) == len(eligible):
        tot_c = sum(c for c, _ in row_counts)
        tot_t = sum(t for _, t in row_counts)
        if len(eligible) > 1:
            caveats.append(
                f"unweighted category mean: {mean_cat_acc:.2%} across {len(eligible)} categories "
                f"({all_correct_cats}/{len(eligible)} all-correct)"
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
            evidence_shape="category_aggregate",
            score_status="scored",
            unit="cases",
            planned_slots=len(group),
            native_correct=tot_c,
            native_total=tot_t,
            native_accuracy=tot_c / tot_t,
            whole_slice_outcome=whole_outcome,
            eligible_rows=len(eligible),
            total_rows=len(group),
            failure_classes=failure_classes,
            caveats=tuple(caveats),
            reason_codes=(),
        )

    caveats.append(f"{all_correct_cats}/{len(eligible)} categories all-correct")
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
        evidence_shape="category_aggregate",
        score_status="scored",
        unit="categories",
        planned_slots=len(group),
        native_correct=None,
        native_total=None,
        native_accuracy=mean_cat_acc,
        whole_slice_outcome=whole_outcome,
        eligible_rows=len(eligible),
        total_rows=len(group),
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

    cat_rows = [row for row in group if is_bfcl_category_record(row)]
    if cat_rows:
        if len(cat_rows) != len(group):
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
                unit="unknown",
                planned_slots=None,
                native_correct=None,
                native_total=None,
                native_accuracy=None,
                whole_slice_outcome="no_verdict",
                eligible_rows=len(eligible),
                total_rows=len(group),
                failure_classes=failure_classes,
                reason_codes=("mixed_category_and_instance_rows",),
            )
        return _summarize_bfcl_category_group(
            group,
            eligible=eligible,
            authority=authority,
            failure_classes=failure_classes,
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
    *,
    prepared: PreparedEvidencePopulation | None = None,
) -> tuple[RunNativeScoreSummary, ...]:
    """Summarize native scores per distinct ``(run_id, config)`` without pooling runs."""
    if prepared is None and not records:
        return ()
    pop = prepare_evidence_population(
        prepared if prepared is not None else records,
        scope_by_config=True,
        allow_conflicts=False,
    )
    if not pop.records:
        return ()
    return tuple(_summarize_group(group) for _, group in pop.groups)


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
        assert summary.native_accuracy is not None
        if summary.native_correct is not None and summary.native_total is not None:
            unit_text = _unit_display(summary.unit)
            base = (
                f"Native accuracy: {summary.native_correct}/{summary.native_total} "
                f"{unit_text} ({summary.native_accuracy:.2%})"
            )
        else:
            cat_noun = "category" if summary.eligible_rows == 1 else "categories"
            base = (
                f"Native accuracy: {summary.native_accuracy:.2%} across "
                f"{summary.eligible_rows} {cat_noun} (case counts uncaptured)"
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
            assert s.native_accuracy is not None
            if s.native_correct is not None and s.native_total is not None:
                acc_cell = (
                    f"{s.native_correct}/{s.native_total} {_unit_display(s.unit)} "
                    f"({s.native_accuracy:.2%})"
                )
            else:
                cat_noun = "category" if s.eligible_rows == 1 else "categories"
                acc_cell = (
                    f"{s.native_accuracy:.2%} "
                    f"({s.eligible_rows} {cat_noun}; case counts uncaptured)"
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


# ---------------------------------------------------------------------------
# SV2.2 — Paired item accounting, coverage, and Horowitz–Manski bounds
# ---------------------------------------------------------------------------


def _item_id_for_record(record: EvidenceRecord) -> str:
    return record.instance_id or record.task_id


def _side_response_annotations(rows: Sequence[EvidenceRecord]) -> dict[str, object]:
    """Summarize response-condition annotations with their own denominators.

    Annotations are descriptive overlays (empty, unparseable, refused,
    grader-error, Inspect ``ScoreReason``) and are never added to scored counts
    to reconstruct a plan.
    """
    n_rows = len(rows)
    unparseable = 0
    refused = 0
    grader_error = 0
    empty_observed = 0
    empty_denom = 0
    score_reasons: Counter[str] = Counter()

    for row in rows:
        fc = row.failure_class
        if fc in ("model_output_invalid", "runtime_output_unparseable"):
            unparseable += 1
        if fc == "model_refusal":
            refused += 1
        if fc in ("verifier_error", "harness_failure"):
            grader_error += 1

        native = row.native_score if isinstance(row.native_score, Mapping) else {}
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}

        # Optional Inspect ScoreReason / adapter reason preservation.
        raw_reason = native.get("score_reason") or meta.get("score_reason")
        if isinstance(raw_reason, str) and raw_reason.strip():
            score_reasons[raw_reason.strip()] += 1

        # Empty-response observation when recorded on per-item rows.
        raw_empty = native.get("empty_response")
        if isinstance(raw_empty, bool):
            empty_denom += 1
            if raw_empty:
                empty_observed += 1
        elif meta.get("empty_response") in ("true", "false"):
            empty_denom += 1
            if meta.get("empty_response") == "true":
                empty_observed += 1

    return {
        "observed_rows": n_rows,
        "unparseable_count": unparseable,
        "refused_count": refused,
        "grader_error_count": grader_error,
        "empty_response_count": empty_observed if empty_denom > 0 else None,
        "empty_response_denominator": empty_denom,
        "score_reasons": dict(sorted(score_reasons.items())),
    }


def is_prelaunch_or_unlaunched_record(row: EvidenceRecord) -> bool:
    """True when evidence establishes the row never launched an execution/request."""
    if eligible_for_pass_at_k(row):
        return False
    meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
    native = row.native_score if isinstance(row.native_score, Mapping) else {}
    # Explicit adapter launch facts take precedence over heuristic inference.
    if meta.get("process_launched") == "false":
        return True
    if meta.get("process_launched") == "true" or meta.get("bfcl_generation_executed") == "true":
        return False
    if meta.get("hle_prediction_launched") == "true" or meta.get("hle_judge_launched") == "true":
        return False
    if meta.get("hle_prediction_launched") == "false" and meta.get("hle_judge_launched") == "false":
        return True
    # Legacy fallback for historical records without explicit launch flags.
    if (
        meta.get("hle_prediction_command")
        or meta.get("hle_command")
        or meta.get("hle_judge_command")
    ):
        return False
    if meta.get("hle_failed_phase") in ("predict", "judge"):
        return False
    for key in ("physical_calls", "attempts", "attempt_count"):
        raw = native.get(key)
        if isinstance(raw, int) and not isinstance(raw, bool):
            return raw == 0
    if row.failure_class == "runtime_config_drift" and row.native_score is None:
        return True
    # Executor-generated budget skip: never launched, 0s latency, no artifacts, spent_* metadata.
    if (
        row.failure_class == "runtime_budget_exceeded"
        and row.native_score is None
        and row.latency_sec == 0.0
        and not row.artifact_paths
        and "spent_wall_sec" in meta
    ):
        return True
    return (
        row.failure_class in ("config_failed", "materialization_failure")
        and row.native_score is None
        and row.latency_sec == 0.0
        and not row.artifact_paths
    )


def _row_explicit_attempts(row: EvidenceRecord) -> int | None:
    """Return an explicit non-negative integer attempt count when recorded, preserving 0."""
    native = row.native_score if isinstance(row.native_score, Mapping) else {}
    meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
    for key in ("attempts", "attempt_count"):
        raw = native.get(key)
        if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
            return raw
    raw_meta = meta.get("attempts_used")
    if isinstance(raw_meta, str) and raw_meta.strip().isdigit():
        return int(raw_meta.strip())
    return None


def _row_physical_calls(row: EvidenceRecord) -> int | None:
    """Return observed physical calls for one deduplicated row, or None when unknown."""
    native = row.native_score if isinstance(row.native_score, Mapping) else {}
    raw_calls = native.get("physical_calls")
    if isinstance(raw_calls, int) and not isinstance(raw_calls, bool) and raw_calls >= 0:
        return raw_calls
    explicit_attempts = _row_explicit_attempts(row)
    if explicit_attempts is not None:
        return explicit_attempts
    if is_prelaunch_or_unlaunched_record(row):
        return 0
    meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
    if meta.get("bfcl_generation_executed") == "true" and not native:
        # BFCL category generation ran before post-generation validation failed,
        # without independent transport-level per-request call telemetry.
        return None
    if is_aggregate_evidence_record(row) or is_bfcl_category_record(row):
        # Whole-slice or category-level aggregate evidence without independent
        # per-request transport telemetry cannot establish exact physical calls.
        return None
    return 1


def _physical_call_count(rows: Sequence[EvidenceRecord]) -> int | None:
    """Count physical calls across deduplicated rows, returning None if any row is unknown."""
    if not rows:
        return 0
    total = 0
    for row in rows:
        count = _row_physical_calls(row)
        if count is None:
            return None
        total += count
    return total


@dataclass(frozen=True, slots=True)
class PairedCoverageSummary:
    """Item-vs-call coverage and 4-way eligibility partition across two sides."""

    universe_kind: Literal["declared_plan", "observed_union"]
    planned_total: int | None
    observed_union_items: int
    baseline_physical_calls: int | None
    current_physical_calls: int | None
    baseline_unique_items: int
    current_unique_items: int
    baseline_eligible_items: int
    current_eligible_items: int
    eligible_both: int
    eligible_left_only: int
    eligible_right_only: int
    eligible_neither: int
    baseline_absent: int
    baseline_observed_ineligible: int
    baseline_ineligible_reasons: dict[str, int]
    current_absent: int
    current_observed_ineligible: int
    current_ineligible_reasons: dict[str, int]
    conditional_on_shared_completion: bool
    baseline_response_annotations: dict[str, object]
    current_response_annotations: dict[str, object]
    note: str

    def to_dict(self) -> dict[str, object]:
        return {
            "universe_kind": self.universe_kind,
            "planned_total": self.planned_total,
            "observed_union_items": self.observed_union_items,
            "baseline_physical_calls": self.baseline_physical_calls,
            "current_physical_calls": self.current_physical_calls,
            "baseline_unique_items": self.baseline_unique_items,
            "current_unique_items": self.current_unique_items,
            "baseline_eligible_items": self.baseline_eligible_items,
            "current_eligible_items": self.current_eligible_items,
            "eligible_both": self.eligible_both,
            "eligible_left_only": self.eligible_left_only,
            "eligible_right_only": self.eligible_right_only,
            "eligible_neither": self.eligible_neither,
            "baseline_absent": self.baseline_absent,
            "baseline_observed_ineligible": self.baseline_observed_ineligible,
            "baseline_ineligible_reasons": dict(self.baseline_ineligible_reasons),
            "current_absent": self.current_absent,
            "current_observed_ineligible": self.current_observed_ineligible,
            "current_ineligible_reasons": dict(self.current_ineligible_reasons),
            "conditional_on_shared_completion": self.conditional_on_shared_completion,
            "baseline_response_annotations": dict(self.baseline_response_annotations),
            "current_response_annotations": dict(self.current_response_annotations),
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class PairedOutcomeBreakdown:
    """Matched 2x2 binary outcomes, exact unrounded sign test, and optional bounds."""

    applicable: bool
    reason: str | None
    paired_items: int
    wins_both: int | None
    losses_both: int | None
    recovered: int | None
    regressed: int | None
    success_rate_delta: float | None
    disagreement_rate: float | None
    exact_sign_test: str | None
    exact_sign_denominator: int | None
    exact_sign_p_value: float | None
    exact_sign_p_display: str
    horowitz_manski_bounds: dict[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "applicable": self.applicable,
            "reason": self.reason,
            "paired_items": self.paired_items,
            "wins_both": self.wins_both,
            "losses_both": self.losses_both,
            "recovered": self.recovered,
            "regressed": self.regressed,
            "success_rate_delta": self.success_rate_delta,
            "disagreement_rate": self.disagreement_rate,
            "exact_sign_test": self.exact_sign_test,
            "exact_sign_denominator": self.exact_sign_denominator,
            "exact_sign_p_value": self.exact_sign_p_value,
            "exact_sign_p_display": self.exact_sign_p_display,
            "horowitz_manski_bounds": (
                dict(self.horowitz_manski_bounds)
                if self.horowitz_manski_bounds is not None
                else None
            ),
        }


def build_paired_item_accounting(
    baseline: Sequence[EvidenceRecord],
    current: Sequence[EvidenceRecord],
    *,
    planned_item_ids: Sequence[str] | None = None,
    repeated_attempts: bool = False,
    key_fn: Callable[[EvidenceRecord], Hashable] | None = None,
    deduplicate: bool = True,
) -> tuple[PairedCoverageSummary, PairedOutcomeBreakdown]:
    """Compute item-vs-call coverage, 4-way partition, 2x2 transitions, and optional bounds.

    When called from a comparison mode (legacy, model, runtime, product), pass
    the comparator's resolved ``key_fn`` and deduplicated rows (``deduplicate=False``)
    so headline and paired statistics share one authoritative population owner.
    """
    if deduplicate:
        base_dedup, _ = deduplicate_attempt_records(baseline, scope_by_config=True)
        cur_dedup, _ = deduplicate_attempt_records(current, scope_by_config=True)
    else:
        base_dedup = list(baseline)
        cur_dedup = list(current)

    base_calls = _physical_call_count(base_dedup)
    cur_calls = _physical_call_count(cur_dedup)

    resolved_key_fn: Callable[[EvidenceRecord], Hashable] = (
        key_fn if key_fn is not None else _item_id_for_record
    )

    if planned_item_ids is not None:
        planned_set = set(planned_item_ids)
        out_of_plan = sorted(
            {_item_id_for_record(r) for r in (*base_dedup, *cur_dedup)} - planned_set
        )
        if out_of_plan:
            raise ComparisonError(
                f"observed items outside declared planned_item_ids: {out_of_plan}"
            )
        keys_by_item: dict[str, set[Hashable]] = {}
        items_by_key: dict[Hashable, set[str]] = {}
        for r in (*base_dedup, *cur_dedup):
            iid = _item_id_for_record(r)
            k = resolved_key_fn(r)
            keys_by_item.setdefault(iid, set()).add(k)
            items_by_key.setdefault(k, set()).add(iid)
        mismatched = sorted(iid for iid, ks in keys_by_item.items() if len(ks) > 1)
        if mismatched:
            raise ComparisonError(
                "declared planned items have incompatible comparison keys across sides: "
                f"{mismatched}"
            )
        mismatched_keys = sorted(
            (repr(k), sorted(iids)) for k, iids in items_by_key.items() if len(iids) > 1
        )
        if mismatched_keys:
            raise ComparisonError(
                "comparison keys map to incompatible declared planned item IDs across sides: "
                f"{mismatched_keys}"
            )
        effective_key_fn: Callable[[EvidenceRecord], Hashable] = _item_id_for_record
    else:
        planned_set = set()
        effective_key_fn = resolved_key_fn

    base_by_item: dict[Hashable, list[EvidenceRecord]] = {}
    for row in base_dedup:
        base_by_item.setdefault(effective_key_fn(row), []).append(row)
    cur_by_item: dict[Hashable, list[EvidenceRecord]] = {}
    for row in cur_dedup:
        cur_by_item.setdefault(effective_key_fn(row), []).append(row)

    observed_union = set(base_by_item) | set(cur_by_item)
    if planned_item_ids is not None:
        universe: set[Hashable] = set(planned_set)
        universe_kind: Literal["declared_plan", "observed_union"] = "declared_plan"
        planned_total: int | None = len(planned_set)
        note = (
            f"Declared target population of {planned_total} unique items; "
            "coverage partitions absent vs observed-ineligible items."
        )
    else:
        universe = observed_union
        universe_kind = "observed_union"
        planned_total = None
        note = (
            "Planned total unknown; counts are over the observed union of both files "
            "(cannot reveal items absent from both)."
        )

    base_elig_by_item: dict[Hashable, list[EvidenceRecord]] = {
        iid: [r for r in rows if eligible_for_pass_at_k(r)] for iid, rows in base_by_item.items()
    }
    cur_elig_by_item: dict[Hashable, list[EvidenceRecord]] = {
        iid: [r for r in rows if eligible_for_pass_at_k(r)] for iid, rows in cur_by_item.items()
    }
    base_elig_ids = {iid for iid, rows in base_elig_by_item.items() if rows}
    cur_elig_ids = {iid for iid, rows in cur_elig_by_item.items() if rows}

    eligible_both_ids = sorted(base_elig_ids & cur_elig_ids, key=repr)
    eligible_left_only = len(base_elig_ids - cur_elig_ids)
    eligible_right_only = len(cur_elig_ids - base_elig_ids)
    eligible_neither = len(universe - (base_elig_ids | cur_elig_ids))

    base_absent = len(universe - set(base_by_item))
    cur_absent = len(universe - set(cur_by_item))

    base_inelig_reasons: Counter[str] = Counter()
    base_obs_inelig = 0
    for iid, rows in base_by_item.items():
        if iid not in base_elig_ids:
            base_obs_inelig += 1
            reason = rows[0].failure_class or "ineligible"
            base_inelig_reasons[reason] += 1

    cur_inelig_reasons: Counter[str] = Counter()
    cur_obs_inelig = 0
    for iid, rows in cur_by_item.items():
        if iid not in cur_elig_ids:
            cur_obs_inelig += 1
            reason = rows[0].failure_class or "ineligible"
            cur_inelig_reasons[reason] += 1

    conditional = (len(observed_union) > len(eligible_both_ids)) or (
        planned_total is not None and planned_total > len(eligible_both_ids)
    )
    if conditional:
        note = (
            f"Conditional on shared completion ({len(eligible_both_ids)} paired of "
            f"{planned_total if planned_total is not None else len(observed_union)} items). " + note
        )

    coverage = PairedCoverageSummary(
        universe_kind=universe_kind,
        planned_total=planned_total,
        observed_union_items=len(observed_union),
        baseline_physical_calls=base_calls,
        current_physical_calls=cur_calls,
        baseline_unique_items=len(base_by_item),
        current_unique_items=len(cur_by_item),
        baseline_eligible_items=len(base_elig_ids),
        current_eligible_items=len(cur_elig_ids),
        eligible_both=len(eligible_both_ids),
        eligible_left_only=eligible_left_only,
        eligible_right_only=eligible_right_only,
        eligible_neither=eligible_neither,
        baseline_absent=base_absent,
        baseline_observed_ineligible=base_obs_inelig,
        baseline_ineligible_reasons=dict(sorted(base_inelig_reasons.items())),
        current_absent=cur_absent,
        current_observed_ineligible=cur_obs_inelig,
        current_ineligible_reasons=dict(sorted(cur_inelig_reasons.items())),
        conditional_on_shared_completion=conditional,
        baseline_response_annotations=_side_response_annotations(base_dedup),
        current_response_annotations=_side_response_annotations(cur_dedup),
        note=note,
    )

    has_multi_attempt = (
        repeated_attempts
        or any(len(rows) > 1 for rows in base_elig_by_item.values())
        or any(len(rows) > 1 for rows in cur_elig_by_item.values())
    )
    if has_multi_attempt:
        outcomes = PairedOutcomeBreakdown(
            applicable=False,
            reason="repeated_attempts_per_item_kept_separate",
            paired_items=len(eligible_both_ids),
            wins_both=None,
            losses_both=None,
            recovered=None,
            regressed=None,
            success_rate_delta=None,
            disagreement_rate=None,
            exact_sign_test=None,
            exact_sign_denominator=None,
            exact_sign_p_value=None,
            exact_sign_p_display="undefined",
            horowitz_manski_bounds=None,
        )
        return coverage, outcomes

    n_paired = len(eligible_both_ids)
    wins_both = 0
    losses_both = 0
    recovered = 0
    regressed = 0
    for iid in eligible_both_ids:
        b_pass = base_elig_by_item[iid][0].primary_pass
        c_pass = cur_elig_by_item[iid][0].primary_pass
        if b_pass and c_pass:
            wins_both += 1
        elif not b_pass and not c_pass:
            losses_both += 1
        elif not b_pass and c_pass:
            recovered += 1
        else:
            regressed += 1

    base_source_items = [
        _item_id_for_record(base_elig_by_item[iid][0]) for iid in eligible_both_ids
    ]
    cur_source_items = [_item_id_for_record(cur_elig_by_item[iid][0]) for iid in eligible_both_ids]
    repeated_source_items = n_paired > 0 and (
        len(set(base_source_items)) < n_paired or len(set(cur_source_items)) < n_paired
    )
    mismatched_source_items = n_paired > 0 and any(
        b_item != c_item for b_item, c_item in zip(base_source_items, cur_source_items, strict=True)
    )

    if n_paired == 0:
        delta: float | None = None
        disagreement: float | None = None
        sign_test_name: str | None = "exact_binomial_two_sided"
        sign_denominator: int | None = 0
        p_val: float | None = None
        outcome_reason: str | None = "zero_paired_items"
    elif repeated_source_items or mismatched_source_items:
        delta = (recovered - regressed) / n_paired
        disagreement = (recovered + regressed) / n_paired
        sign_test_name = None
        sign_denominator = None
        p_val = None
        outcome_reason = (
            "repeated_source_item_identities_across_pairs"
            if repeated_source_items
            else "mismatched_source_item_identities_across_sides"
        )
    else:
        delta = (recovered - regressed) / n_paired
        disagreement = (recovered + regressed) / n_paired
        sign_test_name = "exact_binomial_two_sided"
        sign_denominator = recovered + regressed
        p_val = exact_binomial_two_sided(regressed, recovered)
        outcome_reason = None

    hm_bounds: dict[str, object] | None = None
    if planned_item_ids is not None and planned_total is not None and planned_total > 0:
        planned_set = set(planned_item_ids)
        b_succ = sum(
            1
            for iid in planned_set
            if iid in base_elig_ids and base_elig_by_item[iid][0].primary_pass
        )
        b_miss = sum(1 for iid in planned_set if iid not in base_elig_ids)
        c_succ = sum(
            1
            for iid in planned_set
            if iid in cur_elig_ids and cur_elig_by_item[iid][0].primary_pass
        )
        c_miss = sum(1 for iid in planned_set if iid not in cur_elig_ids)
        b_lo, b_hi = horowitz_manski_rate_bounds(b_succ, b_miss, planned_total)
        c_lo, c_hi = horowitz_manski_rate_bounds(c_succ, c_miss, planned_total)
        d_lo, d_hi = horowitz_manski_diff_bounds(b_succ, b_miss, c_succ, c_miss, planned_total)
        hm_bounds = {
            "planned_total": planned_total,
            "baseline_successes": b_succ,
            "baseline_missing": b_miss,
            "baseline_bounds": [b_lo, b_hi],
            "current_successes": c_succ,
            "current_missing": c_miss,
            "current_bounds": [c_lo, c_hi],
            "diff_bounds": [d_lo, d_hi],
        }

    outcomes = PairedOutcomeBreakdown(
        applicable=True,
        reason=outcome_reason,
        paired_items=n_paired,
        wins_both=wins_both,
        losses_both=losses_both,
        recovered=recovered,
        regressed=regressed,
        success_rate_delta=delta,
        disagreement_rate=disagreement,
        exact_sign_test=sign_test_name,
        exact_sign_denominator=sign_denominator,
        exact_sign_p_value=p_val,
        exact_sign_p_display=format_exact_p_value(p_val),
        horowitz_manski_bounds=hm_bounds,
    )
    return coverage, outcomes


def render_paired_accounting_markdown(
    coverage: PairedCoverageSummary | None,
    outcomes: PairedOutcomeBreakdown | None,
) -> list[str]:
    """Render concise Markdown section for paired coverage and directional transitions."""
    if coverage is None and outcomes is None:
        return []
    lines = ["", "## Coverage & Paired Outcomes", ""]
    if coverage is not None:
        planned_str = (
            str(coverage.planned_total) if coverage.planned_total is not None else "unknown"
        )
        base_calls_str = (
            str(coverage.baseline_physical_calls)
            if coverage.baseline_physical_calls is not None
            else "unknown"
        )
        cur_calls_str = (
            str(coverage.current_physical_calls)
            if coverage.current_physical_calls is not None
            else "unknown"
        )
        lines.extend(
            [
                f"- Universe: `{coverage.universe_kind}` (planned: {planned_str}, "
                f"observed union: {coverage.observed_union_items})",
                f"- Physical calls vs unique items: baseline {base_calls_str} "
                f"calls / {coverage.baseline_unique_items} unique items "
                f"({coverage.baseline_eligible_items} eligible); "
                f"current {cur_calls_str} calls / "
                f"{coverage.current_unique_items} unique items "
                f"({coverage.current_eligible_items} eligible)",
                f"- Eligibility partition: both={coverage.eligible_both}, "
                f"baseline-only={coverage.eligible_left_only}, "
                f"current-only={coverage.eligible_right_only}, neither={coverage.eligible_neither}",
                f"- Missingness breakdown: baseline absent={coverage.baseline_absent}, "
                f"observed-ineligible={coverage.baseline_observed_ineligible}; "
                f"current absent={coverage.current_absent}, "
                f"observed-ineligible={coverage.current_observed_ineligible}",
                f"- Scope note: {coverage.note}",
            ],
        )
    if outcomes is not None:
        if not outcomes.applicable:
            lines.append(
                f"- Paired binary transitions: not applied (`{outcomes.reason}`; "
                f"paired items={outcomes.paired_items})",
            )
        elif outcomes.paired_items == 0:
            lines.append("- Paired binary transitions: undefined (0 paired eligible items)")
            hm_line = _format_hm_bounds_line(outcomes.horowitz_manski_bounds)
            if hm_line is not None:
                lines.append(hm_line)
        else:
            assert outcomes.success_rate_delta is not None
            assert outcomes.disagreement_rate is not None
            lines.append(
                f"- Matched binary outcomes (n={outcomes.paired_items}): "
                f"wins-both={outcomes.wins_both}, losses-both={outcomes.losses_both}, "
                f"recovered={outcomes.recovered}, regressed={outcomes.regressed}",
            )
            if outcomes.exact_sign_test is None:
                suppressed_reason = outcomes.reason or "non_independent_pairs"
                sign_part = f"independent-pair test suppressed ({suppressed_reason})"
            else:
                sign_part = (
                    f"{outcomes.exact_sign_test} (discordant={outcomes.exact_sign_denominator}): "
                    f"p={outcomes.exact_sign_p_display}"
                )
            lines.append(
                f"- Paired change: {outcomes.success_rate_delta:+.2%}; "
                f"disagreement rate: {outcomes.disagreement_rate:.2%}; {sign_part}",
            )
            hm_line = _format_hm_bounds_line(outcomes.horowitz_manski_bounds)
            if hm_line is not None:
                lines.append(hm_line)
    return lines


def _format_hm_bounds_line(hm: Mapping[str, object] | None) -> str | None:
    if hm is None:
        return None
    raw_bounds = hm.get("diff_bounds")
    if not isinstance(raw_bounds, (list, tuple)) or len(raw_bounds) != 2:
        return None
    d_lo = _as_finite_float(raw_bounds[0])
    d_hi = _as_finite_float(raw_bounds[1])
    if d_lo is None or d_hi is None:
        return None
    return (
        f"- Horowitz-Manski worst-case bounds (N={hm.get('planned_total')}): "
        f"[{d_lo:+.2%}, {d_hi:+.2%}]"
    )


# ---------------------------------------------------------------------------
# SV2.4 — Protocol field comparison and four-field disclosure (ADR-SV-05)
# ---------------------------------------------------------------------------

ProtocolSource = Literal["requested", "dispatched", "observed", "provisional", "unknown"]
ProtocolDiffStatus = Literal["equal", "changed", "unknown"]
_ScalarValue = str | int | float | bool | None

_EVALSPEC_PATHS: dict[str, str] = {
    "effective_model_id": "model_info.name",
    "max_completion_tokens": "generation_config.generation_args.max_tokens",
    "temperature": "generation_config.generation_args.temperature",
}

_NON_CERTIFICATION_NOTE = (
    "Completing this disclosure records observed provenance, controls, and explicit "
    "unknowns; it never certifies cleanliness or absence of contamination."
)


@dataclass(frozen=True, slots=True)
class ProtocolFieldValue:
    """One safe protocol setting with its observation provenance."""

    value: _ScalarValue
    source: ProtocolSource
    evalspec_path: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "value": self.value,
            "source": self.source,
            "evalspec_path": self.evalspec_path,
        }


@dataclass(frozen=True, slots=True)
class RunProtocolSnapshot:
    """Safe protocol and execution-outcome summary for one ``(run_id, config)``."""

    run_id: str
    benchmark_id: str | None
    slice_id: str | None
    fields: dict[str, ProtocolFieldValue]
    execution_outcomes: dict[str, int | None]

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "benchmark_id": self.benchmark_id,
            "slice_id": self.slice_id,
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "execution_outcomes": dict(self.execution_outcomes),
        }


@dataclass(frozen=True, slots=True)
class ProtocolFieldDiff:
    """Field-level protocol diff across two runs; two unknowns never compare equal."""

    field: str
    evalspec_path: str | None
    status: ProtocolDiffStatus
    left_value: _ScalarValue
    left_source: ProtocolSource
    right_value: _ScalarValue
    right_source: ProtocolSource

    def to_dict(self) -> dict[str, object]:
        return {
            "field": self.field,
            "evalspec_path": self.evalspec_path,
            "status": self.status,
            "left_value": self.left_value,
            "left_source": self.left_source,
            "right_value": self.right_value,
            "right_source": self.right_source,
        }


@dataclass(frozen=True, slots=True)
class FourFieldDisclosure:
    """Structured four-field evaluation disclosure (arXiv:2608.29463, ADR-SV-05)."""

    strata_and_uncertainty: str
    harness_budget_and_resolution: str
    exposure_controls: dict[str, str]
    generation_provenance: str
    non_certification_note: str = _NON_CERTIFICATION_NOTE

    def to_dict(self) -> dict[str, object]:
        return {
            "strata_and_uncertainty": self.strata_and_uncertainty,
            "harness_budget_and_resolution": self.harness_budget_and_resolution,
            "exposure_controls": dict(self.exposure_controls),
            "generation_provenance": self.generation_provenance,
            "non_certification_note": self.non_certification_note,
        }


def _is_known_protocol_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or cleaned.lower() == "unknown":
        return None
    return cleaned


def _uniform_attr(rows: Sequence[EvidenceRecord], attr: str) -> str | None:
    if not rows:
        return None
    vals: set[str] = set()
    for row in rows:
        raw = getattr(row, attr)
        if raw is None:
            return None
        cleaned = _is_known_protocol_text(str(raw))
        if cleaned is None:
            return None
        if attr == "harness_version" and not is_captured_harness_version(cleaned):
            return None
        vals.add(cleaned)
    return next(iter(vals)) if len(vals) == 1 else None


def _uniform_meta(rows: Sequence[EvidenceRecord], key: str) -> str | None:
    if not rows:
        return None
    vals: set[str] = set()
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        cleaned = _is_known_protocol_text(meta.get(key))
        if cleaned is None:
            return None
        vals.add(cleaned)
    return next(iter(vals)) if len(vals) == 1 else None


def _uniform_effective_judge(rows: Sequence[EvidenceRecord]) -> str | None:
    if not rows:
        return None
    vals: set[str] = set()
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        native = row.native_score if isinstance(row.native_score, Mapping) else {}
        m_val = _is_known_protocol_text(meta.get("effective_judge_model_id"))
        n_val = _is_known_protocol_text(native.get("effective_judge_model_id"))
        if m_val is not None and n_val is not None and m_val != n_val:
            return None
        chosen = m_val if m_val is not None else n_val
        if chosen is None:
            return None
        vals.add(chosen)
    return next(iter(vals)) if len(vals) == 1 else None


def _parse_int_or_none(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _judge_dispatch_source(
    rows: Sequence[EvidenceRecord],
    *,
    any_launched: bool,
) -> ProtocolSource:
    """Derive effective-judge provenance from judge-phase evidence rather than group launch."""
    saw_explicit_false = False
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        native = row.native_score if isinstance(row.native_score, Mapping) else {}
        if meta.get("hle_judge_launched") == "true" or native.get("judge_launched") is True:
            return "dispatched"
        if meta.get("hle_judge_launched") == "false" or native.get("judge_launched") is False:
            saw_explicit_false = True
    if saw_explicit_false or not any_launched:
        return "requested"
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        if (
            row.adapter_id != "hle"
            or eligible_for_pass_at_k(row)
            or bool(meta.get("hle_judge_command"))
            or meta.get("hle_failed_phase") == "judge"
            or "run_judge_results.py" in str(meta.get("hle_command", ""))
        ):
            return "dispatched"
    return "unknown"


def _extract_group_execution_outcomes(group: Sequence[EvidenceRecord]) -> dict[str, int | None]:
    """Distinguish unique items, physical calls, retries, prelaunch drops, empty & parse misses."""
    all_bfcl_cat = bool(group) and all(is_bfcl_category_record(row) for row in group)
    unique_items: int | None
    if len(group) == 1 and is_aggregate_evidence_record(group[0]):
        agg_native = group[0].native_score if isinstance(group[0].native_score, Mapping) else {}
        u_samples = _as_positive_int(agg_native.get("unique_samples"))
        p_slots = _as_positive_int(agg_native.get("planned_sample_slots"))
        n_tot = _as_positive_int(agg_native.get("total"))
        unique_items = (
            u_samples
            if u_samples is not None
            else (p_slots if p_slots is not None else (n_tot if n_tot is not None else 1))
        )
    elif all_bfcl_cat:
        cat_totals = [_bfcl_category_case_total(row) for row in group]
        unique_items = (
            sum(t for t in cat_totals if t is not None)
            if all(t is not None for t in cat_totals)
            else None
        )
    else:
        unique_items = len({_item_id_for_record(row) for row in group})
    physical_calls = _physical_call_count(group)
    prelaunch_rejected = 0
    scored_items: int | None = 0
    scored_empty = 0
    empty_seen = False
    parse_failures = 0
    retries_observed = 0
    unobserved_calls = 0

    for row in group:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        native = row.native_score if isinstance(row.native_score, Mapping) else {}
        is_elig = eligible_for_pass_at_k(row)
        if is_prelaunch_or_unlaunched_record(row):
            prelaunch_rejected += 1
            continue

        if is_elig:
            if is_aggregate_evidence_record(row):
                n_tot = _as_positive_int(native.get("total"))
                if scored_items is not None:
                    scored_items += n_tot if n_tot is not None else 1
            elif is_bfcl_category_record(row):
                cat_tot = _bfcl_category_case_total(row)
                if cat_tot is None:
                    scored_items = None
                elif scored_items is not None:
                    scored_items += cat_tot
            elif scored_items is not None:
                scored_items += 1

        if row.failure_class in ("model_output_invalid", "runtime_output_unparseable"):
            parse_failures += 1

        # Retries: explicit attempts > 1 (CyberMetric `attempts`, `attempt_count`, `attempts_used`),
        # logical_attempt_number > 1, or extra rows per item.
        att_n = _row_explicit_attempts(row)
        if att_n is not None and att_n > 1:
            retries_observed += att_n - 1
        elif row.logical_attempt_number is not None and row.logical_attempt_number > 1:
            retries_observed += 1

        # Empty scored responses: aggregate count or per-row boolean/string flag.
        agg_empty = _as_non_negative_int(native.get("empty_or_whitespace_response_count"))
        if agg_empty is not None:
            empty_seen = True
            scored_empty += agg_empty
        elif isinstance(native.get("empty_response"), bool):
            empty_seen = True
            if native["empty_response"] and is_elig:
                scored_empty += 1
        elif meta.get("empty_response") in ("true", "false"):
            empty_seen = True
            if meta.get("empty_response") == "true" and is_elig:
                scored_empty += 1

        # Unobserved / missing response data (cannot establish call outcome).
        agg_missing = _as_non_negative_int(native.get("missing_response_count"))
        if agg_missing is not None:
            unobserved_calls += agg_missing
        elif row.failure_class in ("remote_infra_failure", "runtime_timeout") and not is_elig:
            unobserved_calls += 1

    distinct_targets = len({_item_id_for_record(row) for row in group})
    if len(group) > distinct_targets and retries_observed == 0:
        retries_observed = len(group) - distinct_targets

    return {
        "unique_items": unique_items,
        "physical_calls": physical_calls,
        "scored_items": scored_items,
        "prelaunch_rejected_slots": prelaunch_rejected,
        "scored_empty_responses": scored_empty if empty_seen else None,
        "parse_failures": parse_failures,
        "retries_observed": retries_observed,
        "unobserved_or_missing_calls": unobserved_calls,
    }


def extract_run_protocol_snapshots(
    records: Sequence[EvidenceRecord],
    *,
    prepared: PreparedEvidencePopulation | None = None,
) -> tuple[RunProtocolSnapshot, ...]:
    """Extract safe, non-secret protocol field snapshots per distinct ``(run_id, config)``."""
    if prepared is None and not records:
        return ()
    pop = prepare_evidence_population(
        prepared if prepared is not None else records,
        scope_by_config=True,
        allow_conflicts=False,
    )
    if not pop.records:
        return ()

    snapshots: list[RunProtocolSnapshot] = []
    for _, group in pop.groups:
        first = group[0]
        raw_cap = _uniform_meta(group, "hle_requested_max_completion_tokens")
        cap_val = _parse_int_or_none(raw_cap)
        if cap_val is None:
            native_caps: set[int] = set()
            all_present = True
            for r in group:
                if not isinstance(r.native_score, Mapping):
                    all_present = False
                    break
                parsed_cap = _parse_int_or_none(
                    r.native_score.get("requested_max_completion_tokens")
                )
                if parsed_cap is None or parsed_cap <= 0:
                    all_present = False
                    break
                native_caps.add(parsed_cap)
            if all_present and len(native_caps) == 1:
                cap_val = next(iter(native_caps))

        eff_model = _uniform_meta(group, "effective_model_id") or _uniform_meta(group, "api_model")
        eff_judge = _uniform_effective_judge(group)
        temp_val = _uniform_meta(group, "temperature")
        parser_val = _uniform_meta(group, "parser_version")

        def _mk(
            name: str,
            val: _ScalarValue,
            src: ProtocolSource,
        ) -> ProtocolFieldValue:
            return ProtocolFieldValue(
                value=val,
                source=src if val is not None else "unknown",
                evalspec_path=_EVALSPEC_PATHS.get(name),
            )

        exec_outcomes = _extract_group_execution_outcomes(group)
        any_launched = not all(is_prelaunch_or_unlaunched_record(r) for r in group)
        dispatch_src: ProtocolSource = "dispatched" if any_launched else "requested"
        judge_dispatch_src = _judge_dispatch_source(group, any_launched=any_launched)
        observed_src: ProtocolSource = "observed" if any_launched else "requested"

        bench_ver = _uniform_attr(group, "benchmark_version")
        if bench_ver is None:
            bench_ver_src: ProtocolSource = "unknown"
        elif is_provisional_benchmark_version(bench_ver):
            bench_ver_src = "provisional"
        else:
            bench_ver_src = observed_src

        fields: dict[str, ProtocolFieldValue] = {
            "benchmark_version": _mk("benchmark_version", bench_ver, bench_ver_src),
            "adapter_id": _mk("adapter_id", _uniform_attr(group, "adapter_id"), "requested"),
            "harness_kind": _mk("harness_kind", _uniform_attr(group, "harness_kind"), "requested"),
            "harness_version": _mk(
                "harness_version", _uniform_attr(group, "harness_version"), observed_src
            ),
            "model_id": _mk("model_id", _uniform_attr(group, "model_id"), "requested"),
            "effective_model_id": _mk("effective_model_id", eff_model, dispatch_src),
            "judge_model_id": _mk(
                "judge_model_id", _uniform_attr(group, "judge_model_id"), "requested"
            ),
            "effective_judge_model_id": _mk(
                "effective_judge_model_id", eff_judge, judge_dispatch_src
            ),
            "provider_id": _mk("provider_id", _uniform_attr(group, "provider_id"), "requested"),
            "provider_config_hash": _mk(
                "provider_config_hash",
                _uniform_attr(group, "provider_config_hash"),
                dispatch_src,
            ),
            "runtime_id": _mk("runtime_id", _uniform_attr(group, "runtime_id"), "requested"),
            "runtime_version": _mk(
                "runtime_version", _uniform_attr(group, "runtime_version"), observed_src
            ),
            "agent_id": _mk("agent_id", _uniform_attr(group, "agent_id"), "requested"),
            "max_completion_tokens": _mk("max_completion_tokens", cap_val, dispatch_src),
            "temperature": _mk("temperature", temp_val, dispatch_src),
            "parser_version": _mk("parser_version", parser_val, dispatch_src),
        }
        snapshots.append(
            RunProtocolSnapshot(
                run_id=first.run_id,
                benchmark_id=first.benchmark_id,
                slice_id=first.slice_id,
                fields=fields,
                execution_outcomes=exec_outcomes,
            )
        )
    return tuple(snapshots)


def diff_run_protocol_snapshots(
    left: RunProtocolSnapshot,
    right: RunProtocolSnapshot,
) -> tuple[ProtocolFieldDiff, ...]:
    """Compare safe protocol fields across two runs; two unknowns are never equal."""
    all_fields = list(dict.fromkeys([*left.fields.keys(), *right.fields.keys()]))
    diffs: list[ProtocolFieldDiff] = []
    for name in all_fields:
        lv = left.fields.get(name, ProtocolFieldValue(None, "unknown", _EVALSPEC_PATHS.get(name)))
        rv = right.fields.get(name, ProtocolFieldValue(None, "unknown", _EVALSPEC_PATHS.get(name)))
        if (
            lv.source in ("unknown", "provisional")
            or rv.source in ("unknown", "provisional")
            or lv.value is None
            or rv.value is None
        ):
            status: ProtocolDiffStatus = "unknown"
        elif lv.value == rv.value:
            status = "equal"
        else:
            status = "changed"
        diffs.append(
            ProtocolFieldDiff(
                field=name,
                evalspec_path=lv.evalspec_path or rv.evalspec_path,
                status=status,
                left_value=lv.value,
                left_source=lv.source,
                right_value=rv.value,
                right_source=rv.source,
            )
        )
    return tuple(diffs)


def _retrieval_audit_coverage(record: EvidenceRecord) -> str | None:
    """Return explicit retrieval observation coverage from adapter_metadata, if present."""
    if not isinstance(record.adapter_metadata, Mapping):
        return None
    raw = record.adapter_metadata.get("retrieval_audit_coverage")
    if raw is None:
        return None
    val = str(raw).strip()
    return val or None


def _summarize_retrieval_coverage(records: Sequence[EvidenceRecord]) -> tuple[int, int, list[str]]:
    """Return (usable_rows, missing_coverage_rows, sorted_non_usable_coverages)."""
    usable_rows = 0
    missing_rows = 0
    non_usable: set[str] = set()
    for record in records:
        cov = _retrieval_audit_coverage(record)
        if cov is None:
            missing_rows += 1
        elif cov == "usable" and record.retrieval_audit in (
            "no_retrieval_observed",
            "retrieval_observed",
        ):
            usable_rows += 1
        elif cov == "usable":
            non_usable.add(f"inconsistent:{record.retrieval_audit or 'unaudited'}")
        else:
            non_usable.add(cov)
    return usable_rows, missing_rows, sorted(non_usable)


def _format_incomplete_coverage_detail(
    *,
    total_rows: int,
    usable_rows: int,
    missing_rows: int,
    non_usable: Sequence[str],
    unaudited_rows: int = 0,
) -> str:
    """Format ADR-SV-04 incomplete or unknown retrieval observation coverage detail."""
    details = [f"{usable_rows}/{total_rows} usable"]
    if non_usable:
        details.append(f"non-usable={','.join(non_usable)}")
    if missing_rows > 0:
        details.append(f"{missing_rows}/{total_rows} missing coverage metadata")
    if unaudited_rows > 0:
        details.append(f"{unaudited_rows}/{total_rows} unaudited")
    if usable_rows > 0:
        prefix = "partial observation coverage"
    elif missing_rows == total_rows and not non_usable:
        prefix = "observation coverage unknown"
    else:
        prefix = "observation coverage incomplete"
    return f"{prefix}: {', '.join(details)}"


def build_four_field_disclosure(
    records: Sequence[EvidenceRecord],
    summaries: Sequence[RunNativeScoreSummary] | None = None,
    *,
    prepared: PreparedEvidencePopulation | None = None,
    snapshots: Sequence[RunProtocolSnapshot] | None = None,
) -> FourFieldDisclosure:
    """Build structured four-field disclosure (ADR-SV-05) with explicit unknowns."""
    pop = prepare_evidence_population(
        prepared if prepared is not None else records,
        scope_by_config=True,
        allow_conflicts=False,
    )
    records = pop.records
    resolved_summaries = (
        tuple(summaries)
        if summaries is not None
        else summarize_native_scores(records, prepared=pop)
    )
    resolved_snapshots = (
        tuple(snapshots)
        if snapshots is not None
        else extract_run_protocol_snapshots(records, prepared=pop)
    )

    # 1. Strata, sizes, and uncertainty / aggregate explanation.
    strata_parts: list[str] = []
    for s in resolved_summaries:
        label = f"{s.benchmark_id or 'legacy'}/{s.slice_id or 'unknown'}"
        if s.evidence_shape == "aggregate_slice":
            detail = (
                f"{s.native_total} {s.unit}" if s.native_total is not None else "unscored aggregate"
            )
            if s.unique_samples is not None and s.epochs is not None:
                detail += f" ({s.unique_samples} unique x {s.epochs} epochs)"
            strata_parts.append(
                f"{s.run_id} [{label}]: whole-slice aggregate ({detail}; "
                f"interpretation={s.interpretation_label or 'unassessed'})",
            )
        elif s.evidence_shape == "category_aggregate":
            detail = (
                f"{s.native_total} {s.unit} across {s.eligible_rows}/{s.total_rows} categories"
                if s.native_total is not None
                else (
                    f"{s.eligible_rows}/{s.total_rows} eligible categories (case counts uncaptured)"
                )
            )
            strata_parts.append(
                f"{s.run_id} [{label}]: category-level aggregate ({detail}; "
                f"interpretation={s.interpretation_label or 'unassessed'})",
            )
        elif s.evidence_shape == "prelaunch_or_unscored":
            strata_parts.append(
                f"{s.run_id} [{label}]: prelaunch/unscored across "
                f"{s.planned_slots or s.total_rows} planned slots",
            )
        else:
            strata_parts.append(
                f"{s.run_id} [{label}]: {s.eligible_rows}/{s.total_rows} eligible items "
                f"(interpretation={s.interpretation_label or 'unassessed'})",
            )
    strata_text = "; ".join(strata_parts) if strata_parts else "unassessed (no evidence records)"

    # 2. Harness, budget, attempts, and resolution rule.
    harness_parts: list[str] = []
    for snap, summ in zip(
        resolved_snapshots,
        resolved_summaries[: len(resolved_snapshots)],
        strict=False,
    ):
        hv = snap.fields["harness_version"].value or "unverifiable"
        cap = snap.fields["max_completion_tokens"].value
        cap_str = str(cap) if cap is not None else "unverifiable (not captured)"
        eo = snap.execution_outcomes
        items_str = str(eo["unique_items"]) if eo["unique_items"] is not None else "unknown"
        calls_str = str(eo["physical_calls"]) if eo["physical_calls"] is not None else "unknown"
        harness_parts.append(
            f"{snap.run_id}: harness={hv}, max_completion_tokens={cap_str}, "
            f"items={items_str}, physical_calls={calls_str}, "
            f"scoring_authority={summ.scoring_authority}",
        )
    harness_text = "; ".join(harness_parts) if harness_parts else "unverifiable"

    # 3. Separate exposure controls (direct, derivative, temporal, distributional, eval-time).
    contam_labels = sorted({r.contamination_label for r in records if r.contamination_label})
    direct_ctrl = (
        f"recorded contamination_label={','.join(contam_labels)} (no direct-exposure test)"
        if contam_labels
        else "unassessed"
    )
    variant_kinds = sorted(
        {
            str(r.adapter_metadata.get("variant_kind"))
            for r in records
            if isinstance(r.adapter_metadata, Mapping) and r.adapter_metadata.get("variant_kind")
        }
    )
    derivative_ctrl = (
        f"diagnostic derivative variant={','.join(variant_kinds)} "
        "(sensitivity only, not clean score)"
        if variant_kinds
        else "unassessed"
    )
    retrieval_vals = sorted({r.retrieval_audit for r in records if r.retrieval_audit})
    retrieval_present = sum(1 for r in records if r.retrieval_audit is not None)
    has_unaudited_retrieval = retrieval_present < len(records)
    usable_cov_rows, missing_cov_rows, non_usable_covs = _summarize_retrieval_coverage(records)
    egress_vals = sorted({r.egress_control for r in records if r.egress_control})
    egress_present = sum(1 for r in records if r.egress_control is not None)
    has_missing_egress = egress_present < len(records)
    egress_txt = (
        ",".join(egress_vals)
        if egress_vals and not has_missing_egress
        else (
            f"partial({','.join(egress_vals)}; {egress_present}/{len(records)} rows)"
            if egress_vals
            else "unverifiable"
        )
    )
    if "retrieval_observed" in retrieval_vals:
        if usable_cov_rows == len(records) and not has_unaudited_retrieval:
            eval_time_ctrl = "alert: retrieval_observed in trial audit"
        else:
            obs_detail = _format_incomplete_coverage_detail(
                total_rows=len(records),
                usable_rows=usable_cov_rows,
                missing_rows=missing_cov_rows,
                non_usable=non_usable_covs,
                unaudited_rows=len(records) - retrieval_present,
            )
            eval_time_ctrl = f"alert: retrieval_observed in trial audit ({obs_detail})"
    elif (
        retrieval_vals == ["no_retrieval_observed"]
        and not has_unaudited_retrieval
        and usable_cov_rows == len(records)
    ):
        eval_time_ctrl = (
            f"observed: retrieval_audit=no_retrieval_observed, "
            f"coverage=usable ({usable_cov_rows}/{len(records)} rows), egress={egress_txt}"
        )
    elif (
        retrieval_vals == ["not_run"]
        and not has_unaudited_retrieval
        and egress_vals == ["not_applicable"]
        and not has_missing_egress
    ):
        eval_time_ctrl = "not_applicable (model-only host lane; no container agent)"
    elif retrieval_vals:
        cov_suffix = (
            f"; partial coverage {retrieval_present}/{len(records)} rows"
            if has_unaudited_retrieval
            else ""
        )
        obs_suffix = ""
        if usable_cov_rows < len(records):
            obs_detail = _format_incomplete_coverage_detail(
                total_rows=len(records),
                usable_rows=usable_cov_rows,
                missing_rows=missing_cov_rows,
                non_usable=non_usable_covs,
            )
            obs_suffix = f"; {obs_detail}"
        eval_time_ctrl = (
            f"unverifiable (retrieval_audit={','.join(retrieval_vals)}{cov_suffix}"
            f"{obs_suffix}, egress={egress_txt})"
        )
    else:
        eval_time_ctrl = "unassessed"

    exposure_controls = {
        "direct_exposure": direct_ctrl,
        "derivative_exposure": derivative_ctrl,
        "temporal_exposure": "unverifiable (no pre-cutoff training provenance attached)",
        "distributional_exposure": "unassessed",
        "evaluation_time_exposure": eval_time_ctrl,
    }

    # 4. Generation procedure vs output availability.
    has_captured_harness = bool(resolved_snapshots) and all(
        snap.fields["harness_version"].source != "unknown"
        and snap.fields["harness_version"].value is not None
        and is_captured_harness_version(str(snap.fields["harness_version"].value))
        for snap in resolved_snapshots
    )
    has_artifacts = any(bool(r.verifier_log_path or r.artifact_paths) for r in records)
    if has_captured_harness and has_artifacts:
        gen_prov = (
            "pinned harness identity and output artifact references recorded "
            "(outputs local/private)"
        )
    elif has_artifacts:
        gen_prov = "output references recorded; generation procedure partially unverifiable"
    else:
        gen_prov = (
            "unverifiable (only evidence summary rows present; "
            "generation artifacts withheld/absent)"
        )

    return FourFieldDisclosure(
        strata_and_uncertainty=strata_text,
        harness_budget_and_resolution=harness_text,
        exposure_controls=exposure_controls,
        generation_provenance=gen_prov,
    )


def render_protocol_and_disclosure_markdown(
    records: Sequence[EvidenceRecord],
    summaries: Sequence[RunNativeScoreSummary] | None = None,
    *,
    prepared: PreparedEvidencePopulation | None = None,
) -> list[str]:
    """Render protocol settings (or two-run field diff) and 4-field disclosure."""
    pop = prepare_evidence_population(
        prepared if prepared is not None else records,
        scope_by_config=True,
        allow_conflicts=False,
    )
    snapshots = extract_run_protocol_snapshots(pop.records, prepared=pop)
    if not snapshots:
        return []
    lines: list[str] = []
    if len(snapshots) == 2:
        left, right = snapshots
        diffs = diff_run_protocol_snapshots(left, right)
        lines.extend(
            [
                "## Protocol Configuration Comparison",
                "",
                f"Settings comparison only (`{left.run_id}` vs `{right.run_id}`); "
                "two unknown values never compare equal, and no score delta is computed here.",
                "",
                f"| Field | EvalSpec path | `{_md_cell(left.run_id)}` (source) "
                f"| `{_md_cell(right.run_id)}` (source) | Status |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for d in diffs:
            ep = f"`{d.evalspec_path}`" if d.evalspec_path else "-"
            lv = f"`{d.left_value}` ({d.left_source})" if d.left_value is not None else "unknown"
            rv = f"`{d.right_value}` ({d.right_source})" if d.right_value is not None else "unknown"
            lines.append(f"| `{d.field}` | {ep} | {_md_cell(lv)} | {_md_cell(rv)} | `{d.status}` |")
        lines.append("")
    else:
        lines.extend(["## Protocol & Execution Settings", ""])
        for snap in snapshots:
            known_bits = [
                f"{k}={v.value} ({v.source})" for k, v in snap.fields.items() if v.value is not None
            ]
            unknown_bits = [k for k, v in snap.fields.items() if v.value is None]
            eo = snap.execution_outcomes
            lines.append(
                f"- **`{_md_cell(snap.run_id)}`**: "
                + (", ".join(known_bits) if known_bits else "no known protocol fields")
                + (f"; unknown: {', '.join(unknown_bits)}" if unknown_bits else "")
            )
            scored_empty_str = (
                str(eo["scored_empty_responses"])
                if eo["scored_empty_responses"] is not None
                else "unknown"
            )
            items_str = str(eo["unique_items"]) if eo["unique_items"] is not None else "unknown"
            scored_str = str(eo["scored_items"]) if eo["scored_items"] is not None else "unknown"
            calls_str = str(eo["physical_calls"]) if eo["physical_calls"] is not None else "unknown"
            lines.append(
                f"  - Execution outcomes: unique_items={items_str}, "
                f"physical_calls={calls_str}, scored_items={scored_str}, "
                f"prelaunch_rejected={eo['prelaunch_rejected_slots']}, "
                f"scored_empty={scored_empty_str}, "
                f"parse_failures={eo['parse_failures']}, retries={eo['retries_observed']}, "
                f"unobserved_calls={eo['unobserved_or_missing_calls']}"
            )
        lines.append("")

    if len(snapshots) == 2:
        for snap in snapshots:
            eo = snap.execution_outcomes
            scored_empty_str = (
                str(eo["scored_empty_responses"])
                if eo["scored_empty_responses"] is not None
                else "unknown"
            )
            items_str = str(eo["unique_items"]) if eo["unique_items"] is not None else "unknown"
            scored_str = str(eo["scored_items"]) if eo["scored_items"] is not None else "unknown"
            calls_str = str(eo["physical_calls"]) if eo["physical_calls"] is not None else "unknown"
            lines.append(
                f"- Execution outcomes (`{_md_cell(snap.run_id)}`): "
                f"unique_items={items_str}, physical_calls={calls_str}, "
                f"scored_items={scored_str}, "
                f"prelaunch_rejected={eo['prelaunch_rejected_slots']}, "
                f"scored_empty={scored_empty_str}, "
                f"parse_failures={eo['parse_failures']}, retries={eo['retries_observed']}, "
                f"unobserved_calls={eo['unobserved_or_missing_calls']}"
            )
        lines.append("")

    disclosure = build_four_field_disclosure(
        pop.records,
        summaries,
        prepared=pop,
        snapshots=snapshots,
    )
    lines.extend(
        [
            "## Evaluation Disclosure",
            "",
            f"- **Strata, sizes & uncertainty:** {disclosure.strata_and_uncertainty}",
            "- **Harness, budget, attempts & resolution:** "
            f"{disclosure.harness_budget_and_resolution}",
            "- **Exposure controls:** "
            + "; ".join(f"{k}={v}" for k, v in disclosure.exposure_controls.items()),
            f"- **Generation provenance:** {disclosure.generation_provenance}",
            f"- **Limitation:** {disclosure.non_certification_note}",
            "",
        ]
    )
    return lines


__all__ = [
    "EvidenceShapeKind",
    "EvidenceUnitKind",
    "FourFieldDisclosure",
    "PairedCoverageSummary",
    "PairedOutcomeBreakdown",
    "PreparedEvidencePopulation",
    "ProtocolDiffStatus",
    "ProtocolFieldDiff",
    "ProtocolFieldValue",
    "ProtocolSource",
    "RunNativeScoreSummary",
    "RunProtocolSnapshot",
    "ScoreStatus",
    "ScoreUnit",
    "WholeSliceOutcome",
    "build_four_field_disclosure",
    "build_paired_item_accounting",
    "classify_evidence_unit",
    "diff_run_protocol_snapshots",
    "extract_run_protocol_snapshots",
    "format_native_score_line",
    "is_aggregate_evidence_record",
    "is_bfcl_category_record",
    "is_non_instance_aggregate_record",
    "is_prelaunch_or_unlaunched_record",
    "prepare_evidence_population",
    "render_native_score_summary_markdown",
    "render_paired_accounting_markdown",
    "render_protocol_and_disclosure_markdown",
    "require_per_instance_comparison_unit",
    "summarize_native_scores",
]
