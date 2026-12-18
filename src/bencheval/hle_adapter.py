"""Humanity's Last Exam model-only adapter (official CAIS scripts on host)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from bencheval.access_evidence import EffectiveAccessEvidence, model_only_access
from bencheval.benchmark_registry import HfDatasetSnapshotIdentity
from bencheval.domain import FailureLabel, RunPlan
from bencheval.exceptions import AdapterFailureError, BenchEvalError
from bencheval.model_binding import require_snapshot_endpoint
from bencheval.path_safety import validate_control_plane_instance_id
from bencheval.provenance_gates import is_captured_harness_version
from bencheval.provider_registry import (
    OpenAICompatibleLaunch,
    ProviderCatalog,
    resolve_openai_compatible_launch,
)
from bencheval.run_isolation import (
    dir_identity_error,
    open_owned_dir_fd,
    open_untrusted_regular_leaf,
    write_bytes_at_exclusive,
    write_text_at_exclusive,
)

HLE_ADAPTER_ID = "hle"
_HLE_HOME_ENV = "BENCHEVAL_HLE_HOME"
_MIN_HLE_WORKERS = 2
_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._+-]+")
_HLE_CALIBRATION_BIN_SIZE = 100
HLE_CALIBRATION_BIN_SIZE = _HLE_CALIBRATION_BIN_SIZE
HLE_POST_ARTIFACT_CALIBRATION_INTERPRETATION = "known_post_artifact_small_slice_calibration_failure"
_HLE_SMALL_SLICE_CALIBRATION_MARKERS = (
    "run_judge_results.py",
    "in dump_metrics",
    "calib_err(",
    "bins[-1]",
    "IndexError: list index out of range",
)
HLE_SMALL_SLICE_CALIBRATION_MARKERS = _HLE_SMALL_SLICE_CALIBRATION_MARKERS


def _path_is_under(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
    except (OSError, ValueError):
        return False
    return True


@dataclass(frozen=True, slots=True)
class HleCliResult:
    returncode: int
    stdout: str
    stderr: str
    latency_sec: float
    command: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HleOfficialScore:
    accuracy: float
    correct: int
    total: int
    source: str
    decoded: HleDecodedJudgments | None = None


@dataclass(frozen=True, slots=True)
class HleDecodedJudgments:
    """Safe, text-free summary decoded directly from an official HLE judged JSON."""

    accuracy: float
    correct: int
    total: int
    observed_native_ids_count: int
    non_empty_response_count: int
    empty_or_whitespace_response_count: int
    missing_response_count: int
    usable_usage_row_count: int
    prompt_tokens_row_count: int = 0
    completion_tokens_row_count: int = 0
    total_tokens_row_count: int = 0
    total_prompt_tokens: int | None = None
    total_completion_tokens: int | None = None
    total_tokens: int | None = None
    max_completion_tokens_observed: int | None = None
    reasoning_tokens_row_count: int = 0
    total_reasoning_tokens: int | None = None
    completion_tokens_at_limit_count: int | None = None
    completion_tokens_at_limit_denominator: int = 0


@dataclass(frozen=True, slots=True)
class HleInstanceOutcome:
    instance_id: str
    primary_pass: bool
    partial_score: float
    cost_usd: float
    latency_sec: float
    native_score: dict[str, object]
    failure_class: FailureLabel | None
    stdout_path: str | None
    stderr_path: str | None
    verifier_log_path: str | None
    adapter_metadata: dict[str, str]
    counts_toward_pass_at_k: bool
    access_evidence: EffectiveAccessEvidence = field(default_factory=model_only_access)
    token_usage: dict[str, int] | None = None


@dataclass(frozen=True, slots=True)
class HleRunPaths:
    work_dir: Path
    predictions_path: Path
    judged_path: Path
    default_predictions_path: Path


class HleProcessRunner(Protocol):
    def __call__(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None,
        timeout_sec: int,
        env: Mapping[str, str],
    ) -> HleCliResult: ...


def _hle_root() -> Path:
    raw = os.environ.get(_HLE_HOME_ENV)
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.cwd()


_HLE_SCRIPT_NAMES = ("run_model_predictions.py", "run_judge_results.py")
_HLE_DATASET_ENV = "BENCHEVAL_HLE_DATASET"
_DEFAULT_HLE_DATASET = "cais/hle"


def _hle_dataset_name() -> str:
    """Dataset argument passed to the official scripts (default ``cais/hle``).

    Legacy path used only when the catalog entry carries no pinned identity;
    see `_resolve_hle_dataset_name` for the pinned path.
    """
    return os.environ.get(_HLE_DATASET_ENV, "").strip() or _DEFAULT_HLE_DATASET


# --- Pinned dataset identity (catalog ``identity:`` block) ------------------


def _resolve_hle_dataset_name(identity: HfDatasetSnapshotIdentity | None) -> str:
    """Dataset argument passed to the official scripts.

    With a pinned catalog identity the launched dataset IS the pinned repo:
    ``BENCHEVAL_HLE_DATASET`` may only restate it exactly; any other value is
    source drift and fails closed. Without an identity block the legacy env
    mirror override (default ``cais/hle``) is unchanged.
    """
    override = os.environ.get(_HLE_DATASET_ENV, "").strip()
    if identity is None:
        return override or _DEFAULT_HLE_DATASET
    if override and override != identity.repo:
        raise BenchEvalError(
            f"{_HLE_DATASET_ENV}={override!r} diverges from the pinned hle dataset "
            f"{identity.repo!r}; refusing to launch a non-pinned source",
        )
    return identity.repo


def verify_hle_snapshot_files(*, snapshot_dir: Path, files: Mapping[str, str]) -> None:
    """sha256-check every pinned file inside a downloaded HF snapshot.

    Pure verification core: local snapshot path in, digest compare against the
    pin; a missing or drifted file fails closed. A real hub cache stores
    snapshot entries as symlinks into the repo's own ``blobs/`` store, so a
    link is followed only when it resolves strictly inside the same repo cache
    root to a plain file; a link escaping that root (or one that does not end
    in a plain file) fails closed as a foreign target. The digest is always
    computed on the resolved bytes.
    """
    from bencheval.identity_strings import file_sha256

    cache_root = snapshot_dir.parent.parent
    for relpath, pin in sorted(files.items()):
        target = snapshot_dir / relpath
        read_path = target
        if target.is_symlink():
            try:
                resolved = target.resolve(strict=True)
            except OSError as e:
                raise BenchEvalError(
                    f"hle snapshot file symlink does not resolve: {target}",
                ) from e
            if not resolved.is_file() or not _path_is_under(resolved, cache_root):
                raise BenchEvalError(
                    f"hle snapshot symlink escapes the pinned cache root: {target} -> {resolved}",
                )
            read_path = resolved
        elif not target.is_file():
            raise BenchEvalError(f"hle snapshot file missing or not a plain file: {target}")
        actual = f"sha256:{file_sha256(read_path)}"
        if actual != pin:
            raise BenchEvalError(
                f"hle snapshot sha256 drift at {target}: expected {pin}, got {actual}",
            )


def hle_datasets_cache_error(*, datasets_cache: Path, repo: str, revision: str) -> str | None:
    """None iff the datasets cache holds exactly the pinned revision.

    Layout: ``<cache>/<org>___<name>/default/<version-dir>/<revision>/``. Any
    other cached revision means a drifted dataset was once materialized.
    """
    module_dir = datasets_cache / repo.replace("/", "___") / "default"
    if not module_dir.is_dir():
        return f"hle datasets cache is missing the pinned module dir {module_dir}"
    version_dirs = [d for d in module_dir.iterdir() if d.is_dir()]
    if len(version_dirs) != 1:
        return (
            f"hle datasets cache must hold exactly one version dir under {module_dir}, "
            f"found {len(version_dirs)}"
        )
    revisions = sorted(d.name for d in version_dirs[0].iterdir() if d.is_dir())
    if revisions != [revision]:
        return (
            f"hle datasets cache must contain exactly the pinned revision {revision}, "
            f"found {revisions}"
        )
    return None


def _prepare_fresh_hle_datasets_cache(cache: Path) -> None:
    """Create an empty cache root and reject any pre-existing materialization."""
    try:
        if cache.is_symlink():
            raise BenchEvalError(f"hle datasets cache must not be a symlink: {cache}")
        cache.mkdir(parents=True, exist_ok=True)
        if any(cache.iterdir()):
            raise BenchEvalError(
                f"hle datasets cache must be fresh and empty before pre-warm: {cache}",
            )
    except BenchEvalError:
        raise
    except OSError as e:
        raise BenchEvalError(f"cannot prepare hle datasets cache {cache}: {e}") from e


def _read_regular_file_digest_no_follow(path: Path) -> str:
    """Hash a plain leaf without following a symlink substituted at open time."""
    try:
        fd = open_untrusted_regular_leaf(str(path))
    except OSError as e:
        raise BenchEvalError(f"cannot open hle datasets cache file {path}: {e}") from e
    try:
        file_stat = os.fstat(fd)
        if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
            raise BenchEvalError(f"hle datasets cache entry is not a plain file: {path}")
        digest = hashlib.sha256()
        while chunk := os.read(fd, 1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest()
    except OSError as e:
        raise BenchEvalError(f"cannot read hle datasets cache file {path}: {e}") from e
    finally:
        os.close(fd)


def _hle_materialized_cache_manifest(
    *,
    datasets_cache: Path,
    repo: str,
    revision: str,
) -> tuple[tuple[str, str], ...]:
    """Capture the exact file set and bytes consumed from the pinned revision."""
    try:
        cache_error = hle_datasets_cache_error(
            datasets_cache=datasets_cache,
            repo=repo,
            revision=revision,
        )
    except OSError as e:
        raise BenchEvalError(f"cannot inspect hle datasets cache {datasets_cache}: {e}") from e
    if cache_error is not None:
        raise BenchEvalError(cache_error)
    module_dir = datasets_cache / repo.replace("/", "___") / "default"
    try:
        version_dirs = [
            path for path in module_dir.iterdir() if not path.is_symlink() and path.is_dir()
        ]
        if len(version_dirs) != 1:
            raise BenchEvalError(
                f"hle datasets cache version directory changed before capture: {module_dir}",
            )
        revision_dir = version_dirs[0] / revision
        if revision_dir.is_symlink() or not revision_dir.is_dir():
            raise BenchEvalError(
                f"hle datasets cache pinned revision changed before capture: {revision_dir}",
            )
        entries = sorted(revision_dir.rglob("*"), key=lambda path: path.as_posix())
    except BenchEvalError:
        raise
    except OSError as e:
        raise BenchEvalError(f"cannot enumerate hle datasets cache {module_dir}: {e}") from e
    manifest: list[tuple[str, str]] = []
    for entry in entries:
        relative = entry.relative_to(revision_dir).as_posix()
        try:
            if entry.is_symlink():
                raise BenchEvalError(
                    f"hle datasets cache entry must not be a symlink: {entry}",
                )
            if entry.is_dir():
                continue
            if not entry.is_file():
                raise BenchEvalError(f"hle datasets cache entry is not plain: {entry}")
        except OSError as e:
            raise BenchEvalError(f"cannot inspect hle datasets cache entry {entry}: {e}") from e
        manifest.append((relative, _read_regular_file_digest_no_follow(entry)))
    if not manifest:
        raise BenchEvalError(
            f"hle datasets cache pinned revision has no materialized files: {revision_dir}",
        )
    return tuple(manifest)


def _hle_materialized_cache_manifest_error(
    *,
    datasets_cache: Path,
    repo: str,
    revision: str,
    expected: tuple[tuple[str, str], ...],
) -> str | None:
    try:
        actual = _hle_materialized_cache_manifest(
            datasets_cache=datasets_cache,
            repo=repo,
            revision=revision,
        )
    except BenchEvalError as e:
        return str(e)
    if actual != expected:
        return "hle materialized datasets cache changed during execution"
    return None


def _hle_datasets_cache_root() -> Path:
    """The datasets cache root the harness subprocess resolves (HF-aware)."""
    from datasets.config import HF_DATASETS_CACHE

    return Path(HF_DATASETS_CACHE)


def _fetch_hle_snapshot_and_prewarm(
    *,
    repo: str,
    revision: str,
    datasets_cache: Path,
) -> Path:
    """Resolve the pinned HF snapshot and pre-warm the run-owned datasets cache.

    Uses a local hub snapshot when the exact revision is already cached; a
    gated download is only the fallback. Honors HF_ENDPOINT/HF_HOME.
    """
    try:
        from datasets import load_dataset
        from huggingface_hub import snapshot_download
    except ImportError as e:
        raise BenchEvalError(
            f"hle identity verification requires huggingface-hub and datasets: {e}",
        ) from e
    try:
        # Prefer an already-cached gated snapshot. The default "model" endpoint
        # 404s dataset repos, so repo_type="dataset" is mandatory either way.
        snapshot = Path(
            snapshot_download(
                repo_id=repo,
                revision=revision,
                repo_type="dataset",
                local_files_only=True,
            ),
        )
    except Exception:
        try:
            snapshot = Path(
                snapshot_download(repo_id=repo, revision=revision, repo_type="dataset"),
            )
        except Exception as e:
            raise BenchEvalError(
                f"cannot download pinned hle snapshot {repo}@{revision}: {e}",
            ) from e
    try:
        _load_hle_dataset(load_dataset, repo=repo, revision=revision, cache_dir=datasets_cache)
    except Exception as e:
        raise BenchEvalError(
            f"cannot pre-warm pinned hle dataset {repo}@{revision}: {e}",
        ) from e
    return snapshot


def _load_hle_dataset(
    load_dataset: Callable[..., object],
    *,
    repo: str,
    revision: str,
    cache_dir: Path,
) -> None:
    try:
        _call_hle_load_dataset(
            load_dataset,
            repo=repo,
            revision=revision,
            cache_dir=cache_dir,
            mode="hub_offline_build",
        )
    except Exception:
        try:
            _call_hle_load_dataset(
                load_dataset,
                repo=repo,
                revision=revision,
                cache_dir=cache_dir,
                mode="offline",
            )
        except Exception:
            _call_hle_load_dataset(
                load_dataset,
                repo=repo,
                revision=revision,
                cache_dir=cache_dir,
                mode="online",
            )


def _call_hle_load_dataset(
    load_dataset: Callable[..., object],
    *,
    repo: str,
    revision: str,
    cache_dir: Path,
    mode: str,
) -> None:
    keys = ("HF_HUB_OFFLINE", "HF_DATASETS_OFFLINE")
    previous = {key: os.environ.get(key) for key in keys}
    try:
        if mode == "hub_offline_build":
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ.pop("HF_DATASETS_OFFLINE", None)
        elif mode == "offline":
            for key in keys:
                os.environ[key] = "1"
        load_dataset(repo, revision=revision, cache_dir=str(cache_dir))
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def capture_hle_benchmark_identity(
    identity: HfDatasetSnapshotIdentity,
    *,
    fetcher: Callable[..., Path] | None = None,
    datasets_cache: Path | None = None,
) -> str:
    """Verify the pinned snapshot bytes and cache singleness, then return the
    capturable identity string. Fails closed on any drift.

    ``fetcher`` is the network seam (snapshot download + pre-warm); the digest
    and cache checks always run against real local state.
    """
    from bencheval.identity_strings import hle_benchmark_identity

    cache = datasets_cache if datasets_cache is not None else _hle_datasets_cache_root()
    _prepare_fresh_hle_datasets_cache(cache)

    snapshot = (fetcher or _fetch_hle_snapshot_and_prewarm)(
        repo=identity.repo,
        revision=identity.revision,
        datasets_cache=cache,
    )
    verify_hle_snapshot_files(snapshot_dir=Path(snapshot), files=identity.files)
    cache_error = hle_datasets_cache_error(
        datasets_cache=cache,
        repo=identity.repo,
        revision=identity.revision,
    )
    if cache_error is not None:
        raise BenchEvalError(cache_error)
    return hle_benchmark_identity(identity)


def _hle_prelaunch_benchmark_identity(
    *,
    plan: RunPlan,
    process_runner: HleProcessRunner | None,
    benchmark_identity: str | None,
    datasets_cache: Path,
) -> tuple[str | None, HfDatasetSnapshotIdentity | None]:
    """Fail closed before launch when the catalog pins a benchmark identity.

    Returns ``(captured_version_or_None, identity_in_force_or_None)``. The
    real/default runner always verifies local bytes against the pin; a
    supplied identity belongs to an injected runner's controlled test boundary
    and must equal the config-derived expectation. Even at the test boundary
    the pinned identity decides the launched ``--dataset``.
    """
    from bencheval.identity_strings import catalog_benchmark_identity, hle_benchmark_identity

    identity = catalog_benchmark_identity(plan.benchmark_id)
    if identity is None:
        return None, None
    if not isinstance(identity, HfDatasetSnapshotIdentity):
        raise AdapterFailureError(
            f"hle benchmark identity kind drift: {identity.kind!r}",
            failure_label="runtime_config_drift",
        )
    expected = hle_benchmark_identity(identity)
    if process_runner is not None:
        if benchmark_identity is None:
            return None, identity
        if benchmark_identity != expected:
            raise AdapterFailureError(
                f"hle benchmark identity drift: expected {expected!r}, "
                f"supplied {benchmark_identity!r}",
                failure_label="runtime_config_drift",
            )
        return benchmark_identity, identity
    try:
        return capture_hle_benchmark_identity(identity, datasets_cache=datasets_cache), identity
    except BenchEvalError as e:
        raise AdapterFailureError(str(e), failure_label="runtime_config_drift") from e


def _hle_scripts(root: Path) -> tuple[Path, Path] | None:
    """The official script pair, or None when absent or unsafe to execute.

    Symlinked scripts — or scripts resolving outside the checkout — are
    rejected: their content would not be identified by the checkout revision,
    and the run path must never resolve a foreign executable target.
    """
    eval_dir = _hle_eval_dir(root)
    scripts: list[Path] = []
    for name in _HLE_SCRIPT_NAMES:
        script = eval_dir / name
        if script.is_symlink() or not script.is_file():
            return None
        if not _path_is_under(script, root):
            return None
        scripts.append(script)
    return (scripts[0], scripts[1])


def _hle_scripts_digest(scripts: tuple[Path, Path]) -> str:
    digest = hashlib.sha256()
    for script in scripts:
        digest.update(script.name.encode())
        digest.update(b"\0")
        digest.update(script.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:16]


def _hle_worktree_dirty(root: Path) -> bool:
    """True when the checkout differs from HEAD (or state cannot be determined)."""
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return True
    if proc.returncode != 0:
        return True
    return bool(proc.stdout.strip())


@dataclass(frozen=True, slots=True)
class HleHarnessPin:
    """Immutable expected identity of the official CAIS HLE harness.

    ``commit`` is the verified upstream git revision; ``script_sha256`` maps
    each executed script name to its expected content digest at that commit.
    Provenance is captured only when the checkout matches BOTH exactly — a
    self-asserted git remote URL is metadata, not source identity.
    """

    commit: str
    script_sha256: dict[str, str]


# Verified against the official CAIS HLE upstream
# (https://github.com/centerforaisafety/hle) on 2026-08-10 via
# `git ls-remote` plus a shallow clone: HEAD matched the commit below and the
# two executed scripts hashed to the digests below. Re-pin procedure: clone
# upstream, confirm the intended revision, sha256 both scripts, update this
# constant and the verification date.
_DEFAULT_HLE_PIN = HleHarnessPin(
    commit="73ae974b1844c3ffa64c3f4343d9f1f259575700",
    script_sha256={
        "run_model_predictions.py": (
            "d2062d8afcfb8968f350bbae953e897d4303a6f72a4ae7d97b7db0137a333b17"
        ),
        "run_judge_results.py": (
            "a796e74d6e58beab3bd88f46182f599443a102308b2d1c7e0b4b22f578468446"
        ),
    },
)


def _hle_harness_version(root: Path, *, pin: HleHarnessPin | None = None) -> str | None:
    """Source-owned identity of the CAIS HLE checkout, or None when unavailable.

    The provenance gate requires a captured, non-fallback harness version. The
    identity binds the pinned upstream revision to the actual executed
    content: the two official scripts must be plain in-checkout files whose
    bytes sha256-match the pin, and HEAD must equal the pinned commit (an
    arbitrary git repository with same-named scripts — or a self-asserted
    remote URL — is not the CAIS harness). A dirty worktree stamps a
    ``-dirty`` suffix that the provenance gate rejects as mutable. Never
    fabricate a placeholder label — an unpinned or drifted checkout simply
    fails Tier-1 qualification.
    """
    expected = pin if pin is not None else _DEFAULT_HLE_PIN
    scripts = _hle_scripts(root)
    if scripts is None:
        # Without the official in-checkout scripts this is not an HLE checkout;
        # attributing a revision (e.g. the cwd repo's, when BENCHEVAL_HLE_HOME
        # is unset) would fabricate provenance.
        return None
    for script in scripts:
        expected_digest = expected.script_sha256.get(script.name)
        if expected_digest is None:
            return None
        if hashlib.sha256(script.read_bytes()).hexdigest() != expected_digest:
            return None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD", "--show-toplevel"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    lines = proc.stdout.splitlines()
    if len(lines) != 2:
        return None
    sha, toplevel = lines[0].strip(), lines[1].strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return None
    # Attribute only when the checkout root is the repository root: git walks up,
    # so a nested directory would otherwise borrow an unrelated repo's revision.
    try:
        if Path(toplevel).resolve() != root.resolve():
            return None
    except OSError:
        return None
    if sha != expected.commit:
        return None
    version = f"hle@{sha}+scripts-{_hle_scripts_digest(scripts)}"
    if _hle_worktree_dirty(root):
        version += "-dirty"
    return version


def hle_harness_version(root: Path | None = None) -> str | None:
    """Capture the pinned official HLE checkout identity for local preflight."""
    return _hle_harness_version(root or _hle_root())


def _hle_eval_dir(root: Path) -> Path:
    return root / "hle_eval"


def _safe_token(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", value.strip())
    return cleaned.strip("._") or "unknown"


def _model_basename(model_id: str) -> str:
    return _safe_token(Path(model_id).name.replace(os.sep, "_"))


def _cais_model_basename(model_id: str) -> str:
    """Match upstream CAIS ``os.path.basename(args.model)`` within one filename."""
    name = os.path.basename(model_id.strip())
    if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
        return _model_basename(model_id)
    return name


def hle_work_dir(artifacts_dir: Path) -> Path:
    return artifacts_dir.resolve() / "hle-work"


def hle_output_stem(*, run_id: str, provider_id: str, model_id: str) -> str:
    """Stable stem including run_id and full provider/model identity."""
    return f"{_safe_token(run_id)}__{_safe_token(provider_id)}__{_safe_token(model_id)}"


def hle_run_paths(
    *,
    artifacts_dir: Path,
    run_id: str,
    provider_id: str,
    model_id: str,
    api_model: str | None = None,
) -> HleRunPaths:
    work_dir = hle_work_dir(artifacts_dir)
    stem = hle_output_stem(run_id=run_id, provider_id=provider_id, model_id=model_id)
    predictions = work_dir / f"hle_{stem}.json"
    effective_api = api_model if api_model is not None else model_id
    return HleRunPaths(
        work_dir=work_dir,
        predictions_path=predictions,
        # CAIS uses f"judged_{basename(predictions)}.json". The predictions
        # basename already ends in .json, yielding the official .json.json name.
        judged_path=work_dir / f"judged_{predictions.name}.json",
        default_predictions_path=work_dir / f"hle_{_cais_model_basename(effective_api)}.json",
    )


def remaining_timeout_sec(
    deadline_monotonic: float,
    *,
    now_monotonic: float | None = None,
) -> int:
    """Seconds remaining until a cumulative wall-clock deadline (0 if exhausted)."""
    now = time.monotonic() if now_monotonic is None else now_monotonic
    left = deadline_monotonic - now
    if left <= 0:
        return 0
    return max(1, math.ceil(left))


def _materialize_hle_script_copies(
    scripts: tuple[Path, Path],
    copy_dir: Path,
) -> tuple[tuple[Path, Path], dict[str, str]]:
    """Copy the validated scripts into a BenchEval-owned run directory.

    Returns the copies and their expected sha256 digests. The harness
    executes the copies — never the mutable checkout pathnames — and a
    post-run digest check proves the executed bytes never changed mid-run.
    Writes are anchored to the copy dir's file descriptor with exclusive
    no-follow creates: a pre-planted symlink or hard link at a copy path is
    unlinked (never opened, truncated, or followed) and recreated as a fresh
    regular file.
    """
    copy_fd = open_owned_dir_fd(copy_dir, role="hle script copy directory")
    try:
        copies: list[Path] = []
        expected: dict[str, str] = {}
        for script in scripts:
            data = script.read_bytes()
            target = copy_dir / script.name
            write_bytes_at_exclusive(copy_fd, script.name, data)
            copies.append(target)
            expected[script.name] = hashlib.sha256(data).hexdigest()
    finally:
        os.close(copy_fd)
    return (copies[0], copies[1]), expected


def _hle_script_copies_digest_error(
    copies: tuple[Path, Path],
    expected: Mapping[str, str],
) -> str | None:
    """None while every executed copy still holds the launch-time bytes."""
    for copy in copies:
        try:
            digest = hashlib.sha256(copy.read_bytes()).hexdigest()
        except OSError:
            return f"hle script copy vanished during execution: {copy}"
        if digest != expected[copy.name]:
            return f"hle script copy changed during execution: {copy}"
    return None


def build_hle_run_commands(
    *,
    plan: RunPlan,
    max_samples: int,
    artifacts_dir: Path,
    run_id: str,
) -> tuple[tuple[str, ...], ...]:
    if plan.runtime_id is not None:
        raise BenchEvalError(
            f"hle adapter expects model-only (runtime_id=None), got {plan.runtime_id!r}",
        )
    if plan.agent_id is not None:
        raise BenchEvalError(
            f"hle adapter expects model-only (agent_id=None), got {plan.agent_id!r}",
        )
    if plan.judge_model_id is None:
        raise BenchEvalError("hle adapter requires a planned judge_model_id")
    root = _hle_root()
    scripts = _hle_scripts(root)
    if scripts is None:
        raise BenchEvalError(
            f"CAIS HLE scripts not found as plain in-checkout files under {_hle_eval_dir(root)} "
            f"(symlinked or out-of-checkout scripts are refused); "
            f"clone https://github.com/centerforaisafety/hle and set {_HLE_HOME_ENV}",
        )
    candidate_api, _ = hle_effective_model_ids(plan)
    paths = hle_run_paths(
        artifacts_dir=artifacts_dir,
        run_id=run_id,
        provider_id=plan.provider_id,
        model_id=plan.model_id,
        api_model=candidate_api,
    )
    from bencheval.identity_strings import catalog_benchmark_identity

    return _build_hle_commands(
        plan=plan,
        scripts=scripts,
        paths=paths,
        max_samples=max_samples,
        dataset_name=_resolve_hle_dataset_name(
            catalog_benchmark_identity(plan.benchmark_id),
        ),
    )


def _require_hle_max_completion_tokens(plan: RunPlan) -> int:
    cap = plan.max_completion_tokens
    if cap is None or isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
        raise BenchEvalError(
            "hle adapter requires a positive confirmed plan.max_completion_tokens; "
            "re-plan with an HLE slice declaring budget.max_completion_tokens",
        )
    return cap


def _extract_max_completion_tokens_arg(command: Sequence[str]) -> int | None:
    tokens = list(command)
    for idx, tok in enumerate(tokens[:-1]):
        if tok == "--max_completion_tokens":
            raw = tokens[idx + 1]
            try:
                val = int(raw)
            except ValueError:
                return None
            return val if val > 0 else None
    return None


def _build_hle_commands(
    *,
    plan: RunPlan,
    scripts: tuple[Path, Path],
    paths: HleRunPaths,
    max_samples: int,
    dataset_name: str,
) -> tuple[tuple[str, ...], ...]:
    pred_script, judge_script = scripts
    n = max(max_samples, 1)
    workers = str(_MIN_HLE_WORKERS)
    max_completion_tokens = _require_hle_max_completion_tokens(plan)
    candidate_api, judge_api = hle_effective_model_ids(plan)
    pred_cmd = (
        "python",
        str(pred_script.resolve()),
        "--dataset",
        dataset_name,
        "--model",
        candidate_api,
        "--max_completion_tokens",
        str(max_completion_tokens),
        "--num_workers",
        workers,
        "--max_samples",
        str(n),
    )
    judge_cmd = (
        "python",
        str(judge_script.resolve()),
        "--dataset",
        dataset_name,
        "--predictions",
        str(paths.predictions_path),
        "--num_workers",
        workers,
        "--judge",
        judge_api,
    )
    return (pred_cmd, judge_cmd)


def hle_effective_model_ids(plan: RunPlan) -> tuple[str, str]:
    """(candidate, judge) API model names the official scripts are launched with.

    A confirmed binding snapshot supplies the exact vendor API name; legacy
    plans without one keep sending the logical ids verbatim.
    """
    if plan.judge_model_id is None:
        raise BenchEvalError("hle adapter requires a planned judge_model_id")
    candidate = (
        plan.model_binding_snapshot.api_model
        if plan.model_binding_snapshot is not None
        else plan.model_id
    )
    judge = (
        plan.judge_binding_snapshot.api_model
        if plan.judge_binding_snapshot is not None
        else plan.judge_model_id
    )
    return candidate, judge


def _clear_path(path: Path) -> None:
    if path.is_file():
        path.unlink()
    elif path.exists():
        raise BenchEvalError(f"refusing to reuse non-file HLE artifact path: {path}")


def prepare_hle_work_dir(paths: HleRunPaths) -> None:
    """Create run-local work dir and clear prior outputs for this run identity."""
    try:
        paths.work_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BenchEvalError(
            f"cannot prepare hle work directory {paths.work_dir}: {e}",
        ) from e
    for path in (
        paths.predictions_path,
        paths.judged_path,
        paths.default_predictions_path,
        paths.work_dir / f"judged_{paths.default_predictions_path.name}.json",
    ):
        _clear_path(path)


def materialize_hle_predictions(paths: HleRunPaths) -> Path:
    """Map official basename output onto the run-isolated predictions path."""
    if paths.predictions_path.is_file():
        return paths.predictions_path
    if paths.default_predictions_path.is_file():
        paths.default_predictions_path.replace(paths.predictions_path)
        return paths.predictions_path
    raise AdapterFailureError(
        "hle predict finished without predictions file "
        f"(expected {paths.default_predictions_path.name} or {paths.predictions_path.name})",
        failure_label="runtime_output_unparseable",
        latency_sec=0.0,
        adapter_metadata={"hle_predictions": str(paths.predictions_path)},
    )


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise BenchEvalError(f"ambiguous duplicate JSON key in HLE judged artifact: {key!r}")
        result[key] = value
    return result


def _as_non_negative_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def decode_hle_judged_bytes(
    raw: bytes,
    *,
    max_samples: int,
    requested_max_completion_tokens: int | None = None,
) -> HleDecodedJudgments:
    """Strictly decode an official HLE judged JSON artifact into safe counts.

    Shared between live scoring (`parse_hle_official_score`) and offline proof
    replay (`explain_private_proof`). Never emits raw prompts, model responses,
    or judge rationales. Rejects duplicate JSON keys, malformed entries, invalid
    verdict literals, and sample count disagreements with ``max_samples``.
    """
    if isinstance(max_samples, bool) or not isinstance(max_samples, int) or max_samples <= 0:
        raise BenchEvalError(f"HLE max_samples must be a positive integer, got {max_samples!r}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BenchEvalError(f"HLE judged artifact is not valid UTF-8: {exc}") from exc
    try:
        parsed = json.loads(text, object_pairs_hook=_reject_duplicate_json_keys)
    except json.JSONDecodeError as exc:
        raise BenchEvalError(f"HLE judged artifact is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict) or not parsed:
        raise BenchEvalError("HLE judged artifact must be a non-empty JSON object")

    correct = 0
    total = 0
    non_empty_responses = 0
    empty_or_whitespace_responses = 0
    missing_responses = 0
    usable_usage_rows = 0
    prompt_tokens_sum = 0
    prompt_tokens_seen = 0
    completion_tokens_sum = 0
    completion_tokens_seen = 0
    total_tokens_sum = 0
    total_tokens_seen = 0
    max_completion_observed: int | None = None
    reasoning_tokens_sum = 0
    reasoning_tokens_seen = 0
    at_limit_count = 0
    at_limit_denom = 0
    valid_cap = (
        requested_max_completion_tokens
        if (
            requested_max_completion_tokens is not None
            and not isinstance(requested_max_completion_tokens, bool)
            and isinstance(requested_max_completion_tokens, int)
            and requested_max_completion_tokens > 0
        )
        else None
    )

    for item_id, row in parsed.items():
        if not isinstance(item_id, str) or not item_id.strip():
            raise BenchEvalError("HLE judged artifact contains an empty or non-string item key")
        if not isinstance(row, dict):
            raise BenchEvalError(
                f"HLE judged artifact entry for item {item_id!r} must be a JSON object",
            )
        judge = row.get("judge_response")
        if not isinstance(judge, dict):
            raise BenchEvalError(
                f"HLE judged artifact entry for item {item_id!r} is missing judge_response",
            )
        answer = judge.get("correct")
        if not isinstance(answer, str) or answer not in ("yes", "no"):
            raise BenchEvalError(
                f"HLE judged artifact entry for item {item_id!r} has invalid judge verdict "
                f"(expected 'yes' or 'no')",
            )
        total += 1
        if answer == "yes":
            correct += 1

        if "response" not in row or row["response"] is None:
            missing_responses += 1
        elif isinstance(row["response"], str):
            if row["response"].strip() == "":
                empty_or_whitespace_responses += 1
            else:
                non_empty_responses += 1
        else:
            raise BenchEvalError(
                f"HLE judged artifact entry for item {item_id!r} has non-string response",
            )

        usage = row.get("usage")
        if isinstance(usage, dict):
            p_tok = _as_non_negative_int(usage.get("prompt_tokens"))
            c_tok = _as_non_negative_int(usage.get("completion_tokens"))
            t_tok = _as_non_negative_int(usage.get("total_tokens"))
            details = usage.get("completion_tokens_details")
            raw_reasoning = (
                details.get("reasoning_tokens")
                if isinstance(details, dict) and "reasoning_tokens" in details
                else usage.get("reasoning_tokens")
            )
            r_tok = _as_non_negative_int(raw_reasoning)
            if p_tok is not None or c_tok is not None or t_tok is not None or r_tok is not None:
                usable_usage_rows += 1
                if p_tok is not None:
                    prompt_tokens_sum += p_tok
                    prompt_tokens_seen += 1
                if c_tok is not None:
                    completion_tokens_sum += c_tok
                    completion_tokens_seen += 1
                    if max_completion_observed is None or c_tok > max_completion_observed:
                        max_completion_observed = c_tok
                    if valid_cap is not None:
                        at_limit_denom += 1
                        if c_tok >= valid_cap:
                            at_limit_count += 1
                if t_tok is not None:
                    total_tokens_sum += t_tok
                    total_tokens_seen += 1
                if r_tok is not None:
                    reasoning_tokens_sum += r_tok
                    reasoning_tokens_seen += 1

    if total != max_samples:
        raise BenchEvalError(
            f"HLE judged artifact item count {total} disagrees with planned sample slots "
            f"{max_samples}",
        )
    return HleDecodedJudgments(
        accuracy=correct / total,
        correct=correct,
        total=total,
        observed_native_ids_count=total,
        non_empty_response_count=non_empty_responses,
        empty_or_whitespace_response_count=empty_or_whitespace_responses,
        missing_response_count=missing_responses,
        usable_usage_row_count=usable_usage_rows,
        prompt_tokens_row_count=prompt_tokens_seen,
        completion_tokens_row_count=completion_tokens_seen,
        total_tokens_row_count=total_tokens_seen,
        total_prompt_tokens=prompt_tokens_sum if prompt_tokens_seen > 0 else None,
        total_completion_tokens=completion_tokens_sum if completion_tokens_seen > 0 else None,
        total_tokens=total_tokens_sum if total_tokens_seen > 0 else None,
        max_completion_tokens_observed=max_completion_observed,
        reasoning_tokens_row_count=reasoning_tokens_seen,
        total_reasoning_tokens=reasoning_tokens_sum if reasoning_tokens_seen > 0 else None,
        completion_tokens_at_limit_count=at_limit_count if at_limit_denom > 0 else None,
        completion_tokens_at_limit_denominator=at_limit_denom,
    )


def validate_hle_calibration_exception_replay(
    *,
    max_samples: int,
    judged_total: int,
    harness_version: str | None,
    judge_command: str | None,
    metadata_interpretation: str | None,
    native_interpretation: str | None,
    stderr_text: str | None,
) -> list[str]:
    """Validate whether a nonzero HLE judge exit satisfies the pinned calibration exception.

    Returns a list of deterministic failure reasons (empty when valid).
    """
    errors: list[str] = []
    if metadata_interpretation != HLE_POST_ARTIFACT_CALIBRATION_INTERPRETATION:
        errors.append("adapter_metadata judge_exit_interpretation does not match exception")
    if native_interpretation != HLE_POST_ARTIFACT_CALIBRATION_INTERPRETATION:
        errors.append("native_score judge_exit_interpretation does not match exception")
    if max_samples <= 0 or max_samples >= _HLE_CALIBRATION_BIN_SIZE:
        errors.append(
            f"calibration exception applies only to small slices (< {_HLE_CALIBRATION_BIN_SIZE}), "
            f"got {max_samples}",
        )
    if judged_total != max_samples:
        errors.append(
            f"judged item count {judged_total} disagrees with planned slots {max_samples}",
        )
    if not is_captured_harness_version(harness_version):
        errors.append("captured HLE harness_version is required for calibration exception")
    tokens = judge_command.split() if isinstance(judge_command, str) else []
    if len(tokens) < 2 or Path(tokens[1]).name != "run_judge_results.py":
        errors.append("captured hle_command does not name run_judge_results.py")
    if stderr_text is None:
        errors.append("inventoried stderr.log is required to verify calibration exception markers")
    else:
        missing_markers = [
            marker for marker in _HLE_SMALL_SLICE_CALIBRATION_MARKERS if marker not in stderr_text
        ]
        if missing_markers:
            errors.append(
                "inventoried stderr.log is missing required calibration traceback markers: "
                + ", ".join(missing_markers),
            )
    return errors


def parse_hle_official_score(
    *,
    eval_dir: Path,
    model_id: str,
    judge_stdout: str,
    max_samples: int,
    work_dir: Path | None = None,
    judged_path: Path | None = None,
    judged_dir_fd: int | None = None,
    requested_max_completion_tokens: int | None = None,
) -> HleOfficialScore | None:
    """Parse the current run's official judged artifact into accuracy.

    Authority is the judged JSON only (exact ``correct == "yes"``). Stdout
    metrics and BenchEval-authored summaries are never scoring authority.
    When ``work_dir`` is set, the judged file must resolve inside that tree.
    When ``judged_dir_fd`` is set, the judged file is read dirfd-relative and
    no-follow from that pinned inode: a rename-and-recreate swap of the work
    dir after the pin cannot substitute forged rows (the honest boundary is a
    same-uid mutator racing after the pin; writes before it are out of scope).
    """
    _ = judge_stdout  # retained for call-site symmetry; never scoring authority
    candidates: list[Path] = []
    if judged_path is not None:
        candidates.append(judged_path)
    elif eval_dir.is_dir():
        candidates.append(eval_dir / f"judged_hle_{_cais_model_basename(model_id)}.json.json")
        candidates.append(eval_dir / f"judged_hle_{_model_basename(model_id)}.json.json")

    seen: set[Path] = set()
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if work_dir is not None and not _path_is_under(resolved, work_dir):
            continue
        if judged_dir_fd is None and not path.is_file():
            continue
        try:
            if judged_dir_fd is not None and path == judged_path:
                judged_fd = open_untrusted_regular_leaf(path.name, dir_fd=judged_dir_fd)
                with os.fdopen(judged_fd, "rb") as handle:
                    raw = handle.read()
            else:
                raw = path.read_bytes()
        except OSError:
            continue
        try:
            decoded = decode_hle_judged_bytes(
                raw,
                max_samples=max_samples,
                requested_max_completion_tokens=requested_max_completion_tokens,
            )
        except BenchEvalError:
            return None
        return HleOfficialScore(
            accuracy=decoded.accuracy,
            correct=decoded.correct,
            total=decoded.total,
            source=str(resolved),
            decoded=decoded,
        )
    return None


def _is_known_post_artifact_small_slice_calibration_failure(
    *,
    cli: HleCliResult | None,
    max_samples: int,
    official: HleOfficialScore | None,
    harness_version: str | None,
) -> bool:
    """Recognize the pinned judge's metrics-only crash after complete judging.

    The pinned upstream judge writes ``judged_<predictions>.json`` before
    ``dump_metrics``. Its calibration code assumes at least one 100-row bin and
    raises the exact traceback below for smaller smoke slices. Only a captured
    harness, the judge command, a complete authoritative artifact, and all
    source-code-specific traceback markers may downgrade that nonzero exit.
    """
    if (
        cli is None
        or cli.returncode == 0
        or max_samples <= 0
        or max_samples >= _HLE_CALIBRATION_BIN_SIZE
        or official is None
        or official.total != max_samples
        or not is_captured_harness_version(harness_version)
        or len(cli.command) < 2
        or Path(cli.command[1]).name != "run_judge_results.py"
    ):
        return False
    return all(marker in cli.stderr for marker in _HLE_SMALL_SLICE_CALIBRATION_MARKERS)


def _default_process_runner(
    command: Sequence[str],
    *,
    cwd: Path | None,
    timeout_sec: int,
    env: Mapping[str, str],
) -> HleCliResult:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            list(command),
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout_sec,
            env=dict(env),
        )
    except subprocess.TimeoutExpired as e:
        elapsed = time.monotonic() - start
        raise AdapterFailureError(
            f"hle harness timed out after {timeout_sec}s",
            failure_label="runtime_budget_exceeded",
            latency_sec=elapsed,
            adapter_metadata={
                "hle_command": " ".join(command),
                "process_launched": "true",
            },
        ) from e
    except OSError as e:
        elapsed = time.monotonic() - start
        raise AdapterFailureError(
            f"hle harness launch failed: {e}",
            failure_label="runtime_launch_failure",
            latency_sec=elapsed,
            adapter_metadata={
                "hle_command": " ".join(command),
                "process_launched": "false",
            },
        ) from e
    return HleCliResult(
        returncode=proc.returncode,
        stdout=proc.stdout or "",
        stderr=proc.stderr or "",
        latency_sec=time.monotonic() - start,
        command=tuple(command),
    )


def resolve_hle_phase_launches(
    plan: RunPlan,
    *,
    environ: Mapping[str, str] | None = None,
    require_api_key: bool = True,
    providers: ProviderCatalog | None = None,
) -> tuple[OpenAICompatibleLaunch, OpenAICompatibleLaunch]:
    """(prediction, judge) launches: each phase binds its own provider route.

    The judge route comes from the plan's judge binding snapshot; legacy plans
    without one keep the candidate provider for both phases.
    """
    if plan.judge_model_id is None:
        raise BenchEvalError("hle adapter requires a planned judge_model_id")
    prediction = resolve_openai_compatible_launch(
        plan.provider_id, environ=environ, require_api_key=require_api_key, providers=providers
    )
    judge_provider = (
        plan.judge_binding_snapshot.provider_id
        if plan.judge_binding_snapshot is not None
        else plan.provider_id
    )
    judge = (
        prediction
        if judge_provider == plan.provider_id
        else resolve_openai_compatible_launch(
            judge_provider, environ=environ, require_api_key=require_api_key, providers=providers
        )
    )
    require_snapshot_endpoint(plan.model_binding_snapshot, base_url=prediction.base_url)
    require_snapshot_endpoint(plan.judge_binding_snapshot, base_url=judge.base_url)
    return prediction, judge


def run_hle_slice(
    *,
    plan: RunPlan,
    artifacts_dir: Path,
    repo_root: Path,
    process_runner: HleProcessRunner | None = None,
    timeout_sec: int | None = None,
    run_id: str = "hle-run",
    monotonic_clock: Callable[[], float] | None = None,
    harness_pin: HleHarnessPin | None = None,
    benchmark_identity: str | None = None,
) -> list[HleInstanceOutcome]:
    if plan.adapter_id != HLE_ADAPTER_ID:
        raise BenchEvalError(f"hle adapter cannot run adapter_id={plan.adapter_id!r}")
    confirmed_max_completion_tokens = _require_hle_max_completion_tokens(plan)
    for inst in plan.instances:
        validate_control_plane_instance_id(inst.instance_id)
    launch, judge_launch = resolve_hle_phase_launches(plan, require_api_key=process_runner is None)
    # open_owned_dir_fd creates the artifacts directory (converting OSError to
    # BenchEvalError) and pins its inode before launching the harness: every
    # BenchEval-owned write below is anchored to this descriptor, and the
    # post-run identity check proves the path still names the pinned inode.
    artifacts_fd = open_owned_dir_fd(artifacts_dir, role="hle artifacts directory")
    work_fd: int | None = None
    datasets_cache_fd: int | None = None
    datasets_cache_manifest: tuple[tuple[str, str], ...] | None = None
    try:
        candidate_api, _ = hle_effective_model_ids(plan)
        paths = hle_run_paths(
            artifacts_dir=artifacts_dir,
            run_id=run_id,
            provider_id=plan.provider_id,
            model_id=plan.model_id,
            api_model=candidate_api,
        )
        prepare_hle_work_dir(paths)
        work_fd = open_owned_dir_fd(paths.work_dir, role="hle work directory")
        root = _hle_root()
        scripts = _hle_scripts(root)
        if scripts is None:
            raise BenchEvalError(
                f"CAIS HLE scripts not found as plain in-checkout files under "
                f"{_hle_eval_dir(root)} "
                f"(symlinked or out-of-checkout scripts are refused); "
                f"clone https://github.com/centerforaisafety/hle and set {_HLE_HOME_ENV}",
            )
        # Bind execution to the validated bytes: the harness runs BenchEval-owned
        # copies, never the mutable checkout pathnames, and both the copies and
        # the stamped provenance are re-verified after the run.
        copies, expected_copy_digests = _materialize_hle_script_copies(
            scripts,
            artifacts_dir.resolve() / "hle-src",
        )
        datasets_cache = artifacts_dir.resolve() / "hle-datasets-cache"
        if process_runner is None:
            datasets_cache_fd = open_owned_dir_fd(
                datasets_cache,
                role="hle run-owned datasets cache",
            )
        # Identity gate BEFORE any launch: verify the pinned HF snapshot bytes
        # and cache singleness (or validate a test-boundary-supplied identity);
        # the pinned repo then decides the launched --dataset, and drift or a
        # divergent BENCHEVAL_HLE_DATASET override aborts the run here.
        benchmark_version, pinned_identity = _hle_prelaunch_benchmark_identity(
            plan=plan,
            process_runner=process_runner,
            benchmark_identity=benchmark_identity,
            datasets_cache=datasets_cache,
        )
        if datasets_cache_fd is not None:
            cache_identity_error = dir_identity_error(
                datasets_cache_fd,
                datasets_cache,
                role="hle run-owned datasets cache",
            )
            if cache_identity_error is not None:
                raise AdapterFailureError(
                    cache_identity_error,
                    failure_label="runtime_config_drift",
                )
            if pinned_identity is None:
                raise AdapterFailureError(
                    "hle default runner requires a pinned dataset identity",
                    failure_label="runtime_config_drift",
                )
            try:
                datasets_cache_manifest = _hle_materialized_cache_manifest(
                    datasets_cache=datasets_cache,
                    repo=pinned_identity.repo,
                    revision=pinned_identity.revision,
                )
            except BenchEvalError as e:
                raise AdapterFailureError(
                    str(e),
                    failure_label="runtime_config_drift",
                ) from e
        try:
            dataset_name = _resolve_hle_dataset_name(pinned_identity)
        except BenchEvalError as e:
            raise AdapterFailureError(str(e), failure_label="runtime_config_drift") from e
        offline: dict[str, str] = {}
        if pinned_identity is not None and process_runner is None:
            # The pinned snapshot is verified and pre-warmed above; the harness
            # runs strictly offline against it.
            offline = {
                "HF_HUB_OFFLINE": "1",
                "HF_DATASETS_OFFLINE": "1",
                "HF_DATASETS_CACHE": str(datasets_cache),
            }
        # Prediction then judge: each subprocess gets its own provider binding.
        phase_envs = (
            {**launch.environment, **offline},
            {**judge_launch.environment, **offline},
        )
        commands = _build_hle_commands(
            plan=plan,
            scripts=copies,
            paths=paths,
            max_samples=len(plan.instances),
            dataset_name=dataset_name,
        )
        # Aggregate harness: prediction and judging for every sample run in one
        # subprocess chain, so the run-total envelope is the only honest bound;
        # no per-instance limit is enforceable inside the aggregate process.
        wall = timeout_sec if timeout_sec is not None else max(1, plan.max_wall_clock_sec)
        clock = monotonic_clock or time.monotonic
        deadline = clock() + wall
        runner = process_runner or _default_process_runner
        stdout_parts: list[str] = []
        stderr_parts: list[str] = []
        total_latency = 0.0
        last_rc = 0
        last_cmd: tuple[str, ...] = ()
        last_cli: HleCliResult | None = None
        prediction_cmd_launched: tuple[str, ...] | None = None
        judge_cmd_launched: tuple[str, ...] | None = None
        launched_cap: int | None = None
        prediction_launched = False
        prediction_completed = False
        judge_launched = False
        last_phase: str | None = None
        prediction_returncode: int | None = None
        judge_returncode: int | None = None

        def _post_launch_meta(
            cmd: Sequence[str],
            *,
            failed_phase: str | None = None,
        ) -> dict[str, str]:
            out = {
                "hle_command": " ".join(cmd),
                "process_launched": "true" if (prediction_launched or judge_launched) else "false",
                "hle_prediction_launched": "true" if prediction_launched else "false",
                "hle_prediction_completed": "true" if prediction_completed else "false",
                "hle_judge_launched": "true" if judge_launched else "false",
            }
            if prediction_launched and prediction_cmd_launched is not None:
                out["hle_prediction_command"] = " ".join(prediction_cmd_launched)
            if prediction_launched and launched_cap is not None:
                out["hle_requested_max_completion_tokens"] = str(launched_cap)
            if judge_launched and judge_cmd_launched is not None:
                out["hle_judge_command"] = " ".join(judge_cmd_launched)
            if prediction_returncode is not None:
                out["hle_prediction_returncode"] = str(prediction_returncode)
            if judge_returncode is not None:
                out["hle_judge_returncode"] = str(judge_returncode)
            if failed_phase is not None:
                out["hle_failed_phase"] = failed_phase
            return out

        # Capture provenance before executing the harness; the post-run re-check
        # below proves the source identity never drifted while the harness ran.
        harness_version = _hle_harness_version(root, pin=harness_pin)
        eval_dir = _hle_eval_dir(root)
        cwd = paths.work_dir

        for index, command in enumerate(commands):
            phase_name = "predict" if index == 0 else "judge"
            remaining = remaining_timeout_sec(deadline, now_monotonic=clock())
            if remaining <= 0:
                raise AdapterFailureError(
                    f"hle harness timed out after {wall}s",
                    failure_label="runtime_budget_exceeded",
                    latency_sec=total_latency,
                    adapter_metadata=_post_launch_meta(command, failed_phase=phase_name),
                )
            pred_cap_arg: int | None = None
            if index == 0:
                pred_cap_arg = _extract_max_completion_tokens_arg(command)
                if pred_cap_arg != confirmed_max_completion_tokens:
                    raise AdapterFailureError(
                        "hle prediction argv --max_completion_tokens drifted from confirmed plan",
                        failure_label="runtime_config_drift",
                        latency_sec=total_latency,
                        adapter_metadata={"process_launched": "false"},
                    )
            last_phase = phase_name
            try:
                cli = runner(command, cwd=cwd, timeout_sec=remaining, env=phase_envs[index])
            except AdapterFailureError as exc:
                spawn_failed = exc.adapter_metadata.get("process_launched") == "false"
                if not spawn_failed:
                    if index == 0:
                        prediction_launched = True
                        prediction_cmd_launched = tuple(command)
                        launched_cap = pred_cap_arg
                    elif index == 1:
                        judge_launched = True
                        judge_cmd_launched = tuple(command)
                raise AdapterFailureError(
                    str(exc),
                    failure_label=exc.failure_label,
                    latency_sec=total_latency + exc.latency_sec,
                    adapter_metadata={
                        **exc.adapter_metadata,
                        **_post_launch_meta(command, failed_phase=phase_name),
                    },
                ) from exc
            if index == 0:
                prediction_launched = True
                prediction_cmd_launched = tuple(command)
                launched_cap = pred_cap_arg
            elif index == 1:
                judge_launched = True
                judge_cmd_launched = tuple(command)
            work_identity_error = dir_identity_error(
                work_fd,
                paths.work_dir,
                role="hle work directory",
            )
            if work_identity_error is not None:
                raise AdapterFailureError(
                    work_identity_error,
                    failure_label="evidence_corrupt",
                    latency_sec=total_latency + cli.latency_sec,
                    adapter_metadata=_post_launch_meta(cli.command, failed_phase=phase_name),
                )
            if datasets_cache_fd is not None:
                cache_identity_error = dir_identity_error(
                    datasets_cache_fd,
                    datasets_cache,
                    role="hle run-owned datasets cache",
                )
                if cache_identity_error is not None:
                    raise AdapterFailureError(
                        cache_identity_error,
                        failure_label="evidence_corrupt",
                        latency_sec=total_latency + cli.latency_sec,
                        adapter_metadata=_post_launch_meta(cli.command, failed_phase=phase_name),
                    )
                if pinned_identity is None or datasets_cache_manifest is None:
                    raise AdapterFailureError(
                        "hle datasets cache identity was not captured before launch",
                        failure_label="evidence_corrupt",
                        latency_sec=total_latency + cli.latency_sec,
                        adapter_metadata=_post_launch_meta(cli.command, failed_phase=phase_name),
                    )
                cache_content_error = _hle_materialized_cache_manifest_error(
                    datasets_cache=datasets_cache,
                    repo=pinned_identity.repo,
                    revision=pinned_identity.revision,
                    expected=datasets_cache_manifest,
                )
                if cache_content_error is not None:
                    raise AdapterFailureError(
                        cache_content_error,
                        failure_label="evidence_corrupt",
                        latency_sec=total_latency + cli.latency_sec,
                        adapter_metadata=_post_launch_meta(cli.command, failed_phase=phase_name),
                    )
            stdout_parts.append(cli.stdout)
            stderr_parts.append(cli.stderr)
            total_latency += cli.latency_sec
            last_rc = cli.returncode
            last_cmd = cli.command
            last_cli = cli
            if index == 0:
                prediction_returncode = cli.returncode
            elif index == 1:
                judge_returncode = cli.returncode
            if cli.returncode != 0:
                break
            if index == 0:
                try:
                    materialize_hle_predictions(paths)
                except AdapterFailureError as exc:
                    raise AdapterFailureError(
                        str(exc),
                        failure_label=exc.failure_label,
                        latency_sec=total_latency,
                        adapter_metadata={
                            **exc.adapter_metadata,
                            **_post_launch_meta(cli.command, failed_phase="predict"),
                        },
                    ) from exc
                prediction_completed = True

        copy_error = _hle_script_copies_digest_error(copies, expected_copy_digests)
        if copy_error is not None:
            # The executed bytes changed mid-run (same-uid mutator found the
            # copies): the produced outputs cannot be trusted as native evidence.
            raise AdapterFailureError(
                copy_error,
                failure_label="evidence_corrupt",
                latency_sec=total_latency,
                adapter_metadata=_post_launch_meta(last_cmd),
            )
        if _hle_harness_version(root, pin=harness_pin) != harness_version:
            raise AdapterFailureError(
                "hle harness source identity drifted during execution",
                failure_label="evidence_corrupt",
                latency_sec=total_latency,
                adapter_metadata=_post_launch_meta(last_cmd),
            )

        artifacts_identity_error = dir_identity_error(
            artifacts_fd,
            artifacts_dir,
            role="hle artifacts directory",
        )
        if artifacts_identity_error is not None:
            # The harness (cwd inside the artifacts tree) swapped the approved
            # directory mid-run; the dirfd-anchored writes stayed on the pinned
            # inode, so fail closed instead of publishing attacker content.
            raise AdapterFailureError(
                artifacts_identity_error,
                failure_label="evidence_corrupt",
                latency_sec=total_latency,
                adapter_metadata=_post_launch_meta(last_cmd),
            )

        stdout_text = "\n".join(stdout_parts)
        stdout_file = artifacts_dir / "stdout.log"
        stderr_file = artifacts_dir / "stderr.log"
        # Anchored, no-follow, exclusive recreates: a symlink or hard link
        # planted at these paths by the harness is unlinked (never opened,
        # truncated, or followed) and replaced by a fresh regular file.
        write_text_at_exclusive(artifacts_fd, "stdout.log", stdout_text)
        write_text_at_exclusive(artifacts_fd, "stderr.log", "\n".join(stderr_parts))

        parsed_official = parse_hle_official_score(
            eval_dir=eval_dir,
            model_id=plan.model_id,
            judge_stdout=stdout_text,
            max_samples=len(plan.instances),
            work_dir=paths.work_dir,
            judged_path=paths.judged_path,
            judged_dir_fd=work_fd,
            requested_max_completion_tokens=launched_cap,
        )
        accepted_post_artifact_failure = _is_known_post_artifact_small_slice_calibration_failure(
            cli=last_cli,
            max_samples=len(plan.instances),
            official=parsed_official,
            harness_version=harness_version,
        )
        # A judged file from an arbitrary failed subprocess is not authority.
        # Publish it only after a clean judge exit or the exact pinned
        # post-artifact calibration failure recognized above.
        official = parsed_official if last_rc == 0 or accepted_post_artifact_failure else None
        if last_rc != 0 and not accepted_post_artifact_failure:
            primary_pass = False
            partial_score = 0.0
            counts = False
            failure: FailureLabel | None = "harness_failure"
        elif official is None:
            primary_pass = False
            partial_score = 0.0
            counts = False
            failure = "runtime_output_unparseable"
        else:
            partial_score = official.accuracy
            requested = len(plan.instances)
            complete = official.total == requested and official.correct <= official.total
            primary_pass = bool(
                complete and official.accuracy >= 1.0 and official.correct == official.total,
            )
            counts = complete
            if not complete:
                failure = "runtime_output_unparseable"
                primary_pass = False
            else:
                failure = None if primary_pass else "model_wrong_solution"

        summary_payload: dict[str, object] = {
            "returncode": last_rc,
            "max_samples": len(plan.instances),
            "work_dir": str(paths.work_dir),
            "predictions_path": str(paths.predictions_path),
            "judged_path": str(paths.judged_path),
            "judge_model_id": plan.judge_model_id,
            "official_score": (
                None
                if official is None
                else {
                    "accuracy": official.accuracy,
                    "correct": official.correct,
                    "total": official.total,
                    "source": official.source,
                }
            ),
            "primary_pass": primary_pass,
            "partial_score": partial_score,
            "counts_toward_pass_at_k": counts,
            "requested_max_completion_tokens": launched_cap,
            "commands": [" ".join(c) for c in commands],
        }
        if accepted_post_artifact_failure:
            summary_payload["judge_exit_interpretation"] = (
                "known_post_artifact_small_slice_calibration_failure"
            )
        write_text_at_exclusive(
            artifacts_fd,
            "hle_summary.json",
            json.dumps(summary_payload, indent=2) + "\n",
        )
        # Final work-dir identity check immediately before outcome stamping:
        # the judged content is read dirfd-pinned, but `source` /
        # `verifier_log_path` resolve by pathname below — fail closed if the
        # pinned inode was swapped anywhere in the post-parse window.
        work_identity_final = dir_identity_error(
            work_fd,
            paths.work_dir,
            role="hle work directory",
        )
        if work_identity_final is not None:
            raise AdapterFailureError(
                work_identity_final,
                failure_label="evidence_corrupt",
                latency_sec=total_latency,
                adapter_metadata=_post_launch_meta(last_cmd),
            )
        failed_phase_for_meta = (
            last_phase if (last_rc != 0 and not accepted_post_artifact_failure) else None
        )
        meta = {
            "adapter_id": HLE_ADAPTER_ID,
            "harness_kind": "hle-native",
            **_post_launch_meta(last_cmd, failed_phase=failed_phase_for_meta),
            "interpretation": "adapter_smoke",
            "score_source": "official" if official is not None else "missing",
            "evidence_shape": "aggregate_slice",
            "effective_model_id": hle_effective_model_ids(plan)[0],
            "judge_model_id": plan.judge_model_id,
            "effective_judge_model_id": hle_effective_model_ids(plan)[1],
            # Honest dataset identity: the pinned catalog repo when an identity
            # is bound, else the legacy cais/hle default or the
            # BENCHEVAL_HLE_DATASET mirror (never hidden from evidence).
            "hle_dataset": dataset_name,
            "provider_config_hash": launch.config_hash,
            # One aggregate subprocess chain: per-instance wall is not enforceable.
            "per_instance_wall_enforcement": "unavailable_aggregate_harness",
        }
        if harness_version is not None:
            meta["harness_version"] = harness_version
        if benchmark_version is not None:
            meta["benchmark_version"] = benchmark_version
        if accepted_post_artifact_failure:
            meta["judge_exit_interpretation"] = (
                "known_post_artifact_small_slice_calibration_failure"
            )
        native: dict[str, object] = {
            "returncode": last_rc,
            "last_phase": last_phase,
            "prediction_completed": prediction_completed,
            "judge_launched": judge_launched,
            "planned_sample_slots": len(plan.instances),
            "work_dir": str(paths.work_dir),
            "effective_model_id": hle_effective_model_ids(plan)[0],
            "judge_model_id": plan.judge_model_id,
            "effective_judge_model_id": hle_effective_model_ids(plan)[1],
        }
        if prediction_returncode is not None:
            native["prediction_returncode"] = prediction_returncode
        if judge_returncode is not None:
            native["judge_returncode"] = judge_returncode
        if launched_cap is not None:
            native["requested_max_completion_tokens"] = launched_cap
        outcome_token_usage: dict[str, int] | None = None
        if official is not None:
            native.update(
                {
                    "accuracy": official.accuracy,
                    "correct": official.correct,
                    "total": official.total,
                    "score_source": official.source,
                },
            )
            if official.decoded is not None:
                dec = official.decoded
                native["non_empty_response_count"] = dec.non_empty_response_count
                native["empty_or_whitespace_response_count"] = (
                    dec.empty_or_whitespace_response_count
                )
                native["missing_response_count"] = dec.missing_response_count
                native["usable_usage_row_count"] = dec.usable_usage_row_count
                native["prompt_tokens_row_count"] = dec.prompt_tokens_row_count
                native["completion_tokens_row_count"] = dec.completion_tokens_row_count
                native["total_tokens_row_count"] = dec.total_tokens_row_count
                native["reasoning_tokens_row_count"] = dec.reasoning_tokens_row_count
                native["completion_tokens_at_limit_denominator"] = (
                    dec.completion_tokens_at_limit_denominator
                )
                native["token_usage_scope"] = "prediction_only_judge_unmetered"
                meta["hle_response_non_empty_count"] = str(dec.non_empty_response_count)
                meta["hle_response_empty_count"] = str(dec.empty_or_whitespace_response_count)
                meta["hle_response_missing_count"] = str(dec.missing_response_count)
                meta["hle_usage_rows_present"] = str(dec.usable_usage_row_count)
                meta["hle_token_usage_scope"] = "prediction_only_judge_unmetered"
                complete_billing_usage = (
                    dec.total > 0
                    and dec.prompt_tokens_row_count == dec.total
                    and dec.completion_tokens_row_count == dec.total
                    and dec.total_prompt_tokens is not None
                    and dec.total_completion_tokens is not None
                )
                if dec.usable_usage_row_count == 0:
                    meta["hle_token_usage_coverage"] = "none"
                elif complete_billing_usage:
                    meta["hle_token_usage_coverage"] = "complete"
                else:
                    meta["hle_token_usage_coverage"] = "partial"
                if dec.usable_usage_row_count > 0:
                    if dec.total_prompt_tokens is not None:
                        native["total_prompt_tokens"] = dec.total_prompt_tokens
                    if dec.total_completion_tokens is not None:
                        native["total_completion_tokens"] = dec.total_completion_tokens
                        meta["hle_completion_tokens_sum"] = str(dec.total_completion_tokens)
                    if dec.total_tokens is not None:
                        native["total_tokens"] = dec.total_tokens
                    if dec.max_completion_tokens_observed is not None:
                        native["max_completion_tokens_observed"] = (
                            dec.max_completion_tokens_observed
                        )
                    if dec.total_reasoning_tokens is not None:
                        native["total_reasoning_tokens"] = dec.total_reasoning_tokens
                        meta["hle_reasoning_tokens_sum"] = str(dec.total_reasoning_tokens)
                        meta["hle_reasoning_tokens_rows_present"] = str(
                            dec.reasoning_tokens_row_count
                        )
                    if dec.completion_tokens_at_limit_count is not None:
                        native["completion_tokens_at_limit_count"] = (
                            dec.completion_tokens_at_limit_count
                        )
                        meta["hle_completion_tokens_at_limit_count"] = str(
                            dec.completion_tokens_at_limit_count
                        )
                        meta["hle_completion_tokens_at_limit_denominator"] = str(
                            dec.completion_tokens_at_limit_denominator
                        )
                if complete_billing_usage:
                    assert dec.total_prompt_tokens is not None
                    assert dec.total_completion_tokens is not None
                    tu: dict[str, int] = {
                        "input_tokens": dec.total_prompt_tokens,
                        "output_tokens": dec.total_completion_tokens,
                    }
                    if dec.total_tokens is not None and dec.total_tokens_row_count == dec.total:
                        tu["total_tokens"] = dec.total_tokens
                    outcome_token_usage = tu
        if accepted_post_artifact_failure:
            native["judge_exit_interpretation"] = (
                "known_post_artifact_small_slice_calibration_failure"
            )
        _ = repo_root  # call-site symmetry; HLE scripts resolve under BENCHEVAL_HLE_HOME
        # cost_usd=0.0 below means "no provider metering captured", not zero spend.
        native["cost_basis"] = "unmeasured_no_provider_metering"
        # Official judged artifact is the only native verifier path; never hle_summary.json.
        verifier_log: str | None = None
        if official is not None and paths.judged_path.is_file():
            verifier_log = str(paths.judged_path.resolve())
        aggregate_id = f"{plan.benchmark_id}-{plan.slice_id}-aggregate"
        validate_control_plane_instance_id(aggregate_id)
        return [
            HleInstanceOutcome(
                instance_id=aggregate_id,
                primary_pass=primary_pass,
                partial_score=partial_score,
                cost_usd=0.0,
                latency_sec=total_latency,
                native_score=native,
                failure_class=failure,
                stdout_path=str(stdout_file.resolve()),
                stderr_path=str(stderr_file.resolve()),
                verifier_log_path=verifier_log,
                adapter_metadata={
                    **meta,
                    "cost_cap": "unenforced_estimate",
                    "reported_cost_usd": "unavailable",
                },
                counts_toward_pass_at_k=counts,
                token_usage=outcome_token_usage,
            ),
        ]
    finally:
        if datasets_cache_fd is not None:
            os.close(datasets_cache_fd)
        if work_fd is not None:
            os.close(work_fd)
        os.close(artifacts_fd)


__all__ = [
    "HLE_ADAPTER_ID",
    "HLE_CALIBRATION_BIN_SIZE",
    "HLE_POST_ARTIFACT_CALIBRATION_INTERPRETATION",
    "HLE_SMALL_SLICE_CALIBRATION_MARKERS",
    "HleCliResult",
    "HleDecodedJudgments",
    "HleHarnessPin",
    "HleInstanceOutcome",
    "HleOfficialScore",
    "HleProcessRunner",
    "HleRunPaths",
    "build_hle_run_commands",
    "capture_hle_benchmark_identity",
    "decode_hle_judged_bytes",
    "hle_datasets_cache_error",
    "hle_harness_version",
    "hle_output_stem",
    "hle_run_paths",
    "hle_work_dir",
    "materialize_hle_predictions",
    "parse_hle_official_score",
    "prepare_hle_work_dir",
    "remaining_timeout_sec",
    "run_hle_slice",
    "validate_hle_calibration_exception_replay",
    "verify_hle_snapshot_files",
]
