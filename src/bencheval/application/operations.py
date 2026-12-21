"""Transport-neutral operator actions over canonical BenchEval modules."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from bencheval.agent_registry import load_agent_catalog, resolve_launchable_agent
from bencheval.application.dto import (
    ActionDTO,
    ArtifactResultDTO,
    CatalogItemDTO,
    CatalogPageDTO,
    CatalogSnapshotDTO,
    DoctorCheckDTO,
    DoctorViewDTO,
    EvidenceSummaryDTO,
    NativeScoreSummaryDTO,
    OperationalSummaryDTO,
    PlanPreviewDTO,
    PlanRequestDTO,
    ProofExplanationDTO,
    ProofViewDTO,
    ProtocolDiffDTO,
    QualificationViewDTO,
    ReadinessItemDTO,
    RunDetailDTO,
    RunExecutionDTO,
    RunSummaryDTO,
    StudyLockVerificationDTO,
    StudyReportDTO,
    StudyValidationDTO,
)
from bencheval.benchmark_plan import draft_native_agent, plan_control_plane
from bencheval.benchmark_registry import (
    BenchmarkEntry,
    execution_support_label,
    load_benchmark_catalog,
)
from bencheval.config_cache import clear_config_loader_caches
from bencheval.control_plane_executor import diagnostic_capable_benchmark, execute_control_plane_run
from bencheval.doctor import run_doctor, run_native_doctor, run_pilot_doctor, run_plan_doctor
from bencheval.domain import RunPlan
from bencheval.evidence import (
    EvidenceRecord,
    aggregate_phase_timings,
    extract_record_diagnostics,
    extract_record_measured_cost_usd,
    extract_record_token_usage,
    parse_evidence_jsonl,
)
from bencheval.evidence_compare import (
    compare_evidence_runs,
    render_comparison_json,
    render_comparison_markdown,
)
from bencheval.exceptions import BenchEvalError, ComparisonError, LiveRunManifestError
from bencheval.export import export_evidence
from bencheval.ids import new_run_id
from bencheval.live_proof import (
    qualify_passed_registration_evidence,
    qualify_planned_evidence,
)
from bencheval.live_run_manifest import (
    LiveRunRecord,
    LiveRunStatus,
    append_live_run,
    default_runs_manifest_path,
    read_live_run_projections,
    read_live_runs,
)
from bencheval.model_compare import (
    compare_model_evidence,
    is_model_comparison_evidence,
    render_model_comparison_json,
    render_model_comparison_markdown,
)
from bencheval.model_registry import load_model_registry
from bencheval.path_safety import symlink_component_in_path, write_checked_text_output
from bencheval.paths import results_root, tier2_ledgers_dir
from bencheval.pricing import (
    PricingSheet,
    _parse_pricing_text,
    estimate_record_cost,
    estimate_records_cost,
    load_default_pricing,
)
from bencheval.product_compare import (
    compare_product_evidence,
    render_product_comparison_json,
    render_product_comparison_markdown,
)
from bencheval.proof_bundle import (
    default_proofs_dir,
    explain_private_proof,
    export_private_proof,
    import_private_proof,
    inspect_private_proof,
    scan_private_proofs,
)
from bencheval.provider_registry import load_provider_catalog
from bencheval.redaction import env_secret_values, redact_string
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.run_bundle import RedactionMode, export_run_bundle
from bencheval.run_isolation import open_untrusted_regular_leaf
from bencheval.runtime_compare import (
    compare_runtime_evidence,
    is_dual_axis_comparison_drift,
    is_runtime_comparison_evidence,
    render_runtime_comparison_json,
    render_runtime_comparison_markdown,
)
from bencheval.runtime_registry import load_runtime_catalog
from bencheval.score_summary import (
    PreparedEvidencePopulation,
    build_four_field_disclosure,
    diff_run_protocol_snapshots,
    extract_run_protocol_snapshots,
    format_native_score_line,
    prepare_evidence_population,
    require_per_instance_comparison_unit,
    summarize_native_scores,
)
from bencheval.stats import aggregate_pass_hat_k, attempt_launch_key
from bencheval.swebench_adapter import SWEBENCH_ADAPTER_ID, default_swebench_process_runner

if TYPE_CHECKING:  # pragma: no cover - typing only
    from bencheval.exposure_selection import ExposureSelection

CompareFormat = Literal["markdown", "json"]
CompareMode = Literal["auto", "product"]
ExposureFormat = Literal["markdown", "json"]
ExposureAnalysis = Literal["raw_only", "declared"]

# 64 MiB: real 500-row CyberMetric evidence JSONL is ~1.5 MiB; bounds UI memory.
_MAX_CONSOLE_EVIDENCE_BYTES = 64 * 1024 * 1024
# 1 MiB: dated pricing YAML sheets are a few KiB; blocks YAML bombs.
_MAX_CONSOLE_PRICING_BYTES = 1 * 1024 * 1024
# 32 MiB: live run manifests are small append-only metadata logs.
_MAX_CONSOLE_MANIFEST_BYTES = 32 * 1024 * 1024
# 4 KiB: catalog pagination cursor carries only a SHA-256 hex digest and integer offset.
_MAX_CATALOG_CURSOR_CHARS = 4096


def _parse_tier2_decision(ledger_text: str) -> str:
    marker = "**Tier-2 decision:**"
    for line in ledger_text.splitlines():
        if marker not in line:
            continue
        decision = line.split(marker, maxsplit=1)[1].replace("*", "").strip().lower()
        if decision.startswith("not claimed"):
            return "not-claimed"
        if decision.startswith("approved") and "route-scoped" in decision:
            return "route-scoped-approved"
        if decision.startswith(("approved", "claimed")):
            return "claimed"
        return "unknown"
    return "unknown"


def proof_inventory_counts(proofs: tuple[ProofViewDTO, ...]) -> tuple[int, int]:
    """Return verified and corrupt proof counts for truthful UI projections."""
    verified = sum(row.verified for row in proofs)
    return verified, len(proofs) - verified


def _build_operational_summary(
    records: list[EvidenceRecord],
    *,
    pricing_sheet: PricingSheet | None,
    prepared: PreparedEvidencePopulation | None = None,
) -> OperationalSummaryDTO | None:
    if not records:
        return None
    pop = prepare_evidence_population(
        prepared if prepared is not None else records,
        scope_by_config=True,
        allow_conflicts=True,
    )
    if pop.conflicts:
        conflict_buckets: dict[str, list[EvidenceRecord]] = {}
        conflict_count = 0
        for row in pop.raw_records:
            if extract_record_diagnostics(row).dual_outcome_conflict is None:
                continue
            bucket = conflict_buckets.setdefault(
                attempt_launch_key(row, scope_by_config=True),
                [],
            )
            if not any(row == seen for seen in bucket):
                bucket.append(row)
                conflict_count += 1
        return OperationalSummaryDTO(
            pass_count=None,
            eligible_count=None,
            invalid_count=None,
            pass_unit_label="items",
            attempt_conflict_tasks=pop.conflicts,
            dual_outcome_conflict_count=conflict_count,
            total_latency_sec=None,
            phase_timings_sec={},
            pass_hat_k={},
            total_tokens=0,
            unattributed_tokens=0,
            estimated_cost_usd=None,
            estimated_cost_basis="conflict_suppressed",
            pricing_version=None,
        )
    deduped = list(pop.records)
    eligible = list(pop.eligible_records)
    conflict_count = sum(
        1 for row in deduped if extract_record_diagnostics(row).dual_outcome_conflict is not None
    )
    est = estimate_records_cost(deduped, pricing_sheet)
    pass_hat = {
        k: round(val, 6)
        for k, (val, _) in sorted(aggregate_pass_hat_k(deduped, prepared=pop).items())
    }
    unit_label: Literal["items", "all_correct_categories", "whole_slices"] = (
        "all_correct_categories"
        if pop.all_bfcl_category
        else ("whole_slices" if pop.all_aggregate_slice else "items")
    )
    return OperationalSummaryDTO(
        pass_count=sum(1 for row in eligible if row.primary_pass),
        eligible_count=len(eligible),
        invalid_count=len(deduped) - len(eligible),
        pass_unit_label=unit_label,
        attempt_conflict_tasks=(),
        dual_outcome_conflict_count=conflict_count,
        total_latency_sec=round(sum(row.latency_sec for row in deduped), 3),
        phase_timings_sec=aggregate_phase_timings(deduped),
        pass_hat_k=pass_hat,
        total_tokens=est.total_tokens,
        unattributed_tokens=est.unattributed_tokens,
        estimated_cost_usd=est.estimated_usd,
        estimated_cost_basis=est.basis,
        pricing_version=est.pricing_version,
    )


def _normalized_output_selection(value: str | None) -> str | None:
    if value is None:
        return None
    return str(Path(os.path.abspath(Path(value).expanduser())))


def _plan_fingerprint(plan: RunPlan, request: PlanRequestDTO) -> str:
    payload = {
        "plan": plan.model_dump(mode="json", exclude_none=False),
        "output_path": _normalized_output_selection(request.output_path),
        "artifacts_dir": _normalized_output_selection(request.artifacts_dir),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return f"sha256:{hashlib.sha256(canonical.encode()).hexdigest()}"


def _digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        descriptor = open_untrusted_regular_leaf(str(path))
        with os.fdopen(descriptor, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise BenchEvalError(f"cannot read artifact {path}: {exc}") from exc
    return f"sha256:{digest.hexdigest()}"


def _read_bounded_regular_text(path: Path, *, role: str, max_bytes: int) -> str:
    symlink = _symlink_component(path)
    if symlink is not None:
        raise BenchEvalError(f"{role} contains a symlink component: {symlink}")
    try:
        descriptor = open_untrusted_regular_leaf(str(path))
    except OSError as exc:
        raise BenchEvalError(f"cannot read {role} {path}: {exc}") from exc
    try:
        with os.fdopen(descriptor, "rb") as handle:
            if os.fstat(handle.fileno()).st_size > max_bytes:
                raise BenchEvalError(f"{role} exceeds maximum size ({max_bytes} bytes): {path}")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = handle.read(min(1024 * 1024, (max_bytes - total) + 1))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise BenchEvalError(
                        f"{role} exceeds maximum size ({max_bytes} bytes): {path}",
                    )
                chunks.append(chunk)
    except OSError as exc:
        raise BenchEvalError(f"cannot read {role} {path}: {exc}") from exc
    try:
        return b"".join(chunks).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BenchEvalError(f"cannot decode {role} {path} as UTF-8: {exc}") from exc


def _read_console_evidence(path: Path, *, role: str = "evidence") -> list[EvidenceRecord]:
    text = _read_bounded_regular_text(path, role=role, max_bytes=_MAX_CONSOLE_EVIDENCE_BYTES)
    return parse_evidence_jsonl(text, source=path.name)


def _assert_safe_input_file(path: Path, *, role: str, max_bytes: int | None) -> None:
    symlink = _symlink_component(path)
    if symlink is not None:
        raise BenchEvalError(f"{role} contains a symlink component: {symlink}")
    try:
        descriptor = open_untrusted_regular_leaf(str(path))
    except OSError as exc:
        raise BenchEvalError(
            f"{role} path is not an accessible regular file {path}: {exc}",
        ) from exc
    try:
        with os.fdopen(descriptor, "rb") as handle:
            if max_bytes is not None and os.fstat(handle.fileno()).st_size > max_bytes:
                raise BenchEvalError(f"{role} exceeds maximum size ({max_bytes} bytes): {path}")
    except OSError as exc:
        raise BenchEvalError(
            f"{role} path is not an accessible regular file {path}: {exc}",
        ) from exc


def _artifact(path: Path, *, role: str, visibility: str | None = None) -> ArtifactResultDTO:
    resolved = path.resolve()
    if resolved.is_dir():
        digest = hashlib.sha256()
        size = 0
        for child in sorted(resolved.rglob("*")):
            if child.is_symlink():
                raise BenchEvalError(f"artifact directory contains a symlink: {child}")
            if not child.is_file():
                continue
            relative = child.relative_to(resolved).as_posix()
            child_digest = _digest_file(child)
            child_size = child.stat().st_size
            digest.update(f"{relative}\0{child_size}\0{child_digest}\n".encode())
            size += child_size
        return ArtifactResultDTO(
            role=role,
            path=str(resolved),
            size=size,
            sha256=f"sha256:{digest.hexdigest()}",
            visibility=visibility,
        )
    return ArtifactResultDTO(
        role=role,
        path=str(resolved),
        size=resolved.stat().st_size,
        sha256=_digest_file(resolved),
        visibility=visibility,
    )


class DualAxisComparisonDriftError(ComparisonError):
    """Raised when auto-mode comparison varies both model and runtime axes."""


@dataclass(frozen=True, slots=True)
class ExecutedComparison:
    """Transport-neutral outcome of one executed evidence comparison."""

    resolved_mode: Literal["product", "model", "runtime", "legacy"]
    rendered_text: str
    comparison_valid: bool
    interpretation_label: str
    pass_rate_delta: float
    validity_reasons: tuple[str, ...]
    varied_axes: tuple[str, ...] = ()


def execute_evidence_report(
    records: list[EvidenceRecord],
    output_path: Path,
    *,
    pricing_sheet: PricingSheet | None = None,
    input_paths: tuple[Path | None, ...] = (),
    exclusive: bool,
) -> str:
    """Generate an evidence report and write it under checked output rules."""
    rendered = generate_evidence_report_with_runtime_panel(
        records,
        pricing_sheet=pricing_sheet,
    )
    write_checked_text_output(
        output_path,
        rendered,
        input_paths=input_paths,
        exclusive=exclusive,
        output_role="report output",
    )
    return rendered


def execute_evidence_comparison(
    baseline: list[EvidenceRecord],
    current: list[EvidenceRecord],
    output_path: Path,
    *,
    output_format: CompareFormat,
    mode: CompareMode = "auto",
    pricing_sheet: PricingSheet | None = None,
    input_paths: tuple[Path | None, ...] = (),
    exclusive: bool,
    baseline_label: str = "baseline",
    current_label: str = "current",
) -> ExecutedComparison:
    """Dispatch, render, and write a comparison artifact under shared domain rules."""
    require_per_instance_comparison_unit(
        baseline,
        current,
        baseline_label=baseline_label,
        current_label=current_label,
    )
    resolved_mode: Literal["product", "model", "runtime", "legacy"]
    varied_axes: tuple[str, ...] = ()
    if mode == "product":
        product_report = compare_product_evidence(
            baseline,
            current,
            pricing_sheet=pricing_sheet,
        )
        rendered = (
            render_product_comparison_json(product_report)
            if output_format == "json"
            else render_product_comparison_markdown(product_report)
        )
        resolved_mode = "product"
        comparison_valid = product_report.validity.valid
        interpretation_label = product_report.interpretation_label
        pass_rate_delta = product_report.pass_rate_delta
        validity_reasons = tuple(product_report.validity.reasons)
        varied_axes = tuple(product_report.varied_axes)
    else:
        if is_dual_axis_comparison_drift(baseline, current):
            raise DualAxisComparisonDriftError(
                "dual-axis drift: hold either model_id or runtime_id constant for comparison",
            )
        use_runtime = is_runtime_comparison_evidence(baseline, current)
        use_model = not use_runtime and is_model_comparison_evidence(baseline, current)
        if use_model:
            model_report = compare_model_evidence(baseline, current)
            rendered = (
                render_model_comparison_json(model_report)
                if output_format == "json"
                else render_model_comparison_markdown(model_report)
            )
            resolved_mode = "model"
            comparison_valid = model_report.validity.valid
            interpretation_label = model_report.interpretation_label
            pass_rate_delta = model_report.pass_rate_delta
            validity_reasons = tuple(model_report.validity.reasons)
        elif use_runtime:
            runtime_report = compare_runtime_evidence(baseline, current)
            rendered = (
                render_runtime_comparison_json(runtime_report)
                if output_format == "json"
                else render_runtime_comparison_markdown(runtime_report)
            )
            resolved_mode = "runtime"
            comparison_valid = runtime_report.validity.valid
            interpretation_label = runtime_report.interpretation_label
            pass_rate_delta = runtime_report.pass_rate_delta
            validity_reasons = tuple(runtime_report.validity.reasons)
        else:
            legacy_report = compare_evidence_runs(baseline, current)
            rendered = (
                render_comparison_json(legacy_report)
                if output_format == "json"
                else render_comparison_markdown(legacy_report)
            )
            resolved_mode = "legacy"
            comparison_valid = legacy_report.comparison_valid
            interpretation_label = legacy_report.interpretation_label
            pass_rate_delta = legacy_report.pass_rate_delta
            validity_reasons = tuple(legacy_report.validity_reasons)

    write_checked_text_output(
        output_path,
        rendered,
        input_paths=input_paths,
        exclusive=exclusive,
        output_role="comparison output",
    )
    return ExecutedComparison(
        resolved_mode=resolved_mode,
        rendered_text=rendered,
        comparison_valid=comparison_valid,
        interpretation_label=interpretation_label,
        pass_rate_delta=pass_rate_delta,
        validity_reasons=validity_reasons,
        varied_axes=varied_axes,
    )


def _optional_str(value: object) -> str | None:
    return str(value) if isinstance(value, str) and value else None


def _load_exposure_selection(path: Path | None) -> ExposureSelection | None:
    """Load a retained population selection record, when the operator supplied one."""
    from bencheval.exposure_selection import load_exposure_selection

    return load_exposure_selection(path) if path is not None else None


def _verified_report(output: Path, *, expected_sha256: str) -> dict[str, object]:
    """Read a reproduction back under the digest the domain verifier proved.

    The verifier hashes the report it assembled, not the file that survives on
    disk. Reading the path again without that binding would let anything written
    between the two reads be displayed beside an authentic digest and ``ok:
    true``, which would turn a replacement into an apparent reproduction. One
    read, one digest comparison, and the same bytes are parsed.

    The read uses the repository's untrusted-leaf reader because the path is
    only ours until the exclusive create publishes it: a FIFO renamed over it
    would otherwise block the operator's request before any digest could be
    checked, and a symlink or a shared inode would be read through.
    """
    try:
        descriptor = open_untrusted_regular_leaf(str(output))
    except OSError as exc:
        raise BenchEvalError(f"cannot read the reproduced report {output}: {exc}") from exc
    try:
        with os.fdopen(descriptor, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise BenchEvalError(f"cannot read the reproduced report {output}: {exc}") from exc
    actual = f"sha256:{hashlib.sha256(raw).hexdigest()}"
    if actual != expected_sha256:
        raise BenchEvalError(
            f"reproduced report {output} does not match the verified report: "
            f"expected {expected_sha256}, read {actual}",
        )
    try:
        loaded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BenchEvalError(f"cannot read the reproduced report {output}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise BenchEvalError(f"reproduced report {output} is not a report object")
    return loaded


def _study_report_dto(
    payload: dict[str, object],
    *,
    report_sha256: str,
    lock_sha256: str | None,
    report_path: Path | None,
    lock_path: Path | None,
) -> StudyReportDTO:
    binding = payload.get("population_binding")
    forbidden = payload.get("forbidden_claims")
    caveats = payload.get("caveats")
    pairs = payload.get("pairs")
    return StudyReportDTO(
        study_id=str(payload["study_id"]),
        analysis_mode=str(payload["analysis_mode"]),
        population_scale=str(payload["population_scale"]),
        population_binding=(
            tuple(str(item) for item in binding) if isinstance(binding, list) else None
        ),
        relation=str(payload["relation"]),
        comparison_mode=str(payload["comparison_mode"]),
        report_sha256=report_sha256,
        lock_sha256=lock_sha256,
        report_path=str(report_path.resolve()) if report_path is not None else None,
        lock_path=str(lock_path.resolve()) if lock_path is not None else None,
        permitted_interpretation=str(payload.get("permitted_interpretation", "")),
        non_claims=tuple(str(c) for c in forbidden) if isinstance(forbidden, list) else (),
        caveats=tuple(str(c) for c in caveats) if isinstance(caveats, list) else (),
        pairs=pairs if isinstance(pairs, dict) else None,
        payload=payload,
    )


def _symlink_component(path: Path) -> Path | None:
    """Return the first existing symlink in ``path`` without resolving through it."""
    return symlink_component_in_path(path)


def _configured_bfcl_registration(model_id: str) -> bool:
    """True when the model's BFCL binding is a configured registration (diagnostic-only)."""
    from bencheval.model_binding import resolve_model_binding

    try:
        binding = resolve_model_binding(model_id)
    except BenchEvalError:
        return False
    return binding.bfcl is not None and binding.bfcl.mode == "configured"


class OperatorOperations:
    """Small application facade; it owns composition, never benchmark semantics."""

    def catalog(self) -> CatalogSnapshotDTO:
        clear_config_loader_caches()
        benchmarks = load_benchmark_catalog().benchmarks
        items: list[CatalogItemDTO] = []
        for entry in benchmarks:
            support = execution_support_label(entry)
            items.append(
                CatalogItemDTO(
                    kind="benchmark",
                    id=entry.id,
                    name=entry.name,
                    status=support,
                    detail=(entry.category, entry.tier, entry.adapter_status),
                    runnable=entry.executable,
                    default_slice=entry.default_slice,
                ),
            )
        for entry in load_model_registry().models:
            items.append(
                CatalogItemDTO(
                    kind="model",
                    id=entry.id,
                    name=entry.display_name,
                    status=entry.provider_route or "unrouted",
                    detail=(entry.family,),
                ),
            )
        for profile in load_runtime_catalog().runtimes:
            items.append(
                CatalogItemDTO(
                    kind="runtime",
                    id=profile.runtime.id,
                    name=profile.runtime.display_name,
                    status=profile.admission,
                    detail=tuple(profile.runtime.supported_harnesses),
                    runnable=profile.admission == "admitted",
                ),
            )
        for profile in load_agent_catalog().agents:
            items.append(
                CatalogItemDTO(
                    kind="agent",
                    id=profile.agent.id,
                    name=profile.agent.display_name,
                    status=profile.admission,
                    detail=tuple(profile.agent.supported_harnesses),
                    runnable=profile.admission == "admitted",
                ),
            )
        for profile in load_provider_catalog().providers:
            items.append(
                CatalogItemDTO(
                    kind="provider",
                    id=profile.provider.id,
                    name=profile.provider.display_name,
                    status=profile.admission,
                    detail=(profile.provider.kind, profile.provider.api_key_env),
                    runnable=profile.admission == "admitted",
                ),
            )
        executable = sum(entry.executable for entry in benchmarks)
        diagnostic = sum(
            not entry.executable and diagnostic_capable_benchmark(entry) for entry in benchmarks
        )
        return CatalogSnapshotDTO(
            items=tuple(items),
            benchmark_count=len(benchmarks),
            executable_count=executable,
            diagnostic_count=diagnostic,
        )

    def catalog_page(
        self,
        *,
        kind: str | None = None,
        query: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> CatalogPageDTO:
        if not 1 <= limit <= 200:
            raise BenchEvalError("catalog page limit must be between 1 and 200")
        items = tuple(
            item
            for item in self.catalog().items
            if (kind is None or item.kind == kind)
            and (not query or query.casefold() in f"{item.id} {item.name} {item.status}".casefold())
        )
        source = hashlib.sha256(
            "\n".join(item.model_dump_json() for item in items).encode(),
        ).hexdigest()
        offset = 0
        if cursor is not None:
            if len(cursor) > _MAX_CATALOG_CURSOR_CHARS:
                raise BenchEvalError("catalog cursor is invalid")
            try:
                decoded = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
            except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
                raise BenchEvalError("catalog cursor is invalid") from exc
            if not isinstance(decoded, dict):
                raise BenchEvalError("catalog cursor is invalid")
            if decoded.get("source") != source:
                raise BenchEvalError("catalog changed; refresh required")
            raw_offset = decoded.get("offset")
            if isinstance(raw_offset, bool) or not isinstance(raw_offset, int) or raw_offset < 0:
                raise BenchEvalError("catalog cursor is invalid")
            offset = raw_offset
        page = items[offset : offset + limit]
        next_cursor = None
        if offset + limit < len(items):
            payload = json.dumps({"offset": offset + limit, "source": source}, sort_keys=True)
            next_cursor = base64.urlsafe_b64encode(payload.encode()).decode()
        return CatalogPageDTO(items=page, source_revision=source, next_cursor=next_cursor)

    def _build_plan_preview(
        self,
        request: PlanRequestDTO,
        benchmark: BenchmarkEntry,
        plan: RunPlan,
    ) -> PlanPreviewDTO:
        fingerprint = _plan_fingerprint(plan, request)
        return PlanPreviewDTO(
            request=request,
            fingerprint=fingerprint,
            benchmark_version=plan.benchmark_version,
            adapter_id=plan.adapter_id,
            harness_kind=plan.harness_kind,
            backend=("inspect" if plan.harness_kind == "inspect-evals" else plan.harness_kind),
            execution_profile=benchmark.recommended_profile,
            instance_count=len(plan.instances),
            runtime_id=plan.runtime_id,
            agent_id=plan.agent_id,
            provider_id=plan.provider_id,
            model_id=plan.model_id,
            max_cost_usd=plan.max_cost_usd,
            max_wall_clock_sec=plan.max_wall_clock_sec,
            max_completion_tokens=plan.max_completion_tokens,
            network_policy=plan.network_policy,
            diagnostic=plan.diagnostic,
            executable=benchmark.executable,
            caveats=plan.caveats,
        )

    def plan(self, request: PlanRequestDTO) -> PlanPreviewDTO:
        clear_config_loader_caches()
        benchmark, plan = self._resolve_plan(request)
        return self._build_plan_preview(request, benchmark, plan)

    def _resolve_plan(self, request: PlanRequestDTO) -> tuple[BenchmarkEntry, RunPlan]:
        """The admission/diagnostic gates and the planner, shared by plan and preflight."""
        benchmark = load_benchmark_catalog().by_id_or_alias(request.benchmark_id)
        if request.agent_id:
            # Admission first, so a scaffold or unadmitted draft is reported as
            # such rather than as a diagnostic-mode rule violation.
            try:
                resolve_launchable_agent(request.agent_id, diagnostic=request.diagnostic)
            except KeyError as e:
                raise BenchEvalError(f"unknown agent {request.agent_id!r}") from e
        if request.diagnostic:
            if benchmark.executable and not (
                (benchmark.adapter_id == "bfcl" and _configured_bfcl_registration(request.model_id))
                or draft_native_agent(request.agent_id)
            ):
                # Same rule as the CLI: an executable row accepts diagnostic
                # execution only for a configured BFCL registration or a draft
                # native agent.
                raise BenchEvalError(
                    "diagnostic mode is only valid for a demoted benchmark",
                )
            if not diagnostic_capable_benchmark(benchmark):
                raise BenchEvalError(
                    f"benchmark {benchmark.id!r} has no wired diagnostic lifecycle",
                )
        elif not benchmark.executable:
            hint = (
                "; enable diagnostic mode for a permanently ineligible run"
                if diagnostic_capable_benchmark(benchmark)
                else ""
            )
            raise BenchEvalError(
                f"benchmark {benchmark.id!r} is not executable{hint}",
            )
        plan = plan_control_plane(
            benchmark_id=request.benchmark_id,
            slice_id=request.slice_id,
            runtime_id=request.runtime_id,
            agent_id=request.agent_id,
            provider_id=request.provider_id,
            model_id=request.model_id,
            diagnostic=request.diagnostic,
        )
        return benchmark, plan

    def preflight(self, request: PlanRequestDTO) -> DoctorViewDTO:
        """Preflight exactly the plan `plan` resolves for this request."""
        clear_config_loader_caches()
        _, plan = self._resolve_plan(request)
        report = run_plan_doctor(plan)
        return DoctorViewDTO(
            backend=report.backend,
            ok=report.ok,
            checks=tuple(
                DoctorCheckDTO(name=row.name, status=row.status, message=row.message)
                for row in report.checks
            ),
            selection=dict(report.selection) if report.selection is not None else None,
            recipe=report.recipe.to_dict() if report.recipe is not None else None,
            host=dict(report.host) if report.host is not None else None,
        )

    def doctor(
        self,
        *,
        backend: str | None,
        profile: str | None,
        model_id: str | None,
    ) -> DoctorViewDTO:
        if profile == "pilot":
            report = run_pilot_doctor(model_id=model_id)
        else:
            if backend is None:
                raise BenchEvalError("backend is required unless profile is pilot")
            if backend in {"inspect", "harbor"}:
                report = run_doctor(backend, model_id=model_id, execution_profile=profile)
            else:
                report = run_native_doctor(
                    backend,
                    model_id=model_id,
                    execution_profile=profile,
                )
        return DoctorViewDTO(
            backend=report.backend,
            ok=report.ok,
            checks=tuple(
                DoctorCheckDTO(name=row.name, status=row.status, message=row.message)
                for row in report.checks
            ),
        )

    def start(
        self,
        request: PlanRequestDTO,
        *,
        expected_fingerprint: str,
        run_id: str | None = None,
    ) -> RunExecutionDTO:
        clear_config_loader_caches()
        benchmark, plan = self._resolve_plan(request)
        preview = self._build_plan_preview(request, benchmark, plan)
        if preview.fingerprint != expected_fingerprint:
            raise BenchEvalError("run plan changed; refresh and confirm the new plan")
        if not preview.executable and not request.diagnostic:
            raise BenchEvalError(
                "benchmark is not executable; explicit diagnostic mode is required"
            )
        rid = run_id or new_run_id()
        res_root = results_root()
        selected_output = _normalized_output_selection(request.output_path)
        selected_artifacts = _normalized_output_selection(request.artifacts_dir)
        output = (
            Path(selected_output)
            if selected_output is not None
            else res_root / "evidence" / f"{rid}.jsonl"
        )
        artifacts = (
            Path(selected_artifacts) if selected_artifacts is not None else res_root / "raw" / rid
        )
        for role, path in (("evidence output", output), ("artifacts output", artifacts)):
            symlink = _symlink_component(path)
            if symlink is not None:
                raise BenchEvalError(f"{role} contains a symlink component: {symlink}")
        summary = execute_control_plane_run(
            plan=plan,
            output_path=output,
            artifacts_dir=artifacts,
            run_id=rid,
            swebench_process_runner=(
                default_swebench_process_runner if plan.adapter_id == SWEBENCH_ADAPTER_ID else None
            ),
        )
        return RunExecutionDTO(
            run_id=summary.run_id,
            benchmark_id=request.benchmark_id,
            slice_id=request.slice_id,
            runtime_id=request.runtime_id,
            model_id=request.model_id,
            evidence_path=str(summary.output_path.resolve()),
            passed_count=summary.passed_count,
            failed_count=summary.failed_count,
        )

    def runs(self, manifest_path: Path | None = None) -> tuple[RunSummaryDTO, ...]:
        path = manifest_path or default_runs_manifest_path()
        symlink = _symlink_component(path)
        if symlink is not None:
            raise BenchEvalError(f"run manifest contains a symlink component: {symlink}")
        if not os.path.lexists(path):
            return ()
        _assert_safe_input_file(path, role="run manifest", max_bytes=_MAX_CONSOLE_MANIFEST_BYTES)
        rows = sorted(
            read_live_run_projections(path), key=lambda row: row.last_generated_at, reverse=True
        )
        return tuple(
            RunSummaryDTO(
                run_id=row.run_id,
                model_id=row.model_id,
                host=row.host,
                status=row.status,
                benchmark_id=row.benchmark,
                slice_id=row.slice_id,
                runtime_id=row.runtime,
                evidence_path=row.evidence_path,
                report_path=row.report_path,
                bundle_path=row.bundle_path,
                event_count=row.event_count,
                last_generated_at=row.last_generated_at.isoformat(),
            )
            for row in rows
        )

    def qualify(
        self,
        evidence_path: Path,
        *,
        rows: Sequence[EvidenceRecord] | None = None,
    ) -> QualificationViewDTO:
        records = (
            list(rows)
            if rows is not None
            else _read_console_evidence(evidence_path, role="evidence")
        )
        if not records:
            raise BenchEvalError("evidence is empty")
        first = records[0]
        if first.benchmark_id is None or first.slice_id is None:
            return QualificationViewDTO(
                ok=False,
                eligible_count=0,
                reasons=("evidence lacks benchmark/slice identity",),
            )
        try:
            plan = plan_control_plane(
                benchmark_id=first.benchmark_id,
                slice_id=first.slice_id,
                runtime_id=first.runtime_id,
                agent_id=first.agent_id,
                provider_id=first.provider_id,
                model_id=first.model_id,
                diagnostic=first.interpretation_label == "diagnostic",
            )
        except BenchEvalError as exc:
            return QualificationViewDTO(
                ok=False,
                eligible_count=0,
                reasons=(f"current launch admission unavailable: {exc}",),
            )
        result = qualify_planned_evidence(
            evidence_path,
            plan=plan,
            benchmark_id=first.benchmark_id,
            slice_id=first.slice_id,
            require_runtime=first.runtime_id is not None,
            rows=records,
        )
        return QualificationViewDTO(
            ok=result.ok,
            eligible_count=len(result.eligible_rows),
            reasons=tuple(result.reasons),
        )

    def run_detail(self, run_id: str, manifest_path: Path | None = None) -> RunDetailDTO:
        path = manifest_path or default_runs_manifest_path()
        summaries = {row.run_id: row for row in self.runs(path)}
        if run_id not in summaries:
            raise BenchEvalError(f"run not found: {run_id}")
        summary = summaries[run_id]
        history = tuple(
            {
                "status": row.status,
                "generated_at": row.generated_at.isoformat(),
                "notes": row.notes,
                "evidence_path": row.evidence_path,
                "report_path": row.report_path,
                "bundle_path": row.bundle_path,
            }
            for row in read_live_runs(path)
            if row.run_id == run_id
        )
        records = (
            _read_console_evidence(Path(summary.evidence_path), role="evidence")
            if summary.evidence_path
            else []
        )
        matched_records = [row for row in records if row.run_id == run_id]
        foreign_run_ids = sorted({row.run_id for row in records if row.run_id != run_id})
        prepared = prepare_evidence_population(
            matched_records,
            scope_by_config=True,
            allow_conflicts=True,
        )
        display_records = list(prepared.records) if not prepared.conflicts else matched_records
        pricing_sheet = (
            load_default_pricing()
            if any(bool(extract_record_token_usage(row)[0]) for row in display_records)
            else None
        )
        secrets = env_secret_values()
        evidence_rows: list[EvidenceSummaryDTO] = []
        for row in display_records[:200]:
            diag = extract_record_diagnostics(row)
            row_cost = estimate_record_cost(row, pricing_sheet)
            effective_usage, _ = extract_record_token_usage(row)
            measured_cost = extract_record_measured_cost_usd(row)
            exc_msg = (
                redact_string(diag.runtime_exception_message, extra_secrets=secrets)
                if diag.runtime_exception_message
                else None
            )
            evidence_rows.append(
                EvidenceSummaryDTO(
                    task_id=row.task_id,
                    instance_id=row.instance_id,
                    primary_pass=row.primary_pass,
                    partial_score=row.partial_score,
                    failure_class=row.failure_class,
                    attempt_validity=row.attempt_validity,
                    interpretation_label=row.interpretation_label,
                    cost_usd=measured_cost,
                    cost_basis=row.adapter_metadata.get("cost_basis"),
                    artifacts=tuple(
                        [*row.artifact_paths]
                        + ([row.verifier_log_path] if row.verifier_log_path else []),
                    ),
                    latency_sec=row.latency_sec,
                    verifier_reward=diag.verifier_reward,
                    runtime_exception_type=diag.runtime_exception_type,
                    runtime_exception_message=exc_msg,
                    runtime_exception_at=diag.runtime_exception_at,
                    dual_outcome_conflict=diag.dual_outcome_conflict,
                    phase_timings_sec=dict(diag.phase_timings_sec),
                    token_usage=effective_usage,
                    estimated_cost_usd=row_cost.estimated_usd,
                    estimated_cost_basis=row_cost.basis,
                    pricing_version=row_cost.pricing_version,
                ),
            )
        evidence = tuple(evidence_rows)
        operational_summary = _build_operational_summary(
            matched_records,
            pricing_sheet=pricing_sheet,
            prepared=prepared,
        )
        native_score_summaries = (
            tuple(
                NativeScoreSummaryDTO(
                    run_id=s.run_id,
                    benchmark_id=s.benchmark_id,
                    slice_id=s.slice_id,
                    benchmark_version=s.benchmark_version,
                    adapter_id=s.adapter_id,
                    model_id=s.model_id,
                    judge_model_id=s.judge_model_id,
                    interpretation_label=s.interpretation_label,
                    scoring_authority=s.scoring_authority,
                    evidence_shape=s.evidence_shape,
                    score_status=s.score_status,
                    unit=s.unit,
                    planned_slots=s.planned_slots,
                    native_correct=s.native_correct,
                    native_total=s.native_total,
                    native_accuracy=s.native_accuracy,
                    whole_slice_outcome=s.whole_slice_outcome,
                    unique_samples=s.unique_samples,
                    epochs=s.epochs,
                    eligible_rows=s.eligible_rows,
                    total_rows=s.total_rows,
                    failure_classes=s.failure_classes,
                    caveats=s.caveats,
                    reason_codes=s.reason_codes,
                    summary_line=format_native_score_line(s),
                )
                for s in summarize_native_scores(matched_records, prepared=prepared)
            )
            if matched_records and not prepared.conflicts
            else ()
        )
        qualification = (
            self.qualify(Path(summary.evidence_path), rows=records)
            if summary.evidence_path
            else None
        )
        if qualification is not None and foreign_run_ids:
            if not matched_records:
                extra_reason = (
                    f"evidence file contains no rows for run_id {run_id!r} "
                    f"(found {', '.join(foreign_run_ids)})"
                )
            else:
                extra_reason = (
                    f"evidence file mixes rows from other run_id(s): {', '.join(foreign_run_ids)}"
                )
            qualification = QualificationViewDTO(
                ok=False,
                eligible_count=0,
                reasons=(*qualification.reasons, extra_reason),
            )
        has_evidence = bool(matched_records)
        actions = (
            ActionDTO(
                id="report.generate",
                allowed=has_evidence,
                disabled_reason=None if has_evidence else "evidence is missing",
            ),
            ActionDTO(
                id="bundle.export",
                allowed=has_evidence,
                disabled_reason=None if has_evidence else "evidence is missing",
            ),
            ActionDTO(
                id="proof.export",
                allowed=has_evidence and summary.benchmark_id is not None,
                disabled_reason=(
                    None
                    if has_evidence and summary.benchmark_id is not None
                    else "bound benchmark evidence is required"
                ),
            ),
            ActionDTO(id="evidence.register", allowed=True),
        )
        return RunDetailDTO(
            summary=summary,
            history=history,
            evidence=evidence,
            evidence_total=len(display_records),
            evidence_truncated=len(display_records) > len(evidence),
            qualification=qualification,
            actions=actions,
            operational_summary=operational_summary,
            native_score_summaries=native_score_summaries,
        )

    def register(
        self,
        *,
        run_id: str,
        model_id: str,
        status: LiveRunStatus,
        benchmark_id: str | None = None,
        slice_id: str | None = None,
        runtime_id: str | None = None,
        evidence_path: Path | None = None,
        report_path: Path | None = None,
        bundle_path: Path | None = None,
        notes: str = "",
        host: str | None = None,
        manifest_path: Path | None = None,
    ) -> RunSummaryDTO:
        terminal = status in {"completed", "passed", "failed", "archived"}
        if terminal and evidence_path is None:
            raise BenchEvalError("terminal status requires evidence")
        for role, path, max_bytes in (
            ("evidence", evidence_path, _MAX_CONSOLE_EVIDENCE_BYTES),
            ("report", report_path, None),
            ("bundle", bundle_path, None),
        ):
            if path is not None:
                _assert_safe_input_file(path, role=role, max_bytes=max_bytes)
        target_manifest = manifest_path or default_runs_manifest_path()
        m_symlink = _symlink_component(target_manifest)
        if m_symlink is not None:
            raise BenchEvalError(f"run manifest contains a symlink component: {m_symlink}")
        if os.path.lexists(target_manifest):
            _assert_safe_input_file(
                target_manifest,
                role="run manifest",
                max_bytes=_MAX_CONSOLE_MANIFEST_BYTES,
            )
        records = (
            _read_console_evidence(evidence_path, role="evidence")
            if evidence_path is not None
            else []
        )
        if terminal and not records:
            raise BenchEvalError("terminal status requires non-empty EvidenceRecord JSONL")
        recorded_benchmark = benchmark_id
        if status == "passed":
            if benchmark_id is None or slice_id is None or evidence_path is None:
                raise BenchEvalError("passed requires benchmark, slice, and evidence")
            err = qualify_passed_registration_evidence(
                evidence_path=evidence_path,
                benchmark_id=benchmark_id,
                slice_id=slice_id,
                run_id=run_id,
                model_id=model_id,
                runtime_id=runtime_id,
                rows=records,
            )
            if err is not None:
                raise BenchEvalError(err)
            recorded_benchmark = load_benchmark_catalog().by_id_or_alias(benchmark_id).id
        record = LiveRunRecord(
            run_id=run_id,
            host=host or socket.gethostname(),
            benchmark=recorded_benchmark,
            slice_id=slice_id,
            runtime=runtime_id,
            model_id=model_id,
            evidence_path=str(evidence_path.resolve()) if evidence_path else None,
            report_path=str(report_path.resolve()) if report_path else None,
            bundle_path=str(bundle_path.resolve()) if bundle_path else None,
            status=status,
            notes=notes,
            generated_at=datetime.now(tz=UTC),
        )
        try:
            append_live_run(manifest_path or default_runs_manifest_path(), record)
        except (LiveRunManifestError, ValidationError, ValueError, OSError) as exc:
            raise BenchEvalError(str(exc)) from exc
        return next(row for row in self.runs(manifest_path) if row.run_id == run_id)

    def report(
        self,
        evidence_path: Path,
        output_path: Path,
        *,
        pricing_path: Path | None = None,
    ) -> ArtifactResultDTO:
        symlink = _symlink_component(output_path)
        if symlink is not None:
            raise BenchEvalError(f"report output contains a symlink component: {symlink}")
        pricing_sheet: PricingSheet | None = None
        if pricing_path is not None:
            pricing_text = _read_bounded_regular_text(
                pricing_path,
                role="pricing path",
                max_bytes=_MAX_CONSOLE_PRICING_BYTES,
            )
            pricing_sheet = _parse_pricing_text(pricing_text, source=str(pricing_path))
        records = _read_console_evidence(evidence_path, role="evidence")
        execute_evidence_report(
            records,
            output_path,
            pricing_sheet=pricing_sheet,
            input_paths=(evidence_path, pricing_path),
            exclusive=True,
        )
        return _artifact(output_path, role="report")

    def compare(
        self,
        baseline_path: Path,
        current_path: Path,
        output_path: Path,
        *,
        output_format: CompareFormat,
        mode: CompareMode = "auto",
        pricing_path: Path | None = None,
    ) -> ArtifactResultDTO:
        symlink = _symlink_component(output_path)
        if symlink is not None:
            raise BenchEvalError(f"comparison output contains a symlink component: {symlink}")
        pricing_sheet: PricingSheet | None = None
        if pricing_path is not None:
            pricing_text = _read_bounded_regular_text(
                pricing_path,
                role="pricing path",
                max_bytes=_MAX_CONSOLE_PRICING_BYTES,
            )
            pricing_sheet = _parse_pricing_text(pricing_text, source=str(pricing_path))
        baseline = _read_console_evidence(baseline_path, role="baseline evidence")
        current = _read_console_evidence(current_path, role="current evidence")
        executed = execute_evidence_comparison(
            baseline,
            current,
            output_path,
            output_format=output_format,
            mode=mode,
            pricing_sheet=pricing_sheet,
            input_paths=(baseline_path, current_path, pricing_path),
            exclusive=True,
        )
        artifact = _artifact(output_path, role="comparison")
        details: tuple[str, ...] = (
            executed.validity_reasons if not executed.comparison_valid else ()
        )
        return artifact.model_copy(
            update={
                "valid": executed.comparison_valid,
                "detail": details
                or (() if executed.comparison_valid else ("comparison is invalid",)),
            },
        )

    def protocol_diff(
        self,
        baseline_path: Path,
        current_path: Path,
    ) -> ProtocolDiffDTO:
        """Compare safe protocol settings and execution coverage without computing a score delta."""
        baseline = _read_console_evidence(baseline_path, role="baseline evidence")
        current = _read_console_evidence(current_path, role="current evidence")
        left_snaps = extract_run_protocol_snapshots(baseline)
        right_snaps = extract_run_protocol_snapshots(current)
        if len(left_snaps) != 1 or len(right_snaps) != 1:
            raise BenchEvalError(
                "protocol diff requires exactly one unambiguous run configuration per file "
                f"(got baseline={len(left_snaps)}, current={len(right_snaps)})",
            )
        left_snap = left_snaps[0]
        right_snap = right_snaps[0]
        diffs = diff_run_protocol_snapshots(left_snap, right_snap)
        disclosure = build_four_field_disclosure([*baseline, *current])
        return ProtocolDiffDTO(
            left_run_id=left_snap.run_id,
            right_run_id=right_snap.run_id,
            diffs=tuple(d.to_dict() for d in diffs),
            left_execution_outcomes=dict(left_snap.execution_outcomes),
            right_execution_outcomes=dict(right_snap.execution_outcomes),
            disclosure=disclosure.to_dict(),
        )

    # --- exposure studies ---------------------------------------------------------
    #
    # These operations project ``exposure_report``. They resolve inputs, enforce
    # the same exclusive-output and symlink rules as the other artifact writers,
    # and hand back the domain payload unchanged. No rate, interval, population
    # decision, or interpretation is recomputed here.

    def study_validate(self, study: str) -> StudyValidationDTO:
        from bencheval.exposure_report import resolve_study_reference, validate_exposure_study

        payload = validate_exposure_study(resolve_study_reference(study))
        return StudyValidationDTO(
            study_id=str(payload["study_id"]),
            study_sha256=str(payload["study_sha256"]),
            kind=str(payload["kind"]),
            relation=str(payload["relation"]),
            comparison_mode=str(payload["comparison_mode"]),
            payload=payload,
        )

    def study_report(
        self,
        study: str,
        *,
        analysis: ExposureAnalysis,
        output: Path,
        fmt: ExposureFormat = "json",
        canonical_evidence: Path | None = None,
        candidate_evidence: Path | None = None,
        canonical_proof: Path | None = None,
        candidate_proof: Path | None = None,
        lock_output: Path | None = None,
        selection: Path | None = None,
    ) -> StudyReportDTO:
        from bencheval.exposure_report import (
            build_exposure_report,
            resolve_study_reference,
            write_exposure_report,
            write_proof_backed_exposure_report,
        )
        from bencheval.exposure_study import load_exposure_study

        evidence_inputs = (canonical_evidence, candidate_evidence)
        proof_inputs = (canonical_proof, candidate_proof)
        use_evidence = all(value is not None for value in evidence_inputs)
        use_proof = all(value is not None for value in proof_inputs)
        if use_evidence == use_proof or (any(evidence_inputs) and any(proof_inputs)):
            raise BenchEvalError(
                "study report needs exactly one input pair: canonical/candidate evidence "
                "or canonical/candidate proof",
            )
        for path in (output, lock_output, canonical_proof, candidate_proof, selection):
            if path is None:
                continue
            symlink = _symlink_component(path)
            if symlink is not None:
                raise BenchEvalError(f"study path contains a symlink component: {symlink}")
        loaded = load_exposure_study(resolve_study_reference(study))
        chosen = _load_exposure_selection(selection)
        if canonical_proof is not None and candidate_proof is not None:
            if lock_output is None:
                raise BenchEvalError(
                    "a proof-backed study report requires both output paths: the report and "
                    "its exposure-study lock",
                )
            built = write_proof_backed_exposure_report(
                loaded,
                canonical_proof=canonical_proof,
                candidate_proof=candidate_proof,
                analysis=analysis,
                output=output,
                lock_output=lock_output,
                fmt=fmt,
                selection=chosen,
            )
            return _study_report_dto(
                built.report.payload,
                report_sha256=built.report_sha256,
                lock_sha256=built.lock_sha256,
                report_path=output,
                lock_path=lock_output,
            )
        if lock_output is not None:
            raise BenchEvalError("a study lock is written only for proof-backed inputs")
        # The pair check above leaves exactly the evidence pair; read it directly
        # so the types narrow without an assertion in a shipped path.
        canonical_rows = (
            _read_console_evidence(canonical_evidence, role="canonical evidence")
            if canonical_evidence
            else []
        )
        candidate_rows = (
            _read_console_evidence(candidate_evidence, role="candidate evidence")
            if candidate_evidence
            else []
        )
        report = build_exposure_report(
            loaded,
            canonical=canonical_rows,
            candidate=candidate_rows,
            analysis=analysis,
            selection=chosen,
        )
        write_exposure_report(report, output=output, fmt=fmt)
        return _study_report_dto(
            report.payload,
            report_sha256=report.sha256,
            lock_sha256=None,
            report_path=output,
            lock_path=None,
        )

    def study_verify(
        self,
        lock: Path,
        *,
        canonical_proof: Path,
        candidate_proof: Path,
        study: str | None = None,
        output: Path | None = None,
        fmt: ExposureFormat = "json",
        selection: Path | None = None,
    ) -> StudyLockVerificationDTO:
        from bencheval.exposure_report import resolve_study_reference, verify_exposure_study_lock
        from bencheval.exposure_study import load_exposure_study

        for path in (output, lock, canonical_proof, candidate_proof, selection):
            if path is None:
                continue
            symlink = _symlink_component(path)
            if symlink is not None:
                raise BenchEvalError(f"study path contains a symlink component: {symlink}")
        loaded = load_exposure_study(resolve_study_reference(study)) if study is not None else None
        payload = verify_exposure_study_lock(
            loaded,
            lock_path=lock,
            canonical_proof=canonical_proof,
            candidate_proof=candidate_proof,
            output=output,
            fmt=fmt,
            selection=_load_exposure_selection(selection),
        )
        # The verification result proves the reproduction; the reproduced report
        # carries the claim. Read it back rather than restating it here, and bind
        # the bytes read to the digest the verifier proved.
        reproduced: dict[str, object] | None = None
        if output is not None and fmt == "json":
            reproduced = _verified_report(
                output, expected_sha256=str(payload.get("report_sha256", ""))
            )
        forbidden = (reproduced or {}).get("forbidden_claims")
        caveats = (reproduced or {}).get("caveats")
        return StudyLockVerificationDTO(
            ok=bool(payload.get("ok", False)),
            study_id=str(payload.get("study_id", "")),
            report_sha256=str(payload.get("report_sha256", "")),
            lock_sha256=str(payload.get("lock_sha256", "")),
            canonical_proof_id=_optional_str(payload.get("canonical_proof_id")),
            candidate_proof_id=_optional_str(payload.get("candidate_proof_id")),
            analysis_mode=(
                None if reproduced is None else str(reproduced.get("analysis_mode", ""))
            ),
            non_claims=tuple(str(c) for c in forbidden) if isinstance(forbidden, list) else (),
            caveats=tuple(str(c) for c in caveats) if isinstance(caveats, list) else (),
            report_path=str(output.resolve()) if output is not None else None,
            report_payload=reproduced,
            payload=payload,
        )

    def warehouse(self, evidence_path: Path, output_dir: Path, *, fmt: str) -> ArtifactResultDTO:
        _assert_safe_input_file(
            evidence_path,
            role="evidence",
            max_bytes=_MAX_CONSOLE_EVIDENCE_BYTES,
        )
        symlink = _symlink_component(output_dir)
        if symlink is not None:
            raise BenchEvalError(f"warehouse output contains a symlink component: {symlink}")
        if output_dir.exists():
            if not output_dir.is_dir():
                raise BenchEvalError(f"warehouse output is not a directory: {output_dir}")
            try:
                occupied = any(output_dir.iterdir())
            except OSError as exc:
                raise BenchEvalError(
                    f"cannot inspect warehouse output {output_dir}: {exc}"
                ) from exc
            if occupied:
                raise BenchEvalError(f"warehouse output must be empty or missing: {output_dir}")
        output = export_evidence(evidence_path, fmt=fmt, output_dir=output_dir)
        return _artifact(output, role=f"warehouse:{fmt}")

    def bundle(
        self,
        evidence_path: Path,
        output_dir: Path,
        *,
        raw_dir: Path | None,
        redaction: RedactionMode,
    ) -> ArtifactResultDTO:
        _assert_safe_input_file(
            evidence_path,
            role="evidence",
            max_bytes=_MAX_CONSOLE_EVIDENCE_BYTES,
        )
        if raw_dir is not None:
            r_symlink = _symlink_component(raw_dir)
            if r_symlink is not None:
                raise BenchEvalError(f"raw directory contains a symlink component: {r_symlink}")
        symlink = _symlink_component(output_dir)
        if symlink is not None:
            raise BenchEvalError(f"bundle output contains a symlink component: {symlink}")
        archive = export_run_bundle(
            evidence_path=evidence_path,
            output_dir=output_dir,
            raw_dir=raw_dir,
            redaction=redaction,
        )
        return _artifact(archive, role="run-bundle", visibility=redaction)

    def proof_export(
        self,
        *,
        run_id: str,
        evidence_path: Path,
        artifacts_dir: Path,
        manifest_path: Path,
        output_dir: Path,
        capture_dir: Path | None = None,
    ) -> ProofViewDTO:
        _assert_safe_input_file(
            evidence_path,
            role="evidence",
            max_bytes=_MAX_CONSOLE_EVIDENCE_BYTES,
        )
        _assert_safe_input_file(
            manifest_path,
            role="run manifest",
            max_bytes=_MAX_CONSOLE_MANIFEST_BYTES,
        )
        for role, path in (
            ("artifacts directory", artifacts_dir),
            ("capture directory", capture_dir),
            ("proof output", output_dir),
        ):
            if path is None:
                continue
            symlink = _symlink_component(path)
            if symlink is not None:
                raise BenchEvalError(f"{role} contains a symlink component: {symlink}")
        proof = export_private_proof(
            run_id=run_id,
            evidence_path=evidence_path,
            artifacts_dir=artifacts_dir,
            manifest_path=manifest_path,
            output_dir=output_dir,
            capture_dir=capture_dir,
        )
        return ProofViewDTO(
            proof_id=proof.proof_id,
            run_id=run_id,
            path=str(proof.root.resolve()),
            classification=proof.classification,
            classification_reason=proof.classification_reason,
            verified=True,
            benchmark_id=inspect_private_proof(proof.root).benchmark_id,
        )

    def proof_verify(self, path: Path, expected: str | None = None) -> ProofViewDTO:
        symlink = _symlink_component(path)
        if symlink is not None:
            raise BenchEvalError(f"proof path contains a symlink component: {symlink}")
        summary = inspect_private_proof(path, expected_proof_id=expected)
        return ProofViewDTO(
            proof_id=summary.proof_id,
            run_id=summary.run_id,
            path=str(summary.path),
            classification=summary.classification,
            classification_reason=summary.classification_reason,
            verified=True,
            benchmark_id=summary.benchmark_id,
        )

    def proof_explain(self, path: Path, expected: str | None = None) -> ProofExplanationDTO:
        symlink = _symlink_component(path)
        if symlink is not None:
            raise BenchEvalError(f"proof path contains a symlink component: {symlink}")
        explained = explain_private_proof(path, expected_proof_id=expected)
        return ProofExplanationDTO(
            proof_id=explained.proof_id,
            run_id=explained.run_id,
            classification=explained.classification,
            benchmark_id=explained.benchmark_id,
            slice_id=explained.slice_id,
            benchmark_version=explained.benchmark_version,
            adapter_id=explained.adapter_id,
            model_id=explained.model_id,
            effective_model_id=explained.effective_model_id,
            judge_model_id=explained.judge_model_id,
            effective_judge_model_id=explained.effective_judge_model_id,
            interpretation_label=explained.interpretation_label,
            scoring_authority=explained.scoring_authority,
            evidence_shape=explained.evidence_shape,
            score_status=explained.score_status,
            unit=explained.unit,
            planned_slots=explained.planned_slots,
            native_correct=explained.native_correct,
            native_total=explained.native_total,
            native_accuracy=explained.native_accuracy,
            whole_slice_outcome=explained.whole_slice_outcome,
            observed_coverage=dict(explained.observed_coverage),
            protocol_capture=dict(explained.protocol_capture),
            source_artifact_relpath=explained.source_artifact_relpath,
            source_artifact_sha256=explained.source_artifact_sha256,
            stderr_artifact_relpath=explained.stderr_artifact_relpath,
            stderr_artifact_sha256=explained.stderr_artifact_sha256,
            failure_classes=explained.failure_classes,
            caveats=explained.caveats,
            reason_codes=explained.reason_codes,
            limitations=explained.limitations,
            summary_line=explained.summary_line,
        )

    def proof_import(self, path: Path, store: Path | None = None) -> ProofViewDTO:
        for role, target in (("proof source", path), ("proof store", store)):
            if target is None:
                continue
            symlink = _symlink_component(target)
            if symlink is not None:
                raise BenchEvalError(f"{role} contains a symlink component: {symlink}")
        installed = import_private_proof(path, store_root=store or default_proofs_dir())
        return self.proof_verify(installed)

    def proofs(self, store: Path | None = None) -> tuple[ProofViewDTO, ...]:
        views: list[ProofViewDTO] = []
        for scan in scan_private_proofs(store or default_proofs_dir()):
            if scan.summary is None:
                views.append(
                    ProofViewDTO(
                        proof_id=scan.proof_id,
                        run_id=scan.run_id,
                        path=str(scan.path),
                        classification="corrupt",
                        classification_reason=scan.error,
                        verified=False,
                        benchmark_id=None,
                    ),
                )
                continue
            row = scan.summary
            views.append(
                ProofViewDTO(
                    proof_id=row.proof_id,
                    run_id=row.run_id,
                    path=str(row.path),
                    classification=row.classification,
                    classification_reason=row.classification_reason,
                    verified=True,
                    benchmark_id=row.benchmark_id,
                ),
            )
        return tuple(views)

    def readiness(self) -> tuple[ReadinessItemDTO, ...]:
        ledgers_dir = tier2_ledgers_dir()
        registered = {
            row.benchmark_id
            for row in self.runs()
            if row.status == "passed" and row.benchmark_id is not None
        }
        proof_benchmarks = {
            row.benchmark_id for row in self.proofs() if row.verified and row.benchmark_id
        }
        result: list[ReadinessItemDTO] = []
        for benchmark in load_benchmark_catalog().benchmarks:
            ledger = (ledgers_dir / f"{benchmark.id}.md") if ledgers_dir is not None else None
            if ledger is not None and ledger.is_file():
                ledger_text = ledger.read_text(encoding="utf-8")
                tier2_state = _parse_tier2_decision(ledger_text)
                ledger_path: str | None = str(ledger)
            else:
                tier2_state = "missing-ledger"
                ledger_path = None
            blockers: list[str] = []
            if not benchmark.executable:
                blockers.append("catalog-only or diagnostic-only")
            if tier2_state not in {"claimed", "route-scoped-approved"}:
                blockers.append("Tier-2 is not claimed")
            result.append(
                ReadinessItemDTO(
                    benchmark_id=benchmark.id,
                    executable=benchmark.executable,
                    software_state="executable" if benchmark.executable else "demoted",
                    tier1_state=(
                        "registered-passed"
                        if benchmark.id in registered
                        else "proof-present-not-tier1"
                        if benchmark.id in proof_benchmarks
                        else "proof-required"
                    ),
                    tier2_state=tier2_state,
                    ledger=ledger_path,
                    blockers=tuple(blockers),
                ),
            )
        return tuple(result)
