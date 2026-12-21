"""Cross-run comparison for vNext EvidenceRecord JSONL."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from bencheval.evidence import (
    EvidenceRecord,
    eligible_for_pass_at_k,
    extract_record_measured_cost_usd,
)
from bencheval.exceptions import ComparisonError
from bencheval.provenance_gates import (
    configured_wall_budget_validity_reasons,
    is_captured_axis,
    is_captured_harness_version,
    is_provisional_benchmark_version,
    is_uncaptured_harness_version,
)
from bencheval.score_summary import (
    PairedCoverageSummary,
    PairedOutcomeBreakdown,
    build_paired_item_accounting,
    render_paired_accounting_markdown,
    require_per_instance_comparison_unit,
)

EvidenceKey = tuple[str, str, str]

_MODERN_PROVENANCE_ATTRS: tuple[str, ...] = (
    "benchmark_id",
    "benchmark_version",
    "slice_id",
    "adapter_id",
    "harness_kind",
    "harness_version",
    "provider_id",
    "provider_config_hash",
    "judge_model_id",
    "runtime_id",
    "runtime_version",
    "runtime_config_hash",
    "agent_id",
    "interpretation_label",
)
_VARIANT_PROVENANCE_META_KEYS: tuple[str, ...] = (
    "variant_kind",
    "variant_seed",
    "gpqa_variant",
    "parser_version",
    "protocol_id",
)
_MODEL_BINDING_META_KEYS: tuple[str, ...] = (
    "model_binding_sha256",
    "api_model",
)


def _has_modern_provenance(record: EvidenceRecord) -> bool:
    if any(getattr(record, attr) is not None for attr in _MODERN_PROVENANCE_ATTRS):
        return True
    meta = record.adapter_metadata
    return any(key in meta for key in _VARIANT_PROVENANCE_META_KEYS)


def _modern_provenance_validity_reasons(
    baseline: list[EvidenceRecord],
    current: list[EvidenceRecord],
) -> list[str]:
    all_rows = [*baseline, *current]
    if not any(_has_modern_provenance(row) for row in all_rows):
        return []

    reasons: list[str] = []
    if not all(_has_modern_provenance(row) for row in all_rows):
        reasons.append("mixed legacy and modern provenance across baseline and current")

    for required_axis in ("benchmark_id", "slice_id", "adapter_id", "provider_id"):
        vals = {getattr(row, required_axis) for row in all_rows}
        if any(not is_captured_axis(v) for v in vals):
            reasons.append(f"{required_axis} must be present and captured across all rows")
        elif len(vals) != 1:
            reasons.append(f"{required_axis} differs across baseline and current: {sorted(vals)}")

    bench_versions = {row.benchmark_version for row in all_rows}
    if any(not is_captured_axis(v) for v in bench_versions):
        reasons.append("benchmark_version must be present and captured across all rows")
    elif any(is_provisional_benchmark_version(v) for v in bench_versions):
        reasons.append("provisional benchmark_version cannot qualify comparison")
    elif len(bench_versions) != 1:
        reasons.append(
            "benchmark_version differs across baseline and current: "
            f"{sorted(v for v in bench_versions if v is not None)}"
        )

    harness_versions = {row.harness_version for row in all_rows}
    if any(is_uncaptured_harness_version(v) for v in harness_versions):
        reasons.append("uncaptured harness_version fallback cannot qualify comparison")
    elif any(not is_captured_harness_version(v) for v in harness_versions):
        reasons.append("harness_version must be present and captured across all rows")
    elif len(harness_versions) != 1:
        reasons.append(
            "harness_version differs across baseline and current: "
            f"{sorted(v for v in harness_versions if v is not None)}"
        )

    for optional_axis in (
        "harness_kind",
        "provider_config_hash",
        "judge_model_id",
        "runtime_id",
        "runtime_version",
        "runtime_config_hash",
        "agent_id",
        "model_id",
    ):
        vals = {getattr(row, optional_axis) for row in all_rows}
        if vals != {None} and len(vals) != 1:
            reasons.append(
                f"{optional_axis} differs across baseline and current: "
                f"{sorted(str(v) for v in vals)}"
            )

    for meta_key in _VARIANT_PROVENANCE_META_KEYS:
        if any(meta_key in row.adapter_metadata for row in all_rows):
            mvals = {row.adapter_metadata.get(meta_key) for row in all_rows}
            if len(mvals) != 1:
                reasons.append(
                    f"variant provenance {meta_key!r} differs across baseline and current: "
                    f"{sorted(str(v) for v in mvals)}"
                )

    for meta_key in _MODEL_BINDING_META_KEYS:
        if any(meta_key in row.adapter_metadata for row in all_rows):
            mvals = {
                raw.strip() if isinstance(raw, str) and is_captured_axis(raw) else None
                for row in all_rows
                for raw in (row.adapter_metadata.get(meta_key),)
            }
            if None in mvals:
                reasons.append(
                    f"effective model provenance {meta_key!r} must be captured across all rows",
                )
            elif len(mvals) != 1:
                reasons.append(
                    f"effective model provenance {meta_key!r} differs across baseline and current: "
                    f"{sorted(str(v) for v in mvals)}",
                )

    wall_reasons, _ = configured_wall_budget_validity_reasons(baseline, current)
    reasons.extend(wall_reasons)

    interp_labels = {row.interpretation_label for row in all_rows}
    if any(lbl in ("diagnostic", "contaminated_or_legacy") for lbl in interp_labels):
        reasons.append(
            "diagnostic or contaminated evidence cannot produce a valid default comparison; "
            "use the dedicated variant or study path"
        )
    elif None in interp_labels or len(interp_labels) != 1:
        reasons.append(
            "interpretation_label must match across baseline and current: "
            f"{sorted(str(lbl) for lbl in interp_labels)}"
        )
    return reasons


def _record_key(record: EvidenceRecord) -> EvidenceKey:
    return (record.task_id, record.model_id, record.backend)


def _evidence_key_label(key: EvidenceKey) -> str:
    task_id, model_id, backend = key
    return f"{task_id}|{model_id}|{backend}"


def _index_records(records: list[EvidenceRecord]) -> dict[EvidenceKey, EvidenceRecord]:
    indexed: dict[EvidenceKey, EvidenceRecord] = {}
    for record in records:
        key = _record_key(record)
        if key in indexed:
            raise ComparisonError(
                f"duplicate evidence key {key!r}; keep one row per task/model/backend per file",
            )
        indexed[key] = record
    return indexed


def _pass_rate(records: list[EvidenceRecord]) -> float:
    if not records:
        return 0.0
    passed = sum(1 for record in records if record.primary_pass)
    return passed / len(records)


@dataclass(frozen=True, slots=True)
class TaskEvidenceDelta:
    task_id: str
    model_id: str
    backend: str
    status: str
    baseline_primary_pass: bool | None
    current_primary_pass: bool | None
    baseline_partial_score: float | None
    current_partial_score: float | None
    delta_partial_score: float | None
    baseline_cost_usd: float | None
    current_cost_usd: float | None
    delta_cost_usd: float | None
    baseline_latency_sec: float | None
    current_latency_sec: float | None
    delta_latency_sec: float | None


@dataclass(frozen=True, slots=True)
class BackendPassRate:
    backend: str
    baseline_pass_rate: float
    current_pass_rate: float
    pass_rate_delta: float
    baseline_count: int
    current_count: int


@dataclass(frozen=True, slots=True)
class EvidenceComparisonReport:
    baseline_count: int
    current_count: int
    baseline_pass_rate: float
    current_pass_rate: float
    pass_rate_delta: float
    missing_in_current: tuple[str, ...]
    new_in_current: tuple[str, ...]
    task_deltas: tuple[TaskEvidenceDelta, ...]
    backend_pass_rates: tuple[BackendPassRate, ...]
    generated_at: datetime
    comparison_valid: bool
    interpretation_label: str
    validity_reasons: tuple[str, ...]
    coverage: PairedCoverageSummary | None = None
    paired_outcomes: PairedOutcomeBreakdown | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "baseline_count": self.baseline_count,
            "current_count": self.current_count,
            "baseline_pass_rate": self.baseline_pass_rate,
            "current_pass_rate": self.current_pass_rate,
            "pass_rate_delta": self.pass_rate_delta,
            "comparison_valid": self.comparison_valid,
            "interpretation_label": self.interpretation_label,
            "validity_reasons": list(self.validity_reasons),
            "missing_in_current": list(self.missing_in_current),
            "new_in_current": list(self.new_in_current),
            "backend_pass_rates": [
                {
                    "backend": row.backend,
                    "baseline_pass_rate": row.baseline_pass_rate,
                    "current_pass_rate": row.current_pass_rate,
                    "pass_rate_delta": row.pass_rate_delta,
                    "baseline_count": row.baseline_count,
                    "current_count": row.current_count,
                }
                for row in self.backend_pass_rates
            ],
            "task_deltas": [
                {
                    "task_id": row.task_id,
                    "model_id": row.model_id,
                    "backend": row.backend,
                    "status": row.status,
                    "baseline_primary_pass": row.baseline_primary_pass,
                    "current_primary_pass": row.current_primary_pass,
                    "baseline_partial_score": row.baseline_partial_score,
                    "current_partial_score": row.current_partial_score,
                    "delta_partial_score": row.delta_partial_score,
                    "baseline_cost_usd": row.baseline_cost_usd,
                    "current_cost_usd": row.current_cost_usd,
                    "delta_cost_usd": row.delta_cost_usd,
                    "baseline_latency_sec": row.baseline_latency_sec,
                    "current_latency_sec": row.current_latency_sec,
                    "delta_latency_sec": row.delta_latency_sec,
                }
                for row in self.task_deltas
            ],
            "generated_at": self.generated_at.isoformat(),
        }
        if self.coverage is not None:
            payload["coverage"] = self.coverage.to_dict()
        if self.paired_outcomes is not None:
            payload["paired_outcomes"] = self.paired_outcomes.to_dict()
        return payload


def compare_evidence_runs(
    baseline: list[EvidenceRecord],
    current: list[EvidenceRecord],
    *,
    mode: str = "auto",
    planned_item_ids: Sequence[str] | None = None,
) -> EvidenceComparisonReport:
    if mode not in ("auto", "legacy", "runtime", "model"):
        raise ComparisonError(f"unknown compare mode: {mode!r}")
    if baseline and current:
        require_per_instance_comparison_unit(baseline, current)
    from bencheval.model_compare import is_model_comparison_evidence
    from bencheval.runtime_compare import (
        is_dual_axis_comparison_drift,
        is_runtime_comparison_evidence,
    )

    if mode == "auto" and is_dual_axis_comparison_drift(baseline, current):
        raise ComparisonError(
            "dual-axis drift: hold either model_id or runtime_id constant for comparison",
        )
    if mode == "runtime" or (mode == "auto" and is_runtime_comparison_evidence(baseline, current)):
        raise ComparisonError(
            "use compare_runtime_evidence() for v0.3 runtime comparison; "
            "CLI selects runtime mode automatically",
        )
    if mode == "model" or (mode == "auto" and is_model_comparison_evidence(baseline, current)):
        raise ComparisonError(
            "use compare_model_evidence() for v0.3 model comparison; "
            "CLI selects model mode automatically",
        )

    if not baseline:
        raise ComparisonError("baseline evidence must be non-empty")
    if not current:
        raise ComparisonError("current evidence must be non-empty")
    require_per_instance_comparison_unit(baseline, current)

    base_index = _index_records(baseline)
    cur_index = _index_records(current)
    base_keys = set(base_index)
    cur_keys = set(cur_index)
    shared = sorted(base_keys & cur_keys)
    missing = sorted(_evidence_key_label(key) for key in base_keys - cur_keys)
    new = sorted(_evidence_key_label(key) for key in cur_keys - base_keys)

    task_deltas: list[TaskEvidenceDelta] = []
    for task_id, model_id, backend in shared:
        base_row = base_index[(task_id, model_id, backend)]
        cur_row = cur_index[(task_id, model_id, backend)]
        base_cost = extract_record_measured_cost_usd(base_row)
        cur_cost = extract_record_measured_cost_usd(cur_row)
        delta_cost = (
            cur_cost - base_cost if base_cost is not None and cur_cost is not None else None
        )
        task_deltas.append(
            TaskEvidenceDelta(
                task_id=task_id,
                model_id=model_id,
                backend=backend,
                status="matched",
                baseline_primary_pass=base_row.primary_pass,
                current_primary_pass=cur_row.primary_pass,
                baseline_partial_score=base_row.partial_score,
                current_partial_score=cur_row.partial_score,
                delta_partial_score=cur_row.partial_score - base_row.partial_score,
                baseline_cost_usd=base_cost,
                current_cost_usd=cur_cost,
                delta_cost_usd=delta_cost,
                baseline_latency_sec=base_row.latency_sec,
                current_latency_sec=cur_row.latency_sec,
                delta_latency_sec=cur_row.latency_sec - base_row.latency_sec,
            ),
        )

    for task_id, model_id, backend in sorted(base_keys - cur_keys):
        base_row = base_index[(task_id, model_id, backend)]
        task_deltas.append(
            TaskEvidenceDelta(
                task_id=task_id,
                model_id=model_id,
                backend=backend,
                status="baseline_only",
                baseline_primary_pass=base_row.primary_pass,
                current_primary_pass=None,
                baseline_partial_score=base_row.partial_score,
                current_partial_score=None,
                delta_partial_score=None,
                baseline_cost_usd=extract_record_measured_cost_usd(base_row),
                current_cost_usd=None,
                delta_cost_usd=None,
                baseline_latency_sec=base_row.latency_sec,
                current_latency_sec=None,
                delta_latency_sec=None,
            ),
        )

    for task_id, model_id, backend in sorted(cur_keys - base_keys):
        cur_row = cur_index[(task_id, model_id, backend)]
        task_deltas.append(
            TaskEvidenceDelta(
                task_id=task_id,
                model_id=model_id,
                backend=backend,
                status="current_only",
                baseline_primary_pass=None,
                current_primary_pass=cur_row.primary_pass,
                baseline_partial_score=None,
                current_partial_score=cur_row.partial_score,
                delta_partial_score=None,
                baseline_cost_usd=None,
                current_cost_usd=extract_record_measured_cost_usd(cur_row),
                delta_cost_usd=None,
                baseline_latency_sec=None,
                current_latency_sec=cur_row.latency_sec,
                delta_latency_sec=None,
            ),
        )

    shared_eligible = [
        key
        for key in shared
        if eligible_for_pass_at_k(base_index[key]) and eligible_for_pass_at_k(cur_index[key])
    ]
    asymmetric = [
        key
        for key in shared
        if eligible_for_pass_at_k(base_index[key]) != eligible_for_pass_at_k(cur_index[key])
    ]
    validity_reasons: list[str] = _modern_provenance_validity_reasons(baseline, current)
    if asymmetric:
        validity_reasons.append("asymmetric eligibility on shared tasks")
    if not shared_eligible:
        validity_reasons.append("empty shared eligible intersection")
    comparison_valid = not validity_reasons
    interpretation_label = "contaminated_or_legacy"

    eligible_baseline = [base_index[key] for key in shared_eligible]
    eligible_current = [cur_index[key] for key in shared_eligible]
    backends = sorted({row.backend for row in eligible_baseline + eligible_current})
    backend_rows: list[BackendPassRate] = []
    for backend in backends:
        base_subset = [row for row in eligible_baseline if row.backend == backend]
        cur_subset = [row for row in eligible_current if row.backend == backend]
        base_rate = _pass_rate(base_subset)
        cur_rate = _pass_rate(cur_subset)
        backend_rows.append(
            BackendPassRate(
                backend=backend,
                baseline_pass_rate=base_rate,
                current_pass_rate=cur_rate,
                pass_rate_delta=cur_rate - base_rate,
                baseline_count=len(base_subset),
                current_count=len(cur_subset),
            ),
        )

    base_rate = _pass_rate(eligible_baseline)
    cur_rate = _pass_rate(eligible_current)
    coverage, paired_outcomes = build_paired_item_accounting(
        list(base_index.values()),
        list(cur_index.values()),
        planned_item_ids=planned_item_ids,
        key_fn=_record_key,
        deduplicate=False,
    )
    return EvidenceComparisonReport(
        baseline_count=len(baseline),
        current_count=len(current),
        baseline_pass_rate=base_rate,
        current_pass_rate=cur_rate,
        pass_rate_delta=cur_rate - base_rate,
        missing_in_current=tuple(missing),
        new_in_current=tuple(new),
        task_deltas=tuple(task_deltas),
        backend_pass_rates=tuple(backend_rows),
        generated_at=datetime.now(tz=UTC),
        comparison_valid=comparison_valid,
        interpretation_label=interpretation_label,
        validity_reasons=tuple(validity_reasons),
        coverage=coverage,
        paired_outcomes=paired_outcomes,
    )


def render_comparison_markdown(report: EvidenceComparisonReport) -> str:
    lines = [
        "# Evidence comparison",
        "",
        f"- Baseline rows: {report.baseline_count}",
        f"- Current rows: {report.current_count}",
        f"- Baseline pass rate: {report.baseline_pass_rate:.3f}",
        f"- Current pass rate: {report.current_pass_rate:.3f}",
        f"- Pass rate delta: {report.pass_rate_delta:+.3f}",
        f"- Comparison valid: {str(report.comparison_valid).lower()}",
        f"- Interpretation: {report.interpretation_label}",
        "",
    ]
    if report.validity_reasons:
        lines.extend(
            ["## Validity reasons", ""]
            + [f"- {reason}" for reason in report.validity_reasons]
            + [""],
        )
    if report.coverage is not None or report.paired_outcomes is not None:
        lines.extend(render_paired_accounting_markdown(report.coverage, report.paired_outcomes))
        lines.append("")
    if report.missing_in_current:
        lines.extend(
            ["## Missing in current", ""]
            + [f"- {task_id}" for task_id in report.missing_in_current]
            + [""],
        )
    if report.new_in_current:
        lines.extend(
            ["## New in current", ""]
            + [f"- {task_id}" for task_id in report.new_in_current]
            + [""],
        )
    lines.extend(
        [
            "## Backend pass rates",
            "",
            "| Backend | Baseline | Current | Delta | Baseline n | Current n |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ],
    )
    for row in report.backend_pass_rates:
        lines.append(
            f"| {row.backend} | {row.baseline_pass_rate:.3f} | {row.current_pass_rate:.3f} | "
            f"{row.pass_rate_delta:+.3f} | {row.baseline_count} | {row.current_count} |",
        )
    lines.extend(
        [
            "",
            "## Task deltas",
            "",
            "| Task | Model | Backend | Status | Baseline pass | Current pass | "
            "Δ partial | Δ cost | Δ latency |",
            "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |",
        ],
    )
    for row in report.task_deltas:
        base_pass = "" if row.baseline_primary_pass is None else str(row.baseline_primary_pass)
        cur_pass = "" if row.current_primary_pass is None else str(row.current_primary_pass)
        delta_partial = "" if row.delta_partial_score is None else f"{row.delta_partial_score:+.3f}"
        delta_cost = "" if row.delta_cost_usd is None else f"{row.delta_cost_usd:+.4f}"
        delta_latency = "" if row.delta_latency_sec is None else f"{row.delta_latency_sec:+.3f}"
        lines.append(
            f"| {row.task_id} | {row.model_id} | {row.backend} | {row.status} | "
            f"{base_pass} | {cur_pass} | {delta_partial} | {delta_cost} | {delta_latency} |",
        )
    lines.append("")
    return "\n".join(lines)


def render_comparison_json(report: EvidenceComparisonReport) -> str:
    return json.dumps(report.to_dict(), indent=2) + "\n"
