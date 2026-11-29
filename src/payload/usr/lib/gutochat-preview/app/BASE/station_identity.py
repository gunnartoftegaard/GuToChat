"""P08 28.11.2026: the station's own identity (call sign, APRS-IS server) from configuration, never from code.

GuToChat must be independent of any one operator. The receive-iGate login and its qAO path, the APRS-IS server
and port are read here from the station block of the local configuration:

    "station": {
      "callsign": "N0XYZ",
      "aprs_is": {"server": "euro.aprs2.net", "port": 14580, "igate_ssid": "10"}
    }

Without a valid call sign every network-sending APRS function stays off with a clear reason; plain LoRa and
Meshtastic chat do not need one. The configuration file is ~/.config/lorachat-v2/config.json, or the file named
by GUTOCHAT_CONFIG. Nothing here touches the network, and no secret is read or logged; the APRS-IS passcode
check only compares the passcode it is given with the one derived from the call sign."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SERVER = "euro.aprs2.net"
DEFAULT_PORT = 14580
DEFAULT_IGATE_SSID = "10"
PLACEHOLDER_CALLS = frozenset({"N0CALL", "NOCALL", "MYCALL", "CALLSIGN"})
# ITU-style base call sign: prefix, one digit, suffix ending in a letter; 3-7 characters, no SSID.
CALLSIGN_RE = re.compile(r"^(?=.{3,7}$)[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,3}[A-Z]$")
SSID_RE = re.compile(r"^[A-Z0-9]{1,2}$")
# The APRS-IS login form the receive-iGate accepts (same as its CALL_RE).
IGATE_LOGIN_RE = re.compile(r"^[A-Z0-9]{3,6}(?:-[A-Z0-9]{1,2})?$")
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


@dataclass(frozen=True)
class StationIdentity:
    callsign: str
    igate_call: str
    aprs_is_host: str
    aprs_is_port: int
    error: str                       # "" when everything needed for the receive-iGate is valid

    @property
    def ready(self) -> bool:
        return not self.error


def config_path() -> Path:
    named = os.environ.get("GUTOCHAT_CONFIG", "").strip()
    return Path(named).expanduser() if named else Path('/var/lib/gutochat-preview/legacy-disabled') / ".config" / "lorachat-v2" / "config.json"  # package (r19b)


def aprs_is_passcode(callsign: str) -> int:
    """The APRS-IS passcode for a call sign (the SSID does not count)."""
    base = str(callsign).split("-", 1)[0].strip().upper()[:10]
    value = 0x73E2
    for index in range(0, len(base), 2):
        value ^= ord(base[index]) << 8
        if index + 1 < len(base):
            value ^= ord(base[index + 1])
    return value & 0x7FFF


def passcode_matches(callsign: str, passcode: str) -> bool:
    text = str(passcode).strip()
    return text.isdigit() and int(text, 10) == aprs_is_passcode(callsign)


def _blank(error: str, callsign: str = "", host: str = DEFAULT_SERVER, port: int = DEFAULT_PORT) -> StationIdentity:
    return StationIdentity(callsign, "", host, port, error)


def from_config(config: dict) -> StationIdentity:
    station = config.get("station")
    if station is None:
        station = {}
    if not isinstance(station, dict):
        return _blank("STATION_BLOCK_INVALID")
    aprs = station.get("aprs_is", {})
    if not isinstance(aprs, dict):
        return _blank("APRS_IS_BLOCK_INVALID")
    host = str(aprs.get("server", DEFAULT_SERVER)).strip()
    try:
        port = int(aprs.get("port", DEFAULT_PORT))
    except (TypeError, ValueError, OverflowError):  # 1e400 in JSON is inf; int(inf) overflows
        return _blank("APRS_IS_PORT_INVALID", host=host)
    if not HOST_RE.fullmatch(host):
        return _blank("APRS_IS_SERVER_INVALID", host=host, port=port)
    if not 1 <= port <= 65535:
        return _blank("APRS_IS_PORT_INVALID", host=host, port=port)
    callsign = str(station.get("callsign") or config.get("station_callsign") or "").strip().upper()
    if not callsign:
        return _blank("CALLSIGN_NOT_CONFIGURED", host=host, port=port)
    if callsign in PLACEHOLDER_CALLS:
        return _blank("CALLSIGN_PLACEHOLDER", callsign, host, port)
    if not CALLSIGN_RE.fullmatch(callsign):
        return _blank("CALLSIGN_INVALID", callsign, host, port)
    ssid = str(aprs.get("igate_ssid", DEFAULT_IGATE_SSID)).strip().upper()
    if ssid and not SSID_RE.fullmatch(ssid):
        return _blank("IGATE_SSID_INVALID", callsign, host, port)
    if ssid.isdigit() and int(ssid) > 15:
        return _blank("IGATE_SSID_INVALID", callsign, host, port)
    igate_call = f"{callsign}-{ssid}" if ssid else callsign
    if not IGATE_LOGIN_RE.fullmatch(igate_call):
        return _blank("IGATE_CALL_INVALID", callsign, host, port)
    return StationIdentity(callsign, igate_call, host, port, "")


def load_station(path: Path | str | None = None) -> StationIdentity:
    """Never raises: an unreadable or missing configuration is a StationIdentity with an error."""
    source = Path(path) if path is not None else config_path()
    try:
        config = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _blank("CONFIG_NOT_FOUND")
    except (OSError, ValueError):
        return _blank("CONFIG_UNREADABLE")
    if not isinstance(config, dict):
        return _blank("CONFIG_UNREADABLE")
    return from_config(config)
