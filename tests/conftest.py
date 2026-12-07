"""Shared fixtures for the auth / CORS / WebSocket regression suite.

The metric providers are stubbed with sentinel-returning functions so
that:

* tests never depend on the host (psutil readings, Docker socket), and
* every "must not leak" assertion can grep responses for the sentinel
  strings, which is far stronger than checking "the body looks empty".

MONITOR_TOKEN is monkeypatched at module scope: every consumer
(require_token, the /ws handler, _authorized) reads the module global
at request time, so patching is enough -- no app reload needed.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main as main_module

TEST_TOKEN = "test-secret-token"
SYSTEM_MARKER = "SENTINEL-SYSTEM-METRICS"
CONTAINER_MARKER = "SENTINEL-CONTAINER-STATS"


@pytest.fixture(autouse=True)
def stub_metrics(monkeypatch):
    """Replace psutil/Docker data sources with sentinel-returning stubs."""

    def fake_system():
        return {"marker": SYSTEM_MARKER, "cpu": {"percent": 42.0}}

    def fake_containers():
        return {"marker": CONTAINER_MARKER, "containers": []}

    monkeypatch.setattr(main_module.system_metrics, "get_system", fake_system)
    monkeypatch.setattr(main_module.docker_stats, "get_containers", fake_containers)


@pytest.fixture
def auth_on(monkeypatch):
    """Token gate active (deployment with MONITOR_TOKEN set)."""
    monkeypatch.setattr(main_module, "MONITOR_TOKEN", TEST_TOKEN)


@pytest.fixture
def auth_off(monkeypatch):
    """No token configured (LAN-only deployment): everything reachable."""
    monkeypatch.setattr(main_module, "MONITOR_TOKEN", "")


@pytest.fixture
def client() -> TestClient:
    return TestClient(main_module.app)


@pytest.fixture
def sentinel():
    """Values the fixtures patched into the app, for assertions below."""
    return SimpleNamespace(
        token=TEST_TOKEN,
        system=SYSTEM_MARKER,
        container=CONTAINER_MARKER,
    )
