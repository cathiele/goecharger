"""Record the status of a charger as test fixture, without personal data.

Usage:

    python scripts/record_status.py 192.168.1.50 --label charging

Writes ``tests/fixtures/v1/<...>.json`` (API v1, ``/status``) and, if the
charger has API v2 enabled, ``tests/fixtures/v2/<...>.json`` (full
``/api/status``). Serial number, Wi-Fi names, keys, card IDs, IP and MAC
addresses are replaced. Check the files before you share them.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from aiogoecharger import ApiVersion, GoeCharger, GoeChargerError

FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
REDACTED = "**REDACTED**"

# Keys that are replaced in both API versions
SECRET_KEYS = {
    # API v1
    "sse", "wss", "wke", "wak", "mcs", "mcu", "mck", "tme",
    *(f"rc{c}" for c in "ard456789" + "1"),
    *(f"rn{c}" for c in "amne456789" + "1"),
    # API v2
    "fna", "ccw", "wifis", "scan", "host", "hostname", "mac", "ip", "dns", "nif",
    "cak", "ocppu", "ocppck", "ocppcc", "mqcc", "msc", "mcca", "loc", "utc", "tse",
    "ocu", "cards", "data", "dll", "bssid", "ssid", "wsc", "wsm", "wsl",
    *(f"c{i}n" for i in range(10)),
    *(f"c{i}i" for i in range(10)),
}  # fmt: skip
SERIAL = "000000"


def anonymize(status: dict[str, Any]) -> dict[str, Any]:
    """Return the status without personal data."""
    result: dict[str, Any] = {}
    for key, value in status.items():
        if key == "sse":
            result[key] = SERIAL
        elif key in SECRET_KEYS:
            result[key] = None if value is None else REDACTED
        elif isinstance(value, str) and re.search(
            r"\d+\.\d+\.\d+\.\d+|([0-9a-f]{2}:){5}", value, re.IGNORECASE
        ):
            result[key] = REDACTED
        else:
            result[key] = value
    return result


def write(api: str, status: dict[str, Any], *, hardware: str, label: str, source: str) -> Path:
    """Write one fixture file and return its path."""
    firmware = str(status.get("fwv", "unknown"))
    name = re.sub(r"[^a-z0-9.]+", "_", f"{hardware}_fw{firmware}_{label}".lower()).strip("_")
    path = FIXTURES / api / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "hardware": hardware,
        "firmware": firmware,
        "label": label,
        "recorded": dt.datetime.now(dt.UTC).date().isoformat(),
        "source": f"{source}, anonymized by record_status.py",
    }
    path.write_text(json.dumps({"_meta": meta, "status": anonymize(status)}, indent=2) + "\n")
    return path


async def record(host: str, label: str, hardware: str) -> None:
    """Record API v1 and v2 of one charger."""
    async with GoeCharger(host, api_version=ApiVersion.V1) as v1:
        try:
            status = await v1.async_get_raw_status()
            source = "GET /status (API v1)"
            print("API v1:", write("v1", status, hardware=hardware, label=label, source=source))
        except GoeChargerError as err:
            print("API v1 not available:", err)
    async with GoeCharger(host, api_version=ApiVersion.V2) as v2:
        try:
            status = await v2.async_get_raw_status()
            source = "GET /api/status (API v2)"
            print("API v2:", write("v2", status, hardware=hardware, label=label, source=source))
        except GoeChargerError as err:
            print("API v2 not available:", err)


def main() -> None:
    """Parse the arguments and record."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("host", help="IP address or host name of the charger")
    parser.add_argument("--label", default="idle", help="state, e.g. idle, connected, charging")
    parser.add_argument(
        "--hardware", default="v3", help="hardware version, e.g. v2, v3, v4, gemini"
    )
    args = parser.parse_args()
    asyncio.run(record(args.host, args.label, args.hardware))


if __name__ == "__main__":
    main()
