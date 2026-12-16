"""BenchEval CLI: list / run / doctor / catalog / report / compare / export."""

from __future__ import annotations

import argparse
import json
import socket
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast, get_args

from bencheval.agent_registry import load_agent_catalog
from bencheval.benchmark_plan import (
    draft_native_agent,
    dry_run_slice_resolution,
    plan_control_plane,
    run_plan_to_dry_run_dict,
)
from bencheval.benchmark_registry import (
    BenchmarkAdapterStatus,
    BenchmarkCategory,
    BenchmarkEntry,
    BenchmarkFilter,
    BenchmarkTier,
    execution_support_label,
    filter_benchmarks,
    load_benchmark_catalog,
)
from bencheval.control_plane_executor import (
    diagnostic_capable_benchmark,
    execute_control_plane_run,
)
from bencheval.doctor import run_doctor, run_pilot_doctor, run_plan_doctor
from bencheval.domain import RunPlan
from bencheval.evidence import read_evidence_jsonl
from bencheval.exceptions import BenchEvalError
from bencheval.ids import new_run_id
from bencheval.live_proof import (
    producer_content_ok,
    qualify_lane,
    registration_identity_mismatch,
)
from bencheval.live_run_manifest import (
    LiveRunRecord,
    LiveRunStatus,
    append_live_run,
    default_runs_manifest_path,
    read_live_run_projections,
)
from bencheval.model_registry import load_model_registry
from bencheval.provider_registry import DEFAULT_PROVIDER_ID, load_provider_catalog
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.runtime_registry import load_runtime_catalog
from bencheval.swebench_adapter import (
    SWEBENCH_ADAPTER_ID,
    default_swebench_process_runner,
)

if TYPE_CHECKING:
    from bencheval.exposure_selection import ExposureSelection


def _benchmark_payload(benchmark: BenchmarkEntry) -> dict[str, object]:
    data = benchmark.model_dump(mode="json")
    data["execution_support"] = execution_support_label(benchmark)
    return data


def _list_benchmarks(args: argparse.Namespace) -> int:
    catalog = load_benchmark_catalog()
    support = getattr(args, "execution_support", "executable_adapter")
    filtered = filter_benchmarks(
        catalog,
        BenchmarkFilter(
            category=args.category,
            tier=args.tier,
            adapter_status=args.status,
            execution_support=None if support == "all" else support,
        ),
    )
    if args.format == "json":
        payload = {
            "count": len(filtered),
            "benchmarks": [_benchmark_payload(b) for b in filtered],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0
    for b in filtered:
        sys.stdout.write(f"{b.id}\t{execution_support_label(b)}\t{b.name}\n")
    return 0


def _parse_target(target: str) -> tuple[str, str]:
    """Parse ``benchmark/slice`` or bare ``benchmark`` (uses catalog ``default_slice``)."""
    raw = target.strip()
    if not raw:
        raise BenchEvalError("run target must be <benchmark> or <benchmark>/<slice>")
    if "/" in raw:
        benchmark_id, slice_id = raw.split("/", 1)
        if not benchmark_id or not slice_id:
            raise BenchEvalError(f"run target must be <benchmark>/<slice>, got {target!r}")
        return benchmark_id, slice_id
    catalog = load_benchmark_catalog()
    try:
        entry = catalog.by_id_or_alias(raw)
    except KeyError as e:
        raise BenchEvalError(f"benchmark not found: {raw!r}") from e
    if entry.default_slice is None:
        raise BenchEvalError(
            f"run target {raw!r} needs an explicit /<slice> "
            f"(benchmark {entry.id!r} has no default_slice)",
        )
    return entry.id, entry.default_slice


def _build_plan(args: argparse.Namespace) -> RunPlan:
    benchmark_id, slice_id = _parse_target(args.target)
    return plan_control_plane(
        benchmark_id=benchmark_id,
        slice_id=slice_id,
        runtime_id=args.runtime,
        agent_id=args.agent,
        provider_id=args.provider,
        model_id=args.model,
        diagnostic=bool(getattr(args, "diagnostic", False)),
    )


def _diagnostic_gate_error(
    plan: RunPlan, resolution: dict[str, object], *, diagnostic: bool
) -> str | None:
    """The run/doctor rule for ``--diagnostic`` against the row's execution support."""
    support = resolution.get("execution_support")
    snapshot = plan.model_binding_snapshot
    configured_registration = (
        plan.adapter_id == "bfcl"
        and snapshot is not None
        and snapshot.bfcl is not None
        and snapshot.bfcl.mode == "configured"
    )
    if support == "executable_adapter":
        # A configured BFCL registration is an extension of the pinned harness
        # and a draft native agent is an unadmitted candidate: both run on the
        # executable row only as explicit diagnostic evidence.
        if diagnostic and not (configured_registration or draft_native_agent(plan.agent_id)):
            return (
                "--diagnostic is only valid for demoted benchmarks; "
                f"{plan.benchmark_id!r} has execution_support='executable_adapter'"
            )
        return None
    benchmark = load_benchmark_catalog().by_id_or_alias(plan.benchmark_id)
    if diagnostic and diagnostic_capable_benchmark(benchmark):
        return None
    hint = (
        "; opt in with --diagnostic for a labeled, non-registering run"
        if diagnostic_capable_benchmark(benchmark)
        else ""
    )
    return (
        f"benchmark {plan.benchmark_id!r} has execution_support={support!r}; "
        f"requires executable_adapter{hint}"
    )


def _print_plan_envelope(plan: RunPlan, *, slice_resolution: dict[str, object]) -> None:
    payload = run_plan_to_dry_run_dict(plan, slice_resolution=slice_resolution)
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")


def _confirm_continue(plan: RunPlan) -> bool:
    cost_note = f"~${plan.max_cost_usd:.2f}"
    if "max_cost_usd_unenforced_estimate" in plan.caveats:
        cost_note = f"~${plan.max_cost_usd:.2f} unenforced estimate"
    prompt = (
        f"Continue? ({cost_note}, {len(plan.instances)} instances, "
        f"provider={plan.provider_id}) [y/N] "
    )
    try:
        answer = input(prompt)
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _run_command(args: argparse.Namespace) -> int:
    if not args.model:
        sys.stderr.write("error: --model is required\n")
        return 2
    try:
        plan = _build_plan(args)
        resolution = dry_run_slice_resolution(
            benchmark_id=plan.benchmark_id,
            slice_id=plan.slice_id,
        )
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    diagnostic = bool(getattr(args, "diagnostic", False))
    gate_error = _diagnostic_gate_error(plan, resolution, diagnostic=diagnostic)
    if gate_error is not None:
        sys.stderr.write(f"error: {gate_error}\n")
        return 1

    _print_plan_envelope(plan, slice_resolution=resolution)
    if args.dry_run:
        return 0
    if not args.yes and not _confirm_continue(plan):
        sys.stderr.write("aborted\n")
        return 1

    from bencheval.paths import results_root

    rid = new_run_id()
    root = results_root()
    output = Path(args.output) if args.output else root / "evidence" / f"{rid}.jsonl"
    artifacts = Path(args.artifacts_dir) if args.artifacts_dir else root / "raw" / rid
    try:
        summary = execute_control_plane_run(
            plan=plan,
            output_path=output,
            artifacts_dir=artifacts,
            run_id=rid,
            swebench_process_runner=(
                default_swebench_process_runner if plan.adapter_id == SWEBENCH_ADAPTER_ID else None
            ),
        )
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    payload = {
        "run_id": summary.run_id,
        "instance_count": summary.instance_count,
        "passed_count": summary.passed_count,
        "failed_count": summary.failed_count,
        "output": str(summary.output_path),
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0 if summary.failed_count == 0 else 1


def _doctor_run(args: argparse.Namespace) -> int:
    if args.target:
        if not args.model:
            sys.stderr.write("error: --model is required with a <benchmark>[/<slice>] target\n")
            return 2
        if args.backend is not None or args.profile is not None:
            sys.stderr.write(
                "error: --backend/--profile belong to the legacy host form; "
                "a <benchmark>[/<slice>] target resolves the backend itself\n",
            )
            return 2
        # Plan-aware form: resolve exactly what `run` would (admission,
        # model-only, provider, binding, diagnostic rules), then preflight it.
        plan = _build_plan(args)
        resolution = dry_run_slice_resolution(
            benchmark_id=plan.benchmark_id,
            slice_id=plan.slice_id,
        )
        gate_error = _diagnostic_gate_error(plan, resolution, diagnostic=args.diagnostic)
        if gate_error is not None:
            raise BenchEvalError(gate_error)
        report = run_plan_doctor(plan)
    elif args.profile == "pilot":
        report = run_pilot_doctor(model_id=args.model)
    else:
        if args.backend is None:
            sys.stderr.write("error: --backend is required unless --profile pilot is used\n")
            return 2
        report = run_doctor(
            args.backend,
            model_id=args.model,
            execution_profile=args.profile,
        )
    sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
    return 0 if report.ok else 1


def _catalog_benchmark_list(args: argparse.Namespace) -> int:
    return _list_benchmarks(args)


def _catalog_benchmark_show(args: argparse.Namespace) -> int:
    try:
        b = load_benchmark_catalog().by_id_or_alias(args.benchmark_id)
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    sys.stdout.write(json.dumps(_benchmark_payload(b), indent=2) + "\n")
    return 0


def _catalog_runtime_list(args: argparse.Namespace) -> int:
    catalog = load_runtime_catalog()
    rows = [
        {"id": rp.runtime.id, "display_name": rp.runtime.display_name, "admission": rp.admission}
        for rp in catalog.runtimes
    ]
    if args.format == "json":
        sys.stdout.write(json.dumps({"count": len(rows), "runtimes": rows}, indent=2) + "\n")
    else:
        for row in rows:
            sys.stdout.write(f"{row['id']}\t{row['admission']}\t{row['display_name']}\n")
    return 0


def _catalog_runtime_show(args: argparse.Namespace) -> int:
    try:
        rp = load_runtime_catalog().by_id(args.runtime_id)
    except KeyError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    sys.stdout.write(json.dumps(rp.model_dump(mode="json"), indent=2) + "\n")
    return 0


def _catalog_agent_list(args: argparse.Namespace) -> int:
    catalog = load_agent_catalog()
    rows = [
        {"id": a.agent.id, "display_name": a.agent.display_name, "admission": a.admission}
        for a in catalog.agents
    ]
    if args.format == "json":
        sys.stdout.write(json.dumps({"count": len(rows), "agents": rows}, indent=2) + "\n")
    else:
        for row in rows:
            sys.stdout.write(f"{row['id']}\t{row['admission']}\t{row['display_name']}\n")
    return 0


def _catalog_agent_show(args: argparse.Namespace) -> int:
    try:
        profile = load_agent_catalog().by_id(args.agent_id)
    except KeyError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    sys.stdout.write(json.dumps(profile.model_dump(mode="json"), indent=2) + "\n")
    return 0


def _catalog_provider_list(args: argparse.Namespace) -> int:
    catalog = load_provider_catalog()
    rows = [
        {
            "id": p.provider.id,
            "display_name": p.provider.display_name,
            "admission": p.admission,
        }
        for p in catalog.providers
    ]
    if args.format == "json":
        sys.stdout.write(json.dumps({"count": len(rows), "providers": rows}, indent=2) + "\n")
    else:
        for row in rows:
            sys.stdout.write(f"{row['id']}\t{row['admission']}\t{row['display_name']}\n")
    return 0


def _catalog_provider_show(args: argparse.Namespace) -> int:
    try:
        profile = load_provider_catalog().by_id(args.provider_id)
    except KeyError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    sys.stdout.write(json.dumps(profile.model_dump(mode="json"), indent=2) + "\n")
    return 0


def _catalog_model_list(args: argparse.Namespace) -> int:
    registry = load_model_registry()
    rows = [m.model_dump(mode="json") for m in registry.models]
    if args.format == "json":
        sys.stdout.write(json.dumps({"count": len(rows), "models": rows}, indent=2) + "\n")
    else:
        for m in registry.models:
            route = m.provider_route or "-"
            sys.stdout.write(f"{m.id}\t{route}\t{m.display_name}\n")
    return 0


def _catalog_model_show(args: argparse.Namespace) -> int:
    try:
        entry = load_model_registry().by_id(args.model_id)
    except KeyError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    sys.stdout.write(json.dumps(entry.model_dump(mode="json"), indent=2) + "\n")
    return 0


def _export_warehouse(args: argparse.Namespace) -> int:
    from bencheval.export import export_evidence

    try:
        output = export_evidence(
            Path(args.evidence),
            fmt=args.format,
            output_dir=Path(args.output),
        )
    except OSError as e:
        sys.stderr.write(f"error: cannot write export output {args.output}: {e}\n")
        return 1
    payload = {"format": args.format, "output": str(output.resolve())}
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _export_run_bundle(args: argparse.Namespace) -> int:
    from bencheval.run_bundle import RedactionMode, export_run_bundle

    try:
        archive = export_run_bundle(
            evidence_path=Path(args.evidence),
            output_dir=Path(args.output),
            raw_dir=args.raw_dir,
            redaction=cast("RedactionMode", args.redaction),
            compare_baseline=args.compare_baseline,
            compare_current=args.compare_current,
            compare_report_path=args.compare_report,
        )
    except OSError as e:
        sys.stderr.write(f"error: cannot write bundle output {args.output}: {e}\n")
        return 1
    payload = {
        "bundle_dir": str(Path(args.output).resolve()),
        "archive": str(archive.resolve()),
        "redaction": args.redaction,
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _proof_export(args: argparse.Namespace) -> int:
    from bencheval.proof_bundle import export_private_proof

    exported = export_private_proof(
        run_id=args.run_id,
        evidence_path=Path(args.evidence),
        artifacts_dir=Path(args.artifacts),
        manifest_path=Path(args.manifest),
        output_dir=Path(args.output),
        capture_dir=Path(args.capture_dir) if args.capture_dir is not None else None,
    )
    sys.stdout.write(
        json.dumps(
            {
                "proof_id": exported.proof_id,
                "root": str(exported.root),
                "classification": exported.classification,
                "classification_reason": exported.classification_reason,
            },
            indent=2,
        )
        + "\n",
    )
    return 0


def _proof_verify(args: argparse.Namespace) -> int:
    from bencheval.proof_bundle import inspect_private_proof

    proof = inspect_private_proof(Path(args.path), expected_proof_id=args.expected)
    sys.stdout.write(json.dumps({"proof_id": proof.proof_id, "ok": True}, indent=2) + "\n")
    return 0


def _proof_import(args: argparse.Namespace) -> int:
    from bencheval.proof_bundle import default_proofs_dir, import_private_proof

    installed = import_private_proof(
        Path(args.path),
        store_root=Path(args.store) if args.store is not None else default_proofs_dir(),
    )
    sys.stdout.write(json.dumps({"installed": str(installed)}, indent=2) + "\n")
    return 0


def _compare_run(args: argparse.Namespace) -> int:
    from bencheval.evidence_compare import (
        compare_evidence_runs,
        render_comparison_json,
        render_comparison_markdown,
    )
    from bencheval.model_compare import (
        compare_model_evidence,
        is_model_comparison_evidence,
        render_model_comparison_json,
        render_model_comparison_markdown,
    )
    from bencheval.pricing import load_pricing
    from bencheval.product_compare import (
        compare_product_evidence,
        render_product_comparison_json,
        render_product_comparison_markdown,
    )
    from bencheval.runtime_compare import (
        compare_runtime_evidence,
        is_dual_axis_comparison_drift,
        is_runtime_comparison_evidence,
        render_runtime_comparison_json,
        render_runtime_comparison_markdown,
    )

    try:
        baseline = read_evidence_jsonl(Path(args.baseline))
        current = read_evidence_jsonl(Path(args.current))
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        mode = getattr(args, "mode", "auto")
        pricing_arg = getattr(args, "pricing", None)
        fmt = "json" if args.format == "json" else "markdown"

        if mode == "product":
            pricing_sheet = load_pricing(pricing_arg) if pricing_arg is not None else None
            product_report = compare_product_evidence(
                baseline,
                current,
                pricing_sheet=pricing_sheet,
            )
            if fmt == "json":
                output_path.write_text(
                    render_product_comparison_json(product_report),
                    encoding="utf-8",
                )
            else:
                output_path.write_text(
                    render_product_comparison_markdown(product_report),
                    encoding="utf-8",
                )
            payload = {
                "mode": "product",
                "baseline": str(Path(args.baseline).resolve()),
                "current": str(Path(args.current).resolve()),
                "format": fmt,
                "output": str(output_path.resolve()),
                "interpretation_label": product_report.interpretation_label,
                "varied_axes": list(product_report.varied_axes),
                "pass_rate_delta": product_report.pass_rate_delta,
                "comparison_valid": product_report.validity.valid,
            }
            comparison_valid = product_report.validity.valid
        else:
            if is_dual_axis_comparison_drift(baseline, current):
                sys.stderr.write(
                    "error: dual-axis drift: hold either model_id or runtime_id constant "
                    "for comparison\n",
                )
                return 2

            use_runtime = is_runtime_comparison_evidence(baseline, current)
            use_model = not use_runtime and is_model_comparison_evidence(baseline, current)
            if use_model:
                model_report = compare_model_evidence(baseline, current)
                if fmt == "json":
                    output_path.write_text(
                        render_model_comparison_json(model_report),
                        encoding="utf-8",
                    )
                else:
                    output_path.write_text(
                        render_model_comparison_markdown(model_report),
                        encoding="utf-8",
                    )
                payload = {
                    "mode": "model",
                    "baseline": str(Path(args.baseline).resolve()),
                    "current": str(Path(args.current).resolve()),
                    "format": fmt,
                    "output": str(output_path.resolve()),
                    "interpretation_label": model_report.interpretation_label,
                    "pass_rate_delta": model_report.pass_rate_delta,
                    "comparison_valid": model_report.validity.valid,
                }
                comparison_valid = model_report.validity.valid
            elif use_runtime:
                runtime_report = compare_runtime_evidence(baseline, current)
                if fmt == "json":
                    output_path.write_text(
                        render_runtime_comparison_json(runtime_report),
                        encoding="utf-8",
                    )
                else:
                    output_path.write_text(
                        render_runtime_comparison_markdown(runtime_report),
                        encoding="utf-8",
                    )
                payload = {
                    "mode": "runtime",
                    "baseline": str(Path(args.baseline).resolve()),
                    "current": str(Path(args.current).resolve()),
                    "format": fmt,
                    "output": str(output_path.resolve()),
                    "interpretation_label": runtime_report.interpretation_label,
                    "pass_rate_delta": runtime_report.pass_rate_delta,
                    "comparison_valid": runtime_report.validity.valid,
                }
                comparison_valid = runtime_report.validity.valid
            else:
                report = compare_evidence_runs(baseline, current)
                if fmt == "json":
                    output_path.write_text(render_comparison_json(report), encoding="utf-8")
                else:
                    output_path.write_text(render_comparison_markdown(report), encoding="utf-8")
                payload = {
                    "mode": "legacy",
                    "baseline": str(Path(args.baseline).resolve()),
                    "current": str(Path(args.current).resolve()),
                    "format": fmt,
                    "output": str(output_path.resolve()),
                    "pass_rate_delta": report.pass_rate_delta,
                    "comparison_valid": report.comparison_valid,
                    "interpretation_label": report.interpretation_label,
                    "validity_reasons": list(report.validity_reasons),
                }
                comparison_valid = report.comparison_valid
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        # Pilot proof treats a zero exit as a successful comparison; invalid
        # model/runtime comparisons must not look green (F005).
        return 0 if comparison_valid else 1
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    except OSError as e:
        sys.stderr.write(f"error: cannot write comparison output {args.output}: {e}\n")
        return 1


def _report_generate(args: argparse.Namespace) -> int:
    from bencheval.pricing import load_pricing

    evidence_path = Path(args.evidence)
    output_path = Path(args.output)
    try:
        pricing_arg = getattr(args, "pricing", None)
        pricing_sheet = load_pricing(pricing_arg) if pricing_arg is not None else None
        records = read_evidence_jsonl(evidence_path)
        report_md = generate_evidence_report_with_runtime_panel(
            records,
            pricing_sheet=pricing_sheet,
        )
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report_md, encoding="utf-8")
    except OSError as e:
        sys.stderr.write(f"error: cannot write report output {output_path}: {e}\n")
        return 1
    payload = {
        "evidence": str(evidence_path.resolve()),
        "output": str(output_path.resolve()),
        "record_count": len(records),
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _resolve_optional_path(value: object) -> str | None:
    if value is None:
        return None
    return str(Path(str(value)).resolve())


_TERMINAL_RUN_STATUSES: frozenset[LiveRunStatus] = frozenset(
    {"completed", "passed", "failed", "archived"},
)


def _validate_register_artifact_paths(
    *,
    status: LiveRunStatus,
    evidence: Path | None,
    report: Path | None,
    bundle: Path | None,
    allow_missing: bool,
) -> str | None:
    if allow_missing:
        return None
    for label, path in (
        ("evidence", evidence),
        ("report", report),
        ("bundle", bundle),
    ):
        if path is None:
            continue
        resolved = path.resolve()
        if not resolved.is_file():
            return f"error: {label} path is not a regular file: {resolved}"
    if status in _TERMINAL_RUN_STATUSES and evidence is None:
        return "error: terminal status requires --evidence (or --allow-missing-artifacts for dev)"
    if status in _TERMINAL_RUN_STATUSES and evidence is not None:
        try:
            records = read_evidence_jsonl(evidence)
        except BenchEvalError as e:
            return f"error: evidence path is not valid EvidenceRecord JSONL: {e}"
        if not records:
            return "error: terminal status requires non-empty EvidenceRecord JSONL"
    return None


def _qualify_passed_registration(
    *,
    evidence: Path | None,
    benchmark: str | None,
    slice_id: str | None,
    run_id: str,
    model_id: str,
    runtime_id: str | None,
    allow_missing: bool,
) -> str | None:
    """Gate the proof-bearing ``passed`` status on live-proof-qualified evidence.

    ``passed`` claims the lane's evidence shows real native-harness execution;
    it is not a synonym for "the JSONL parsed". Non-passed lifecycle rows keep
    the permissive registration contract above.
    """
    if allow_missing:
        return (
            "error: --status passed requires real evidence; --allow-missing-artifacts is dev-only"
        )
    if not benchmark or not slice_id:
        return "error: --status passed requires explicit --benchmark and --slice"
    if evidence is None:
        return "error: --status passed requires --evidence"
    # Break circular promotion: only catalog-executable benchmarks may register
    # proof-bearing ``passed`` runs. Diagnostic evidence from a demoted
    # benchmark can never register passed — a human flips ``executable`` only
    # after reviewing qualified live evidence.
    try:
        entry = load_benchmark_catalog().by_id_or_alias(benchmark)
    except BenchEvalError as e:
        return f"error: passed registration benchmark lookup failed: {e}"
    if not entry.executable:
        return (
            "error: --status passed requires a catalog-executable benchmark; "
            f"{benchmark!r} is demoted (executable: false) and diagnostic evidence "
            "never registers passed"
        )
    try:
        qualification = qualify_lane(
            evidence,
            expected_instances=1,
            benchmark_id=benchmark,
            slice_id=slice_id,
            require_runtime=runtime_id is not None,
        )
    except BenchEvalError as e:
        return f"error: passed registration evidence failed to load: {e}"
    if not qualification.ok:
        reasons = "; ".join(qualification.reasons)
        return f"error: passed registration evidence is not live-proof qualified: {reasons}"
    if len(qualification.eligible_rows) < qualification.row_count:
        rejected = qualification.row_count - len(qualification.eligible_rows)
        return (
            f"error: passed registration evidence is not live-proof qualified: "
            f"{rejected}/{qualification.row_count} rows failed qualification"
        )
    mismatch = registration_identity_mismatch(
        qualification.eligible_rows,
        run_id=run_id,
        model_id=model_id,
        runtime_id=runtime_id,
    )
    if mismatch is not None:
        return f"error: passed registration identity mismatch: {mismatch}"
    contents = {
        row.adapter_metadata.get("producer_content_sha256") for row in qualification.eligible_rows
    }
    if any(not producer_content_ok(value) for value in contents) or len(contents) != 1:
        return (
            "error: passed registration requires one known producer_content_sha256 "
            "on every eligible row"
        )
    return None


def _evidence_register(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from bencheval.exceptions import LiveRunManifestError

    manifest_path = Path(args.manifest_path) if args.manifest_path else default_runs_manifest_path()
    host = args.host or socket.gethostname()
    allow_missing = bool(getattr(args, "allow_missing_artifacts", False))
    artifact_err = _validate_register_artifact_paths(
        status=cast("LiveRunStatus", args.status),
        evidence=args.evidence,
        report=args.report,
        bundle=args.bundle,
        allow_missing=allow_missing,
    )
    if artifact_err is not None:
        sys.stderr.write(f"{artifact_err}\n")
        return 1
    if args.status == "passed":
        passed_err = _qualify_passed_registration(
            evidence=args.evidence,
            benchmark=args.benchmark,
            slice_id=args.slice,
            run_id=args.run_id,
            model_id=args.model,
            runtime_id=args.runtime,
            allow_missing=allow_missing,
        )
        if passed_err is not None:
            sys.stderr.write(f"{passed_err}\n")
            return 1
    try:
        record = LiveRunRecord(
            run_id=args.run_id,
            host=host,
            benchmark=args.benchmark,
            slice_id=args.slice,
            runtime=args.runtime,
            model_id=args.model,
            evidence_path=_resolve_optional_path(args.evidence),
            report_path=_resolve_optional_path(args.report),
            bundle_path=_resolve_optional_path(args.bundle),
            status=args.status,
            notes=args.notes or "",
            generated_at=datetime.now(tz=UTC),
        )
        target = append_live_run(manifest_path, record)
    except (LiveRunManifestError, ValidationError, ValueError, OSError) as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    payload = {
        "schema_version": record.schema_version,
        "run_id": record.run_id,
        "host": record.host,
        "benchmark": record.benchmark,
        "slice_id": record.slice_id,
        "runtime": record.runtime,
        "model_id": record.model_id,
        "status": record.status,
        "manifest_path": str(target.resolve()),
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _evidence_list(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest_path) if args.manifest_path else default_runs_manifest_path()
    if not args.current:
        sys.stderr.write("error: evidence list requires --current\n")
        return 2
    try:
        rows = read_live_run_projections(manifest_path)
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        if args.manifest_path is None and not manifest_path.exists():
            from bencheval.paths import legacy_bundled_results_root

            legacy_root = legacy_bundled_results_root()
            if legacy_root is not None:
                legacy_manifest = legacy_root / "manifests" / "runs.jsonl"
                if legacy_manifest.is_file():
                    sys.stderr.write(
                        "hint: found pre-existing wheel-bundled results under "
                        f"{legacy_root}; inspect with --manifest-path {legacy_manifest} "
                        f"or migrate them into {manifest_path.parent.parent}\n",
                    )
        return 1
    payload = [
        {
            "run_id": row.run_id,
            "model_id": row.model_id,
            "host": row.host,
            "status": row.status,
            "benchmark": row.benchmark,
            "slice_id": row.slice_id,
            "runtime": row.runtime,
            "evidence_path": row.evidence_path,
            "report_path": row.report_path,
            "bundle_path": row.bundle_path,
            "notes": row.notes,
            "event_count": row.event_count,
            "first_generated_at": row.first_generated_at.isoformat(),
            "last_generated_at": row.last_generated_at.isoformat(),
        }
        for row in rows
    ]
    sys.stdout.write(json.dumps({"count": len(payload), "runs": payload}, indent=2) + "\n")
    return 0


def _study_validate(args: argparse.Namespace) -> int:
    from bencheval.exposure_report import resolve_study_reference, validate_exposure_study

    payload = validate_exposure_study(resolve_study_reference(args.study))
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _study_report(args: argparse.Namespace) -> int:
    from bencheval.exposure_report import (
        build_exposure_report,
        render_exposure,
        resolve_study_reference,
        write_exposure_report,
        write_proof_backed_exposure_report,
    )
    from bencheval.exposure_study import load_exposure_study

    evidence_inputs = (args.canonical_evidence, args.candidate_evidence)
    proof_inputs = (args.canonical_proof, args.candidate_proof)
    use_evidence = all(value is not None for value in evidence_inputs)
    use_proof = all(value is not None for value in proof_inputs)
    if use_evidence == use_proof or (any(evidence_inputs) and any(proof_inputs)):
        raise BenchEvalError(
            "study report needs exactly one input pair: "
            "--canonical-evidence/--candidate-evidence or --canonical-proof/--candidate-proof",
        )
    analysis = "declared" if args.analysis == "declared" else "raw_only"
    fmt = "json" if args.format == "json" else "markdown"
    study = load_exposure_study(resolve_study_reference(args.study))
    selection = _optional_selection(args)
    if use_proof:
        if args.output is None or args.lock_output is None:
            raise BenchEvalError("proof-backed study report requires --output and --lock-output")
        built = write_proof_backed_exposure_report(
            study,
            canonical_proof=Path(args.canonical_proof),
            candidate_proof=Path(args.candidate_proof),
            analysis=analysis,
            output=Path(args.output),
            lock_output=Path(args.lock_output),
            fmt=fmt,
            selection=selection,
        )
        payload = {
            "study_id": study.id,
            "analysis_mode": built.report.payload["analysis_mode"],
            "report_sha256": built.report_sha256,
            "lock_sha256": built.lock_sha256,
            "output": str(Path(args.output).resolve()),
            "lock_output": str(Path(args.lock_output).resolve()),
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0
    if args.lock_output is not None:
        raise BenchEvalError("--lock-output requires proof-backed inputs")
    report = build_exposure_report(
        study,
        canonical=read_evidence_jsonl(Path(args.canonical_evidence)),
        candidate=read_evidence_jsonl(Path(args.candidate_evidence)),
        analysis=analysis,
        selection=selection,
    )
    if args.output is None:
        sys.stdout.write(render_exposure(report, fmt))
        return 0
    write_exposure_report(report, output=Path(args.output), fmt=fmt)
    payload = {
        "study_id": study.id,
        "analysis_mode": report.payload["analysis_mode"],
        "report_sha256": report.sha256,
        "output": str(Path(args.output).resolve()),
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _study_verify(args: argparse.Namespace) -> int:
    from bencheval.exposure_report import resolve_study_reference, verify_exposure_study_lock
    from bencheval.exposure_study import load_exposure_study

    study = (
        load_exposure_study(resolve_study_reference(args.study)) if args.study is not None else None
    )
    payload = verify_exposure_study_lock(
        study,
        lock_path=Path(args.lock),
        canonical_proof=Path(args.canonical_proof),
        candidate_proof=Path(args.candidate_proof),
        output=Path(args.output) if args.output is not None else None,
        fmt="json" if args.format == "json" else "markdown",
        selection=_optional_selection(args),
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _study_protocol(args: argparse.Namespace) -> int:
    from bencheval.exposure_protocol import write_protocol_record

    record = write_protocol_record(
        args.protocol,
        blocking_seed=args.blocking_seed,
        output=Path(args.output),
    )
    sys.stdout.write(
        json.dumps(
            {
                "protocol_id": record["protocol_id"],
                "manifest_sha256": record["manifest_sha256"],
                "blocks": len(record["partition"]),  # type: ignore[arg-type]
                "output": str(Path(args.output)),
            },
            indent=2,
        )
        + "\n"
    )
    return 0


def _study_protocol_verify(args: argparse.Namespace) -> int:
    from bencheval.exposure_protocol import verify_protocol_lock

    payload = verify_protocol_lock(
        lock_path=Path(args.lock),
        proofs_dir=Path(args.proofs),
        output=Path(args.output) if args.output is not None else None,
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _optional_selection(args: argparse.Namespace) -> ExposureSelection | None:
    from bencheval.exposure_selection import load_exposure_selection

    value = getattr(args, "selection", None)
    return load_exposure_selection(Path(value)) if value is not None else None


def _study_select(args: argparse.Namespace) -> int:
    from bencheval.exposure_report import resolve_study_reference
    from bencheval.exposure_selection import (
        exposure_selection_sha256,
        materialize_exposure_selection,
        write_selection_outputs,
    )
    from bencheval.exposure_study import default_studies_dir, load_exposure_study
    from bencheval.slice_manifest import default_slices_dir

    study = load_exposure_study(resolve_study_reference(args.study))
    selection = materialize_exposure_selection(study)
    slices_dir = Path(args.slices_dir) if args.slices_dir is not None else default_slices_dir()
    record = (
        Path(args.record)
        if args.record is not None
        else default_studies_dir() / f"{study.id}.selection.json"
    )
    written = write_selection_outputs(
        selection,
        slices_dir=slices_dir,
        record_path=record,
        max_total_cost_usd=args.max_total_cost_usd,
    )
    payload = {
        "study_id": study.id,
        "selection_sha256": exposure_selection_sha256(selection),
        "seed": selection.seed,
        "canonical": {
            "slice_id": selection.canonical.slice_id,
            "benchmark_version": selection.canonical.benchmark_version,
            "counts": {k: v.count for k, v in selection.canonical.strata.items()},
        },
        "candidate": {
            "slice_id": selection.candidate.slice_id,
            "benchmark_version": selection.candidate.benchmark_version,
            "counts": {k: v.count for k, v in selection.candidate.strata.items()},
        },
        "written": [str(path) for path in written],
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _ui_run(args: argparse.Namespace) -> int:
    from bencheval.ui.app import run_console

    try:
        run_console(port=args.port, open_browser=not args.no_open)
    except KeyboardInterrupt:
        return 0
    return 0


def _prepare_variant_output_dir(path: Path) -> Path:
    out_dir = Path(path)
    if out_dir.is_symlink():
        raise BenchEvalError(f"output_dir must not be a symlink: {out_dir}")
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise BenchEvalError(f"output_dir already exists and is not empty: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _run_mcqa_variant_cli(
    args: argparse.Namespace,
    *,
    bench_name: str,
    arms_requested: tuple[str, ...],
    eval_fn,
    summarize_fn,
    instance_ids: tuple[str, ...] | None,
) -> dict[str, object]:
    out_dir = _prepare_variant_output_dir(Path(args.output_dir))
    repo_root = Path.cwd()
    by_arm = {}
    for arm in arms_requested:
        run_id = new_run_id()
        evidence_path = out_dir / f"{arm}.evidence.jsonl"
        artifacts_dir = out_dir / f"artifacts-{arm}"
        by_arm[arm] = eval_fn(
            arm=arm,
            instance_ids=instance_ids,
            output_path=evidence_path,
            artifacts_dir=artifacts_dir,
            repo_root=repo_root,
            run_id=run_id,
        )
    summary = summarize_fn(
        canonical_records=by_arm.get("canonical", ()),
        optperm_records=by_arm.get("optperm-v2"),
        nota_records=by_arm.get("nota-v2"),
    )
    payload: dict[str, object] = {
        "benchmark": bench_name,
        "model_id": args.model,
        "provider_id": args.provider,
        "seed": args.seed,
        "max_workers": args.max_workers,
        "arms": list(arms_requested),
        "summary": summary,
        "output_dir": str(out_dir.resolve()),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return payload


def _variant_cybermetric(args: argparse.Namespace) -> int:
    from bencheval.cybermetric_adapter import (
        cybermetric_identity_for,
        load_pinned_cybermetric_dataset,
        verify_attribution_files,
        verify_cybermetric_dataset,
    )
    from bencheval.cybermetric_variants import (
        CybermetricVariantKind,
        run_cybermetric_variant_eval,
        stratified_cybermetric_sample,
        summarize_cybermetric_variants,
    )

    ident = cybermetric_identity_for()
    if args.dataset_path is not None:
        ds_path = Path(args.dataset_path)
        dataset = verify_cybermetric_dataset(ds_path, identity=ident)
        attribution = verify_attribution_files(ds_path.parent)
    else:
        dataset, attribution = load_pinned_cybermetric_dataset(ident)

    sample_ids = (
        stratified_cybermetric_sample(dataset, count=args.sample_size, seed=args.seed)
        if args.sample_size is not None
        else None
    )
    arms: tuple[CybermetricVariantKind, ...] = (
        ("canonical", "optperm-v2", "nota-v2") if args.variant == "all" else (args.variant,)
    )
    payload = _run_mcqa_variant_cli(
        args,
        bench_name="cybermetric-500",
        arms_requested=arms,
        eval_fn=lambda *, arm, instance_ids, output_path, artifacts_dir, repo_root, run_id: (
            run_cybermetric_variant_eval(
                dataset=dataset,
                attribution=attribution,
                variant_kind=arm,
                model_id=args.model,
                provider_id=args.provider,
                instance_ids=instance_ids,
                seed=args.seed,
                output_path=output_path,
                artifacts_dir=artifacts_dir,
                repo_root=repo_root,
                run_id=run_id,
                timeout_sec=args.timeout_sec,
                max_workers=args.max_workers,
            )
        ),
        summarize_fn=summarize_cybermetric_variants,
        instance_ids=sample_ids,
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _variant_gpqa(args: argparse.Namespace) -> int:
    from bencheval.cybermetric_variants import CybermetricVariantKind
    from bencheval.gpqa_variants import (
        load_gpqa_diamond_dataset,
        run_gpqa_variant_eval,
        stratified_gpqa_sample,
        summarize_gpqa_variants,
    )

    csv_path = Path(args.csv_path) if args.csv_path is not None else None
    dataset = load_gpqa_diamond_dataset(csv_path, seed=args.seed)
    sample_ids = (
        stratified_gpqa_sample(dataset, count=args.sample_size, seed=args.seed)
        if args.sample_size is not None
        else None
    )
    arms: tuple[CybermetricVariantKind, ...] = (
        ("canonical", "optperm-v2", "nota-v2") if args.variant == "all" else (args.variant,)
    )
    payload = _run_mcqa_variant_cli(
        args,
        bench_name="gpqa-diamond",
        arms_requested=arms,
        eval_fn=lambda *, arm, instance_ids, output_path, artifacts_dir, repo_root, run_id: (
            run_gpqa_variant_eval(
                dataset=dataset,
                variant_kind=arm,
                model_id=args.model,
                provider_id=args.provider,
                instance_ids=instance_ids,
                seed=args.seed,
                output_path=output_path,
                artifacts_dir=artifacts_dir,
                repo_root=repo_root,
                run_id=run_id,
                timeout_sec=args.timeout_sec,
                max_workers=args.max_workers,
            )
        ),
        summarize_fn=summarize_gpqa_variants,
        instance_ids=sample_ids,
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _parse_bfcl_instance_ids(raw: str | None) -> tuple[str, ...]:
    if raw is None:
        return ()
    text = raw.strip()
    if text.startswith("@"):
        file_text = Path(text[1:]).read_text(encoding="utf-8")
        if file_text.lstrip().startswith("["):
            loaded = json.loads(file_text)
            if not isinstance(loaded, list):
                raise BenchEvalError("JSON instance id file must contain a list")
            return tuple(str(item).strip() for item in loaded if str(item).strip())
        return tuple(
            tok.strip() for tok in file_text.replace(",", "\n").splitlines() if tok.strip()
        )
    return tuple(tok.strip() for tok in text.split(",") if tok.strip())


def _variant_bfcl(args: argparse.Namespace) -> int:
    from bencheval.bfcl_variants import (
        load_param_reinst_recipes,
        run_bfcl_variant_eval,
        summarize_bfcl_variants,
        validate_bfcl_canonical_baseline,
    )
    from bencheval.model_binding import resolve_model_binding

    recipes_path = Path(args.recipes_path) if args.recipes_path is not None else None
    instance_ids = _parse_bfcl_instance_ids(args.instance_ids)
    if not instance_ids:
        if args.variant in ("bfcl-param-reinst-v1", "bfcl-param-reinst-alias-v1"):
            instance_ids = tuple(r.id for r in load_param_reinst_recipes(recipes_path))
        else:
            raise BenchEvalError(f"--instance-ids is required for BFCL variant {args.variant!r}")
    canon_records = None
    if args.canonical_evidence is not None:
        canon_records = read_evidence_jsonl(Path(args.canonical_evidence))
        binding = resolve_model_binding(args.model, provider_id=args.provider)
        bfcl_registry_id = binding.bfcl.registry_id if binding.bfcl is not None else args.model
        validate_bfcl_canonical_baseline(
            canon_records,
            model_id=args.model,
            provider_id=args.provider,
            expected_instance_ids=instance_ids,
            api_model=binding.api_model,
            bfcl_registry_id=bfcl_registry_id,
        )
    out_dir = _prepare_variant_output_dir(Path(args.output_dir))
    evidence_path = out_dir / f"{args.variant}.evidence.jsonl"
    artifacts_dir = out_dir / "artifacts"
    records = run_bfcl_variant_eval(
        variant_kind=args.variant,
        model_id=args.model,
        provider_id=args.provider,
        instance_ids=instance_ids,
        output_path=evidence_path,
        artifacts_dir=artifacts_dir,
        repo_root=Path.cwd(),
        run_id=new_run_id(),
        seed=args.seed,
        num_threads=args.num_threads,
        recipes_path=recipes_path,
    )
    eligible = [r for r in records if r.counts_toward_pass_at_k is not False]
    passed = sum(1 for r in eligible if r.primary_pass)
    comparison = (
        summarize_bfcl_variants(canonical_records=canon_records, variant_records=records)
        if canon_records is not None
        else None
    )
    payload: dict[str, object] = {
        "variant": args.variant,
        "model_id": args.model,
        "provider_id": args.provider,
        "seed": args.seed,
        "total": len(records),
        "eligible": len(eligible),
        "passed": passed,
        "evidence_path": str(evidence_path.resolve()),
        "comparison": comparison,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 0


def _variant_tb_mutate(args: argparse.Namespace) -> int:
    from bencheval.tb_variants import mutate_harbor_task

    allowed = (
        tuple(h.strip() for h in args.allowed_hosts.split(",") if h.strip())
        if args.allowed_hosts
        else ()
    )
    no_proxy = (
        tuple(h.strip() for h in args.no_proxy_hosts.split(",") if h.strip())
        if args.no_proxy_hosts
        else ()
    )
    manifest = mutate_harbor_task(
        Path(args.task_dir),
        Path(args.output_dir),
        task_kind=args.task_kind,
        seed=args.seed,
        harden_verifier=args.harden_verifier,
        use_prebuilt_base=args.use_prebuilt_base,
        python_base_image=args.python_base_image,
        allowed_hosts=allowed,
        no_proxy_hosts=no_proxy,
    )
    sys.stdout.write(json.dumps(manifest.to_dict(), indent=2) + "\n")
    return 0


def _variant_swe_mutate(args: argparse.Namespace) -> int:
    from bencheval.swebench_variants import materialize_swe_alpha_variant

    symbols = tuple(s.strip() for s in args.symbols.split(",") if s.strip())
    gold_patch = Path(args.gold_patch).read_text(encoding="utf-8")
    test_patch = Path(args.test_patch).read_text(encoding="utf-8")
    problem_statement = (
        Path(args.problem_statement).read_text(encoding="utf-8")
        if args.problem_statement is not None
        else ""
    )
    manifest = materialize_swe_alpha_variant(
        repo_dir=Path(args.repo_dir),
        output_dir=Path(args.output_dir),
        instance_id=args.instance_id,
        repo_name=args.repo_name,
        symbols=symbols,
        gold_patch=gold_patch,
        test_patch=test_patch,
        problem_statement=problem_statement,
        seed=args.seed,
        squash_git_history=not args.no_squash_git,
    )
    sys.stdout.write(json.dumps(manifest.to_dict(), indent=2) + "\n")
    return 0


def _add_benchmark_list_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--category", choices=get_args(BenchmarkCategory), default=None)
    parser.add_argument("--tier", choices=get_args(BenchmarkTier), default=None)
    parser.add_argument("--status", choices=get_args(BenchmarkAdapterStatus), default=None)
    parser.add_argument(
        "--execution-support",
        dest="execution_support",
        choices=("executable_adapter", "manifest_only", "metadata_only", "all"),
        default="executable_adapter",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bencheval",
        description=(
            "benchmark → (runtime|agent)? → model → evidence. "
            "Providers bind models (bytellm | ollama-cloud)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    list_cmd = sub.add_parser("list", help="List runnable benchmarks")
    _add_benchmark_list_flags(list_cmd)
    list_cmd.set_defaults(handler=_list_benchmarks)

    # Compat alias used by production gate / existing tests.
    benchmark = sub.add_parser("benchmark", help="Benchmark catalog (compat)")
    benchmark_sub = benchmark.add_subparsers(dest="benchmark_command", required=True)
    bl = benchmark_sub.add_parser("list", help="List benchmarks")
    _add_benchmark_list_flags(bl)
    bl.set_defaults(handler=_list_benchmarks)
    bs = benchmark_sub.add_parser("show", help="Show one benchmark")
    bs.add_argument("benchmark_id")
    bs.set_defaults(handler=_catalog_benchmark_show)

    run = sub.add_parser("run", help="Plan then optionally execute a benchmark slice")
    run.add_argument("target", help="<benchmark>/<slice>")
    run.add_argument("--model", required=True)
    run.add_argument("--runtime", default=None)
    run.add_argument("--agent", default=None)
    run.add_argument(
        "--provider",
        default=None,
        help=(
            "Provider route; defaults to the model's declared provider_route "
            f"(or {DEFAULT_PROVIDER_ID!r} for unrouted rows) and must match it"
        ),
    )
    run.add_argument("--dry-run", action="store_true")
    run.add_argument(
        "--diagnostic",
        action="store_true",
        help=(
            "Opt in to executing a demoted (non-executable) benchmark that still "
            "has a wired adapter; evidence is labeled 'diagnostic' and can never "
            "register passed"
        ),
    )
    run.add_argument("-y", "--yes", action="store_true", help="Skip continue prompt")
    run.add_argument("--output", default=None)
    run.add_argument("--artifacts-dir", default=None)
    run.set_defaults(handler=_run_command)

    doctor = sub.add_parser("doctor", help="Preflight checks")
    doctor.add_argument(
        "target",
        nargs="?",
        default=None,
        help="<benchmark>[/<slice>]: preflight the same resolved selection `run` plans",
    )
    doctor.add_argument("--backend", choices=("inspect", "harbor"), default=None)
    doctor.add_argument("--profile", choices=("E0", "E1", "E2", "E3", "E4", "pilot"), default=None)
    doctor.add_argument("--model", default=None)
    doctor.add_argument("--runtime", default=None)
    doctor.add_argument("--agent", default=None)
    doctor.add_argument("--provider", default=None)
    doctor.add_argument("--diagnostic", action="store_true")
    doctor.set_defaults(handler=_doctor_run)

    catalog = sub.add_parser("catalog", help="Discover benchmarks/runtimes/agents/models/providers")
    catalog_sub = catalog.add_subparsers(dest="catalog_group", required=True)

    cb = catalog_sub.add_parser("benchmark")
    cb_sub = cb.add_subparsers(dest="catalog_command", required=True)
    cbl = cb_sub.add_parser("list")
    _add_benchmark_list_flags(cbl)
    cbl.set_defaults(handler=_catalog_benchmark_list)
    cbs = cb_sub.add_parser("show")
    cbs.add_argument("benchmark_id")
    cbs.set_defaults(handler=_catalog_benchmark_show)

    cr = catalog_sub.add_parser("runtime")
    cr_sub = cr.add_subparsers(dest="catalog_command", required=True)
    crl = cr_sub.add_parser("list")
    crl.add_argument("--format", choices=("text", "json"), default="text")
    crl.set_defaults(handler=_catalog_runtime_list)
    crs = cr_sub.add_parser("show")
    crs.add_argument("runtime_id")
    crs.set_defaults(handler=_catalog_runtime_show)

    ca = catalog_sub.add_parser("agent")
    ca_sub = ca.add_subparsers(dest="catalog_command", required=True)
    cal = ca_sub.add_parser("list")
    cal.add_argument("--format", choices=("text", "json"), default="text")
    cal.set_defaults(handler=_catalog_agent_list)
    cas = ca_sub.add_parser("show")
    cas.add_argument("agent_id")
    cas.set_defaults(handler=_catalog_agent_show)

    cp = catalog_sub.add_parser("provider")
    cp_sub = cp.add_subparsers(dest="catalog_command", required=True)
    cpl = cp_sub.add_parser("list")
    cpl.add_argument("--format", choices=("text", "json"), default="text")
    cpl.set_defaults(handler=_catalog_provider_list)
    cps = cp_sub.add_parser("show")
    cps.add_argument("provider_id")
    cps.set_defaults(handler=_catalog_provider_show)

    cm = catalog_sub.add_parser("model")
    cm_sub = cm.add_subparsers(dest="catalog_command", required=True)
    cml = cm_sub.add_parser("list")
    cml.add_argument("--format", choices=("text", "json"), default="text")
    cml.set_defaults(handler=_catalog_model_list)
    cms = cm_sub.add_parser("show")
    cms.add_argument("model_id")
    cms.set_defaults(handler=_catalog_model_show)

    report = sub.add_parser("report", help="Generate markdown report from evidence JSONL")
    report.add_argument("evidence")
    report.add_argument("--output", required=True)
    report.add_argument("--pricing", type=Path, default=None, help="Optional dated pricing YAML")
    report.set_defaults(handler=_report_generate)

    compare = sub.add_parser("compare", help="Compare two evidence JSONL files")
    compare.add_argument("baseline")
    compare.add_argument("current")
    compare.add_argument("--output", required=True)
    compare.add_argument("--format", choices=("markdown", "json", "md"), default="markdown")
    compare.add_argument(
        "--mode",
        choices=("auto", "product"),
        default="auto",
        help="Comparison mode: auto (single-axis strict) or product (cross-stack)",
    )
    compare.add_argument("--pricing", type=Path, default=None, help="Optional dated pricing YAML")
    compare.set_defaults(handler=_compare_run)

    export = sub.add_parser("export", help="Export evidence to warehouse tables")
    export.add_argument("evidence")
    export.add_argument("--format", choices=("parquet", "duckdb"), default="parquet")
    export.add_argument("--output", required=True)
    export.set_defaults(handler=_export_warehouse)

    export_run = sub.add_parser("export-run", help="Export a redacted run bundle")
    export_run.add_argument("--evidence", required=True)
    export_run.add_argument("--output", required=True)
    export_run.add_argument("--raw-dir", default=None, type=Path)
    export_run.add_argument(
        "--redaction",
        choices=("public", "private"),
        default="private",
    )
    export_run.add_argument("--compare-baseline", default=None, type=Path)
    export_run.add_argument("--compare-current", default=None, type=Path)
    export_run.add_argument("--compare-report", default=None, type=Path)
    export_run.set_defaults(handler=_export_run_bundle)

    proof = sub.add_parser("proof", help="Export, verify, or import a private proof")
    proof_sub = proof.add_subparsers(dest="proof_command", required=True)
    proof_export = proof_sub.add_parser("export", help="Export a private_proof_v1 directory")
    proof_export.add_argument("--run-id", required=True)
    proof_export.add_argument("--evidence", required=True)
    proof_export.add_argument("--artifacts", required=True)
    proof_export.add_argument("--manifest", required=True)
    proof_export.add_argument("--output", required=True)
    proof_export.add_argument("--capture-dir", default=None)
    proof_export.set_defaults(handler=_proof_export)
    proof_verify = proof_sub.add_parser("verify", help="Verify a private_proof_v1 directory")
    proof_verify.add_argument("path")
    proof_verify.add_argument("--expected", default=None)
    proof_verify.set_defaults(handler=_proof_verify)
    proof_import = proof_sub.add_parser("import", help="Verify and install a private proof")
    proof_import.add_argument("path")
    proof_import.add_argument("--store", default=None)
    proof_import.set_defaults(handler=_proof_import)

    evidence = sub.add_parser("evidence", help="Evidence helpers")
    evidence_sub = evidence.add_subparsers(dest="evidence_command", required=True)
    register = evidence_sub.add_parser("register", help="Append a live-run manifest row")
    register.add_argument("--run-id", required=True)
    register.add_argument("--benchmark", default=None)
    register.add_argument("--slice", default=None)
    register.add_argument("--runtime", default=None)
    register.add_argument("--model", required=True)
    register.add_argument("--status", required=True, choices=get_args(LiveRunStatus))
    register.add_argument("--evidence", default=None, type=Path)
    register.add_argument("--report", default=None, type=Path)
    register.add_argument("--bundle", default=None, type=Path)
    register.add_argument("--notes", default=None)
    register.add_argument("--host", default=None)
    register.add_argument("--manifest-path", default=None)
    register.add_argument("--allow-missing-artifacts", action="store_true")
    register.set_defaults(handler=_evidence_register)
    evidence_list = evidence_sub.add_parser(
        "list",
        help="List live-run current state from the validated history",
    )
    evidence_list.add_argument("--current", action="store_true")
    evidence_list.add_argument("--manifest-path", default=None)
    evidence_list.set_defaults(handler=_evidence_list)

    study = sub.add_parser("study", help="Validate or report a read-only exposure study")
    study_sub = study.add_subparsers(dest="study_command", required=True)
    study_validate = study_sub.add_parser("validate", help="Validate a study manifest")
    study_validate.add_argument("study", help="study id under config/studies or a YAML path")
    study_validate.set_defaults(handler=_study_validate)
    study_report = study_sub.add_parser(
        "report",
        help="Validate two native evidence populations and render the study report",
    )
    study_report.add_argument("study", help="study id under config/studies or a YAML path")
    study_report.add_argument("--canonical-evidence", default=None)
    study_report.add_argument("--candidate-evidence", default=None)
    study_report.add_argument("--canonical-proof", default=None)
    study_report.add_argument("--candidate-proof", default=None)
    study_report.add_argument("--analysis", choices=("raw-only", "declared"), default="raw-only")
    study_report.add_argument(
        "--selection",
        default=None,
        help="exposure-selection-v1 record; required for declared analysis",
    )
    study_report.add_argument("--format", choices=("json", "markdown"), default="json")
    study_report.add_argument("--output", default=None, help="exclusive output path")
    study_report.add_argument(
        "--lock-output",
        default=None,
        help="exclusive exposure-study-lock-v1 path (proof-backed inputs only)",
    )
    study_report.set_defaults(handler=_study_report)
    study_verify = study_sub.add_parser(
        "verify",
        help="Reproduce a locked study report from copied private proofs",
    )
    study_verify.add_argument(
        "study",
        nargs="?",
        default=None,
        help="optional study id or YAML path; must match the definition retained in the lock",
    )
    study_verify.add_argument("--canonical-proof", required=True)
    study_verify.add_argument("--candidate-proof", required=True)
    study_verify.add_argument("--lock", required=True)
    study_verify.add_argument("--format", choices=("json", "markdown"), default="json")
    study_verify.add_argument(
        "--selection",
        default=None,
        help="optional exposure-selection-v1 record; must match the one retained in the lock",
    )
    study_verify.add_argument(
        "--output", default=None, help="exclusive path for the reproduced report"
    )
    study_verify.set_defaults(handler=_study_verify)
    study_protocol = study_sub.add_parser(
        "protocol",
        help="Freeze a repeat protocol: block partition, balanced schedule, and record",
    )
    study_protocol.add_argument("protocol", help="defined repeat protocol id")
    study_protocol.add_argument("--blocking-seed", required=True)
    study_protocol.add_argument("--output", required=True, help="exclusive record path")
    study_protocol.set_defaults(handler=_study_protocol)
    study_protocol_verify = study_sub.add_parser(
        "protocol-verify",
        help="Reproduce a locked protocol report from one copied proof per run",
    )
    study_protocol_verify.add_argument("--lock", required=True)
    study_protocol_verify.add_argument("--proofs", required=True, help="directory of run proofs")
    study_protocol_verify.add_argument(
        "--output", default=None, help="exclusive reproduced-report path"
    )
    study_protocol_verify.set_defaults(handler=_study_protocol_verify)

    study_select = study_sub.add_parser(
        "select",
        help="Materialize the study's sha256_rank_v1 population into exact-id slices",
    )
    study_select.add_argument("study", help="study id under config/studies or a YAML path")
    study_select.add_argument("--slices-dir", default=None, help="defaults to config/slices")
    study_select.add_argument(
        "--record", default=None, help="defaults to config/studies/<study>.selection.json"
    )
    study_select.add_argument("--max-total-cost-usd", type=int, default=10)
    study_select.set_defaults(handler=_study_select)

    console = sub.add_parser("ui", help="Start the loopback-only operator console")
    console.add_argument("--port", type=int, default=8090)
    console.add_argument("--no-open", action="store_true", help="Do not open the browser")
    console.set_defaults(handler=_ui_run)

    variant = sub.add_parser("variant", help="Run diagnostic anti-pollution benchmark variants")
    variant_sub = variant.add_subparsers(dest="variant_command", required=True)

    v_cm = variant_sub.add_parser("cybermetric", help="Run CyberMetric-500 variants")
    v_cm.add_argument(
        "--variant",
        choices=("canonical", "optperm-v2", "nota-v2", "all"),
        default="all",
    )
    v_cm.add_argument("--model", required=True)
    v_cm.add_argument("--provider", default=DEFAULT_PROVIDER_ID)
    v_cm.add_argument("--seed", default="m-ap1-v1")
    v_cm.add_argument("--sample-size", type=int, default=None)
    v_cm.add_argument("--max-workers", type=int, default=16)
    v_cm.add_argument("--timeout-sec", type=float, default=180.0)
    v_cm.add_argument("--output-dir", required=True)
    v_cm.add_argument("--dataset-path", default=None)
    v_cm.set_defaults(handler=_variant_cybermetric)

    v_gpqa = variant_sub.add_parser("gpqa", help="Run GPQA Diamond variants")
    v_gpqa.add_argument(
        "--variant",
        choices=("canonical", "optperm-v2", "nota-v2", "all"),
        default="all",
    )
    v_gpqa.add_argument("--model", required=True)
    v_gpqa.add_argument("--provider", default=DEFAULT_PROVIDER_ID)
    v_gpqa.add_argument("--seed", default="m-ap1-gpqa-v1")
    v_gpqa.add_argument("--sample-size", type=int, default=None)
    v_gpqa.add_argument("--max-workers", type=int, default=16)
    v_gpqa.add_argument("--timeout-sec", type=float, default=180.0)
    v_gpqa.add_argument("--output-dir", required=True)
    v_gpqa.add_argument("--csv-path", default=None)
    v_gpqa.set_defaults(handler=_variant_gpqa)

    v_bfcl = variant_sub.add_parser("bfcl", help="Run BFCL v4 anti-memorization variants")
    v_bfcl.add_argument(
        "--variant",
        choices=(
            "canonical",
            "bfcl-tool-alias-v1",
            "bfcl-param-reinst-v1",
            "bfcl-param-reinst-alias-v1",
            "bfcl-tool-order-v1",
            "bfcl-param-key-alias-v1",
            "bfcl-schema-alias-v1",
            "bfcl-tool-absent-v1",
            "live",
        ),
        required=True,
    )
    v_bfcl.add_argument("--model", required=True)
    v_bfcl.add_argument("--provider", default=DEFAULT_PROVIDER_ID)
    v_bfcl.add_argument("--seed", default="m-ap1-bfcl-v1")
    v_bfcl.add_argument("--instance-ids", default=None)
    v_bfcl.add_argument("--recipes-path", default=None)
    v_bfcl.add_argument("--num-threads", type=int, default=16)
    v_bfcl.add_argument("--output-dir", required=True)
    v_bfcl.add_argument("--canonical-evidence", default=None)
    v_bfcl.set_defaults(handler=_variant_bfcl)

    v_tb = variant_sub.add_parser("tb-mutate", help="Mutate and harden a Harbor TB task")
    v_tb.add_argument("--task-dir", required=True)
    v_tb.add_argument("--output-dir", required=True)
    v_tb.add_argument("--task-kind", default=None)
    v_tb.add_argument("--seed", default="m-ap1-tb-v1")
    v_tb.add_argument("--allowed-hosts", default=None)
    v_tb.add_argument("--no-proxy-hosts", default=None)
    v_tb.add_argument(
        "--harden-verifier",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    v_tb.add_argument("--use-prebuilt-base", action="store_true")
    v_tb.add_argument("--python-base-image", default=None)
    v_tb.set_defaults(handler=_variant_tb_mutate)

    v_swe = variant_sub.add_parser(
        "swe-mutate", help="Alpha-rename and scrub a SWE-bench repository snapshot"
    )
    v_swe.add_argument("--repo-dir", required=True)
    v_swe.add_argument("--output-dir", required=True)
    v_swe.add_argument("--instance-id", required=True)
    v_swe.add_argument("--repo-name", required=True)
    v_swe.add_argument("--symbols", required=True, help="Comma-separated Python identifiers")
    v_swe.add_argument("--gold-patch", required=True)
    v_swe.add_argument("--test-patch", required=True)
    v_swe.add_argument("--problem-statement", default=None)
    v_swe.add_argument("--seed", default="m-ap1-swe-v1")
    v_swe.add_argument("--no-squash-git", action="store_true")
    v_swe.set_defaults(handler=_variant_swe_mutate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return int(handler(args))
    except BenchEvalError as e:
        sys.stderr.write(f"error: {e}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
