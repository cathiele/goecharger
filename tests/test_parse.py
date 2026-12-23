"""Tests of the conversion of the status (units and values as documented by go-e)."""

from __future__ import annotations

import math
from datetime import time
from typing import Any

import pytest

from aiogoecharger import (
    AccessControl,
    Adapter,
    ApiVersion,
    CableLockMode,
    CableUnlockStatus,
    CarState,
    ChargerError,
    ForceState,
    LogicMode,
    Measurements,
    PhaseMode,
    Phases,
    StopMode,
)
from aiogoecharger._convert import to_bool, to_float, to_int, to_str
from aiogoecharger._v1 import parse_status as parse_v1
from aiogoecharger._v2 import parse_status as parse_v2
from aiogoecharger._v2 import supports_filter

from .fake_charger import load_fixture

# --- v1 ---


def test_v1_charging() -> None:
    """Values of a real charger (hardware v3, firmware 60.6) via API v1."""
    raw = load_fixture("v1/v3_fw60.6_charging_amx10.json")
    status = parse_v1(raw)
    assert status.api_version is ApiVersion.V1
    assert status.serial_number == "000000"
    assert status.firmware == "60.6"
    assert status.car_state is CarState.CHARGING
    assert status.error is ChargerError.NONE
    assert status.error_code == 0
    assert status.access_control is AccessControl.OPEN
    assert status.allow_charging is True
    assert status.stop_mode is StopMode.MANUAL
    assert status.current == 10
    assert status.absolute_max_current == 16
    assert status.cable_max_current == 20
    assert status.cable_lock_mode is CableLockMode.UNLOCK_CAR_FIRST
    assert status.adapter is Adapter.NONE
    # pha 63 = 0b111111: all phases before and after the contactor
    assert status.phases == Phases((True, True, True), (True, True, True))
    # firmware 60.6 sends neither tma nor tmp via API v1
    assert status.temperatures == ()
    assert status.temperature is None
    # dws 14413 deca-watt-seconds = 144130 Ws = 0.04004 kWh
    assert status.session_energy == 0.04004
    # dwo 180 = 18.0 kWh, eto 75171 = 7517.1 kWh
    assert status.charge_limit == 18.0
    assert status.energy_total == 7517.1
    assert status.measurements == Measurements(
        voltage=(234.0500031, 232.1900024, 232.8099976),
        voltage_n=3.410000086,
        current=(9.6, 9.6, 9.7),  # 0.1 A
        power=(2200.0, 2200.0, 2200.0),  # 0.1 kW
        power_n=0.0,
        power_total=6710.0,  # 0.01 kW
        power_factor=(98.86901855, 98.93974304, 98.89933777),
        power_factor_n=100.0,
    )
    assert status.wifi_connected is True
    assert status.wifi_enabled is True
    assert status.timezone_offset == 1
    assert status.timezone_dst_offset == 1
    assert status.reboot_counter == 64
    assert status.uptime_ms == 7529960991
    assert status.force_state is None
    assert status.phase_mode is None
    assert status.raw == raw


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        pytest.param({"amp": "16", "amx": "10"}, 10, id="fw042-amx-set"),
        pytest.param({"amp": "16", "amx": "16"}, 16, id="fw042-equal"),
        pytest.param({"amp": "6", "amx": "0"}, 6, id="fw60.6-amx-unset"),
        pytest.param({"amp": "16"}, 16, id="no-amx"),
    ],
)
def test_v1_current_amx(values: dict[str, str], expected: int) -> None:
    """The current is "amx" if above 0, else "amp" (firmware 042 keeps "amp")."""
    raw = {k: v for k, v in load_fixture("v1/fw033_sample.json").items() if k != "amx"}
    raw.update(values)

    assert parse_v1(raw).current == expected


def test_v1_documentation_sample() -> None:
    """Sample with tma and tmp (firmware 033)."""
    status = parse_v1(load_fixture("v1/fw033_sample.json"))
    assert status.car_state is CarState.COMPLETE
    assert status.temperatures == (30.55, 31.55, 32.55, 33.55)
    assert status.temperature == 32.05  # mean of tma, tmp (32) is older
    # pha 56 = 0b111000: phases before the contactor only
    assert status.phases == Phases((True, True, True), (False, False, False))
    assert status.energy_by_card == (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0)
    assert status.button_currents == (6, 10, 16, 0, 0)
    assert status.led_brightness == 100
    assert status.led_auto_off is True
    assert status.wifi_ssid == "SSID"
    assert status.session_energy == 3.12469


@pytest.mark.parametrize("parse", [parse_v1, parse_v2])
def test_temperature_sensor_null(parse: Any) -> None:
    """A sensor can send null (cathiele/homeassistant-goecharger#60): keep the position."""
    status = parse({"tma": [30.5, None, 31.0, None]})
    assert status.temperatures == (30.5, None, 31.0, None)
    assert status.temperature == 30.75
    status = parse({"tma": [None, None]})
    assert status.temperatures == (None, None)
    assert status.temperature is None


def test_v1_only_tmp() -> None:
    assert parse_v1({"tmp": "32"}).temperature == 32.0


@pytest.mark.parametrize(
    ("raw", "car", "error"),
    [
        ({"car": "1", "err": "1"}, CarState.IDLE, ChargerError.RCCB),
        ({"car": "3", "err": "3"}, CarState.WAIT_CAR, ChargerError.PHASE),
        ({"car": "4", "err": "8"}, CarState.COMPLETE, ChargerError.NO_GROUND),
        ({"car": "2", "err": "10"}, CarState.CHARGING, ChargerError.INTERNAL),
        ({"car": "9", "err": "13"}, None, ChargerError.UNKNOWN),
        ({}, None, None),
    ],
)
def test_v1_enums(raw: dict[str, Any], car: CarState | None, error: ChargerError | None) -> None:
    status = parse_v1(raw)
    assert status.car_state is car
    assert status.error is error


def test_v1_settings() -> None:
    status = parse_v1(
        {"ast": "2", "stp": "2", "ust": "2", "adi": "1", "alw": "0", "wst": "1", "wen": "0"}
    )
    assert status.access_control is AccessControl.AUTOMATIC
    assert status.stop_mode is StopMode.KWH
    assert status.cable_lock_mode is CableLockMode.LOCKED
    assert status.adapter is Adapter.ADAPTER_16A
    assert status.allow_charging is False
    assert status.wifi_connected is False
    assert status.wifi_enabled is False


def test_v1_empty() -> None:
    status = parse_v1({})
    assert status.phases is None
    assert status.measurements is None
    assert status.wifi_connected is None
    assert status.timezone_offset is None
    assert status.energy_by_card == (None,) * 10
    assert status.button_currents == ()


@pytest.mark.parametrize("nrg", [[1, 2, 3], [*range(15), "x"], "not a list"])
def test_v1_broken_nrg(nrg: Any) -> None:
    assert parse_v1({"nrg": nrg}).measurements is None


# --- v2 ---


def test_v2_charging() -> None:
    raw = load_fixture("v2/synthetic_fw60.6_charging.json")
    status = parse_v2(raw)
    assert status.api_version is ApiVersion.V2
    assert status.serial_number == "000000"
    assert status.firmware == "60.6"
    assert status.model == "go-eCharger"
    assert status.variant == 22
    assert status.friendly_name == "go-eCharger"
    assert status.car_state is CarState.CHARGING
    assert status.error is ChargerError.NONE
    assert status.allow_charging is True
    assert status.force_state is ForceState.NEUTRAL
    assert status.charging_reason == 15
    assert status.current == 10
    assert status.absolute_max_current == 32
    assert status.allowed_current == 10.0
    assert status.cable_max_current == 20
    assert status.adapter is Adapter.NONE
    assert status.cable_lock_mode is CableLockMode.UNLOCK_CAR_FIRST
    assert status.access_control is AccessControl.OPEN
    assert status.phase_mode is PhaseMode.AUTO
    assert status.temperatures == (28.5, 31.25)
    assert status.temperature == 29.88
    # wh 4003.6 Wh, eto 7517100 Wh, dwo null
    assert status.session_energy == 4.0036
    assert status.energy_total == 7517.1
    assert status.charge_limit is None
    assert status.energy_by_card == (12.345, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert status.unlocked_by_card is None
    assert status.measurements == Measurements(
        voltage=(234.05, 232.19, 232.81),
        voltage_n=3.41,
        current=(9.6, 9.6, 9.7),
        power=(2200.0, 2200.0, 2200.0),
        power_n=0.0,
        power_total=6710.0,
        power_factor=(98.87, 98.94, 98.9),
        power_factor_n=100.0,
    )
    assert status.wifi_connected is True
    assert status.wifi_ssid == "Home"
    assert status.rssi == -61
    assert status.led_brightness == 255
    assert status.reboot_counter == 64
    assert status.stop_mode is StopMode.MANUAL  # dwo null
    assert status.phases == Phases((True, True, True), (True, True, True))
    # Not available with API v2
    assert status.wifi_enabled is None
    assert status.raw == raw


def test_v2_idle() -> None:
    status = parse_v2(load_fixture("v2/synthetic_fw60.6_idle.json"))
    assert status.car_state is CarState.IDLE
    assert status.allow_charging is False
    assert status.force_state is ForceState.OFF
    assert status.allowed_current is None
    assert status.charge_limit == 5.0
    assert status.stop_mode is StopMode.KWH
    assert status.phase_mode is PhaseMode.THREE
    assert status.variant == 11


@pytest.mark.parametrize(
    ("code", "error"),
    [
        (1, ChargerError.FI_AC),
        (2, ChargerError.FI_DC),
        (4, ChargerError.OVERVOLT),
        (5, ChargerError.OVERAMP),
        (6, ChargerError.DIODE),
        (7, ChargerError.PP_INVALID),
        (8, ChargerError.GND_INVALID),
        (9, ChargerError.CONTACTOR_STUCK),
        (10, ChargerError.CONTACTOR_MISS),
        (11, ChargerError.FI_UNKNOWN),
        (12, ChargerError.UNKNOWN),
        (13, ChargerError.OVERTEMP),
        (14, ChargerError.NO_COMM),
        (15, ChargerError.LOCK_STUCK_OPEN),
        (16, ChargerError.LOCK_STUCK_LOCKED),
        (20, ChargerError.UNKNOWN),
        (None, None),
    ],
)
def test_v2_errors(code: int | None, error: ChargerError | None) -> None:
    status = parse_v2({"err": code})
    assert status.error is error
    assert status.error_code == code


@pytest.mark.parametrize(
    ("car", "state"),
    [(0, CarState.UNKNOWN), (3, CarState.WAIT_CAR), (4, CarState.COMPLETE), (5, CarState.ERROR)],
)
def test_v2_car(car: int, state: CarState) -> None:
    assert parse_v2({"car": car}).car_state is state


def test_v2_values() -> None:
    status = parse_v2({"adi": True, "acs": 1, "frc": 2, "psm": 1, "wst": 5, "ccw": None, "trx": 3})
    assert status.adapter is Adapter.ADAPTER_16A
    assert status.access_control is AccessControl.RFID_APP
    assert status.force_state is ForceState.ON
    assert status.phase_mode is PhaseMode.ONE
    assert status.wifi_connected is False
    assert status.wifi_ssid is None
    assert status.unlocked_by_card == 3


def test_v2_real_charger() -> None:
    """Values of a real charger (hardware v4, firmware 60.6) via API v2."""
    raw = load_fixture("v2/v4_fw60.6_connected.json")
    status = parse_v2(raw)
    assert status.model == "go-eCharger_V4"
    assert status.variant == 11
    assert status.car_state is CarState.COMPLETE
    assert status.force_state is ForceState.OFF
    assert status.charging_reason == 4  # NotChargingBecauseForceStateOff
    assert status.allow_charging is False
    assert status.allowed_current is None
    assert status.absolute_max_current == 16
    assert status.phase_mode is PhaseMode.THREE
    assert status.phases == Phases((True, True, True), (False, False, False))
    assert status.temperatures == (21.0, 15.5)
    assert status.temperature == 18.25
    assert status.session_energy == 0.1386
    assert status.energy_total == 7517.263
    assert status.charge_limit is None
    assert status.stop_mode is StopMode.MANUAL
    assert status.energy_by_card == (1454.569, 0.0, 0.0, 35.032, 72.918, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert status.button_currents == (6, 10, 12, 14, 16)
    assert status.led_brightness == 120
    assert status.led_auto_off is True
    assert status.timezone_offset == 1
    assert status.timezone_dst_offset == 1
    assert status.wifi_connected is True
    assert status.wifi_ssid is None  # redacted in the fixture
    assert status.rssi == -47


@pytest.mark.parametrize("label", ["connected", "charging"])
def test_v1_and_v2_agree(label: str) -> None:
    """The same charger at the same time: API v1 and v2 give the same values.

    Only differences: resolution (v1: 0.1 kWh, 0.1 A, 0.1 kW, 0.01 kW for the
    total power, cut off), v2 only fields, and the charge limit (v1 keeps
    "dwo" while "stp" is off, v2 sets "dwo" to null).
    """
    v1 = parse_v1(load_fixture(f"v1/v4_fw60.6_{label}.json"))
    v2 = parse_v2(load_fixture(f"v2/v4_fw60.6_{label}.json"))
    for name in (
        "serial_number", "firmware", "car_state", "error", "error_code", "access_control",
        "allow_charging", "stop_mode", "current", "absolute_max_current", "cable_max_current",
        "cable_lock_mode", "adapter", "phases", "wifi_connected",
        "led_brightness", "led_auto_off", "button_currents", "timezone_offset",
        "timezone_dst_offset", "reboot_counter",
    ):  # fmt: skip
        assert getattr(v1, name) == getattr(v2, name), name
    assert v1.session_energy == pytest.approx(v2.session_energy, abs=1e-4)
    assert v1.energy_total == pytest.approx(v2.energy_total, abs=0.1)
    for card_v1, card_v2 in zip(v1.energy_by_card, v2.energy_by_card, strict=True):
        assert card_v1 == pytest.approx(card_v2, abs=0.1)
    assert v1.uptime_ms == pytest.approx(v2.uptime_ms, abs=1000)
    assert (v1.charge_limit, v2.charge_limit) == (18.0, None)

    m1, m2 = v1.measurements, v2.measurements
    assert m1 is not None
    assert m2 is not None
    assert m1.voltage == m2.voltage
    assert m1.voltage_n == m2.voltage_n
    assert m1.power_factor == m2.power_factor
    assert m1.power_factor_n == m2.power_factor_n
    for a, b in zip(m1.current, m2.current, strict=True):
        assert 0 <= b - a < 0.1  # v1 cuts off to 0.1 A
    for a, b in zip(m1.power, m2.power, strict=True):
        assert 0 <= b - a < 100  # v1 cuts off to 0.1 kW
    assert 0 <= m2.power_total - m1.power_total < 10  # v1 cuts off to 0.01 kW


def test_v2_real_charging() -> None:
    """Units of "nrg" with API v2 (charging on one phase with 6 A)."""
    status = parse_v2(load_fixture("v2/v4_fw60.6_charging.json"))
    assert status.car_state is CarState.CHARGING
    assert status.force_state is ForceState.ON
    assert status.charging_reason == 3  # ChargingBecauseForceStateOn
    assert status.allowed_current == 6.0
    assert status.phase_mode is PhaseMode.ONE
    # pha [true, false, false, true, true, true] = v1 pha 57
    assert status.phases == Phases((True, True, True), (True, False, False))
    assert status.measurements is not None
    assert status.measurements.current == (5.852000237, 0.0, 0.0)  # A
    assert status.measurements.power == (1309.178955, 0.0, 0.0)  # W
    assert status.measurements.power_total == 1309.178955  # W
    assert status.measurements.power_factor == (94.95536041, 0.0, 0.0)  # %
    assert status.session_energy == 0.14333


@pytest.mark.parametrize(
    ("pha", "expected"),
    [([True] * 5, None), ([1, 1, 1, 1, 1, 1], None), (None, None)],
)
def test_v2_pha_invalid(pha: Any, expected: Phases | None) -> None:
    assert parse_v2({"pha": pha}).phases is expected


def test_v2_timezone_half_hour() -> None:
    assert parse_v2({"tof": 330}).timezone_offset == 5.5


def test_v2_empty() -> None:
    status = parse_v2({})
    assert status.measurements is None
    assert status.temperature is None
    assert status.energy_by_card == ()
    assert status.adapter is None
    assert status.wifi_connected is None
    assert status.stop_mode is None
    assert status.timezone_offset is None
    assert status.button_currents == ()


def test_v2_old_cards() -> None:
    status = parse_v2({"cards": [{"energy": 1500}, {"name": "x"}, "broken"]})
    assert status.energy_by_card == (1.5, None, None)


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [
        ("60.6", True),
        ("051.4", True),
        ("055.8-beta", True),
        ("051.3", False),
        ("040", False),
        ("x", False),
        (None, False),
    ],
)
def test_supports_filter(firmware: str | None, *, expected: bool) -> None:
    assert supports_filter(firmware) is expected


# --- conversion ---


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1.5", 1.5), (2, 2.0), (None, None), (True, None), ("x", None), ([1], None), ("nan", None)],
)
def test_to_float(value: Any, expected: float | None) -> None:
    result = to_float(value)
    assert result == expected or (expected is None and result is None)
    assert result is None or math.isfinite(result)


def test_conversions() -> None:
    assert to_int("10.7") == 10
    assert to_int(None) is None
    assert to_bool("1") is True
    assert to_bool(0) is False
    assert to_bool(False) is False
    assert to_bool("2") is None
    assert to_str(5) == "5"
    assert to_str({"a": 1}) is None
    assert to_str(None) is None


@pytest.mark.parametrize(
    ("att", "expected"),
    [
        pytest.param(0, time(0, 0), id="midnight"),
        pytest.param(86399, time(23, 59, 59), id="last-second"),
        pytest.param(86400, None, id="too-large"),
        pytest.param(-1, None, id="negative"),
        pytest.param(None, None, id="null"),
    ],
)
def test_parse_v2_next_trip_time(att: int | None, expected: time | None) -> None:
    """att: seconds since the start of the day."""
    raw = {**load_fixture("v2/v4_fw60.6_charging.json"), "att": att}
    assert parse_v2(raw).next_trip_time == expected


def test_parse_v2_modes_and_session_details() -> None:
    """Charging mode, eco and PV settings, charging duration, energy by source."""
    status = parse_v2(load_fixture("v2/v4_fw60.6_charging.json"))
    assert status.logic_mode is LogicMode.DEFAULT
    assert status.eco_max_price == 3
    assert status.use_pv_surplus is False
    assert status.pv_starting_power == 1400
    assert status.next_trip_time == time(6, 0)
    assert status.next_trip_energy == 18
    # cdi type 0: charging since rbt 7605215323, now rbt 7605340291
    assert status.charging_duration == 124.968
    assert status.power_average == 2858.9
    assert status.grid_frequency == 49.942
    assert status.session_energy_solar == 0
    assert status.session_energy_other == 0.14333
    assert status.cable_unlock_status is CableUnlockStatus.LOCKED

    connected = parse_v2(load_fixture("v2/v4_fw60.6_connected.json"))
    # cdi type 1: duration of the last charging in ms
    assert connected.charging_duration == 107.291


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            {"lmo": 4, "cus": 5, "fhz": 0, "cdi": None},
            (LogicMode.ECO, CableUnlockStatus.UNLOCKED_POWER_OUTAGE, None, None),
        ),
        (
            {"lmo": 5, "cus": 2, "cdi": {"type": 0, "value": 10}, "rbt": 5},
            (LogicMode.NEXT_TRIP, CableUnlockStatus.UNLOCK_FAILED, None, None),
        ),
        ({"lmo": 9, "cus": 9, "cdi": {"type": 7, "value": 1}}, (None, None, None, None)),
        ({}, (None, None, None, None)),
        ({"cdi": {"type": 1}}, (None, None, None, None)),
    ],
)
def test_parse_v2_modes_unusual_values(raw: dict, expected: tuple) -> None:
    """Unknown codes, a frequency of 0 and missing keys (older firmware) give None."""
    status = parse_v2(raw)
    assert (
        status.logic_mode,
        status.cable_unlock_status,
        status.grid_frequency,
        status.charging_duration,
    ) == expected
