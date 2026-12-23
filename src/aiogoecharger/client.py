"""Asynchronous client for the local HTTP API of the go-eCharger."""

from __future__ import annotations

import asyncio
import json
import math
from datetime import time
from typing import TYPE_CHECKING, Any, Final, Self
from urllib.parse import quote

import aiohttp
from yarl import URL

from . import _v1, _v2
from .const import (
    MAX_CURRENT,
    MIN_CURRENT,
    AccessControl,
    ApiVersion,
    CableLockMode,
    ForceState,
    LogicMode,
    PhaseMode,
    StopMode,
)
from .exceptions import (
    GoeChargerConnectionError,
    GoeChargerNotSupportedError,
    GoeChargerResponseError,
    GoeChargerSetError,
)
from .models import ChargerInfo, ChargerStatus

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from types import TracebackType

DEFAULT_TIMEOUT: Final = 10.0
MAX_LED_BRIGHTNESS: Final = 255
MAX_COLOR: Final = 0xFFFFFF
BUTTON_STEPS: Final = 5
MAX_CHARGE_LIMIT_V1: Final = 6553.5  # uint16 in 0.1 kWh

# Characters that ``requests`` leaves as they are in a URL (``requote_uri``);
# the v1 request is sent exactly as the ``goecharger`` library sent it.
_V1_SAFE: Final = "!#$%&'()*+,/:;=?@[]~"
_V1_UNCHECKED: Final = frozenset({"alw"})


def _base_url(host: str) -> URL:
    host = host.strip()
    if not host:
        raise ValueError("host must be specified")
    url = URL(host) if "://" in host else URL(f"http://{host}")
    if not url.host:
        raise ValueError(f"invalid host: {host}")
    return url.with_path("").with_query(None).with_fragment(None)


def _check_finite(value: float, name: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value}")
    return value


def _check_current(current: int) -> int:
    if isinstance(current, bool) or not isinstance(current, int):
        raise TypeError("current must be an int")
    if not MIN_CURRENT <= current <= MAX_CURRENT:
        raise ValueError(f"current must be between {MIN_CURRENT} and {MAX_CURRENT} A")
    return current


class GoeCharger:
    """Client for one go-eCharger.

    ``host`` is the IP address or host name, optionally with port or
    ``http://``. Pass the ``aiohttp`` session of the application (in Home
    Assistant: ``async_get_clientsession(hass)``); without one, the client
    creates its own and closes it in :meth:`close`.

    Without ``api_version`` the version is detected on the first request.
    """

    def __init__(
        self,
        host: str,
        *,
        session: aiohttp.ClientSession | None = None,
        api_version: ApiVersion | None = None,
        request_timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the client."""
        self._base = _base_url(host)
        self._session = session
        self._close_session = False
        self._api_version = api_version
        self._request_timeout = request_timeout
        self._firmware: str | None = None

    @property
    def host(self) -> str:
        """Host (and port) of the charger."""
        return self._base.raw_authority

    @property
    def api_version(self) -> ApiVersion | None:
        """Version of the API, ``None`` until it is detected."""
        return self._api_version

    async def close(self) -> None:
        """Close the session if the client created it."""
        if self._session is not None and self._close_session:
            await self._session.close()
            self._session = None
            self._close_session = False

    async def __aenter__(self) -> Self:
        """Enter the async context."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the session on exit."""
        await self.close()

    # --- HTTP -----------------------------------------------------------

    async def _request(self, path_and_query: str) -> Any:
        """Send ``GET <path_and_query>`` (already encoded) and return the JSON."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._close_session = True
        url = URL(f"{self._base}{path_and_query}", encoded=True)
        try:
            async with asyncio.timeout(self._request_timeout):
                response = await self._session.get(url)
                async with response:
                    if response.status != 200:  # noqa: PLR2004
                        raise GoeChargerResponseError(
                            f"{url.path} answered with HTTP {response.status}"
                        )
                    text = await response.text()
        except TimeoutError as err:
            raise GoeChargerConnectionError(f"Timeout while connecting to {self.host}") from err
        except aiohttp.ClientError as err:
            raise GoeChargerConnectionError(f"Cannot connect to {self.host}: {err}") from err
        try:
            return json.loads(text)
        except ValueError as err:
            raise GoeChargerResponseError(f"{url.path} did not answer with JSON") from err

    async def _request_object(self, path_and_query: str) -> dict[str, Any]:
        data = await self._request(path_and_query)
        if not isinstance(data, dict):
            raise GoeChargerResponseError("The charger did not answer with a JSON object")
        return data

    # --- detection ------------------------------------------------------

    async def async_detect(self) -> ChargerInfo:
        """Detect the API version and return the identity of the charger.

        API v2 is preferred. If it is disabled (or not available), API v1 is used.
        """
        try:
            status = await self._request_object("/api/status?filter=" + ",".join(_v2.INFO_KEYS))
            if not _v2.is_charger(status):
                # Firmwares before 051.4 do not understand this filter
                status = await self._request_object("/api/status")
        except GoeChargerResponseError:
            return await self._detect_v1()
        if not _v2.is_charger(status):
            raise GoeChargerNotSupportedError("The device is not a go-eCharger (go-eController?)")
        self._api_version = ApiVersion.V2
        parsed = _v2.parse_status(status)
        self._firmware = parsed.firmware
        return ChargerInfo(
            api_version=ApiVersion.V2,
            serial_number=parsed.serial_number,
            firmware=parsed.firmware,
            model=parsed.model,
            variant=parsed.variant,
            friendly_name=parsed.friendly_name,
        )

    async def _detect_v1(self) -> ChargerInfo:
        status = await self._request_object("/status")
        if "car" not in status:
            raise GoeChargerResponseError("/status is not the status of a go-eCharger")
        parsed = _v1.parse_status(status)
        self._api_version = ApiVersion.V1
        self._firmware = parsed.firmware
        return ChargerInfo(
            api_version=ApiVersion.V1,
            serial_number=parsed.serial_number,
            firmware=parsed.firmware,
        )

    async def _version(self) -> ApiVersion:
        if self._api_version is None:
            await self.async_detect()
        assert self._api_version is not None  # noqa: S101
        return self._api_version

    # --- status ---------------------------------------------------------

    async def async_get_raw_status(self, keys: Iterable[str] | None = None) -> dict[str, Any]:
        """Return the status as sent by the charger.

        ``keys`` limits the answer of API v2 (``?filter=``); API v1 always
        sends all keys.
        """
        if await self._version() is ApiVersion.V1:
            return await self._request_object("/status")
        query = ""
        if keys is not None and _v2.supports_filter(self._firmware):
            query = "?filter=" + ",".join(quote(key, safe="") for key in keys)
        status = await self._request_object(f"/api/status{query}")
        if firmware := status.get("fwv"):
            self._firmware = str(firmware)
        return status

    async def async_get_status(self) -> ChargerStatus:
        """Return the status of the charger."""
        if await self._version() is ApiVersion.V1:
            return _v1.parse_status(await self.async_get_raw_status())
        return _v2.parse_status(await self.async_get_raw_status(_v2.STATUS_KEYS))

    # --- set ------------------------------------------------------------

    async def async_set_raw(self, values: Mapping[str, Any]) -> None:
        """Set keys of the API directly.

        API v1: one request per key, values are sent as text.
        API v2: one request; values are sent as JSON (``None`` = ``null``).

        Raises :class:`GoeChargerSetError` if the charger does not accept a value.
        """
        if not values:
            return
        if await self._version() is ApiVersion.V1:
            for key, value in values.items():
                await self._set_v1(key, value)
        else:
            await self._set_v2(values)

    async def _set_v1(self, key: str, value: Any) -> None:
        if isinstance(value, bool):
            text = "1" if value else "0"
        elif value is None or isinstance(value, (dict, list, float)):
            raise TypeError("API v1 values must be int or str")
        else:
            text = str(value)
        status = await self._request_object(
            f"/mqtt?payload={quote(key, safe=_V1_SAFE)}={quote(text, safe=_V1_SAFE)}"
        )
        # The answer is the status with the new value; an unchanged value
        # means that the charger did not accept it. "alw" is excluded: the
        # charging logic may change it right away (e.g. energy limit reached).
        if key in status and key not in _V1_UNCHECKED and str(status[key]) != text:
            raise GoeChargerSetError(key, f"the charger kept the value {status[key]!r}")

    async def _set_v2(self, values: Mapping[str, Any]) -> None:
        query = "&".join(
            f"{quote(key, safe='')}={quote(json.dumps(value, separators=(',', ':')), safe='')}"
            for key, value in values.items()
        )
        result = await self._request_object(f"/api/set?{query}")
        for key in values:
            answer = result.get(key)
            if answer is not True:
                raise GoeChargerSetError(key, str(answer) if answer is not None else "no answer")

    async def _require(self, version: ApiVersion, function: str) -> None:
        if await self._version() is not version:
            raise GoeChargerNotSupportedError(f"{function} needs API {version}")

    async def async_set_allow_charging(self, allow: bool) -> None:  # noqa: FBT001
        """Allow or stop charging.

        API v1: ``alw``. API v2: ``frc`` = neutral (the charger logic decides)
        or off; use :meth:`async_set_force_state` to force charging.
        """
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw({"alw": 1 if allow else 0})
        else:
            await self.async_set_force_state(ForceState.NEUTRAL if allow else ForceState.OFF)

    async def async_set_force_state(self, state: ForceState) -> None:
        """Set the force state (``frc``, API v2 only)."""
        await self._require(ApiVersion.V2, "Force state")
        value = {ForceState.NEUTRAL: 0, ForceState.OFF: 1, ForceState.ON: 2}[ForceState(state)]
        await self.async_set_raw({"frc": value})

    async def async_set_current(self, current: int, *, persist: bool = False) -> None:
        """Set the charging current in A (6-32).

        API v1: ``amx`` (not written to flash, for frequent changes such as
        PV charging) or, with ``persist=True``, ``amp``. API v2: ``amp``.
        """
        current = _check_current(current)
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw({"amp" if persist else "amx": current})
        else:
            await self.async_set_raw({"amp": current})

    async def async_set_absolute_max_current(self, current: int) -> None:
        """Set the largest current that can be set in A (``ama``, 6-32)."""
        await self.async_set_raw({"ama": _check_current(current)})

    async def async_set_charge_limit(self, energy: float | None) -> None:
        """Set the energy after which charging stops in kWh (``dwo``).

        ``None`` or ``0`` removes the limit. API v1 stores 0.1 kWh steps and
        uses the limit only with :attr:`StopMode.KWH`.
        """
        if energy is not None and (not math.isfinite(energy) or energy < 0):
            raise ValueError("energy must be 0 or more")
        if await self._version() is ApiVersion.V1:
            if energy is not None and energy > MAX_CHARGE_LIMIT_V1:
                raise ValueError(f"energy must be at most {MAX_CHARGE_LIMIT_V1} kWh")
            await self.async_set_raw({"dwo": round((energy or 0) * 10)})
        else:
            await self.async_set_raw({"dwo": round(energy * 1000, 3) if energy else None})

    async def async_set_stop_mode(self, mode: StopMode) -> None:
        """Set the automatic stop.

        API v1: ``stp``. API v2 has no stop mode: the charger stops by kWh
        when a charge limit is set. :attr:`StopMode.MANUAL` removes the
        charge limit; for :attr:`StopMode.KWH` set a charge limit with
        :meth:`async_set_charge_limit`.
        """
        mode = StopMode(mode)
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw({"stp": {StopMode.MANUAL: 0, StopMode.KWH: 2}[mode]})
        elif mode is StopMode.MANUAL:
            await self.async_set_raw({"dwo": None})
        else:
            raise GoeChargerNotSupportedError(
                "API v2 stops by kWh when a charge limit is set: set a charge limit"
            )

    async def async_set_cable_lock_mode(self, mode: CableLockMode) -> None:
        """Set the cable lock (``ust``)."""
        value = {
            CableLockMode.UNLOCK_CAR_FIRST: 0,
            CableLockMode.AUTOMATIC: 1,
            CableLockMode.LOCKED: 2,
        }[CableLockMode(mode)]
        await self.async_set_raw({"ust": value})

    async def async_set_access_control(self, mode: AccessControl) -> None:
        """Set who may start charging (v1 ``ast``, v2 ``acs``)."""
        mode = AccessControl(mode)
        if await self._version() is ApiVersion.V1:
            value = {AccessControl.OPEN: 0, AccessControl.RFID_APP: 1, AccessControl.AUTOMATIC: 2}
            await self.async_set_raw({"ast": value[mode]})
            return
        if mode is AccessControl.AUTOMATIC:
            raise GoeChargerNotSupportedError("Access control 'automatic' needs API v1")
        await self.async_set_raw({"acs": 0 if mode is AccessControl.OPEN else 1})

    async def async_set_led_brightness(self, brightness: int) -> None:
        """Set the LED brightness (``lbr``, 0 = off ... 255)."""
        if not 0 <= brightness <= MAX_LED_BRIGHTNESS:
            raise ValueError(f"brightness must be between 0 and {MAX_LED_BRIGHTNESS}")
        await self.async_set_raw({"lbr": int(brightness)})

    async def async_set_led_auto_off(self, auto_off: bool) -> None:  # noqa: FBT001
        """Turn the LED off 10 s after the last change (``lse``)."""
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw({"lse": 1 if auto_off else 0})
        else:
            await self.async_set_raw({"lse": bool(auto_off)})

    async def async_set_led_colors(
        self,
        *,
        standby: int | None = None,
        charging: int | None = None,
        finished: int | None = None,
    ) -> None:
        """Set LED colors as ``0xRRGGBB`` (``cid``, ``cch``, ``cfi``).

        API v1 takes the color as number, API v2 as text ``"#RRGGBB"``.
        """
        colors = {}
        for key, color in (("cid", standby), ("cch", charging), ("cfi", finished)):
            if color is None:
                continue
            if not 0 <= color <= MAX_COLOR:
                raise ValueError("color must be between 0x000000 and 0xFFFFFF")
            colors[key] = int(color)
        if not colors:
            return
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw(colors)
        else:
            await self.async_set_raw({key: f"#{color:06X}" for key, color in colors.items()})

    async def async_set_button_current(self, step: int, current: int) -> None:
        """Set a current level of the button in A (v1 ``al1`` ... ``al5``, v2 ``clp``).

        ``0`` skips the level. API v2 stores all levels in one list, so the
        current list is read first.
        """
        if not 1 <= step <= BUTTON_STEPS:
            raise ValueError(f"step must be between 1 and {BUTTON_STEPS}")
        if current != 0:
            _check_current(current)
        if await self._version() is ApiVersion.V1:
            await self.async_set_raw({f"al{step}": current})
            return
        levels = (await self.async_get_raw_status(["clp"])).get("clp")
        if not isinstance(levels, list) or len(levels) != BUTTON_STEPS:
            raise GoeChargerNotSupportedError("The charger sends no button currents (clp)")
        levels = list(levels)
        levels[step - 1] = current
        await self.async_set_raw({"clp": levels})

    async def async_set_phase_mode(self, mode: PhaseMode) -> None:
        """Set the phase switch mode (``psm``, API v2 only)."""
        await self._require(ApiVersion.V2, "Phase mode")
        value = {PhaseMode.AUTO: 0, PhaseMode.ONE: 1, PhaseMode.THREE: 2}[PhaseMode(mode)]
        await self.async_set_raw({"psm": value})

    async def async_set_logic_mode(self, mode: LogicMode) -> None:
        """Set the charging mode: default, eco or next trip (``lmo``, API v2 only)."""
        await self._require(ApiVersion.V2, "Logic mode")
        value = {LogicMode.DEFAULT: 3, LogicMode.ECO: 4, LogicMode.NEXT_TRIP: 5}[LogicMode(mode)]
        await self.async_set_raw({"lmo": value})

    async def async_set_eco_max_price(self, price: float) -> None:
        """Set the price in ct/kWh below which eco mode charges (``awp``, API v2 only)."""
        await self._require(ApiVersion.V2, "Eco price")
        await self.async_set_raw({"awp": _check_finite(price, "price")})

    async def async_set_use_pv_surplus(self, use: bool) -> None:  # noqa: FBT001
        """Charge with PV surplus in eco mode (``fup``, API v2 only)."""
        await self._require(ApiVersion.V2, "PV surplus")
        await self.async_set_raw({"fup": bool(use)})

    async def async_set_pv_starting_power(self, power: float) -> None:
        """Set the PV surplus in W from which charging starts (``fst``, API v2 only)."""
        await self._require(ApiVersion.V2, "PV starting power")
        power = _check_finite(power, "power")
        if power < 0:
            raise ValueError(f"power must be at least 0, got {power}")
        await self.async_set_raw({"fst": power})

    async def async_set_next_trip_time(self, departure: time) -> None:
        """Set the departure time of the next trip mode (``att``, API v2 only).

        Local time of the charger; seconds since the start of the day.
        """
        await self._require(ApiVersion.V2, "Next trip time")
        if not isinstance(departure, time):
            raise TypeError(f"departure must be a datetime.time, got {departure!r}")
        await self.async_set_raw(
            {"att": departure.hour * 3600 + departure.minute * 60 + departure.second}
        )

    async def async_set_next_trip_energy(self, energy: float) -> None:
        """Set the energy in kWh to charge until the departure (``ate``, API v2 only)."""
        await self._require(ApiVersion.V2, "Next trip energy")
        energy = _check_finite(energy, "energy")
        if energy < 0:
            raise ValueError(f"energy must be at least 0, got {energy}")
        await self.async_set_raw({"ate": round(energy * 1000)})

    async def async_reboot(self) -> None:
        """Restart the charger (``rst``, API v2 only)."""
        await self._require(ApiVersion.V2, "Reboot")
        await self.async_set_raw({"rst": 1})
