"""Data models of the go-eCharger client.

All values use the same units for API v1 and API v2. A value is ``None``
when the charger does not send it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import time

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


@dataclass(frozen=True, slots=True)
class Phases:
    """Phases that have voltage (``pha``), each as L1, L2, L3."""

    pre_contactor: tuple[bool, bool, bool]
    """Before the contactor (grid side)."""
    post_contactor: tuple[bool, bool, bool]
    """After the contactor (car side)."""


@dataclass(frozen=True, slots=True)
class Measurements:
    """Readings of the energy meter (``nrg``)."""

    voltage: tuple[float, float, float]
    """Voltage of L1, L2, L3 in V."""
    voltage_n: float
    """Voltage of N in V."""
    current: tuple[float, float, float]
    """Current of L1, L2, L3 in A."""
    power: tuple[float, float, float]
    """Power of L1, L2, L3 in W."""
    power_n: float
    """Power of N in W."""
    power_total: float
    """Total power in W."""
    power_factor: tuple[float, float, float]
    """Power factor of L1, L2, L3 in %."""
    power_factor_n: float
    """Power factor of N in %."""


@dataclass(frozen=True, slots=True)
class ChargerStatus:
    """Status of the charger."""

    api_version: ApiVersion
    serial_number: str | None = None
    firmware: str | None = None
    car_state: CarState | None = None
    error: ChargerError | None = None
    error_code: int | None = None
    """Error code as sent by the charger (``err``)."""
    access_control: AccessControl | None = None
    allow_charging: bool | None = None
    """The car may charge now (``alw``)."""
    force_state: ForceState | None = None
    """API v2 only."""
    stop_mode: StopMode | None = None
    """API v1: ``stp``. API v2: derived, :attr:`StopMode.KWH` when ``dwo`` is set."""
    current: int | None = None
    """Charging current setting in A (``amp``; API v1: ``amx`` if above 0)."""
    absolute_max_current: int | None = None
    """Largest current that can be set in A (``ama``)."""
    allowed_current: float | None = None
    """Current the car may draw now in A (v2 ``acu``)."""
    cable_max_current: int | None = None
    """Current limit of the cable in A (``cbl``), 0 or ``None`` without cable."""
    cable_lock_mode: CableLockMode | None = None
    adapter: Adapter | None = None
    phases: Phases | None = None
    """Phases with voltage (v1 ``pha`` bits, v2 ``pha`` array)."""
    phase_mode: PhaseMode | None = None
    """API v2 only."""
    temperatures: tuple[float | None, ...] = ()
    """Single temperature sensors in °C (``tma``); ``None`` for a sensor that sends ``null``."""
    temperature: float | None = None
    """Temperature in °C: the mean of ``temperatures`` or, without them, ``tmp``."""
    session_energy: float | None = None
    """Energy charged since the car was connected in kWh."""
    charge_limit: float | None = None
    """Energy after which charging stops in kWh (``dwo``).

    API v1: only used with :attr:`StopMode.KWH`. API v2: ``None`` = no limit.
    """
    energy_total: float | None = None
    """Energy charged in total in kWh (``eto``)."""
    energy_by_card: tuple[float | None, ...] = ()
    """Energy charged per RFID card 1-10 in kWh (v1 ``eca`` ... ``ec1``)."""
    unlocked_by_card: int | None = None
    """RFID card that unlocked the current session (v1 ``uby``)."""
    measurements: Measurements | None = None
    wifi_connected: bool | None = None
    wifi_ssid: str | None = None
    wifi_enabled: bool | None = None
    """API v1 only."""
    rssi: int | None = None
    """Wi-Fi signal in dBm (API v2 only)."""
    led_brightness: int | None = None
    led_auto_off: bool | None = None
    """LED turns off after 10 s (``lse``)."""
    button_currents: tuple[int, ...] = ()
    """Current levels of the button in A, 0 = skipped (v1 ``al1`` ... ``al5``, v2 ``clp``)."""
    timezone_offset: float | None = None
    """Time zone offset in hours (v1 ``tof`` - 100, v2 ``tof`` in minutes)."""
    timezone_dst_offset: int | None = None
    """Daylight saving offset in hours (``tds``)."""
    reboot_counter: int | None = None
    uptime_ms: int | None = None
    """Time since the last start in ms (``rbt``)."""
    model: str | None = None
    """Device type (v2 ``typ``)."""
    variant: int | None = None
    """Variant in kW, 11 or 22 (v2 ``var``)."""
    friendly_name: str | None = None
    """Name set in the app (v2 ``fna``)."""
    charging_reason: int | None = None
    """Reason why the car charges or not (v2 ``modelStatus``)."""
    logic_mode: LogicMode | None = None
    """Charging mode: default, eco or next trip (v2 ``lmo``)."""
    eco_max_price: float | None = None
    """Eco mode: charge below this price in ct/kWh (v2 ``awp``)."""
    use_pv_surplus: bool | None = None
    """Eco mode: charge with PV surplus (v2 ``fup``)."""
    pv_starting_power: float | None = None
    """PV surplus in W from which charging starts (v2 ``fst``)."""
    next_trip_time: time | None = None
    """Next trip mode: departure time, local time of the charger (v2 ``att``)."""
    next_trip_energy: float | None = None
    """Next trip mode: energy to charge until the departure in kWh (v2 ``ate``)."""
    charging_duration: float | None = None
    """Duration of the current or last charging in s (v2 ``cdi``)."""
    power_average: float | None = None
    """Power averaged over 30 s in W (v2 ``tpa``)."""
    grid_frequency: float | None = None
    """Frequency of the grid in Hz (v2 ``fhz``, ``None`` if unknown)."""
    session_energy_solar: float | None = None
    """Energy from PV since the car was connected in kWh (v2 ``whs``)."""
    session_energy_grid: float | None = None
    """Energy from the grid since the car was connected in kWh (v2 ``whg``)."""
    session_energy_battery: float | None = None
    """Energy from the battery since the car was connected in kWh (v2 ``whb``)."""
    session_energy_other: float | None = None
    """Energy of unknown source since the car was connected in kWh (v2 ``who``)."""
    cable_unlock_status: CableUnlockStatus | None = None
    """State of the cable lock (v2 ``cus``)."""
    raw: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)
    """Status as sent by the charger."""


@dataclass(frozen=True, slots=True)
class ChargerInfo:
    """Data that identifies a charger."""

    api_version: ApiVersion
    serial_number: str | None
    firmware: str | None
    model: str | None = None
    variant: int | None = None
    friendly_name: str | None = None
