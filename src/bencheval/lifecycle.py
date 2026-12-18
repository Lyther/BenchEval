"""Run lifecycle helpers for manifest-driven single-task execution."""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import stat
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

_STDLIB_SUBPROCESS_RUN = subprocess.run

SubprocessGroupObserver = Callable[[Literal["start", "end"], int], None]
_OBSERVER_LOCK = threading.Lock()
_SUBPROCESS_GROUP_OBSERVERS: list[SubprocessGroupObserver] = []

CleanupPolicy = Literal["never", "on-success", "always"]
RunMode = Literal["batch", "single"]

TRANSIENT_ARTIFACT_DIR_NAMES: frozenset[str] = frozenset(
    {
        "agent-workspace",
        "harbor-package",
        "hle-datasets-cache",
        "materialized-workspace",
    },
)


@dataclass(frozen=True, slots=True)
class CleanupReport:
    policy: CleanupPolicy
    attempted: bool
    removed_paths: tuple[str, ...]


def _is_symlink(path: Path) -> bool:
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError:
        return False


def cleanup_transient_artifacts(
    run_artifacts_dir: Path,
    *,
    policy: CleanupPolicy,
    primary_pass: bool,
) -> CleanupReport:
    """Remove BenchEval-owned transient directories for one task run.

    Uses a non-resolving absolute root so a symlinked run directory cannot
    redirect ``rmtree`` into an external tree.
    """
    if policy == "never":
        return CleanupReport(policy=policy, attempted=False, removed_paths=())
    if policy == "on-success" and not primary_pass:
        return CleanupReport(policy=policy, attempted=False, removed_paths=())

    root = Path(os.path.abspath(str(run_artifacts_dir)))
    if _is_symlink(root) or not root.is_dir():
        return CleanupReport(policy=policy, attempted=True, removed_paths=())

    removed: list[str] = []
    for name in sorted(TRANSIENT_ARTIFACT_DIR_NAMES):
        target = root / name
        if _is_symlink(target):
            target.unlink()
        elif target.is_dir() and not _is_symlink(target):
            shutil.rmtree(target)
        else:
            continue
        removed.append(str(target))
    return CleanupReport(
        policy=policy,
        attempted=True,
        removed_paths=tuple(removed),
    )


def process_group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


_group_alive = process_group_alive


@contextlib.contextmanager
def observe_subprocess_groups(observer: SubprocessGroupObserver) -> Iterator[None]:
    """Register a callback notified on bounded subprocess-group start and end."""
    with _OBSERVER_LOCK:
        _SUBPROCESS_GROUP_OBSERVERS.append(observer)
    try:
        yield
    finally:
        with _OBSERVER_LOCK:
            try:
                _SUBPROCESS_GROUP_OBSERVERS.remove(observer)
            except ValueError:
                pass


def _notify_subprocess_group(event: Literal["start", "end"], pgid: int) -> None:
    with _OBSERVER_LOCK:
        observers = tuple(_SUBPROCESS_GROUP_OBSERVERS)
    for observer in observers:
        with contextlib.suppress(OSError, RuntimeError):
            observer(event, pgid)


def _terminate_process_group(proc: subprocess.Popen[bytes], *, grace_sec: float) -> None:
    """Gracefully terminate ``proc``'s process group (SIGTERM -> grace -> SIGKILL)."""
    pgid = proc.pid
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except OSError:
        proc.terminate()

    deadline = time.monotonic() + max(0.05, grace_sec)
    leader_left = max(0.01, deadline - time.monotonic())
    try:
        proc.wait(timeout=leader_left)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            proc.kill()
        proc.wait()

    # Even after the group leader exits and is reaped, a descendant with DEVNULL
    # stdio that ignores SIGTERM can still be running in the process group.
    while _group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.02)
    if _group_alive(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            pass
        kill_deadline = time.monotonic() + 0.5
        while _group_alive(pgid) and time.monotonic() < kill_deadline:
            time.sleep(0.02)


def run_bounded_subprocess_group(
    command: Sequence[str],
    *,
    cwd: Path | None,
    timeout_sec: int | float,
    env: Mapping[str, str] | None = None,
    grace_sec: float = 1.0,
    subprocess_module: Any = subprocess,
) -> subprocess.CompletedProcess[str]:
    """Run ``command`` in its own process group and cleanly terminate descendants on timeout.

    When a unit test monkeypatches ``subprocess_module.run``, delegate directly so
    existing test seams continue to work unchanged.
    """
    if subprocess_module.run is not _STDLIB_SUBPROCESS_RUN:
        return subprocess_module.run(
            list(command),
            cwd=str(cwd) if cwd is not None else None,
            env=dict(env) if env is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout_sec,
        )

    proc = subprocess.Popen(
        list(command),
        cwd=str(cwd) if cwd is not None else None,
        env=dict(env) if env is not None else None,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    _notify_subprocess_group("start", proc.pid)
    try:
        stdout_b, stderr_b = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired as exc:
        _terminate_process_group(proc, grace_sec=grace_sec)
        try:
            out_b, err_b = proc.communicate(timeout=0.5)
        except subprocess.TimeoutExpired:
            out_b, err_b = b"", b""
        raise subprocess.TimeoutExpired(
            cmd=list(command),
            timeout=timeout_sec,
            output=out_b.decode("utf-8", errors="replace"),
            stderr=err_b.decode("utf-8", errors="replace"),
        ) from exc
    except BaseException:
        _terminate_process_group(proc, grace_sec=grace_sec)
        try:
            proc.communicate(timeout=0.5)
        except subprocess.TimeoutExpired:
            pass
        raise
    finally:
        _notify_subprocess_group("end", proc.pid)
    return subprocess.CompletedProcess(
        args=list(command),
        returncode=proc.returncode,
        stdout=stdout_b.decode("utf-8", errors="replace"),
        stderr=stderr_b.decode("utf-8", errors="replace"),
    )
