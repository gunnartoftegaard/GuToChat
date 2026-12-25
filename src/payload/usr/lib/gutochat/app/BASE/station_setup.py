"""Station and call sign for the Base in the package (2.5.0): reading, checking and saving.

No Tk here. The values live in the registered configuration (/etc/gutochat/base/config.json, owned by root):
the station block (call sign, iGate SSID, APRS-IS server and port), station_callsign and the position for the
APRS-IS filter (map_aprs_live_latitude/_longitude/_radius_km). Saving runs the package's own administrator command
through pkexec (`admin.py station base …`): it checks the values with the same rules, keeps a copy of the previous
file, restarts the role and puts the old file back if that fails. No fixed helper, no sudo, no home directory."""
from __future__ import annotations

import json
import subprocess

import station_identity

ADMIN = "/usr/lib/gutochat/admin.py"
POSITION_KEYS = ("map_aprs_live_latitude", "map_aprs_live_longitude", "map_aprs_live_radius_km")
DEFAULT_RADIUS_KM = 200.0
MAX_RADIUS_KM = 1000.0


class StationSetupError(ValueError):
    """A stable, upper-case reason code."""


def _number(text: object, code: str) -> float:
    raw = str(text).strip().replace(",", ".")
    try:
        return float(raw)       # nan and inf fail the range checks below
    except ValueError as exc:
        raise StationSetupError(code) from exc


def parse_position(latitude: object, longitude: object, radius_km: object):
    """(lat, lon, radius) rounded as stored, or None when both coordinates are empty (no position)."""
    if not str(latitude).strip() and not str(longitude).strip():
        return None
    lat = _number(latitude, "LATITUDE_INVALID")
    lon = _number(longitude, "LONGITUDE_INVALID")
    radius = _number(radius_km if str(radius_km).strip() else DEFAULT_RADIUS_KM, "RADIUS_INVALID")
    if not -90.0 <= lat <= 90.0:
        raise StationSetupError("LATITUDE_INVALID")
    if not -180.0 <= lon <= 180.0:
        raise StationSetupError("LONGITUDE_INVALID")
    if not 1.0 <= radius <= MAX_RADIUS_KM:
        raise StationSetupError("RADIUS_INVALID")
    return round(lat, 6), round(lon, 6), round(radius, 1)


def read_position(config: dict) -> dict:
    def value(key):
        raw = config.get(key)
        return "" if raw in (None, "") else str(raw)
    return dict(latitude=value(POSITION_KEYS[0]), longitude=value(POSITION_KEYS[1]),
                radius_km=value(POSITION_KEYS[2]) or str(DEFAULT_RADIUS_KM),
                uses_position=bool(config.get("map_aprs_live_enabled", False)))


def read_station(config: dict) -> dict:
    block = config.get("station") if isinstance(config.get("station"), dict) else {}
    aprs = block.get("aprs_is") if isinstance(block.get("aprs_is"), dict) else {}
    return dict(callsign=str(block.get("callsign") or config.get("station_callsign") or ""),
                igate_ssid=str(aprs.get("igate_ssid", station_identity.DEFAULT_IGATE_SSID)),
                server=str(aprs.get("server", station_identity.DEFAULT_SERVER)),
                port=str(aprs.get("port", station_identity.DEFAULT_PORT)))


def parse_station(callsign: object, igate_ssid: object, server: object, port: object) -> dict:
    """The station block for these values, or StationSetupError with station_identity's reason code."""
    try:
        port_value = int(str(port).strip())
    except ValueError as exc:
        raise StationSetupError("APRS_IS_PORT_INVALID") from exc
    block = dict(callsign=str(callsign).strip().upper(),
                 aprs_is=dict(server=str(server).strip(), port=port_value, igate_ssid=str(igate_ssid).strip().upper()))
    checked = station_identity.from_config(dict(station=block))
    if checked.error:
        raise StationSetupError(checked.error)
    return block


def save_command(block: dict, position) -> list[str]:
    """The fixed argv for `admin.py station base`; values are separate arguments, never a shell string."""
    aprs = block["aprs_is"]
    args = ["/usr/bin/pkexec", "/usr/bin/python3", "-I", ADMIN, "station", "base",
            "--callsign", block["callsign"], "--igate-ssid", aprs["igate_ssid"],
            "--server", aprs["server"], "--port", str(aprs["port"])]
    if position is not None:
        args += ["--latitude", repr(position[0]), "--longitude", repr(position[1]), "--radius-km", repr(position[2])]
    return args


def run_admin(args: list[str], run=subprocess.run) -> dict:
    """Run the administrator command; never raises. pkexec: 126 = cancelled, 127 = not authorised."""
    try:
        done = run(args, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return dict(ok=False, reason="ADMIN_COMMAND_FAILED")
    if done.returncode == 126:
        return dict(ok=False, reason="CANCELLED")
    if done.returncode == 127:
        return dict(ok=False, reason="NOT_AUTHORISED")
    try:
        result = json.loads((done.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return dict(ok=False, reason="ADMIN_NO_RESULT")
    if not isinstance(result, dict):
        return dict(ok=False, reason="ADMIN_NO_RESULT")
    if done.returncode == 0 and result.get("state") in ("STATION_SAVED", "UNCHANGED"):
        return dict(result, ok=True)
    return dict(result, ok=False, reason=str(result.get("reason") or "OPERATION_FAILED"))


def save(block: dict, position, run=subprocess.run) -> dict:
    return run_admin(save_command(block, position), run)


def take_into_use(app, block: dict, position) -> None:
    """Show the saved values in the running window (the file itself is written by admin.py)."""
    config = getattr(app, "config", None)
    if isinstance(config, dict):
        config["station"] = dict(callsign=block["callsign"], aprs_is=dict(block["aprs_is"]))
        config["station_callsign"] = block["callsign"]
        for key in POSITION_KEYS:
            config.pop(key, None)
        if position is not None:
            config.update(zip(POSITION_KEYS, position))
    if hasattr(app, "station_callsign"):
        app.station_callsign = block["callsign"]
