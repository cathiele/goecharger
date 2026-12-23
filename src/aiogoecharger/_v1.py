"""Local HTTP API v1: ``GET /status`` and ``GET /mqtt?payload=<key>=<value>``.

Reference: https://github.com/goecharger/go-eCharger-API-v1
All values are sent as strings. ``/mqtt`` answers with the full status.
"""

from __future__ import annotations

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
)
from .const import (
    AccessControl,
    Adapter,
    ApiVersion,
    CableLockMode,
    CarState,
    ChargerError,
    StopMode,
)
from .models import ChargerStatus, Measurements, Phases

if TYPE_CHECKING:
    from collections.abc import Mapping

CAR_STATE: Final = {
    1: CarState.IDLE,
    2: CarState.CHARGING,
    3: CarState.WAIT_CAR,
    4: CarState.COMPLETE,
}
ERROR: Final = {
    0: ChargerError.NONE,
    1: ChargerError.RCCB,
    3: ChargerError.PHASE,
    8: ChargerError.NO_GROUND,
    10: ChargerError.INTERNAL,
}
ACCESS: Final = {
    0: AccessControl.OPEN,
    1: AccessControl.RFID_APP,
    2: AccessControl.AUTOMATIC,
}
STOP_MODE: Final = {0: StopMode.MANUAL, 2: StopMode.KWH}
CABLE_LOCK: Final = {
    0: CableLockMode.UNLOCK_CAR_FIRST,
    1: CableLockMode.AUTOMATIC,
    2: CableLockMode.LOCKED,
}
ADAPTER: Final = {0: Adapter.NONE, 1: Adapter.ADAPTER_16A}

# Energy per RFID card 1-10. Card 10 is "ec1".
CARD_ENERGY_KEYS: Final = ("eca", "ecr", "ecd", "ec4", "ec5", "ec6", "ec7", "ec8", "ec9", "ec1")
BUTTON_KEYS: Final = ("al1", "al2", "al3", "al4", "al5")

WIFI_CONNECTED: Final = 3
TIMEZONE_OFFSET_BASE: Final = 100
NRG_LENGTH: Final = 16
DWS_PER_KWH: Final = 360_000  # deca-watt-seconds (10 Ws)


def _lookup[T](table: Mapping[int, T], value: int | None) -> T | None:
    return None if value is None else table.get(value)


def _phases(status: Mapping[str, Any]) -> Phases | None:
    pha = get_int(status, "pha")
    if pha is None:
        return None
    # 0b00ABCDEF: A/B/C = L3/L2/L1 before, D/E/F = L3/L2/L1 after the contactor
    return Phases(
        pre_contactor=(bool(pha & 0x08), bool(pha & 0x10), bool(pha & 0x20)),
        post_contactor=(bool(pha & 0x01), bool(pha & 0x02), bool(pha & 0x04)),
    )


def _measurements(status: Mapping[str, Any]) -> Measurements | None:
    nrg = [to_float(value) for value in get_list(status, "nrg")]
    if len(nrg) < NRG_LENGTH or any(value is None for value in nrg):
        return None
    v = [value or 0.0 for value in nrg]
    return Measurements(
        voltage=(v[0], v[1], v[2]),
        voltage_n=v[3],
        # 0.1 A
        current=(round(v[4] / 10, 3), round(v[5] / 10, 3), round(v[6] / 10, 3)),
        # 0.1 kW
        power=(round(v[7] * 100, 3), round(v[8] * 100, 3), round(v[9] * 100, 3)),
        power_n=round(v[10] * 100, 3),
        # 0.01 kW
        power_total=round(v[11] * 10, 3),
        power_factor=(v[12], v[13], v[14]),
        power_factor_n=v[15],
    )


def _temperatures(status: Mapping[str, Any]) -> tuple[tuple[float | None, ...], float | None]:
    # "tma" replaces "tmp" since hardware v3
    temperatures, mean = get_temperatures(status)
    return temperatures, get_float(status, "tmp") if mean is None else mean


def _wifi_connected(status: Mapping[str, Any]) -> bool | None:
    wst = get_int(status, "wst")
    return None if wst is None else wst == WIFI_CONNECTED


def _current(status: Mapping[str, Any]) -> int | None:
    # "amx" is the current set without writing it to flash, used while it
    # is above 0. Firmware 042 does not update "amp" with it.
    amx = get_int(status, "amx")
    return amx or get_int(status, "amp")


def parse_status(status: Mapping[str, Any]) -> ChargerStatus:
    """Convert a status of API v1 to :class:`ChargerStatus`."""
    error_code = get_int(status, "err")
    temperatures, temperature = _temperatures(status)
    timezone_offset = get_int(status, "tof")
    session_energy = get_float(status, "dws", 1 / DWS_PER_KWH)
    return ChargerStatus(
        api_version=ApiVersion.V1,
        serial_number=get_str(status, "sse"),
        firmware=get_str(status, "fwv"),
        car_state=_lookup(CAR_STATE, get_int(status, "car")),
        error=(None if error_code is None else ERROR.get(error_code, ChargerError.UNKNOWN)),
        error_code=error_code,
        access_control=_lookup(ACCESS, get_int(status, "ast")),
        allow_charging=get_bool(status, "alw"),
        stop_mode=_lookup(STOP_MODE, get_int(status, "stp")),
        current=_current(status),
        absolute_max_current=get_int(status, "ama"),
        cable_max_current=get_int(status, "cbl"),
        cable_lock_mode=_lookup(CABLE_LOCK, get_int(status, "ust")),
        adapter=_lookup(ADAPTER, get_int(status, "adi")),
        phases=_phases(status),
        temperatures=temperatures,
        temperature=temperature,
        session_energy=round_or_none(session_energy, 5),
        charge_limit=round_or_none(get_float(status, "dwo", 0.1), 1),
        energy_total=round_or_none(get_float(status, "eto", 0.1), 1),
        energy_by_card=tuple(
            round_or_none(get_float(status, key, 0.1), 1) for key in CARD_ENERGY_KEYS
        ),
        unlocked_by_card=get_int(status, "uby"),
        measurements=_measurements(status),
        wifi_connected=_wifi_connected(status),
        wifi_ssid=get_str(status, "wss"),
        wifi_enabled=get_bool(status, "wen"),
        led_brightness=get_int(status, "lbr"),
        led_auto_off=get_bool(status, "lse"),
        button_currents=tuple(
            value for value in (get_int(status, key) for key in BUTTON_KEYS) if value is not None
        ),
        timezone_offset=(
            None if timezone_offset is None else timezone_offset - TIMEZONE_OFFSET_BASE
        ),
        timezone_dst_offset=get_int(status, "tds"),
        reboot_counter=get_int(status, "rbc"),
        uptime_ms=get_int(status, "rbt"),
        raw=dict(status),
    )
