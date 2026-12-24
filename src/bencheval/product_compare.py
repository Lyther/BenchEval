"""Explicit product-configuration comparison for BenchEval evidence."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from bencheval.evidence import (
    EvidenceRecord,
    aggregate_phase_timings,
    count_ineligible_pass_at_k,
    eligible_for_pass_at_k,
    extract_record_diagnostics,
    summarize_measured_cost_usd,
)
from bencheval.exceptions import ComparisonError
from bencheval.pricing import (
    CostEstimate,
    PricingSheet,
    estimate_records_cost,
    load_default_pricing,
)
from bencheval.provenance_gates import (
    configured_wall_budget_validity_reasons,
    is_captured_axis,
    is_captured_harness_version,
    is_provisional_benchmark_version,
    is_uncaptured_harness_version,
)
from bencheval.runtime_compare import _axis_values, _instance_key
from bencheval.score_summary import (
    PairedCoverageSummary,
    PairedOutcomeBreakdown,
    PreparedEvidencePopulation,
    build_paired_item_accounting,
    prepare_evidence_population,
    render_paired_accounting_markdown,
    require_per_instance_comparison_unit,
)
from bencheval.stats import (
    aggregate_pass_hat_k,
    paired_diff_ci,
    wilson_rate,
)

_PRODUCT_AXES: tuple[str, ...] = ("model_id", "runtime_id", "agent_id", "provider_id")


@dataclass(frozen=True, slots=True)
class ProductComparisonValidityVerdict:
    valid: bool
    interpretation_label: str
    reasons: tuple[str, ...]
    caveats: tuple[str, ...]
    benchmark_id: str | None
    slice_id: str | None
    varied_axes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProductSideSummary:
    runtime_id: str | None
    agent_id: str | None
    model_id: str | None
    provider_id: str | None
    pass_rate: float
    ci_low: float
    ci_high: float
    pass_count: int
    attempt_count: int
    task_count: int
    pass_hat_k: dict[int, tuple[float, int]]
    failed_attempts: int
    invalid_excluded: int
    dual_outcome_conflicts: int
    phase_timings_sec: dict[str, float]
    total_latency_sec: float
    total_cost_usd: float | None
    cost_estimate: CostEstimate
    cost_metered_count: int = 0
    cost_unmetered_count: int = 0


@dataclass(frozen=True, slots=True)
class ProductInstanceDelta:
    instance_id: str
    baseline_pass: bool
    current_pass: bool
    baseline_pass_rate: float
    current_pass_rate: float
    baseline_attempts: int
    current_attempts: int
    baseline_verifier_reward: float | None
    current_verifier_reward: float | None
    baseline_failure_class: str | None
    current_failure_class: str | None
    baseline_runtime_exception_type: str | None
    current_runtime_exception_type: str | None
    baseline_dual_outcome_conflict: bool
    current_dual_outcome_conflict: bool
    baseline_phase_timings_sec: dict[str, float]
    current_phase_timings_sec: dict[str, float]
    baseline_cost_usd: float | None
    current_cost_usd: float | None
    baseline_latency_sec: float
    current_latency_sec: float
    baseline_cost_metered_count: int = 0
    baseline_cost_unmetered_count: int = 0
    current_cost_metered_count: int = 0
    current_cost_unmetered_count: int = 0


@dataclass(frozen=True, slots=True)
class ProductComparisonReport:
    benchmark_id: str
    slice_id: str
    adapter_id: str
    interpretation_label: str
    validity: ProductComparisonValidityVerdict
    caveats: tuple[str, ...]
    varied_axes: tuple[str, ...]
    instance_count: int
    baseline: ProductSideSummary
    current: ProductSideSummary
    pass_rate_delta: float
    pass_rate_delta_ci_low: float
    pass_rate_delta_ci_high: float
    instance_deltas: tuple[ProductInstanceDelta, ...]
    missing_in_current: tuple[str, ...]
    missing_in_baseline: tuple[str, ...]
    generated_at: datetime
    coverage: PairedCoverageSummary | None = None
    paired_outcomes: PairedOutcomeBreakdown | None = None

    def to_dict(self) -> dict[str, object]:
        def _side_dict(side: ProductSideSummary) -> dict[str, object]:
            return {
                "runtime_id": side.runtime_id,
                "agent_id": side.agent_id,
                "model_id": side.model_id,
                "provider_id": side.provider_id,
                "pass_rate": side.pass_rate,
                "ci_low": side.ci_low,
                "ci_high": side.ci_high,
                "pass_count": side.pass_count,
                "attempt_count": side.attempt_count,
                "task_count": side.task_count,
                "pass_hat_k": {
                    str(k): {"value": v, "task_count": n}
                    for k, (v, n) in sorted(side.pass_hat_k.items())
                },
                "failed_attempts": side.failed_attempts,
                "invalid_excluded": side.invalid_excluded,
                "dual_outcome_conflicts": side.dual_outcome_conflicts,
                "phase_timings_sec": dict(side.phase_timings_sec),
                "total_latency_sec": side.total_latency_sec,
                "total_cost_usd": side.total_cost_usd,
                "cost_metered_count": side.cost_metered_count,
                "cost_unmetered_count": side.cost_unmetered_count,
                "cost_estimate": {
                    "estimated_usd": side.cost_estimate.estimated_usd,
                    "basis": side.cost_estimate.basis,
                    "pricing_version": side.cost_estimate.pricing_version,
                    "prompt_tokens": side.cost_estimate.prompt_tokens,
                    "visible_completion_tokens": side.cost_estimate.visible_completion_tokens,
                    "output_tokens_billed": side.cost_estimate.output_tokens_billed,
                    "unattributed_tokens": side.cost_estimate.unattributed_tokens,
                    "total_tokens": side.cost_estimate.total_tokens,
                    "priced_records": side.cost_estimate.priced_records,
                    "unpriced_records": side.cost_estimate.unpriced_records,
                },
            }

        payload: dict[str, object] = {
            "benchmark_id": self.benchmark_id,
            "slice_id": self.slice_id,
            "adapter_id": self.adapter_id,
            "interpretation_label": self.interpretation_label,
            "validity": {
                "valid": self.validity.valid,
                "interpretation_label": self.validity.interpretation_label,
                "reasons": list(self.validity.reasons),
                "caveats": list(self.validity.caveats),
                "varied_axes": list(self.validity.varied_axes),
            },
            "caveats": list(self.caveats),
            "varied_axes": list(self.varied_axes),
            "instance_count": self.instance_count,
            "baseline": _side_dict(self.baseline),
            "current": _side_dict(self.current),
            "pass_rate_delta": self.pass_rate_delta,
            "pass_rate_delta_ci_low": self.pass_rate_delta_ci_low,
            "pass_rate_delta_ci_high": self.pass_rate_delta_ci_high,
            "missing_in_current": list(self.missing_in_current),
            "missing_in_baseline": list(self.missing_in_baseline),
            "instance_deltas": [
                {
                    "instance_id": row.instance_id,
                    "baseline_pass": row.baseline_pass,
                    "current_pass": row.current_pass,
                    "baseline_pass_rate": row.baseline_pass_rate,
                    "current_pass_rate": row.current_pass_rate,
                    "baseline_attempts": row.baseline_attempts,
                    "current_attempts": row.current_attempts,
                    "baseline_verifier_reward": row.baseline_verifier_reward,
                    "current_verifier_reward": row.current_verifier_reward,
                    "baseline_failure_class": row.baseline_failure_class,
                    "current_failure_class": row.current_failure_class,
                    "baseline_runtime_exception_type": row.baseline_runtime_exception_type,
                    "current_runtime_exception_type": row.current_runtime_exception_type,
                    "baseline_dual_outcome_conflict": row.baseline_dual_outcome_conflict,
                    "current_dual_outcome_conflict": row.current_dual_outcome_conflict,
                    "baseline_phase_timings_sec": dict(row.baseline_phase_timings_sec),
                    "current_phase_timings_sec": dict(row.current_phase_timings_sec),
                    "baseline_cost_usd": row.baseline_cost_usd,
                    "current_cost_usd": row.current_cost_usd,
                    "baseline_cost_metered_count": row.baseline_cost_metered_count,
                    "baseline_cost_unmetered_count": row.baseline_cost_unmetered_count,
                    "current_cost_metered_count": row.current_cost_metered_count,
                    "current_cost_unmetered_count": row.current_cost_unmetered_count,
                    "baseline_latency_sec": row.baseline_latency_sec,
                    "current_latency_sec": row.current_latency_sec,
                }
                for row in self.instance_deltas
            ],
            "generated_at": self.generated_at.isoformat(),
        }
        if self.coverage is not None:
            payload["coverage"] = self.coverage.to_dict()
        if self.paired_outcomes is not None:
            payload["paired_outcomes"] = self.paired_outcomes.to_dict()
        return payload


def _prepare_side_rows(
    rows: Sequence[EvidenceRecord],
    side_name: str,
) -> tuple[PreparedEvidencePopulation, list[str]]:
    # Product comparisons intentionally use scope_by_config=False so conflicting
    # configurations on the same attempt key within one side surface as reasons.
    pop = prepare_evidence_population(rows, scope_by_config=False, allow_conflicts=True)
    reasons = [
        f"conflicting duplicate attempt key within {side_name}: {task_key}"
        for task_key in pop.conflicts
    ]
    return pop, reasons


def _group_by_instance(records: Sequence[EvidenceRecord]) -> dict[str, list[EvidenceRecord]]:
    grouped: dict[str, list[EvidenceRecord]] = {}
    for record in records:
        grouped.setdefault(_instance_key(record), []).append(record)
    return grouped


def _single_axis(records: Sequence[EvidenceRecord], axis: str) -> str | None:
    values = {getattr(r, axis) for r in records}
    return next(iter(values)) if len(values) == 1 else None


def assess_product_comparison_validity(
    baseline: list[EvidenceRecord],
    current: list[EvidenceRecord],
    *,
    prepared_baseline: PreparedEvidencePopulation | None = None,
    prepared_current: PreparedEvidencePopulation | None = None,
) -> ProductComparisonValidityVerdict:
    """Validate paired provenance and constant per-side stacks for product comparison."""
    if not baseline or not current:
        raise ComparisonError("baseline and current evidence must be non-empty")
    require_per_instance_comparison_unit(baseline, current)

    reasons: list[str] = []
    caveats: list[str] = []
    if prepared_baseline is not None and not prepared_baseline.scope_by_config:
        base_pop = prepared_baseline
        base_conflicts = [
            f"conflicting duplicate attempt key within baseline: {task_key}"
            for task_key in base_pop.conflicts
        ]
    else:
        base_pop, base_conflicts = _prepare_side_rows(baseline, "baseline")
    if prepared_current is not None and not prepared_current.scope_by_config:
        cur_pop = prepared_current
        cur_conflicts = [
            f"conflicting duplicate attempt key within current: {task_key}"
            for task_key in cur_pop.conflicts
        ]
    else:
        cur_pop, cur_conflicts = _prepare_side_rows(current, "current")
    deduped_baseline = list(base_pop.records)
    deduped_current = list(cur_pop.records)
    reasons.extend(base_conflicts)
    reasons.extend(cur_conflicts)
    combined = deduped_baseline + deduped_current

    benchmarks = _axis_values(combined, lambda r: r.benchmark_id)
    slices = _axis_values(combined, lambda r: r.slice_id)
    adapters = _axis_values(combined, lambda r: r.adapter_id)
    harness_versions = _axis_values(combined, lambda r: r.harness_version)
    benchmark_versions = _axis_values(combined, lambda r: r.benchmark_version)
    judge_models = _axis_values(combined, lambda r: r.judge_model_id)

    if None in benchmarks or len(benchmarks) != 1:
        reasons.append("benchmark_id must be identical across all rows")
    if None in slices or len(slices) != 1:
        reasons.append("slice_id must be identical across all rows")
    if None in adapters or len(adapters) != 1:
        reasons.append("adapter_id must be identical across all rows")
    if None in benchmark_versions or len(benchmark_versions) != 1:
        reasons.append("benchmark_version must be present and identical across all rows")
    elif any(not is_captured_axis(v) for v in benchmark_versions):
        reasons.append("benchmark_version must be a nonempty captured axis")
    elif any(is_provisional_benchmark_version(v) for v in benchmark_versions):
        reasons.append("provisional benchmark_version cannot qualify a product comparison")

    if None in harness_versions or len(harness_versions) != 1:
        reasons.append("harness_version must be present and identical across all rows")
    elif any(not is_captured_harness_version(v) for v in harness_versions):
        reasons.append("harness_version must be a nonempty captured revision")
    if any(is_uncaptured_harness_version(v) for v in harness_versions):
        reasons.append("uncaptured harness_version fallback cannot qualify a product comparison")

    if judge_models != {None} and (
        None in judge_models
        or len(judge_models) != 1
        or any(not is_captured_axis(v) for v in judge_models)
    ):
        reasons.append("judge_model_id must be present and identical when a judge is used")

    wall_reasons, wall_caveats = configured_wall_budget_validity_reasons(
        deduped_baseline,
        deduped_current,
    )
    reasons.extend(wall_reasons)

    if any(r.interpretation_label == "diagnostic" for r in combined):
        reasons.append("diagnostic interpretation_label rows cannot qualify a product comparison")

    for side_name, side_rows in (("baseline", deduped_baseline), ("current", deduped_current)):
        for axis in _PRODUCT_AXES:
            values = {getattr(r, axis) for r in side_rows}
            if len(values) != 1:
                reasons.append(f"{axis} must be constant within {side_name}")
            elif axis == "model_id" and None in values:
                reasons.append(f"model_id must be set on all {side_name} rows")
        has_runtime = {r.runtime_id for r in side_rows} != {None}
        has_agent = {r.agent_id for r in side_rows} != {None}
        if has_runtime:
            rt_versions = {r.runtime_version for r in side_rows}
            if len(rt_versions) != 1:
                reasons.append(f"runtime_version must be constant within {side_name}")
            elif any(not is_captured_axis(v) for v in rt_versions):
                reasons.append(
                    f"runtime_version must be captured within {side_name} when runtime_id is set",
                )
            rt_hashes = {r.runtime_config_hash for r in side_rows}
            if len(rt_hashes) != 1:
                reasons.append(f"runtime_config_hash must be constant within {side_name}")
            elif any(not is_captured_axis(v) for v in rt_hashes):
                reasons.append(
                    f"runtime_config_hash must be captured within {side_name} "
                    "when runtime_id is set",
                )
        elif has_agent:
            rt_versions = {r.runtime_version for r in side_rows}
            if rt_versions != {None} and len(rt_versions) != 1:
                reasons.append(f"runtime_version must be constant within {side_name}")
            rt_hashes = {r.runtime_config_hash for r in side_rows}
            if len(rt_hashes) != 1:
                reasons.append(f"runtime_config_hash must be constant within {side_name}")
            elif any(not is_captured_axis(v) for v in rt_hashes):
                reasons.append(
                    f"runtime_config_hash must be captured within {side_name} when agent_id is set",
                )
        else:
            rt_hashes = {r.runtime_config_hash for r in side_rows}
            if rt_hashes != {None} and len(rt_hashes) != 1:
                reasons.append(f"runtime_config_hash must be constant within {side_name}")

        if {r.provider_id for r in side_rows} != {None}:
            prov_hashes = {r.provider_config_hash for r in side_rows}
            if len(prov_hashes) != 1:
                reasons.append(f"provider_config_hash must be constant within {side_name}")
            elif any(not is_captured_axis(v) for v in prov_hashes):
                reasons.append(
                    f"provider_config_hash must be captured within {side_name} "
                    "when provider_id is set",
                )
        else:
            prov_hashes = {r.provider_config_hash for r in side_rows}
            if prov_hashes != {None} and len(prov_hashes) != 1:
                reasons.append(f"provider_config_hash must be constant within {side_name}")

    varied_list = [
        axis
        for axis in _PRODUCT_AXES
        if {getattr(r, axis) for r in deduped_baseline}
        != {getattr(r, axis) for r in deduped_current}
    ]
    if "runtime_id" not in varied_list and "agent_id" not in varied_list:
        if {r.runtime_version for r in deduped_baseline} != {
            r.runtime_version for r in deduped_current
        }:
            varied_list.append("runtime_version")
        if {r.runtime_config_hash for r in deduped_baseline} != {
            r.runtime_config_hash for r in deduped_current
        }:
            varied_list.append("runtime_config_hash")
    if "provider_id" not in varied_list and {r.provider_config_hash for r in deduped_baseline} != {
        r.provider_config_hash for r in deduped_current
    }:
        varied_list.append("provider_config_hash")
    varied_axes = tuple(varied_list)
    if len(varied_axes) >= 2:
        caveats.append("product_comparison_confounded_axes")

    eligible_b = [r for r in deduped_baseline if eligible_for_pass_at_k(r)]
    eligible_c = [r for r in deduped_current if eligible_for_pass_at_k(r)]
    if not eligible_b or not eligible_c:
        reasons.append("zero eligible attempts; comparison requires eligible rows")
    else:
        base_all = _group_by_instance(deduped_baseline)
        cur_all = _group_by_instance(deduped_current)
        base_elig_ids = {_instance_key(r) for r in eligible_b}
        cur_elig_ids = {_instance_key(r) for r in eligible_c}
        paired = base_elig_ids & cur_elig_ids
        if not paired:
            reasons.append("zero shared eligible instances between baseline and current")
        else:
            base_counts = Counter(
                _instance_key(r) for r in eligible_b if _instance_key(r) in paired
            )
            cur_counts = Counter(_instance_key(r) for r in eligible_c if _instance_key(r) in paired)
            all_counts = list(base_counts.values()) + list(cur_counts.values())
            if len(set(all_counts)) > 1 or any(
                base_counts[iid] != cur_counts[iid] for iid in paired
            ):
                caveats.append("unequal_repeat_allocation")
        shared_ids = set(base_all) & set(cur_all)
        asymmetric = [iid for iid in shared_ids if (iid in base_elig_ids) != (iid in cur_elig_ids)]
        if asymmetric:
            reasons.append(
                "shared instances must be eligible on both sides "
                f"(asymmetric: {','.join(sorted(asymmetric))})",
            )

    failed_b = sum(1 for r in deduped_baseline if not r.primary_pass)
    failed_c = sum(1 for r in deduped_current if not r.primary_pass)
    if failed_b or failed_c:
        caveats.append(
            f"failed attempts reported not dropped (baseline={failed_b}, current={failed_c})",
        )
    invalid_b = count_ineligible_pass_at_k(deduped_baseline)
    invalid_c = count_ineligible_pass_at_k(deduped_current)
    if invalid_b or invalid_c:
        caveats.append(
            f"pass@k invalid rows excluded from CIs (baseline={invalid_b}, current={invalid_c})",
        )

    contamination = any(
        r.contamination_label in ("public_possible", "known_contaminated", "legacy")
        or r.interpretation_label == "contaminated_or_legacy"
        for r in combined
    )
    if contamination:
        caveats.append("contaminated_or_legacy")
    caveats.extend(wall_caveats)

    valid = len(reasons) == 0
    if contamination and valid:
        label = "contaminated_or_legacy"
    elif valid:
        label = "product_comparison"
    else:
        label = "diagnostic_only"

    return ProductComparisonValidityVerdict(
        valid=valid,
        interpretation_label=label,
        reasons=tuple(reasons),
        caveats=tuple(caveats),
        benchmark_id=(
            next(iter(benchmarks)) if len(benchmarks) == 1 and None not in benchmarks else None
        ),
        slice_id=next(iter(slices)) if len(slices) == 1 and None not in slices else None,
        varied_axes=varied_axes,
    )


def _summarize_side(
    all_rows: list[EvidenceRecord],
    shared_eligible_ids: list[str],
    *,
    pricing_sheet: PricingSheet | None,
) -> ProductSideSummary:
    shared_set = set(shared_eligible_ids)
    eligible_shared = [
        r for r in all_rows if eligible_for_pass_at_k(r) and _instance_key(r) in shared_set
    ]
    n = len(eligible_shared)
    k = sum(1 for r in eligible_shared if r.primary_pass)
    by_task: dict[str, list[EvidenceRecord]] = {}
    for row in eligible_shared:
        by_task.setdefault(_instance_key(row), []).append(row)
    task_count = len(by_task)
    if task_count == 0:
        pass_rate, ci_low, ci_high = 0.0, 0.0, 0.0
    else:
        task_successes = sum(
            sum(1 for row in task_rows if row.primary_pass) / len(task_rows)
            for task_rows in by_task.values()
        )
        task_successes = min(float(task_count), max(0.0, task_successes))
        p, lo, hi = wilson_rate(task_successes, task_count)
        pass_rate, ci_low, ci_high = float(p), float(lo), float(hi)

    conflicts = sum(
        1 for r in all_rows if extract_record_diagnostics(r).dual_outcome_conflict is not None
    )
    total_cost_usd, cost_metered_count, cost_unmetered_count = summarize_measured_cost_usd(
        all_rows,
    )
    return ProductSideSummary(
        runtime_id=_single_axis(all_rows, "runtime_id"),
        agent_id=_single_axis(all_rows, "agent_id"),
        model_id=_single_axis(all_rows, "model_id"),
        provider_id=_single_axis(all_rows, "provider_id"),
        pass_rate=pass_rate,
        ci_low=ci_low,
        ci_high=ci_high,
        pass_count=k,
        attempt_count=n,
        task_count=task_count,
        pass_hat_k=aggregate_pass_hat_k(eligible_shared),
        failed_attempts=sum(1 for r in eligible_shared if not r.primary_pass),
        invalid_excluded=count_ineligible_pass_at_k(all_rows),
        dual_outcome_conflicts=conflicts,
        phase_timings_sec=aggregate_phase_timings(all_rows),
        total_latency_sec=round(sum(r.latency_sec for r in all_rows), 3),
        total_cost_usd=total_cost_usd,
        cost_estimate=estimate_records_cost(all_rows, pricing_sheet),
        cost_metered_count=cost_metered_count,
        cost_unmetered_count=cost_unmetered_count,
    )


def _instance_summary_fields(
    rows: list[EvidenceRecord],
) -> tuple[
    bool,
    float,
    int,
    float | None,
    str | None,
    str | None,
    bool,
    dict[str, float],
    float | None,
    float,
    int,
    int,
]:
    eligible = [r for r in rows if eligible_for_pass_at_k(r)]
    n = len(eligible)
    passes = sum(1 for r in eligible if r.primary_pass)
    pass_rate = passes / n if n else 0.0
    all_pass = bool(eligible) and passes == n
    diag_rows = [extract_record_diagnostics(r) for r in rows]
    reward = next(
        (d.verifier_reward for d in reversed(diag_rows) if d.verifier_reward is not None),
        None,
    )
    exc_type = next(
        (
            d.runtime_exception_type
            for d in reversed(diag_rows)
            if d.runtime_exception_type is not None
        ),
        None,
    )
    fail_cls = next((r.failure_class for r in reversed(rows) if r.failure_class is not None), None)
    conflict = any(d.dual_outcome_conflict is not None for d in diag_rows)
    timings = aggregate_phase_timings(rows)
    total_cost, cost_metered, cost_unmetered = summarize_measured_cost_usd(rows)
    total_lat = round(sum(r.latency_sec for r in rows), 3)
    return (
        all_pass,
        pass_rate,
        n,
        reward,
        fail_cls,
        exc_type,
        conflict,
        timings,
        total_cost,
        total_lat,
        cost_metered,
        cost_unmetered,
    )


def compare_product_evidence(
    baseline: list[EvidenceRecord],
    current: list[EvidenceRecord],
    *,
    pricing_sheet: PricingSheet | None = None,
    planned_item_ids: Sequence[str] | None = None,
) -> ProductComparisonReport:
    """Compare two product configurations with reliability, phase timing, and cost visibility."""
    base_pop, _ = _prepare_side_rows(baseline, "baseline")
    cur_pop, _ = _prepare_side_rows(current, "current")
    validity = assess_product_comparison_validity(
        baseline,
        current,
        prepared_baseline=base_pop,
        prepared_current=cur_pop,
    )
    if validity.benchmark_id is None or validity.slice_id is None:
        msg = (
            "cannot compare: " + "; ".join(validity.reasons) if validity.reasons else "missing axes"
        )
        raise ComparisonError(msg)

    adapter_ids = {r.adapter_id for r in baseline if r.adapter_id}
    if len(adapter_ids) != 1:
        raise ComparisonError("adapter_id must be present and constant on baseline")
    adapter_id = next(iter(adapter_ids))

    sheet = pricing_sheet if pricing_sheet is not None else load_default_pricing()
    deduped_baseline = list(base_pop.records)
    deduped_current = list(cur_pop.records)
    base_all = _group_by_instance(deduped_baseline)
    cur_all = _group_by_instance(deduped_current)
    base_elig_ids = {_instance_key(r) for r in deduped_baseline if eligible_for_pass_at_k(r)}
    cur_elig_ids = {_instance_key(r) for r in deduped_current if eligible_for_pass_at_k(r)}
    paired = sorted(base_elig_ids & cur_elig_ids)
    shared_all = sorted(set(base_all) & set(cur_all))
    missing_in_current = sorted(set(base_all) - set(cur_all))
    missing_in_baseline = sorted(set(cur_all) - set(base_all))

    instance_deltas: list[ProductInstanceDelta] = []
    for iid in shared_all:
        b_fields = _instance_summary_fields(base_all[iid])
        c_fields = _instance_summary_fields(cur_all[iid])
        instance_deltas.append(
            ProductInstanceDelta(
                instance_id=iid,
                baseline_pass=b_fields[0],
                current_pass=c_fields[0],
                baseline_pass_rate=b_fields[1],
                current_pass_rate=c_fields[1],
                baseline_attempts=b_fields[2],
                current_attempts=c_fields[2],
                baseline_verifier_reward=b_fields[3],
                current_verifier_reward=c_fields[3],
                baseline_failure_class=b_fields[4],
                current_failure_class=c_fields[4],
                baseline_runtime_exception_type=b_fields[5],
                current_runtime_exception_type=c_fields[5],
                baseline_dual_outcome_conflict=b_fields[6],
                current_dual_outcome_conflict=c_fields[6],
                baseline_phase_timings_sec=b_fields[7],
                current_phase_timings_sec=c_fields[7],
                baseline_cost_usd=b_fields[8],
                current_cost_usd=c_fields[8],
                baseline_latency_sec=b_fields[9],
                current_latency_sec=c_fields[9],
                baseline_cost_metered_count=b_fields[10],
                baseline_cost_unmetered_count=b_fields[11],
                current_cost_metered_count=c_fields[10],
                current_cost_unmetered_count=c_fields[11],
            ),
        )

    base_side = _summarize_side(deduped_baseline, paired, pricing_sheet=sheet)
    cur_side = _summarize_side(deduped_current, paired, pricing_sheet=sheet)
    delta = cur_side.pass_rate - base_side.pass_rate
    paired_set = set(paired)
    paired_task_deltas = [
        row.current_pass_rate - row.baseline_pass_rate
        for row in instance_deltas
        if row.instance_id in paired_set
    ]
    delta_lo, delta_hi = paired_diff_ci(paired_task_deltas)

    has_repeats = (
        any(row.baseline_attempts > 1 or row.current_attempts > 1 for row in instance_deltas)
        or any(sum(1 for r in rows if eligible_for_pass_at_k(r)) > 1 for rows in base_all.values())
        or any(sum(1 for r in rows if eligible_for_pass_at_k(r)) > 1 for rows in cur_all.values())
    )
    coverage, paired_outcomes = build_paired_item_accounting(
        deduped_baseline,
        deduped_current,
        planned_item_ids=planned_item_ids,
        repeated_attempts=has_repeats,
        key_fn=_instance_key,
        deduplicate=False,
    )

    return ProductComparisonReport(
        benchmark_id=validity.benchmark_id,
        slice_id=validity.slice_id,
        adapter_id=adapter_id,
        interpretation_label=validity.interpretation_label,
        validity=validity,
        caveats=validity.caveats,
        varied_axes=validity.varied_axes,
        instance_count=len(paired),
        baseline=base_side,
        current=cur_side,
        pass_rate_delta=delta,
        pass_rate_delta_ci_low=float(delta_lo),
        pass_rate_delta_ci_high=float(delta_hi),
        instance_deltas=tuple(instance_deltas),
        missing_in_current=tuple(missing_in_current),
        missing_in_baseline=tuple(missing_in_baseline),
        generated_at=datetime.now(tz=UTC),
        coverage=coverage,
        paired_outcomes=paired_outcomes,
    )


def _fmt_stack(side: ProductSideSummary) -> str:
    actor = side.runtime_id or side.agent_id or "model-only"
    return f"model=`{side.model_id}`, runtime=`{actor}`, provider=`{side.provider_id}`"


def _fmt_cost(side: ProductSideSummary) -> str:
    ce = side.cost_estimate
    total_rows = side.cost_metered_count + side.cost_unmetered_count
    if ce.estimated_usd is None:
        if side.total_cost_usd is None or side.total_cost_usd == 0.0:
            return "unavailable"
        if side.cost_unmetered_count > 0:
            return (
                f"${side.total_cost_usd:.4f} "
                f"(partial: {side.cost_metered_count}/{total_rows} metered)"
            )
        return f"${side.total_cost_usd:.4f} (unavailable)"
    ver = f", {ce.pricing_version}" if ce.pricing_version else ""
    coverage = (
        f", {ce.priced_records}/{ce.priced_records + ce.unpriced_records} priced"
        if ce.unpriced_records > 0
        else ""
    )
    return f"${ce.estimated_usd:.4f} ({ce.basis}{ver}{coverage})"


def _fmt_timings(timings: dict[str, float]) -> str:
    if not timings:
        return "n/a"
    return ", ".join(f"{k}={v:.1f}s" for k, v in timings.items())


def _md_cell(text: str) -> str:
    return (
        text.replace("\r", " ")
        .replace("\n", " ")
        .replace("|", "\\|")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _fmt_instance_side(
    passed: bool,
    pass_rate: float,
    attempts: int,
    reward: float | None,
    conflict: bool,
) -> str:
    base = "ineligible (0)" if attempts == 0 else f"{passed} ({pass_rate:.2f})"
    if conflict and reward is not None:
        base += f" [reward={reward:.2f} conflict]"
    return base


def render_product_comparison_markdown(report: ProductComparisonReport) -> str:
    v = report.validity
    varied = ", ".join(report.varied_axes) if report.varied_axes else "none"
    lines = [
        "# Product comparison",
        "",
        f"- Interpretation: **{report.interpretation_label}**",
        f"- Comparison valid (§13.3): {'yes' if v.valid else 'no'}",
        f"- Benchmark: `{report.benchmark_id}` · Slice: `{report.slice_id}`",
        f"- Adapter: `{report.adapter_id}` · Varied axes: `{varied}`",
        f"- Baseline stack: {_fmt_stack(report.baseline)}",
        f"- Current stack: {_fmt_stack(report.current)}",
        "",
    ]
    if v.reasons:
        lines.extend(["## Validity blockers", ""] + [f"- {r}" for r in v.reasons] + [""])
    if report.caveats:
        lines.extend(["## Caveats", ""] + [f"- {c}" for c in report.caveats] + [""])

    lines.extend(
        [
            "## Product stack summary",
            "",
            "| Side | Pass rate | 95% CI | Passes | Attempts | Excluded | Conflicts | "
            "Latency (s) | Cost / Estimate |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ],
    )
    for label, side in (("baseline", report.baseline), ("current", report.current)):
        lines.append(
            f"| {label} | {side.pass_rate:.3f} | "
            f"[{side.ci_low:.3f}, {side.ci_high:.3f}] | "
            f"{side.pass_count} | {side.attempt_count} | {side.invalid_excluded} | "
            f"{side.dual_outcome_conflicts} | {side.total_latency_sec:.2f} | {_fmt_cost(side)} |",
        )
    lines.extend(
        [
            "",
            f"- Pass rate delta: {report.pass_rate_delta:+.3f} "
            f"(paired 95% CI [{report.pass_rate_delta_ci_low:+.3f}, "
            f"{report.pass_rate_delta_ci_high:+.3f}])",
            f"- Baseline phase timings: {_fmt_timings(report.baseline.phase_timings_sec)}",
            f"- Current phase timings: {_fmt_timings(report.current.phase_timings_sec)}",
            *render_paired_accounting_markdown(report.coverage, report.paired_outcomes),
            "",
        ],
    )

    all_ks = sorted(set(report.baseline.pass_hat_k) | set(report.current.pass_hat_k))
    if any(k >= 2 for k in all_ks):
        lines.extend(
            [
                "## Reliability (pass^k)",
                "",
                "| k | Baseline pass^k (tasks) | Current pass^k (tasks) |",
                "| ---: | --- | --- |",
            ],
        )
        for k in all_ks:
            b_val = report.baseline.pass_hat_k.get(k)
            c_val = report.current.pass_hat_k.get(k)
            b_txt = f"{b_val[0]:.3f} ({b_val[1]})" if b_val is not None else "n/a"
            c_txt = f"{c_val[0]:.3f} ({c_val[1]})" if c_val is not None else "n/a"
            lines.append(f"| {k} | {b_txt} | {c_txt} |")
        lines.append("")

    if report.missing_in_current or report.missing_in_baseline:
        lines.append("## Instance coverage")
        lines.append("")
        if report.missing_in_current:
            lines.extend(
                ["Missing in current:", "", *[f"- {i}" for i in report.missing_in_current], ""],
            )
        if report.missing_in_baseline:
            lines.extend(
                ["Missing in baseline:", "", *[f"- {i}" for i in report.missing_in_baseline], ""],
            )

    lines.extend(
        [
            "## Instance deltas",
            "",
            "| Instance | Baseline | Current | Failure / Exception | "
            "Baseline phases | Current phases | Δ latency |",
            "| --- | --- | --- | --- | --- | --- | ---: |",
        ],
    )
    for row in report.instance_deltas:
        b_txt = _fmt_instance_side(
            row.baseline_pass,
            row.baseline_pass_rate,
            row.baseline_attempts,
            row.baseline_verifier_reward,
            row.baseline_dual_outcome_conflict,
        )
        c_txt = _fmt_instance_side(
            row.current_pass,
            row.current_pass_rate,
            row.current_attempts,
            row.current_verifier_reward,
            row.current_dual_outcome_conflict,
        )
        b_issue = _md_cell(
            row.baseline_runtime_exception_type or row.baseline_failure_class or "ok"
        )
        c_issue = _md_cell(row.current_runtime_exception_type or row.current_failure_class or "ok")
        d_lat = row.current_latency_sec - row.baseline_latency_sec
        lines.append(
            f"| {_md_cell(row.instance_id)} | {b_txt} | {c_txt} | {b_issue} -> {c_issue} | "
            f"{_fmt_timings(row.baseline_phase_timings_sec)} | "
            f"{_fmt_timings(row.current_phase_timings_sec)} | {d_lat:+.2f}s |",
        )
    lines.append("")
    if report.instance_count < 30:
        lines.extend(
            [
                "> Small-N smoke slices are directional only; "
                "do not claim statistical superiority.",
                "",
            ],
        )
    return "\n".join(lines)


def render_product_comparison_json(report: ProductComparisonReport) -> str:
    return json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n"


__all__ = [
    "ProductComparisonReport",
    "ProductComparisonValidityVerdict",
    "ProductInstanceDelta",
    "ProductSideSummary",
    "assess_product_comparison_validity",
    "compare_product_evidence",
    "render_product_comparison_json",
    "render_product_comparison_markdown",
]
