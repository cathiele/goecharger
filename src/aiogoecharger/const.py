"""Enums and constants of the go-eCharger client.

The values are stable, lower case strings so that they can be used as
translation keys (for example in Home Assistant).
"""

from __future__ import annotations

from enum import StrEnum


class ApiVersion(StrEnum):
    """Version of the local HTTP API."""

    V1 = "v1"
    """``/status`` and ``/mqtt?payload=`` (all hardware versions)."""
    V2 = "v2"
    """``/api/status`` and ``/api/set`` (hardware v3 and newer)."""


class CarState(StrEnum):
    """State of the car connection (``car``)."""

    UNKNOWN = "unknown"
    IDLE = "idle"
    """Charger ready, no car connected."""
    CHARGING = "charging"
    WAIT_CAR = "wait_car"
    """Car connected, waiting for the car (not charging)."""
    COMPLETE = "complete"
    """Charging finished, car still connected."""
    ERROR = "error"
    """API v2 only."""


class ChargerError(StrEnum):
    """Error of the charger (``err``).

    API v1 and API v2 use different codes. Codes that are not known are
    reported as :attr:`UNKNOWN`; the code itself is in
    :attr:`ChargerStatus.error_code`.
    """

    NONE = "none"
    UNKNOWN = "unknown"
    # API v1
    RCCB = "rccb"
    NO_GROUND = "no_ground"
    INTERNAL = "internal"
    # API v1 and v2
    PHASE = "phase"
    # API v2
    FI_AC = "fi_ac"
    FI_DC = "fi_dc"
    OVERVOLT = "overvolt"
    OVERAMP = "overamp"
    DIODE = "diode"
    PP_INVALID = "pp_invalid"
    GND_INVALID = "gnd_invalid"
    CONTACTOR_STUCK = "contactor_stuck"
    CONTACTOR_MISS = "contactor_miss"
    FI_UNKNOWN = "fi_unknown"
    OVERTEMP = "overtemp"
    NO_COMM = "no_comm"
    LOCK_STUCK_OPEN = "lock_stuck_open"
    LOCK_STUCK_LOCKED = "lock_stuck_locked"


class AccessControl(StrEnum):
    """Who may start charging (v1 ``ast``, v2 ``acs``)."""

    OPEN = "open"
    RFID_APP = "rfid_app"
    """Authentication with RFID card or app needed (v2: ``Wait``)."""
    AUTOMATIC = "automatic"
    """Electricity price / automatic (API v1 only)."""


class StopMode(StrEnum):
    """Automatic stop (v1 ``stp``)."""

    MANUAL = "manual"
    KWH = "kwh"
    """Stop after the energy in ``dwo`` was charged."""


class CableLockMode(StrEnum):
    """Cable lock (``ust``)."""

    UNLOCK_CAR_FIRST = "unlock_car_first"
    """Locked while a car is connected (``0``, v2: ``Normal``)."""
    AUTOMATIC = "automatic"
    """Unlocked automatically after charging (``1``, v2: ``AutoUnlock``)."""
    LOCKED = "locked"
    """Always locked (``2``, v2: ``AlwaysLock``)."""


class Adapter(StrEnum):
    """Adapter in use (``adi``)."""

    NONE = "none"
    ADAPTER_16A = "16a"


class ForceState(StrEnum):
    """Force state (v2 ``frc``)."""

    NEUTRAL = "neutral"
    """The charger logic decides (schedules, PV surplus, ...)."""
    OFF = "off"
    ON = "on"


class PhaseMode(StrEnum):
    """Phase switch mode (v2 ``psm``)."""

    AUTO = "auto"
    ONE = "one"
    THREE = "three"


class LogicMode(StrEnum):
    """Charging mode set in the app (v2 ``lmo``)."""

    DEFAULT = "default"
    """Charge at once."""
    ECO = "eco"
    """Charge when the electricity price is low or with PV surplus."""
    NEXT_TRIP = "next_trip"
    """Charge the energy needed for the next trip in time."""


class CableUnlockStatus(StrEnum):
    """State of the cable lock (v2 ``cus``)."""

    UNKNOWN = "unknown"
    UNLOCKED = "unlocked"
    UNLOCK_FAILED = "unlock_failed"
    LOCKED = "locked"
    LOCK_FAILED = "lock_failed"
    UNLOCKED_POWER_OUTAGE = "unlocked_power_outage"
    """Unlocked because of a power outage."""


MIN_CURRENT = 6
"""Smallest charging current in A."""
MAX_CURRENT = 32
"""Largest charging current in A."""
