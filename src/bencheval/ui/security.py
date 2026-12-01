"""Loopback and per-process capability boundary for the private UI transport."""

from __future__ import annotations

import hmac
import ipaddress
from collections.abc import Awaitable, Callable, MutableMapping
from http.cookies import CookieError, SimpleCookie
from typing import cast
from urllib.parse import parse_qs

Scope = MutableMapping[str, object]
Message = MutableMapping[str, object]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
AsgiApp = Callable[[Scope, Receive, Send], Awaitable[None]]

_COOKIE_NAME = "bencheval_ui"
_PROXY_HEADER_NAMES: tuple[bytes, ...] = (
    b"forwarded",
    b"x-forwarded-for",
    b"x-forwarded-host",
    b"x-forwarded-proto",
    b"x-real-ip",
    b"via",
)
_SINGLETON_HEADER_NAMES: tuple[bytes, ...] = (
    b"host",
    b"origin",
    b"sec-fetch-site",
    b"sec-fetch-dest",
)
_BLOCKED_FETCH_DEST: frozenset[str] = frozenset(
    {"iframe", "frame", "fencedframe", "object", "embed"},
)
_SECURITY_HEADER_NAMES: frozenset[bytes] = frozenset(
    {
        b"cache-control",
        b"content-security-policy",
        b"referrer-policy",
        b"x-content-type-options",
        b"x-frame-options",
    },
)


def _collect_headers(scope: Scope) -> dict[bytes, list[bytes]]:
    raw = cast("list[tuple[bytes, bytes]]", scope.get("headers", []))
    grouped: dict[bytes, list[bytes]] = {}
    for key, value in raw:
        grouped.setdefault(bytes(key).lower(), []).append(bytes(value))
    return grouped


def _loopback_host(value: str, *, port: int) -> bool:
    return value == f"127.0.0.1:{port}"


def _decode_ascii(raw: bytes) -> str | None:
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError:
        return None


def _authorized_cookie(raw_headers: list[bytes], capability: str) -> bool:
    decoded_parts: list[str] = []
    for part in raw_headers:
        text = _decode_ascii(part)
        if text is None:
            return False
        decoded_parts.append(text)
    raw = "; ".join(decoded_parts)
    if not raw.strip():
        return False
    cap_assignments = [
        segment.strip()
        for segment in raw.split(";")
        if segment.strip().split("=", 1)[0].strip() == _COOKIE_NAME
    ]
    if len(cap_assignments) != 1:
        return False
    cookie = SimpleCookie()
    try:
        cookie.load(raw)
    except CookieError:
        return False
    value = cookie.get(_COOKIE_NAME)
    return value is not None and hmac.compare_digest(value.value, capability)


class LoopbackCapabilityMiddleware:
    """Reject non-loopback/private-transport requests before NiceGUI handles them."""

    def __init__(
        self,
        app: AsgiApp,
        *,
        capability: str,
        port: int,
        launch_capability: str | None = None,
        single_use_exchange: bool = True,
    ) -> None:
        self.app = app
        self.capability = capability
        self.launch_capability = launch_capability if launch_capability is not None else capability
        self.port = port
        self.single_use_exchange = single_use_exchange
        self._exchange_consumed = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope.get("type")
        if scope_type == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope_type not in {"http", "websocket"}:
            await self._deny(scope_type, send)
            return
        headers = _collect_headers(scope)
        if any(name in headers for name in _PROXY_HEADER_NAMES):
            await self._deny(scope_type, send)
            return
        if any(len(headers.get(name, ())) > 1 for name in _SINGLETON_HEADER_NAMES):
            await self._deny(scope_type, send)
            return

        host_vals = headers.get(b"host", [])
        host = _decode_ascii(host_vals[0]) if len(host_vals) == 1 else None
        client = scope.get("client")
        client_host = client[0] if isinstance(client, (list, tuple)) and client else ""
        try:
            client_is_loopback = ipaddress.ip_address(str(client_host)).is_loopback
        except ValueError:
            client_is_loopback = False
        if not client_is_loopback or host is None or not _loopback_host(host, port=self.port):
            await self._deny(scope_type, send)
            return

        method = str(scope.get("method") or "GET").upper()
        expected_origin = f"http://127.0.0.1:{self.port}"
        origin_vals = headers.get(b"origin")
        if origin_vals is not None:
            origin = _decode_ascii(origin_vals[0])
            if origin is None or origin != expected_origin:
                await self._deny(scope_type, send)
                return
        elif scope_type == "websocket" or (scope_type == "http" and method not in {"GET", "HEAD"}):
            await self._deny(scope_type, send)
            return

        fetch_site_vals = headers.get(b"sec-fetch-site")
        if fetch_site_vals is not None:
            fetch_site_raw = _decode_ascii(fetch_site_vals[0])
            if fetch_site_raw is None:
                await self._deny(scope_type, send)
                return
            fetch_site = fetch_site_raw.lower()
            allowed_none = scope_type == "http" and method in {"GET", "HEAD"}
            if fetch_site != "same-origin" and not (allowed_none and fetch_site == "none"):
                await self._deny(scope_type, send)
                return

        fetch_dest_vals = headers.get(b"sec-fetch-dest")
        if fetch_dest_vals is not None:
            fetch_dest_raw = _decode_ascii(fetch_dest_vals[0])
            if fetch_dest_raw is None:
                await self._deny(scope_type, send)
                return
            fetch_dest = fetch_dest_raw.lower()
            if fetch_dest in _BLOCKED_FETCH_DEST:
                await self._deny(scope_type, send)
                return

        cookie_headers = headers.get(b"cookie", [])
        if _authorized_cookie(cookie_headers, self.capability):
            await self.app(scope, receive, self._security_headers(send))
            return

        if scope_type == "http" and method == "GET" and scope.get("path") == "/":
            query_raw = _decode_ascii(bytes(scope.get("query_string", b"")))
            if query_raw is None:
                await self._deny(scope_type, send)
                return
            query = parse_qs(
                query_raw,
                keep_blank_values=True,
            )
            caps = query.get("cap", [])
            already_used = self.single_use_exchange and self._exchange_consumed
            if (
                not already_used
                and set(query.keys()) == {"cap"}
                and len(caps) == 1
                and hmac.compare_digest(caps[0], self.launch_capability)
            ):
                self._exchange_consumed = True
                body = (
                    b"<!doctype html><meta charset=utf-8>"
                    b"<title>BenchEval</title>"
                    b"<script>history.replaceState(null,'','/');location.reload()</script>"
                )
                await send(
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": [
                            (
                                b"set-cookie",
                                (
                                    f"{_COOKIE_NAME}={self.capability}; Path=/; HttpOnly; "
                                    "SameSite=Strict"
                                ).encode("ascii"),
                            ),
                            (b"cache-control", b"no-store"),
                            (
                                b"content-security-policy",
                                (
                                    b"default-src 'none'; script-src 'unsafe-inline'; "
                                    b"frame-ancestors 'none'; base-uri 'none'"
                                ),
                            ),
                            (b"content-type", b"text/html; charset=utf-8"),
                            (b"referrer-policy", b"no-referrer"),
                            (b"x-content-type-options", b"nosniff"),
                            (b"x-frame-options", b"DENY"),
                        ],
                    },
                )
                await send({"type": "http.response.body", "body": body})
                return
        await self._deny(scope_type, send)

    def _security_headers(self, send: Send) -> Send:
        async def secured(message: Message) -> None:
            if message.get("type") == "http.response.start":
                raw_headers = cast("list[tuple[bytes, bytes]]", message.get("headers", []))
                filtered = [
                    pair
                    for pair in raw_headers
                    if bytes(pair[0]).lower() not in _SECURITY_HEADER_NAMES
                ]
                filtered.extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"content-security-policy", b"frame-ancestors 'none'; base-uri 'none'"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                    ],
                )
                message["headers"] = filtered
            await send(message)

        return secured

    async def _deny(self, scope_type: object, send: Send) -> None:
        if scope_type == "websocket":
            await send({"type": "websocket.close", "code": 4403})
            return
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [(b"content-type", b"text/plain"), (b"cache-control", b"no-store")],
            },
        )
        await send({"type": "http.response.body", "body": b"Forbidden"})
