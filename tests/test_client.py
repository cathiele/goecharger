"""Tests of the client against the simulated charger (API v1 and v2)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import time
from typing import Any

import aiohttp
import pytest

from aiogoecharger import (
    AccessControl,
    ApiVersion,
    CableLockMode,
    ForceState,
    GoeCharger,
    GoeChargerConnectionError,
    GoeChargerNotSupportedError,
    GoeChargerResponseError,
    GoeChargerSetError,
    LogicMode,
    PhaseMode,
    StopMode,
)

from .fake_charger import FakeCharger, load_fixture

Serve = Callable[[FakeCharger], Any]


# --- host and session ---


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("192.168.1.5", "192.168.1.5"),
        (" 192.168.1.5 ", "192.168.1.5"),
        ("192.168.1.5:8080", "192.168.1.5:8080"),
        ("http://go-echarger.local/", "go-echarger.local"),
        ("go-echarger.local", "go-echarger.local"),
    ],
)
def test_host(host: str, expected: str) -> None:
    assert GoeCharger(host).host == expected


@pytest.mark.parametrize("host", ["", "  ", "http://"])
def test_invalid_host(host: str) -> None:
    with pytest.raises(ValueError, match="host"):
        GoeCharger(host)


async def test_own_session_closed(fake: FakeCharger, serve: Serve) -> None:
    charger = GoeCharger(await serve(fake))
    await charger.async_get_status()
    session = charger._session
    assert session is not None
    await charger.close()
    assert session.closed
    await charger.close()  # twice is fine


async def test_external_session_not_closed(fake: FakeCharger, serve: Serve) -> None:
    host = await serve(fake)
    async with aiohttp.ClientSession() as session:
        async with GoeCharger(host, session=session) as charger:
            await charger.async_get_status()
        assert not session.closed


# --- detection ---


async def test_detect_v2(fake: FakeCharger, serve: Serve) -> None:
    charger = GoeCharger(await serve(fake))
    assert charger.api_version is None
    info = await charger.async_detect()
    assert info.api_version is ApiVersion.V2
    assert info.serial_number == "000000"
    assert info.firmware == "60.6"
    assert info.model == "go-eCharger"
    assert info.variant == 22
    assert info.friendly_name == "go-eCharger"
    assert charger.api_version is ApiVersion.V2
    assert fake.requests == ["/api/status?filter=sse,fwv,typ,var,fna,car"]
    await charger.close()


async def test_detect_v1_when_v2_disabled(fake: FakeCharger, serve: Serve) -> None:
    fake.v2_enabled = False
    charger = GoeCharger(await serve(fake))
    info = await charger.async_detect()
    assert info.api_version is ApiVersion.V1
    assert info.serial_number == "000000"
    assert info.firmware == "60.6"
    assert info.model is None
    assert fake.requests == ["/api/status?filter=sse,fwv,typ,var,fna,car", "/status"]
    await charger.close()


async def test_detect_v2_old_firmware_without_filter(serve: Serve) -> None:
    fake = FakeCharger(v2_status=load_fixture("v2/synthetic_fw051.3_cards.json"), v2_filter=False)
    async with GoeCharger(await serve(fake)) as charger:
        info = await charger.async_detect()
        assert info.api_version is ApiVersion.V2
        assert info.firmware == "051.3"
        # Old firmware: the full status, no filter
        fake.requests.clear()
        status = await charger.async_get_status()
        assert fake.requests == ["/api/status"]
        assert status.energy_by_card == (12.345, 0.0)
        assert status.phase_mode is None


async def test_detect_controller(serve: Serve) -> None:
    fake = FakeCharger(v2_status={"sse": "000001", "fwv": "1.0", "typ": "go-eController"})
    async with GoeCharger(await serve(fake)) as charger:
        with pytest.raises(GoeChargerNotSupportedError, match="not a go-eCharger"):
            await charger.async_detect()


async def test_detect_nothing(serve: Serve) -> None:
    fake = FakeCharger()
    async with GoeCharger(await serve(fake)) as charger:
        with pytest.raises(GoeChargerResponseError, match="HTTP 404"):
            await charger.async_detect()


async def test_detect_v1_not_a_charger(serve: Serve) -> None:
    fake = FakeCharger(v1_status={"hello": "world"})
    async with GoeCharger(await serve(fake)) as charger:
        with pytest.raises(GoeChargerResponseError, match="not the status"):
            await charger.async_detect()


async def test_detect_v2_not_json_then_v1(fake: FakeCharger, serve: Serve) -> None:
    """Old firmwares answer /api/status with a web page."""
    fake.responses["/api/status"] = (200, "<html></html>")
    async with GoeCharger(await serve(fake)) as charger:
        assert (await charger.async_detect()).api_version is ApiVersion.V1


async def test_detect_on_first_request(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake)) as charger:
        status = await charger.async_get_status()
    assert status.api_version is ApiVersion.V2
    assert fake.requests[0].startswith("/api/status?filter=sse,")
    assert fake.requests[1].startswith("/api/status?filter=sse,fwv,typ,var,fna,oem,car,")


# --- errors ---


async def test_connection_error() -> None:
    async with GoeCharger("127.0.0.1:9", api_version=ApiVersion.V1) as charger:
        with pytest.raises(GoeChargerConnectionError, match="Cannot connect"):
            await charger.async_get_status()


async def test_timeout(fake: FakeCharger, serve: Serve) -> None:
    fake.delay = 1
    host = await serve(fake)
    async with GoeCharger(host, api_version=ApiVersion.V1, request_timeout=0.05) as charger:
        with pytest.raises(GoeChargerConnectionError, match="Timeout"):
            await charger.async_get_status()


@pytest.mark.parametrize("body", ["<html>no api</html>", ""])
async def test_not_json(fake: FakeCharger, serve: Serve, body: str) -> None:
    fake.responses["/status"] = (200, body)
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(GoeChargerResponseError, match="JSON"):
            await charger.async_get_status()


async def test_not_an_object(fake: FakeCharger, serve: Serve) -> None:
    fake.responses["/status"] = (200, "[1, 2]")
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(GoeChargerResponseError, match="object"):
            await charger.async_get_status()


async def test_http_error(fake: FakeCharger, serve: Serve) -> None:
    fake.responses["/status"] = (500, "{}")
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(GoeChargerResponseError, match="HTTP 500"):
            await charger.async_get_status()


# --- status ---


async def test_raw_status_v1(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        assert await charger.async_get_raw_status(["car"]) == fake.v1_status
    assert fake.requests == ["/status"]


async def test_raw_status_v2(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        # Firmware not known yet: no filter
        assert await charger.async_get_raw_status(["car", "amp"]) == fake.v2_status
        assert await charger.async_get_raw_status(["car", "amp"]) == {"car": 2, "amp": 10}
        assert await charger.async_get_raw_status() == fake.v2_status
    assert fake.requests == ["/api/status", "/api/status?filter=car,amp", "/api/status"]


# --- set v1 ---


async def test_set_v1_rejected(fake: FakeCharger, serve: Serve) -> None:
    fake.v1_reject = frozenset({"ust"})
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(
            GoeChargerSetError, match="'ust' failed: the charger kept the value '0'"
        ):
            await charger.async_set_cable_lock_mode(CableLockMode.LOCKED)


async def test_set_v1_alw_changed_by_logic(fake: FakeCharger, serve: Serve) -> None:
    """``alw`` may be changed right away by the charger (e.g. energy limit reached)."""
    fake.v1_reject = frozenset({"alw"})
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        await charger.async_set_allow_charging(False)


async def test_set_v1_raw(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        await charger.async_set_raw({})
        await charger.async_set_raw({"wss": "my home", "wen": True, "tof": 102})
        with pytest.raises(TypeError, match="int or str"):
            await charger.async_set_raw({"dwo": 1.5})
        with pytest.raises(TypeError, match="int or str"):
            await charger.async_set_raw({"dwo": None})
    assert fake.requests == [
        "/mqtt?payload=wss=my%20home",
        "/mqtt?payload=wen=1",
        "/mqtt?payload=tof=102",
    ]
    assert fake.v1_status is not None
    assert fake.v1_status["wss"] == "my home"


async def test_led_colors_v1(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        await charger.async_set_led_colors(standby=1, charging=2, finished=3)
        await charger.async_set_led_colors()
        with pytest.raises(ValueError, match="color"):
            await charger.async_set_led_colors(standby=0x1000000)
    assert fake.requests == [
        "/mqtt?payload=cid=1",
        "/mqtt?payload=cch=2",
        "/mqtt?payload=cfi=3",
    ]


@pytest.mark.parametrize(("step", "current"), [(0, 10), (6, 10), (1, 5), (1, 33)])
async def test_button_current_invalid(step: int, current: int) -> None:
    async with GoeCharger("charger", api_version=ApiVersion.V1) as charger:
        with pytest.raises(ValueError, match="must be"):
            await charger.async_set_button_current(step, current)


@pytest.mark.parametrize("current", [10.0, True, "10"])
async def test_current_type(current: Any) -> None:
    async with GoeCharger("charger", api_version=ApiVersion.V1) as charger:
        with pytest.raises(TypeError, match="int"):
            await charger.async_set_current(current)


@pytest.mark.parametrize("energy", [float("nan"), float("inf"), 6553.6])
async def test_charge_limit_invalid_v1(energy: float) -> None:
    async with GoeCharger("charger", api_version=ApiVersion.V1) as charger:
        with pytest.raises(ValueError, match="energy must be"):
            await charger.async_set_charge_limit(energy)


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.async_set_force_state(ForceState.ON),
        lambda c: c.async_set_phase_mode(PhaseMode.ONE),
        lambda c: c.async_reboot(),
        lambda c: c.async_set_logic_mode(LogicMode.ECO),
        lambda c: c.async_set_eco_max_price(10),
        lambda c: c.async_set_use_pv_surplus(True),
        lambda c: c.async_set_pv_starting_power(1400),
        lambda c: c.async_set_next_trip_time(time(7, 30)),
        lambda c: c.async_set_next_trip_energy(20),
    ],
)
async def test_v2_only(fake: FakeCharger, serve: Serve, call: Callable[[GoeCharger], Any]) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(GoeChargerNotSupportedError, match="needs API v2"):
            await call(charger)
    assert fake.requests == []


# --- set v2 ---


V2_SETTERS = [
    (lambda c: c.async_set_allow_charging(True), "frc=0", {"frc": 0}),
    (lambda c: c.async_set_allow_charging(False), "frc=1", {"frc": 1}),
    (lambda c: c.async_set_force_state(ForceState.ON), "frc=2", {"frc": 2}),
    (lambda c: c.async_set_current(16), "amp=16", {"amp": 16}),
    (lambda c: c.async_set_current(16, persist=True), "amp=16", {"amp": 16}),
    (lambda c: c.async_set_absolute_max_current(16), "ama=16", {"ama": 16}),
    (lambda c: c.async_set_charge_limit(5.5), "dwo=5500.0", {"dwo": 5500.0}),
    (lambda c: c.async_set_charge_limit(0.0123), "dwo=12.3", {"dwo": 12.3}),
    (lambda c: c.async_set_charge_limit(None), "dwo=null", {"dwo": None}),
    (lambda c: c.async_set_charge_limit(0), "dwo=null", {"dwo": None}),
    (lambda c: c.async_set_cable_lock_mode(CableLockMode.LOCKED), "ust=2", {"ust": 2}),
    (lambda c: c.async_set_access_control(AccessControl.OPEN), "acs=0", {"acs": 0}),
    (lambda c: c.async_set_access_control(AccessControl.RFID_APP), "acs=1", {"acs": 1}),
    (lambda c: c.async_set_led_brightness(10), "lbr=10", {"lbr": 10}),
    (lambda c: c.async_set_led_auto_off(True), "lse=true", {"lse": True}),
    (lambda c: c.async_set_led_auto_off(False), "lse=false", {"lse": False}),
    (
        lambda c: c.async_set_led_colors(standby=0x0000FF, charging=0x00FFFF, finished=0x00FF00),
        "cid=%22%230000FF%22&cch=%22%2300FFFF%22&cfi=%22%2300FF00%22",
        {"cid": "#0000FF", "cch": "#00FFFF", "cfi": "#00FF00"},
    ),
    (lambda c: c.async_set_phase_mode(PhaseMode.AUTO), "psm=0", {"psm": 0}),
    (lambda c: c.async_set_phase_mode(PhaseMode.ONE), "psm=1", {"psm": 1}),
    (lambda c: c.async_set_phase_mode(PhaseMode.THREE), "psm=2", {"psm": 2}),
    (lambda c: c.async_set_logic_mode(LogicMode.DEFAULT), "lmo=3", {"lmo": 3}),
    (lambda c: c.async_set_logic_mode(LogicMode.ECO), "lmo=4", {"lmo": 4}),
    (lambda c: c.async_set_logic_mode(LogicMode.NEXT_TRIP), "lmo=5", {"lmo": 5}),
    (lambda c: c.async_set_eco_max_price(12.5), "awp=12.5", {"awp": 12.5}),
    (lambda c: c.async_set_eco_max_price(-2), "awp=-2.0", {"awp": -2.0}),
    (lambda c: c.async_set_use_pv_surplus(True), "fup=true", {"fup": True}),
    (lambda c: c.async_set_use_pv_surplus(False), "fup=false", {"fup": False}),
    (lambda c: c.async_set_pv_starting_power(2000), "fst=2000.0", {"fst": 2000.0}),
    (lambda c: c.async_set_next_trip_time(time(7, 30)), "att=27000", {"att": 27000}),
    (lambda c: c.async_set_next_trip_time(time(23, 59, 59)), "att=86399", {"att": 86399}),
    (lambda c: c.async_set_next_trip_energy(18.5), "ate=18500", {"ate": 18500}),
    (lambda c: c.async_set_next_trip_energy(0), "ate=0", {"ate": 0}),
    (lambda c: c.async_set_raw({"fna": 'my "charger"'}), "fna=%22my%20%5C%22charger%5C%22%22", {}),
    (
        lambda c: c.async_set_raw({"amp": 8, "frc": 2}),
        "amp=8&frc=2",
        {"amp": 8, "frc": 2},
    ),
]


@pytest.mark.parametrize(("call", "query", "state"), V2_SETTERS)
async def test_set_v2(
    fake: FakeCharger,
    serve: Serve,
    call: Callable[[GoeCharger], Any],
    query: str,
    state: dict[str, Any],
) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await call(charger)
    assert fake.requests == [f"/api/set?{query}"]
    assert fake.v2_status is not None
    for key, value in state.items():
        assert fake.v2_status[key] == value


async def test_set_v2_name_with_quotes(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_set_raw({"fna": 'my "charger"'})
        assert (await charger.async_get_status()).friendly_name == 'my "charger"'


async def test_led_colors_empty(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_set_led_colors()
    assert fake.requests == []


async def test_button_current_v2(serve: Serve) -> None:
    """API v2 keeps all levels in "clp": read the list, change one level, write it."""
    fake = FakeCharger(v2_status=load_fixture("v2/v4_fw60.6_connected.json"))
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_set_button_current(3, 0)
        status = await charger.async_get_status()
    assert fake.requests[:2] == ["/api/status", "/api/set?clp=%5B6%2C10%2C0%2C14%2C16%5D"]
    assert status.button_currents == (6, 10, 0, 14, 16)


async def test_button_current_v2_missing(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(GoeChargerNotSupportedError, match="clp"):
            await charger.async_set_button_current(1, 10)


async def test_reboot_v2(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_reboot()
    assert fake.requests == ["/api/set?rst=1"]
    assert fake.reboots == 1


async def test_set_v2_rejected(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(GoeChargerSetError, match="'eto' failed: key not found"):
            await charger.async_set_raw({"eto": 1})


async def test_set_v2_no_answer(fake: FakeCharger, serve: Serve) -> None:
    fake.responses["/api/set"] = (200, "{}")
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(GoeChargerSetError, match="no answer"):
            await charger.async_set_current(6)


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda c: c.async_set_stop_mode(StopMode.KWH), "set a charge limit"),
        (lambda c: c.async_set_access_control(AccessControl.AUTOMATIC), "needs API v1"),
    ],
)
async def test_v1_only(
    fake: FakeCharger, serve: Serve, call: Callable[[GoeCharger], Any], message: str
) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(GoeChargerNotSupportedError, match=message):
            await call(charger)
    assert fake.requests == []


async def test_v2_round_trip(fake: FakeCharger, serve: Serve) -> None:
    """Values set with the client are read back the same."""
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_set_force_state(ForceState.ON)
        await charger.async_set_current(12)
        await charger.async_set_charge_limit(7.5)
        await charger.async_set_cable_lock_mode(CableLockMode.AUTOMATIC)
        await charger.async_set_access_control(AccessControl.RFID_APP)
        await charger.async_set_phase_mode(PhaseMode.ONE)
        status = await charger.async_get_status()
    assert status.force_state is ForceState.ON
    assert status.current == 12
    assert status.charge_limit == 7.5
    assert status.cable_lock_mode is CableLockMode.AUTOMATIC
    assert status.access_control is AccessControl.RFID_APP
    assert status.phase_mode is PhaseMode.ONE


async def test_v2_stop_mode_manual(fake: FakeCharger, serve: Serve) -> None:
    """API v2: manual stop mode removes the charge limit."""
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        await charger.async_set_charge_limit(7.5)
        assert (await charger.async_get_status()).stop_mode is StopMode.KWH
        await charger.async_set_stop_mode(StopMode.MANUAL)
        status = await charger.async_get_status()
    assert status.stop_mode is StopMode.MANUAL
    assert status.charge_limit is None


async def test_v1_round_trip(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        await charger.async_set_current(12)
        await charger.async_set_charge_limit(7.5)
        await charger.async_set_stop_mode(StopMode.KWH)
        await charger.async_set_cable_lock_mode(CableLockMode.LOCKED)
        await charger.async_set_access_control(AccessControl.AUTOMATIC)
        await charger.async_set_led_auto_off(True)
        await charger.async_set_button_current(2, 16)
        status = await charger.async_get_status()
    assert status.current == 12
    assert status.charge_limit == 7.5
    assert status.stop_mode is StopMode.KWH
    assert status.cable_lock_mode is CableLockMode.LOCKED
    assert status.access_control is AccessControl.AUTOMATIC
    assert status.led_auto_off is True
    assert status.button_currents[1] == 16


async def test_next_trip_time_needs_time(fake: FakeCharger, serve: Serve) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(TypeError, match=r"departure must be a datetime\.time"):
            await charger.async_set_next_trip_time("07:30")  # type: ignore[arg-type]
    assert fake.requests == []


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda c: c.async_set_eco_max_price(float("nan")), "price must be a finite"),
        (lambda c: c.async_set_pv_starting_power(float("inf")), "power must be a finite"),
        (lambda c: c.async_set_pv_starting_power(-1), "power must be at least 0"),
        (lambda c: c.async_set_next_trip_energy(float("nan")), "energy must be a finite"),
        (lambda c: c.async_set_next_trip_energy(-1), "energy must be at least 0"),
    ],
)
async def test_v2_settings_invalid(
    fake: FakeCharger, serve: Serve, call: Callable[[GoeCharger], Any], message: str
) -> None:
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V2) as charger:
        with pytest.raises(ValueError, match=message):
            await call(charger)


# --- requests of the API v1 (same as the old library goecharger) ---

V1_SETTERS = [
    (lambda c: c.async_set_allow_charging(True), "alw=1"),
    (lambda c: c.async_set_allow_charging(False), "alw=0"),
    (lambda c: c.async_set_current(10), "amx=10"),
    (lambda c: c.async_set_current(6), "amx=6"),
    (lambda c: c.async_set_current(32), "amx=32"),
    (lambda c: c.async_set_current(16, persist=True), "amp=16"),
    (lambda c: c.async_set_absolute_max_current(20), "ama=20"),
    (lambda c: c.async_set_charge_limit(5.5), "dwo=55"),
    (lambda c: c.async_set_charge_limit(18), "dwo=180"),
    (lambda c: c.async_set_charge_limit(0), "dwo=0"),
    (lambda c: c.async_set_charge_limit(None), "dwo=0"),
    # Rounded to 0.1 kWh (the old library cut off: 2.29 kWh became 2.2)
    (lambda c: c.async_set_charge_limit(0.57), "dwo=6"),
    (lambda c: c.async_set_charge_limit(2.29), "dwo=23"),
    (lambda c: c.async_set_stop_mode(StopMode.KWH), "stp=2"),
    (lambda c: c.async_set_stop_mode(StopMode.MANUAL), "stp=0"),
    (lambda c: c.async_set_cable_lock_mode(CableLockMode.UNLOCK_CAR_FIRST), "ust=0"),
    (lambda c: c.async_set_cable_lock_mode(CableLockMode.AUTOMATIC), "ust=1"),
    (lambda c: c.async_set_cable_lock_mode(CableLockMode.LOCKED), "ust=2"),
    (lambda c: c.async_set_access_control(AccessControl.OPEN), "ast=0"),
    (lambda c: c.async_set_access_control(AccessControl.RFID_APP), "ast=1"),
    (lambda c: c.async_set_access_control(AccessControl.AUTOMATIC), "ast=2"),
    (lambda c: c.async_set_led_colors(standby=0x00FFFF), "cid=65535"),
    (lambda c: c.async_set_led_colors(charging=0x0000FF), "cch=255"),
    (lambda c: c.async_set_led_colors(finished=0x00FF00), "cfi=65280"),
    (lambda c: c.async_set_led_brightness(0), "lbr=0"),
    (lambda c: c.async_set_led_brightness(255), "lbr=255"),
    # The old library sent r2x, which is not an API v1 key
    (lambda c: c.async_set_led_auto_off(True), "lse=1"),
    (lambda c: c.async_set_button_current(1, 10), "al1=10"),
    (lambda c: c.async_set_button_current(5, 0), "al5=0"),
]


@pytest.mark.parametrize(("call", "payload"), V1_SETTERS)
async def test_v1_request(
    fake: FakeCharger, serve: Serve, call: Callable[[GoeCharger], Any], payload: str
) -> None:
    """Each setter sends exactly this request with the API v1."""
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        await call(charger)
    assert fake.requests == [f"/mqtt?payload={payload}"]


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.async_set_current(40),
        lambda c: c.async_set_current(2),
        lambda c: c.async_set_absolute_max_current(33),
        lambda c: c.async_set_led_brightness(300),
        lambda c: c.async_set_led_brightness(-1),
        lambda c: c.async_set_charge_limit(-1),
    ],
)
async def test_v1_invalid_values(
    fake: FakeCharger, serve: Serve, call: Callable[[GoeCharger], Any]
) -> None:
    """Values out of range raise ValueError and send nothing (the old library clamped)."""
    async with GoeCharger(await serve(fake), api_version=ApiVersion.V1) as charger:
        with pytest.raises(ValueError, match="must be"):
            await call(charger)
    assert fake.requests == []
