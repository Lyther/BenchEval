"""Deterministic Markdown report generator for evidence records."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from decimal import Decimal

from bencheval.evidence import (
    EvidenceRecord,
    aggregate_phase_timings,
    eligible_for_pass_at_k,
    extract_record_diagnostics,
    extract_record_measured_cost_usd,
    extract_record_token_usage,
)
from bencheval.exceptions import ComparisonError, EvidenceValidationError
from bencheval.pricing import (
    PricingSheet,
    estimate_records_cost,
    has_incomplete_aggregate_token_usage,
    has_unmetered_judge_usage,
    load_default_pricing,
)
from bencheval.redaction import env_secret_values, redact_string
from bencheval.runtime_compare import (
    compare_runtime_evidence,
    is_runtime_comparison_evidence,
    render_runtime_comparison_markdown,
)
from bencheval.score_summary import (
    is_aggregate_evidence_record,
    is_bfcl_category_record,
    is_non_instance_aggregate_record,
    is_prelaunch_or_unlaunched_record,
    render_native_score_summary_markdown,
    render_protocol_and_disclosure_markdown,
    summarize_native_scores,
)
from bencheval.stats import aggregate_pass_hat_k, deduplicate_attempt_records


def _md_cell(text: str) -> str:
    return (
        text.replace("\r", " ")
        .replace("\n", " ")
        .replace("|", "\\|")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _fmt_optional(value: str | None) -> str:
    return f"`{value}`" if value is not None else "`n/a`"


def _aggregate_axis(
    records: list[EvidenceRecord],
    getter: Callable[[EvidenceRecord], str | None],
) -> str:
    """Singleton -> display value; mixed -> ``mixed`` plus sorted unique values."""
    values = {getter(r) for r in records}
    if len(values) == 1:
        return _fmt_optional(next(iter(values)))
    ordered = sorted(values, key=lambda v: (v is not None, v or ""))
    rendered = ", ".join(_fmt_optional(v) for v in ordered)
    return f"mixed ({rendered})"


def _control_plane_axes_section(records: list[EvidenceRecord]) -> list[str]:
    """Expose interpretation / axes / versions / integrity aggregated across rows."""
    if not records:
        return []
    lines = [
        "## Control-plane axes",
        "",
        f"- Interpretation: {_aggregate_axis(records, lambda r: r.interpretation_label)}",
        f"- Benchmark: {_aggregate_axis(records, lambda r: r.benchmark_id)}",
        f"- Benchmark version: {_aggregate_axis(records, lambda r: r.benchmark_version)}",
        f"- Slice: {_aggregate_axis(records, lambda r: r.slice_id)}",
        f"- Adapter: {_aggregate_axis(records, lambda r: r.adapter_id)}",
        f"- Harness: {_aggregate_axis(records, lambda r: r.harness_kind)}",
        f"- Harness version: {_aggregate_axis(records, lambda r: r.harness_version)}",
        f"- Runtime: {_aggregate_axis(records, lambda r: r.runtime_id)}",
        f"- Runtime version: {_aggregate_axis(records, lambda r: r.runtime_version)}",
        f"- Provider: {_aggregate_axis(records, lambda r: r.provider_id)}",
        f"- Provider config hash: {_aggregate_axis(records, lambda r: r.provider_config_hash)}",
        f"- Judge model: {_aggregate_axis(records, lambda r: r.judge_model_id)}",
        f"- Contamination: {_aggregate_axis(records, lambda r: r.contamination_label)}",
        f"- Reward-hack risk: {_aggregate_axis(records, lambda r: r.reward_hack_risk_label)}",
        f"- Verifier integrity: {_aggregate_axis(records, lambda r: r.verifier_integrity_label)}",
        f"- Access control source: {_aggregate_axis(records, lambda r: r.access_control_source)}",
        f"- Egress control: {_aggregate_axis(records, lambda r: r.egress_control)}",
        f"- Repository history: {_aggregate_axis(records, lambda r: r.repository_history)}",
        f"- Retrieval audit: {_aggregate_axis(records, lambda r: r.retrieval_audit)}",
        "",
    ]
    return lines


def _summary_extensions(
    records: list[EvidenceRecord],
    pricing_sheet: PricingSheet | None,
) -> list[str]:
    extra: list[str] = []
    extracted = [extract_record_token_usage(r) for r in records]
    has_tokens = any(bool(usage) for usage, _ in extracted)
    has_native_cost = any(nc is not None and nc > 0.0 for _, nc in extracted)
    if has_tokens or has_native_cost:
        sheet = pricing_sheet if pricing_sheet is not None else load_default_pricing()
        est = estimate_records_cost(records, sheet)
        any_partial_item_usage = any(
            has_incomplete_aggregate_token_usage(r, u)
            for r, (u, _) in zip(records, extracted, strict=True)
            if u
        )
        any_unmetered_judge = any(has_unmetered_judge_usage(r) for r in records)
        if has_tokens:
            token_parts = (
                f"{est.prompt_tokens:,} input, {est.visible_completion_tokens:,} output"
                if est.unattributed_tokens == 0
                else (
                    f"{est.prompt_tokens:,} input, "
                    f"{est.visible_completion_tokens:,} output, "
                    f"{est.unattributed_tokens:,} unattributed"
                )
            )
            token_qualifiers: list[str] = []
            if any_partial_item_usage:
                token_qualifiers.append("partial item usage coverage")
            if any_unmetered_judge:
                token_qualifiers.append("prediction-only, judge usage unmetered")
            qual_suffix = f"; {', '.join(token_qualifiers)}" if token_qualifiers else ""
            extra.append(f"- Tokens: {est.total_tokens:,} total ({token_parts}{qual_suffix})")
        if est.estimated_usd is not None:
            ver = f", pricing: `{est.pricing_version}`" if est.pricing_version else ""
            judge_note = (
                "; prediction-only, excludes unmetered judge phase"
                if any_unmetered_judge and est.basis == "partial_reference_estimate"
                else ""
            )
            extra.append(
                f"- Estimated cost (USD): {est.estimated_usd:.4f} "
                f"(basis: `{est.basis}`{ver}{judge_note})",
            )
        else:
            extra.append(f"- Estimated cost (USD): `unavailable` (basis: `{est.basis}`)")

    pass_hat = aggregate_pass_hat_k(records)
    multi_k = sorted(k for k in pass_hat if k >= 2)
    if multi_k:
        rendered = ", ".join(
            f"pass^{k}={pass_hat[k][0]:.2%} (tasks={pass_hat[k][1]})" for k in multi_k
        )
        extra.append(f"- Repeat reliability (pass^k): {rendered}")
    return extra


def _operational_diagnostics_section(records: list[EvidenceRecord]) -> list[str]:
    diagnostics = [extract_record_diagnostics(r) for r in records]
    has_diag = any(
        d.dual_outcome_conflict is not None
        or d.runtime_exception_type is not None
        or bool(d.phase_timings_sec)
        or (d.verifier_reward is not None and (d.verifier_reward == 1.0) != r.primary_pass)
        for r, d in zip(records, diagnostics, strict=True)
    )
    if not has_diag:
        return []

    conflict_count = sum(1 for d in diagnostics if d.dual_outcome_conflict is not None)
    phase_totals = aggregate_phase_timings(records)
    lines: list[str] = ["", "## Operational diagnostics", ""]
    if conflict_count:
        lines.append(
            f"- Dual-outcome conflicts (runtime error with verifier pass): {conflict_count}"
        )
    if phase_totals:
        rendered_phases = ", ".join(f"{phase}={sec:.2f}s" for phase, sec in phase_totals.items())
        lines.append(f"- Phase timings total (sec): {rendered_phases}")
    if conflict_count or phase_totals:
        lines.append("")

    lines.extend(
        [
            (
                "| Task | Primary pass | Verifier reward | Conflict | "
                "Runtime exception | Phase timings (s) |"
            ),
            "| --- | --- | ---: | --- | --- | --- |",
        ]
    )
    secrets = env_secret_values()
    for record, d in zip(records, diagnostics, strict=True):
        reward_str = f"{d.verifier_reward:.2f}" if d.verifier_reward is not None else "n/a"
        conflict_str = f"`{_md_cell(d.dual_outcome_conflict)}`" if d.dual_outcome_conflict else ""
        if d.runtime_exception_type:
            exc_str = f"`{_md_cell(d.runtime_exception_type)}`"
            if d.runtime_exception_at:
                exc_str += f" @ `{_md_cell(d.runtime_exception_at)}`"
            if d.runtime_exception_message:
                safe_msg = redact_string(d.runtime_exception_message, extra_secrets=secrets)
                exc_str += f": {_md_cell(safe_msg)}"
        else:
            exc_str = ""
        phases_str = (
            ", ".join(f"{phase}={sec:.1f}" for phase, sec in d.phase_timings_sec.items())
            if d.phase_timings_sec
            else ""
        )
        lines.append(
            f"| {_md_cell(record.task_id)} | {'yes' if record.primary_pass else 'no'} | "
            f"{reward_str} | {conflict_str} | {exc_str} | {phases_str} |"
        )
    return lines


def generate_evidence_report(
    records: list[EvidenceRecord],
    *,
    pricing_sheet: PricingSheet | None = None,
) -> str:
    if not records:
        return "\n".join(
            [
                "# BenchEval Evidence Report",
                "",
                "No evidence records.",
                "",
            ],
        )

    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
        )
    records = deduped

    run_ids = {r.run_id for r in records}
    task_ids = {r.task_id for r in records}
    eligible_records = [r for r in records if eligible_for_pass_at_k(r)]
    excluded_count = len(records) - len(eligible_records)
    eligible_pass_count = sum(1 for r in eligible_records if r.primary_pass)
    raw_pass_count = sum(1 for r in records if r.primary_pass)
    raw_yield = raw_pass_count / len(records)
    measured_costs = [extract_record_measured_cost_usd(r) for r in records]
    total_cost = sum(
        (Decimal(str(cost)) for cost in measured_costs if cost is not None),
        Decimal("0"),
    )
    total_latency = sum(r.latency_sec for r in records)

    failure_counts: Counter[str] = Counter()
    for record in records:
        for label in record.failure_labels:
            failure_counts[label] += 1

    unmetered_count = sum(1 for cost in measured_costs if cost is None)
    if unmetered_count == len(records):
        total_cost_line = "- Total cost (USD): unavailable (unmetered)"
    elif unmetered_count > 0:
        metered_count = len(records) - unmetered_count
        total_cost_line = (
            f"- Total cost (USD): {total_cost:.4f} "
            f"(partial: {metered_count}/{len(records)} metered, {unmetered_count} unmetered)"
        )
    else:
        total_cost_line = f"- Total cost (USD): {total_cost:.4f}"

    if eligible_records:
        eligible_pass_rate = eligible_pass_count / len(eligible_records)
        avg_partial = sum(r.partial_score for r in eligible_records) / len(eligible_records)
        pass_rate_line = (
            f"- Pass rate: {eligible_pass_rate:.2%} "
            f"({eligible_pass_count}/{len(eligible_records)} eligible)"
        )
        avg_partial_line = f"- Average partial score: {avg_partial:.4f}"
    else:
        pass_rate_line = (
            f"- Pass rate: unavailable (0 eligible; {excluded_count}/{len(records)} excluded)"
        )
        avg_partial_line = "- Average partial score: unavailable (0 eligible)"

    native_summaries = summarize_native_scores(records)
    all_aggregate = all(is_aggregate_evidence_record(r) for r in records)
    all_bfcl_category = all(is_bfcl_category_record(r) for r in records)
    all_non_instance = all(is_non_instance_aggregate_record(r) for r in records)
    any_non_instance = any(is_non_instance_aggregate_record(r) for r in records)
    all_prelaunch_or_unscored = bool(native_summaries) and all(
        s.evidence_shape == "prelaunch_or_unscored" for s in native_summaries
    )

    all_unlaunched = bool(records) and all(is_prelaunch_or_unlaunched_record(r) for r in records)

    if all_aggregate and all_prelaunch_or_unscored:
        slots_line = (
            f"- Planned slots (prelaunch / unscored): {len(records)} (0 executed attempts)"
            if all_unlaunched
            else f"- Planned slots (launched / unscored): {len(records)} "
            "(execution failed before scoring)"
        )
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            slots_line,
            f"- Eligible attempts: 0 (excluded: {excluded_count})",
            pass_rate_line,
            avg_partial_line,
        ]
    elif all_aggregate:
        whole_pass_line = (
            f"- Whole-slice pass rows: {eligible_pass_count}/{len(eligible_records)} eligible"
            if eligible_records
            else (
                f"- Whole-slice pass rows: unavailable "
                f"(0 eligible; {excluded_count}/{len(records)} excluded)"
            )
        )
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            f"- Aggregate slice records: {len(records)} "
            "(whole-slice rows; see Native Score Summary above)",
            f"- Whole-slice eligible records: {len(eligible_records)} (excluded: {excluded_count})",
            whole_pass_line,
            "- Pooled aggregate score: not pooled across whole-slice records "
            "(see Native Score Summary above)",
        ]
    elif all_bfcl_category:
        all_correct_line = (
            f"- All-correct categories: {eligible_pass_count}/{len(eligible_records)} eligible"
            if eligible_records
            else (
                f"- All-correct categories: unavailable "
                f"(0 eligible; {excluded_count}/{len(records)} excluded)"
            )
        )
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            f"- Category aggregate records: {len(records)} "
            "(category-level rows; see Native Score Summary above)",
            f"- Eligible category records: {len(eligible_records)} (excluded: {excluded_count})",
            all_correct_line,
            "- Pooled per-instance pass rate: not computed from category-level rows "
            "(see Native Score Summary above)",
        ]
    elif all_non_instance:
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            f"- Aggregate / category records: {len(records)} "
            "(non-per-instance rows; see Native Score Summary above)",
            f"- Eligible aggregate / category records: {len(eligible_records)} "
            f"(excluded: {excluded_count})",
            "- Pooled per-instance pass rate: not computed from aggregate / category rows "
            "(see Native Score Summary above)",
        ]
    elif any_non_instance:
        per_instance_records = [r for r in records if not is_non_instance_aggregate_record(r)]
        agg_count = len(records) - len(per_instance_records)
        pi_eligible = [r for r in per_instance_records if eligible_for_pass_at_k(r)]
        pi_excluded = len(per_instance_records) - len(pi_eligible)
        pi_pass = sum(1 for r in pi_eligible if r.primary_pass)
        pi_raw_pass = sum(1 for r in per_instance_records if r.primary_pass)
        pi_pass_line = (
            f"- Pass rate (per-instance): {pi_pass / len(pi_eligible):.2%} "
            f"({pi_pass}/{len(pi_eligible)} eligible)"
            if pi_eligible
            else (
                f"- Pass rate (per-instance): unavailable "
                f"(0 eligible; {pi_excluded}/{len(per_instance_records)} excluded)"
            )
        )
        pi_avg_line = (
            f"- Average partial score (per-instance): "
            f"{sum(r.partial_score for r in pi_eligible) / len(pi_eligible):.4f}"
            if pi_eligible
            else "- Average partial score (per-instance): unavailable (0 eligible)"
        )
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            f"- Per-instance tasks (attempts): {len(per_instance_records)} "
            f"(plus {agg_count} aggregate/category record(s) excluded from pooling)",
            f"- Eligible per-instance attempts: {len(pi_eligible)} (excluded: {pi_excluded})",
            pi_pass_line,
        ]
        if pi_excluded > 0 or not pi_eligible:
            summary_lines.append(
                f"- Execution yield (per-instance passed/attempted): "
                f"{pi_raw_pass / len(per_instance_records):.2%} "
                f"({pi_raw_pass}/{len(per_instance_records)})"
            )
        summary_lines.append(pi_avg_line)
    else:
        summary_lines = [
            "# BenchEval Evidence Report",
            "",
            *render_native_score_summary_markdown(native_summaries),
            "## Summary",
            "",
            f"- Runs: {len(run_ids)}",
            f"- Tasks (attempts): {len(records)}",
            f"- Unique tasks: {len(task_ids)}",
            f"- Eligible attempts: {len(eligible_records)} (excluded: {excluded_count})",
            pass_rate_line,
        ]
        if excluded_count > 0 or not eligible_records:
            summary_lines.append(
                f"- Execution yield (passed/attempted): {raw_yield:.2%} "
                f"({raw_pass_count}/{len(records)})"
            )
        summary_lines.append(avg_partial_line)
    summary_lines.extend(
        [
            total_cost_line,
            f"- Total latency (sec): {total_latency:.2f}",
            *_summary_extensions(records, pricing_sheet),
            "",
        ]
    )
    lines = summary_lines
    lines.extend(render_protocol_and_disclosure_markdown(records, native_summaries))
    lines.extend(_control_plane_axes_section(records))
    lines.extend(
        [
            "## Attempts",
            "",
            "| Task | Model | Backend | Pass | Partial | Cost (USD) | Latency (s) | Verifier log |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
        ],
    )

    for record, measured_cost in zip(records, measured_costs, strict=True):
        verifier = _md_cell(record.verifier_log_path or "")
        cost_cell = "unavailable" if measured_cost is None else f"{measured_cost:.4f}"
        lines.append(
            f"| {_md_cell(record.task_id)} | {_md_cell(record.model_id)} | "
            f"{_md_cell(record.backend)} | "
            f"{'yes' if record.primary_pass else 'no'} | {record.partial_score:.4f} | "
            f"{cost_cell} | {record.latency_sec:.2f} | {verifier} |",
        )

    lines.extend(["", "## Failure taxonomy", ""])

    if failure_counts:
        lines.append("| Label | Count |")
        lines.append("| --- | ---: |")
        for label, count in sorted(failure_counts.items()):
            lines.append(f"| {_md_cell(label)} | {count} |")
    else:
        lines.append("No failure labels recorded.")

    lines.extend(_operational_diagnostics_section(records))
    lines.append("")
    return "\n".join(lines)


def generate_runtime_comparison_panel(records: list[EvidenceRecord]) -> str | None:
    """Pairwise runtime panels when evidence has multiple runtimes on one benchmark/slice."""
    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
        )
    if not is_runtime_comparison_evidence(deduped):
        return None
    runtimes = sorted({r.runtime_id for r in deduped if r.runtime_id})
    if len(runtimes) < 2:
        return None

    panels: list[str] = []
    for i, base_rt in enumerate(runtimes):
        for cur_rt in runtimes[i + 1 :]:
            baseline = [r for r in deduped if r.runtime_id == base_rt]
            current = [r for r in deduped if r.runtime_id == cur_rt]
            try:
                report = compare_runtime_evidence(baseline, current)
            except ComparisonError:
                continue
            panels.append(render_runtime_comparison_markdown(report))

    return "\n".join(panels) if panels else None


def generate_evidence_report_with_runtime_panel(
    records: list[EvidenceRecord],
    *,
    pricing_sheet: PricingSheet | None = None,
) -> str:
    if not records:
        return generate_evidence_report(records, pricing_sheet=pricing_sheet)
    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
        )
    base = generate_evidence_report(deduped, pricing_sheet=pricing_sheet)
    panel = generate_runtime_comparison_panel(deduped)
    if panel is None:
        return base
    return base + "\n" + panel
