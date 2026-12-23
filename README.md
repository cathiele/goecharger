# aiogoecharger

Asynchronous Python client for the **local HTTP API v1 and v2** of the
[go-eCharger](https://go-e.com) wallbox.

[![CI](https://github.com/vistalba/aiogoecharger/actions/workflows/ci.yml/badge.svg)](https://github.com/vistalba/aiogoecharger/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/aiogoecharger)](https://pypi.org/project/aiogoecharger/)

- `asyncio` and `aiohttp`; the session of the application can be passed in
- API v1 (`/status`, `/mqtt`) and API v2 (`/api/status`, `/api/set`), detected automatically
- one data model for both versions, with the same units (A, V, W, kWh, °C)
- fully typed (`py.typed`, mypy strict), no other dependencies
- checks that the charger accepted a value

It is the successor of [`goecharger`](https://github.com/cathiele/goecharger)
by Carsten Thiele, which is synchronous and only knows API v1.

## Installation

```bash
pip install aiogoecharger
```

Python 3.13 or newer.

## Usage

```python
import asyncio

from aiogoecharger import CarState, GoeCharger


async def main() -> None:
    async with GoeCharger("192.168.1.50") as charger:
        info = await charger.async_detect()
        print(info.api_version, info.serial_number, info.firmware)

        status = await charger.async_get_status()
        print(status.car_state, status.current, status.measurements)

        if status.car_state is CarState.WAIT_CAR:
            await charger.async_set_current(10)
            await charger.async_set_allow_charging(True)


asyncio.run(main())
```

With an existing session (for example in Home Assistant):

```python
charger = GoeCharger(host, session=async_get_clientsession(hass), api_version=ApiVersion.V2)
```

`host` is an IP address or host name, optionally with port (`192.168.1.50:8080`)
or `http://`. Without `api_version`, the version is detected with the first
request: API v2 if it is enabled, otherwise API v1.

### Enable the API

The local HTTP API is off by default. Enable it in the go-e app under the
advanced Internet settings: *Local HTTP API v2* (hardware v3 and newer) and/or
*Local HTTP API v1* (on hardware v2: *HTTP API*).

## Methods

| Method | API v1 | API v2 |
|---|---|---|
| `async_detect()` | `/status` | `/api/status?filter=sse,fwv,typ,var,fna,car` |
| `async_get_status()` | `/status` | `/api/status?filter=...` (only the keys used) |
| `async_get_raw_status(keys=None)` | `/status` | `/api/status[?filter=keys]` |
| `async_set_raw({key: value})` | `/mqtt?payload=key=value` per key | `/api/set?key=<json>&...` |
| `async_set_allow_charging(bool)` | `alw` 1/0 | `frc` 0 (neutral) / 1 (off) |
| `async_set_force_state(ForceState)` | – | `frc` 0/1/2 |
| `async_set_current(A, persist=False)` | `amx` (with `persist`: `amp`) | `amp` |
| `async_set_absolute_max_current(A)` | `ama` | `ama` |
| `async_set_charge_limit(kWh or None)` | `dwo` in 0.1 kWh | `dwo` in Wh, `null` = off |
| `async_set_stop_mode(StopMode)` | `stp` 0/2 | `MANUAL`: `dwo` = `null`; `KWH`: set a charge limit instead |
| `async_set_cable_lock_mode(CableLockMode)` | `ust` | `ust` |
| `async_set_access_control(AccessControl)` | `ast` 0/1/2 | `acs` 0/1 |
| `async_set_led_brightness(0-255)` | `lbr` | `lbr` |
| `async_set_led_auto_off(bool)` | `lse` 1/0 | `lse` true/false |
| `async_set_led_colors(standby=, charging=, finished=)` | `cid`, `cch`, `cfi` (number) | `cid`, `cch`, `cfi` (`"#RRGGBB"`) |
| `async_set_button_current(step, A)` | `al1` ... `al5` | `clp` (list, read and written) |
| `async_set_phase_mode(PhaseMode)` | – | `psm` 0/1/2 |
| `async_set_logic_mode(LogicMode)` | – | `lmo` 3/4/5 (default, eco, next trip) |
| `async_set_eco_max_price(ct/kWh)` | – | `awp` |
| `async_set_use_pv_surplus(bool)` | – | `fup` |
| `async_set_pv_starting_power(W)` | – | `fst` |
| `async_set_next_trip_time(datetime.time)` | – | `att` (seconds since the start of the day) |
| `async_set_next_trip_energy(kWh)` | – | `ate` (Wh) |
| `async_reboot()` | – | `rst` |

Currents are whole amperes from 6 to 32; other values raise `ValueError`.
A function that the API version does not offer raises `GoeChargerNotSupportedError`.

**Checked writes.** API v1 answers with the full status; if the value did not
change, the charger did not accept it and `GoeChargerSetError` is raised
(`alw` is not checked: the charging logic may change it right away). API v2
answers per key with `true` or an error text.

**`amx` vs. `amp` (API v1).** `amp` is written to flash, `amx` is not (it goes
back to `amp` after a restart). The default (`amx`) is meant for values that
change often, for example PV surplus charging. `current` is `amx` while it is
above 0, else `amp`: firmware 042 (hardware v2) does not update `amp` with
`amx`.

**Allow charging (API v2).** API v2 has no writable `alw`.
`async_set_allow_charging(True)` sets `frc` to *neutral*, so the charger logic
(schedules, PV surplus, ...) decides; `False` sets *off*. To force charging use
`async_set_force_state(ForceState.ON)`.

## Status

`async_get_status()` returns a `ChargerStatus`. A value is `None` when the
charger does not send it.

| Field | Unit | API v1 | API v2 |
|---|---|---|---|
| `car_state` | `CarState` | `car` | `car` (adds `error`, `unknown`) |
| `error`, `error_code` | `ChargerError`, int | `err` | `err` (other codes than v1) |
| `allow_charging` | bool | `alw` | `alw` |
| `force_state` | `ForceState` | – | `frc` |
| `access_control` | `AccessControl` | `ast` | `acs` |
| `stop_mode` | `StopMode` | `stp` | derived: `kwh` when `dwo` is set |
| `current` | A | `amx` if above 0, else `amp` | `amp` |
| `absolute_max_current` | A | `ama` | `ama` |
| `allowed_current` | A | – | `acu` |
| `cable_max_current` | A | `cbl` | `cbl` |
| `cable_lock_mode` | `CableLockMode` | `ust` | `ust` |
| `adapter` | `Adapter` | `adi` | `adi` |
| `phases` | `Phases` | `pha` (bits) | `pha` (list of 6) |
| `phase_mode` | `PhaseMode` | – | `psm` |
| `temperatures`, `temperature` | °C | `tma`, `tmp` | `tma` |
| `session_energy` | kWh | `dws` (10 Ws) | `wh` (Wh) |
| `charge_limit` | kWh | `dwo` (0.1 kWh) | `dwo` (Wh) |
| `energy_total` | kWh | `eto` (0.1 kWh) | `eto` (Wh) |
| `energy_by_card` | kWh | `eca` ... `ec1` | `c0e` ... `c9e` (older: `cards`) |
| `unlocked_by_card` | – | `uby` | `trx` |
| `measurements` | V, A, W, % | `nrg` (0.1 A, 0.1 kW, 0.01 kW) | `nrg` |
| `wifi_connected`, `wifi_ssid` | – | `wst`, `wss` | `wst`, `ccw.ssid` |
| `wifi_enabled` | bool | `wen` | – |
| `rssi` | dBm | – | `rssi` |
| `led_brightness`, `led_auto_off` | – | `lbr`, `lse` | `lbr`, `lse` |
| `button_currents` | A | `al1` ... `al5` | `clp` |
| `timezone_offset`, `timezone_dst_offset` | h | `tof` - 100, `tds` | `tof` (minutes), `tds` |
| `reboot_counter`, `uptime_ms` | –, ms | `rbc`, `rbt` | `rbc`, `rbt` |
| `model`, `variant`, `friendly_name` | –, kW, – | – | `typ`, `var`, `fna` |
| `charging_reason` | – | – | `modelStatus` |
| `logic_mode` | `LogicMode` | – | `lmo` |
| `eco_max_price` | ct/kWh | – | `awp` |
| `use_pv_surplus`, `pv_starting_power` | –, W | – | `fup`, `fst` |
| `next_trip_time`, `next_trip_energy` | `datetime.time`, kWh | – | `att`, `ate` |
| `charging_duration` | s | – | `cdi` (current or last charging) |
| `power_average` | W | – | `tpa` (30 s) |
| `grid_frequency` | Hz | – | `fhz` (`None` if the charger sends 0) |
| `session_energy_solar`, `_grid`, `_battery`, `_other` | kWh | – | `whs`, `whg`, `whb`, `who` |
| `cable_unlock_status` | `CableUnlockStatus` | – | `cus` |
| `raw` | – | full answer | answer |

## Errors

All errors derive from `GoeChargerError`:

- `GoeChargerConnectionError`: not reachable, timeout (default 10 s)
- `GoeChargerResponseError`: HTTP error or no JSON (for example API disabled)
- `GoeChargerSetError`: a value was not accepted (`.key`)
- `GoeChargerNotSupportedError`: not available with this API version, or the device is not a charger (go-eController)

## Migrating from `goecharger`

| `goecharger` (sync) | `aiogoecharger` |
|---|---|
| `GoeCharger(host).requestStatus()` | `await GoeCharger(host).async_get_status()` |
| `setAllowCharging(b)` | `async_set_allow_charging(b)` |
| `setTmpMaxCurrent(a)` | `async_set_current(a)` |
| `setMaxCurrent(a)` | `async_set_current(a, persist=True)` |
| `setAbsoluteMaxCurrent(a)` | `async_set_absolute_max_current(a)` |
| `setChargeLimit(kwh)` | `async_set_charge_limit(kwh)` |
| `setAutoStop(b)` | `async_set_stop_mode(StopMode.KWH)` / `StopMode.MANUAL` |
| `setCableLockMode(m)` | `async_set_cable_lock_mode(CableLockMode...)` |
| `setAccessType(t)` | `async_set_access_control(AccessControl...)` |
| `setStandbyColor`, `setChargingActiveColor`, `setChargingFinishedColor` | `async_set_led_colors(...)` |
| `setLedBrightness(b)` | `async_set_led_brightness(b)` |
| `setLedAutoTurnOff(b)` | `async_set_led_auto_off(b)` |
| `setButtonCurrentValue(s, a)` | `async_set_button_current(s, a)` |

The same requests reach the charger and the same values are read, with
these intentional differences:

- **Values out of range** raise `ValueError` (before: silently clamped to 6-32 A or 0-255).
- **Charge limit** is rounded to 0.1 kWh (before: cut off, 2.29 kWh became 2.2).
- **LED auto off** sets `lse` as documented (before: `r2x`, which is not an API v1 key).
- **Unreachable charger** raises `GoeChargerConnectionError` (before: a status with zeros).
- **No cut-off values**: voltage, current, power and power factor keep their decimals; missing temperatures are `None`, not 0.
- **Units**: power in W (before: kW).

## Network

- Only the local HTTP API is used: plain HTTP on port 80 in the local network, no cloud.
- The WebSocket connections in go-e's [network configuration](https://github.com/goecharger/network-configuration)
  (`wss://iot.v3.go-e.io`, `wss://app.v3.go-e.io`) are between the charger,
  the go-e cloud and the app. There is no documented local WebSocket, so they
  are not used. The local API keeps working when the cloud connection is disabled.
- go-e recommends polling API v1 at most every 5 s. The charger logic runs
  once per second; a new value shows in the status after about 1 s (API v2).
- `/api/status` without filter is heavy for the charger; `async_get_status()`
  only asks for the keys it uses.
- The go-e app finds the charger with mDNS (multicast); app and charger must be in the same subnet.

## Checked with a real charger

`tests/fixtures/*/v4_fw60.6_{connected,charging}.json` were recorded from one
charger (hardware v4, 11 kW, firmware 60.6), each time via API v1 and v2 at
the same moment. `test_v1_and_v2_agree` checks that both give the same values.
This confirmed:

- units: `wh` in Wh = `dws` × 10 Ws, `eto` in Wh = 100 × v1 `eto`, `c0e` ... `c9e` in Wh
- `nrg` (API v2): current in A, power in W, power factor in % (API v1: 0.1 A,
  0.1 kW, 0.01 kW for the total, cut off to whole numbers)
- `pha` (API v2) is a list in the order of the v1 bits: L1-L3 after, then L1-L3 before the contactor
- with `stp` off, API v1 keeps `dwo`, API v2 sends `dwo: null`
- `tof` (API v2) is in minutes, LED colors are `"#RRGGBB"`, `clp` holds the button levels
- `psm` exists although it is not in the official key table: `1` while
  charging on one phase (`fsp: true`), `2` for three phases

Not supported: `hsa` (`httpStaAuthentication`, not documented) and the go-eController.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . --group dev
pytest --cov          # 100 % coverage required
ruff format --check src tests scripts && ruff check src tests scripts
mypy
```

The tests start a simulated charger (`tests/fake_charger.py`) that behaves as
described in the API documentation and records every request.

### Recording a charger

The script needs only Python 3.8 or newer and no packages, so it also runs on
a Raspberry Pi without installing this library:

```bash
curl -O https://raw.githubusercontent.com/vistalba/aiogoecharger/main/scripts/record_status.py
python3 record_status.py 192.168.1.50 --label charging --hardware v3
```

It writes the status of API v1 and v2 (`./goe-fixtures/`, in the repository
`tests/fixtures/`), without serial number, Wi-Fi names, keys, card names and
IDs, URLs, IP and MAC addresses. Check the files and open a pull request.

## Releasing

1. Set `version` in `pyproject.toml` and merge to `main`.
2. Create a GitHub release with the tag `v<version>` (for example `v0.1.0`).
3. The workflow `release.yml` builds the package and publishes it to PyPI
   with [Trusted Publishing](https://docs.pypi.org/trusted-publishers/), without a token.

One-time setup on pypi.org: *Account → Publishing → Add a new pending
publisher*: project `aiogoecharger`, owner `vistalba`, repository
`aiogoecharger`, workflow `release.yml`, environment `pypi`. In GitHub,
create the environment `pypi` (*Settings → Environments*).

## References

- [go-eCharger API v1](https://github.com/goecharger/go-eCharger-API-v1)
- [go-eCharger API v2](https://github.com/goecharger/go-eCharger-API-v2)
- [go-eController API](https://github.com/goecharger/go-eController-API) (not supported)
- [go-e network configuration](https://github.com/goecharger/network-configuration)

## License

MIT. Based on [`goecharger`](https://github.com/cathiele/goecharger) by Carsten Thiele.
