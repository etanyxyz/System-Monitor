"""CORS behavior: preflight handling, headers on 401s, OPTIONS gating.

These tests pin the middleware stack order (CORSMiddleware outermost):
regressions like reordering the stack or adding allow_credentials=True
must fail here, not in a browser.
"""

from __future__ import annotations

HA_ORIGIN = "https://homeassistant.local:8123"
PREFLIGHT_HEADERS = {
    "Origin": HA_ORIGIN,
    "Access-Control-Request-Method": "GET",
    "Access-Control-Request-Headers": "authorization",
}


def test_preflight_passes_without_token_and_leaks_nothing(auth_on, client, sentinel):
    """A credential-less CORS preflight is answered even with the gate on."""
    resp = client.options("/api/system", headers=PREFLIGHT_HEADERS)
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "*"
    assert "GET" in resp.headers["access-control-allow-methods"]
    assert "authorization" in resp.headers["access-control-allow-headers"].lower()
    # The answer must carry no application data.
    assert resp.content == b"" or sentinel.system not in resp.text


def test_no_credentials_header_with_wildcard_origin(auth_on, client):
    """ACAO:* + Allow-Credentials:true is spec-invalid; browsers reject it."""
    resp = client.options("/api/system", headers=PREFLIGHT_HEADERS)
    assert resp.headers.get("access-control-allow-credentials") is None


def test_preflight_for_disallowed_method_is_rejected(auth_on, client):
    resp = client.options(
        "/api/system",
        headers={
            "Origin": HA_ORIGIN,
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 400


def test_simple_cors_get_carries_allow_origin(auth_on, client, sentinel):
    """Real cross-origin GET (preflight already granted) gets ACAO + data."""
    resp = client.get(
        "/api/system",
        headers={"Origin": HA_ORIGIN, "Authorization": f"Bearer {sentinel.token}"},
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "*"
    assert resp.json()["marker"] == sentinel.system


def test_401_from_cross_origin_carries_cors_headers(auth_on, client, sentinel):
    """CORSMiddleware must be OUTERMOST so the browser can read the 401.

    If the middleware order regresses (token gate outside CORS), the
    browser sees an opaque network error instead of 401 and the HA card
    cannot show a useful message. This test is the guard for that.
    """
    resp = client.get(
        "/api/system",
        headers={"Origin": HA_ORIGIN, "Authorization": "Bearer wrong"},
    )
    assert resp.status_code == 401
    assert resp.headers["access-control-allow-origin"] == "*"
    assert sentinel.system not in resp.text


def test_plain_options_without_token_is_gated(auth_on, client, sentinel):
    """Non-preflight OPTIONS (no Access-Control-Request-Method) needs a token.

    Guards the static mount: an anonymous OPTIONS / must not serve
    dashboard files.
    """
    resp = client.options("/api/system")
    assert resp.status_code == 401
    assert sentinel.system not in resp.text

    resp = client.options("/")
    assert resp.status_code == 401
    assert "html" not in resp.text.lower()


def test_plain_options_with_token_carries_no_metrics(auth_on, client, sentinel):
    """Token-gated OPTIONS passes the gate but no route serves data."""
    resp = client.options(
        "/api/system", headers={"Authorization": f"Bearer {sentinel.token}"}
    )
    # No GET-only route matches OPTIONS and the static mount has no such
    # file: 404/405 are both fine as long as no metrics leak.
    assert resp.status_code in (404, 405)
    assert sentinel.system not in resp.text
