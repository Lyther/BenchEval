"""Single active run-session controller with process-group cancellation."""

from __future__ import annotations

import atexit
import contextlib
import json
import multiprocessing
import os
import signal
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from multiprocessing.connection import Connection
from multiprocessing.connection import wait as wait_connections
from typing import Literal

from bencheval.application.dto import PlanRequestDTO, RunExecutionDTO
from bencheval.application.operations import OperatorOperations
from bencheval.exceptions import BenchEvalError
from bencheval.ids import new_run_id
from bencheval.lifecycle import observe_subprocess_groups, process_group_alive
from bencheval.redaction import env_secret_values, redact_string

_MAX_DRAIN_FRAMES = 1024
_MAX_REFRESH_FRAMES = 65536
_REFRESH_DRAIN_BUDGET_SEC = 0.25
_BACKGROUND_DRAIN_INTERVAL_SEC = 0.02
_POST_EXIT_DRAIN_TIMEOUT_SEC = 0.5
_MAX_BUFFERED_NON_EVENT_FRAMES = 16


class _WorkerTerminated(BaseException):
    """Raised on SIGTERM so bounded child process groups unwind cleanly."""


def _run_worker(request_json: str, fingerprint: str, run_id: str, sender: Connection) -> None:
    def _handle_sigterm(_signum: int, _frame: object) -> None:
        raise _WorkerTerminated("cancelled")

    def _notify_child_group(event: Literal["start", "end"], pgid: int) -> None:
        frame = "child_group_started" if event == "start" else "child_group_ended"
        with contextlib.suppress(BrokenPipeError, OSError):
            sender.send(json.dumps({"event": frame, "pgid": pgid}))

    try:
        if hasattr(os, "setsid"):
            os.setsid()
        signal.signal(signal.SIGTERM, _handle_sigterm)
        sender.send(json.dumps({"event": "ready"}))
        with observe_subprocess_groups(_notify_child_group):
            result = OperatorOperations().start(
                PlanRequestDTO.model_validate_json(request_json),
                expected_fingerprint=fingerprint,
                run_id=run_id,
            )
        sender.send(json.dumps({"ok": True, "value": result.model_dump(mode="json")}))
    except _WorkerTerminated:
        return
    except BaseException as exc:
        message = redact_string(
            str(exc).splitlines()[0][:500],
            extra_secrets=env_secret_values(),
        )
        with contextlib.suppress(BrokenPipeError, OSError):
            sender.send(json.dumps({"ok": False, "error": message}))
    finally:
        sender.close()


@dataclass(frozen=True, slots=True)
class RunSessionView:
    state: str
    run_id: str | None
    started_at: str | None
    message: str
    result: RunExecutionDTO | None


class RunSessionController:
    """Own exactly one mutating run child; durable state remains elsewhere."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: multiprocessing.Process | None = None
        self._process_reaped = False
        self._process_group_id: int | None = None
        self._child_group_ids: set[int] = set()
        self._receiver: Connection | None = None
        self._receiver_eof = False
        self._buffered_raw_frames: deque[object] = deque()
        self._drain_stop: threading.Event | None = None
        self._drain_thread: threading.Thread | None = None
        self._state = "idle"
        self._started_at: str | None = None
        self._message = "No active run"
        self._result: RunExecutionDTO | None = None
        self._run_id: str | None = None

    def start(self, request: PlanRequestDTO, *, fingerprint: str) -> RunSessionView:
        with self._lock:
            self._refresh_locked()
            if (
                self._process is not None
                and not self._process_already_reaped(self._process)
                and not self._process_exited_without_reaping(self._process)
            ):
                raise BenchEvalError("another run session is already active")
            context = multiprocessing.get_context("spawn")
            receiver, sender = context.Pipe(duplex=False)
            run_id = new_run_id()
            process = context.Process(
                target=_run_worker,
                args=(request.model_dump_json(), fingerprint, run_id, sender),
                daemon=False,
            )
            process.start()
            sender.close()
            self._close_receiver_locked()
            self._process = process
            self._process_reaped = False
            self._process_group_id = None
            self._child_group_ids = set()
            self._receiver = receiver
            self._receiver_eof = False
            self._buffered_raw_frames.clear()
            drain_stop = threading.Event()
            drain_thread = threading.Thread(
                target=self._background_drain_loop,
                args=(receiver, drain_stop),
                name="bencheval-run-session-drain",
                daemon=True,
            )
            self._drain_stop = drain_stop
            self._drain_thread = drain_thread
            drain_thread.start()
            self._state = "running"
            self._started_at = datetime.now(tz=UTC).isoformat()
            self._message = "Run launched; refresh never relaunches it"
            self._result = None
            self._run_id = run_id
            return self._view_locked()

    def snapshot(self) -> RunSessionView:
        with self._lock:
            self._refresh_locked()
            return self._view_locked()

    def cancel(self) -> RunSessionView:
        with self._lock:
            self._refresh_locked()
            process = self._process
            process_exited = process is None or self._process_exited_without_reaping(process)
            if process_exited and self._process_group_id is None and not self._child_group_ids:
                return self._view_locked()
            self._stop_drain_thread_locked()
            cleanup_error = None
            try:
                cleanup_error = self._stop_owned_process_locked(process)
            finally:
                self._close_receiver_locked()
                self._state = "cancelled"
                self._message = "Cancellation requested; inspect durable evidence before retrying"
                if cleanup_error is not None:
                    self._message += f"; process-group cleanup incomplete: {cleanup_error}"
            return self._view_locked()

    def _stop_drain_thread_locked(self) -> None:
        if self._drain_stop is not None:
            self._drain_stop.set()
            self._drain_stop = None
        self._drain_thread = None

    def _close_receiver_locked(self) -> None:
        self._stop_drain_thread_locked()
        if self._receiver is not None:
            with contextlib.suppress(OSError):
                self._receiver.close()
            self._receiver = None
        self._receiver_eof = False
        self._buffered_raw_frames.clear()

    def _background_drain_loop(
        self,
        receiver: Connection,
        stop_event: threading.Event,
    ) -> None:
        wait_sec = _BACKGROUND_DRAIN_INTERVAL_SEC
        while not stop_event.wait(wait_sec):
            with self._lock:
                if (
                    self._receiver is not receiver
                    or self._receiver_eof
                    or self._buffered_raw_frames
                ):
                    return
                self._drain_child_group_frames_locked(preserve_non_events=True)
                if self._receiver_eof or self._buffered_raw_frames:
                    return
                has_more = self._receiver is receiver and self._receiver.poll()
            wait_sec = 0.001 if has_more else _BACKGROUND_DRAIN_INTERVAL_SEC

    @staticmethod
    def _process_exited_without_reaping(process: multiprocessing.Process) -> bool:
        """Use the process sentinel so PGID cleanup happens before waitpid reaps the leader."""
        return bool(wait_connections([process.sentinel], timeout=0))

    def _process_already_reaped(self, process: multiprocessing.Process) -> bool:
        """Return True iff waitpid has already reaped ``process`` without polling the OS."""
        if self._process_reaped:
            return True
        popen = getattr(process, "_popen", None)
        return popen is not None and getattr(popen, "returncode", None) is not None

    def _drain_child_group_frames_locked(
        self,
        *,
        allow_worker_group: bool = True,
        max_frames: int = _MAX_DRAIN_FRAMES,
        preserve_non_events: bool = False,
    ) -> list[int]:
        """Consume bounded pending worker control frames without reaping the worker."""
        discovered: list[int] = []
        consumed = 0
        while (
            self._receiver is not None
            and not self._receiver_eof
            and consumed < max_frames
            and self._receiver.poll()
        ):
            consumed += 1
            try:
                raw = self._receiver.recv()
            except (EOFError, OSError):
                self._receiver_eof = True
                break
            try:
                payload = json.loads(raw)
            except (TypeError, ValueError):
                if (
                    preserve_non_events
                    and len(self._buffered_raw_frames) < _MAX_BUFFERED_NON_EVENT_FRAMES
                ):
                    self._buffered_raw_frames.append(raw)
                break
            if not isinstance(payload, dict):
                if (
                    preserve_non_events
                    and len(self._buffered_raw_frames) < _MAX_BUFFERED_NON_EVENT_FRAMES
                ):
                    self._buffered_raw_frames.append(raw)
                    break
                continue
            event = payload.get("event")
            if event == "ready":
                if (
                    allow_worker_group
                    and self._process is not None
                    and not self._process_already_reaped(self._process)
                    and self._process.pid is not None
                    and self._process.pid > 0
                ):
                    self._process_group_id = self._process.pid
                    discovered.append(self._process.pid)
            elif event == "child_group_started":
                pgid = payload.get("pgid")
                if isinstance(pgid, int) and not isinstance(pgid, bool) and pgid > 0:
                    self._child_group_ids.add(pgid)
                    discovered.append(pgid)
            elif event == "child_group_ended":
                pgid = payload.get("pgid")
                if isinstance(pgid, int) and not isinstance(pgid, bool):
                    self._child_group_ids.discard(pgid)
            elif preserve_non_events:
                if len(self._buffered_raw_frames) < _MAX_BUFFERED_NON_EVENT_FRAMES:
                    self._buffered_raw_frames.append(raw)
                break
        return discovered

    def _stop_owned_process_locked(
        self,
        process: multiprocessing.Process | None,
    ) -> str | None:
        self._drain_child_group_frames_locked()
        group_id = self._process_group_id
        cleanup_errors: list[str] = []
        if (
            group_id is None
            and process is not None
            and not self._process_already_reaped(process)
            and hasattr(os, "killpg")
        ):
            # Before the ready frame is consumed, try the worker PID as its
            # setsid-created group while the worker remains unreaped. A
            # pre-setsid worker has no matching group, so killpg fails without
            # signalling the console's own group.
            group_id = process.pid
        target_groups: list[int] = []
        if group_id is not None:
            target_groups.append(group_id)
        for child_pgid in sorted(self._child_group_ids):
            if child_pgid not in target_groups:
                target_groups.append(child_pgid)

        signalled_groups: list[int] = []
        worker_group_denied = False
        if hasattr(os, "killpg"):
            for gid in target_groups:
                try:
                    os.killpg(gid, signal.SIGTERM)
                    signalled_groups.append(gid)
                except OSError as exc:
                    if not isinstance(exc, ProcessLookupError):
                        cleanup_errors.append(f"SIGTERM {type(exc).__name__}: {exc}")
                        if group_id is not None and gid == group_id:
                            worker_group_denied = True
        worker_group_signalled = group_id is not None and group_id in signalled_groups
        if (
            not worker_group_signalled
            and process is not None
            and not self._process_already_reaped(process)
            and not self._process_exited_without_reaping(process)
        ):
            with contextlib.suppress(ProcessLookupError):
                process.terminate()

        def _term_discovered_groups(pgids: list[int]) -> None:
            nonlocal group_id, worker_group_denied, worker_group_signalled
            if group_id is None and self._process_group_id is not None:
                group_id = self._process_group_id
            if not hasattr(os, "killpg"):
                return
            for late_pgid in pgids:
                if late_pgid in signalled_groups:
                    continue
                try:
                    os.killpg(late_pgid, signal.SIGTERM)
                    signalled_groups.append(late_pgid)
                    if group_id is not None and late_pgid == group_id:
                        worker_group_signalled = True
                except OSError as exc:
                    if not isinstance(exc, ProcessLookupError):
                        cleanup_errors.append(f"SIGTERM {type(exc).__name__}: {exc}")
                        if group_id is not None and late_pgid == group_id:
                            worker_group_denied = True

        grace_deadline = time.monotonic() + 2
        if signalled_groups or (
            process is not None
            and not self._process_already_reaped(process)
            and not self._process_exited_without_reaping(process)
        ):
            while time.monotonic() < grace_deadline:
                _term_discovered_groups(self._drain_child_group_frames_locked())
                worker_alive = (
                    process is not None
                    and not self._process_already_reaped(process)
                    and not self._process_exited_without_reaping(process)
                )
                groups_alive = hasattr(os, "killpg") and any(
                    process_group_alive(gid) for gid in signalled_groups
                )
                if not worker_alive and not groups_alive:
                    late_after_exit = self._drain_child_group_frames_locked()
                    if not late_after_exit:
                        break
                    _term_discovered_groups(late_after_exit)
                    continue
                if process is not None and worker_alive:
                    remaining = max(0.0, min(0.05, grace_deadline - time.monotonic()))
                    # Waiting on the sentinel observes exit without waitpid. Keep
                    # the leader unreaped so its PID/PGID cannot be reused before
                    # the final group signal.
                    wait_connections([process.sentinel], timeout=remaining)
                else:
                    time.sleep(0.05)

        for late_pgid in self._drain_child_group_frames_locked():
            if group_id is None and self._process_group_id is not None:
                group_id = self._process_group_id
            if late_pgid not in signalled_groups:
                signalled_groups.append(late_pgid)
                if group_id is not None and late_pgid == group_id:
                    worker_group_signalled = True
        if hasattr(os, "killpg"):
            if (
                not worker_group_signalled
                and not worker_group_denied
                and process is not None
                and not self._process_already_reaped(process)
                and process.pid is not None
                and process.pid not in signalled_groups
            ):
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                    signalled_groups.append(process.pid)
                    worker_group_signalled = True
                except OSError as exc:
                    if not isinstance(exc, ProcessLookupError):
                        cleanup_errors.append(f"SIGKILL {type(exc).__name__}: {exc}")
            for gid in signalled_groups:
                try:
                    os.killpg(gid, signal.SIGKILL)
                except OSError as exc:
                    if not isinstance(exc, ProcessLookupError):
                        cleanup_errors.append(f"SIGKILL {type(exc).__name__}: {exc}")
        if (
            not worker_group_signalled
            and process is not None
            and not self._process_already_reaped(process)
            and not self._process_exited_without_reaping(process)
        ):
            with contextlib.suppress(ProcessLookupError):
                process.kill()
        if process is not None:
            process.join(timeout=2)
            if process.is_alive():
                cleanup_errors.append("worker process remained alive after SIGKILL")
            else:
                self._process_reaped = True
        worker_pid = process.pid if process is not None else None
        worker_reaped = process is None or self._process_already_reaped(process)
        if hasattr(os, "killpg"):
            post_exit_deadline = time.monotonic() + _POST_EXIT_DRAIN_TIMEOUT_SEC
            while True:
                drained_groups = self._drain_child_group_frames_locked(
                    allow_worker_group=not worker_reaped,
                    max_frames=_MAX_DRAIN_FRAMES,
                )
                post_exit_groups = [
                    gid
                    for gid in drained_groups
                    if gid not in signalled_groups and (not worker_reaped or gid != worker_pid)
                ]
                for gid in post_exit_groups:
                    signalled_groups.append(gid)
                    try:
                        os.killpg(gid, signal.SIGKILL)
                    except OSError as exc:
                        if not isinstance(exc, ProcessLookupError):
                            cleanup_errors.append(f"SIGKILL {type(exc).__name__}: {exc}")
                if not drained_groups:
                    break
                if time.monotonic() >= post_exit_deadline:
                    if (
                        self._receiver is not None
                        and not self._receiver_eof
                        and self._receiver.poll()
                    ):
                        cleanup_errors.append("post-SIGKILL child-group drain budget exhausted")
                    break
        self._process_group_id = None
        self._child_group_ids.clear()
        return "; ".join(cleanup_errors) or None

    def _refresh_locked(self) -> None:
        consumed = 0
        refresh_deadline = time.monotonic() + _REFRESH_DRAIN_BUDGET_SEC
        while self._receiver is not None or self._buffered_raw_frames:
            if consumed >= _MAX_DRAIN_FRAMES and (
                consumed >= _MAX_REFRESH_FRAMES or time.monotonic() >= refresh_deadline
            ):
                break
            try:
                if self._buffered_raw_frames:
                    raw = self._buffered_raw_frames.popleft()
                elif self._receiver_eof:
                    raise EOFError
                elif self._receiver is not None and self._receiver.poll():
                    raw = self._receiver.recv()
                else:
                    break
                consumed += 1
                payload = json.loads(raw)  # type: ignore[arg-type]
                if not isinstance(payload, dict):
                    raise ValueError("run process frame must be an object")
                if payload.get("event") == "ready":
                    if self._process is not None:
                        self._process_group_id = self._process.pid
                    continue
                if payload.get("event") == "child_group_started":
                    pgid = payload.get("pgid")
                    if isinstance(pgid, int) and not isinstance(pgid, bool) and pgid > 0:
                        self._child_group_ids.add(pgid)
                    continue
                if payload.get("event") == "child_group_ended":
                    pgid = payload.get("pgid")
                    if isinstance(pgid, int) and not isinstance(pgid, bool):
                        self._child_group_ids.discard(pgid)
                    continue
                if payload.get("ok") is True:
                    result = RunExecutionDTO.model_validate(payload["value"])
                    if self._run_id is not None and result.run_id != self._run_id:
                        raise ValueError("run process returned a different run_id")
                    self._result = result
                    self._state = "completed"
                    self._message = f"Run {self._result.run_id} completed"
                    cleanup_error = self._stop_owned_process_locked(self._process)
                    if cleanup_error is not None:
                        self._message += f"; process-group cleanup incomplete: {cleanup_error}"
                else:
                    self._state = "failed"
                    self._message = str(payload.get("error", "run failed"))
                    cleanup_error = self._stop_owned_process_locked(self._process)
                    if cleanup_error is not None:
                        self._message += f"; process-group cleanup incomplete: {cleanup_error}"
            except (EOFError, KeyError, OSError, TypeError, ValueError):
                self._close_receiver_locked()
                if self._state == "running":
                    self._state = "failed"
                    self._message = "Run process exited without a result; inspect durable artifacts"
                break
            self._close_receiver_locked()
        has_unread_frames = bool(self._buffered_raw_frames) or (
            self._receiver is not None and (self._receiver_eof or self._receiver.poll())
        )
        if (
            not has_unread_frames
            and self._process is not None
            and self._process_exited_without_reaping(self._process)
        ):
            cleanup_error = None
            if self._process_group_id is not None or self._child_group_ids:
                cleanup_error = self._stop_owned_process_locked(self._process)
            else:
                self._process.join(timeout=0)
                if self._process_already_reaped(self._process):
                    self._process_reaped = True
            if self._state == "running":
                self._state = "failed"
                self._message = "Run process exited without a result; inspect durable artifacts"
            if cleanup_error is not None:
                self._message += f"; process-group cleanup incomplete: {cleanup_error}"

    def _view_locked(self) -> RunSessionView:
        return RunSessionView(
            state=self._state,
            run_id=self._run_id,
            started_at=self._started_at,
            message=self._message,
            result=self._result,
        )


RUN_SESSION = RunSessionController()
atexit.register(RUN_SESSION.cancel)
