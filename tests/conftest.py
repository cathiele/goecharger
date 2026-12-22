"""Fixtures for the tests."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from aiohttp.test_utils import TestServer

from .fake_charger import FakeCharger, load_fixture


@pytest.fixture
def fake() -> FakeCharger:
    """Return a charger with API v1 and v2 enabled."""
    return FakeCharger(
        v1_status=load_fixture("v1/v3_fw60.6_charging.json"),
        v2_status=load_fixture("v2/synthetic_fw60.6_charging.json"),
    )


@pytest.fixture
async def serve() -> AsyncIterator[Callable[[FakeCharger], Any]]:
    """Start a simulated charger and return its host."""
    servers: list[TestServer] = []

    async def _serve(fake: FakeCharger) -> str:
        server = TestServer(fake.app(), host="127.0.0.1")
        await server.start_server()
        servers.append(server)
        return f"127.0.0.1:{server.port}"

    yield _serve
    for server in servers:
        await server.close()
