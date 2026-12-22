"""Exceptions of the go-eCharger client."""

from __future__ import annotations


class GoeChargerError(Exception):
    """Base class for all errors of this library."""


class GoeChargerConnectionError(GoeChargerError):
    """The charger could not be reached or did not answer in time."""


class GoeChargerResponseError(GoeChargerError):
    """The charger answered, but not with the expected JSON.

    This happens for example when the local HTTP API is disabled in the app.
    """


class GoeChargerSetError(GoeChargerError):
    """The charger did not accept a value."""

    def __init__(self, key: str, message: str) -> None:
        """Initialize the error for the key that was not accepted."""
        super().__init__(f"Setting '{key}' failed: {message}")
        self.key = key


class GoeChargerNotSupportedError(GoeChargerError):
    """The function is not available with the API version of the charger."""
