"""A simulated go-eCharger with the local HTTP API v1 and v2.

It behaves as described in the documentation of go-e:

- v1 (https://github.com/goecharger/go-eCharger-API-v1): ``GET /status``
  returns the status, all values as strings. ``GET /mqtt?payload=<key>=<value>``
  sets the value and returns the full status. ``amx`` is also returned as
  ``amp``. Unknown or read only keys are not changed.
- v2 (https://github.com/goecharger/go-eCharger-API-v2): ``GET /api/status``
  with optional ``?filter=a,b``; ``GET /api/set?<key>=<json>`` answers
  ``{"<key>": true}`` or an error text per key.

Every request is recorded exactly as it arrived (``path_qs``, not decoded),
so that the requests of two clients can be compared byte by byte.
"""

from __future__ import annotations

import asyncio
import copy
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

from aiohttp import web

V1_WRITABLE = frozenset(
    {
        "amp", "amx", "ast", "alw", "stp", "dwo", "wss", "wke", "wen", "tof", "tds",
        "lbr", "aho", "afi", "ama", "al1", "al2", "al3", "al4", "al5", "cid", "cch",
        "cfi", "lse", "ust", "wak", "r1x", "dto", "nmo",
        "rna", "rnm", "rne", "rn4", "rn5", "rn6", "rn7", "rn8", "rn9", "rn1",
    }
)  # fmt: skip

V2_WRITABLE = frozenset(
    {
        "frc",
        "amp",
        "ama",
        "acs",
        "ust",
        "dwo",
        "lbr",
        "fna",
        "psm",
        "rst",
        "lmo",
        "awp",
        "fup",
        "fst",
        "att",
        "ate",
        "trx",
        "lse",
        "cid",
        "cch",
        "cfi",
        "clp",
    }
)


@dataclass
class FakeCharger:
    """State of the simulated charger."""

    v1_status: dict[str, Any] | None = None
    v2_status: dict[str, Any] | None = None
    v1_enabled: bool = True
    v2_enabled: bool = True
    v2_filter: bool = True
    """Firmware 051.4 and newer understand ``?filter=a,b``."""
    v1_reject: frozenset[str] = frozenset()
    """Keys that the v1 API ignores (value stays unchanged)."""
    requests: list[str] = field(default_factory=list)
    reboots: int = 0
    responses: dict[str, tuple[int, str]] = field(default_factory=dict)
    """Fixed answers (HTTP status, body) per path, e.g. for broken firmwares."""
    delay: float = 0.0
    """Seconds to wait before answering."""

    def app(self) -> web.Application:
        """Return the aiohttp application."""
        app = web.Application()
        app.router.add_get("/status", self._v1_status)
        app.router.add_get("/mqtt", self._v1_set)
        app.router.add_get("/api/status", self._v2_get_status)
        app.router.add_get("/api/set", self._v2_set)
        app.middlewares.append(self._record)
        return app

    @web.middleware
    async def _record(self, request: web.Request, handler: Any) -> web.StreamResponse:
        self.requests.append(request.raw_path)
        if self.delay:
            await asyncio.sleep(self.delay)
        if request.path in self.responses:
            status, body = self.responses[request.path]
            return web.Response(status=status, text=body, content_type="application/json")
        return await handler(request)

    # --- v1 ---

    def _v1(self) -> dict[str, Any]:
        if not self.v1_enabled or self.v1_status is None:
            raise web.HTTPNotFound
        return self.v1_status

    async def _v1_status(self, _request: web.Request) -> web.Response:
        return web.json_response(self._v1())

    async def _v1_set(self, request: web.Request) -> web.Response:
        status = self._v1()
        # The raw query is "payload=<key>=<value>"
        query = request.raw_path.split("?", 1)[1]
        assert query.startswith("payload=")
        key, _, value = unquote(query.removeprefix("payload=")).partition("=")
        if key in V1_WRITABLE and key not in self.v1_reject:
            status[key] = value
            if key == "amx":
                status["amp"] = value
        return web.json_response(status)

    # --- v2 ---

    def _v2(self) -> dict[str, Any]:
        if not self.v2_enabled or self.v2_status is None:
            raise web.HTTPNotFound
        return self.v2_status

    async def _v2_get_status(self, request: web.Request) -> web.Response:
        status = self._v2()
        keys = request.query.get("filter")
        if keys is None:
            return web.json_response(status)
        if not self.v2_filter:
            # Old firmwares expect a JSON array and answer nothing useful
            return web.json_response({})
        return web.json_response({key: status[key] for key in keys.split(",") if key in status})

    async def _v2_set(self, request: web.Request) -> web.Response:
        status = self._v2()
        result: dict[str, Any] = {}
        for key, text in request.query.items():
            try:
                value = json.loads(text)
            except ValueError:
                result[key] = "invalid json"
                continue
            if key not in V2_WRITABLE:
                result[key] = "key not found or not writable"
                continue
            if key == "rst":
                self.reboots += 1
            else:
                status[key] = value
            result[key] = True
        return web.json_response(result)


def load_fixture(name: str) -> dict[str, Any]:
    """Return the status of a fixture file (without ``_meta``)."""
    from pathlib import Path  # noqa: PLC0415

    data = json.loads((Path(__file__).parent / "fixtures" / name).read_text())
    return copy.deepcopy(data.get("status", data))
