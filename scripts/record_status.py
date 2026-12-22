"""Record the status of a go-eCharger as test fixture, without personal data.

Needs only Python 3.8 or newer, no other packages. Usage:

    python3 record_status.py 192.168.1.50 --label charging

Reads ``GET /status`` (API v1) and ``GET /api/status`` (API v2) and writes
one JSON file per API that answers to ``--out`` (default: ``tests/fixtures``
when run in the repository, otherwise ``./goe-fixtures``). Serial number,
Wi-Fi names, keys, card names and IDs, URLs, IP and MAC addresses are
replaced. Check the files before you share them.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
REDACTED = "**REDACTED**"
SERIAL = "000000"
TIMEOUT = 10

# Keys with personal data (API v1 and v2)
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
PERSONAL_TEXT = re.compile(
    r"\d+\.\d+\.\d+\.\d+|([0-9a-f]{2}:){5}|://|@", re.IGNORECASE
)  # IP, MAC, URL, e-mail


def _replace_serial(value: Any, serial: str) -> Any:
    """Replace the serial number wherever it appears (e.g. MQTT topic ``mtp``)."""
    if isinstance(value, str):
        return value.replace(serial, SERIAL)
    if isinstance(value, list):
        return [_replace_serial(item, serial) for item in value]
    if isinstance(value, dict):
        return {key: _replace_serial(item, serial) for key, item in value.items()}
    return value


def anonymize(status: dict[str, Any]) -> dict[str, Any]:
    """Return the status without personal data."""
    result: dict[str, Any] = {}
    for key, value in status.items():
        if key == "sse":
            result[key] = SERIAL
        elif key in SECRET_KEYS:
            result[key] = None if value is None else REDACTED
        elif isinstance(value, str) and PERSONAL_TEXT.search(value):
            result[key] = REDACTED
        else:
            result[key] = value
    serial = str(status.get("sse") or "")
    if len(serial) >= 4:  # noqa: PLR2004
        result = _replace_serial(result, serial)
    return result


def fetch(url: str) -> dict[str, Any]:
    """Return the JSON object at the URL."""
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise TypeError("not a JSON object")
    return data


def write(out: Path, api: str, status: dict[str, Any], *, hardware: str, label: str) -> Path:
    """Write one fixture file and return its path."""
    firmware = str(status.get("fwv", "unknown"))
    name = re.sub(r"[^a-z0-9.]+", "_", f"{hardware}_fw{firmware}_{label}".lower()).strip("_")
    path = out / api / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    source = "GET /status (API v1)" if api == "v1" else "GET /api/status (API v2)"
    meta = {
        "hardware": hardware,
        "firmware": firmware,
        "label": label,
        "recorded": dt.datetime.now(dt.timezone.utc).date().isoformat(),  # noqa: UP017
        "source": f"{source}, anonymized by record_status.py",
    }
    path.write_text(json.dumps({"_meta": meta, "status": anonymize(status)}, indent=2) + "\n")
    return path


def record(host: str, *, label: str, hardware: str, out: Path) -> int:
    """Record API v1 and v2 of one charger; return the number of files written."""
    base = host if "://" in host else f"http://{host}"
    written = 0
    for api, path in (("v1", "/status"), ("v2", "/api/status")):
        try:
            status = fetch(base.rstrip("/") + path)
        except (OSError, ValueError, TypeError) as err:
            print(f"API {api}: not available ({err})")
            continue
        print(f"API {api}:", write(out, api, status, hardware=hardware, label=label))
        written += 1
    return written


def main() -> None:
    """Parse the arguments and record."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("host", help="IP address or host name of the charger")
    parser.add_argument("--label", default="idle", help="state, e.g. idle, connected, charging")
    parser.add_argument("--hardware", default="v3", help="hardware, e.g. v2, v3, v4, gemini")
    parser.add_argument("--out", type=Path, help="folder for the files")
    args = parser.parse_args()
    out = args.out or (REPO_FIXTURES if REPO_FIXTURES.is_dir() else Path("goe-fixtures"))
    if not record(args.host, label=args.label, hardware=args.hardware, out=out):
        raise SystemExit("No API answered. Is the local HTTP API enabled in the go-e app?")


if __name__ == "__main__":
    main()
