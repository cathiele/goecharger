"""Helpers to read values of a status safely.

The charger sends numbers as strings (API v1), numbers (API v2) or not at
all. A value that cannot be read is ``None``; it never raises.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping


def to_float(value: Any) -> float | None:
    """Return the value as float, or ``None``."""
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def to_int(value: Any) -> int | None:
    """Return the value as int, or ``None``."""
    result = to_float(value)
    if result is None:
        return None
    return int(result)


def to_bool(value: Any) -> bool | None:
    """Return ``"1"``/``1``/``true`` as ``True`` and ``"0"``/``0``/``false`` as ``False``."""
    if isinstance(value, bool):
        return value
    number = to_int(value)
    if number in (0, 1):
        return bool(number)
    return None


def to_str(value: Any) -> str | None:
    """Return the value as string, or ``None``."""
    if value is None or isinstance(value, (dict, list)):
        return None
    return str(value)


def get_float(status: Mapping[str, Any], key: str, factor: float = 1.0) -> float | None:
    """Return ``status[key] * factor`` as float, or ``None``."""
    value = to_float(status.get(key))
    return None if value is None else value * factor


def get_int(status: Mapping[str, Any], key: str) -> int | None:
    """Return ``status[key]`` as int, or ``None``."""
    return to_int(status.get(key))


def get_bool(status: Mapping[str, Any], key: str) -> bool | None:
    """Return ``status[key]`` as bool, or ``None``."""
    return to_bool(status.get(key))


def get_str(status: Mapping[str, Any], key: str) -> str | None:
    """Return ``status[key]`` as string, or ``None``."""
    return to_str(status.get(key))


def get_list(status: Mapping[str, Any], key: str) -> list[Any]:
    """Return ``status[key]`` if it is a list, else an empty list."""
    value = status.get(key)
    return value if isinstance(value, list) else []


def get_temperatures(status: Mapping[str, Any]) -> tuple[tuple[float | None, ...], float | None]:
    """Return the sensors of ``tma`` (``None`` where a sensor sends ``null``) and their mean.

    The position is kept, so that index 1 is always the second sensor.
    """
    temperatures = tuple(to_float(item) for item in get_list(status, "tma"))
    values = [value for value in temperatures if value is not None]
    return temperatures, (round(sum(values) / len(values), 2) if values else None)


def round_or_none(value: float | None, digits: int) -> float | None:
    """Round a value that may be ``None``."""
    return None if value is None else round(value, digits)
