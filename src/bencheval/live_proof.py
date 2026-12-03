"""Live-pilot proof qualification (audit H3 / F005).

The live pilot (``scripts/run-live-pilot-matrix.sh``) may count a lane toward
its PASSED set only when the lane's evidence shows real native-harness
execution, not infrastructure-failure-only rows. A lane qualifies iff:

1. the evidence holds at least the expected number of records, AND
2. at least ``expected_instances`` rows are eligible verified attempts:
   pass@k-eligible per :func:`bencheval.evidence.eligible_for_pass_at_k`, free
   of infrastructure failure classes, with an explicit verified result
   (native-harness adapters require nonempty ``artifact_paths`` or an on-disk
   ``verifier_log_path`` plus ``verifier_integrity_label`` in
   :data:`NATIVE_VERIFIER_LABELS`; adapters in
   :data:`BENCH_OWNED_VERIFIER_ADAPTERS` such as ``cybermetric`` require
   ``verifier_integrity_label == "bencheval"`` and on-disk attempt artifacts),
   every required provenance axis populated, every referenced artifact present
   on disk, and benchmark/slice identity matching the pilot's intent.

Artifact path resolution: the run pipeline records ``artifact_paths`` and
``verifier_log_path`` relative to the repo root when the target lives under it
(see ``control_plane_executor._record_instance_failure`` and
``terminal_bench_harbor.parse_harbor_instance_outcome``), run-relative for
adapters such as ``cybermetric`` (under ``results/raw/<run_id>/`` or an
explicit ``artifacts_dir``), or absolute otherwise. Relative references are
resolved against ``--repo-root`` (default: :func:`bencheval.paths.repo_root`)
and safe run-artifact roots; absolute references are checked as-is.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from bencheval.domain import VerifierIntegrityLabel
from bencheval.evidence import (
    INFRASTRUCTURE_FAILURE_CLASSES,
    EvidenceRecord,
    eligible_for_pass_at_k,
    read_evidence_jsonl,
)
from bencheval.exceptions import BenchEvalError
from bencheval.paths import repo_root as default_repo_root
from bencheval.paths import results_root as default_results_root
from bencheval.provenance_gates import (
    is_captured_axis,
    is_captured_harness_version,
    is_provisional_benchmark_version,
)

# Canonical eligibility taxonomy lives in bencheval.evidence (single source of
# truth); it is re-exported here for live-proof callers.
# VerifierIntegrityLabel values that prove an official/native scorer judged the
# attempt. Domain currently defines native | bencheval | unknown; only "native"
# counts for native-harness adapters (there is no separate "official" label).
NATIVE_VERIFIER_LABELS: frozenset[VerifierIntegrityLabel] = frozenset({"native"})
# Adapters whose pinned protocol is reimplemented locally by BenchEval rather
# than executed via an external native scorer binary.
BENCH_OWNED_VERIFIER_ADAPTERS: frozenset[str] = frozenset({"cybermetric"})

# Provenance axes required on every counted row. harness_version is always
# required; runtime_version/runtime_config_hash join when require_runtime.
REQUIRED_PROVENANCE_AXES: tuple[str, ...] = (
    "benchmark_id",
    "benchmark_version",
    "slice_id",
    "adapter_id",
    "harness_kind",
    "harness_version",
    "model_id",
    "provider_id",
    "provider_config_hash",
)

_RUNTIME_PROVENANCE_AXES: tuple[str, ...] = (
    "runtime_id",
    "runtime_version",
    "runtime_config_hash",
)
_UNKNOWN_PRODUCER = frozenset({"", "unknown"})
_PRODUCER_CONTENT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class Qualification:
    """Outcome of qualifying one pilot lane's evidence file."""

    ok: bool
    reasons: tuple[str, ...]
    eligible_rows: tuple[EvidenceRecord, ...]
    row_count: int


def _is_safe_relpath(raw: str) -> bool:
    if not raw or "\x00" in raw or "\\" in raw or raw.startswith("/"):
        return False
    if Path(raw).is_absolute():
        return False
    return all(part not in {"", ".", ".."} for part in raw.split("/"))


def _is_safe_single_segment(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and "\x00" not in value
    )


def _is_bundle_root(directory: Path) -> bool:
    for marker in ("proof.json", "manifest.json"):
        candidate = directory / marker
        if not candidate.is_symlink() and candidate.is_file():
            return True
    return False


def _cybermetric_attempt_refs(instance_id: str) -> tuple[str, ...]:
    return (
        f"cybermetric/attempts/{instance_id}.json",
        f"raw/cybermetric/attempts/{instance_id}.json",
        f"artifacts/raw/cybermetric/attempts/{instance_id}.json",
        f"artifacts/cybermetric/attempts/{instance_id}.json",
    )


def _resolve_within_base(base: Path, raw: str) -> Path | None:
    cur = base
    for part in Path(raw).parts:
        cur = cur / part
        if cur.is_symlink():
            return None
    if not cur.is_file():
        return None
    try:
        resolved_base = base.resolve()
        resolved_candidate = cur.resolve()
    except OSError:
        return None
    if not resolved_candidate.is_relative_to(resolved_base):
        return None
    return cur


def _resolve_artifact_ref(
    raw: str,
    *,
    record: EvidenceRecord,
    repo_root: Path,
    artifacts_dir: Path | None = None,
    evidence_dir: Path | None = None,
    results_dir: Path | None = None,
) -> Path | None:
    path = Path(raw)
    if path.is_absolute():
        return path if not path.is_symlink() and path.is_file() else None
    if not _is_safe_relpath(raw):
        return None
    bases: list[Path] = []
    if record.adapter_id in BENCH_OWNED_VERIFIER_ADAPTERS and raw.startswith("cybermetric/"):
        if artifacts_dir is not None:
            bases.append(artifacts_dir)
        if results_dir is not None and _is_safe_single_segment(record.run_id):
            bases.append(results_dir / "raw" / record.run_id)
        if _is_safe_single_segment(record.run_id):
            bases.append(repo_root / "results" / "raw" / record.run_id)
    else:
        if artifacts_dir is not None:
            bases.append(artifacts_dir)
        if evidence_dir is not None and _is_bundle_root(evidence_dir):
            bases.append(evidence_dir)
        if results_dir is not None:
            bases.append(results_dir.parent)
            if _is_safe_single_segment(record.run_id):
                bases.append(results_dir / "raw" / record.run_id)
        bases.append(repo_root)
        if _is_safe_single_segment(record.run_id):
            bases.append(repo_root / "results" / "raw" / record.run_id)
    for base in bases:
        matched = _resolve_within_base(base, raw)
        if matched is not None:
            return matched
    return None


def _has_native_verifier_result(
    record: EvidenceRecord,
    *,
    repo_root: Path,
    artifacts_dir: Path | None = None,
    evidence_dir: Path | None = None,
    results_dir: Path | None = None,
) -> bool:
    """True when the row carries an explicit verified scorer result on disk."""
    if record.verifier_integrity_label in NATIVE_VERIFIER_LABELS:
        if record.artifact_paths:
            return True
        if record.verifier_log_path:
            return (
                _resolve_artifact_ref(
                    record.verifier_log_path,
                    record=record,
                    repo_root=repo_root,
                    artifacts_dir=artifacts_dir,
                    evidence_dir=evidence_dir,
                    results_dir=results_dir,
                )
                is not None
            )
        return False
    if (
        record.adapter_id in BENCH_OWNED_VERIFIER_ADAPTERS
        and record.verifier_integrity_label == "bencheval"
        and record.instance_id
    ):
        return any(
            ref in record.artifact_paths
            and _resolve_artifact_ref(
                ref,
                record=record,
                repo_root=repo_root,
                artifacts_dir=artifacts_dir,
                evidence_dir=evidence_dir,
                results_dir=results_dir,
            )
            is not None
            for ref in _cybermetric_attempt_refs(record.instance_id)
        )
    return False


def is_native_harness_attempt(
    record: EvidenceRecord,
    *,
    repo_root: Path,
    artifacts_dir: Path | None = None,
    evidence_dir: Path | None = None,
    results_dir: Path | None = None,
) -> bool:
    """True when the attempt reached a verified scorer for a verdict.

    A null ``failure_class`` alone is not enough: the row must also carry an
    explicit verified result (on-disk native/official artifacts or verifier log,
    or on-disk ``cybermetric`` attempt evidence with ``bencheval`` integrity).
    """
    if record.failure_class is not None and record.failure_class in INFRASTRUCTURE_FAILURE_CLASSES:
        return False
    return _has_native_verifier_result(
        record,
        repo_root=repo_root,
        artifacts_dir=artifacts_dir,
        evidence_dir=evidence_dir,
        results_dir=results_dir,
    )


def _missing_artifact_refs(
    record: EvidenceRecord,
    *,
    repo_root: Path,
    artifacts_dir: Path | None = None,
    evidence_dir: Path | None = None,
    results_dir: Path | None = None,
) -> list[str]:
    refs = list(record.artifact_paths)
    if record.verifier_log_path:
        refs.append(record.verifier_log_path)
    missing: list[str] = []
    for raw in refs:
        if (
            _resolve_artifact_ref(
                raw,
                record=record,
                repo_root=repo_root,
                artifacts_dir=artifacts_dir,
                evidence_dir=evidence_dir,
                results_dir=results_dir,
            )
            is None
        ):
            missing.append(raw)
    return missing


def _row_disqualifiers(
    record: EvidenceRecord,
    *,
    require_runtime: bool,
    repo_root: Path,
    artifacts_dir: Path | None = None,
    evidence_dir: Path | None = None,
    results_dir: Path | None = None,
) -> list[str]:
    """Row-level reject categories; an empty list means the row counts."""
    categories: list[str] = []
    if not eligible_for_pass_at_k(record):
        categories.append("pass@k-ineligible")
    if not is_native_harness_attempt(
        record,
        repo_root=repo_root,
        artifacts_dir=artifacts_dir,
        evidence_dir=evidence_dir,
        results_dir=results_dir,
    ):
        if (
            record.failure_class is not None
            and record.failure_class in INFRASTRUCTURE_FAILURE_CLASSES
        ):
            categories.append(f"infrastructure-failure({record.failure_class})")
        else:
            categories.append("no-native-verifier-result")
    missing_axes = [
        axis for axis in REQUIRED_PROVENANCE_AXES if not is_captured_axis(getattr(record, axis))
    ]
    if record.adapter_id == "hle" and not is_captured_axis(record.judge_model_id):
        missing_axes.append("judge_model_id")
    if require_runtime:
        for axis in _RUNTIME_PROVENANCE_AXES:
            if not is_captured_axis(getattr(record, axis)):
                missing_axes.append(axis)
    if missing_axes:
        categories.append(f"missing-provenance({','.join(missing_axes)})")
    if is_provisional_benchmark_version(record.benchmark_version):
        categories.append("provisional-benchmark-identity")
    if record.interpretation_label == "diagnostic":
        # Diagnostic rows are opt-in evidence from demoted benchmarks; they can
        # never count as live proof, regardless of the catalog executable flag.
        categories.append("diagnostic-interpretation")
    if not is_captured_harness_version(record.harness_version):
        # Missing harness_version is already covered by missing-provenance; when
        # present but placeholder, name the fallback explicitly.
        if record.harness_version:
            categories.append("uncaptured-harness-version-fallback")
    missing_refs = _missing_artifact_refs(
        record,
        repo_root=repo_root,
        artifacts_dir=artifacts_dir,
        evidence_dir=evidence_dir,
        results_dir=results_dir,
    )
    if missing_refs:
        categories.append(f"missing-artifacts({','.join(missing_refs)})")
    categories.extend(_producer_disqualifiers(record))
    return categories


def producer_content_ok(value: object) -> bool:
    return isinstance(value, str) and _PRODUCER_CONTENT_RE.fullmatch(value) is not None


def _producer_disqualifiers(record: EvidenceRecord) -> list[str]:
    metadata = record.adapter_metadata
    content = metadata.get("producer_content_sha256")
    git_commit = metadata.get("producer_git_commit")
    if producer_content_ok(content):
        return []
    if content is not None:
        return ["unknown-producer"]
    if isinstance(git_commit, str) and git_commit.strip().lower() in _UNKNOWN_PRODUCER:
        return ["unknown-producer"]
    return []


def qualify_lane(
    evidence_path: Path | str,
    *,
    expected_instances: int,
    benchmark_id: str,
    slice_id: str,
    require_runtime: bool,
    repo_root: Path | None = None,
    artifacts_dir: Path | None = None,
) -> Qualification:
    """Qualify one pilot lane's evidence for live proof.

    Raises :class:`~bencheval.exceptions.BenchEvalError` when the evidence file
    cannot be read or parsed (the CLI maps that to exit code 2).
    """
    root = repo_root if repo_root is not None else default_repo_root()
    results_dir = default_results_root() if repo_root is None else None
    evidence_file = Path(evidence_path)
    rows = read_evidence_jsonl(evidence_file)
    evidence_dir = evidence_file.resolve().parent

    reasons: list[str] = []
    if len(rows) < expected_instances:
        reasons.append(f"evidence record count {len(rows)} < expected {expected_instances}")
    run_ids = {row.run_id for row in rows}
    if len(run_ids) != 1:
        reasons.append(f"evidence must contain exactly one run_id, found {len(run_ids)}")

    tallies: dict[str, int] = {}
    eligible: list[EvidenceRecord] = []
    seen_instance_ids: set[str] = set()
    for row in rows:
        categories = _row_disqualifiers(
            row,
            require_runtime=require_runtime,
            repo_root=root,
            artifacts_dir=artifacts_dir,
            evidence_dir=evidence_dir,
            results_dir=results_dir,
        )
        if row.benchmark_id != benchmark_id or row.slice_id != slice_id:
            categories.append(
                f"identity-mismatch(benchmark_id={row.benchmark_id},slice_id={row.slice_id})",
            )
        instance_id = row.instance_id
        if not isinstance(instance_id, str) or not instance_id.strip():
            categories.append("missing-instance-id")
        elif instance_id in seen_instance_ids:
            categories.append("duplicate-instance-id")
        if categories:
            for category in categories:
                key = category.split("(", maxsplit=1)[0]
                tallies[key] = tallies.get(key, 0) + 1
            continue
        seen_instance_ids.add(instance_id)
        eligible.append(row)

    contents = {
        row.adapter_metadata.get("producer_content_sha256")
        for row in rows
        if row.adapter_metadata.get("producer_content_sha256")
    }
    if len(contents) > 1:
        reasons.append("producer-identity-drift")

    unique_eligible = len({r.instance_id for r in eligible if r.instance_id})
    if unique_eligible < expected_instances:
        breakdown = ", ".join(f"{key}={count}" for key, count in sorted(tallies.items()))
        reasons.append(
            f"unique eligible native-harness instance_ids {unique_eligible} "
            f"< expected {expected_instances} in {len(rows)} rows"
            + (f"; row rejects: {breakdown}" if breakdown else ""),
        )

    return Qualification(
        ok=(
            len(rows) >= expected_instances
            and unique_eligible >= expected_instances
            and len(run_ids) == 1
            and len(contents) <= 1
        ),
        reasons=tuple(reasons),
        eligible_rows=tuple(eligible),
        row_count=len(rows),
    )


def registration_identity_mismatch(
    rows: Iterable[EvidenceRecord],
    *,
    run_id: str,
    model_id: str,
    runtime_id: str | None,
) -> str | None:
    """First axis on which an evidence row disagrees with the CLI claim; None when bound.

    A proof-bearing ``passed`` registration must cite evidence carrying exactly
    the run/model/runtime identity given on the command line. Benchmark and
    slice binding is enforced separately by :func:`qualify_lane`'s
    identity-mismatch disqualifier.
    """
    for row in rows:
        if row.run_id != run_id:
            return f"run_id: evidence has {row.run_id!r}, CLI claims {run_id!r}"
        if row.model_id != model_id:
            return f"model_id: evidence has {row.model_id!r}, CLI claims {model_id!r}"
        if row.runtime_id != runtime_id:
            return f"runtime_id: evidence has {row.runtime_id!r}, CLI claims {runtime_id!r}"
    return None


def eligible_native_instance_ids(
    evidence_path: Path | str,
    *,
    require_runtime: bool = False,
    repo_root: Path | None = None,
) -> set[str]:
    """Instance ids of rows that count as eligible native-harness attempts."""
    root = repo_root if repo_root is not None else default_repo_root()
    results_dir = default_results_root() if repo_root is None else None
    evidence_file = Path(evidence_path)
    evidence_dir = evidence_file.resolve().parent
    ids: set[str] = set()
    for row in read_evidence_jsonl(evidence_file):
        if row.instance_id is None:
            continue
        if _row_disqualifiers(
            row,
            require_runtime=require_runtime,
            repo_root=root,
            evidence_dir=evidence_dir,
            results_dir=results_dir,
        ):
            continue
        ids.add(row.instance_id)
    return ids


def shared_eligible_instances(
    path_a: Path | str,
    path_b: Path | str,
    *,
    require_runtime: bool = False,
    repo_root: Path | None = None,
) -> set[str]:
    """Instance ids with eligible native-harness attempts on BOTH sides."""
    root = repo_root if repo_root is not None else default_repo_root()
    ids_a = eligible_native_instance_ids(path_a, require_runtime=require_runtime, repo_root=root)
    ids_b = eligible_native_instance_ids(path_b, require_runtime=require_runtime, repo_root=root)
    return ids_a & ids_b


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Qualify live-pilot evidence (audit H3): reject failure-only rows.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    qualify = sub.add_parser(
        "qualify-lane",
        help="exit 0 when one lane's evidence qualifies for live proof",
    )
    qualify.add_argument("evidence", help="evidence JSONL path")
    qualify.add_argument("--expected", type=int, required=True, help="expected record count")
    qualify.add_argument("--benchmark-id", required=True)
    qualify.add_argument("--slice-id", required=True)
    qualify.add_argument(
        "--require-runtime",
        action="store_true",
        help="runtime lane: counted rows must populate runtime provenance axes",
    )
    qualify.add_argument(
        "--repo-root",
        default=None,
        help="base for repo-root-relative artifact refs (default: bencheval repo root)",
    )

    shared = sub.add_parser(
        "shared-instances",
        help="exit 0 (printing the count) when two evidence files share an eligible instance",
    )
    shared.add_argument("evidence_a")
    shared.add_argument("evidence_b")
    shared.add_argument("--require-runtime", action="store_true")
    shared.add_argument("--repo-root", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry: ``qualify-lane`` / ``shared-instances``. 0 ok, 1 rejected, 2 error."""
    args = _parser().parse_args(argv)
    root = Path(args.repo_root).resolve() if args.repo_root else None
    try:
        if args.command == "qualify-lane":
            q = qualify_lane(
                args.evidence,
                expected_instances=args.expected,
                benchmark_id=args.benchmark_id,
                slice_id=args.slice_id,
                require_runtime=args.require_runtime,
                repo_root=root,
            )
            if q.ok:
                ids = sorted({r.instance_id for r in q.eligible_rows if r.instance_id})
                print(
                    f"qualify-lane OK: {args.evidence} rows={q.row_count} "
                    f"eligible={len(q.eligible_rows)} instances={','.join(ids)}",
                )
                return 0
            for reason in q.reasons:
                print(f"qualify-lane not-qualified: {reason}", file=sys.stderr)
            return 1
        shared = shared_eligible_instances(
            args.evidence_a,
            args.evidence_b,
            require_runtime=args.require_runtime,
            repo_root=root,
        )
        if shared:
            print(len(shared))
            print(f"shared eligible instances: {', '.join(sorted(shared))}", file=sys.stderr)
            return 0
        print("no shared eligible native instances", file=sys.stderr)
        return 1
    except BenchEvalError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "BENCH_OWNED_VERIFIER_ADAPTERS",
    "INFRASTRUCTURE_FAILURE_CLASSES",
    "NATIVE_VERIFIER_LABELS",
    "REQUIRED_PROVENANCE_AXES",
    "Qualification",
    "eligible_native_instance_ids",
    "is_native_harness_attempt",
    "main",
    "producer_content_ok",
    "qualify_lane",
    "registration_identity_mismatch",
    "shared_eligible_instances",
]
