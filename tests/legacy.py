"""Convert :class:`ChargerStatus` to the dict of ``goecharger`` 0.0.16.

Only used by the tests: if this dict equals the result of the old library
for the same answer of the charger, the new library reads every value the
same way (same keys, same units, same meaning).
The conversions that look odd (``int()``) reproduce what the old library did.
"""

from __future__ import annotations

from typing import Any

from aiogoecharger import (
    AccessControl,
    Adapter,
    CarState,
    ChargerError,
    ChargerStatus,
    StopMode,
)

CAR = {
    CarState.IDLE: "Charger ready, no vehicle",
    CarState.CHARGING: "charging",
    CarState.WAIT_CAR: "Waiting for vehicle",
    CarState.COMPLETE: "charging finished, vehicle still connected",
}
ERROR = {
    ChargerError.NONE: "OK",
    ChargerError.RCCB: "RCCB",
    ChargerError.PHASE: "PHASE",
    ChargerError.NO_GROUND: "NO_GROUND",
    ChargerError.INTERNAL: "INTERNAL",
}
ACCESS = {
    AccessControl.OPEN: "free",
    AccessControl.RFID_APP: "rfid/app",
    AccessControl.AUTOMATIC: "cost based / automatic",
}
STOP = {StopMode.MANUAL: "manual", StopMode.KWH: "kWh based"}
ADAPTER = {Adapter.NONE: "No Adapter", Adapter.ADAPTER_16A: "16A-Adapter"}


def _on_off(value: bool | None) -> str:
    return "unknown" if value is None else "on" if value else "off"


def to_legacy(status: ChargerStatus) -> dict[str, Any]:
    """Return the status as ``goecharger`` 0.0.16 returned it."""
    phases = status.phases
    m = status.measurements
    temps = [t or 0.0 for t in status.temperatures[:4]] + [0.0] * (4 - len(status.temperatures[:4]))
    if status.temperatures:
        charger_temp: float = round(int(sum(temps) / 4), 2)
    else:
        charger_temp = int(status.temperature or 0)

    def nrg(value: float | None) -> int:
        return 0 if value is None else int(round(value, 6))

    return {
        "car_status": CAR.get(status.car_state, "unknown"),  # type: ignore[arg-type]
        "charger_max_current": status.current or 0,
        "charger_absolute_max_current": status.absolute_max_current or 0,
        "charger_err": ERROR.get(status.error, "UNKNOWN"),  # type: ignore[arg-type]
        "charger_access": ACCESS.get(status.access_control, "unknown"),  # type: ignore[arg-type]
        "allow_charging": _on_off(status.allow_charging),
        "stop_mode": STOP.get(status.stop_mode, "unknown"),  # type: ignore[arg-type]
        "cable_lock_mode": (
            0
            if status.cable_lock_mode is None
            else ["unlock_car_first", "automatic", "locked"].index(status.cable_lock_mode)
        ),
        "cable_max_current": status.cable_max_current or 0,
        "pre_contactor_l1": _on_off(phases.pre_contactor[0] if phases else None),
        "pre_contactor_l2": _on_off(phases.pre_contactor[1] if phases else None),
        "pre_contactor_l3": _on_off(phases.pre_contactor[2] if phases else None),
        "post_contactor_l1": _on_off(phases.post_contactor[0] if phases else None),
        "post_contactor_l2": _on_off(phases.post_contactor[1] if phases else None),
        "post_contactor_l3": _on_off(phases.post_contactor[2] if phases else None),
        "charger_temp": charger_temp,
        "charger_temp0": round(temps[0], 2),
        "charger_temp1": round(temps[1], 2),
        "charger_temp2": round(temps[2], 2),
        "charger_temp3": round(temps[3], 2),
        "current_session_charged_energy": status.session_energy or 0.0,
        "charge_limit": status.charge_limit or 0.0,
        "adapter": ADAPTER.get(status.adapter, "unknown"),  # type: ignore[arg-type]
        "unlocked_by_card": status.unlocked_by_card or 0,
        "energy_total": status.energy_total or 0.0,
        "wifi": (
            "unknown"
            if status.wifi_connected is None
            else "connected"
            if status.wifi_connected
            else "not connected"
        ),
        "u_l1": nrg(m.voltage[0]) if m else 0,
        "u_l2": nrg(m.voltage[1]) if m else 0,
        "u_l3": nrg(m.voltage[2]) if m else 0,
        "u_n": nrg(m.voltage_n) if m else 0,
        "i_l1": nrg(m.current[0] * 10) / 10.0 if m else 0.0,
        "i_l2": nrg(m.current[1] * 10) / 10.0 if m else 0.0,
        "i_l3": nrg(m.current[2] * 10) / 10.0 if m else 0.0,
        "p_l1": nrg(m.power[0] / 100) / 10.0 if m else 0.0,
        "p_l2": nrg(m.power[1] / 100) / 10.0 if m else 0.0,
        "p_l3": nrg(m.power[2] / 100) / 10.0 if m else 0.0,
        "p_n": nrg(m.power_n / 100) / 10.0 if m else 0.0,
        "p_all": nrg(m.power_total / 10) / 100.0 if m else 0.0,
        "lf_l1": nrg(m.power_factor[0]) if m else 0,
        "lf_l2": nrg(m.power_factor[1]) if m else 0,
        "lf_l3": nrg(m.power_factor[2]) if m else 0,
        "lf_n": nrg(m.power_factor_n) if m else 0,
        "firmware": status.firmware or "unknown",
        "serial_number": status.serial_number or "unknown",
        "wifi_ssid": status.wifi_ssid or "unknown",
        "wifi_enabled": _on_off(status.wifi_enabled),
        "timezone_offset": (status.timezone_offset if status.timezone_offset is not None else -100),
        "timezone_dst_offset": status.timezone_dst_offset or 0,
    }
