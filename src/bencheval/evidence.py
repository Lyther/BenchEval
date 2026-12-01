"""JSONL evidence store for BenchEval vNext runs."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError, field_validator

from bencheval.backends import LOCAL_BACKEND, ExecutionBackend
from bencheval.domain import (
    AccessControlSource,
    ContaminationLabel,
    EgressControl,
    ExecutionProfile,
    FailureLabel,
    InterpretationLabel,
    RepositoryHistory,
    RetrievalAudit,
    RewardHackRiskLabel,
    RuntimeKind,
    VerifierIntegrityLabel,
)
from bencheval.exceptions import BenchEvalError, EvidenceValidationError
from bencheval.run_isolation import append_reserved_evidence


class EvidenceRecord(BaseModel):
    """One attempt row in the JSONL evidence store.

    v0.2 fields (run_id .. created_at) are a frozen public contract: they MUST stay
    unchanged and all v0.2 rows must keep parsing. v0.3 adds optional fields below
    with safe defaults so a v0.2 row validates with all v0.3 fields absent.
    Unknown keys are rejected so provenance typos cannot be silently discarded.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # --- v0.2 (unchanged; do not reorder or drop) ---
    run_id: str
    task_id: str
    model_id: str
    execution_profile: ExecutionProfile
    backend: ExecutionBackend = LOCAL_BACKEND
    primary_pass: bool
    partial_score: float = Field(ge=0.0, le=1.0)
    cost_usd: float = Field(ge=0.0)
    latency_sec: float = Field(ge=0.0)
    failure_labels: list[str] = Field(default_factory=list)
    artifact_paths: list[str] = Field(default_factory=list)
    verifier_log_path: str | None = None
    adapter_metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime

    @field_validator("partial_score", "cost_usd", "latency_sec", mode="before")
    @classmethod
    def _require_finite_float(cls, value: object) -> object:
        if isinstance(value, (int, float)) and not math.isfinite(float(value)):
            raise ValueError("numeric field must be finite")
        return value

    # --- v0.3 additive (optional; absent => behaves as v0.2) ---
    # Four-axis identity.
    benchmark_id: str | None = None
    benchmark_version: str | None = None
    slice_id: str | None = None
    adapter_id: str | None = None
    harness_kind: str | None = None
    harness_version: str | None = None
    runtime_id: str | None = None
    runtime_version: str | None = None
    runtime_kind: RuntimeKind | None = None
    runtime_config_hash: str | None = None
    agent_id: str | None = None
    provider_id: str | None = None
    provider_config_hash: str | None = None
    judge_model_id: str | None = None
    # Attempt operational metadata.
    instance_id: str | None = None
    steps: int | None = Field(default=None, ge=0)
    token_usage: dict[str, int] | None = None
    native_score: dict[str, JsonValue] | None = None
    normalized_score: float | None = Field(default=None, ge=0.0, le=1.0)
    # Integrity / caveat labels.
    interpretation_label: InterpretationLabel | None = None
    contamination_label: ContaminationLabel | None = None
    reward_hack_risk_label: RewardHackRiskLabel | None = None
    verifier_integrity_label: VerifierIntegrityLabel | None = None
    cleanup_result: str | None = None
    # Optional structured failure class (one of the canonical taxonomy). The free-form
    # failure_labels list above is preserved for backward compat and multi-label cases.
    failure_class: FailureLabel | None = None
    # Attempt validity (live-run learnings): physical launches vs Pass@k budget.
    attempt_validity: Literal["valid", "invalid"] | None = None
    invalid_reason: str | None = None
    counts_toward_pass_at_k: bool | None = None
    physical_launch_id: str | None = None
    logical_attempt_number: int | None = Field(default=None, ge=1)
    runtime_output_cap: int | None = Field(default=None, ge=1)
    # Concrete effective-access facts. Absence preserves historical evidence;
    # these must never be inferred from RunPlan.network_policy.
    access_control_source: AccessControlSource | None = None
    egress_control: EgressControl | None = None
    repository_history: RepositoryHistory | None = None
    retrieval_audit: RetrievalAudit | None = None


# Failure classes that prove the attempt never produced a native harness/scorer
# result: launch/setup/auth/permission failures, infra stalls and timeouts,
# adapter/harness errors, and policy interruptions (see the FailureLabel
# taxonomy in domain.py). They never enter pass@k denominators or shared-instance
# accounting, regardless of what the explicit validity fields say.
INFRASTRUCTURE_FAILURE_CLASSES: frozenset[str] = frozenset(
    {
        "harness_failure",
        "runtime_launch_failure",
        "runtime_auth_failure",
        "runtime_permission_block",
        "runtime_output_unparseable",
        "runtime_context_overflow",
        "runtime_tool_failure",
        "runtime_config_drift",
        "runtime_budget_exceeded",
        "runtime_output_cap_reached",
        "runtime_no_progress_stall",
        "runtime_wall_clock_timeout",
        "materialization_failure",
        "adapter_error",
        "budget_exceeded",
        "operator_interrupted",
        "interrupted_by_harness",
        "config_failed",
        "remote_infra_failure",
        "evidence_corrupt",
        "duplicate_launch",
    }
)


def eligible_for_pass_at_k(record: EvidenceRecord) -> bool:
    """Whether a row should enter pass@k rate / Wilson CI denominators.

    Canonical rule, used by live proof, model/runtime comparison, and reports:
    an infrastructure-failure row is never eligible. The veto reads both the
    v0.3 ``failure_class`` and the frozen v0.2 ``failure_labels`` list (legacy
    rows carry only the latter), applies even when both explicit validity
    fields are absent, and cannot be overridden by an explicit
    ``counts_toward_pass_at_k=True`` stamp. Otherwise the explicit stamp wins,
    then ``attempt_validity``.
    """
    if record.failure_class is not None and record.failure_class in INFRASTRUCTURE_FAILURE_CLASSES:
        return False
    if any(label in INFRASTRUCTURE_FAILURE_CLASSES for label in record.failure_labels):
        return False
    if record.counts_toward_pass_at_k is not None:
        return record.counts_toward_pass_at_k
    return record.attempt_validity != "invalid"


def count_ineligible_pass_at_k(records: list[EvidenceRecord]) -> int:
    """Rows excluded from Pass@k denominators (invalid / output-cap policy)."""
    return sum(1 for r in records if not eligible_for_pass_at_k(r))


def _parse_line(line: str, source: str, line_no: int) -> EvidenceRecord:
    try:
        return EvidenceRecord.model_validate_json(line)
    except json.JSONDecodeError as e:
        raise EvidenceValidationError(
            f"{source}:line {line_no}: invalid JSON: {e}",
        ) from e
    except ValidationError as e:
        errs = e.errors()
        if len(errs) == 1 and errs[0].get("type") == "json_invalid":
            raise EvidenceValidationError(
                f"{source}:line {line_no}: invalid JSON: {e}",
            ) from e
        raise EvidenceValidationError(f"{source}:line {line_no}: {e}") from e


def parse_evidence_jsonl(text: str, *, source: str) -> list[EvidenceRecord]:
    """Parse already-loaded JSONL text; ``source`` labels errors."""
    rows: list[EvidenceRecord] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        rows.append(_parse_line(line, source, line_no))
    return rows


def read_evidence_jsonl(path: Path | str) -> list[EvidenceRecord]:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise BenchEvalError(f"cannot decode evidence jsonl {p} as UTF-8: {e}") from e
    except OSError as e:
        raise BenchEvalError(f"cannot read evidence jsonl {p}: {e}") from e
    return parse_evidence_jsonl(text, source=p.name)


class JsonlEvidenceSink:
    """Append ``EvidenceRecord`` as JSON lines; single-threaded only."""

    def append_jsonl(self, path: Path, record: EvidenceRecord) -> None:
        line = record.model_dump_json() + "\n"
        if append_reserved_evidence(path, line.encode("utf-8")):
            return
        target = path.resolve()
        if target.exists() and not target.is_file():
            raise BenchEvalError(f"path exists but is not a regular file: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as f:
            f.write(line)


_PHASE_NAMES: tuple[str, ...] = (
    "environment_setup",
    "agent_setup",
    "agent_execution",
    "verifier",
)


@dataclass(frozen=True, slots=True)
class EvidenceDiagnostics:
    """Normalized operational diagnostics extracted from one ``EvidenceRecord``."""

    verifier_reward: float | None
    runtime_exception_type: str | None
    runtime_exception_message: str | None
    runtime_exception_at: str | None
    dual_outcome_conflict: str | None
    phase_timings_sec: dict[str, float]


def _finite_nonneg_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) and f >= 0.0 else None


def extract_record_diagnostics(record: EvidenceRecord) -> EvidenceDiagnostics:
    """Read dual outcome, exception summary, and phase timings from an evidence row."""
    native = record.native_score or {}
    meta = record.adapter_metadata

    reward = _finite_nonneg_float(native.get("verifier_reward"))
    if reward is None and "verifier_reward" in meta:
        try:
            parsed = float(meta["verifier_reward"])
        except ValueError:
            parsed = float("nan")
        if math.isfinite(parsed) and 0.0 <= parsed <= 1.0:
            reward = parsed

    exc_type: str | None = None
    exc_msg: str | None = None
    exc_at: str | None = None
    raw_exc = native.get("runtime_exception")
    if isinstance(raw_exc, dict):
        et = raw_exc.get("exception_type")
        em = raw_exc.get("exception_message")
        ea = raw_exc.get("occurred_at")
        if isinstance(et, str) and et:
            exc_type = et
        if isinstance(em, str) and em:
            exc_msg = em
        if isinstance(ea, str) and ea:
            exc_at = ea
    if exc_type is None and meta.get("runtime_exception_type"):
        exc_type = meta["runtime_exception_type"]
    if exc_at is None and meta.get("runtime_exception_at"):
        exc_at = meta["runtime_exception_at"]

    conflict_raw = native.get("dual_outcome_conflict")
    conflict = (
        conflict_raw
        if isinstance(conflict_raw, str) and conflict_raw
        else (meta.get("dual_outcome_conflict") or None)
    )

    timings: dict[str, float] = {}
    raw_timings = native.get("phase_timings_sec")
    if isinstance(raw_timings, dict):
        for phase in _PHASE_NAMES:
            val = _finite_nonneg_float(raw_timings.get(phase))
            if val is not None:
                timings[phase] = val
    for phase in _PHASE_NAMES:
        if phase in timings:
            continue
        raw_str = meta.get(f"phase_{phase}_sec")
        if raw_str is not None:
            try:
                val = float(raw_str)
            except ValueError:
                continue
            if math.isfinite(val) and val >= 0.0:
                timings[phase] = round(val, 3)

    return EvidenceDiagnostics(
        verifier_reward=reward,
        runtime_exception_type=exc_type,
        runtime_exception_message=exc_msg,
        runtime_exception_at=exc_at,
        dual_outcome_conflict=conflict,
        phase_timings_sec=timings,
    )


def aggregate_phase_timings(records: Sequence[EvidenceRecord]) -> dict[str, float]:
    """Sum phase timings in canonical order across records carrying phase data."""
    totals: dict[str, float] = {}
    for record in records:
        timings = extract_record_diagnostics(record).phase_timings_sec
        for phase, sec in timings.items():
            totals[phase] = totals.get(phase, 0.0) + sec
    return {phase: round(totals[phase], 3) for phase in _PHASE_NAMES if phase in totals}
