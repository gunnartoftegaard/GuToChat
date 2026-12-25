"""Station and call sign for the Field in the package (2.5.0): reading, checking and saving.

No Tk here. Two keys in the registered configuration (/etc/gutochat/field/config.json, owned by root):
station_callsign and field_aprs_is_login (receive-only APRS-IS login, no passcode). Saving runs the package's own
administrator command through pkexec (`admin.py station field …`), which checks the values with the same rules,
keeps a copy of the previous file, restarts the role and puts the old file back if that fails."""
from __future__ import annotations

import json
import re
import subprocess

ADMIN = "/usr/lib/gutochat/admin.py"
KEYS = ("station_callsign", "field_aprs_is_login")
PLACEHOLDER_CALLS = frozenset({"N0CALL", "NOCALL", "MYCALL", "CALLSIGN"})
# ITU-style base call sign: prefix, one digit, suffix ending in a letter; 3-7 characters, no SSID.
CALLSIGN_RE = re.compile(r"^(?=.{3,7}$)[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,3}[A-Z]$")
SSID_RE = re.compile(r"^[A-Z0-9]{1,2}$")


class FieldStationError(ValueError):
    """A stable, upper-case reason code."""


def read_station(config: dict) -> dict:
    """What the form shows."""
    return dict(callsign=str(config.get("station_callsign") or "").strip().upper(),
                login=str(config.get("field_aprs_is_login") or "").strip().upper())


def check_callsign(callsign: object) -> str:
    text = str(callsign or "").strip().upper()
    if not text:
        raise FieldStationError("CALLSIGN_NOT_CONFIGURED")
    if text in PLACEHOLDER_CALLS:
        raise FieldStationError("CALLSIGN_PLACEHOLDER")
    if not CALLSIGN_RE.fullmatch(text):
        raise FieldStationError("CALLSIGN_INVALID")
    return text


def follow_login(old_login: object, callsign: str) -> str:
    """The login follows the call sign and keeps its own SSID (e.g. -A1)."""
    text = str(old_login or "").strip().upper()
    return f"{callsign}-{text.split('-', 1)[1]}" if "-" in text else callsign


def parse_station(callsign: object, login: object) -> tuple[str, str]:
    """(call sign, login) for these values; an empty login means the call sign itself."""
    call = check_callsign(callsign)
    text = str(login or "").strip().upper()
    if not text:
        return call, call
    base, dash, ssid = text.partition("-")
    if base != call:
        raise FieldStationError("LOGIN_NOT_THIS_CALLSIGN")
    if dash and not SSID_RE.fullmatch(ssid):
        raise FieldStationError("LOGIN_SSID_INVALID")
    return call, text


def save_command(callsign: str, login: str) -> list[str]:
    """The fixed argv for `admin.py station field`; values are separate arguments, never a shell string."""
    return ["/usr/bin/pkexec", "/usr/bin/python3", "-I", ADMIN, "station", "field",
            "--callsign", callsign, "--login", login]


def save(callsign: str, login: str, run=subprocess.run) -> dict:
    """Run the administrator command; never raises. pkexec: 126 = cancelled, 127 = not authorised."""
    try:
        done = run(save_command(callsign, login), capture_output=True, text=True, timeout=300)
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


def take_into_use(app, callsign: str, login: str) -> bool:
    """Update the running GUI. Returns True when the APRS-IS login only applies after the next GUI start
    (its live control was already created with the old login)."""
    config = getattr(app, "config", None)
    if isinstance(config, dict):
        config.update(zip(KEYS, (callsign, login)))
    app.station_callsign = callsign
    return getattr(app, "field_aprs_is_live_gui", None) is not None
