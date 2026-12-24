"""Regression for charged-child cancellation ownership.

SUBSTITUTE_JUSTIFICATION
- substitute: ``_group_with_term_resistant_child``,
  ``_leader_exits_with_term_resistant_child``,
  ``_terminal_worker_with_term_resistant_child``,
  ``_late_child_session_after_drain_worker``,
  ``_pre_setsid_delayed_ready_worker``,
  ``_pre_setsid_delayed_ready_then_exit_worker``,
  ``_ready_then_exit_worker``, ``_many_frames_then_result_worker``,
  ``_ContinuousFrameReceiver``, ``_PreloadedFrameReceiver``, a drain-barrier hook on
  ``_drain_child_group_frames_locked``,
  a ``spawn``-imported ``OperatorOperations.start`` notification-burst driver,
  a deliberately closed Pipe, manually injected JSON result frames, and a
  monkeypatched ``os.killpg`` observer/``PermissionError``
- replaces: the charged ``_run_worker`` process/pipe boundary, including a harness child that
  ignores SIGTERM, a worker that exits before its result frame, and a malformed result frame
- necessity: a real provider/harness cannot safely and deterministically be forced to ignore TERM,
  crash before its result frame, violate the private worker-frame schema, retain a descendant after
  a terminal frame, or produce the platform-specific zombie-group permission failure on demand
- real-option: a charged run is nondeterministic, could leave billable work behind, and the real
  worker is designed never to emit a malformed success frame
- proof-limit: proves local POSIX process-group termination and defensive frame parsing only, not
  adapter cleanup, provider billing, or live native cancellation
- real-proof: BLOCKED on a future operator-host charged worker success/cancel run with retained
  cleanup evidence; BenchEval has no non-charged benchmark worker path
- covered tests: every test in this module
"""

from __future__ import annotations

import json
import multiprocessing
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from multiprocessing.connection import wait as wait_connections
from pathlib import Path

import pytest

from bencheval.ui.session import RunSessionController


def _group_with_term_resistant_child(pid_file: str) -> None:
    os.setsid()
    subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=False,
    )
    time.sleep(60)


def _leader_exits_with_term_resistant_child(pid_file: str) -> None:
    os.setsid()
    subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=False,
    )
    deadline = time.monotonic() + 5
    while not Path(pid_file).exists() and time.monotonic() < deadline:
        time.sleep(0.01)


def _terminal_worker_with_term_resistant_child(
    pid_file: str,
    sender,
    terminal_frame: str,
) -> None:
    os.setsid()
    sender.send(json.dumps({"event": "ready"}))
    subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=False,
    )
    deadline = time.monotonic() + 5
    while not Path(pid_file).exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    sender.send(terminal_frame)
    sender.close()
    time.sleep(60)


def _exit_immediately() -> None:
    return


def _pre_setsid_delayed_ready_then_exit_worker(
    started_file: str,
    child_pid_file: str,
    sender,
) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    Path(started_file).write_text(str(os.getpid()))
    time.sleep(0.15)
    os.setsid()
    subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({child_pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=False,
    )
    child_deadline = time.monotonic() + 5
    while not Path(child_pid_file).exists() and time.monotonic() < child_deadline:
        time.sleep(0.01)
    sender.send(json.dumps({"event": "ready"}))
    os._exit(0)


def _ready_then_exit_worker(sender) -> None:
    os.setsid()
    sender.send(json.dumps({"event": "ready"}))
    os._exit(0)


def _many_frames_then_result_worker(sender, run_id: str) -> None:
    os.setsid()
    sender.send(json.dumps({"event": "ready"}))
    for idx in range(1, 751):
        pgid = 300_000 + idx
        sender.send(json.dumps({"event": "child_group_started", "pgid": pgid}))
        sender.send(json.dumps({"event": "child_group_ended", "pgid": pgid}))
    sender.send(
        json.dumps(
            {
                "ok": True,
                "value": {
                    "run_id": run_id,
                    "benchmark_id": "gpqa-diamond",
                    "slice_id": "smoke",
                    "runtime_id": None,
                    "model_id": "gpt-5.4-2026-03-05",
                    "evidence_path": "/tmp/evidence.jsonl",
                    "passed_count": 1,
                    "failed_count": 0,
                    "outcome": "finished",
                },
            }
        )
    )
    sender.close()


class _ContinuousFrameReceiver:
    """Deterministic Connection substitute that always has another control frame."""

    def __init__(self, start_pgid: int = 100_000_001) -> None:
        self._next_pgid = start_pgid
        self.closed = False

    def poll(self, timeout: float = 0.0) -> bool:
        _ = timeout
        return not self.closed

    def recv(self) -> str:
        if self.closed:
            raise EOFError
        pgid = self._next_pgid
        self._next_pgid += 1
        return json.dumps({"event": "child_group_started", "pgid": pgid})

    def close(self) -> None:
        self.closed = True


class _PreloadedFrameReceiver:
    """Deterministic Connection substitute pre-loaded with >1024 control frames."""

    def __init__(self, frames: list[str]) -> None:
        self._frames: deque[str] = deque(frames)
        self.closed = False

    def poll(self, timeout: float = 0.0) -> bool:
        _ = timeout
        return not self.closed

    def recv(self) -> str:
        if self.closed or not self._frames:
            raise EOFError
        return self._frames.popleft()

    def close(self) -> None:
        self.closed = True


def _late_child_session_after_drain_worker(
    release_file: str,
    child_pid_file: str,
    sent_file: str,
    sender,
) -> None:
    os.setsid()
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sender.send(json.dumps({"event": "ready"}))
    deadline = time.monotonic() + 10
    while not Path(release_file).exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not Path(release_file).exists():
        return
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({child_pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=True,
    )
    child_deadline = time.monotonic() + 5
    while not Path(child_pid_file).exists() and time.monotonic() < child_deadline:
        time.sleep(0.01)
    sender.send(json.dumps({"event": "child_group_started", "pgid": child.pid}))
    Path(sent_file).write_text(str(child.pid))
    time.sleep(60)


def _pre_setsid_delayed_ready_worker(
    started_file: str,
    child_pid_file: str,
    sender,
) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    Path(started_file).write_text(str(os.getpid()))
    time.sleep(0.15)
    os.setsid()
    subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,signal,time,pathlib;"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                f"pathlib.Path({child_pid_file!r}).write_text(str(os.getpid()));"
                "time.sleep(60)"
            ),
        ],
        start_new_session=False,
    )
    child_deadline = time.monotonic() + 5
    while not Path(child_pid_file).exists() and time.monotonic() < child_deadline:
        time.sleep(0.01)
    sender.send(json.dumps({"event": "ready"}))
    time.sleep(60)


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_kills_term_resistant_descendant(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    process = multiprocessing.get_context("spawn").Process(
        target=_group_with_term_resistant_child,
        args=(str(pid_file),),
    )
    process.start()
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert pid_file.exists()
    child_pid = int(pid_file.read_text())

    controller = RunSessionController()
    controller._process = process
    controller._state = "running"
    assert controller.cancel().state == "cancelled"
    assert controller.snapshot().state == "cancelled"

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(child_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(child_pid, signal.SIGKILL)
        pytest.fail("TERM-resistant harness descendant survived UI cancellation")


def test_snapshot_recovers_from_worker_pipe_eof() -> None:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    sender.close()
    controller = RunSessionController()
    controller._receiver = receiver
    controller._state = "cancelled"
    view = controller.snapshot()
    assert view.state == "cancelled"
    assert controller._receiver is None


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_kills_descendant_after_group_leader_exits(tmp_path: Path) -> None:
    pid_file = tmp_path / "orphan.pid"
    process = multiprocessing.get_context("spawn").Process(
        target=_leader_exits_with_term_resistant_child,
        args=(str(pid_file),),
    )
    process.start()
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert pid_file.exists()
    child_pid = int(pid_file.read_text())
    process.join(timeout=5)
    assert not process.is_alive()

    controller = RunSessionController()
    controller._process = process
    controller._process_group_id = process.pid
    controller._state = "failed"
    controller.cancel()

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(child_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.killpg(process.pid, signal.SIGKILL)
        pytest.fail("harness descendant survived after its worker leader exited")


def test_snapshot_contains_process_group_permission_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = multiprocessing.get_context("spawn").Process(target=_exit_immediately)
    process.start()
    process.join(timeout=5)
    assert not process.is_alive()

    controller = RunSessionController()
    controller._process = process
    controller._process_group_id = process.pid
    controller._state = "failed"
    controller._message = "worker failed"

    def denied_killpg(group_id: int, sig: int) -> None:
        _ = group_id, sig
        raise PermissionError("process group cannot be signalled")

    monkeypatch.setattr(os, "killpg", denied_killpg)
    view = controller.snapshot()
    assert view.state == "failed"
    assert "cleanup incomplete" in view.message
    assert controller._process_group_id is None


@pytest.mark.parametrize("terminal_ok", [False, True])
@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_terminal_frame_cleans_owned_descendant_before_clearing_group(
    tmp_path: Path,
    terminal_ok: bool,
) -> None:
    child_file = tmp_path / f"terminal-child-{terminal_ok}.pid"
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    run_id = "run-terminal-frame"
    terminal_frame = (
        {
            "ok": True,
            "value": {
                "run_id": run_id,
                "benchmark_id": "gpqa-diamond",
                "slice_id": "smoke",
                "runtime_id": None,
                "model_id": "gpt-5.4-2026-03-05",
                "evidence_path": "/tmp/evidence.jsonl",
                "passed_count": 0,
                "failed_count": 1,
                "outcome": "finished",
            },
        }
        if terminal_ok
        else {"ok": False, "error": "worker failed"}
    )
    worker = context.Process(
        target=_terminal_worker_with_term_resistant_child,
        args=(str(child_file), sender, json.dumps(terminal_frame)),
    )
    worker.start()
    sender.close()
    deadline = time.monotonic() + 10
    while not child_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert child_file.exists()
    child_pid = int(child_file.read_text())
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    controller._run_id = run_id
    try:
        deadline = time.monotonic() + 10
        view = controller.snapshot()
        while view.state == "running" and time.monotonic() < deadline:
            time.sleep(0.02)
            view = controller.snapshot()
        assert view.state == ("completed" if terminal_ok else "failed")
        assert controller._process_group_id is None
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("terminal worker frame left its harness descendant alive")
    finally:
        if worker.is_alive():
            os.killpg(worker.pid, signal.SIGKILL)
        worker.join(timeout=5)


def test_run_id_is_visible_before_worker_result() -> None:
    controller = RunSessionController()
    request = __import__(
        "bencheval.application.dto",
        fromlist=["PlanRequestDTO"],
    ).PlanRequestDTO(
        benchmark_id="missing-benchmark",
        slice_id="missing-slice",
        model_id="missing-model",
    )
    try:
        view = controller.start(request, fingerprint="sha256:stale")
        assert view.run_id is not None
        assert view.run_id.startswith("run-")
        run_id = view.run_id
        deadline = time.monotonic() + 10
        while controller.snapshot().state == "running" and time.monotonic() < deadline:
            time.sleep(0.02)
        assert controller.snapshot().run_id == run_id
    finally:
        controller.cancel()


@pytest.mark.parametrize(
    "frame",
    [
        {"ok": True},
        {"ok": True, "value": {"not": "a RunExecutionDTO"}},
    ],
)
def test_snapshot_rejects_malformed_success_frame(frame: dict[str, object]) -> None:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    sender.send(json.dumps(frame))
    sender.close()
    controller = RunSessionController()
    controller._receiver = receiver
    controller._state = "running"
    view = controller.snapshot()
    assert view.state == "failed"
    assert "without a result" in view.message
    assert controller._receiver is None


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_kills_late_child_session_spawned_after_grace_drain(tmp_path: Path) -> None:
    release_file = tmp_path / "release"
    child_pid_file = tmp_path / "late-child.pid"
    sent_file = tmp_path / "frame-sent"
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(
        target=_late_child_session_after_drain_worker,
        args=(str(release_file), str(child_pid_file), str(sent_file), sender),
    )
    worker.start()
    sender.close()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    child_pid: int | None = None
    try:
        ready_deadline = time.monotonic() + 10
        while controller._process_group_id is None and time.monotonic() < ready_deadline:
            controller.snapshot()
            time.sleep(0.01)
        assert controller._process_group_id == worker.pid

        cancel_started = time.monotonic()
        orig_drain = controller._drain_child_group_frames_locked
        triggered = False

        def drain_with_late_spawn(*args: object, **kwargs: object) -> list[int]:
            nonlocal triggered
            result = orig_drain(*args, **kwargs)  # type: ignore[arg-type]
            if not triggered and time.monotonic() - cancel_started >= 2.0 and worker.is_alive():
                triggered = True
                release_file.write_text("go")
                wait_sent = time.monotonic() + 2.0
                while not sent_file.exists() and time.monotonic() < wait_sent:
                    time.sleep(0.01)
            return result

        controller._drain_child_group_frames_locked = drain_with_late_spawn  # type: ignore[method-assign]
        view = controller.cancel()
        assert view.state == "cancelled"
        assert triggered
        assert sent_file.exists()
        child_pid = int(child_pid_file.read_text())

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("late child session spawned after pre-SIGKILL drain survived cancellation")
    finally:
        if child_pid is not None:
            try:
                os.killpg(child_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if worker.is_alive():
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                worker.kill()
        worker.join(timeout=5)
        receiver.close()


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_kills_pre_setsid_worker_group_after_delayed_ready(tmp_path: Path) -> None:
    started_file = tmp_path / "started.pid"
    child_pid_file = tmp_path / "same-group-child.pid"
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(
        target=_pre_setsid_delayed_ready_worker,
        args=(str(started_file), str(child_pid_file), sender),
    )
    worker.start()
    sender.close()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    child_pid: int | None = None
    try:
        start_deadline = time.monotonic() + 10
        while not started_file.exists() and time.monotonic() < start_deadline:
            time.sleep(0.005)
        assert started_file.exists()
        assert controller._process_group_id is None

        view = controller.cancel()
        assert view.state == "cancelled"
        assert child_pid_file.exists()
        child_pid = int(child_pid_file.read_text())

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("same-group descendant of pre-setsid worker survived cancellation")
    finally:
        if child_pid is not None:
            try:
                os.kill(child_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if worker.pid is not None:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if worker.is_alive():
            worker.kill()
        worker.join(timeout=5)
        receiver.close()


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_kills_exited_worker_group_after_delayed_ready(tmp_path: Path) -> None:
    started_file = tmp_path / "started.pid"
    child_pid_file = tmp_path / "exited-worker-child.pid"
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(
        target=_pre_setsid_delayed_ready_then_exit_worker,
        args=(str(started_file), str(child_pid_file), sender),
    )
    worker.start()
    sender.close()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    child_pid: int | None = None
    try:
        start_deadline = time.monotonic() + 10
        while not started_file.exists() and time.monotonic() < start_deadline:
            time.sleep(0.005)
        assert started_file.exists()
        assert controller._process_group_id is None

        orig_drain = controller._drain_child_group_frames_locked

        def drain_after_worker_exits(*args: object, **kwargs: object) -> list[int]:
            if child_pid_file.exists():
                assert wait_connections([worker.sentinel], timeout=5)
            return orig_drain(*args, **kwargs)  # type: ignore[arg-type]

        controller._drain_child_group_frames_locked = drain_after_worker_exits  # type: ignore[method-assign]
        view = controller.cancel()
        assert view.state == "cancelled"
        assert child_pid_file.exists()
        child_pid = int(child_pid_file.read_text())

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("same-group descendant of exited worker survived cancellation")
    finally:
        if child_pid is not None:
            try:
                os.kill(child_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if worker.pid is not None:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if worker.is_alive():
            worker.kill()
        worker.join(timeout=5)
        receiver.close()


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_drain_ready_frame_does_not_reap_exited_worker_before_killpg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(target=_ready_then_exit_worker, args=(sender,))
    worker.start()
    sender.close()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    try:
        assert wait_connections([worker.sentinel], timeout=10)
        assert worker._popen is not None
        assert worker._popen.returncode is None

        discovered = controller._drain_child_group_frames_locked()
        assert discovered == [worker.pid]
        assert worker._popen.returncode is None

        real_killpg = os.killpg
        observed_rc_at_killpg: list[int | None] = []

        def observing_killpg(pgid: int, sig: int) -> None:
            if pgid == worker.pid:
                assert worker._popen is not None
                observed_rc_at_killpg.append(worker._popen.returncode)
            real_killpg(pgid, sig)

        monkeypatch.setattr(os, "killpg", observing_killpg)
        view = controller.cancel()
        assert view.state == "failed"
        assert observed_rc_at_killpg
        assert all(rc is None for rc in observed_rc_at_killpg)
        assert worker._popen.returncode is not None
    finally:
        worker.join(timeout=5)
        receiver.close()


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups required")
def test_cancel_post_sigkill_drain_stays_bounded_when_frame_producer_persists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = multiprocessing.get_context("spawn")
    worker = context.Process(target=_exit_immediately)
    worker.start()
    worker.join(timeout=5)
    assert not worker.is_alive()

    real_killpg = os.killpg

    def safe_killpg(pgid: int, sig: int) -> None:
        if pgid >= 100_000_000:
            raise ProcessLookupError(pgid)
        real_killpg(pgid, sig)

    monkeypatch.setattr(os, "killpg", safe_killpg)

    receiver = _ContinuousFrameReceiver()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver  # type: ignore[assignment]
    controller._state = "running"
    controller._child_group_ids = {100_000_000}

    result_box: list[object] = []

    def run_cancel() -> None:
        result_box.append(controller.cancel())

    cancel_thread = threading.Thread(target=run_cancel, daemon=True)
    try:
        cancel_thread.start()
        cancel_thread.join(timeout=2.5)
        if cancel_thread.is_alive():
            pytest.fail("cancel() hung in unbounded child-group frame drain loop")
        assert len(result_box) == 1
        view = result_box[0]
        assert view.state == "cancelled"  # type: ignore[attr-defined]
        assert "cleanup incomplete" in view.message  # type: ignore[attr-defined]
        assert "drain budget exhausted" in view.message  # type: ignore[attr-defined]
    finally:
        receiver.close()
        cancel_thread.join(timeout=2.0)


def test_unpolled_child_group_notifications_do_not_stall_worker(tmp_path: Path) -> None:
    driver = tmp_path / "unpolled_driver.py"
    driver.write_text(
        """\
import json
import sys
from multiprocessing.connection import wait as wait_connections

from bencheval.application.dto import PlanRequestDTO, RunExecutionDTO
from bencheval.application.operations import OperatorOperations
from bencheval.lifecycle import _notify_subprocess_group
from bencheval.ui.session import RunSessionController


def _burst_start(self, request, *, expected_fingerprint, run_id=None):
    _ = self, request, expected_fingerprint
    for idx in range(1, 2001):
        pgid = 200_000 + idx
        _notify_subprocess_group("start", pgid)
        _notify_subprocess_group("end", pgid)
    return RunExecutionDTO(
        run_id=run_id or "run-unpolled-burst",
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        runtime_id=None,
        model_id="gpt-5.4-2026-03-05",
        evidence_path="/tmp/evidence.jsonl",
        passed_count=1,
        failed_count=0,
        outcome="finished",
    )


OperatorOperations.start = _burst_start


if __name__ == "__main__":
    ctrl = RunSessionController()
    req = PlanRequestDTO(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        model_id="gpt-5.4-2026-03-05",
    )
    start_view = ctrl.start(req, fingerprint="sha256:test")
    assert ctrl._process is not None
    exited = bool(wait_connections([ctrl._process.sentinel], timeout=4.0))
    if not exited:
        ctrl.cancel()
        print(json.dumps({"exited": False, "state": "stalled"}))
        sys.exit(0)
    final_view = ctrl.snapshot()
    print(
        json.dumps(
            {
                "exited": True,
                "state": final_view.state,
                "run_id": final_view.run_id,
                "result_run_id": (
                    final_view.result.run_id if final_view.result is not None else None
                ),
                "start_run_id": start_view.run_id,
            }
        )
    )
""",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, "-B", str(driver)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["exited"] is True, "unpolled child-group pipe notifications stalled worker"
    assert payload["state"] == "completed"
    assert payload["result_run_id"] == payload["start_run_id"]


def test_snapshot_preserves_completed_result_behind_more_than_1024_control_frames() -> None:
    context = multiprocessing.get_context("spawn")
    worker = context.Process(target=_exit_immediately)
    worker.start()
    run_id = "run-many-frames"
    terminal_frame = {
        "ok": True,
        "value": {
            "run_id": run_id,
            "benchmark_id": "gpqa-diamond",
            "slice_id": "smoke",
            "runtime_id": None,
            "model_id": "gpt-5.4-2026-03-05",
            "evidence_path": "/tmp/evidence.jsonl",
            "passed_count": 1,
            "failed_count": 0,
            "outcome": "finished",
        },
    }
    frames: list[str] = []
    for idx in range(1, 751):
        pgid = 300_000 + idx
        frames.append(json.dumps({"event": "child_group_started", "pgid": pgid}))
        frames.append(json.dumps({"event": "child_group_ended", "pgid": pgid}))
    frames.append(json.dumps(terminal_frame))

    receiver = _PreloadedFrameReceiver(frames)
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver  # type: ignore[assignment]
    controller._state = "running"
    controller._run_id = run_id
    try:
        assert wait_connections([worker.sentinel], timeout=10)
        view = controller.snapshot()
        assert view.state == "completed", view.message
        assert view.result is not None
        assert view.result.run_id == run_id
    finally:
        receiver.close()
        worker.join(timeout=5)


def test_snapshot_preserves_completed_result_over_real_pipe_with_1500_control_frames() -> None:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    run_id = "run-many-frames-pipe"
    worker = context.Process(target=_many_frames_then_result_worker, args=(sender, run_id))
    worker.start()
    sender.close()
    controller = RunSessionController()
    controller._process = worker
    controller._receiver = receiver
    controller._state = "running"
    controller._run_id = run_id
    try:
        deadline = time.monotonic() + 10.0
        view = controller.snapshot()
        while view.state == "running" and time.monotonic() < deadline:
            time.sleep(0.01)
            view = controller.snapshot()
        assert view.state == "completed", view.message
        assert view.result is not None
        assert view.result.run_id == run_id
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join(timeout=5)
        receiver.close()
