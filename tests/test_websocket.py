"""WebSocket /ws: handshake rejection (HTTP 401) and authorized feed.

Driven at the raw ASGI level instead of TestClient.websocket_connect:
that pins the exact protocol messages (a denial is a
``websocket.http.response.start`` with status 401, which uvicorn turns
into a real HTTP answer to the upgrade request) and is stable across
starlette versions, whose TestClient denial-response handling has
changed over time.
"""

from __future__ import annotations

import asyncio
import json
import time

from app import main as main_module


def _scope(query: str = "") -> dict:
    return {
        "type": "websocket",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "extensions": {"websocket.http.response": {}},  # what uvicorn advertises
        "http_version": "1.1",
        "scheme": "ws",
        "path": "/ws",
        "raw_path": b"/ws",
        "query_string": query.encode(),
        "root_path": "",
        "headers": [
            (b"host", b"testserver"),
            (b"upgrade", b"websocket"),
            (b"connection", b"upgrade"),
            (b"sec-websocket-key", b"dGVzdGluZw=="),
            (b"sec-websocket-version", b"13"),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
        "subprotocols": [],
    }


async def _handshake(query: str, want_events: int) -> list[dict]:
    """Run the app against a websocket scope; collect sends.

    receive() answers the initial websocket.connect, then blocks forever,
    so the handler either denies outright or accepts and pushes exactly
    one snapshot before the task is cancelled.
    """
    events: list[dict] = []
    connected = False

    async def receive():
        nonlocal connected
        if not connected:
            connected = True
            return {"type": "websocket.connect"}
        await asyncio.Event().wait()  # never delivers; caller cancels the task
        raise AssertionError("unreachable")

    async def send(message):
        events.append(message)

    task = asyncio.create_task(main_module.app(_scope(query), receive, send))
    try:
        deadline = time.monotonic() + 10
        while len(events) < want_events and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
        assert len(events) >= want_events, f"only got: {events}"
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    return events


def test_ws_denies_missing_token_with_http_401(auth_on):
    events = asyncio.run(_handshake("", want_events=2))
    types = [e["type"] for e in events]
    assert types == [
        "websocket.http.response.start",
        "websocket.http.response.body",
    ]
    assert events[0]["status"] == 401
    assert dict(events[0]["headers"])[b"www-authenticate"] == b"Bearer"
    # No data ever flows on a rejected handshake.
    assert "websocket.accept" not in types
    assert not any(t.startswith("websocket.send") for t in types)


def test_ws_denies_wrong_token(auth_on):
    events = asyncio.run(_handshake("token=wrong", want_events=1))
    assert events[0]["type"] == "websocket.http.response.start"
    assert events[0]["status"] == 401


def test_ws_accepts_valid_query_token_and_pushes_snapshot(auth_on, sentinel):
    events = asyncio.run(_handshake(f"token={sentinel.token}", want_events=2))
    assert events[0]["type"] == "websocket.accept"
    assert events[1]["type"] == "websocket.send"
    payload = json.loads(events[1]["text"])
    # tick 0 refreshes containers too (CONTAINER_REFRESH_EVERY == 4).
    assert payload["system"]["marker"] == sentinel.system
    assert payload["containers"]["marker"] == sentinel.container


def test_ws_open_when_no_token_configured(auth_off, sentinel):
    events = asyncio.run(_handshake("", want_events=2))
    assert events[0]["type"] == "websocket.accept"
    payload = json.loads(events[1]["text"])
    assert payload["system"]["marker"] == sentinel.system
