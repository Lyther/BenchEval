"""Immutable portable private proof (schema ``private_proof_v1``)."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from bencheval.domain import RunPlan
from bencheval.evidence import (
    EvidenceRecord,
    eligible_for_pass_at_k,
    parse_evidence_jsonl,
    read_evidence_jsonl,
)
from bencheval.exceptions import BenchEvalError
from bencheval.hle_adapter import (
    HLE_ADAPTER_ID,
    HleDecodedJudgments,
    decode_hle_judged_bytes,
    hle_effective_model_ids,
    validate_hle_calibration_exception_replay,
)
from bencheval.live_run_manifest import (
    LiveRunProjection,
    LiveRunRecord,
    project_live_runs,
    read_live_runs,
)
from bencheval.paths import results_root as _results_root
from bencheval.report import generate_evidence_report_with_runtime_panel
from bencheval.run_bundle import _portable_private_artifact, _resolve_private_artifact, _sha256_file
from bencheval.run_isolation import (
    dir_identity_error,
    open_owned_dir_fd,
    open_untrusted_regular_leaf,
)
from bencheval.score_summary import format_native_score_line, summarize_native_scores

PROOF_SCHEMA = "private_proof_v1"
INVENTORY_SCHEMA = "private_proof_inventory_v1"
INDEX_SCHEMA = "proof_index_v1"
PROOF_ID_PREFIX = "sha256:"
_PROOF_ID_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")

ProofClassification = Literal["complete", "legacy_unverifiable"]
ProofRole = Literal[
    "proof",
    "history",
    "projection",
    "evidence",
    "run_plan",
    "report",
    "artifact",
]

_ROLE_BY_PATH: dict[str, ProofRole] = {
    "proof.json": "proof",
    "history.jsonl": "history",
    "projection.json": "projection",
    "evidence.jsonl": "evidence",
    "run-plan.json": "run_plan",
    "report.md": "report",
}
_REQUIRED_PROOF_ROLES: dict[str, ProofRole] = {
    path: role for path, role in _ROLE_BY_PATH.items() if path != "run-plan.json"
}
_AGGREGATE_ADAPTER_IDS = frozenset({"gpqa", "hle"})


@dataclass(frozen=True, slots=True)
class InventoryEntry:
    path: str
    role: ProofRole
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class PrivateProofExport:
    root: Path
    proof_id: str
    classification: ProofClassification
    classification_reason: str | None


@dataclass(frozen=True, slots=True)
class PrivateProofSummary:
    proof_id: str
    run_id: str
    path: Path
    classification: str
    classification_reason: str | None
    benchmark_id: str | None


@dataclass(frozen=True, slots=True)
class PrivateProofScan:
    """One index-bound proof inspection, including isolated object corruption."""

    proof_id: str
    run_id: str
    path: Path
    summary: PrivateProofSummary | None
    error: str | None


def default_proofs_dir() -> Path:
    return _results_root() / "proofs"


def _validate_relpath(value: str) -> str:
    if not value or "\x00" in value or "\\" in value or value.startswith("/"):
        raise BenchEvalError(f"illegal proof path: {value!r}")
    if unicodedata.normalize("NFC", value) != value:
        raise BenchEvalError(f"proof path is not NFC: {value}")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise BenchEvalError(f"illegal proof path: {value}")
    return value


def _reject_collisions(paths: list[str]) -> None:
    folded: dict[str, str] = {}
    for path in paths:
        key = path.casefold()
        prior = folded.get(key)
        if prior is not None:
            kind = "duplicate path" if prior == path else "case-fold collision"
            raise BenchEvalError(f"{kind}: {path}")
        folded[key] = path


def _role_for(rel: str) -> ProofRole:
    _validate_relpath(rel)
    if rel != "proof.json" and rel.endswith("/proof.json"):
        raise BenchEvalError(f"nested proof: {rel}")
    if rel.endswith("/inventory.json") or rel == "inventory.json":
        raise BenchEvalError(f"nested proof: {rel}")
    if rel in _ROLE_BY_PATH:
        return _ROLE_BY_PATH[rel]
    if rel.startswith("artifacts/"):
        return "artifact"
    raise BenchEvalError(f"unknown proof path: {rel}")


def _walk_on_error(error: OSError) -> None:
    raise BenchEvalError(f"cannot list proof directory {error.filename}: {error}") from error


def _iter_regular_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=_walk_on_error):
        for name in dirnames:
            path = Path(dirpath) / name
            if path.is_symlink():
                raise BenchEvalError(f"symlink rejected: {path}")
        for name in filenames:
            path = Path(dirpath) / name
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode):
                raise BenchEvalError(f"symlink rejected: {path}")
            if not stat.S_ISREG(info.st_mode):
                raise BenchEvalError(f"special file rejected: {path}")
            if info.st_nlink > 1:
                raise BenchEvalError(f"hardlink rejected: {path}")
            found.append(path)
    return found


def _prepare_output_target(path: Path) -> Path:
    requested = path.expanduser()
    if requested.is_symlink():
        raise BenchEvalError(f"proof output must not be a symlink: {requested}")
    dest = Path(os.path.abspath(requested))
    if dest.exists():
        if not dest.is_dir():
            raise BenchEvalError(f"proof output exists but is not a directory: {dest}")
        try:
            occupied = any(dest.iterdir())
        except OSError as e:
            raise BenchEvalError(f"cannot inspect proof output {dest}: {e}") from e
        if occupied:
            raise BenchEvalError(f"proof output directory must be empty or missing: {dest}")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BenchEvalError(f"cannot create proof output parent {dest.parent}: {e}") from e
    return dest


def _load_single_run_evidence(evidence_path: Path, run_id: str) -> list[EvidenceRecord]:
    records = read_evidence_jsonl(evidence_path)
    if not records:
        raise BenchEvalError("evidence is empty")
    found = {record.run_id for record in records}
    if found != {run_id}:
        raise BenchEvalError(f"evidence run_id must be exactly {run_id!r}, got {sorted(found)}")
    return records


def _history_for_run(manifest_path: Path, run_id: str) -> list[LiveRunRecord]:
    rows = [row for row in read_live_runs(manifest_path) if row.run_id == run_id]
    if not rows:
        raise BenchEvalError(f"no live-run history for {run_id!r}")
    return rows


def _normalize_history_row(row: LiveRunRecord) -> LiveRunRecord:
    updates = {
        field: None
        for field in ("evidence_path", "report_path", "bundle_path")
        if isinstance(getattr(row, field), str) and Path(str(getattr(row, field))).is_absolute()
    }
    return row.model_copy(update=updates) if updates else row


def _write_history_and_projection(dest: Path, history: list[LiveRunRecord]) -> None:
    normalized = [_normalize_history_row(row) for row in history]
    dest.joinpath("history.jsonl").write_text(
        "".join(row.model_dump_json() + "\n" for row in normalized),
        encoding="utf-8",
    )
    views = project_live_runs(normalized)
    _write_json(dest / "projection.json", _projection_payload(views[0]))


def _projection_payload(view: LiveRunProjection) -> dict[str, object]:
    return {
        "benchmark": view.benchmark,
        "bundle_path": view.bundle_path,
        "event_count": view.event_count,
        "evidence_path": view.evidence_path,
        "first_generated_at": view.first_generated_at.isoformat(),
        "host": view.host,
        "last_generated_at": view.last_generated_at.isoformat(),
        "model_id": view.model_id,
        "notes": view.notes,
        "report_path": view.report_path,
        "run_id": view.run_id,
        "runtime": view.runtime,
        "slice_id": view.slice_id,
        "status": view.status,
    }


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _require_contained_realpath(path: Path, *roots: Path) -> None:
    real = Path(os.path.realpath(path))
    for root in roots:
        try:
            real.relative_to(Path(os.path.realpath(root)))
            return
        except ValueError:
            continue
    raise BenchEvalError(f"artifact path is outside declared raw/capture roots: {path}")


def _copy_referenced_artifact(
    value: str,
    *,
    dest: Path,
    raw_root: Path,
    capture_root: Path,
) -> str:
    source = _resolve_private_artifact(value, raw_root=raw_root, capture_root=capture_root)
    _require_contained_realpath(source, raw_root, capture_root)
    portable = _portable_private_artifact(value, raw_root=raw_root, capture_root=capture_root)
    relative = f"artifacts/{portable}"
    _role_for(relative)
    target = dest / relative
    if target.exists():
        if _sha256_file(target) != _sha256_file(source):
            raise BenchEvalError(f"duplicate artifact path with different bytes: {relative}")
        return relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return relative


def _rewrite_records(
    records: list[EvidenceRecord],
    *,
    dest: Path,
    raw_root: Path,
    capture_root: Path,
) -> list[EvidenceRecord]:
    rewritten: list[EvidenceRecord] = []
    for record in records:
        verifier = record.verifier_log_path
        rewritten.append(
            record.model_copy(
                update={
                    "artifact_paths": [
                        _copy_referenced_artifact(
                            path,
                            dest=dest,
                            raw_root=raw_root,
                            capture_root=capture_root,
                        )
                        for path in record.artifact_paths
                    ],
                    "verifier_log_path": (
                        _copy_referenced_artifact(
                            verifier,
                            dest=dest,
                            raw_root=raw_root,
                            capture_root=capture_root,
                        )
                        if verifier is not None
                        else None
                    ),
                },
            ),
        )
    return rewritten


def _copy_run_plan(source: Path, dest: Path) -> tuple[ProofClassification, str | None]:
    if source.is_symlink():
        raise BenchEvalError("run-plan.json must not be a symlink")
    if source.exists() and not source.is_file():
        raise BenchEvalError("run-plan.json must be a regular file")
    if not source.is_file():
        return "legacy_unverifiable", "run_plan_missing_legacy"
    try:
        RunPlan.model_validate_json(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError, ValueError) as e:
        raise BenchEvalError(f"captured run-plan.json is not a valid RunPlan: {e}") from e
    shutil.copyfile(source, dest)
    return "complete", None


def _require_axis(actual: object, expected: object, *, axis: str) -> None:
    if not isinstance(actual, str) or not isinstance(expected, str):
        raise BenchEvalError(f"complete proof is missing required axis {axis}")
    if actual != expected:
        raise BenchEvalError(f"complete proof {axis} disagrees: {actual!r} != {expected!r}")


def _require_optional_axis(actual: object, expected: str | None, *, axis: str) -> None:
    if expected is None:
        if actual is not None:
            raise BenchEvalError(f"complete proof {axis} disagrees: {actual!r} != {expected!r}")
        return
    _require_axis(actual, expected, axis=axis)


def is_bound_aggregate_population(plan: RunPlan, records: list[EvidenceRecord]) -> bool:
    if plan.adapter_id not in _AGGREGATE_ADAPTER_IDS or len(records) != 1:
        return False
    record = records[0]
    expected_id = f"{plan.benchmark_id}-{plan.slice_id}-aggregate"
    if record.instance_id != expected_id:
        return False
    metadata = record.adapter_metadata
    native = record.native_score
    if not isinstance(metadata, Mapping) or metadata.get("evidence_shape") != "aggregate_slice":
        return False
    planned_slots = native.get("planned_sample_slots") if isinstance(native, Mapping) else None
    return (
        isinstance(planned_slots, int)
        and not isinstance(planned_slots, bool)
        and planned_slots == len(plan.instances)
    )


_is_bound_aggregate_population = is_bound_aggregate_population


def planned_population_mismatch(
    plan: RunPlan,
    records: Sequence[EvidenceRecord],
) -> str | None:
    """Return a deterministic reason when ``records`` do not match ``plan.instances``."""
    planned_ids = [instance.instance_id for instance in plan.instances]
    if len(set(planned_ids)) != len(planned_ids):
        return "plan contains duplicate instance ids"
    record_list = list(records)
    if not record_list:
        return (
            f"planned population mismatch (expected {len(planned_ids)} planned instances): "
            "empty evidence"
        )
    if is_bound_aggregate_population(plan, record_list):
        return None
    if any(
        isinstance(row.adapter_metadata, Mapping)
        and row.adapter_metadata.get("evidence_shape") == "aggregate_slice"
        for row in record_list
    ):
        return (
            "aggregate evidence does not match planned slice population "
            f"({len(plan.instances)} planned samples)"
        )
    observed_ids: list[str] = []
    for record in record_list:
        if not isinstance(record.instance_id, str) or not record.instance_id.strip():
            return "instance is not in the planned population"
        observed_ids.append(record.instance_id)
    planned_counts = Counter(planned_ids)
    observed_counts = Counter(observed_ids)
    if observed_counts != planned_counts:
        missing = sorted((planned_counts - observed_counts).elements())
        extra = sorted((observed_counts - planned_counts).elements())
        duplicates = sorted(
            instance_id
            for instance_id, count in observed_counts.items()
            if count > planned_counts.get(instance_id, 0)
        )
        return (
            f"planned population mismatch (expected {len(planned_ids)} planned instances) "
            f"missing={missing} extra={extra} duplicates={duplicates}"
        )
    return None


def _parse_positive_budget_int(value: object, *, label: str) -> int:
    if isinstance(value, bool):
        raise BenchEvalError(f"invalid {label}: boolean value is not allowed")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = int(value.strip())
        except ValueError as exc:
            raise BenchEvalError(f"invalid {label}: {value!r}") from exc
    else:
        raise BenchEvalError(f"invalid {label}: {value!r}")
    if parsed <= 0:
        raise BenchEvalError(f"{label} must be > 0, got {parsed}")
    return parsed


def planned_identity_mismatch(
    plan: RunPlan,
    records: Sequence[EvidenceRecord],
    *,
    check_effective_judge: bool = True,
) -> str | None:
    """Return a deterministic reason when any record disagrees with ``plan`` axes.

    Shared between ``_assert_complete_identity`` (private proof verification/export),
    ``explain_private_proof`` (offline proof verification), and
    ``qualify_planned_evidence`` (live-run registration) so all paths enforce
    the same plan-to-record execution and scoring-protocol identity contract.
    """
    for record in records:
        for axis, actual, expected in (
            ("benchmark", record.benchmark_id, plan.benchmark_id),
            ("slice", record.slice_id, plan.slice_id),
            ("model", record.model_id, plan.model_id),
            ("adapter", record.adapter_id, plan.adapter_id),
            ("harness", record.harness_kind, plan.harness_kind),
            ("provider", record.provider_id, plan.provider_id),
        ):
            if not isinstance(actual, str) or not isinstance(expected, str):
                return f"is missing required axis {axis}"
            if actual != expected:
                return f"{axis} disagrees: {actual!r} != {expected!r}"
        for axis, actual, expected in (
            ("runtime", record.runtime_id, plan.runtime_id),
            ("agent", record.agent_id, plan.agent_id),
            ("judge_model_id", record.judge_model_id, plan.judge_model_id),
        ):
            if expected is None:
                if actual is not None:
                    return f"{axis} disagrees: {actual!r} != {expected!r}"
            elif not isinstance(actual, str) or actual != expected:
                return f"{axis} disagrees: {actual!r} != {expected!r}"

        meta = record.adapter_metadata if isinstance(record.adapter_metadata, Mapping) else {}
        native = record.native_score if isinstance(record.native_score, Mapping) else {}

        # Reconcile secondary judge_model_id and effective_judge_model_id stamps when present.
        expected_effective_judge: str | None = None
        if plan.judge_model_id is not None:
            if plan.adapter_id == HLE_ADAPTER_ID:
                _, expected_effective_judge = hle_effective_model_ids(plan)
            elif plan.judge_binding_snapshot is not None:
                expected_effective_judge = plan.judge_binding_snapshot.api_model
            else:
                expected_effective_judge = plan.judge_model_id
            for source_name, recorded_judge in (
                ("adapter_metadata.judge_model_id", meta.get("judge_model_id")),
                ("native_score.judge_model_id", native.get("judge_model_id")),
            ):
                if recorded_judge is not None and recorded_judge != plan.judge_model_id:
                    return (
                        f"{source_name} disagrees with plan.judge_model_id: "
                        f"{recorded_judge!r} != {plan.judge_model_id!r}"
                    )

        if check_effective_judge:
            raw_meta_eff_judge = meta.get("effective_judge_model_id")
            raw_native_eff_judge = native.get("effective_judge_model_id")
            for source_name, raw_val in (
                ("adapter_metadata.effective_judge_model_id", raw_meta_eff_judge),
                ("native_score.effective_judge_model_id", raw_native_eff_judge),
            ):
                if raw_val is not None and (not isinstance(raw_val, str) or not raw_val.strip()):
                    return f"{source_name} must be a non-empty string, got {raw_val!r}"
            meta_eff_judge = (
                raw_meta_eff_judge.strip() if isinstance(raw_meta_eff_judge, str) else None
            )
            native_eff_judge = (
                raw_native_eff_judge.strip() if isinstance(raw_native_eff_judge, str) else None
            )
            if (
                meta_eff_judge is not None
                and native_eff_judge is not None
                and meta_eff_judge != native_eff_judge
            ):
                return (
                    f"adapter_metadata.effective_judge_model_id ({meta_eff_judge!r}) "
                    f"disagrees with native_score.effective_judge_model_id ({native_eff_judge!r})"
                )
            if expected_effective_judge is None:
                if meta_eff_judge is not None or native_eff_judge is not None:
                    return "effective_judge_model_id is present but plan.judge_model_id is None"
            else:
                for source_name, eff_val in (
                    ("adapter_metadata.effective_judge_model_id", meta_eff_judge),
                    ("native_score.effective_judge_model_id", native_eff_judge),
                ):
                    if eff_val is not None and eff_val != expected_effective_judge:
                        return (
                            f"{source_name} disagrees with planned effective judge: "
                            f"{eff_val!r} != {expected_effective_judge!r}"
                        )

        # Reconcile every present HLE prediction budget representation against the plan.
        meta_raw = meta.get("hle_requested_max_completion_tokens")
        native_raw = native.get("requested_max_completion_tokens")
        try:
            meta_cap = (
                _parse_positive_budget_int(
                    meta_raw, label="adapter_metadata.hle_requested_max_completion_tokens"
                )
                if meta_raw is not None
                else None
            )
            native_cap = (
                _parse_positive_budget_int(
                    native_raw, label="native_score.requested_max_completion_tokens"
                )
                if native_raw is not None
                else None
            )
        except BenchEvalError as exc:
            return str(exc)
        if meta_cap is not None and native_cap is not None and meta_cap != native_cap:
            return (
                f"adapter_metadata.hle_requested_max_completion_tokens ({meta_cap}) "
                f"disagrees with native_score.requested_max_completion_tokens ({native_cap})"
            )
        plan_cap = getattr(plan, "max_completion_tokens", None)
        if plan_cap is not None:
            if meta_cap is not None and meta_cap != plan_cap:
                return (
                    f"adapter_metadata.hle_requested_max_completion_tokens ({meta_cap}) "
                    f"disagrees with plan.max_completion_tokens ({plan_cap})"
                )
            if native_cap is not None and native_cap != plan_cap:
                return (
                    f"native_score.requested_max_completion_tokens ({native_cap}) "
                    f"disagrees with plan.max_completion_tokens ({plan_cap})"
                )
    return None


def _assert_complete_identity(
    *,
    plan: RunPlan,
    records: list[EvidenceRecord],
    history: list[LiveRunRecord],
    projection: dict[str, object],
) -> None:
    planned_ids = [instance.instance_id for instance in plan.instances]
    if len(set(planned_ids)) != len(planned_ids):
        raise BenchEvalError("complete proof plan contains duplicate instance ids")
    if not records:
        raise BenchEvalError("complete proof is missing required axis evidence")
    identity_err = planned_identity_mismatch(plan, records, check_effective_judge=False)
    if identity_err is not None:
        raise BenchEvalError(f"complete proof {identity_err}")
    observed_ids = [record.instance_id for record in records]
    if any(instance_id is None for instance_id in observed_ids):
        raise BenchEvalError("complete proof instance is not in the planned population")
    mismatch = planned_population_mismatch(plan, records)
    if mismatch is not None:
        raise BenchEvalError(f"complete proof {mismatch}")
    for row in history:
        if row.benchmark is not None:
            _require_axis(row.benchmark, plan.benchmark_id, axis="benchmark")
        if row.slice_id is not None:
            _require_axis(row.slice_id, plan.slice_id, axis="slice")
        _require_axis(row.model_id, plan.model_id, axis="model")
        if row.runtime is not None:
            _require_optional_axis(row.runtime, plan.runtime_id, axis="runtime")
    _require_axis(projection.get("benchmark"), plan.benchmark_id, axis="benchmark")
    _require_axis(projection.get("slice_id"), plan.slice_id, axis="slice")
    _require_axis(projection.get("model_id"), plan.model_id, axis="model")
    _require_optional_axis(projection.get("runtime"), plan.runtime_id, axis="runtime")


def _canonical_inventory_bytes(entries: list[InventoryEntry]) -> bytes:
    payload = {
        "files": [
            {"path": entry.path, "role": entry.role, "sha256": entry.sha256, "size": entry.size}
            for entry in sorted(entries, key=lambda item: item.path)
        ],
        "schema_version": INVENTORY_SCHEMA,
    }
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return text.encode("utf-8")


def _collect_inventory(root: Path) -> list[InventoryEntry]:
    entries: list[InventoryEntry] = []
    for path in _iter_regular_files(root):
        relative = path.relative_to(root).as_posix()
        if relative == "inventory.json":
            continue
        entries.append(
            InventoryEntry(
                path=relative,
                role=_role_for(relative),
                size=path.stat().st_size,
                sha256=_sha256_file(path),
            ),
        )
    _reject_collisions([entry.path for entry in entries])
    return entries


def _write_inventory(root: Path) -> str:
    payload = _canonical_inventory_bytes(_collect_inventory(root))
    (root / "inventory.json").write_bytes(payload)
    return f"{PROOF_ID_PREFIX}{hashlib.sha256(payload).hexdigest()}"


def export_private_proof(
    *,
    run_id: str,
    evidence_path: Path,
    artifacts_dir: Path,
    manifest_path: Path,
    output_dir: Path,
    capture_dir: Path | None = None,
) -> PrivateProofExport:
    records = _load_single_run_evidence(evidence_path, run_id)
    raw_root = artifacts_dir.resolve()
    capture_root = (
        capture_dir.resolve()
        if capture_dir is not None
        else (artifacts_dir.parent / f"{artifacts_dir.name}.capture").resolve()
    )
    dest = _prepare_output_target(output_dir)
    with tempfile.TemporaryDirectory(prefix=f".{dest.name}.", dir=dest.parent) as temp_root:
        staged = Path(temp_root) / "proof"
        staged.mkdir()
        rewritten = _rewrite_records(
            records,
            dest=staged,
            raw_root=raw_root,
            capture_root=capture_root,
        )
        staged.joinpath("evidence.jsonl").write_text(
            "".join(record.model_dump_json() + "\n" for record in rewritten),
            encoding="utf-8",
        )
        staged.joinpath("report.md").write_text(
            generate_evidence_report_with_runtime_panel(rewritten),
            encoding="utf-8",
        )
        classification, reason = _copy_run_plan(
            raw_root / "run-plan.json",
            staged / "run-plan.json",
        )
        history = _history_for_run(manifest_path, run_id)
        _write_history_and_projection(staged, history)
        if classification == "complete":
            plan = RunPlan.model_validate_json(
                (staged / "run-plan.json").read_text(encoding="utf-8"),
            )
            views = project_live_runs([_normalize_history_row(row) for row in history])
            _assert_complete_identity(
                plan=plan,
                records=rewritten,
                history=history,
                projection=_projection_payload(views[0]),
            )
        _write_json(
            staged / "proof.json",
            {
                "classification": classification,
                "classification_reason": reason,
                "run_id": run_id,
                "schema_version": PROOF_SCHEMA,
            },
        )
        proof_id = _write_inventory(staged)
        try:
            os.replace(staged, dest)
        except OSError as e:
            raise BenchEvalError(f"cannot finalize proof output {dest}: {e}") from e
    return PrivateProofExport(dest, proof_id, classification, reason)


def _reject_publication_derivative(root: Path) -> None:
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(data, dict) or data.get("schema_version") != "run_bundle_v1":
        return
    kind = "public redacted" if data.get("redaction") == "public" else "publication"
    raise BenchEvalError(f"{kind} bundles cannot verify as private proof")


def _parse_inventory(raw: bytes) -> list[InventoryEntry]:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BenchEvalError(f"invalid inventory.json: {e}") from e
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("schema_version") != INVENTORY_SCHEMA:
        raise BenchEvalError("inventory.json is not a private proof inventory")
    if not isinstance(files, list):
        raise BenchEvalError("inventory.json files must be a list")
    entries: list[InventoryEntry] = []
    for item in files:
        if not isinstance(item, dict):
            raise BenchEvalError("inventory entry must be an object")
        path = item.get("path")
        role = item.get("role")
        sha256 = item.get("sha256")
        size = item.get("size")
        if not isinstance(path, str) or not isinstance(sha256, str):
            raise BenchEvalError("inventory entry is missing path/sha256")
        if role not in _ROLE_BY_PATH.values() and role != "artifact":
            raise BenchEvalError(f"unknown inventory role: {role!r}")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise BenchEvalError(f"invalid inventory size for {path}")
        entries.append(InventoryEntry(path=path, role=role, size=size, sha256=sha256))
    _reject_collisions([entry.path for entry in entries])
    if raw != _canonical_inventory_bytes(entries):
        raise BenchEvalError("inventory.json is not canonical")
    roles_by_path = {entry.path: entry.role for entry in entries}
    for path, role in _REQUIRED_PROOF_ROLES.items():
        if roles_by_path.get(path) != role:
            raise BenchEvalError(f"required proof role is missing: {path} ({role})")
    return entries


def _read_proof_history(path: Path) -> list[LiveRunRecord]:
    try:
        rows = [
            LiveRunRecord.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError, ValidationError, ValueError) as e:
        raise BenchEvalError(f"invalid history.jsonl: {e}") from e
    return rows


def _load_json_object(path: Path, *, role: str) -> dict[str, object]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise BenchEvalError(f"invalid {role}: {e}") from e
    if not isinstance(data, dict):
        raise BenchEvalError(f"{role} must be an object")
    return data


def _assert_run_id_coherence(root: Path, run_id: str) -> None:
    evidence_ids = {row.run_id for row in read_evidence_jsonl(root / "evidence.jsonl")}
    history = _read_proof_history(root / "history.jsonl")
    if not history:
        raise BenchEvalError("history.jsonl is empty")
    views = project_live_runs(history)
    if not views:
        raise BenchEvalError("history.jsonl produced no projection")
    history_ids = {row.run_id for row in history}
    stored = _load_json_object(root / "projection.json", role="projection.json")
    derived = _projection_payload(views[0])
    if evidence_ids != {run_id} or history_ids != {run_id}:
        raise BenchEvalError(f"proof run_id is not coherent for {run_id!r}")
    if stored != derived or stored.get("run_id") != run_id:
        raise BenchEvalError("stored projection does not match derived history")


def _assert_classification(root: Path, meta: dict[str, object]) -> None:
    classification = meta.get("classification")
    reason = meta.get("classification_reason")
    plan = root / "run-plan.json"
    if classification == "complete":
        if reason is not None:
            raise BenchEvalError("complete proof cannot carry a classification_reason")
        try:
            RunPlan.model_validate_json(plan.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValidationError, ValueError) as e:
            raise BenchEvalError(f"complete proof has an invalid run-plan.json: {e}") from e
        return
    if classification == "legacy_unverifiable":
        if reason != "run_plan_missing_legacy":
            raise BenchEvalError("legacy proof requires run_plan_missing_legacy")
        if plan.exists():
            raise BenchEvalError("legacy proof must not invent a run-plan.json")
        return
    raise BenchEvalError(f"unknown proof classification: {classification!r}")


def _assert_references_inventoried(root: Path, inventory_paths: set[str]) -> None:
    for record in read_evidence_jsonl(root / "evidence.jsonl"):
        values = [*record.artifact_paths]
        if record.verifier_log_path is not None:
            values.append(record.verifier_log_path)
        for value in values:
            _validate_relpath(value)
            if value not in inventory_paths or not (root / value).is_file():
                raise BenchEvalError(f"referenced artifact is not inventoried: {value}")


def verify_private_proof(root: Path, *, expected_proof_id: str | None = None) -> str:
    proof_root = root.resolve()
    if not proof_root.is_dir():
        raise BenchEvalError(f"proof root is not a directory: {proof_root}")
    _reject_publication_derivative(proof_root)
    inventory_path = proof_root / "inventory.json"
    if not inventory_path.is_file() or inventory_path.is_symlink():
        raise BenchEvalError("private_proof_v1 inventory.json is missing")
    raw = inventory_path.read_bytes()
    proof_id = f"{PROOF_ID_PREFIX}{hashlib.sha256(raw).hexdigest()}"
    if expected_proof_id is not None and expected_proof_id != proof_id:
        raise BenchEvalError("proof digest does not match expected value")
    entries = _parse_inventory(raw)
    disk = {
        path.relative_to(proof_root).as_posix()
        for path in _iter_regular_files(proof_root)
        if path.relative_to(proof_root).as_posix() != "inventory.json"
    }
    listed = {entry.path for entry in entries}
    if disk != listed:
        extra = disk - listed
        missing = listed - disk
        raise BenchEvalError(f"proof file-set mismatch extra={extra} missing={missing}")
    for entry in entries:
        path = proof_root / entry.path
        if path.stat().st_size != entry.size or _sha256_file(path) != entry.sha256:
            raise BenchEvalError(f"proof digest mismatch: {entry.path}")
        if _role_for(entry.path) != entry.role:
            raise BenchEvalError(f"proof role mismatch: {entry.path}")
    meta = _load_json_object(proof_root / "proof.json", role="proof.json")
    if meta.get("schema_version") != PROOF_SCHEMA:
        raise BenchEvalError("proof.json is not private_proof_v1")
    run_id = meta.get("run_id")
    if not isinstance(run_id, str):
        raise BenchEvalError("proof.json is missing run_id")
    _assert_run_id_coherence(proof_root, run_id)
    _assert_classification(proof_root, meta)
    if meta.get("classification") == "complete":
        plan = RunPlan.model_validate_json(
            (proof_root / "run-plan.json").read_text(encoding="utf-8"),
        )
        history = _read_proof_history(proof_root / "history.jsonl")
        stored = _load_json_object(proof_root / "projection.json", role="projection.json")
        _assert_complete_identity(
            plan=plan,
            records=read_evidence_jsonl(proof_root / "evidence.jsonl"),
            history=history,
            projection=stored,
        )
    _assert_references_inventoried(proof_root, listed)
    return proof_id


@dataclass(frozen=True, slots=True)
class VerifiedProofInputs:
    """Bytes of one verified proof, read once through a held root descriptor.

    ``evidence_sha256`` is the digest of exactly the bytes ``records`` were
    parsed from, and every byte read matched the verified inventory, so a
    downstream lock can bind what was analysed rather than a pathname.
    """

    proof_id: str
    run_id: str
    classification: str
    evidence_sha256: str
    records: tuple[EvidenceRecord, ...]
    run_plan: RunPlan | None
    # Inventory-bound bytes of ``artifacts/raw/study/variant-manifest.json`` when
    # the run retained one (derived BFCL runs); None otherwise.
    variant_manifest: bytes | None = None
    # Inventory-bound bytes of every derived data file the manifest declares and
    # the proof retains, keyed by proof-relative path. A declared file the proof
    # does not retain is simply absent; the report decides what that means.
    variant_derived_files: Mapping[str, bytes] = field(default_factory=dict)
    # Inventory-bound bytes of ``artifacts/raw/execution/bfcl-registration.json``
    # when the run staged a configured BFCL registration; None otherwise.
    registration_manifest: bytes | None = None


VARIANT_MANIFEST_PROOF_PATH = "artifacts/raw/study/variant-manifest.json"
REGISTRATION_MANIFEST_PROOF_PATH = "artifacts/raw/execution/bfcl-registration.json"
_RAW_ARTIFACT_PREFIX = "artifacts/raw/"


def variant_derived_proof_path(package_dir: str, rel: str) -> str:
    """Proof-relative path of an overlay data file the variant manifest declares."""
    return f"{_RAW_ARTIFACT_PREFIX}{package_dir.strip('/')}/{rel}"


def _variant_derived_paths(manifest: bytes) -> list[str]:
    """Proof-relative paths the manifest declares; a malformed manifest declares nothing.

    Only well-formed single-directory components are returned, so nothing here
    can name a path outside the held proof root; the caller additionally reads
    only paths the verified inventory lists.
    """
    try:
        raw = json.loads(manifest.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return []
    overlay = raw.get("overlay") if isinstance(raw, dict) else None
    if not isinstance(overlay, dict):
        return []
    package_dir = overlay.get("package_dir")
    files = overlay.get("derived_files")
    if not isinstance(package_dir, str) or not isinstance(files, dict):
        return []
    paths: list[str] = []
    for rel in files:
        candidate = variant_derived_proof_path(package_dir, str(rel))
        if any(part in {"", ".", ".."} for part in candidate.split("/")):
            continue
        paths.append(candidate)
    return sorted(set(paths))


def _read_verified_nested(root_fd: int, relpath: str, entry: InventoryEntry) -> bytes:
    """Read an inventoried nested file, descending without following any link."""
    parts = relpath.split("/")
    fds: list[int] = []
    try:
        current = root_fd
        for part in parts[:-1]:
            try:
                current = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current
                )
            except OSError as e:
                raise BenchEvalError(f"proof path component {part!r} unreadable: {e}") from e
            fds.append(current)
        return _read_verified_leaf(current, parts[-1], entry)
    finally:
        for fd in fds:
            os.close(fd)


def _read_verified_leaf(dir_fd: int, name: str, entry: InventoryEntry | None) -> bytes:
    """Read ``name`` beneath the held proof root and prove it is the inventoried file."""
    try:
        fd = open_untrusted_regular_leaf(name, dir_fd=dir_fd)
    except OSError as e:
        raise BenchEvalError(f"proof file {name} is not a readable regular file: {e}") from e
    try:
        with os.fdopen(fd, "rb") as handle:
            data = handle.read()
    except OSError as e:
        raise BenchEvalError(f"cannot read proof file {name}: {e}") from e
    if entry is not None and (len(data) != entry.size or _sha256_bytes(data) != entry.sha256):
        raise BenchEvalError(f"proof file {name} changed after verification")
    return data


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_verified_proof_inputs(
    root: Path,
    *,
    require_complete: bool,
    expected_proof_id: str | None = None,
) -> VerifiedProofInputs:
    """Verify ``root`` then load its evidence and plan from inventory-bound bytes."""
    proof_root = root.resolve()
    proof_id = verify_private_proof(proof_root, expected_proof_id=expected_proof_id)
    try:
        dir_fd = os.open(proof_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as e:
        raise BenchEvalError(f"cannot hold proof root {proof_root}: {e}") from e
    try:
        inventory_raw = _read_verified_leaf(dir_fd, "inventory.json", None)
        rechecked_id = f"{PROOF_ID_PREFIX}{_sha256_bytes(inventory_raw)}"
        if rechecked_id != proof_id or (
            expected_proof_id is not None and rechecked_id != expected_proof_id
        ):
            raise BenchEvalError("proof inventory changed after verification")
        entries = {entry.path: entry for entry in _parse_inventory(inventory_raw)}
        meta_raw = _read_verified_leaf(dir_fd, "proof.json", entries["proof.json"])
        meta = json.loads(meta_raw.decode("utf-8"))
        classification = str(meta.get("classification"))
        run_id = meta.get("run_id")
        if not isinstance(run_id, str):
            raise BenchEvalError("proof.json is missing run_id")
        if require_complete and classification != "complete":
            raise BenchEvalError(
                f"proof {proof_id} is {classification}; a complete proof with a captured "
                "run plan is required",
            )
        evidence_raw = _read_verified_leaf(dir_fd, "evidence.jsonl", entries["evidence.jsonl"])
        try:
            evidence_text = evidence_raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise BenchEvalError(f"proof evidence.jsonl is not UTF-8: {e}") from e
        records = parse_evidence_jsonl(evidence_text, source="evidence.jsonl")
        plan: RunPlan | None = None
        if "run-plan.json" in entries:
            plan_raw = _read_verified_leaf(dir_fd, "run-plan.json", entries["run-plan.json"])
            try:
                plan = RunPlan.model_validate_json(plan_raw)
            except ValidationError as e:
                raise BenchEvalError(f"proof run-plan.json is invalid: {e}") from e
        variant_raw: bytes | None = None
        derived_files: dict[str, bytes] = {}
        if VARIANT_MANIFEST_PROOF_PATH in entries:
            variant_raw = _read_verified_nested(
                dir_fd, VARIANT_MANIFEST_PROOF_PATH, entries[VARIANT_MANIFEST_PROOF_PATH]
            )
            for relpath in _variant_derived_paths(variant_raw):
                if relpath in entries:
                    derived_files[relpath] = _read_verified_nested(
                        dir_fd, relpath, entries[relpath]
                    )
        registration_raw: bytes | None = None
        if REGISTRATION_MANIFEST_PROOF_PATH in entries:
            registration_raw = _read_verified_nested(
                dir_fd,
                REGISTRATION_MANIFEST_PROOF_PATH,
                entries[REGISTRATION_MANIFEST_PROOF_PATH],
            )
    finally:
        os.close(dir_fd)
    return VerifiedProofInputs(
        proof_id=proof_id,
        run_id=run_id,
        classification=classification,
        evidence_sha256=f"{PROOF_ID_PREFIX}{_sha256_bytes(evidence_raw)}",
        records=tuple(records),
        run_plan=plan,
        variant_manifest=variant_raw,
        variant_derived_files=derived_files,
        registration_manifest=registration_raw,
    )


_LIMIT_SLOT_RE = re.compile(r"^limit-\d+$")
_EXPLAIN_ACCURACY_TOL = 1e-9
_EXPLAIN_LIMITATIONS = (
    "Verification establishes agreement between the retained evidence and the inventoried "
    "authority bytes inside this private proof.",
    "It does not authenticate the producer, certify task or answer-key quality, or grant "
    "admission or model-ranking rights.",
)
_STDERR_COMBINED_SCOPE_NOTE = (
    "Inventoried stderr.log combines prediction and judge phases; this check verifies "
    "consistency with the recorded post-artifact small-slice calibration exception and "
    "cannot independently reconstruct process history."
)


@dataclass(frozen=True, slots=True)
class ProofExplanation:
    """Verified, text-free offline explanation of one complete ``private_proof_v1``."""

    proof_id: str
    run_id: str
    classification: str
    benchmark_id: str
    slice_id: str
    benchmark_version: str | None
    adapter_id: str
    model_id: str
    effective_model_id: str | None
    judge_model_id: str | None
    effective_judge_model_id: str | None
    interpretation_label: str | None
    scoring_authority: str
    evidence_shape: str
    score_status: Literal["verified", "unavailable"]
    unit: str
    planned_slots: int
    native_correct: int | None
    native_total: int | None
    native_accuracy: float | None
    whole_slice_outcome: Literal["passed", "failed", "no_verdict"]
    observed_coverage: dict[str, object]
    protocol_capture: dict[str, object]
    source_artifact_relpath: str | None
    source_artifact_sha256: str | None
    stderr_artifact_relpath: str | None
    stderr_artifact_sha256: str | None
    failure_classes: tuple[str, ...] = ()
    caveats: tuple[str, ...] = ()
    reason_codes: tuple[str, ...] = ()
    limitations: tuple[str, ...] = _EXPLAIN_LIMITATIONS
    summary_line: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "proof_id": self.proof_id,
            "run_id": self.run_id,
            "classification": self.classification,
            "benchmark_id": self.benchmark_id,
            "slice_id": self.slice_id,
            "benchmark_version": self.benchmark_version,
            "adapter_id": self.adapter_id,
            "model_id": self.model_id,
            "effective_model_id": self.effective_model_id,
            "judge_model_id": self.judge_model_id,
            "effective_judge_model_id": self.effective_judge_model_id,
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
            "observed_coverage": dict(self.observed_coverage),
            "protocol_capture": dict(self.protocol_capture),
            "source_artifact_relpath": self.source_artifact_relpath,
            "source_artifact_sha256": self.source_artifact_sha256,
            "stderr_artifact_relpath": self.stderr_artifact_relpath,
            "stderr_artifact_sha256": self.stderr_artifact_sha256,
            "failure_classes": list(self.failure_classes),
            "caveats": list(self.caveats),
            "reason_codes": list(self.reason_codes),
            "limitations": list(self.limitations),
            "summary_line": self.summary_line,
        }


def _hle_record_claims_score(record: EvidenceRecord) -> bool:
    native = record.native_score if isinstance(record.native_score, Mapping) else {}
    meta = record.adapter_metadata if isinstance(record.adapter_metadata, Mapping) else {}
    return bool(
        any(key in native for key in ("accuracy", "correct", "total"))
        or meta.get("score_source") == "official"
        or meta.get("judge_exit_interpretation") is not None
        or native.get("judge_exit_interpretation") is not None
        or record.primary_pass
        or eligible_for_pass_at_k(record)
    )


def _planned_item_identity_kind(plan: RunPlan) -> str:
    if all(_LIMIT_SLOT_RE.match(inst.instance_id) for inst in plan.instances):
        return "unknown_limit_slots"
    return "declared_instance_ids"


def _requested_hle_budget_info(
    plan: RunPlan,
    meta: Mapping[str, str],
    native: Mapping[str, object] | None = None,
) -> tuple[int | None, str]:
    plan_cap = getattr(plan, "max_completion_tokens", None)
    meta_raw = meta.get("hle_requested_max_completion_tokens")
    native_raw = native.get("requested_max_completion_tokens") if native is not None else None
    meta_cap = (
        _parse_positive_budget_int(
            meta_raw, label="adapter_metadata.hle_requested_max_completion_tokens"
        )
        if meta_raw is not None
        else None
    )
    native_cap = (
        _parse_positive_budget_int(native_raw, label="native_score.requested_max_completion_tokens")
        if native_raw is not None
        else None
    )
    if meta_cap is not None and native_cap is not None and meta_cap != native_cap:
        raise BenchEvalError(
            f"adapter_metadata.hle_requested_max_completion_tokens ({meta_cap}) disagrees with "
            f"native_score.requested_max_completion_tokens ({native_cap})",
        )
    recorded_cap = meta_cap if meta_cap is not None else native_cap
    if plan_cap is not None and recorded_cap is not None and plan_cap != recorded_cap:
        raise BenchEvalError(
            f"plan.max_completion_tokens ({plan_cap}) disagrees with "
            f"recorded requested_max_completion_tokens ({recorded_cap})",
        )
    if recorded_cap is not None:
        return recorded_cap, "captured_from_launch_and_plan" if plan_cap is not None else "captured"
    if plan_cap is not None:
        return plan_cap, "declared_in_plan_not_launched"
    return None, "unknown_not_captured"


def _optional_str_val(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def explain_private_proof(
    root: Path,
    *,
    expected_proof_id: str | None = None,
) -> ProofExplanation:
    """Verify a copied private proof and explain its native score from inventoried bytes.

    Currently supports complete HLE proofs (architecture §25.2). Reuses
    ``verify_private_proof`` (without altering its verdict or bytes), binds any
    ``expected_proof_id`` to the same held directory descriptor and inventory,
    and reads only explicitly referenced inventoried artifacts on demand.
    """
    proof_root = root.resolve()
    proof_id = verify_private_proof(proof_root, expected_proof_id=expected_proof_id)
    try:
        dir_fd = os.open(proof_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise BenchEvalError(f"cannot hold proof root {proof_root}: {exc}") from exc
    try:
        inventory_raw = _read_verified_leaf(dir_fd, "inventory.json", None)
        rechecked_id = f"{PROOF_ID_PREFIX}{_sha256_bytes(inventory_raw)}"
        if rechecked_id != proof_id or (
            expected_proof_id is not None and rechecked_id != expected_proof_id
        ):
            raise BenchEvalError("proof inventory changed after verification")
        entries = {entry.path: entry for entry in _parse_inventory(inventory_raw)}
        meta_raw = _read_verified_leaf(dir_fd, "proof.json", entries["proof.json"])
        meta = json.loads(meta_raw.decode("utf-8"))
        classification = str(meta.get("classification"))
        run_id = meta.get("run_id")
        if not isinstance(run_id, str):
            raise BenchEvalError("proof.json is missing run_id")
        if classification != "complete":
            raise BenchEvalError(
                f"proof {proof_id} is {classification}; a complete proof with a captured "
                "run plan is required for proof explain",
            )
        if "run-plan.json" not in entries:
            raise BenchEvalError(f"complete proof {proof_id} is missing run-plan.json")
        plan_raw = _read_verified_leaf(dir_fd, "run-plan.json", entries["run-plan.json"])
        try:
            plan = RunPlan.model_validate_json(plan_raw)
        except ValidationError as exc:
            raise BenchEvalError(f"proof run-plan.json is invalid: {exc}") from exc
        if plan.adapter_id != HLE_ADAPTER_ID:
            raise BenchEvalError(
                f"proof explain is not supported for adapter {plan.adapter_id!r} "
                "(currently supported: 'hle'); use `bencheval proof verify` and "
                "`bencheval report` for recorded units",
            )

        evidence_raw = _read_verified_leaf(dir_fd, "evidence.jsonl", entries["evidence.jsonl"])
        try:
            evidence_text = evidence_raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BenchEvalError(f"proof evidence.jsonl is not UTF-8: {exc}") from exc
        records = parse_evidence_jsonl(evidence_text, source="evidence.jsonl")
        if not records:
            raise BenchEvalError("proof evidence.jsonl contains no records")

        identity_err = planned_identity_mismatch(plan, records, check_effective_judge=True)
        if identity_err is not None:
            raise BenchEvalError(f"proof evidence disagrees with captured run plan: {identity_err}")

        summaries = summarize_native_scores(records)
        if len(summaries) != 1:
            raise BenchEvalError(
                f"expected a single run configuration in proof evidence, found {len(summaries)}",
            )
        summary = summaries[0]
        if summary.score_status == "invalid_or_conflicting":
            raise BenchEvalError(
                "recorded evidence is inconsistent: " + ", ".join(summary.reason_codes),
            )

        planned_slots = len(plan.instances)
        planned_id_kind = _planned_item_identity_kind(plan)

        # Case 1: Complete proof of a failed / unscored HLE run (e.g. prelaunch drift C & D,
        # or a clean unscored harness failure where no score was claimed).
        if not any(_hle_record_claims_score(row) for row in records):
            if summary.score_status != "unavailable":
                raise BenchEvalError(
                    f"unexpected score_status {summary.score_status!r} for unscored HLE proof",
                )
            first_meta = (
                records[0].adapter_metadata
                if isinstance(records[0].adapter_metadata, Mapping)
                else {}
            )
            first_native = (
                records[0].native_score if isinstance(records[0].native_score, Mapping) else {}
            )
            req_cap, req_cap_status = _requested_hle_budget_info(plan, first_meta, first_native)
            failed_phase = _optional_str_val(first_meta.get("hle_failed_phase"))
            judge_launched_flag = first_meta.get("hle_judge_launched")
            pred_completed_flag = first_meta.get("hle_prediction_completed")
            last_cmd_str = _optional_str_val(first_meta.get("hle_command")) or ""
            judge_cmd_str = _optional_str_val(first_meta.get("hle_judge_command"))
            pred_cmd_str = _optional_str_val(first_meta.get("hle_prediction_command"))

            # Attribute nonzero return codes strictly to the phase that actually ran.
            raw_judge_rc = first_native.get("judge_returncode")
            raw_pred_rc = first_native.get("prediction_returncode")
            raw_rc = first_native.get("returncode")
            int_raw_rc = (
                raw_rc if isinstance(raw_rc, int) and not isinstance(raw_rc, bool) else None
            )
            explicit_judge_not_launched = (
                judge_launched_flag == "false" or first_native.get("judge_launched") is False
            )
            judge_ran = not explicit_judge_not_launched and (
                judge_launched_flag == "true"
                or first_native.get("judge_launched") is True
                or judge_cmd_str is not None
                or failed_phase == "judge"
                or "run_judge_results.py" in last_cmd_str
            )
            pred_only_failure = (
                explicit_judge_not_launched
                or failed_phase == "predict"
                or (
                    not judge_ran
                    and (
                        "run_model_predictions.py" in last_cmd_str
                        or (pred_cmd_str is not None and judge_cmd_str is None)
                    )
                )
            )
            if isinstance(raw_judge_rc, int) and not isinstance(raw_judge_rc, bool):
                judge_rc: int | None = raw_judge_rc
            elif pred_only_failure:
                judge_rc = None
            elif judge_ran:
                judge_rc = int_raw_rc
            else:
                judge_rc = int_raw_rc if int_raw_rc is not None and not pred_only_failure else None

            if isinstance(raw_pred_rc, int) and not isinstance(raw_pred_rc, bool):
                pred_rc: int | None = raw_pred_rc
            elif pred_only_failure:
                pred_rc = int_raw_rc
            else:
                pred_rc = None

            reasons = list(summary.reason_codes)
            if pred_rc is not None and pred_rc != 0:
                reasons.append("nonzero_prediction_exit_unscored")
            elif judge_rc is not None and judge_rc != 0:
                reasons.append("nonzero_judge_exit_unscored")
            elif failed_phase is not None:
                reasons.append(f"{failed_phase}_phase_failed_unscored")
            elif len(records) == planned_slots and not is_bound_aggregate_population(plan, records):
                reasons.append("prelaunch_or_launch_failure")
            return ProofExplanation(
                proof_id=proof_id,
                run_id=run_id,
                classification=classification,
                benchmark_id=plan.benchmark_id,
                slice_id=plan.slice_id,
                benchmark_version=summary.benchmark_version,
                adapter_id=plan.adapter_id,
                model_id=plan.model_id,
                effective_model_id=_optional_str_val(first_meta.get("effective_model_id")),
                judge_model_id=plan.judge_model_id,
                effective_judge_model_id=(
                    _optional_str_val(first_meta.get("effective_judge_model_id"))
                    or _optional_str_val(first_native.get("effective_judge_model_id"))
                ),
                interpretation_label=summary.interpretation_label,
                scoring_authority=summary.scoring_authority,
                evidence_shape=summary.evidence_shape,
                score_status="unavailable",
                unit="judgments",
                planned_slots=planned_slots,
                native_correct=None,
                native_total=None,
                native_accuracy=None,
                whole_slice_outcome="no_verdict",
                observed_coverage={
                    "planned_sample_slots": planned_slots,
                    "planned_item_identity": planned_id_kind,
                    "observed_native_ids_count": 0,
                    "native_item_identity": "unavailable",
                    "non_empty_response_count": None,
                    "empty_or_whitespace_response_count": None,
                    "missing_response_count": None,
                    "usable_usage_row_count": None,
                    "total_prompt_tokens": None,
                    "total_completion_tokens": None,
                    "total_tokens": None,
                    "max_completion_tokens_observed": None,
                },
                protocol_capture={
                    "harness_version": _optional_str_val(first_meta.get("harness_version")),
                    "hle_dataset": _optional_str_val(first_meta.get("hle_dataset")),
                    "requested_max_completion_tokens": req_cap,
                    "requested_max_completion_tokens_status": req_cap_status,
                    "failed_phase": failed_phase,
                    "prediction_completed": (
                        True
                        if pred_completed_flag == "true"
                        else (False if pred_completed_flag == "false" else None)
                    ),
                    "judge_launched": (
                        True
                        if judge_launched_flag == "true"
                        else (False if judge_launched_flag == "false" else None)
                    ),
                    "prediction_returncode": pred_rc,
                    "judge_returncode": judge_rc,
                    "judge_exit_interpretation": None,
                    "calibration_exception_verified": False,
                    "stderr_scope_note": None,
                },
                source_artifact_relpath=None,
                source_artifact_sha256=None,
                stderr_artifact_relpath=None,
                stderr_artifact_sha256=None,
                failure_classes=summary.failure_classes,
                caveats=summary.caveats,
                reason_codes=tuple(dict.fromkeys(reasons)),
                summary_line=format_native_score_line(summary),
            )

        # Case 2: Complete proof claiming a scored HLE aggregate result.
        if len(records) != 1 or not is_bound_aggregate_population(plan, records):
            raise BenchEvalError(
                "scored HLE proof must contain exactly one plan-bound aggregate evidence record",
            )
        record = records[0]
        if summary.score_status != "scored" or not eligible_for_pass_at_k(record):
            raise BenchEvalError(
                "scored HLE proof evidence is not eligible or failed native score consistency",
            )
        if record.verifier_integrity_label != "native":
            raise BenchEvalError(
                f"scored HLE proof requires verifier_integrity_label='native', got "
                f"{record.verifier_integrity_label!r}",
            )
        native = record.native_score
        rec_meta = record.adapter_metadata
        if not isinstance(native, Mapping) or not isinstance(rec_meta, Mapping):
            raise BenchEvalError("scored HLE proof is missing native_score or adapter_metadata")
        if rec_meta.get("score_source") != "official":
            raise BenchEvalError(
                f"scored HLE proof requires adapter_metadata.score_source='official', got "
                f"{rec_meta.get('score_source')!r}",
            )

        vpath = record.verifier_log_path
        if not isinstance(vpath, str) or not vpath.strip():
            raise BenchEvalError("scored HLE proof is missing verifier_log_path")
        if Path(vpath).name == "hle_summary.json":
            raise BenchEvalError(
                "hle_summary.json is never scoring authority; official judged artifact required",
            )
        if vpath not in entries:
            raise BenchEvalError(
                f"referenced HLE judged artifact is not in verified inventory: {vpath}",
            )
        req_cap, req_cap_status = _requested_hle_budget_info(plan, rec_meta, native)
        judged_entry = entries[vpath]
        judged_bytes = _read_verified_nested(dir_fd, vpath, judged_entry)
        decoded: HleDecodedJudgments = decode_hle_judged_bytes(
            judged_bytes,
            max_samples=planned_slots,
            requested_max_completion_tokens=req_cap,
        )

        # Reconcile decoded native authority against recorded evidence fields.
        if decoded.correct != summary.native_correct:
            raise BenchEvalError(
                f"judged artifact correct count ({decoded.correct}) disagrees with "
                f"recorded native_score.correct ({summary.native_correct})",
            )
        if decoded.total != summary.native_total or decoded.total != planned_slots:
            raise BenchEvalError(
                f"judged artifact total ({decoded.total}) disagrees with recorded "
                f"native_score.total ({summary.native_total}) or planned slots ({planned_slots})",
            )
        if (
            summary.native_accuracy is None
            or abs(decoded.accuracy - summary.native_accuracy) > _EXPLAIN_ACCURACY_TOL
        ):
            raise BenchEvalError(
                f"judged artifact accuracy ({decoded.accuracy}) disagrees with recorded "
                f"native_score.accuracy ({summary.native_accuracy})",
            )
        if abs(decoded.accuracy - record.partial_score) > _EXPLAIN_ACCURACY_TOL:
            raise BenchEvalError(
                f"judged artifact accuracy ({decoded.accuracy}) disagrees with recorded "
                f"partial_score ({record.partial_score})",
            )
        expected_whole_pass = decoded.correct == decoded.total
        if record.primary_pass != expected_whole_pass:
            raise BenchEvalError(
                f"judged artifact whole-slice pass ({expected_whole_pass}) disagrees with "
                f"recorded primary_pass ({record.primary_pass})",
            )

        raw_rc = native.get("returncode")
        if isinstance(raw_rc, bool) or not isinstance(raw_rc, int):
            raise BenchEvalError("scored HLE proof is missing integer native_score.returncode")

        meta_interp = _optional_str_val(rec_meta.get("judge_exit_interpretation"))
        native_interp = _optional_str_val(native.get("judge_exit_interpretation"))
        calibration_verified = False
        stderr_relpath: str | None = None
        stderr_sha256: str | None = None
        stderr_scope_note: str | None = None

        if raw_rc == 0:
            if meta_interp is not None or native_interp is not None:
                raise BenchEvalError(
                    "contradictory HLE exit metadata: returncode is 0 but "
                    "judge_exit_interpretation is set",
                )
        else:
            stderr_candidates = [
                path for path in record.artifact_paths if Path(path).name == "stderr.log"
            ]
            if len(stderr_candidates) != 1 or stderr_candidates[0] not in entries:
                raise BenchEvalError(
                    "nonzero HLE judge exit requires a single inventoried stderr.log "
                    "referenced in artifact_paths",
                )
            stderr_relpath = stderr_candidates[0]
            stderr_entry = entries[stderr_relpath]
            stderr_bytes = _read_verified_nested(dir_fd, stderr_relpath, stderr_entry)
            stderr_text = stderr_bytes.decode("utf-8", errors="replace")
            cal_errors = validate_hle_calibration_exception_replay(
                max_samples=planned_slots,
                judged_total=decoded.total,
                harness_version=_optional_str_val(rec_meta.get("harness_version")),
                judge_command=_optional_str_val(rec_meta.get("hle_command")),
                metadata_interpretation=meta_interp,
                native_interpretation=native_interp,
                stderr_text=stderr_text,
            )
            if cal_errors:
                raise BenchEvalError(
                    "nonzero HLE judge exit cannot be verified under the pinned calibration "
                    "exception: " + "; ".join(cal_errors),
                )
            calibration_verified = True
            stderr_sha256 = f"{PROOF_ID_PREFIX}{stderr_entry.sha256}"
            stderr_scope_note = _STDERR_COMBINED_SCOPE_NOTE

        whole_outcome: Literal["passed", "failed", "no_verdict"] = (
            "passed" if record.primary_pass else "failed"
        )
        caveats = list(summary.caveats)
        if stderr_scope_note is not None:
            caveats.append(stderr_scope_note)

        return ProofExplanation(
            proof_id=proof_id,
            run_id=run_id,
            classification=classification,
            benchmark_id=plan.benchmark_id,
            slice_id=plan.slice_id,
            benchmark_version=summary.benchmark_version,
            adapter_id=plan.adapter_id,
            model_id=plan.model_id,
            effective_model_id=_optional_str_val(rec_meta.get("effective_model_id")),
            judge_model_id=plan.judge_model_id,
            effective_judge_model_id=(
                _optional_str_val(rec_meta.get("effective_judge_model_id"))
                or _optional_str_val(native.get("effective_judge_model_id"))
            ),
            interpretation_label=summary.interpretation_label,
            scoring_authority=summary.scoring_authority,
            evidence_shape=summary.evidence_shape,
            score_status="verified",
            unit="judgments",
            planned_slots=planned_slots,
            native_correct=decoded.correct,
            native_total=decoded.total,
            native_accuracy=decoded.accuracy,
            whole_slice_outcome=whole_outcome,
            observed_coverage={
                "planned_sample_slots": planned_slots,
                "planned_item_identity": planned_id_kind,
                "observed_native_ids_count": decoded.observed_native_ids_count,
                "native_item_identity": "observed_in_judged_artifact",
                "non_empty_response_count": decoded.non_empty_response_count,
                "empty_or_whitespace_response_count": decoded.empty_or_whitespace_response_count,
                "missing_response_count": decoded.missing_response_count,
                "usable_usage_row_count": decoded.usable_usage_row_count,
                "total_prompt_tokens": decoded.total_prompt_tokens,
                "total_completion_tokens": decoded.total_completion_tokens,
                "total_tokens": decoded.total_tokens,
                "max_completion_tokens_observed": decoded.max_completion_tokens_observed,
                "reasoning_tokens_row_count": decoded.reasoning_tokens_row_count,
                "total_reasoning_tokens": decoded.total_reasoning_tokens,
                "completion_tokens_at_limit_count": decoded.completion_tokens_at_limit_count,
                "completion_tokens_at_limit_denominator": (
                    decoded.completion_tokens_at_limit_denominator
                ),
            },
            protocol_capture={
                "harness_version": _optional_str_val(rec_meta.get("harness_version")),
                "hle_dataset": _optional_str_val(rec_meta.get("hle_dataset")),
                "requested_max_completion_tokens": req_cap,
                "requested_max_completion_tokens_status": req_cap_status,
                "judge_returncode": raw_rc,
                "judge_exit_interpretation": meta_interp,
                "calibration_exception_verified": calibration_verified,
                "stderr_scope_note": stderr_scope_note,
            },
            source_artifact_relpath=vpath,
            source_artifact_sha256=f"{PROOF_ID_PREFIX}{judged_entry.sha256}",
            stderr_artifact_relpath=stderr_relpath,
            stderr_artifact_sha256=stderr_sha256,
            failure_classes=summary.failure_classes,
            caveats=tuple(dict.fromkeys(caveats)),
            reason_codes=summary.reason_codes,
            summary_line=format_native_score_line(summary),
        )
    finally:
        os.close(dir_fd)


def _safe_extract(archive: tarfile.TarFile, dest: Path) -> None:
    for member in archive.getmembers():
        name = member.name.replace("\\", "/")
        parts = Path(name).parts
        if name.startswith("/") or any(part in {"", ".", ".."} for part in parts):
            raise BenchEvalError(f"unsafe archive member: {member.name}")
        if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
            raise BenchEvalError(f"unsafe archive member: {member.name}")
    archive.extractall(dest, filter="data")


def _unpack_archive(source: Path, dest: Path) -> Path:
    archive_name = source.name
    if not source.is_file() or not archive_name.endswith((".tar.gz", ".tgz")):
        raise BenchEvalError("proof source must be a directory or .tar.gz")
    try:
        with tarfile.open(source, "r:gz") as archive:
            _safe_extract(archive, dest)
        children = [child for child in dest.iterdir() if not child.name.startswith(".")]
    except BenchEvalError:
        raise
    except (OSError, tarfile.TarError) as e:
        raise BenchEvalError(f"cannot unpack proof archive {source}: {e}") from e
    if len(children) == 1 and children[0].is_dir() and (children[0] / "inventory.json").is_file():
        return children[0]
    return dest


def _install_or_reuse(
    source: Path,
    dest: Path,
    *,
    expected_proof_id: str,
    object_root: Path,
    object_root_fd: int,
) -> None:
    identity_error = dir_identity_error(
        object_root_fd,
        object_root,
        role="proof object directory",
    )
    if identity_error is not None:
        raise BenchEvalError(identity_error)
    leaf = dest.name
    try:
        existing = os.stat(leaf, dir_fd=object_root_fd, follow_symlinks=False)
    except FileNotFoundError:
        existing = None
    except OSError as e:
        raise BenchEvalError(f"cannot inspect proof destination {dest}: {e}") from e
    if existing is not None:
        if not stat.S_ISDIR(existing.st_mode):
            raise BenchEvalError(
                f"conflicting existing proof: destination is not a directory: {dest}",
            )
        try:
            verify_private_proof(dest, expected_proof_id=expected_proof_id)
        except BenchEvalError as e:
            raise BenchEvalError(f"conflicting existing proof: {e}") from e
        identity_error = dir_identity_error(
            object_root_fd,
            object_root,
            role="proof object directory",
        )
        if identity_error is not None:
            raise BenchEvalError(identity_error)
        return
    try:
        os.rename(source, leaf, dst_dir_fd=object_root_fd)
    except OSError as e:
        raise BenchEvalError(f"cannot install verified proof {dest}: {e}") from e
    identity_error = dir_identity_error(
        object_root_fd,
        object_root,
        role="proof object directory",
    )
    if identity_error is not None:
        raise BenchEvalError(identity_error)
    verify_private_proof(dest, expected_proof_id=expected_proof_id)
    identity_error = dir_identity_error(
        object_root_fd,
        object_root,
        role="proof object directory",
    )
    if identity_error is not None:
        raise BenchEvalError(identity_error)


@contextmanager
def _proof_index_lock(store_root: Path) -> Iterator[None]:
    lock_path = store_root / "proofs.jsonl.lock"
    store_root.mkdir(parents=True, exist_ok=True)
    flags = (
        os.O_RDWR
        | os.O_CREAT
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as e:
        raise BenchEvalError(f"cannot lock proof index {lock_path}: {e}") from e
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise BenchEvalError(f"cannot lock proof index {lock_path}: not an owned regular file")
        os.fchmod(descriptor, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


def _open_owned_index_file(index: Path, flags: int) -> int:
    safe_flags = (
        flags
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        descriptor = os.open(index, safe_flags, 0o600)
    except OSError as e:
        raise BenchEvalError(f"cannot open proof index {index}: {e}") from e
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise BenchEvalError(f"corrupt proof index {index}: not an owned regular file")
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _load_proof_index_rows(
    index: Path,
    *,
    validate_installed: bool = True,
) -> list[dict[str, object]]:
    if index.is_symlink():
        raise BenchEvalError(f"corrupt proof index {index}: symlink rejected")
    if not index.exists():
        return []
    if not index.is_file():
        raise BenchEvalError(f"corrupt proof index {index}: not a regular file")
    descriptor = _open_owned_index_file(index, os.O_RDONLY)
    try:
        with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeError) as e:
        raise BenchEvalError(f"cannot read proof index {index}: {e}") from e
    rows: list[dict[str, object]] = []
    seen_proof_ids: set[str] = set()
    required_keys = {"installed_path", "proof_id", "run_id", "schema_version"}
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as e:
            raise BenchEvalError(f"corrupt proof index {index}: {e}") from e
        if not isinstance(parsed, dict):
            raise BenchEvalError(f"corrupt proof index {index}: row is not an object")
        if set(parsed) != required_keys:
            raise BenchEvalError(f"corrupt proof index {index}: row schema is not closed")
        proof_id = parsed.get("proof_id")
        run_id = parsed.get("run_id")
        installed_path = parsed.get("installed_path")
        if parsed.get("schema_version") != INDEX_SCHEMA:
            raise BenchEvalError(f"corrupt proof index {index}: wrong schema_version")
        if not isinstance(proof_id, str) or _PROOF_ID_PATTERN.fullmatch(proof_id) is None:
            raise BenchEvalError(f"corrupt proof index {index}: invalid proof_id")
        if not isinstance(run_id, str) or not run_id.strip():
            raise BenchEvalError(f"corrupt proof index {index}: invalid run_id")
        expected_path = f"sha256/{proof_id.removeprefix(PROOF_ID_PREFIX)}"
        if installed_path != expected_path:
            raise BenchEvalError(f"corrupt proof index {index}: invalid installed_path")
        if proof_id in seen_proof_ids:
            raise BenchEvalError(f"corrupt proof index {index}: duplicate proof_id {proof_id}")
        seen_proof_ids.add(proof_id)
        rows.append(parsed)
    if not validate_installed:
        return rows
    for row in rows:
        proof_id = str(row["proof_id"])
        run_id = str(row["run_id"])
        installed_path = str(row["installed_path"])
        installed = index.parent / installed_path
        if installed.is_symlink() or not installed.is_dir():
            raise BenchEvalError(
                f"corrupt proof index {index}: installed proof is missing for {proof_id}",
            )
        try:
            inventory_path = installed / "inventory.json"
            if inventory_path.is_symlink() or not inventory_path.is_file():
                raise BenchEvalError("installed inventory.json is missing")
            raw_inventory = inventory_path.read_bytes()
            if f"{PROOF_ID_PREFIX}{hashlib.sha256(raw_inventory).hexdigest()}" != proof_id:
                raise BenchEvalError("installed inventory digest disagrees")
            inventory = _parse_inventory(raw_inventory)
            proof_entries = [entry for entry in inventory if entry.path == "proof.json"]
            if len(proof_entries) != 1:
                raise BenchEvalError("installed inventory does not bind proof.json")
            proof_path = installed / "proof.json"
            proof_info = os.lstat(proof_path)
            proof_entry = proof_entries[0]
            proof_bytes = proof_path.read_bytes()
            if (
                not stat.S_ISREG(proof_info.st_mode)
                or proof_info.st_nlink > 1
                or len(proof_bytes) != proof_entry.size
                or hashlib.sha256(proof_bytes).hexdigest() != proof_entry.sha256
            ):
                raise BenchEvalError("installed proof.json digest disagrees")
            metadata = json.loads(proof_bytes.decode("utf-8"))
            if not isinstance(metadata, dict):
                raise BenchEvalError("installed proof.json is not an object")
        except (BenchEvalError, OSError, UnicodeError, json.JSONDecodeError) as e:
            raise BenchEvalError(
                f"corrupt proof index {index}: conflicting existing proof for {proof_id}: {e}",
            ) from e
        if metadata.get("schema_version") != PROOF_SCHEMA or metadata.get("run_id") != run_id:
            raise BenchEvalError(
                f"corrupt proof index {index}: proof metadata disagrees for {proof_id}",
            )
    return rows


def _proof_index_row(proof_id: str, run_id: str) -> dict[str, object]:
    return {
        "installed_path": f"sha256/{proof_id.removeprefix(PROOF_ID_PREFIX)}",
        "proof_id": proof_id,
        "run_id": run_id,
        "schema_version": INDEX_SCHEMA,
    }


def _reject_proof_index_conflict(
    rows: list[dict[str, object]],
    intended: dict[str, object],
) -> None:
    proof_id = intended["proof_id"]
    for existing in rows:
        if existing.get("proof_id") == proof_id:
            if existing == intended:
                return
            raise BenchEvalError(f"conflicting proof index row for {proof_id}")


def _append_proof_index_row(
    store_root: Path,
    proof_id: str,
    run_id: str,
    dest: Path,
    *,
    existing_rows: list[dict[str, object]] | None = None,
) -> None:
    row = _proof_index_row(proof_id, run_id)
    if dest != store_root / str(row["installed_path"]):
        raise BenchEvalError(f"proof install path disagrees for {proof_id}")
    line = json.dumps(row, sort_keys=True, ensure_ascii=False)
    index = store_root / "proofs.jsonl"
    rows = _load_proof_index_rows(index) if existing_rows is None else existing_rows
    _reject_proof_index_conflict(rows, row)
    if any(existing.get("proof_id") == proof_id for existing in rows):
        return
    descriptor = _open_owned_index_file(index, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _import_verified(unpacked: Path, store_root: Path) -> Path:
    with _proof_index_lock(store_root):
        source_proof_id = verify_private_proof(unpacked)
        source_meta = _load_json_object(unpacked / "proof.json", role="proof.json")
        source_run_id = source_meta.get("run_id")
        if not isinstance(source_run_id, str):
            raise BenchEvalError("imported proof is missing run_id")
        source_dest = store_root / "sha256" / source_proof_id.removeprefix(PROOF_ID_PREFIX)
        intended_row = _proof_index_row(source_proof_id, source_run_id)
        existing_rows = _load_proof_index_rows(store_root / "proofs.jsonl")
        _reject_proof_index_conflict(existing_rows, intended_row)
        object_root = store_root / "sha256"
        object_root_fd = open_owned_dir_fd(object_root, role="proof object directory")
        try:
            with tempfile.TemporaryDirectory(
                prefix=".bencheval-proof-import-",
                dir=store_root,
            ) as temp_root:
                staged = Path(temp_root) / "proof"
                try:
                    shutil.copytree(unpacked, staged, symlinks=True)
                except (OSError, shutil.Error) as e:
                    raise BenchEvalError(f"cannot stage proof import {unpacked}: {e}") from e
                proof_id = verify_private_proof(staged, expected_proof_id=source_proof_id)
                dest = object_root / proof_id.removeprefix(PROOF_ID_PREFIX)
                if dest != source_dest:
                    raise BenchEvalError("staged proof install path disagrees with verified source")
                _install_or_reuse(
                    staged,
                    dest,
                    expected_proof_id=proof_id,
                    object_root=object_root,
                    object_root_fd=object_root_fd,
                )
                _append_proof_index_row(
                    store_root,
                    proof_id,
                    source_run_id,
                    dest,
                    existing_rows=existing_rows,
                )
                return dest
        finally:
            os.close(object_root_fd)


def import_private_proof(source: Path, *, store_root: Path) -> Path:
    resolved = source.resolve()
    store = store_root.resolve()
    if resolved.is_dir():
        return _import_verified(resolved, store)
    with tempfile.TemporaryDirectory(prefix="bencheval-proof-") as tmp:
        return _import_verified(_unpack_archive(resolved, Path(tmp)), store)


def _proof_summary(root: Path, proof_id: str) -> PrivateProofSummary:
    metadata = _load_json_object(root / "proof.json", role="proof.json")
    run_id = metadata.get("run_id")
    if not isinstance(run_id, str):
        raise BenchEvalError("verified proof is missing run_id")
    plan_path = root / "run-plan.json"
    benchmark_id = None
    if plan_path.is_file() and not plan_path.is_symlink():
        benchmark_id = RunPlan.model_validate_json(
            plan_path.read_text(encoding="utf-8")
        ).benchmark_id
    return PrivateProofSummary(
        proof_id=proof_id,
        run_id=run_id,
        path=root,
        classification=str(metadata.get("classification", "unknown")),
        classification_reason=(
            str(metadata["classification_reason"])
            if metadata.get("classification_reason") is not None
            else None
        ),
        benchmark_id=benchmark_id,
    )


def inspect_private_proof(
    source: Path,
    *,
    expected_proof_id: str | None = None,
) -> PrivateProofSummary:
    """Verify and describe a proof directory or portable ``.tar.gz`` archive."""
    resolved = source.resolve()
    if resolved.is_dir():
        return _proof_summary(
            resolved,
            verify_private_proof(resolved, expected_proof_id=expected_proof_id),
        )
    with tempfile.TemporaryDirectory(prefix="bencheval-proof-inspect-") as tmp:
        unpacked = _unpack_archive(resolved, Path(tmp))
        summary = _proof_summary(
            unpacked,
            verify_private_proof(unpacked, expected_proof_id=expected_proof_id),
        )
        return PrivateProofSummary(
            proof_id=summary.proof_id,
            run_id=summary.run_id,
            path=resolved,
            classification=summary.classification,
            classification_reason=summary.classification_reason,
            benchmark_id=summary.benchmark_id,
        )


def scan_private_proofs(store_root: Path | None = None) -> tuple[PrivateProofScan, ...]:
    """Inspect each indexed proof without letting one corrupt object hide its siblings."""
    store = (store_root or default_proofs_dir()).resolve()
    index = store / "proofs.jsonl"
    if not index.exists():
        return ()
    scans: list[PrivateProofScan] = []
    for row in _load_proof_index_rows(index, validate_installed=False):
        path = store / str(row["installed_path"])
        proof_id = str(row["proof_id"])
        run_id = str(row["run_id"])
        try:
            if path.is_symlink() or not path.is_dir():
                raise BenchEvalError(f"installed proof is missing or redirected: {path}")
            verified_id = verify_private_proof(path, expected_proof_id=proof_id)
            summary = _proof_summary(path, verified_id)
            if summary.run_id != run_id:
                raise BenchEvalError(f"proof index run_id disagrees for {proof_id}")
        except (BenchEvalError, OSError, UnicodeError, ValueError) as exc:
            scans.append(
                PrivateProofScan(
                    proof_id=proof_id,
                    run_id=run_id,
                    path=path,
                    summary=None,
                    error=str(exc),
                ),
            )
            continue
        scans.append(
            PrivateProofScan(
                proof_id=proof_id,
                run_id=run_id,
                path=path,
                summary=summary,
                error=None,
            ),
        )
    return tuple(scans)


def list_private_proofs(store_root: Path | None = None) -> tuple[PrivateProofSummary, ...]:
    """Return the verified inventory, failing with the corrupt object's identity."""
    summaries: list[PrivateProofSummary] = []
    for scan in scan_private_proofs(store_root):
        if scan.error is not None or scan.summary is None:
            raise BenchEvalError(
                f"proof {scan.proof_id} at {scan.path} is corrupt: "
                f"{scan.error or 'verification produced no summary'}",
            )
        summaries.append(scan.summary)
    return tuple(summaries)


__all__ = [
    "INDEX_SCHEMA",
    "INVENTORY_SCHEMA",
    "PROOF_SCHEMA",
    "PrivateProofExport",
    "PrivateProofScan",
    "PrivateProofSummary",
    "ProofExplanation",
    "VerifiedProofInputs",
    "default_proofs_dir",
    "explain_private_proof",
    "export_private_proof",
    "import_private_proof",
    "inspect_private_proof",
    "is_bound_aggregate_population",
    "list_private_proofs",
    "load_verified_proof_inputs",
    "planned_identity_mismatch",
    "planned_population_mismatch",
    "scan_private_proofs",
    "variant_derived_proof_path",
    "verify_private_proof",
]
