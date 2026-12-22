"""Compare every call of ``goecharger`` 0.0.16 (sync) with ``aiogoecharger``.

Both libraries talk to the same simulated charger over real HTTP. For each
call the test checks:

- the request: exactly the same bytes (path and query) arrive at the charger
- the answer: the same values (via :func:`legacy.to_legacy`)
- the state of the charger afterwards

Where the new library intentionally behaves differently, the test says so
and checks the new behaviour against the documentation of API v1.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp.test_utils import TestServer
from goecharger import GoeCharger as SyncCharger

from aiogoecharger import (
    AccessControl,
    ApiVersion,
    CableLockMode,
    GoeCharger,
    GoeChargerConnectionError,
    StopMode,
)

from .fake_charger import FakeCharger, load_fixture
from .legacy import to_legacy

V1_FIXTURES = sorted(p.name for p in (Path(__file__).parent / "fixtures" / "v1").glob("*.json"))


class Pair:
    """The old and the new client for the same charger."""

    def __init__(self, fake: FakeCharger, host: str, new: GoeCharger) -> None:
        self.fake = fake
        self.old = SyncCharger(host)
        self.new = new

    async def old_call(self, function: Callable[..., Any], *args: Any) -> tuple[str, Any]:
        self.fake.requests.clear()
        result = await asyncio.to_thread(function, *args)
        assert len(self.fake.requests) == 1
        return self.fake.requests[0], result

    async def new_call(self, call: Awaitable[Any]) -> list[str]:
        self.fake.requests.clear()
        await call
        return list(self.fake.requests)


@pytest.fixture(params=V1_FIXTURES)
async def pair(request: pytest.FixtureRequest) -> AsyncIterator[Pair]:
    fake = FakeCharger(v1_status=load_fixture(f"v1/{request.param}"))
    server = TestServer(fake.app(), host="127.0.0.1")
    await server.start_server()
    host = f"127.0.0.1:{server.port}"
    async with GoeCharger(host, api_version=ApiVersion.V1) as new:
        yield Pair(fake, host, new)
    await server.close()


async def test_status(pair: Pair) -> None:
    """``requestStatus()`` == ``async_get_status()``."""
    old_request, old_status = await pair.old_call(pair.old.requestStatus)
    pair.fake.requests.clear()
    new_status = await pair.new.async_get_status()

    assert pair.fake.requests == [old_request] == ["/status"]
    assert to_legacy(new_status) == old_status


SETTERS: list[tuple[str, tuple[Any, ...], Callable[[GoeCharger], Awaitable[None]], str]] = [
    ("setAllowCharging", (True,), lambda c: c.async_set_allow_charging(True), "alw=1"),
    ("setAllowCharging", (False,), lambda c: c.async_set_allow_charging(False), "alw=0"),
    ("setTmpMaxCurrent", (10,), lambda c: c.async_set_current(10), "amx=10"),
    ("setTmpMaxCurrent", (6,), lambda c: c.async_set_current(6), "amx=6"),
    ("setTmpMaxCurrent", (32,), lambda c: c.async_set_current(32), "amx=32"),
    ("setMaxCurrent", (16,), lambda c: c.async_set_current(16, persist=True), "amp=16"),
    ("setAbsoluteMaxCurrent", (20,), lambda c: c.async_set_absolute_max_current(20), "ama=20"),
    ("setChargeLimit", (5.5,), lambda c: c.async_set_charge_limit(5.5), "dwo=55"),
    ("setChargeLimit", (18,), lambda c: c.async_set_charge_limit(18), "dwo=180"),
    ("setChargeLimit", (0,), lambda c: c.async_set_charge_limit(0), "dwo=0"),
    ("setChargeLimit", (0,), lambda c: c.async_set_charge_limit(None), "dwo=0"),
    ("setAutoStop", (True,), lambda c: c.async_set_stop_mode(StopMode.KWH), "stp=2"),
    ("setAutoStop", (False,), lambda c: c.async_set_stop_mode(StopMode.MANUAL), "stp=0"),
    (
        "setCableLockMode",
        (SyncCharger.CableLockMode.UNLOCKCARFIRST,),
        lambda c: c.async_set_cable_lock_mode(CableLockMode.UNLOCK_CAR_FIRST),
        "ust=0",
    ),
    (
        "setCableLockMode",
        (SyncCharger.CableLockMode.AUTOMATIC,),
        lambda c: c.async_set_cable_lock_mode(CableLockMode.AUTOMATIC),
        "ust=1",
    ),
    (
        "setCableLockMode",
        (SyncCharger.CableLockMode.LOCKED,),
        lambda c: c.async_set_cable_lock_mode(CableLockMode.LOCKED),
        "ust=2",
    ),
    (
        "setAccessType",
        (SyncCharger.AccessType.FREE,),
        lambda c: c.async_set_access_control(AccessControl.OPEN),
        "ast=0",
    ),
    (
        "setAccessType",
        (SyncCharger.AccessType.RFID_APP,),
        lambda c: c.async_set_access_control(AccessControl.RFID_APP),
        "ast=1",
    ),
    (
        "setAccessType",
        (SyncCharger.AccessType.AUTO,),
        lambda c: c.async_set_access_control(AccessControl.AUTOMATIC),
        "ast=2",
    ),
    (
        "setStandbyColor",
        (0x00FFFF,),
        lambda c: c.async_set_led_colors(standby=0x00FFFF),
        "cid=65535",
    ),
    (
        "setChargingActiveColor",
        (0x0000FF,),
        lambda c: c.async_set_led_colors(charging=0x0000FF),
        "cch=255",
    ),
    (
        "setChargingFinishedColor",
        (0x00FF00,),
        lambda c: c.async_set_led_colors(finished=0x00FF00),
        "cfi=65280",
    ),
    ("setLedBrightness", (0,), lambda c: c.async_set_led_brightness(0), "lbr=0"),
    ("setLedBrightness", (255,), lambda c: c.async_set_led_brightness(255), "lbr=255"),
    ("setButtonCurrentValue", (1, 10), lambda c: c.async_set_button_current(1, 10), "al1=10"),
    ("setButtonCurrentValue", (5, 0), lambda c: c.async_set_button_current(5, 0), "al5=0"),
]


@pytest.mark.parametrize(
    ("old_name", "old_args", "new", "payload"),
    SETTERS,
    ids=[f"{s[0]}{s[1]}" for s in SETTERS],
)
async def test_setter(
    pair: Pair,
    old_name: str,
    old_args: tuple[Any, ...],
    new: Callable[[GoeCharger], Awaitable[None]],
    payload: str,
) -> None:
    """Old setter and new setter send the same request and leave the same state."""
    start = dict(pair.fake.v1_status or {})

    old_request, old_answer = await pair.old_call(getattr(pair.old, old_name), *old_args)
    old_state = dict(pair.fake.v1_status or {})

    pair.fake.v1_status = dict(start)
    new_requests = await pair.new_call(new(pair.new))
    new_state = dict(pair.fake.v1_status or {})

    assert new_requests == [old_request] == [f"/mqtt?payload={payload}"]
    assert new_state == old_state
    # The old setter returned the status from the answer; the new one does not,
    # but reading the status gives the same values.
    assert to_legacy(await pair.new.async_get_status()) == old_answer


async def test_led_auto_off_fixed(pair: Pair) -> None:
    """Intentional difference: the old library set ``r2x``, the API v1 key is ``lse``."""
    old_request, _ = await pair.old_call(pair.old.setLedAutoTurnOff, True)
    assert old_request == "/mqtt?payload=r2x=1"

    requests = await pair.new_call(pair.new.async_set_led_auto_off(True))
    assert requests == ["/mqtt?payload=lse=1"]
    assert pair.fake.v1_status is not None
    assert pair.fake.v1_status["lse"] == "1"
    assert (await pair.new.async_get_status()).led_auto_off is True


@pytest.mark.parametrize(
    ("energy", "old_payload", "new_payload", "stored"),
    [
        (0.57, "dwo=5", "dwo=6", 0.6),
        (2.29, "dwo=22", "dwo=23", 2.3),
        (7.79, "dwo=77", "dwo=78", 7.8),
    ],
)
async def test_charge_limit_rounding_fixed(
    pair: Pair, energy: float, old_payload: str, new_payload: str, stored: float
) -> None:
    """Intentional difference: the old library cut off (2.29 kWh -> 2.2), the new one rounds."""
    old_request, _ = await pair.old_call(pair.old.setChargeLimit, energy)
    assert old_request == f"/mqtt?payload={old_payload}"

    requests = await pair.new_call(pair.new.async_set_charge_limit(energy))
    assert requests == [f"/mqtt?payload={new_payload}"]
    assert (await pair.new.async_get_status()).charge_limit == stored


@pytest.mark.parametrize(
    ("old_name", "value", "new"),
    [
        ("setTmpMaxCurrent", 40, lambda c: c.async_set_current(40)),
        ("setTmpMaxCurrent", 2, lambda c: c.async_set_current(2)),
        ("setAbsoluteMaxCurrent", 33, lambda c: c.async_set_absolute_max_current(33)),
        ("setLedBrightness", 300, lambda c: c.async_set_led_brightness(300)),
        ("setChargeLimit", -1, lambda c: c.async_set_charge_limit(-1)),
    ],
)
async def test_invalid_values_rejected(
    pair: Pair, old_name: str, value: Any, new: Callable[[GoeCharger], Awaitable[None]]
) -> None:
    """Intentional difference: the old library silently clamped, the new one raises."""
    await pair.old_call(getattr(pair.old, old_name), value)

    pair.fake.requests.clear()
    with pytest.raises(ValueError, match="must be"):
        await new(pair.new)
    assert pair.fake.requests == []


async def test_unreachable() -> None:
    """Intentional difference: the old library returned zeros, the new one raises."""
    old = SyncCharger("127.0.0.1:9")
    old_status = await asyncio.to_thread(old.requestStatus)
    assert old_status["car_status"] == "unknown"

    async with GoeCharger("127.0.0.1:9", api_version=ApiVersion.V1) as new:
        with pytest.raises(GoeChargerConnectionError):
            await new.async_get_status()
