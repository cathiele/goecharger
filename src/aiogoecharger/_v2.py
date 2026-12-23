"""Local HTTP API v2: ``GET /api/status?filter=...`` and ``GET /api/set?<key>=<json>``.

Reference: https://github.com/goecharger/go-eCharger-API-v2
(``http-en.md`` and ``API_KEYS_FIRMWARE/apikeys-en.md``).
Values are JSON. ``/api/set`` answers with ``{"<key>": true}`` or an error text.
"""

from __future__ import annotations

from datetime import time
from typing import TYPE_CHECKING, Any, Final

from ._convert import (
    get_bool,
    get_float,
    get_int,
    get_list,
    get_str,
    get_temperatures,
    round_or_none,
    to_float,
    to_int,
)
from .const import (
    AccessControl,
    Adapter,
    ApiVersion,
    CableLockMode,
    CableUnlockStatus,
    CarState,
    ChargerError,
    ForceState,
    LogicMode,
    PhaseMode,
    StopMode,
)
from .models import ChargerStatus, Measurements, Phases

if TYPE_CHECKING:
    from collections.abc import Mapping

CAR_STATE: Final = {
    0: CarState.UNKNOWN,
    1: CarState.IDLE,
    2: CarState.CHARGING,
    3: CarState.WAIT_CAR,
    4: CarState.COMPLETE,
    5: CarState.ERROR,
}
ERROR: Final = {
    0: ChargerError.NONE,
    1: ChargerError.FI_AC,
    2: ChargerError.FI_DC,
    3: ChargerError.PHASE,
    4: ChargerError.OVERVOLT,
    5: ChargerError.OVERAMP,
    6: ChargerError.DIODE,
    7: ChargerError.PP_INVALID,
    8: ChargerError.GND_INVALID,
    9: ChargerError.CONTACTOR_STUCK,
    10: ChargerError.CONTACTOR_MISS,
    11: ChargerError.FI_UNKNOWN,
    12: ChargerError.UNKNOWN,
    13: ChargerError.OVERTEMP,
    14: ChargerError.NO_COMM,
    15: ChargerError.LOCK_STUCK_OPEN,
    16: ChargerError.LOCK_STUCK_LOCKED,
}
ACCESS: Final = {0: AccessControl.OPEN, 1: AccessControl.RFID_APP}
FORCE_STATE: Final = {0: ForceState.NEUTRAL, 1: ForceState.OFF, 2: ForceState.ON}
CABLE_LOCK: Final = {
    0: CableLockMode.UNLOCK_CAR_FIRST,
    1: CableLockMode.AUTOMATIC,
    2: CableLockMode.LOCKED,
}
# "psm" is not in the official key table, but is sent by current firmwares
# and used by the go-e app: 0 = auto, 1 = one phase, 2 = three phases
# (checked: 1 while charging on one phase, see tests/fixtures/v2).
PHASE_MODE: Final = {0: PhaseMode.AUTO, 1: PhaseMode.ONE, 2: PhaseMode.THREE}
LOGIC_MODE: Final = {3: LogicMode.DEFAULT, 4: LogicMode.ECO, 5: LogicMode.NEXT_TRIP}
CABLE_UNLOCK: Final = {
    0: CableUnlockStatus.UNKNOWN,
    1: CableUnlockStatus.UNLOCKED,
    2: CableUnlockStatus.UNLOCK_FAILED,
    3: CableUnlockStatus.LOCKED,
    4: CableUnlockStatus.LOCK_FAILED,
    5: CableUnlockStatus.UNLOCKED_POWER_OUTAGE,
}
CDI_COUNTING: Final = 0
"""``cdi`` type: charging, ``value`` is ``rbt`` at the start."""
CDI_DURATION: Final = 1
"""``cdi`` type: not charging, ``value`` is the duration in ms."""

CARD_COUNT: Final = 10
PHA_LENGTH: Final = 6
MINUTES_PER_HOUR: Final = 60
WIFI_CONNECTED: Final = 3
NRG_LENGTH: Final = 16

INFO_KEYS: Final = ("sse", "fwv", "typ", "var", "fna", "car")
STATUS_KEYS: Final = (
    "sse", "fwv", "typ", "var", "fna", "oem",
    "car", "err", "alw", "frc", "modelStatus",
    "amp", "ama", "acu", "cbl", "adi", "ust", "acs", "psm", "pha",
    "tma", "wh", "dwo", "eto", "trx", "nrg",
    "wst", "ccw", "rssi", "lbr", "lse", "clp", "tof", "tds", "rbc", "rbt",
    "cards", *(f"c{index}e" for index in range(CARD_COUNT)),
    "lmo", "awp", "fup", "fst", "att", "ate",
    "cdi", "tpa", "fhz", "whs", "whg", "whb", "who", "cus",
)  # fmt: skip

SECONDS_PER_DAY: Final = 24 * 3600

FILTER_MIN_FIRMWARE: Final = 51.4
"""Firmware since which ``filter`` takes a comma separated list."""


def supports_filter(firmware: str | None) -> bool:
    """Return whether the firmware supports ``?filter=a,b,c``.

    Older firmwares (051.3 and before) expect a JSON array and only handle
    about 10 keys; they get the full status instead.
    """
    if firmware is None:
        return False
    number = to_float(firmware.split("-", 1)[0])
    return number is not None and number >= FILTER_MIN_FIRMWARE


def is_charger(status: Mapping[str, Any]) -> bool:
    """Return whether the status is from a charger (a go-eController has no ``car``)."""
    return "car" in status


def _lookup[T](table: Mapping[int, T], value: int | None) -> T | None:
    return None if value is None else table.get(value)


def _phases(status: Mapping[str, Any]) -> Phases | None:
    # Same order as the bits of v1 "pha": L1-L3 after, then L1-L3 before the
    # contactor (checked: v1 pha 56 = v2 [false, false, false, true, true, true])
    pha = get_list(status, "pha")
    if len(pha) != PHA_LENGTH or not all(isinstance(value, bool) for value in pha):
        return None
    return Phases(pre_contactor=(pha[3], pha[4], pha[5]), post_contactor=(pha[0], pha[1], pha[2]))


def _timezone_offset(status: Mapping[str, Any]) -> float | None:
    # API v2: minutes (v1: hours + 100)
    minutes = get_float(status, "tof")
    if minutes is None:
        return None
    hours = minutes / MINUTES_PER_HOUR
    return int(hours) if hours.is_integer() else round(hours, 2)


def _stop_mode(status: Mapping[str, Any]) -> StopMode | None:
    # API v2 has no "stp": the energy limit is off when "dwo" is null
    if "dwo" not in status:
        return None
    return StopMode.MANUAL if status["dwo"] is None else StopMode.KWH


def _measurements(status: Mapping[str, Any]) -> Measurements | None:
    # Order: voltage L1-L3 and N, current L1-L3, power L1-L3, N and total, power factor L1-L3 and N
    nrg = [to_float(value) for value in get_list(status, "nrg")]
    if len(nrg) < NRG_LENGTH:
        return None
    v = [value or 0.0 for value in nrg]
    return Measurements(
        voltage=(v[0], v[1], v[2]),
        voltage_n=v[3],
        current=(v[4], v[5], v[6]),
        power=(v[7], v[8], v[9]),
        power_n=v[10],
        power_total=v[11],
        power_factor=(v[12], v[13], v[14]),
        power_factor_n=v[15],
    )


def _card_energy(status: Mapping[str, Any]) -> tuple[float | None, ...]:
    # Firmware 60.0 and newer: c0e ... c9e in Wh
    if any(f"c{index}e" in status for index in range(CARD_COUNT)):
        return tuple(
            round_or_none(get_float(status, f"c{index}e", 0.001), 3) for index in range(CARD_COUNT)
        )
    # Older firmwares: cards = [{"name": ..., "energy": <Wh>, "cardId": ...}, ...]
    energies = (
        to_float(card.get("energy")) if isinstance(card, dict) else None
        for card in get_list(status, "cards")
    )
    return tuple(None if wh is None else round(wh / 1000, 3) for wh in energies)


def _wifi(status: Mapping[str, Any]) -> tuple[bool | None, str | None]:
    wst = get_int(status, "wst")
    ccw = status.get("ccw")
    ssid = get_str(ccw, "ssid") if isinstance(ccw, dict) else None
    return (None if wst is None else wst == WIFI_CONNECTED), ssid


def _adapter(status: Mapping[str, Any]) -> Adapter | None:
    adi = get_bool(status, "adi")
    if adi is None:
        return None
    return Adapter.ADAPTER_16A if adi else Adapter.NONE


def _charging_duration(status: Mapping[str, Any]) -> float | None:
    """Duration of the current or last charging in s (``cdi``)."""
    cdi = status.get("cdi")
    if not isinstance(cdi, dict):
        return None
    kind, value = to_int(cdi.get("type")), to_float(cdi.get("value"))
    if value is None:
        return None
    if kind == CDI_DURATION:
        return round(value / 1000, 3)
    uptime = get_float(status, "rbt")
    if kind == CDI_COUNTING and uptime is not None and uptime >= value:
        return round((uptime - value) / 1000, 3)
    return None


def _grid_frequency(status: Mapping[str, Any]) -> float | None:
    """Frequency of the grid; the charger sends 0 if unknown."""
    frequency = get_float(status, "fhz")
    return round(frequency, 3) if frequency else None


def _next_trip_time(status: Mapping[str, Any]) -> time | None:
    # Seconds since the start of the day
    seconds = get_int(status, "att")
    if seconds is None or not 0 <= seconds < SECONDS_PER_DAY:
        return None
    return time(seconds // 3600, seconds // 60 % 60, seconds % 60)


def _kwh(status: Mapping[str, Any], key: str) -> float | None:
    return round_or_none(get_float(status, key, 0.001), 5)


def parse_status(status: Mapping[str, Any]) -> ChargerStatus:
    """Convert a status of API v2 to :class:`ChargerStatus`."""
    error_code = get_int(status, "err")
    temperatures, temperature = get_temperatures(status)
    wifi_connected, wifi_ssid = _wifi(status)
    return ChargerStatus(
        api_version=ApiVersion.V2,
        serial_number=get_str(status, "sse"),
        firmware=get_str(status, "fwv"),
        car_state=_lookup(CAR_STATE, get_int(status, "car")),
        error=(None if error_code is None else ERROR.get(error_code, ChargerError.UNKNOWN)),
        error_code=error_code,
        access_control=_lookup(ACCESS, get_int(status, "acs")),
        allow_charging=get_bool(status, "alw"),
        force_state=_lookup(FORCE_STATE, get_int(status, "frc")),
        stop_mode=_stop_mode(status),
        current=get_int(status, "amp"),
        absolute_max_current=get_int(status, "ama"),
        allowed_current=get_float(status, "acu"),
        cable_max_current=get_int(status, "cbl"),
        cable_lock_mode=_lookup(CABLE_LOCK, get_int(status, "ust")),
        adapter=_adapter(status),
        phases=_phases(status),
        phase_mode=_lookup(PHASE_MODE, get_int(status, "psm")),
        temperatures=temperatures,
        temperature=temperature,
        session_energy=round_or_none(get_float(status, "wh", 0.001), 5),
        charge_limit=round_or_none(get_float(status, "dwo", 0.001), 3),
        energy_total=round_or_none(get_float(status, "eto", 0.001), 3),
        energy_by_card=_card_energy(status),
        unlocked_by_card=get_int(status, "trx"),
        measurements=_measurements(status),
        wifi_connected=wifi_connected,
        wifi_ssid=wifi_ssid,
        rssi=get_int(status, "rssi"),
        led_brightness=get_int(status, "lbr"),
        led_auto_off=get_bool(status, "lse"),
        button_currents=tuple(
            value
            for value in (to_int(item) for item in get_list(status, "clp"))
            if value is not None
        ),
        timezone_offset=_timezone_offset(status),
        timezone_dst_offset=get_int(status, "tds"),
        reboot_counter=get_int(status, "rbc"),
        uptime_ms=get_int(status, "rbt"),
        model=get_str(status, "typ"),
        variant=get_int(status, "var"),
        friendly_name=get_str(status, "fna"),
        charging_reason=get_int(status, "modelStatus"),
        logic_mode=_lookup(LOGIC_MODE, get_int(status, "lmo")),
        eco_max_price=get_float(status, "awp"),
        use_pv_surplus=get_bool(status, "fup"),
        pv_starting_power=get_float(status, "fst"),
        next_trip_time=_next_trip_time(status),
        next_trip_energy=_kwh(status, "ate"),
        charging_duration=_charging_duration(status),
        power_average=round_or_none(get_float(status, "tpa"), 1),
        grid_frequency=_grid_frequency(status),
        session_energy_solar=_kwh(status, "whs"),
        session_energy_grid=_kwh(status, "whg"),
        session_energy_battery=_kwh(status, "whb"),
        session_energy_other=_kwh(status, "who"),
        cable_unlock_status=_lookup(CABLE_UNLOCK, get_int(status, "cus")),
        raw=dict(status),
    )
