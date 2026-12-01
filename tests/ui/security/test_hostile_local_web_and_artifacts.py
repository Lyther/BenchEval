"""U3.1 hostile local-web, transport capability, artifact I/O, and action-guard tests."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.application import OperatorOperations, PlanRequestDTO
from bencheval.application.operations import (
    _MAX_CATALOG_CURSOR_CHARS,
    _MAX_CONSOLE_EVIDENCE_BYTES,
    _MAX_CONSOLE_PRICING_BYTES,
)
from bencheval.evidence import (
    EvidenceRecord,
    extract_record_diagnostics,
    extract_record_token_usage,
)
from bencheval.exceptions import BenchEvalError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.pricing import estimate_record_cost
from bencheval.product_compare import compare_product_evidence, render_product_comparison_markdown
from bencheval.report import generate_evidence_report
from bencheval.ui.pages import (
    _assert_confirmed_launch,
    _evidence_table_rows,
    _format_redacted_json,
    _redacted_error_message,
)
from bencheval.ui.security import LoopbackCapabilityMiddleware

_REPO = Path(__file__).resolve().parents[3]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_port(port: int, deadline: float) -> None:
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError(f"console did not listen on 127.0.0.1:{port}")


def _raw_http_exchange(port: int, raw_request: bytes) -> tuple[int, dict[str, list[str]], bytes]:
    with socket.create_connection(("127.0.0.1", port), timeout=10) as conn:
        conn.settimeout(5)
        conn.sendall(raw_request)
        buf = bytearray()
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)
        head_bytes, sep, rest = bytes(buf).partition(b"\r\n\r\n")
        if not sep and not head_bytes:
            raise AssertionError("server closed connection without HTTP response headers")
        lines = head_bytes.decode("latin1").split("\r\n")
        status = int(lines[0].split(" ", 2)[1])
        headers: dict[str, list[str]] = {}
        for line in lines[1:]:
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            headers.setdefault(k.strip().lower(), []).append(v.strip())
        content_len = (
            int(headers["content-length"][0])
            if "content-length" in headers and headers["content-length"][0].isdigit()
            else None
        )
        body_buf = bytearray(rest)
        if content_len is not None:
            while len(body_buf) < content_len:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                body_buf.extend(chunk)
            body = bytes(body_buf[:content_len])
        else:
            while True:
                try:
                    chunk = conn.recv(65536)
                except TimeoutError:
                    break
                if not chunk:
                    break
                body_buf.extend(chunk)
            body = bytes(body_buf)
    return status, headers, body


def _make_record(
    *,
    run_id: str = "run-u31",
    task_id: str = "fix-git",
    instance_id: str | None = "fix-git",
    model_id: str = "gpt-5.2-2025-12-11",
    runtime_id: str | None = "codex-cli",
    runtime_version: str | None = "0.148.0",
    runtime_config_hash: str | None = "sha256:rt",
    provider_id: str | None = "bytellm",
    provider_config_hash: str | None = "sha256:prov",
    primary_pass: bool = True,
    partial_score: float = 1.0,
    cost_usd: float = 0.0,
    latency_sec: float = 12.0,
    failure_class: str | None = None,
    attempt_validity: str | None = "valid",
    interpretation_label: str | None = "product_comparison",
    token_usage: dict[str, int] | None = None,
    native_score: dict[str, object] | None = None,
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=instance_id,
        model_id=model_id,
        runtime_id=runtime_id,
        runtime_version=runtime_version,
        runtime_config_hash=runtime_config_hash if runtime_id is not None else None,
        provider_id=provider_id,
        provider_config_hash=provider_config_hash,
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1+data-abc",
        slice_id="smoke-5",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.17.1",
        backend="harbor",
        execution_profile="E2",
        primary_pass=primary_pass,
        partial_score=partial_score,
        cost_usd=cost_usd,
        latency_sec=latency_sec,
        failure_class=failure_class,
        attempt_validity=attempt_validity,
        interpretation_label=interpretation_label,
        token_usage=token_usage,
        native_score=native_score or {},
        adapter_metadata={},
        created_at=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )


def _write_jsonl(path: Path, rows: list[EvidenceRecord]) -> None:
    path.write_text("".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8")


def test_real_console_server_defeats_hostile_http_and_ws_requests(tmp_path: Path) -> None:
    pytest.importorskip("nicegui", reason="operator console requires the UI extra")
    port = _free_port()
    log_path = tmp_path / "console.log"
    secret = "sk-hostile-ui-secret-999999"
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    env["PYTHONUNBUFFERED"] = "1"
    env["BYTELLM_API_KEY"] = secret

    with log_path.open("w", encoding="utf-8") as log_handle:
        proc = subprocess.Popen(
            [sys.executable, "-m", "bencheval.cli", "ui", "--port", str(port), "--no-open"],
            cwd=_REPO,
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 60
            launch_cap = ""
            while time.monotonic() < deadline and not launch_cap:
                if proc.poll() is not None:
                    raise AssertionError(log_path.read_text(errors="ignore"))
                for line in log_path.read_text(errors="ignore").splitlines():
                    if "cap=" in line:
                        launch_cap = line.split("cap=", 1)[1].strip()
                        break
                time.sleep(0.1)
            assert launch_cap, "console never emitted launch capability"
            _wait_for_port(port, deadline=deadline)

            # 1. Unauthenticated root fails closed.
            status, _, _ = _raw_http_exchange(
                port,
                f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode(),
            )
            assert status == 403

            # 2. One-time launch capability exchanges into an independent HttpOnly session cookie.
            status, headers, body = _raw_http_exchange(
                port,
                (
                    f"GET /?cap={launch_cap} HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode(),
            )
            assert status == 200
            assert b"history.replaceState" in body
            set_cookie = "; ".join(headers.get("set-cookie", []))
            assert "HttpOnly" in set_cookie and "SameSite=Strict" in set_cookie
            assert "x-frame-options" in headers and headers["x-frame-options"] == ["DENY"]
            assert headers.get("x-content-type-options") == ["nosniff"]
            assert "frame-ancestors 'none'" in "; ".join(headers.get("content-security-policy", []))
            session_cap = set_cookie.split("bencheval_ui=", 1)[1].split(";", 1)[0]
            assert session_cap and session_cap != launch_cap

            # 3. Replay of launch capability and cookie forgery both fail with 403.
            replay_status, _, _ = _raw_http_exchange(
                port,
                (
                    f"GET /?cap={launch_cap} HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode(),
            )
            assert replay_status == 403

            forged_status, _, _ = _raw_http_exchange(
                port,
                (
                    f"GET / HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    f"Cookie: bencheval_ui={launch_cap}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode(),
            )
            assert forged_status == 403

            # 4. Duplicate bencheval_ui cookies fail even when one carries the valid session token.
            dup_cookie_status, _, _ = _raw_http_exchange(
                port,
                (
                    f"GET / HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    f"Cookie: bencheval_ui=bogus; bencheval_ui={session_cap}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode(),
            )
            assert dup_cookie_status == 403

            # 5. DNS rebinding, userinfo Host, duplicate Host, proxy & hostile Origin/Fetch-Dest.
            hostile_requests = [
                (
                    f"GET / HTTP/1.1\r\nHost: evil.example:{port}\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: localhost:{port}\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: user@127.0.0.1:{port}\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nHost: evil.example\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-Forwarded-Host: attacker\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-Real-IP: 10.0.0.1\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    f"Origin: https://evil.example\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    f"Sec-Fetch-Site: cross-site\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    f"Sec-Fetch-Dest: iframe\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\nConnection: close\r\n\r\n"
                ),
                (
                    f"GET /_nicegui_ws/socket.io/?EIO=4&transport=websocket HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                    "Sec-WebSocket-Version: 13\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\n\r\n"
                ),
                (
                    f"GET /_nicegui_ws/socket.io/?EIO=4&transport=websocket HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                    "Sec-WebSocket-Version: 13\r\n"
                    "Origin: https://evil.example\r\n"
                    f"Cookie: bencheval_ui={session_cap}\r\n\r\n"
                ),
            ]
            for req in hostile_requests:
                bad_status, _, _ = _raw_http_exchange(port, req.encode("ascii"))
                assert bad_status == 403, req

            # 6. Legitimate authenticated pages return 200 with security headers and no secrets.
            for route in ("/", "/runs", "/compare"):
                ok_status, ok_headers, ok_body = _raw_http_exchange(
                    port,
                    (
                        f"GET {route} HTTP/1.1\r\n"
                        f"Host: 127.0.0.1:{port}\r\n"
                        f"Cookie: bencheval_ui={session_cap}\r\n"
                        "Sec-Fetch-Site: same-origin\r\n"
                        "Sec-Fetch-Dest: document\r\n"
                        "Connection: close\r\n\r\n"
                    ).encode("ascii"),
                )
                assert ok_status == 200
                assert ok_headers.get("x-frame-options") == ["DENY"]
                assert ok_headers.get("cache-control") == ["no-store"]
                assert ok_headers.get("referrer-policy") == ["no-referrer"]
                assert secret.encode("ascii") not in ok_body
        except AssertionError as exc:
            raise AssertionError(
                f"{exc}\n--- console.log ---\n{log_path.read_text(errors='ignore')}"
            ) from exc
        finally:
            if proc.poll() is None:
                import signal

                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=10)


def test_asgi_middleware_security_matrix() -> None:
    reached: list[bool] = []

    async def asgi_ok(scope, receive, send) -> None:
        reached.append(True)
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"x-frame-options", b"ALLOWALL")],
            },
        )
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send_scope(
        middleware: LoopbackCapabilityMiddleware,
        scope: dict[str, object],
    ) -> list[dict[str, object]]:
        sent: list[dict[str, object]] = []

        async def send(msg: dict[str, object]) -> None:
            sent.append(msg)

        await middleware(scope, receive, send)
        return sent

    mw = LoopbackCapabilityMiddleware(
        asgi_ok,
        capability="session-secret",
        launch_capability="launch-secret",
        port=8090,
    )

    # Non-loopback TCP peer rejected even with valid Host and cookie.
    non_loopback = asyncio.run(
        send_scope(
            mw,
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8090"),
                    (b"cookie", b"bencheval_ui=session-secret"),
                ],
                "client": ("192.168.1.5", 50000),
            },
        ),
    )
    assert non_loopback[0]["status"] == 403

    # POST without Origin or with Sec-Fetch-Site: none rejected.
    post_no_origin = asyncio.run(
        send_scope(
            mw,
            {
                "type": "http",
                "method": "POST",
                "path": "/_nicegui/client",
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8090"),
                    (b"cookie", b"bencheval_ui=session-secret"),
                ],
                "client": ("127.0.0.1", 50000),
            },
        ),
    )
    assert post_no_origin[0]["status"] == 403

    post_fetch_none = asyncio.run(
        send_scope(
            mw,
            {
                "type": "http",
                "method": "POST",
                "path": "/_nicegui/client",
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8090"),
                    (b"origin", b"http://127.0.0.1:8090"),
                    (b"sec-fetch-site", b"none"),
                    (b"cookie", b"bencheval_ui=session-secret"),
                ],
                "client": ("127.0.0.1", 50000),
            },
        ),
    )
    assert post_fetch_none[0]["status"] == 403

    # WebSocket without Origin closed with 4403.
    ws_no_origin = asyncio.run(
        send_scope(
            mw,
            {
                "type": "websocket",
                "path": "/_nicegui_ws",
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8090"),
                    (b"cookie", b"bencheval_ui=session-secret"),
                ],
                "client": ("127.0.0.1", 50000),
            },
        ),
    )
    assert ws_no_origin[0] == {"type": "websocket.close", "code": 4403}

    # Pre-existing weak X-Frame-Options header is replaced rather than duplicated.
    ok_resp = asyncio.run(
        send_scope(
            mw,
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8090"),
                    (b"cookie", b"bencheval_ui=session-secret"),
                ],
                "client": ("127.0.0.1", 50000),
            },
        ),
    )
    assert ok_resp[0]["status"] == 200
    xfo = [v for k, v in ok_resp[0]["headers"] if k == b"x-frame-options"]
    assert xfo == [b"DENY"]
    assert reached == [True]

    # Non-ASCII bytes in Host, Origin, Sec-Fetch-*, Cookie, or query fail closed.
    non_ascii_cases = [
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8090\xff"),
                (b"cookie", b"bencheval_ui=session-secret"),
            ],
            "client": ("127.0.0.1", 50000),
        },
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8090"),
                (b"origin", b"http://127.0.0.1:8090\xff"),
                (b"cookie", b"bencheval_ui=session-secret"),
            ],
            "client": ("127.0.0.1", 50000),
        },
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8090"),
                (b"cookie", b"bencheval_ui=session-secret\xff"),
            ],
            "client": ("127.0.0.1", 50000),
        },
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"cap=launch-secret\xff",
            "headers": [(b"host", b"127.0.0.1:8090")],
            "client": ("127.0.0.1", 50000),
        },
    ]
    for scope in non_ascii_cases:
        resp = asyncio.run(send_scope(mw, scope))
        assert resp[0]["status"] == 403


def test_operations_rejects_symlinks_hardlinks_fifos_and_oversized_files(tmp_path: Path) -> None:
    ops = OperatorOperations()
    real_ev = tmp_path / "real_ev.jsonl"
    _write_jsonl(real_ev, [_make_record()])

    # 1. Hardlink input rejected without reading.
    hard_ev = tmp_path / "hard_ev.jsonl"
    os.link(real_ev, hard_ev)
    manifest = tmp_path / "runs.jsonl"
    with pytest.raises(BenchEvalError):
        ops.report(hard_ev, tmp_path / "rep_hard.md")
    with pytest.raises(BenchEvalError):
        ops.qualify(hard_ev)
    with pytest.raises(BenchEvalError):
        ops.compare(hard_ev, real_ev, tmp_path / "cmp_hard.md", output_format="markdown")
    with pytest.raises(BenchEvalError):
        ops.register(
            run_id="run-hard",
            model_id="gpt-5.2-2025-12-11",
            status="completed",
            evidence_path=hard_ev,
            manifest_path=manifest,
        )

    # 2. FIFO input fails immediately via O_NONBLOCK without hanging.
    fifo_ev = tmp_path / "fifo_ev.jsonl"
    os.mkfifo(fifo_ev)
    started = time.monotonic()
    with pytest.raises(BenchEvalError):
        ops.report(fifo_ev, tmp_path / "rep_fifo.md")
    with pytest.raises(BenchEvalError):
        ops.qualify(fifo_ev)
    assert time.monotonic() - started < 2.0

    # 3. Dangling manifest symlink & ancestor dir symlink rejected cleanly.
    dangling_manifest = tmp_path / "dangling_runs.jsonl"
    dangling_manifest.symlink_to(tmp_path / "does_not_exist.jsonl")
    with pytest.raises(BenchEvalError, match="symlink"):
        ops.runs(dangling_manifest)
    sym_dir = tmp_path / "sym_dir"
    sym_target_dir = tmp_path / "real_dir"
    sym_target_dir.mkdir()
    _write_jsonl(sym_target_dir / "nested.jsonl", [_make_record()])
    sym_dir.symlink_to(sym_target_dir, target_is_directory=True)
    with pytest.raises(BenchEvalError, match="symlink"):
        ops.report(sym_dir / "nested.jsonl", tmp_path / "rep_anc.md")

    # 4. Symlink pricing sheet rejected in report() / compare().
    real_pricing = tmp_path / "pricing.yaml"
    real_pricing.write_text('version: "2026-12-01"\nproviders: {}\n', encoding="utf-8")
    sym_pricing = tmp_path / "sym_pricing.yaml"
    sym_pricing.symlink_to(real_pricing)
    single_ev = tmp_path / "single.jsonl"
    _write_jsonl(single_ev, [_make_record()])
    with pytest.raises(BenchEvalError, match="symlink"):
        ops.report(single_ev, tmp_path / "rep_sym_p.md", pricing_path=sym_pricing)

    # 5. Oversized sparse evidence & pricing files rejected cleanly before loading into RAM.
    huge_ev = tmp_path / "huge.jsonl"
    with huge_ev.open("wb") as handle:
        handle.truncate(_MAX_CONSOLE_EVIDENCE_BYTES + 1)
    with pytest.raises(BenchEvalError, match="exceeds maximum size"):
        ops.report(huge_ev, tmp_path / "rep_huge.md")

    huge_pricing = tmp_path / "huge_pricing.yaml"
    with huge_pricing.open("wb") as handle:
        handle.truncate(_MAX_CONSOLE_PRICING_BYTES + 1)
    with pytest.raises(BenchEvalError, match="exceeds maximum size"):
        ops.report(single_ev, tmp_path / "rep_huge_p.md", pricing_path=huge_pricing)

    # 6. Oversized catalog cursor rejected before catalog work.
    with pytest.raises(BenchEvalError, match="catalog cursor is invalid"):
        ops.catalog_page(cursor="A" * (_MAX_CATALOG_CURSOR_CHARS + 1))

    # 7. register() allows >64 MiB report/bundle paths while rejecting unsafe paths.
    large_report = tmp_path / "large_report.md"
    with large_report.open("wb") as handle:
        handle.truncate(_MAX_CONSOLE_EVIDENCE_BYTES + 1)
    large_bundle = tmp_path / "large_bundle.tar.gz"
    with large_bundle.open("wb") as handle:
        handle.truncate(_MAX_CONSOLE_EVIDENCE_BYTES + 1)
    large_manifest = tmp_path / "large_runs.jsonl"
    registered = ops.register(
        run_id="run-large-bundle",
        model_id="gpt-5.2-2025-12-11",
        status="completed",
        evidence_path=single_ev,
        report_path=large_report,
        bundle_path=large_bundle,
        manifest_path=large_manifest,
    )
    assert registered.report_path == str(large_report.resolve())
    assert registered.bundle_path == str(large_bundle.resolve())

    sym_bundle = tmp_path / "sym_bundle.tar.gz"
    sym_bundle.symlink_to(large_bundle)
    with pytest.raises(BenchEvalError, match="symlink"):
        ops.register(
            run_id="run-sym-bundle",
            model_id="gpt-5.2-2025-12-11",
            status="completed",
            evidence_path=single_ev,
            bundle_path=sym_bundle,
            manifest_path=large_manifest,
        )
    with pytest.raises(BenchEvalError, match="exceeds maximum size"):
        ops.register(
            run_id="run-huge-ev",
            model_id="gpt-5.2-2025-12-11",
            status="completed",
            evidence_path=huge_ev,
            manifest_path=large_manifest,
        )


def test_hostile_markdown_redaction_and_crafted_action_guards(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "by-top-secret-value-12345"
    monkeypatch.setenv("BYTELLM_API_KEY", secret)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret-value-987654")

    hostile_row = _make_record(
        run_id="run-hostile",
        task_id="task|<script>alert(1)</script>\n|injected|",
        instance_id="task|<img src=x>",
        primary_pass=False,
        partial_score=0.0,
        failure_class="runtime_launch_failure",
        attempt_validity="invalid",
        native_score={
            "verifier_reward": 1.0,
            "runtime_exception": {
                "exception_type": "Err|<script>",
                "exception_message": f"failed key={secret} sk-abcdef1234567890",
            },
        },
    )
    report_md = generate_evidence_report([hostile_row])
    assert "<script>" not in report_md
    assert "&lt;script&gt;" in report_md
    assert secret not in report_md
    assert "sk-abcdef1234567890" not in report_md

    other_row = _make_record(
        run_id="run-clean",
        task_id="task|<img src=x>",
        instance_id="task|<img src=x>",
        model_id="claude-sonnet-4-5",
        runtime_id="claude-code",
        runtime_version="2.1.235",
    )
    cmp_report = compare_product_evidence([hostile_row], [other_row])
    cmp_md = render_product_comparison_markdown(cmp_report)
    assert "<img src=x>" not in cmp_md
    assert "&lt;img src=x&gt;" in cmp_md

    # Error notifier and JSON viewer scrub env secrets while preserving valid JSON and local paths.
    msg = _redacted_error_message(BenchEvalError(f"leaked {secret}\nsecond line"))
    assert secret not in msg and "\n" not in msg

    rendered_json = _format_redacted_json(
        {
            "evidence_path": str(tmp_path / "ok.jsonl"),
            "notes": f"auth {secret} and AKIAIOSFODNN7EXAMPLE",
            "Authorization": "Bearer opaque-token-123",
            "pem": "-----BEGIN PRIVATE KEY-----\nMIIEvAIBADANBg",
        },
    )
    parsed_json = json.loads(rendered_json)
    assert parsed_json["evidence_path"] == str(tmp_path / "ok.jsonl")
    assert secret not in rendered_json and "AKIAIOSFODNN7EXAMPLE" not in rendered_json
    assert "opaque-token-123" not in rendered_json and "MIIEvAIBADANBg" not in rendered_json

    bounded_json = _format_redacted_json({"blob": "x" * 2000}, max_chars=256)
    assert len(bounded_json) <= 256 and "truncated" in bounded_json

    ev_path = tmp_path / "hostile_detail.jsonl"
    manifest_path = tmp_path / "hostile_runs.jsonl"
    _write_jsonl(ev_path, [hostile_row])
    append_live_run(
        manifest_path,
        LiveRunRecord(
            run_id="run-hostile",
            host="local",
            model_id="gpt-5.2-2025-12-11",
            status="completed",
            evidence_path=str(ev_path),
            generated_at=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
        ),
    )
    detail = OperatorOperations().run_detail("run-hostile", manifest_path)
    table_rows = _evidence_table_rows(detail)
    assert secret not in table_rows[0]["task_id"]
    assert secret not in table_rows[0]["runtime_exception"]

    # Crafted disabled actions: direct invocation without passing exact preflight must fail closed.
    ops = OperatorOperations()
    req = PlanRequestDTO(
        benchmark_id="gpqa-diamond",
        slice_id="smoke",
        model_id="gpt-5.2-2025-12-11",
    )
    preview = ops.plan(req)
    with pytest.raises(BenchEvalError, match="build and review a valid plan first"):
        _assert_confirmed_launch(None, preview.fingerprint, req)
    with pytest.raises(BenchEvalError, match="passing preflight"):
        _assert_confirmed_launch(preview, None, req)
    mutated = req.model_copy(update={"model_id": "glm-5.2"})
    with pytest.raises(BenchEvalError, match="plan inputs changed"):
        _assert_confirmed_launch(preview, preview.fingerprint, mutated)

    # Catalog-only benchmark refuses start() even if forced with diagnostic=True.
    with pytest.raises(BenchEvalError, match="no wired diagnostic lifecycle"):
        ops.start(
            PlanRequestDTO(
                benchmark_id="cybergym",
                slice_id="smoke-5",
                model_id="gpt-5.2-2025-12-11",
                diagnostic=True,
            ),
            expected_fingerprint="sha256:bogus",
        )

    # Extra unknown fields on PlanRequestDTO rejected (closed DTO contract).
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        PlanRequestDTO.model_validate(
            {
                "benchmark_id": "gpqa-diamond",
                "slice_id": "smoke",
                "model_id": "gpt-5.2-2025-12-11",
                "unexpected": "evil",
            },
        )


def test_pre_moc1_raw_harbor_fallback_across_surfaces(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "pre-moc1-secret-token-4242"
    monkeypatch.setenv("BYTELLM_API_KEY", secret)
    pre_moc1_row = EvidenceRecord(
        run_id="run-20261130-081046-901020-c363eff0",
        task_id="fix-git",
        instance_id="fix-git",
        model_id="kimi-k2.7-code",
        runtime_id="claude-code",
        runtime_version="2.1.235",
        provider_id="bytellm",
        provider_config_hash="sha256:prov",
        benchmark_id="terminal-bench",
        benchmark_version="terminal-bench@2.1+data-abc",
        slice_id="smoke-5",
        adapter_id="terminal-bench-harbor",
        harness_kind="harbor",
        harness_version="harbor@0.17.1",
        backend="harbor",
        execution_profile="E2",
        primary_pass=False,
        partial_score=0.0,
        cost_usd=0.0,
        latency_sec=198.45,
        failure_class="runtime_launch_failure",
        attempt_validity="invalid",
        interpretation_label="product_comparison",
        token_usage=None,
        native_score={
            "harbor_returncode": 1,
            "environment_setup": {
                "started_at": "2026-11-30T08:10:55.640045Z",
                "finished_at": "2026-11-30T08:10:56.946659Z",
            },
            "agent_setup": {
                "started_at": "2026-11-30T08:10:56.946721Z",
                "finished_at": "2026-11-30T08:13:03.181857Z",
            },
            "agent_execution": {
                "started_at": "2026-11-30T08:13:03.182061Z",
                "finished_at": "2026-11-30T08:13:42.989274Z",
            },
            "verifier": {
                "started_at": "2026-11-30T08:13:43.506705Z",
                "finished_at": "2026-11-30T08:13:54.366383Z",
            },
            "exception_info": {
                "exception_type": "UnknownApiError",
                "exception_message": f"upstream failure key={secret}",
                "occurred_at": "2026-11-30T16:13:42.995746",
            },
            "agent_result": {
                "n_input_tokens": 159574,
                "n_cache_tokens": 129024,
                "n_output_tokens": 1510,
                "cost_usd": 0.255012,
            },
            "verifier_result": {"rewards": {"reward": 1.0}},
        },
        created_at=datetime(2026, 11, 30, 8, 13, 55, tzinfo=UTC),
    )

    diag = extract_record_diagnostics(pre_moc1_row)
    assert diag.verifier_reward == pytest.approx(1.0)
    assert diag.dual_outcome_conflict == "runtime_error_with_verifier_pass"
    assert diag.runtime_exception_type == "UnknownApiError"
    assert diag.runtime_exception_message is not None
    assert secret not in diag.runtime_exception_message
    assert set(diag.phase_timings_sec) == {
        "environment_setup",
        "agent_setup",
        "agent_execution",
        "verifier",
    }

    usage, native_cost = extract_record_token_usage(pre_moc1_row)
    assert usage == {
        "prompt_tokens": 159574,
        "completion_tokens": 1510,
        "cache_tokens": 129024,
        "total_tokens": 161084,
    }
    assert native_cost == pytest.approx(0.255012)

    cost_est = estimate_record_cost(pre_moc1_row)
    assert cost_est.basis == "provider_reported"
    assert cost_est.estimated_usd == pytest.approx(0.255012)
    assert cost_est.total_tokens == 161084

    md = generate_evidence_report([pre_moc1_row])
    assert "UnknownApiError" in md
    assert "runtime_error_with_verifier_pass" in md
    assert "161,084 total" in md
    assert "0.2550" in md and "provider_reported" in md
    assert secret not in md

    ev_path = tmp_path / "pre_moc1.jsonl"
    manifest_path = tmp_path / "runs.jsonl"
    _write_jsonl(ev_path, [pre_moc1_row])
    append_live_run(
        manifest_path,
        LiveRunRecord(
            run_id=pre_moc1_row.run_id,
            host="dev-box-cpu",
            benchmark="terminal-bench",
            slice_id="smoke-5",
            runtime="claude-code",
            model_id="kimi-k2.7-code",
            status="completed",
            evidence_path=str(ev_path),
            generated_at=datetime(2026, 11, 30, 8, 13, 55, tzinfo=UTC),
        ),
    )
    detail = OperatorOperations().run_detail(pre_moc1_row.run_id, manifest_path)
    assert detail.operational_summary is not None
    assert detail.operational_summary.dual_outcome_conflict_count == 1
    assert detail.operational_summary.estimated_cost_usd == pytest.approx(0.255012)
    assert detail.operational_summary.estimated_cost_basis == "provider_reported"
    assert detail.evidence[0].verifier_reward == pytest.approx(1.0)
    assert detail.evidence[0].token_usage == usage

    # Regression: exception_info fallback must redact before slicing at 240 chars.
    boundary_env = "tokenbound-9876543210-tail"
    monkeypatch.setenv("EXTRA_BOUNDARY_KEY", boundary_env)
    row_env = pre_moc1_row.model_copy(
        update={
            "native_score": {
                **pre_moc1_row.native_score,
                "exception_info": {
                    "exception_type": "UnknownApiError",
                    "exception_message": ("x" * 234) + " " + boundary_env,
                },
            },
        },
    )
    diag_env = extract_record_diagnostics(row_env)
    assert diag_env.runtime_exception_message is not None
    assert boundary_env[:8] not in diag_env.runtime_exception_message
    assert boundary_env[:8] not in generate_evidence_report([row_env])

    boundary_sk = "sk-proj-abcdef1234567890abcdef123456"
    row_sk = pre_moc1_row.model_copy(
        update={
            "native_score": {
                **pre_moc1_row.native_score,
                "exception_info": {
                    "exception_type": "UnknownApiError",
                    "exception_message": ("y" * 234) + " " + boundary_sk,
                },
            },
        },
    )
    diag_sk = extract_record_diagnostics(row_sk)
    assert diag_sk.runtime_exception_message is not None
    assert "sk-proj" not in diag_sk.runtime_exception_message
    assert "sk-proj" not in generate_evidence_report([row_sk])
