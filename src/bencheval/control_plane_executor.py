"""Execute four-axis control-plane plans into EvidenceRecord JSONL."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, get_args
from urllib.parse import urlsplit

from bencheval.access_evidence import EffectiveAccessEvidence
from bencheval.actor_binding import actor_binding_for_agent
from bencheval.agent_registry import AgentCatalog, AgentProfile, resolve_launchable_agent
from bencheval.backends import (
    HARBOR_BACKEND,
    INSPECT_BACKEND,
    LOCAL_BACKEND,
    ExecutionBackend,
)
from bencheval.benchmark_registry import (
    BenchmarkEntry,
    execution_support_label,
    load_benchmark_catalog,
)
from bencheval.bfcl_native_adapter import (
    BFCL_ADAPTER_ID,
    BfclInstanceOutcome,
    BfclProcessRunner,
    bfcl_pinned_harness_version,
    run_bfcl_instance,
)
from bencheval.cybermetric_adapter import (
    CYBERMETRIC_ADAPTER_ID,
    CybermetricInstanceOutcome,
    CybermetricRequestRunner,
    cybermetric_identity_for,
    load_pinned_cybermetric_dataset,
    require_planned_instances,
    resolve_confirmed_launch,
    run_cybermetric_slice,
)
from bencheval.doctor import require_doctor_ok, run_plan_doctor
from bencheval.domain import (
    CleanupResult,
    ExecutionProfile,
    FailureLabel,
    InterpretationLabel,
    RunPlan,
    RuntimeProfile,
    VerifierIntegrityLabel,
    unsupported_max_completion_tokens_reason,
)
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink
from bencheval.exceptions import AdapterFailureError, BenchEvalError
from bencheval.external_agent_adapter import (
    ExternalAgentProcessRunner,
    execute_external_agent_run,
)
from bencheval.gpqa_adapter import (
    GPQA_ADAPTER_ID,
    GpqaInstanceOutcome,
    GpqaProcessRunner,
    run_gpqa_slice,
)
from bencheval.hle_adapter import (
    HLE_ADAPTER_ID,
    HleInstanceOutcome,
    HleProcessRunner,
    run_hle_slice,
)
from bencheval.ids import new_run_id
from bencheval.lifecycle import cleanup_transient_artifacts
from bencheval.model_binding import require_snapshot_endpoint
from bencheval.paths import repo_root as _repo_root
from bencheval.paths import results_root as _results_root
from bencheval.provider_registry import resolve_openai_compatible_launch
from bencheval.run_isolation import (
    claim_exclusive_run_outputs,
    open_owned_dir_fd,
    release_evidence_reservation,
    rollback_claimed_run_outputs,
    write_text_at_exclusive,
)
from bencheval.runtime_registry import load_runtime_catalog
from bencheval.swebench_adapter import (
    SWEBENCH_ADAPTER_ID,
    SwebenchCliResult,
    SwebenchInstanceOutcome,
    SwebenchProcessRunner,
    default_swebench_process_runner,
    preflight_swebench_launch,
    run_swebench_instance,
)
from bencheval.terminal_bench_harbor import (
    TERMINAL_BENCH_ADAPTER_ID,
    TERMINAL_BENCH_RELEASE_VERSION,
    HarborProcessRunner,
    TerminalBenchInstanceOutcome,
    preflight_harbor_launch,
    run_terminal_bench_instance,
)

_FAILURE_LABELS = frozenset(get_args(FailureLabel))
_VERSION_COMMAND_TIMEOUT_SEC = 15

if TYPE_CHECKING:
    from bencheval.bfcl_study import DerivedSource


@dataclass(frozen=True, slots=True)
class ControlPlaneRunSummary:
    run_id: str
    instance_count: int
    passed_count: int
    failed_count: int
    output_path: Path


@dataclass(frozen=True, slots=True)
class _RuntimeProvenance:
    """Captured once per run; None fields mean capture failed (do not invent)."""

    runtime_version: str | None
    runtime_config_hash: str | None


def _run_version_command(command: tuple[str, ...]) -> str | None:
    try:
        proc = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=_VERSION_COMMAND_TIMEOUT_SEC,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    text = (proc.stdout or proc.stderr or "").strip()
    if not text:
        return None
    return text.splitlines()[0][:200]


def _hash_config_inputs(inputs: tuple[str, ...], *, root: Path) -> str | None:
    """Content hash of config inputs; path order does not affect the digest."""
    if not inputs:
        return None
    digest = hashlib.sha256()
    root_resolved = root.resolve()
    # Sort so registry tuple order cannot change identity.
    for rel in sorted(inputs):
        path = (root / rel).resolve()
        try:
            path.relative_to(root_resolved)
        except ValueError:
            return None
        if path.is_file():
            digest.update(rel.encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
            continue
        if path.is_dir():
            for child in sorted(p for p in path.rglob("*") if p.is_file()):
                rel_child = child.relative_to(root_resolved).as_posix()
                digest.update(rel_child.encode("utf-8"))
                digest.update(b"\0")
                digest.update(child.read_bytes())
                digest.update(b"\0")
            continue
        # Absent optional inputs still contribute a stable marker.
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0missing\0")
    return f"sha256:{digest.hexdigest()}"


# Env vars that alter Harbor/runtime launch options for admitted CLI agents.
_RUNTIME_EFFECTIVE_ENV_KEYS: tuple[str, ...] = (
    "BENCHEVAL_CLAUDE_CODE_ALLOWED_TOOLS",
    "OPENAI_BASE_URL",
    "ANTHROPIC_BASE_URL",
    "BENCHEVAL_CODEX_ENV_KEY",
    "BENCHEVAL_HARBOR_FORWARD_PROXY",
    "BENCHEVAL_CLAUDE_CODE_NPM_REGISTRY",
    "BENCHEVAL_CLAUDE_CODE_NPM_FETCH_TIMEOUT_MS",
    "BENCHEVAL_CLAUDE_CODE_NPM_FETCH_RETRIES",
)
_PROXY_PRESENCE_ENV_KEYS: tuple[str, ...] = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
)


def _proxy_url_route(value: str) -> str:
    try:
        parsed = urlsplit(value.strip())
    except ValueError:
        return "opaque"
    host = (parsed.hostname or "").lower()
    if not host and not parsed.scheme:
        return "opaque"
    netloc = host
    if parsed.port is not None:
        netloc = f"{host}:{parsed.port}"
    # Drop userinfo, query, and fragment — credentials must stay hash-neutral.
    return f"{(parsed.scheme or '').lower()}://{netloc}{parsed.path}"


def _proxy_route_identity(name: str, value: str) -> str:
    """Normalize proxy routing for provenance: scheme/host/port/NO_PROXY, no userinfo."""
    if name.lower() == "no_proxy":
        parts: set[str] = set()
        for part in value.split(","):
            token = part.strip()
            if not token:
                continue
            if "://" in token or "@" in token:
                parts.add(_proxy_url_route(token))
            else:
                parts.add(token.lower())
        return ",".join(sorted(parts))
    return _proxy_url_route(value)


def _hash_effective_runtime_options(*, plan: RunPlan) -> str:
    """Hash runtime-affecting launch inputs so evidence identity tracks effective config."""
    digest = hashlib.sha256()
    runtime_id = plan.runtime_id or ""
    digest.update(runtime_id.encode("utf-8"))
    digest.update(b"\0")
    digest.update(f"network_policy={plan.network_policy}".encode())
    digest.update(b"\0")
    for key in _RUNTIME_EFFECTIVE_ENV_KEYS:
        value = os.environ.get(key, "")
        digest.update(key.encode("utf-8"))
        digest.update(b"=")
        digest.update(value.encode("utf-8"))
        digest.update(b"\0")
    # Hash non-secret proxy routing identity (endpoint/NO_PROXY), never credentials.
    for key in _PROXY_PRESENCE_ENV_KEYS:
        raw = os.environ.get(key)
        digest.update(key.encode("utf-8"))
        digest.update(b"=")
        if raw:
            digest.update(_proxy_route_identity(key, raw).encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _combine_config_hashes(*parts: str | None) -> str | None:
    present = [p for p in parts if p]
    if not present:
        return None
    digest = hashlib.sha256()
    for part in present:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return f"sha256:{digest.hexdigest()}"


def _capture_runtime_provenance(
    plan: RunPlan,
    *,
    profile: RuntimeProfile | None = None,
) -> _RuntimeProvenance | None:
    """Best-effort runtime version + config hash; leave None on any capture failure.

    Harbor runtimes execute the agent inside the harness container, so the host
    ``version_command`` cannot prove what ran: skip the host probe and fold the
    profile's ``agent_version_pin`` into the config hash instead. The evidence
    row's ``runtime_version`` for Harbor runs is stamped from the trial
    result's ``agent_info`` (see :func:`_evidence_from_outcome`).
    """
    if plan.runtime_id is None:
        if plan.agent_id is None or plan.actor_binding_snapshot is None:
            return None
        # A native agent has no host runtime to probe; its effective launch
        # inputs are the confirmed actor binding plus the same env/proxy
        # identity a runtime row folds into its config hash.
        env_hash = _hash_effective_runtime_options(plan=plan)
        actor_part = f"actor_binding_sha256={plan.actor_binding_snapshot.sha256}"
        return _RuntimeProvenance(
            runtime_version=None,
            runtime_config_hash=_combine_config_hashes(env_hash, actor_part),
        )
    if profile is None:
        try:
            profile = load_runtime_catalog().by_id(plan.runtime_id)
        except BenchEvalError:
            return _RuntimeProvenance(runtime_version=None, runtime_config_hash=None)
    env_hash = _hash_effective_runtime_options(plan=plan)
    file_hash = _hash_config_inputs(
        profile.versioning.config_hash_inputs,
        root=_repo_root(),
    )
    if plan.requires_harbor or plan.adapter_id == SWEBENCH_ADAPTER_ID:
        pin = profile.versioning.agent_version_pin
        pin_part = f"agent_version_pin={pin.strip()}" if pin and pin.strip() else None
        config_hash = _combine_config_hashes(file_hash, env_hash, pin_part)
        return _RuntimeProvenance(runtime_version=None, runtime_config_hash=config_hash)
    version = _run_version_command(profile.versioning.version_command)
    config_hash = _combine_config_hashes(file_hash, env_hash)
    return _RuntimeProvenance(runtime_version=version, runtime_config_hash=config_hash)


_PRODUCER_SKIP_DIR_NAMES = frozenset({"__pycache__", ".git", ".ruff_cache", ".pytest_cache"})
_PRODUCER_UNTRACKED_PREFIXES = ("src/bencheval/", "config/")


def _read_producer_file_bytes(path: Path) -> bytes:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as e:
        raise BenchEvalError(f"cannot open producer content {path}: {e}") from e
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink < 1:
            raise BenchEvalError(f"producer content is not a linked regular file: {path}")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    except OSError as e:
        raise BenchEvalError(f"cannot read producer content {path}: {e}") from e
    finally:
        os.close(descriptor)


def _iter_owned_files(root: Path, *, suffix: str | None = None) -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    if not root.is_dir():
        return entries
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if name not in _PRODUCER_SKIP_DIR_NAMES)
        for name in sorted(filenames):
            if suffix is not None and not name.endswith(suffix):
                continue
            path = Path(dirpath) / name
            data = _read_producer_file_bytes(path)
            entries.append((path.relative_to(root).as_posix(), data))
    return entries


def _producer_content_digest() -> str:
    import bencheval

    digest = hashlib.sha256()
    digest.update(b"producer-content-v1\0")
    package_root = Path(bencheval.__file__).resolve().parent
    package_entries = _iter_owned_files(package_root, suffix=".py")
    if not package_entries:
        raise BenchEvalError("producer package contains no Python source files")
    for rel, data in package_entries:
        digest.update(b"pkg:")
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    config_root = _repo_root() / "config"
    if config_root.is_dir():
        for rel, data in _iter_owned_files(config_root):
            digest.update(b"cfg:")
            digest.update(rel.encode("utf-8"))
            digest.update(b"\0")
            digest.update(data)
            digest.update(b"\0")
    return f"sha256:{digest.hexdigest()}"


def _git_producer_fields(root: Path) -> dict[str, str]:
    if not (root / ".git").exists():
        return {}
    try:
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return {}
    if not commit:
        return {}
    fields = {"producer_git_commit": commit}
    try:
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "-uall"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=5,
        )
        diff = subprocess.run(
            ["git", "-C", str(root), "diff", "HEAD"],
            check=True,
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return fields
    extra = bytearray()
    for line in status.stdout.splitlines():
        rel = line[3:].strip() if len(line) >= 4 else ""
        if not rel.startswith(_PRODUCER_UNTRACKED_PREFIXES):
            continue
        data = _read_producer_file_bytes(root / rel)
        extra.extend(rel.encode("utf-8"))
        extra.extend(b"\0")
        extra.extend(data)
        extra.extend(b"\0")
    dirty = bool(status.stdout.strip()) or bool(diff.stdout) or bool(extra)
    fields["producer_dirty"] = "1" if dirty else "0"
    if dirty:
        fields["producer_dirty_digest"] = hashlib.sha256(
            status.stdout.encode("utf-8") + b"\0" + diff.stdout + b"\0" + extra,
        ).hexdigest()
    return fields


def _producer_identity() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    try:
        package_version = version("bencheval")
    except PackageNotFoundError as e:
        raise BenchEvalError("producer package version is unavailable") from e
    if not package_version.strip() or package_version.strip() == "unknown":
        raise BenchEvalError("producer package version is unknown")
    identity = {
        "producer_package_version": package_version,
        "producer_content_sha256": _producer_content_digest(),
    }
    identity.update(_git_producer_fields(_repo_root()))
    return identity


def _apply_provenance(
    record: EvidenceRecord,
    provenance: _RuntimeProvenance | None,
    provider_config_hash: str,
    producer_identity: dict[str, str],
) -> EvidenceRecord:
    update: dict[str, object] = {"provider_config_hash": provider_config_hash}
    if provenance is not None:
        update["runtime_config_hash"] = provenance.runtime_config_hash
        # Keep a row-carried runtime_version (Harbor rows carry the
        # container-side agent_info version); the host probe only fills rows
        # that carry none.
        if record.runtime_version is None:
            update["runtime_version"] = provenance.runtime_version
    metadata = dict(record.adapter_metadata)
    metadata.update(producer_identity)
    update["adapter_metadata"] = metadata
    return record.model_copy(
        update=update,
    )


@dataclass(frozen=True, slots=True)
class _ProvenanceEvidenceSink:
    """Jsonl sink that stamps runtime provenance onto every appended row."""

    inner: JsonlEvidenceSink
    provenance: _RuntimeProvenance | None
    provider_config_hash: str
    producer_identity: dict[str, str]

    def append_jsonl(self, path: Path, record: EvidenceRecord) -> None:
        self.inner.append_jsonl(
            path,
            _apply_provenance(
                record,
                self.provenance,
                self.provider_config_hash,
                self.producer_identity,
            ),
        )


def _evidence_sink(plan: RunPlan) -> _ProvenanceEvidenceSink:
    provider_config_hash = resolve_openai_compatible_launch(
        plan.provider_id,
        require_api_key=False,
    ).config_hash
    return _ProvenanceEvidenceSink(
        JsonlEvidenceSink(),
        _capture_runtime_provenance(plan),
        provider_config_hash,
        _producer_identity(),
    )


def _execution_profile_for_plan(plan: RunPlan) -> ExecutionProfile:
    if plan.requires_harbor:
        return "E2"
    if plan.requires_sandbox:
        return "E1"
    return "E0"


def control_plane_interpretation_label(plan: RunPlan) -> InterpretationLabel:
    """Map a frozen :class:`RunPlan` to the evidence/report interpretation label."""
    return _interpretation_label(plan)


def _interpretation_label(plan: RunPlan) -> InterpretationLabel:
    if plan.diagnostic:
        return "diagnostic"
    if plan.benchmark_id == "swe-bench-verified":
        return "contaminated_or_legacy"
    validity = plan.comparison_validity
    if validity == "invalid":
        return "rough_regression"
    if validity == "diagnostic_only":
        return "benchmark_native_claim"
    if validity in ("model_comparison", "runtime_comparison", "adapter_smoke", "rough_regression"):
        return validity
    return "adapter_smoke"


def _contamination_label(plan: RunPlan) -> str | None:
    if any("contamination" in c for c in plan.caveats):
        return "public_possible"
    return None


def _backend_for_plan(plan: RunPlan) -> ExecutionBackend:
    # BFCL/GPQA/HLE are all model-only inspect-driven adapters; their scored
    # rows stamp INSPECT_BACKEND, so budget-skip and adapter-failure rows must
    # stamp the same backend (review F004: bfcl was omitted here and mixed
    # "harbor" failure rows into "inspect" runs).
    if plan.adapter_id == CYBERMETRIC_ADAPTER_ID:
        # The lane calls the provider from this process: no Inspect, no Harbor.
        return LOCAL_BACKEND
    if plan.adapter_id in (
        GPQA_ADAPTER_ID,
        HLE_ADAPTER_ID,
        BFCL_ADAPTER_ID,
        SWEBENCH_ADAPTER_ID,
    ):
        return INSPECT_BACKEND
    return HARBOR_BACKEND


def _with_planned_wall_budget_metadata(
    plan: RunPlan,
    adapter_metadata: Mapping[str, str],
) -> dict[str, str]:
    merged = dict(adapter_metadata)
    merged.setdefault(
        "max_wall_clock_sec_per_instance",
        str(plan.max_wall_clock_sec_per_instance),
    )
    merged.setdefault(
        "max_wall_clock_sec",
        str(plan.max_wall_clock_sec),
    )
    return merged


def _evidence_from_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: TerminalBenchInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
    extra_artifact_paths: Sequence[str] = (),
) -> EvidenceRecord:
    artifact_paths: list[str] = []
    if outcome.raw_result_path:
        artifact_paths.append(outcome.raw_result_path)
    if outcome.stdout_path:
        artifact_paths.append(outcome.stdout_path)
    if outcome.stderr_path:
        artifact_paths.append(outcome.stderr_path)
    artifact_paths.extend(extra_artifact_paths)

    failure_labels: list[str] = []
    if not outcome.primary_pass and outcome.failure_class:
        failure_labels.append(outcome.failure_class)
    # Stamp native only when Harbor produced an identity-bound result artifact.
    verifier_label = "native" if outcome.raw_result_path else None

    return EvidenceRecord(
        run_id=run_id,
        task_id=outcome.instance_id,
        model_id=plan.model_id,
        execution_profile=execution_profile,
        backend=HARBOR_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=outcome.partial_score,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_labels=failure_labels,
        artifact_paths=artifact_paths,
        verifier_log_path=outcome.raw_result_path,
        adapter_metadata=_with_planned_wall_budget_metadata(plan, outcome.adapter_metadata),
        created_at=datetime.now(tz=UTC),
        benchmark_id=plan.benchmark_id,
        benchmark_version=_evidence_benchmark_version(plan, outcome.adapter_metadata),
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        harness_version=outcome.adapter_metadata.get("harness_version"),
        runtime_id=plan.runtime_id,
        runtime_kind=plan.runtime_kind,
        # Harbor rows carry the container-side agent version from the trial
        # result's agent_info; _apply_provenance keeps it (the host probe is
        # skipped for Harbor plans and only fills rows that carry none).
        runtime_version=outcome.agent_version,
        agent_id=plan.agent_id,
        provider_id=plan.provider_id,
        judge_model_id=plan.judge_model_id,
        instance_id=outcome.instance_id,
        native_score=outcome.native_score,
        normalized_score=outcome.partial_score,
        interpretation_label=_interpretation_label(plan),
        contamination_label=_contamination_label(plan),
        failure_class=outcome.failure_class,
        cleanup_result=cleanup_result,
        verifier_integrity_label=verifier_label,
        access_control_source=(
            outcome.access_evidence.access_control_source
            if outcome.access_evidence is not None
            else None
        ),
        egress_control=(
            outcome.access_evidence.egress_control if outcome.access_evidence is not None else None
        ),
        repository_history=(
            outcome.access_evidence.repository_history
            if outcome.access_evidence is not None
            else None
        ),
        retrieval_audit=(
            outcome.access_evidence.retrieval_audit if outcome.access_evidence is not None else None
        ),
        token_usage=outcome.token_usage,
    )


def _record_budget_skip(
    *,
    plan: RunPlan,
    run_id: str,
    instance_id: str,
    execution_profile: ExecutionProfile,
    spent_cost_usd: float,
    spent_wall_sec: float,
) -> EvidenceRecord:
    """Evidence row for an instance never launched because the run envelope was exhausted."""
    return EvidenceRecord(
        run_id=run_id,
        task_id=instance_id,
        model_id=plan.model_id,
        execution_profile=execution_profile,
        backend=_backend_for_plan(plan),
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=0.0,
        failure_labels=["runtime_budget_exceeded"],
        artifact_paths=[],
        adapter_metadata={
            "adapter_id": plan.adapter_id,
            "spent_cost_usd": f"{spent_cost_usd:.6f}",
            "spent_wall_sec": f"{spent_wall_sec:.3f}",
            "max_cost_usd": f"{plan.max_cost_usd:.6f}",
            "max_wall_clock_sec": str(plan.max_wall_clock_sec),
            "max_wall_clock_sec_per_instance": str(plan.max_wall_clock_sec_per_instance),
        },
        created_at=datetime.now(tz=UTC),
        benchmark_id=plan.benchmark_id,
        benchmark_version=_evidence_benchmark_version(plan),
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        runtime_id=plan.runtime_id,
        runtime_kind=plan.runtime_kind,
        agent_id=plan.agent_id,
        provider_id=plan.provider_id,
        judge_model_id=plan.judge_model_id,
        instance_id=instance_id,
        interpretation_label=_interpretation_label(plan),
        contamination_label=_contamination_label(plan),
        failure_class="runtime_budget_exceeded",
        cleanup_result="skipped",
    )


def _apply_cleanup(
    *,
    plan: RunPlan,
    instance_artifacts: Path,
    primary_pass: bool,
) -> CleanupResult:
    report = cleanup_transient_artifacts(
        instance_artifacts,
        policy=plan.cleanup_policy,
        primary_pass=primary_pass,
    )
    if not report.attempted:
        return "skipped"
    return "success" if report.removed_paths else "skipped"


def _evidence_benchmark_version(
    plan: RunPlan,
    adapter_metadata: Mapping[str, str] | None = None,
) -> str | None:
    """Prefer captured release/adapter identity over provisional planner labels.

    Terminal-Bench stamps its pinned release; the gpqa/hle/bfcl adapters stamp
    their verified pinned identity into ``adapter_metadata["benchmark_version"]``
    after pre-launch verification, which wins over the plan's provisional label.
    When the adapter captured nothing, the provisional plan label stands and
    qualification keeps failing closed on it.
    """
    if plan.adapter_id == TERMINAL_BENCH_ADAPTER_ID:
        return TERMINAL_BENCH_RELEASE_VERSION
    if adapter_metadata:
        captured = adapter_metadata.get("benchmark_version")
        if captured:
            return captured
    return plan.benchmark_version


def _budget_exhausted(plan: RunPlan, *, spent_cost_usd: float, spent_wall_sec: float) -> bool:
    cost_hit = plan.max_cost_usd > 0 and spent_cost_usd >= plan.max_cost_usd
    wall_hit = plan.max_wall_clock_sec > 0 and spent_wall_sec >= plan.max_wall_clock_sec
    return cost_hit or wall_hit


def _instance_timeout_allowance(
    plan: RunPlan,
    *,
    effective_spent_wall_sec: float,
) -> int | float:
    per_inst = max(1, plan.max_wall_clock_sec_per_instance)
    if plan.max_wall_clock_sec <= 0:
        return per_inst
    left = plan.max_wall_clock_sec - effective_spent_wall_sec
    return per_inst if left >= per_inst else max(0.001, left)


def _record_instance_failure(
    *,
    plan: RunPlan,
    run_id: str,
    instance_id: str,
    execution_profile: ExecutionProfile,
    error: AdapterFailureError,
    artifacts_dir: Path,
    cleanup_result: CleanupResult | None = None,
    extra_artifact_paths: Sequence[str] = (),
) -> EvidenceRecord:
    failure_log = artifacts_dir / "adapter_failure.json"
    # open_owned_dir_fd creates the parent when missing and converts OSError
    # to BenchEvalError (e.g. FileExistsError when the agent swapped the
    # instance dir to a regular file) instead of leaking a raw traceback out
    # of this failure handler. The anchored, no-follow, exclusive recreate
    # then unlinks a planted symlink or hard link (never opening, truncating,
    # or following it) and replaces it with a fresh regular file.
    failure_log_fd = open_owned_dir_fd(
        failure_log.parent,
        role="instance failure-log directory",
    )
    try:
        write_text_at_exclusive(
            failure_log_fd,
            failure_log.name,
            json.dumps(
                {
                    "instance_id": instance_id,
                    "failure_label": error.failure_label,
                    "message": str(error),
                },
                indent=2,
            )
            + "\n",
        )
    finally:
        os.close(failure_log_fd)
    root = _repo_root()
    try:
        rel_log = str(failure_log.resolve().relative_to(root))
    except ValueError:
        rel_log = str(failure_log.resolve())

    metadata = _with_planned_wall_budget_metadata(plan, error.adapter_metadata)
    metadata.setdefault("adapter_id", plan.adapter_id)
    merged_artifacts: list[str] = []
    for candidate in (
        *extra_artifact_paths,
        *error.artifact_paths,
        *(
            (metadata["harbor_official_result"],)
            if isinstance(metadata.get("harbor_official_result"), str)
            and metadata["harbor_official_result"]
            else ()
        ),
    ):
        if candidate not in merged_artifacts:
            merged_artifacts.append(candidate)

    return EvidenceRecord(
        run_id=run_id,
        task_id=instance_id,
        model_id=plan.model_id,
        execution_profile=execution_profile,
        backend=_backend_for_plan(plan),
        primary_pass=False,
        partial_score=0.0,
        cost_usd=error.cost_usd,
        latency_sec=error.latency_sec,
        failure_labels=[error.failure_label],
        artifact_paths=merged_artifacts,
        verifier_log_path=rel_log,
        adapter_metadata=metadata,
        created_at=datetime.now(tz=UTC),
        benchmark_id=plan.benchmark_id,
        benchmark_version=_evidence_benchmark_version(plan, metadata),
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        runtime_id=plan.runtime_id,
        runtime_kind=plan.runtime_kind,
        agent_id=plan.agent_id,
        provider_id=plan.provider_id,
        judge_model_id=plan.judge_model_id,
        instance_id=instance_id,
        interpretation_label=_interpretation_label(plan),
        contamination_label=_contamination_label(plan),
        failure_class=(
            error.failure_label if error.failure_label in _FAILURE_LABELS else "adapter_error"
        ),
        cleanup_result=cleanup_result,
    )


def _evidence_from_scored_instance(
    *,
    plan: RunPlan,
    run_id: str,
    instance_id: str,
    execution_profile: ExecutionProfile,
    backend: ExecutionBackend,
    primary_pass: bool,
    partial_score: float,
    cost_usd: float,
    latency_sec: float,
    failure_class: FailureLabel | None,
    native_score: dict[str, object],
    adapter_metadata: dict[str, str],
    paths: tuple[str | None, ...],
    verifier_log_path: str | None,
    counts_toward_pass_at_k: bool | None = None,
    cleanup_result: CleanupResult | None = None,
    runtime_version: str | None = None,
    access_evidence: EffectiveAccessEvidence | None = None,
    token_usage: dict[str, int] | None = None,
    verifier_integrity_label: VerifierIntegrityLabel | None = None,
) -> EvidenceRecord:
    artifact_paths = [p for p in paths if p]
    failure_labels: list[str] = []
    if not primary_pass and failure_class:
        failure_labels.append(failure_class)
    # Official/native scorer path only — stdout/stderr alone never authorize native.
    verifier_label = (
        verifier_integrity_label
        if verifier_integrity_label is not None
        else ("native" if verifier_log_path else None)
    )
    return EvidenceRecord(
        run_id=run_id,
        task_id=instance_id,
        model_id=plan.model_id,
        execution_profile=execution_profile,
        backend=backend,
        primary_pass=primary_pass,
        partial_score=partial_score,
        cost_usd=cost_usd,
        latency_sec=latency_sec,
        failure_labels=failure_labels,
        artifact_paths=artifact_paths,
        verifier_log_path=verifier_log_path,
        adapter_metadata=_with_planned_wall_budget_metadata(plan, adapter_metadata),
        created_at=datetime.now(tz=UTC),
        benchmark_id=plan.benchmark_id,
        benchmark_version=_evidence_benchmark_version(plan, adapter_metadata),
        slice_id=plan.slice_id,
        adapter_id=plan.adapter_id,
        harness_kind=plan.harness_kind,
        harness_version=adapter_metadata.get("harness_version"),
        runtime_id=plan.runtime_id,
        runtime_kind=plan.runtime_kind,
        runtime_version=runtime_version,
        agent_id=plan.agent_id,
        provider_id=plan.provider_id,
        judge_model_id=plan.judge_model_id,
        instance_id=instance_id,
        native_score=native_score,
        normalized_score=partial_score,
        interpretation_label=_interpretation_label(plan),
        contamination_label=_contamination_label(plan),
        failure_class=failure_class,
        cleanup_result=cleanup_result,
        counts_toward_pass_at_k=counts_toward_pass_at_k,
        verifier_integrity_label=verifier_label,
        access_control_source=(
            access_evidence.access_control_source if access_evidence is not None else None
        ),
        egress_control=access_evidence.egress_control if access_evidence is not None else None,
        repository_history=(
            access_evidence.repository_history if access_evidence is not None else None
        ),
        retrieval_audit=access_evidence.retrieval_audit if access_evidence is not None else None,
        token_usage=token_usage,
    )


def _evidence_from_gpqa_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: GpqaInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
) -> EvidenceRecord:
    return _evidence_from_scored_instance(
        plan=plan,
        run_id=run_id,
        instance_id=outcome.instance_id,
        execution_profile=execution_profile,
        backend=INSPECT_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=outcome.partial_score,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_class=outcome.failure_class,
        native_score=outcome.native_score,
        adapter_metadata=outcome.adapter_metadata,
        paths=(outcome.verifier_log_path, outcome.stdout_path, outcome.stderr_path),
        verifier_log_path=outcome.verifier_log_path,
        counts_toward_pass_at_k=outcome.counts_toward_pass_at_k,
        cleanup_result=cleanup_result,
        access_evidence=outcome.access_evidence,
    )


def _evidence_from_hle_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: HleInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
) -> EvidenceRecord:
    return _evidence_from_scored_instance(
        plan=plan,
        run_id=run_id,
        instance_id=outcome.instance_id,
        execution_profile=execution_profile,
        backend=INSPECT_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=outcome.partial_score,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_class=outcome.failure_class,
        native_score=outcome.native_score,
        adapter_metadata=outcome.adapter_metadata,
        paths=(outcome.verifier_log_path, outcome.stdout_path, outcome.stderr_path),
        verifier_log_path=outcome.verifier_log_path,
        counts_toward_pass_at_k=outcome.counts_toward_pass_at_k,
        cleanup_result=cleanup_result,
        access_evidence=outcome.access_evidence,
        token_usage=outcome.token_usage,
    )


def _bfcl_token_usage(outcome: BfclInstanceOutcome) -> dict[str, int] | None:
    """Token accounting from the retained official generation record, when it holds an answer."""
    usage = outcome.native_score.get("generation_usage")
    if not isinstance(usage, dict):
        return None
    counts = {}
    for key, field_name in (
        ("input_token_count", "input_tokens"),
        ("output_token_count", "output_tokens"),
    ):
        value = usage.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            counts[field_name] = value
    return counts or None


def _evidence_from_bfcl_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: BfclInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
) -> EvidenceRecord:
    return _evidence_from_scored_instance(
        plan=plan,
        run_id=run_id,
        instance_id=outcome.instance_id,
        execution_profile=execution_profile,
        backend=INSPECT_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=outcome.partial_score,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_class=outcome.failure_class,
        native_score=outcome.native_score,
        adapter_metadata=outcome.adapter_metadata,
        paths=(
            outcome.verifier_log_path,
            outcome.generation_record_path,
            outcome.stdout_path,
            outcome.stderr_path,
            *outcome.study_artifact_paths,
        ),
        verifier_log_path=outcome.verifier_log_path,
        cleanup_result=cleanup_result,
        access_evidence=outcome.access_evidence,
        token_usage=_bfcl_token_usage(outcome),
    )


def _evidence_from_swebench_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: SwebenchInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
) -> EvidenceRecord:
    return _evidence_from_scored_instance(
        plan=plan,
        run_id=run_id,
        instance_id=outcome.instance_id,
        execution_profile=execution_profile,
        backend=INSPECT_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=outcome.partial_score,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_class=outcome.failure_class,
        native_score=outcome.native_score,
        adapter_metadata=outcome.adapter_metadata,
        paths=(
            outcome.verifier_log_path,
            outcome.predictions_path,
            outcome.summary_path,
            *outcome.identity_artifact_paths,
            outcome.stdout_path,
            outcome.stderr_path,
            outcome.workspace_diff_path,
        ),
        verifier_log_path=outcome.verifier_log_path,
        cleanup_result=cleanup_result,
        runtime_version=outcome.adapter_metadata.get("inspect_runtime_version"),
        access_evidence=outcome.access_evidence,
    )


def _evidence_from_cybermetric_outcome(
    *,
    plan: RunPlan,
    run_id: str,
    outcome: CybermetricInstanceOutcome,
    execution_profile: ExecutionProfile,
    cleanup_result: CleanupResult | None = None,
) -> EvidenceRecord:
    # BenchEval reimplements the pinned cybermetric-evaluator-v1 parse-and-compare
    # rule locally: never an upstream scorer log (never ``native``, verifier_log_path=None).
    # Stamp ``bencheval`` on scored outcomes and leave unscored infra/budget failures None.
    return _evidence_from_scored_instance(
        plan=plan,
        run_id=run_id,
        instance_id=outcome.instance_id,
        execution_profile=execution_profile,
        backend=LOCAL_BACKEND,
        primary_pass=outcome.primary_pass,
        partial_score=1.0 if outcome.primary_pass else 0.0,
        cost_usd=outcome.cost_usd,
        latency_sec=outcome.latency_sec,
        failure_class=outcome.failure_class,
        native_score=dict(outcome.native_score),
        adapter_metadata=dict(outcome.adapter_metadata),
        paths=tuple(outcome.artifact_paths),
        verifier_log_path=None,
        counts_toward_pass_at_k=outcome.counts_toward_pass_at_k,
        cleanup_result=cleanup_result,
        access_evidence=outcome.access_evidence,
        token_usage=dict(outcome.token_usage),
        verifier_integrity_label="bencheval" if outcome.counts_toward_pass_at_k else None,
    )


# Adapters with a real executor dispatch in this module; ``--diagnostic`` may
# relax the catalog ``executable`` gate only for these.
_DIAGNOSTIC_CAPABLE_ADAPTER_IDS = frozenset(
    {
        TERMINAL_BENCH_ADAPTER_ID,
        GPQA_ADAPTER_ID,
        HLE_ADAPTER_ID,
        BFCL_ADAPTER_ID,
        SWEBENCH_ADAPTER_ID,
        CYBERMETRIC_ADAPTER_ID,
    },
)
# Adapters that call the provider directly; no agent can be dispatched there.
_MODEL_ONLY_ADAPTER_IDS = frozenset(
    {
        GPQA_ADAPTER_ID,
        HLE_ADAPTER_ID,
        BFCL_ADAPTER_ID,
        SWEBENCH_ADAPTER_ID,
        CYBERMETRIC_ADAPTER_ID,
    },
)


def diagnostic_capable_benchmark(benchmark: BenchmarkEntry) -> bool:
    """True when a demoted benchmark still has a wired executor dispatch."""
    return benchmark.adapter_id in _DIAGNOSTIC_CAPABLE_ADAPTER_IDS


def _require_executable_benchmark(plan: RunPlan) -> None:
    catalog = load_benchmark_catalog()
    benchmark = catalog.by_id_or_alias(plan.benchmark_id)
    support = execution_support_label(benchmark)
    if support == "executable_adapter":
        return
    # Explicitly opted-in diagnostic runs may execute a demoted benchmark, but
    # only when its adapter has a real dispatch path below — a diagnostic run
    # is still a real launch, never an invented one, and its evidence can never
    # register ``passed`` (the registration gate re-checks ``executable``).
    if plan.diagnostic and plan.adapter_id in _DIAGNOSTIC_CAPABLE_ADAPTER_IDS:
        return
    hint = (
        "; opt in with --diagnostic for a labeled, non-registering run"
        if plan.adapter_id in _DIAGNOSTIC_CAPABLE_ADAPTER_IDS
        else ""
    )
    raise BenchEvalError(
        f"benchmark {plan.benchmark_id!r} has execution_support={support!r}; "
        f"control-plane execute requires executable_adapter{hint}",
    )


def _persist_frozen_run_plan(run_artifacts: Path, plan: RunPlan) -> None:
    artifacts_fd = open_owned_dir_fd(run_artifacts, role="control-plane run artifacts")
    try:
        write_text_at_exclusive(artifacts_fd, "run-plan.json", plan.model_dump_json() + "\n")
    finally:
        os.close(artifacts_fd)


def _claim_control_plane_outputs(
    *,
    output_path: Path,
    artifacts_dir: Path | None,
    rid: str,
    root: Path,
    plan: RunPlan,
) -> Path:
    """Exclusive evidence file + empty run-artifacts tree for one control-plane run."""
    run_artifacts = artifacts_dir or (_results_root() / "raw" / rid)
    artifacts_created = claim_exclusive_run_outputs(
        evidence_path=output_path,
        artifacts_path=run_artifacts,
    )
    try:
        _persist_frozen_run_plan(run_artifacts, plan)
    except Exception:
        rollback_claimed_run_outputs(
            evidence_path=output_path,
            artifacts_path=run_artifacts,
            artifacts_created=artifacts_created,
            evidence_claimed=True,
        )
        raise
    return run_artifacts


def execute_control_plane_run(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None = None,
    harbor_process_runner: HarborProcessRunner | None = None,
    gpqa_process_runner: GpqaProcessRunner | None = None,
    hle_process_runner: HleProcessRunner | None = None,
    bfcl_process_runner: BfclProcessRunner | None = None,
    swebench_process_runner: SwebenchProcessRunner | None = None,
    agent_process_runner: ExternalAgentProcessRunner | None = None,
    momo_process_runner: ExternalAgentProcessRunner | None = None,
    gpqa_benchmark_identity: str | None = None,
    hle_benchmark_identity: str | None = None,
    bfcl_benchmark_identity: str | None = None,
    bfcl_derived_source: DerivedSource | None = None,
    run_id: str | None = None,
    agent_catalog: AgentCatalog | None = None,
    cybermetric_request_runner: CybermetricRequestRunner | None = None,
) -> ControlPlaneRunSummary:
    """Dispatch a ``RunPlan`` to the matching adapter and append evidence rows."""
    unsupported_cap = unsupported_max_completion_tokens_reason(plan)
    if unsupported_cap is not None:
        raise BenchEvalError(unsupported_cap)
    if plan.agent_id is not None and plan.adapter_id in _MODEL_ONLY_ADAPTER_IDS:
        # The adapter property comes first: no agent binding, admitted or not,
        # can make a model-only lane dispatch an agent.
        raise BenchEvalError(
            f"adapter {plan.adapter_id!r} is model-only; agent {plan.agent_id!r} "
            "cannot be dispatched there",
        )
    native_agent = _launchable_native_agent(plan, agent_catalog)
    _require_executable_benchmark(plan)
    if plan.adapter_id == GPQA_ADAPTER_ID:
        return _execute_gpqa(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            gpqa_process_runner=gpqa_process_runner,
            gpqa_benchmark_identity=gpqa_benchmark_identity,
            run_id=run_id,
        )
    if plan.adapter_id == HLE_ADAPTER_ID:
        return _execute_hle(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            hle_process_runner=hle_process_runner,
            hle_benchmark_identity=hle_benchmark_identity,
            run_id=run_id,
        )
    if plan.adapter_id == BFCL_ADAPTER_ID:
        return _execute_bfcl(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            bfcl_process_runner=bfcl_process_runner,
            bfcl_benchmark_identity=bfcl_benchmark_identity,
            bfcl_derived_source=bfcl_derived_source,
            run_id=run_id,
        )
    if plan.adapter_id == SWEBENCH_ADAPTER_ID:
        return _execute_swebench(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            swebench_process_runner=swebench_process_runner,
            run_id=run_id,
        )
    if plan.adapter_id == CYBERMETRIC_ADAPTER_ID:
        return _execute_cybermetric(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            cybermetric_request_runner=cybermetric_request_runner,
            run_id=run_id,
        )
    if plan.agent_id is not None and native_agent is None:
        # Legacy admitted external-CLI scaffold: non-authoritative capture only.
        runner = agent_process_runner or momo_process_runner
        summary = execute_external_agent_run(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            process_runner=runner,
            run_id=run_id,
        )
        return ControlPlaneRunSummary(
            run_id=summary.run_id,
            instance_count=summary.instance_count,
            passed_count=summary.passed_count,
            failed_count=summary.failed_count,
            output_path=summary.output_path,
        )
    if plan.adapter_id == TERMINAL_BENCH_ADAPTER_ID:
        return _execute_terminal_bench_harbor(
            plan=plan,
            output_path=output_path,
            artifacts_dir=artifacts_dir,
            harbor_process_runner=harbor_process_runner,
            run_id=run_id,
        )
    raise BenchEvalError(
        f"no executor for adapter_id={plan.adapter_id!r}; "
        f"supported: {TERMINAL_BENCH_ADAPTER_ID!r}, {GPQA_ADAPTER_ID!r}, "
        f"{HLE_ADAPTER_ID!r}, {BFCL_ADAPTER_ID!r}, {SWEBENCH_ADAPTER_ID!r}, "
        f"{CYBERMETRIC_ADAPTER_ID!r}",
    )


def _launchable_native_agent(
    plan: RunPlan, agent_catalog: AgentCatalog | None
) -> AgentProfile | None:
    """Gate a plan's agent before any output reservation.

    Returns the ``kind: harbor`` profile the benchmark adapter dispatches, or
    None for model-only plans and legacy admitted external-CLI scaffolds. The
    confirmed actor binding must still equal the profile's current binding: a
    profile edited after planning is refused, never re-read silently.
    """
    if plan.agent_id is None:
        return None
    try:
        profile = resolve_launchable_agent(
            plan.agent_id, catalog=agent_catalog, diagnostic=plan.diagnostic
        )
    except KeyError as e:
        raise BenchEvalError(f"unknown agent {plan.agent_id!r}") from e
    if profile.agent.kind != "harbor":
        return None
    snapshot = plan.actor_binding_snapshot
    if snapshot is None:
        raise BenchEvalError(
            f"agent {plan.agent_id!r} plan carries no confirmed actor binding; "
            "re-plan before launching",
        )
    current = actor_binding_for_agent(profile)
    if current.sha256 != snapshot.sha256:
        raise BenchEvalError(
            f"agent {plan.agent_id!r} binding changed since planning "
            f"({snapshot.sha256} -> {current.sha256}); re-plan before launching",
        )
    return profile


_EXECUTION_ARTIFACT_DIR = "execution"
_ACTOR_BINDING_NAME = "actor-binding.json"


def _retain_actor_binding(run_artifacts: Path, plan: RunPlan, *, root: Path) -> str | None:
    """Retain the confirmed actor binding as ``execution/actor-binding.json``."""
    snapshot = plan.actor_binding_snapshot
    if snapshot is None:
        return None
    execution_dir = run_artifacts / _EXECUTION_ARTIFACT_DIR
    fd = open_owned_dir_fd(execution_dir, role="control-plane execution artifacts directory")
    try:
        write_text_at_exclusive(fd, _ACTOR_BINDING_NAME, snapshot.model_dump_json(indent=2) + "\n")
    finally:
        os.close(fd)
    path = (execution_dir / _ACTOR_BINDING_NAME).resolve()
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _execute_terminal_bench_harbor(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    harbor_process_runner: HarborProcessRunner | None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    root = _repo_root()
    rid = run_id or new_run_id()
    # Binding drift, an uninstalled selector, a missing credential, or endpoint
    # drift stop the run before any output is reserved. The real runner gets
    # the whole plan doctor (host prerequisites plus the same launch-identity
    # resolution, reported together); an injected runner keeps the direct
    # identity check against its injected selector list.
    if harbor_process_runner is None:
        require_doctor_ok(run_plan_doctor(plan))
    else:
        preflight_harbor_launch(plan, real_runner=False)
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        actor_manifest = _retain_actor_binding(run_artifacts, plan, root=root)
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)

        passed = 0
        spent_cost_usd = 0.0
        spent_wall_sec = 0.0
        run_started = time.monotonic()
        for idx, inst in enumerate(plan.instances):
            instance_id = inst.instance_id
            effective_spent_wall_sec = (
                0.0 if idx == 0 else max(spent_wall_sec, time.monotonic() - run_started)
            )
            if _budget_exhausted(
                plan,
                spent_cost_usd=spent_cost_usd,
                spent_wall_sec=effective_spent_wall_sec,
            ):
                record = _record_budget_skip(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    spent_cost_usd=spent_cost_usd,
                    spent_wall_sec=effective_spent_wall_sec,
                )
                sink.append_jsonl(output_path, record)
                continue
            instance_artifacts = run_artifacts / instance_id
            instance_timeout = _instance_timeout_allowance(
                plan,
                effective_spent_wall_sec=effective_spent_wall_sec,
            )
            try:
                outcome = run_terminal_bench_instance(
                    plan=plan,
                    instance_id=instance_id,
                    artifacts_dir=run_artifacts,
                    repo_root=root,
                    process_runner=harbor_process_runner,
                    timeout_sec=instance_timeout,
                )
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=outcome.primary_pass,
                )
                tb_extra = (
                    *((actor_manifest,) if actor_manifest else ()),
                    *outcome.study_artifact_paths,
                )
                record = _evidence_from_outcome(
                    plan=plan,
                    run_id=rid,
                    outcome=outcome,
                    execution_profile=execution_profile,
                    cleanup_result=cleanup_result,
                    extra_artifact_paths=tb_extra,
                )
            except AdapterFailureError as e:
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=False,
                )
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    error=e,
                    artifacts_dir=instance_artifacts,
                    cleanup_result=cleanup_result,
                    extra_artifact_paths=(actor_manifest,) if actor_manifest else (),
                )
            spent_cost_usd += record.cost_usd
            spent_wall_sec += record.latency_sec
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)

        total = len(plan.instances)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


def _slice_slot_failure_error(
    error: AdapterFailureError,
    *,
    slot_index: int,
    total_slots: int,
) -> AdapterFailureError:
    """Attribute a single whole-slice failure's latency/cost once across fanned-out slots."""
    if total_slots <= 1:
        return error
    meta = dict(error.adapter_metadata)
    if slot_index == 0:
        meta.setdefault("slice_latency_attribution", "primary_slot")
        return AdapterFailureError(
            str(error),
            failure_label=error.failure_label,
            cost_usd=error.cost_usd,
            latency_sec=error.latency_sec,
            adapter_metadata=meta,
            artifact_paths=error.artifact_paths,
        )
    meta.setdefault("slice_latency_attribution", "attributed_to_first_slot")
    return AdapterFailureError(
        str(error),
        failure_label=error.failure_label,
        cost_usd=0.0,
        latency_sec=0.0,
        adapter_metadata=meta,
        artifact_paths=error.artifact_paths,
    )


def _execute_gpqa(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    gpqa_process_runner: GpqaProcessRunner | None,
    gpqa_benchmark_identity: str | None = None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    root = _repo_root()
    rid = run_id or new_run_id()
    if gpqa_process_runner is None:
        require_doctor_ok(run_plan_doctor(plan))
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)
        try:
            outcomes = run_gpqa_slice(
                plan=plan,
                artifacts_dir=run_artifacts,
                repo_root=root,
                process_runner=gpqa_process_runner,
                benchmark_identity=gpqa_benchmark_identity,
            )
        except AdapterFailureError as e:
            cleanup_result = _apply_cleanup(
                plan=plan,
                instance_artifacts=run_artifacts,
                primary_pass=False,
            )
            total_slots = len(plan.instances)
            for idx, inst in enumerate(plan.instances):
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=inst.instance_id,
                    execution_profile=execution_profile,
                    error=_slice_slot_failure_error(e, slot_index=idx, total_slots=total_slots),
                    artifacts_dir=run_artifacts / inst.instance_id,
                    cleanup_result=cleanup_result,
                )
                sink.append_jsonl(output_path, record)
            total = len(plan.instances)
            return ControlPlaneRunSummary(
                run_id=rid,
                instance_count=total,
                passed_count=0,
                failed_count=total,
                output_path=output_path.resolve(),
            )
        cleanup_result = _apply_cleanup(
            plan=plan,
            instance_artifacts=run_artifacts,
            primary_pass=any(o.primary_pass for o in outcomes),
        )
        passed = 0
        for outcome in outcomes:
            record = _evidence_from_gpqa_outcome(
                plan=plan,
                run_id=rid,
                outcome=outcome,
                execution_profile=execution_profile,
                cleanup_result=cleanup_result,
            )
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)
        total = len(outcomes)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


def _execute_hle(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    hle_process_runner: HleProcessRunner | None,
    hle_benchmark_identity: str | None = None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    root = _repo_root()
    rid = run_id or new_run_id()
    if hle_process_runner is None:
        # Missing checkout, dataset token, or candidate/judge credential stops
        # the run before any output is reserved.
        require_doctor_ok(run_plan_doctor(plan))
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)
        try:
            outcomes = run_hle_slice(
                plan=plan,
                artifacts_dir=run_artifacts,
                repo_root=root,
                process_runner=hle_process_runner,
                run_id=rid,
                benchmark_identity=hle_benchmark_identity,
            )
        except AdapterFailureError as e:
            cleanup_result = _apply_cleanup(
                plan=plan,
                instance_artifacts=run_artifacts,
                primary_pass=False,
            )
            total_slots = len(plan.instances)
            for idx, inst in enumerate(plan.instances):
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=inst.instance_id,
                    execution_profile=execution_profile,
                    error=_slice_slot_failure_error(e, slot_index=idx, total_slots=total_slots),
                    artifacts_dir=run_artifacts / inst.instance_id,
                    cleanup_result=cleanup_result,
                )
                sink.append_jsonl(output_path, record)
            total = len(plan.instances)
            return ControlPlaneRunSummary(
                run_id=rid,
                instance_count=total,
                passed_count=0,
                failed_count=total,
                output_path=output_path.resolve(),
            )
        cleanup_result = _apply_cleanup(
            plan=plan,
            instance_artifacts=run_artifacts,
            primary_pass=any(o.primary_pass for o in outcomes),
        )
        passed = 0
        for outcome in outcomes:
            record = _evidence_from_hle_outcome(
                plan=plan,
                run_id=rid,
                outcome=outcome,
                execution_profile=execution_profile,
                cleanup_result=cleanup_result,
            )
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)
        total = len(outcomes)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


def _execute_cybermetric(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    cybermetric_request_runner: CybermetricRequestRunner | None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    root = _repo_root()
    rid = run_id or new_run_id()
    if cybermetric_request_runner is None:
        # A missing or drifted snapshot, or an absent credential, stops the run
        # before any output is reserved.
        require_doctor_ok(run_plan_doctor(plan))
    # Bind before reserving anything (CF1; review SEC12-F002): the launch endpoint
    # must be the confirmed one, the population must be the verified pinned
    # snapshot, and every planned instance must be one of its records.
    resolve_confirmed_launch(plan, require_api_key=cybermetric_request_runner is None)
    dataset, attribution = load_pinned_cybermetric_dataset(
        cybermetric_identity_for(plan.benchmark_id)
    )
    require_planned_instances(plan, dataset)
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)
        try:
            outcomes = run_cybermetric_slice(
                plan=plan,
                artifacts_dir=run_artifacts,
                dataset=dataset,
                attribution=attribution,
                request_runner=cybermetric_request_runner,
                # Both walls are the plan's own fields (review SEC12-IMPL-F001): the
                # per-instance wall is each question's absolute deadline over its
                # attempts, the run-total wall the whole run's; neither is derived
                # from the other.
                timeout_sec=plan.max_wall_clock_sec_per_instance,
                run_wall_sec=plan.max_wall_clock_sec,
            )
        except AdapterFailureError as e:
            cleanup_result = _apply_cleanup(
                plan=plan,
                instance_artifacts=run_artifacts,
                primary_pass=False,
            )
            total_slots = len(plan.instances)
            for idx, inst in enumerate(plan.instances):
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=inst.instance_id,
                    execution_profile=execution_profile,
                    error=_slice_slot_failure_error(e, slot_index=idx, total_slots=total_slots),
                    artifacts_dir=run_artifacts / inst.instance_id,
                    cleanup_result=cleanup_result,
                )
                sink.append_jsonl(output_path, record)
            total = len(plan.instances)
            return ControlPlaneRunSummary(
                run_id=rid,
                instance_count=total,
                passed_count=0,
                failed_count=total,
                output_path=output_path.resolve(),
            )
        cleanup_result = _apply_cleanup(
            plan=plan,
            instance_artifacts=run_artifacts,
            primary_pass=any(o.primary_pass for o in outcomes),
        )
        passed = 0
        for outcome in outcomes:
            record = _evidence_from_cybermetric_outcome(
                plan=plan,
                run_id=rid,
                outcome=outcome,
                execution_profile=execution_profile,
                cleanup_result=cleanup_result,
            )
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)
        total = len(outcomes)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


def _execute_bfcl(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    bfcl_process_runner: BfclProcessRunner | None,
    bfcl_benchmark_identity: str | None = None,
    bfcl_derived_source: DerivedSource | None = None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    root = _repo_root()
    rid = run_id or new_run_id()
    if bfcl_process_runner is None:
        # Missing pinned package/data, unsupported binding, or credential stops
        # the run before any output is reserved; the adapter still re-verifies
        # the installed identity immediately before launch.
        require_doctor_ok(run_plan_doctor(plan))
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)
        # Injected-runner boundary: the caller owns the test seam, so the
        # executor supplies the manifest-pinned harness label for it; the real
        # path recaptures the installed distribution identity inside the
        # adapter immediately before launch.
        harness_version = bfcl_pinned_harness_version() if bfcl_process_runner is not None else None

        passed = 0
        spent_cost_usd = 0.0
        spent_wall_sec = 0.0
        run_started = time.monotonic()
        for idx, inst in enumerate(plan.instances):
            instance_id = inst.instance_id
            effective_spent_wall_sec = (
                0.0 if idx == 0 else max(spent_wall_sec, time.monotonic() - run_started)
            )
            if _budget_exhausted(
                plan,
                spent_cost_usd=spent_cost_usd,
                spent_wall_sec=effective_spent_wall_sec,
            ):
                record = _record_budget_skip(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    spent_cost_usd=spent_cost_usd,
                    spent_wall_sec=effective_spent_wall_sec,
                )
                sink.append_jsonl(output_path, record)
                continue
            instance_artifacts = run_artifacts / instance_id
            instance_timeout = _instance_timeout_allowance(
                plan,
                effective_spent_wall_sec=effective_spent_wall_sec,
            )
            try:
                outcome = run_bfcl_instance(
                    plan=plan,
                    instance_id=instance_id,
                    artifacts_dir=run_artifacts,
                    repo_root=root,
                    process_runner=bfcl_process_runner,
                    timeout_sec=instance_timeout,
                    harness_version=harness_version,
                    benchmark_identity=bfcl_benchmark_identity,
                    derived_source=bfcl_derived_source,
                )
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=outcome.primary_pass,
                )
                record = _evidence_from_bfcl_outcome(
                    plan=plan,
                    run_id=rid,
                    outcome=outcome,
                    execution_profile=execution_profile,
                    cleanup_result=cleanup_result,
                )
            except AdapterFailureError as e:
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=False,
                )
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    error=e,
                    artifacts_dir=instance_artifacts,
                    cleanup_result=cleanup_result,
                )
            spent_cost_usd += record.cost_usd
            spent_wall_sec += record.latency_sec
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)

        total = len(plan.instances)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


def _execute_swebench(
    *,
    plan: RunPlan,
    output_path: Path,
    artifacts_dir: Path | None,
    swebench_process_runner: SwebenchProcessRunner | None,
    run_id: str | None,
) -> ControlPlaneRunSummary:
    if swebench_process_runner is None:
        raise BenchEvalError(
            "swebench default process runner is disabled until the diagnostic "
            "can be charged with a materialized dataset; inject a process_runner",
        )
    use_default_runner = swebench_process_runner is default_swebench_process_runner
    # The confirmed binding, the Codex-only solver pin, the route credential,
    # and the public endpoint are resolved before any output is reserved. The
    # real runner gets the whole plan doctor (host prerequisites plus the same
    # launch identity, reported together); an injected runner keeps the direct
    # identity check without needing the credential.
    if use_default_runner:
        require_doctor_ok(run_plan_doctor(plan))
        launch = resolve_openai_compatible_launch(plan.provider_id)
        require_snapshot_endpoint(plan.model_binding_snapshot, base_url=launch.base_url)

        def swebench_process_runner(
            command: Sequence[str],
            *,
            cwd: Path | None,
            timeout_sec: int | float,
        ) -> SwebenchCliResult:
            return default_swebench_process_runner(
                command,
                cwd=cwd,
                timeout_sec=timeout_sec,
                env=launch.environment,
            )
    else:
        preflight_swebench_launch(plan, real_runner=False)

    root = _repo_root()
    rid = run_id or new_run_id()
    run_artifacts = _claim_control_plane_outputs(
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        rid=rid,
        root=root,
        plan=plan,
    )
    try:
        sink = _evidence_sink(plan)
        execution_profile = _execution_profile_for_plan(plan)
        passed = 0
        spent_cost_usd = 0.0
        spent_wall_sec = 0.0
        run_started = time.monotonic()
        for idx, inst in enumerate(plan.instances):
            instance_id = inst.instance_id
            effective_spent_wall_sec = (
                0.0 if idx == 0 else max(spent_wall_sec, time.monotonic() - run_started)
            )
            if _budget_exhausted(
                plan,
                spent_cost_usd=spent_cost_usd,
                spent_wall_sec=effective_spent_wall_sec,
            ):
                record = _record_budget_skip(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    spent_cost_usd=spent_cost_usd,
                    spent_wall_sec=effective_spent_wall_sec,
                )
                sink.append_jsonl(output_path, record)
                continue
            instance_artifacts = run_artifacts / instance_id
            instance_timeout = _instance_timeout_allowance(
                plan,
                effective_spent_wall_sec=effective_spent_wall_sec,
            )
            try:
                outcome = run_swebench_instance(
                    plan=plan,
                    instance_id=instance_id,
                    artifacts_dir=run_artifacts,
                    repo_root=root,
                    process_runner=swebench_process_runner,
                    timeout_sec=instance_timeout,
                    run_id=rid,
                    materialize_inputs=use_default_runner,
                )
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=outcome.primary_pass,
                )
                record = _evidence_from_swebench_outcome(
                    plan=plan,
                    run_id=rid,
                    outcome=outcome,
                    execution_profile=execution_profile,
                    cleanup_result=cleanup_result,
                )
            except AdapterFailureError as e:
                cleanup_result = _apply_cleanup(
                    plan=plan,
                    instance_artifacts=instance_artifacts,
                    primary_pass=False,
                )
                record = _record_instance_failure(
                    plan=plan,
                    run_id=rid,
                    instance_id=instance_id,
                    execution_profile=execution_profile,
                    error=e,
                    artifacts_dir=instance_artifacts,
                    cleanup_result=cleanup_result,
                )
            spent_cost_usd += record.cost_usd
            spent_wall_sec += record.latency_sec
            if record.primary_pass:
                passed += 1
            sink.append_jsonl(output_path, record)

        total = len(plan.instances)
        return ControlPlaneRunSummary(
            run_id=rid,
            instance_count=total,
            passed_count=passed,
            failed_count=total - passed,
            output_path=output_path.resolve(),
        )
    finally:
        release_evidence_reservation(output_path)


__all__ = [
    "ControlPlaneRunSummary",
    "control_plane_interpretation_label",
    "diagnostic_capable_benchmark",
    "execute_control_plane_run",
]
