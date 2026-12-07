"""MONITOR_TOKEN gate: bearer header, ?token= query, 401 semantics."""

from __future__ import annotations


def test_no_token_configured_allows_everything(auth_off, client, sentinel):
    resp = client.get("/api/system")
    assert resp.status_code == 200
    assert resp.json()["marker"] == sentinel.system


def test_missing_token_is_401(auth_on, client, sentinel):
    resp = client.get("/api/system")
    assert resp.status_code == 401
    assert "unauthorized" in resp.json()["error"]
    assert sentinel.system not in resp.text


def test_wrong_token_is_401(auth_on, client, sentinel):
    resp = client.get(
        "/api/system", headers={"Authorization": "Bearer not-the-token"}
    )
    assert resp.status_code == 401
    assert sentinel.system not in resp.text

    resp = client.get("/api/system?token=not-the-token")
    assert resp.status_code == 401


def test_bearer_only_header_is_401(auth_on, client, sentinel):
    """"Authorization: Bearer " (empty token) must 401, never 500."""
    resp = client.get("/api/system", headers={"Authorization": "Bearer "})
    assert resp.status_code == 401
    assert sentinel.system not in resp.text


def test_bearer_header_accepted(auth_on, client, sentinel):
    resp = client.get(
        "/api/system", headers={"Authorization": f"Bearer {sentinel.token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["marker"] == sentinel.system


def test_query_token_accepted(auth_on, client, sentinel):
    """The frontend attaches ?token= to fetches (and the WebSocket URL)."""
    resp = client.get(f"/api/system?token={sentinel.token}")
    assert resp.status_code == 200
    assert resp.json()["marker"] == sentinel.system


def test_containers_route_is_gated_too(auth_on, client, sentinel):
    resp = client.get("/api/containers")
    assert resp.status_code == 401
    assert sentinel.container not in resp.text

    resp = client.get(
        "/api/containers", headers={"Authorization": f"Bearer {sentinel.token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["marker"] == sentinel.container


def test_static_dashboard_is_gated(auth_on, client, sentinel):
    """Without a token the dashboard itself must not be served."""
    resp = client.get("/")
    assert resp.status_code == 401

    resp = client.get(f"/?token={sentinel.token}")
    assert resp.status_code == 200
