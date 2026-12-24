"""NiceGUI pages for the local BenchEval operator console."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from nicegui import ui

from bencheval.application import (
    OperationalSummaryDTO,
    OperatorOperations,
    PlanPreviewDTO,
    PlanRequestDTO,
    RunDetailDTO,
    StudyLockVerificationDTO,
    StudyReportDTO,
    StudyValidationDTO,
    proof_inventory_counts,
)
from bencheval.doctor import OPERATOR_DOCTOR_BACKENDS
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import default_runs_manifest_path
from bencheval.proof_bundle import default_proofs_dir
from bencheval.redaction import env_secret_values, redact_inline_secrets, redact_string
from bencheval.ui.session import RUN_SESSION, RunSessionView

OPS = OperatorOperations()

NAVIGATION = (
    ("Overview", "/", "dashboard"),
    ("Catalog", "/catalog", "inventory_2"),
    ("Run Builder", "/run", "play_circle"),
    ("Runs & Evidence", "/runs", "fact_check"),
    ("Compare", "/compare", "compare_arrows"),
    ("Reports & Exports", "/reports", "download"),
    ("Proofs", "/proofs", "verified"),
    ("Readiness", "/readiness", "rule"),
    ("Environment", "/environment", "settings_ethernet"),
)


def _redacted_error_message(exc: BaseException) -> str:
    return redact_string(
        str(exc).splitlines()[0][:500],
        extra_secrets=env_secret_values(),
    )


def _notify_error(exc: BaseException) -> None:
    message = _redacted_error_message(exc)
    ui.notify(message, type="negative", close_button=True, timeout=0)


def _integrity_error_state(detail: str, exc: BaseException) -> None:
    with ui.card().classes("be-card w-full p-5 border border-red-500"):
        with ui.row().classes("items-center gap-3"):
            ui.icon("error").classes("text-red-400")
            ui.label("Integrity state unavailable").classes("text-xl font-bold")
        ui.label(detail).classes("be-muted")
        ui.label(_redacted_error_message(exc)).classes("be-mono text-sm text-red-300")


def _shell(title: str, subtitle: str) -> None:
    ui.add_body_html('<a class="skip-link" href="#main-content">Skip to content</a>')
    with ui.left_drawer(value=True).classes("be-nav p-4"):
        ui.label("BENCH / EVAL").classes("be-kicker")
        ui.label("Operator Console").classes("text-xl font-bold mb-5")
        for label, href, icon in NAVIGATION:
            with ui.row().classes("items-center gap-3 py-2"):
                ui.icon(icon).classes("text-teal-4")
                ui.link(label, href).classes("text-white no-underline")
        ui.separator().classes("my-5")
        session = RUN_SESSION.snapshot()
        ui.label("Run session").classes("be-kicker")
        ui.label(session.state.upper()).classes("be-status mt-2")
        ui.label(session.message).classes("be-muted text-xs mt-2")
    with ui.header().classes("bg-transparent border-b border-slate-700 px-8"):
        ui.label(title).classes("text-lg font-semibold")
        ui.space()
        ui.label("127.0.0.1 · private").classes("be-status be-mono")
    ui.element("span").props('id="main-content" tabindex="-1"')
    ui.label(title).classes("text-3xl font-bold")
    ui.label(subtitle).classes("be-muted mb-6")


def _metric(label: str, value: str, detail: str) -> None:
    with ui.card().classes("be-card p-5 min-w-52 grow"):
        ui.label(label).classes("be-kicker")
        ui.label(value).classes("text-3xl font-bold mt-2")
        ui.label(detail).classes("be-muted text-sm")


_EMPTY_JSON_PLACEHOLDER = "No result yet"


def _json_panel(title: str) -> tuple[ui.card, ui.code]:
    card = ui.card().classes("be-card w-full p-5")
    with card:
        ui.label(title).classes("be-kicker")
        code = ui.code(_EMPTY_JSON_PLACEHOLDER, language="json").classes("w-full be-mono")
    return card, code


def _redact_json_tree(value: object, *, extra_secrets: tuple[str, ...]) -> object:
    if isinstance(value, str):
        return redact_inline_secrets(value, extra_secrets=extra_secrets)
    if isinstance(value, dict):
        return {str(k): _redact_json_tree(v, extra_secrets=extra_secrets) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_json_tree(item, extra_secrets=extra_secrets) for item in value]
    return value


def _format_redacted_json(value: object, *, max_chars: int = 512_000) -> str:
    payload = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
    redacted_payload = _redact_json_tree(payload, extra_secrets=env_secret_values())
    rendered = json.dumps(redacted_payload, indent=2, ensure_ascii=False, default=str)
    if len(rendered) <= max_chars:
        return rendered
    suffix = f"\n... [truncated after {max_chars} chars]"
    return rendered[: max(0, max_chars - len(suffix))] + suffix


def _set_json(code: ui.code, value: object) -> None:
    code.set_content(_format_redacted_json(value))


def _clear_json(code: ui.code) -> None:
    code.set_content(_EMPTY_JSON_PLACEHOLDER)


def _session_payload(view: RunSessionView) -> dict[str, object]:
    result = view.result.model_dump(mode="json") if view.result is not None else None
    return {
        "state": view.state,
        "run_id": view.run_id,
        "started_at": view.started_at,
        "message": view.message,
        "result": result,
    }


def overview_page() -> None:
    _shell("Overview", "Truthful control-plane state at a glance")
    try:
        catalog = OPS.catalog()
        runs = OPS.runs()
        proofs = OPS.proofs()
    except BenchEvalError as exc:
        _notify_error(exc)
        return
    verified_proofs, corrupt_proofs = proof_inventory_counts(proofs)
    proof_detail = "verified local objects"
    if corrupt_proofs:
        proof_detail += f" · {corrupt_proofs} corrupt"
    with ui.row().classes("w-full gap-4 flex-wrap"):
        _metric("Catalog", str(catalog.benchmark_count), "benchmarks")
        _metric("Executable", str(catalog.executable_count), "admitted adapters")
        _metric("Live history", str(len(runs)), "validated current runs")
        _metric("Proof inventory", str(verified_proofs), proof_detail)
    with ui.row().classes("w-full gap-5 mt-5 items-start"):
        with ui.card().classes("be-card p-5 grow"):
            ui.label("Recent runs").classes("be-kicker")
            columns = [
                {"name": "run", "label": "Run", "field": "run", "align": "left"},
                {"name": "benchmark", "label": "Benchmark", "field": "benchmark"},
                {"name": "status", "label": "Registration", "field": "status"},
                {"name": "model", "label": "Model", "field": "model"},
            ]
            rows = [
                {
                    "run": row.run_id,
                    "benchmark": row.benchmark_id or "—",
                    "status": row.status,
                    "model": row.model_id,
                }
                for row in runs[:8]
            ]
            ui.table(columns=columns, rows=rows, row_key="run").classes("w-full")
        with ui.card().classes("be-card p-5 w-80"):
            ui.label("Readiness boundary").classes("be-kicker")
            ui.label("Tier-0 ≠ Tier-1 ≠ Tier-2").classes("text-xl font-bold mt-2")
            ui.label(
                "Software gates, registered live proof, and benchmark readiness remain separate.",
            ).classes("be-muted")
            ui.link("Open readiness ledger", "/readiness").classes("text-teal-4 mt-4")


def catalog_page() -> None:
    _shell("Catalog", "Benchmarks, models, runtimes, agents, and providers")
    search = (
        ui.input("Search catalog", placeholder="ID, name, or state")
        .props("outlined clearable")
        .classes("w-full mb-4")
    )
    tables: dict[str, ui.table] = {}

    def rows_for(kind: str, query: str = "") -> list[dict[str, str]]:
        page = OPS.catalog_page(kind=kind, query=query, limit=200)
        return [
            {
                "id": item.id,
                "name": item.name,
                "status": item.status,
                "detail": " · ".join(item.detail),
                "runnable": "yes" if item.runnable else "no",
            }
            for item in page.items
        ]

    with ui.tabs().classes("w-full") as tabs:
        selected = ui.tab("Benchmarks")
        for name in ("Models", "Runtimes", "Agents", "Providers"):
            ui.tab(name)
    with ui.tab_panels(tabs, value=selected).classes("w-full bg-transparent"):
        for tab_name, kind in (
            ("Benchmarks", "benchmark"),
            ("Models", "model"),
            ("Runtimes", "runtime"),
            ("Agents", "agent"),
            ("Providers", "provider"),
        ):
            with ui.tab_panel(tab_name):
                columns = [
                    {"name": "id", "label": "ID", "field": "id", "align": "left"},
                    {"name": "name", "label": "Name", "field": "name", "align": "left"},
                    {"name": "status", "label": "State", "field": "status"},
                    {"name": "detail", "label": "Contract", "field": "detail"},
                    {"name": "runnable", "label": "Runnable", "field": "runnable"},
                ]
                tables[kind] = ui.table(
                    columns=columns,
                    rows=rows_for(kind),
                    row_key="id",
                    pagination=25,
                ).classes("w-full")

    def filter_catalog() -> None:
        for kind, table in tables.items():
            table.rows = rows_for(kind, str(search.value or ""))
            table.update()

    search.on_value_change(lambda _: filter_catalog())


def _assert_confirmed_launch(
    preview: PlanPreviewDTO | None,
    preflight_fingerprint: str | None,
    current_request: PlanRequestDTO,
) -> PlanPreviewDTO:
    """Enforce plan -> matching passing preflight -> unchanged request before starting a run."""
    if preview is None:
        raise BenchEvalError("build and review a valid plan first")
    if preflight_fingerprint != preview.fingerprint:
        raise BenchEvalError("run a passing preflight for this exact plan first")
    if current_request != preview.request:
        raise BenchEvalError("plan inputs changed after preflight; rebuild and re-run preflight")
    return preview


def run_builder_page() -> None:
    _shell("Run Builder", "Axes → plan → preflight → explicit launch")
    snapshot = OPS.catalog()
    values = {
        kind: [item.id for item in snapshot.items if item.kind == kind]
        for kind in {item.kind for item in snapshot.items}
    }
    preview: dict[str, PlanPreviewDTO] = {}
    preflight: dict[str, str] = {}
    default_slices = {
        item.id: item.default_slice
        for item in snapshot.items
        if item.kind == "benchmark" and item.default_slice is not None
    }
    initial_benchmark = next(
        (item.id for item in snapshot.items if item.kind == "benchmark" and item.runnable),
        None,
    )
    with (
        ui.card().classes("be-card w-full p-5"),
        ui.grid(columns=3).classes("w-full gap-4"),
    ):
        benchmark = ui.select(
            values.get("benchmark", []),
            label="Benchmark",
            value=initial_benchmark,
        ).props("outlined")
        slice_id = ui.input(
            "Slice",
            value=default_slices.get(initial_benchmark or "", ""),
        ).props("outlined")
        model = ui.select(values.get("model", []), label="Model").props("outlined")
        provider = ui.select(values.get("provider", []), label="Provider", value="bytellm").props(
            "outlined"
        )
        runtime = ui.select([None, *values.get("runtime", [])], label="Runtime (optional)").props(
            "outlined clearable"
        )
        agent = ui.select([None, *values.get("agent", [])], label="Agent (optional)").props(
            "outlined clearable"
        )
        output = ui.input("Evidence output (optional)").props("outlined")
        artifacts = ui.input("Artifacts directory (optional)").props("outlined")
        diagnostic = ui.checkbox("Diagnostic interpretation")
    benchmark.on_value_change(
        lambda event: slice_id.set_value(default_slices.get(str(event.value), "")),
    )
    _, result = _json_panel("Canonical plan")
    _, preflight_result = _json_panel("Preflight")

    def request() -> PlanRequestDTO:
        return PlanRequestDTO(
            benchmark_id=str(benchmark.value or ""),
            slice_id=str(slice_id.value or ""),
            model_id=str(model.value or ""),
            provider_id=str(provider.value or "bytellm"),
            runtime_id=str(runtime.value) if runtime.value else None,
            agent_id=str(agent.value) if agent.value else None,
            diagnostic=bool(diagnostic.value),
            output_path=str(output.value) if output.value else None,
            artifacts_dir=str(artifacts.value) if artifacts.value else None,
        )

    def plan_action() -> None:
        _clear_json(result)
        _clear_json(preflight_result)
        try:
            value = OPS.plan(request())
            preview["value"] = value
            preflight.clear()
            _set_json(result, value)
            ui.notify("Plan is valid", type="positive")
        except (BenchEvalError, ValueError) as exc:
            preview.clear()
            preflight.clear()
            _clear_json(result)
            _clear_json(preflight_result)
            _notify_error(exc)

    def launch_now() -> None:
        confirmation.close()
        try:
            value = _assert_confirmed_launch(
                preview.get("value"),
                preflight.get("fingerprint"),
                request(),
            )
            session = RUN_SESSION.start(value.request, fingerprint=value.fingerprint)
            ui.notify(session.message, type="positive")
            ui.navigate.to("/runs")
        except (BenchEvalError, ValueError) as exc:
            _notify_error(exc)

    def start_action() -> None:
        value = preview.get("value")
        if value is None:
            _notify_error(BenchEvalError("build and review a valid plan first"))
            return
        if preflight.get("fingerprint") != value.fingerprint:
            _notify_error(BenchEvalError("run a passing preflight for this exact plan first"))
            return
        confirmation_text.set_text(
            f"Launch {value.benchmark_version} for {value.instance_count} instances "
            f"with model {value.model_id}? The configured envelope is "
            f"${value.max_cost_usd:.2f} and {value.max_wall_clock_sec}s.",
        )
        confirmation.open()

    def preflight_action() -> None:
        _clear_json(preflight_result)
        value = preview.get("value")
        if value is None:
            _notify_error(BenchEvalError("build a valid plan before preflight"))
            return
        try:
            # The same resolved selection the plan preview came from (CF3.1).
            report = OPS.preflight(value.request)
            _set_json(preflight_result, report)
            if report.ok:
                preflight["fingerprint"] = value.fingerprint
            else:
                preflight.clear()
            ui.notify(
                "Preflight passed" if report.ok else "Preflight has blockers",
                type="positive" if report.ok else "warning",
            )
        except (BenchEvalError, ValueError) as exc:
            preflight.clear()
            _clear_json(preflight_result)
            _notify_error(exc)

    with ui.dialog() as confirmation, ui.card().classes("be-card p-6 max-w-xl"):
        ui.label("Confirm charged run").classes("text-xl font-bold")
        confirmation_text = ui.label().classes("be-muted")
        ui.label("BenchEval will not retry automatically.").classes("be-kicker")
        with ui.row().classes("justify-end gap-3 w-full"):
            ui.button("Back", on_click=confirmation.close).props("flat")
            ui.button("Launch once", icon="play_arrow", on_click=launch_now).props("color=red")

    with ui.row().classes("gap-3 mt-4"):
        ui.button("Build plan", icon="description", on_click=plan_action).props("color=teal")
        ui.button("Run preflight", icon="health_and_safety", on_click=preflight_action).props(
            "outline color=teal"
        )
        ui.button("Start confirmed run", icon="play_arrow", on_click=start_action).props(
            "color=red"
        )
        ui.label("Start may incur provider cost; it never retries automatically.").classes(
            "be-muted self-center"
        )


def _format_operational_summary(op: OperationalSummaryDTO | None) -> str:
    if op is None:
        return "No evidence records loaded."
    if op.attempt_conflict_tasks or op.pass_count is None or op.eligible_count is None:
        tasks = ", ".join(op.attempt_conflict_tasks) if op.attempt_conflict_tasks else "unknown"
        headline = (
            f"conflicting duplicate attempts ({tasks}); score and operational totals suppressed"
        )
    elif op.pass_unit_label == "all_correct_categories":
        headline = (
            f"all-correct categories {op.pass_count}/{op.eligible_count} eligible "
            f"({op.invalid_count} invalid)"
        )
    elif op.pass_unit_label == "whole_slices":
        headline = (
            f"whole-slice pass {op.pass_count}/{op.eligible_count} eligible "
            f"({op.invalid_count} invalid)"
        )
    else:
        headline = f"pass {op.pass_count}/{op.eligible_count} eligible ({op.invalid_count} invalid)"
    parts = [headline]
    if op.total_latency_sec is not None:
        parts.append(f"latency {op.total_latency_sec:.1f}s")
    if op.phase_timings_sec:
        phases = ", ".join(f"{k}={v:.1f}s" for k, v in op.phase_timings_sec.items())
        parts.append(f"phases [{phases}]")
    if any(k >= 2 for k in op.pass_hat_k):
        pk = ", ".join(f"pass^{k}={v:.1%}" for k, v in sorted(op.pass_hat_k.items()) if k >= 2)
        parts.append(pk)
    if op.total_tokens > 0:
        tok = f"{op.total_tokens:,} tok"
        if op.unattributed_tokens > 0:
            tok += f" ({op.unattributed_tokens:,} unattr)"
        parts.append(tok)
    if op.estimated_cost_usd is not None:
        parts.append(f"est ${op.estimated_cost_usd:.4f} ({op.estimated_cost_basis})")
    elif op.estimated_cost_basis and not op.attempt_conflict_tasks:
        parts.append(f"cost {op.estimated_cost_basis}")
    return " | ".join(parts)


def _evidence_table_rows(detail: RunDetailDTO) -> list[dict[str, str]]:
    secrets = env_secret_values()
    rows: list[dict[str, str]] = []
    for idx, row in enumerate(detail.evidence):
        if row.runtime_exception_type:
            exc_text = row.runtime_exception_type
            if row.runtime_exception_at:
                exc_text += f" @ {row.runtime_exception_at}"
        elif row.failure_class:
            exc_text = row.failure_class
        else:
            exc_text = "-"
        phases_text = (
            ", ".join(f"{k}={v:.1f}s" for k, v in row.phase_timings_sec.items())
            if row.phase_timings_sec
            else "-"
        )
        if row.token_usage and "total_tokens" in row.token_usage:
            tok_text = f"{row.token_usage['total_tokens']:,}"
        elif row.token_usage:
            in_tok = row.token_usage.get("prompt_tokens", row.token_usage.get("input_tokens", 0))
            out_tok = row.token_usage.get(
                "completion_tokens", row.token_usage.get("output_tokens", 0)
            )
            tok_text = f"{in_tok + out_tok:,}"
        else:
            tok_text = "-"
        if row.cost_usd is not None and row.cost_usd > 0.0:
            cost_text = f"${row.cost_usd:.4f} ({row.estimated_cost_basis or 'reported'})"
        elif row.estimated_cost_usd is not None:
            cost_text = f"~${row.estimated_cost_usd:.4f} ({row.estimated_cost_basis})"
        else:
            cost_text = row.estimated_cost_basis or "unavailable"
        rows.append(
            {
                "row_key": f"{idx}:{redact_inline_secrets(row.task_id, extra_secrets=secrets)}",
                "task_id": redact_inline_secrets(row.task_id, extra_secrets=secrets),
                "primary_pass": "yes" if row.primary_pass else "no",
                "verifier_reward": (
                    f"{row.verifier_reward:.2f}" if row.verifier_reward is not None else "-"
                ),
                "runtime_exception": redact_inline_secrets(exc_text, extra_secrets=secrets),
                "conflict": row.dual_outcome_conflict or "-",
                "phase_timings": phases_text,
                "latency": f"{row.latency_sec:.1f}" if row.latency_sec is not None else "-",
                "tokens": tok_text,
                "cost": cost_text,
            }
        )
    return rows


def _detail_expansion() -> None:
    with ui.expansion("Run, evidence, artifact, and qualification detail", icon="search").classes(
        "be-card w-full mt-5 p-2"
    ):
        detail_run_id = ui.input("Run ID", placeholder="run-…").classes("w-full")
        with ui.row().classes("items-center gap-3 mt-2"):
            conflict_badge = ui.badge("0 outcome conflicts", color="grey")
            native_summary_label = ui.label("").classes("be-mono text-sm font-semibold")
            op_summary_label = ui.label("").classes("be-mono text-sm")
        evidence_table = ui.table(
            columns=[
                {"name": "task_id", "label": "Task", "field": "task_id", "align": "left"},
                {"name": "primary_pass", "label": "Pass", "field": "primary_pass"},
                {
                    "name": "verifier_reward",
                    "label": "Verifier Reward",
                    "field": "verifier_reward",
                },
                {
                    "name": "runtime_exception",
                    "label": "Runtime Error / Failure",
                    "field": "runtime_exception",
                    "align": "left",
                },
                {"name": "conflict", "label": "Conflict", "field": "conflict", "align": "left"},
                {
                    "name": "phase_timings",
                    "label": "Phase Timings",
                    "field": "phase_timings",
                    "align": "left",
                },
                {"name": "latency", "label": "Latency (s)", "field": "latency"},
                {"name": "tokens", "label": "Tokens", "field": "tokens"},
                {"name": "cost", "label": "Cost / Est.", "field": "cost", "align": "left"},
            ],
            rows=[],
            row_key="row_key",
            pagination=25,
        ).classes("w-full mt-2 be-table")
        _, detail_result = _json_panel("Validated run detail")

        def _clear_detail() -> None:
            conflict_badge.text = "0 outcome conflicts"
            conflict_badge.props("color=grey")
            conflict_badge.update()
            native_summary_label.text = ""
            native_summary_label.update()
            op_summary_label.text = ""
            op_summary_label.update()
            evidence_table.rows = []
            evidence_table.update()
            _clear_json(detail_result)

        def detail_action() -> None:
            _clear_detail()
            try:
                detail = OPS.run_detail(str(detail_run_id.value or ""))
                op = detail.operational_summary
                conflicts = op.dual_outcome_conflict_count if op is not None else 0
                dup_conflicts = len(op.attempt_conflict_tasks) if op is not None else 0
                if dup_conflicts and conflicts:
                    conflict_badge.text = (
                        f"{dup_conflicts} duplicate attempt conflict(s); "
                        f"{conflicts} runtime error with verifier pass"
                    )
                elif dup_conflicts:
                    conflict_badge.text = f"{dup_conflicts} duplicate attempt conflict(s)"
                elif conflicts:
                    conflict_badge.text = f"{conflicts} runtime error with verifier pass"
                else:
                    conflict_badge.text = "0 outcome conflicts"
                badge_color = (
                    "warning" if (conflicts or dup_conflicts) else ("positive" if op else "grey")
                )
                conflict_badge.props(f"color={badge_color}")
                conflict_badge.update()
                native_lines = [
                    s.summary_line for s in detail.native_score_summaries if s.summary_line
                ]
                native_summary_label.text = " ; ".join(native_lines) if native_lines else ""
                native_summary_label.update()
                op_summary_label.text = _format_operational_summary(op)
                op_summary_label.update()
                evidence_table.rows = _evidence_table_rows(detail)
                evidence_table.update()
                _set_json(detail_result, detail)
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_detail()
                _notify_error(exc)

        ui.button("Load validated detail", icon="manage_search", on_click=detail_action).props(
            "color=teal"
        )


def runs_page() -> None:
    _shell("Runs & Evidence", "Validated current projection and the one active session")
    session_card, session_code = _json_panel("Active run session")
    initial_session = RUN_SESSION.snapshot()

    def refresh_session() -> None:
        _set_json(session_code, _session_payload(RUN_SESSION.snapshot()))

    _set_json(session_code, _session_payload(initial_session))
    ui.timer(2.0, refresh_session)
    with session_card:
        cancel_button = ui.button(
            "Cancel active run",
            icon="stop",
            on_click=lambda: _set_json(session_code, _session_payload(RUN_SESSION.cancel())),
        ).props("outline color=red")
        if initial_session.state != "running":
            cancel_button.disable()
    runs = OPS.runs()
    rows = [row.model_dump(mode="json") for row in runs]
    columns = [
        {"name": "run_id", "label": "Run ID", "field": "run_id", "align": "left"},
        {"name": "benchmark_id", "label": "Benchmark", "field": "benchmark_id"},
        {"name": "status", "label": "Registration", "field": "status"},
        {"name": "model_id", "label": "Model", "field": "model_id"},
        {"name": "runtime_id", "label": "Runtime", "field": "runtime_id"},
        {"name": "last_generated_at", "label": "Updated", "field": "last_generated_at"},
    ]
    ui.table(columns=columns, rows=rows, row_key="run_id", pagination=25).classes("w-full mt-5")
    _detail_expansion()
    with ui.expansion("Append legal lifecycle event", icon="edit_note").classes(
        "be-card w-full mt-5 p-2"
    ):
        with ui.grid(columns=3).classes("w-full gap-3"):
            run_id = ui.input("Run ID")
            model_id = ui.input("Model ID")
            status = ui.select(
                ["registered", "running", "completed", "passed", "failed", "archived"],
                label="Status",
            )
            benchmark = ui.input("Benchmark")
            slice_id = ui.input("Slice")
            runtime = ui.input("Runtime")
            evidence = ui.input("Evidence path")
            report = ui.input("Report path")
            bundle = ui.input("Bundle path")
            notes = ui.input("Notes")
        _, qualification_result = _json_panel("Evidence qualification")

        def qualify_action() -> None:
            _clear_json(qualification_result)
            if not evidence.value:
                _notify_error(BenchEvalError("evidence path is required for qualification"))
                return
            try:
                _set_json(qualification_result, OPS.qualify(Path(str(evidence.value))))
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_json(qualification_result)
                _notify_error(exc)

        def register_action() -> None:
            try:
                value = OPS.register(
                    run_id=str(run_id.value or ""),
                    model_id=str(model_id.value or ""),
                    status=status.value,
                    benchmark_id=str(benchmark.value) if benchmark.value else None,
                    slice_id=str(slice_id.value) if slice_id.value else None,
                    runtime_id=str(runtime.value) if runtime.value else None,
                    evidence_path=Path(str(evidence.value)) if evidence.value else None,
                    report_path=Path(str(report.value)) if report.value else None,
                    bundle_path=Path(str(bundle.value)) if bundle.value else None,
                    notes=str(notes.value or ""),
                )
                ui.notify(f"Registered {value.status}", type="positive")
            except (BenchEvalError, ValueError) as exc:
                _notify_error(exc)

        with ui.row().classes("gap-3"):
            ui.button("Qualify evidence", on_click=qualify_action).props("outline color=teal")
            ui.button("Append event", on_click=register_action).props("color=teal")


def compare_page() -> None:
    _shell("Compare", "Validity precedes every headline")
    with ui.card().classes("be-card w-full p-5"):
        baseline = ui.input("Baseline evidence JSONL").classes("w-full")
        current = ui.input("Current evidence JSONL").classes("w-full")
        output = ui.input("Exclusive output path").classes("w-full")
        with ui.row().classes("gap-4"):
            fmt = ui.select(["markdown", "json"], value="markdown", label="Format")
            mode = ui.select(
                ["auto", "product"],
                value="auto",
                label="Comparison mode",
            )
        _, result = _json_panel("Comparison artifact")

        def action() -> None:
            _clear_json(result)
            try:
                value = OPS.compare(
                    Path(str(baseline.value)),
                    Path(str(current.value)),
                    Path(str(output.value)),
                    output_format=fmt.value,
                    mode="product" if mode.value == "product" else "auto",
                )
                _set_json(result, value)
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_json(result)
                _notify_error(exc)

        def protocol_diff_action() -> None:
            _clear_json(result)
            try:
                value = OPS.protocol_diff(
                    Path(str(baseline.value)),
                    Path(str(current.value)),
                )
                _set_json(result, value)
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_json(result)
                _notify_error(exc)

        with ui.row().classes("gap-3"):
            ui.button("Compare", icon="compare_arrows", on_click=action).props("color=teal")
            ui.button(
                "Inspect protocol diff",
                icon="tune",
                on_click=protocol_diff_action,
            ).props("outline color=primary")

    _study_section()


def _optional_path(value: object) -> Path | None:
    text = str(value or "").strip()
    return Path(text) if text else None


def _study_section() -> None:
    """Exposure studies on the Compare surface: validate, report, reproduce.

    Every value shown comes from the operation's payload. The view selects and
    displays; it never interprets, and it never turns a raw-only or reproduced
    result into a stronger claim than the report carries.
    """
    with ui.card().classes("be-card w-full p-5"):
        ui.label("Exposure study").classes("text-lg")
        ui.label(
            "Raw evidence reports raw counts only. A declared population needs proof-backed "
            "inputs. Reproducing a lock reproduces its report; it does not endorse it.",
        ).classes("be-muted")
        study = ui.input("Study id or manifest path").classes("w-full")
        with ui.row().classes("gap-3 w-full flex-wrap"):
            canonical_evidence = ui.input("Canonical evidence JSONL").classes("grow")
            candidate_evidence = ui.input("Candidate evidence JSONL").classes("grow")
        with ui.row().classes("gap-3 w-full flex-wrap"):
            canonical_proof = ui.input("Canonical proof directory").classes("grow")
            candidate_proof = ui.input("Candidate proof directory").classes("grow")
        with ui.row().classes("gap-3 w-full flex-wrap"):
            lock = ui.input("Lock path (report writes it, reproduce reads it)").classes("grow")
            selection = ui.input("Population selection record (optional)").classes("grow")
        with ui.row().classes("gap-3 w-full flex-wrap"):
            output = ui.input("Exclusive report output").classes("grow")
            analysis = ui.select(["raw_only", "declared"], value="raw_only", label="Analysis")
        table = ui.table(
            columns=[
                {"name": "field", "label": "Field", "field": "field", "align": "left"},
                {"name": "value", "label": "Value", "field": "value", "align": "left"},
            ],
            rows=[],
            row_key="field",
        ).classes("w-full be-table")
        _, result = _json_panel("Study result")

        def show(
            view: StudyValidationDTO | StudyReportDTO | StudyLockVerificationDTO,
            rows: tuple[dict[str, str], ...],
        ) -> None:
            table.rows = [dict(row) for row in rows]
            table.update()
            _set_json(result, view)

        def invoke(callback: Callable[[], object]) -> None:
            table.rows = []
            table.update()
            _clear_json(result)
            try:
                callback()
            except (BenchEvalError, OSError, ValueError) as exc:
                table.rows = []
                table.update()
                _clear_json(result)
                _notify_error(exc)

        def validate_action() -> None:
            view = OPS.study_validate(str(study.value))
            show(
                view,
                (
                    {"field": "study", "value": view.study_id},
                    {"field": "digest", "value": view.study_sha256},
                    {"field": "kind", "value": view.kind},
                    {"field": "relation", "value": view.relation},
                    {"field": "comparison mode", "value": view.comparison_mode},
                ),
            )

        def report_action() -> None:
            view = OPS.study_report(
                str(study.value),
                analysis="declared" if analysis.value == "declared" else "raw_only",
                output=Path(str(output.value)),
                canonical_evidence=_optional_path(canonical_evidence.value),
                candidate_evidence=_optional_path(candidate_evidence.value),
                canonical_proof=_optional_path(canonical_proof.value),
                candidate_proof=_optional_path(candidate_proof.value),
                lock_output=_optional_path(lock.value),
                selection=_optional_path(selection.value),
            )
            show(view, view.table_rows())

        def reproduce_action() -> None:
            view = OPS.study_verify(
                Path(str(lock.value)),
                canonical_proof=Path(str(canonical_proof.value)),
                candidate_proof=Path(str(candidate_proof.value)),
                study=str(study.value) or None,
                output=_optional_path(output.value),
                selection=_optional_path(selection.value),
            )
            show(view, view.table_rows())

        with ui.row().classes("gap-3 flex-wrap"):
            ui.button("Validate study", icon="fact_check", on_click=lambda: invoke(validate_action))
            ui.button("Build report", icon="summarize", on_click=lambda: invoke(report_action))
            ui.button(
                "Reproduce lock", icon="replay", on_click=lambda: invoke(reproduce_action)
            ).props("color=teal")


def reports_page() -> None:
    _shell("Reports & Exports", "Derived artifacts; canonical evidence remains unchanged")
    evidence = ui.input("Evidence JSONL").classes("w-full")
    output = ui.input("Exclusive output path or directory").classes("w-full")
    raw = ui.input("Raw artifacts directory (bundle only)").classes("w-full")
    _, result = _json_panel("Generated artifact")

    def invoke(callback: Callable[[], object]) -> None:
        _clear_json(result)
        try:
            _set_json(result, callback())
            ui.notify("Artifact created", type="positive")
        except (BenchEvalError, OSError, ValueError) as exc:
            _clear_json(result)
            _notify_error(exc)

    with ui.row().classes("gap-3 flex-wrap"):
        ui.button(
            "Markdown report",
            on_click=lambda: invoke(
                lambda: OPS.report(Path(str(evidence.value)), Path(str(output.value)))
            ),
        )
        ui.button(
            "Parquet export",
            on_click=lambda: invoke(
                lambda: OPS.warehouse(
                    Path(str(evidence.value)), Path(str(output.value)), fmt="parquet"
                )
            ),
        )
        ui.button(
            "DuckDB export",
            on_click=lambda: invoke(
                lambda: OPS.warehouse(
                    Path(str(evidence.value)), Path(str(output.value)), fmt="duckdb"
                )
            ),
        )
        ui.button(
            "Public bundle",
            on_click=lambda: invoke(
                lambda: OPS.bundle(
                    Path(str(evidence.value)),
                    Path(str(output.value)),
                    raw_dir=Path(str(raw.value)) if raw.value else None,
                    redaction="public",
                )
            ),
        )
        ui.button(
            "Private bundle",
            on_click=lambda: invoke(
                lambda: OPS.bundle(
                    Path(str(evidence.value)),
                    Path(str(output.value)),
                    raw_dir=Path(str(raw.value)) if raw.value else None,
                    redaction="private",
                )
            ),
        ).props("color=orange")


def proofs_page() -> None:
    _shell("Proofs", "Permanent, local, content-addressed private proof inventory")
    try:
        proofs = OPS.proofs()
    except (BenchEvalError, OSError, ValueError) as exc:
        _notify_error(exc)
        _integrity_error_state("The proof index could not be verified.", exc)
        return
    rows = [row.model_dump(mode="json") for row in proofs]
    columns = [
        {"name": "proof_id", "label": "Proof ID", "field": "proof_id", "align": "left"},
        {"name": "run_id", "label": "Run", "field": "run_id"},
        {"name": "benchmark_id", "label": "Benchmark", "field": "benchmark_id"},
        {"name": "classification", "label": "Classification", "field": "classification"},
        {"name": "verified", "label": "Integrity", "field": "verified"},
    ]
    ui.table(columns=columns, rows=rows, row_key="proof_id", pagination=20).classes("w-full")
    proof_by_id = {row.proof_id: row for row in proofs}
    with ui.expansion("Explain, verify, or import proof", icon="verified_user", value=True).classes(
        "be-card w-full mt-5 p-2"
    ):
        if proof_by_id:
            selected_proof = ui.select(
                {
                    pid: f"{row.benchmark_id or 'unknown'} · {row.run_id} · {pid[:19]}…"
                    for pid, row in proof_by_id.items()
                },
                label="Select inventoried proof (optional)",
            ).classes("w-full")
        else:
            selected_proof = None
        source = ui.input("Proof directory or archive").classes("w-full")
        expected = ui.input("Expected sha256 proof ID (optional)").classes("w-full")
        store = ui.input("Store root (optional)", value=str(default_proofs_dir())).classes("w-full")
        if selected_proof is not None:

            def _sync_selected_proof() -> None:
                pid = selected_proof.value
                if isinstance(pid, str) and pid in proof_by_id:
                    chosen = proof_by_id[pid]
                    source.value = chosen.path
                    expected.value = chosen.proof_id

            selected_proof.on_value_change(lambda _: _sync_selected_proof())
        explain_summary = ui.label("").classes("text-sm font-medium mt-2")
        _, result = _json_panel("Proof operation")

        def _clear_proof_result() -> None:
            explain_summary.text = ""
            explain_summary.update()
            _clear_json(result)

        def verify_action() -> None:
            _clear_proof_result()
            try:
                _set_json(
                    result,
                    OPS.proof_verify(
                        Path(str(source.value)), str(expected.value) if expected.value else None
                    ),
                )
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_proof_result()
                _notify_error(exc)

        def explain_action() -> None:
            _clear_proof_result()
            try:
                explained = OPS.proof_explain(
                    Path(str(source.value)), str(expected.value) if expected.value else None
                )
                explain_summary.text = (
                    f"{explained.score_status.upper()}: {explained.summary_line} "
                    f"(whole slice: {explained.whole_slice_outcome})"
                )
                explain_summary.update()
                _set_json(result, explained)
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_proof_result()
                _notify_error(exc)

        def import_action() -> None:
            _clear_proof_result()
            try:
                _set_json(result, OPS.proof_import(Path(str(source.value)), Path(str(store.value))))
            except (BenchEvalError, OSError, ValueError) as exc:
                _clear_proof_result()
                _notify_error(exc)

        with ui.row().classes("gap-3"):
            ui.button("Explain proof", on_click=explain_action).props("color=primary")
            ui.button("Verify", on_click=verify_action).props("color=teal")
            ui.button("Import permanent proof", on_click=import_action).props("color=orange")
        ui.label(
            "Verification proves inventory/content integrity, not creator authenticity. "
            "No delete action exists."
        ).classes("be-muted")
    with ui.expansion("Export private_proof_v1", icon="archive").classes("be-card w-full mt-5 p-2"):
        export_run_id = ui.input("Run ID")
        export_evidence = ui.input("Evidence JSONL")
        export_artifacts = ui.input("Artifacts directory")
        export_manifest = ui.input("Run manifest", value=str(default_runs_manifest_path()))
        export_output = ui.input("Exclusive proof output directory")
        capture = ui.input("Capture directory (optional)")

        def export_action() -> None:
            try:
                value = OPS.proof_export(
                    run_id=str(export_run_id.value),
                    evidence_path=Path(str(export_evidence.value)),
                    artifacts_dir=Path(str(export_artifacts.value)),
                    manifest_path=Path(str(export_manifest.value)),
                    output_dir=Path(str(export_output.value)),
                    capture_dir=Path(str(capture.value)) if capture.value else None,
                )
                ui.notify(value.proof_id, type="positive", close_button=True, timeout=0)
            except (BenchEvalError, OSError, ValueError) as exc:
                _notify_error(exc)

        ui.button("Export proof", on_click=export_action).props("color=teal")


def readiness_page() -> None:
    _shell("Readiness", "Software, live proof, and benchmark readiness are independent")
    try:
        rows = [row.model_dump(mode="json") for row in OPS.readiness()]
    except (BenchEvalError, OSError, ValueError) as exc:
        _notify_error(exc)
        _integrity_error_state("Readiness cannot be derived from unverified state.", exc)
        return
    columns = [
        {"name": "benchmark_id", "label": "Benchmark", "field": "benchmark_id", "align": "left"},
        {"name": "software_state", "label": "Software", "field": "software_state"},
        {"name": "tier1_state", "label": "Tier-1", "field": "tier1_state"},
        {"name": "tier2_state", "label": "Tier-2", "field": "tier2_state"},
        {"name": "blockers", "label": "Blockers", "field": "blockers"},
    ]
    for row in rows:
        row["blockers"] = " · ".join(row["blockers"])
    ui.table(columns=columns, rows=rows, row_key="benchmark_id", pagination=20).classes("w-full")


def environment_page() -> None:
    _shell("Environment", "Presence and capability only; credential values never cross")
    with ui.card().classes("be-card w-full p-5"):
        backend = ui.select(
            OPERATOR_DOCTOR_BACKENDS,
            value="inspect",
            label="Backend or native harness",
        )
        profile = ui.select(
            [None, "E0", "E1", "E2", "E3", "E4", "pilot"], label="Profile", clearable=True
        )
        model = ui.select(
            [item.id for item in OPS.catalog().items if item.kind == "model"],
            label="Model",
            clearable=True,
        )
        _, result = _json_panel("Doctor report")

        def action() -> None:
            _clear_json(result)
            try:
                value = OPS.doctor(
                    backend=backend.value, profile=profile.value, model_id=model.value
                )
                _set_json(result, value)
            except (BenchEvalError, ValueError) as exc:
                _clear_json(result)
                _notify_error(exc)

        ui.button("Run doctor", icon="health_and_safety", on_click=action).props("color=teal")
        ui.label("The console never displays credential values or edits .env.").classes("be-muted")
