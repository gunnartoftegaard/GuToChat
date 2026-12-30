"""GuToChat 2.5.0 (points 7 and 9): APRS receive on Base - the fixed rules, no side effects.

Two independent switches, both off after installation and turned on only by the administrator:
- APRS-IS (point 7, admin.py aprs-is base on <login>): an internet service; receive only (pass -1). The login is the
  user's own call sign as saved in «Stasjon og kallesignal», optionally with an SSID.
- SDR (point 9, admin.py sdr base on): APRS heard over radio on 144.800 MHz by an RTL-SDR (Blog V3 or V4) through
  direwolf, receive only, works without any network and without a call sign.
One APRS service (gutochat-base-aprsis.service) owns the APRS database and runs when either switch is on; with only
SDR on it never opens a network connection. The SDR receiver is its own service (gutochat-base-sdr.service). All
services run as the role's registered user and are kept apart from the unit files of installation.json. Nothing in
the package names a user, a call sign or a device serial number.

A third switch (point 8, admin.py igate base on) turns Base into a receive-iGate: packets heard over radio by the SDR
(never APRS-IS packets) are sent on to APRS-IS with the station's own call sign and iGate SSID. It needs both other
switches on and the user's own APRS-IS passcode, asked for hidden and kept as a root-only file that only systemd reads
(LoadCredential). Two services: the outbox (no network) and the uplink.

2.6.0 (LORA260): a fourth switch, admin.py lora-aprs base on [usb-port]: a LoRa APRS radio (CA2RXU iGate firmware,
KISS over USB, sending off) heard on its own service (gutochat-base-lora-aprs.service), receive only, without
network. Its packets go to the APRS service's LoRa socket and are stored as transport lora_aprs. The iGate never
sends them on (a later switch of its own).
"""
import json
import os
import re
import stat

FILE = "aprs-is.json"
SDR_FILE = "sdr.json"
FIELD_OFF_FILE = "aprs-field-off.json"           # Field: do not ask Base for APRS over LoRa
UNIT = "gutochat-base-aprsis.service"
SDR_UNIT = "gutochat-base-sdr.service"
SDR_TIMER = "gutochat-base-sdr.timer"
SDR_RELEASE = "gutochat-base-sdr-release.service"
LORA_FILE = "lora-aprs.json"                       # LORA260 L3: the LoRa APRS radio (root, 0644)
LORA_UNIT = "gutochat-base-lora-aprs.service"
LORA_TIMER = "gutochat-base-lora-aprs.timer"
IGATE_FILE = "aprs-igate.json"                    # the iGate switch, also the uplink's arm marker (root, 0644)
PASSCODE_FILE = "aprs-is-passcode"                 # the user's APRS-IS passcode (root, 0600; read only by systemd)
IGATE_OUTBOX = "gutochat-base-igate-outbox.service"
IGATE_OUTBOX_TIMER = "gutochat-base-igate-outbox.timer"
IGATE_UPLINK = "gutochat-base-igate-uplink.service"
IGATE_UNITS = (IGATE_UPLINK, IGATE_OUTBOX_TIMER, IGATE_OUTBOX)   # stop order
BASE_CONFIG_DIR = "/etc/gutochat/base"
BASE_DATA = "/var/lib/gutochat/data/base"
IGATE_APP = "/usr/lib/gutochat/app/BASE"
IGATE_ACTIVATION = IGATE_APP + "/aprs_igate_activation_v1.py"   # run as the registered user (runuser)
SCHEMA = 1
CALL_RE = r"(?=.{3,7}$)[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,3}[A-Z]"     # = layout.STATION_CALLSIGN_RE
SSID_RE = r"[A-Z0-9]{1,2}"                                       # = layout.STATION_SSID_RE
A2_DIR = "/run/gutochat-aprs-a2"
A2_SOCKET = A2_DIR + "/a2-rx.sock"
A2_RECEIVER = "BASE-A2-RX"
A2_LORA_SOCKET = A2_DIR + "/a2-lora.sock"          # LORA260 L2: LoRa APRS receive radios
A2_LORA_RECEIVER = "BASE-LORA-RX"
NO_LOGIN = "N0CALL"            # never sent: with only SDR on, APRS-IS is forced off (map_aprs_is_receive_enabled)

# What the GUI needs to show the service's data and status instead of connecting itself.
GUI_KEYS = {"map_aprs_headless_enabled": True, "map_aprs_live_enabled": True}

# Fixed receive settings (as the running Base), never taken from user input.
RECEIVE = {
    "map_aprs_headless_enabled": True,
    "map_aprs_live_enabled": True,
    "map_aprs_live_continuous": True,
    "map_aprs_receive_only": True,
    "map_aprs_transmit_enabled": False,
    "map_aprs_cross_network_routing_enabled": False,
    "map_aprs_a2_ipc_enabled": False,
    "map_aprs_live_connect_timeout_seconds": 3.0,
    "map_aprs_live_max_packets": 100,
    "map_aprs_live_max_seconds": 120,
    "map_aprs_live_reconnect_initial_seconds": 1.0,
    "map_aprs_live_reconnect_max_seconds": 60.0,
    "map_aprs_live_reconnect_success_seconds": 1.0,
    "map_aprs_live_shutdown_timeout_seconds": 5.0,
}


def login(station, value):
    """The normalised login: the station's own call sign, optionally -SSID. ValueError otherwise."""
    if not isinstance(station, dict) or not isinstance(station.get("callsign"), str):
        raise ValueError("APRS_IS_NEEDS_STATION")
    if station.get("latitude") is None or station.get("longitude") is None or station.get("radius_km") is None:
        raise ValueError("APRS_IS_NEEDS_STATION_POSITION")
    if type(value) is not str:
        raise ValueError("APRS_IS_LOGIN_INVALID")
    text = "".join(value.split()).upper()  # APRSRX259 b4: «LA1ABC -10» is LA1ABC-10
    call, dash, ssid = text.partition("-")
    if (not re.fullmatch(CALL_RE, call) or (dash and not re.fullmatch(SSID_RE, ssid)) or len(text) > 9
            or ssid == "0"):
        raise ValueError("APRS_IS_LOGIN_INVALID")
    if call != station["callsign"]:
        raise ValueError("APRS_IS_LOGIN_NOT_THIS_CALLSIGN")
    return text


def record(station, value):
    return {"schema_version": SCHEMA, "login": login(station, value)}


def encode(rec):
    return (json.dumps(rec, sort_keys=True, indent=2) + "\n").encode("ascii")


def parse(raw):
    try:
        rec = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("APRS_IS_RECORD_INVALID") from None
    if (not isinstance(rec, dict) or set(rec) != {"schema_version", "login"} or rec["schema_version"] != SCHEMA
            or type(rec["login"]) is not str or len(rec["login"]) > 10):
        raise ValueError("APRS_IS_RECORD_INVALID")
    return rec


SDR_FIELDS = {"schema_version", "port", "manufacturer", "product", "serial"}
PORT_RE = r"[0-9]{1,3}-[0-9]{1,3}(\.[0-9]{1,3}){0,6}"
TEXT_RE = r"[\x20-\x7e]{0,64}"


def sdr_parse(raw):
    """The registered RTL-SDR: its USB port and the strings it reports (no secret, no fixed value in the code)."""
    try:
        rec = json.loads(raw) if not isinstance(raw, dict) else raw
    except (ValueError, UnicodeDecodeError):
        raise ValueError("SDR_RECORD_INVALID") from None
    if (not isinstance(rec, dict) or set(rec) != SDR_FIELDS or rec["schema_version"] != SCHEMA
            or not isinstance(rec["port"], str) or not re.fullmatch(PORT_RE, rec["port"])
            or not all(isinstance(rec[k], str) and re.fullmatch(TEXT_RE, rec[k]) for k in ("manufacturer", "product", "serial"))):
        raise ValueError("SDR_RECORD_INVALID")
    return dict(rec)


def lora_parse(raw):
    """The registered LoRa APRS radio: its USB port and the strings it reports (LORA260 L3; as the SDR record)."""
    try:
        return sdr_parse(raw)
    except ValueError:
        raise ValueError("LORA_APRS_RECORD_INVALID") from None


def active(folder, owner=0):
    """True when a switch is on as a protected file (the GUI's view; the service checks the content)."""
    for name in (FILE, SDR_FILE, LORA_FILE):
        try:
            meta = os.lstat(os.path.join(folder, name))
        except OSError:
            continue
        if stat.S_ISREG(meta.st_mode) and meta.st_uid == owner and not meta.st_mode & 0o022:
            return True
    return False


def runtime_config(core, station, rec, sdr=None, lora=False):
    """The receive-only configuration for aprs_headless, from the protected files only.
    rec: the APRS-IS record or None; sdr: the SDR record or None; lora: a LoRa APRS radio is registered (LORA260).
    At least one must be on."""
    if rec is not None:
        rec = parse(encode(rec)) if isinstance(rec, dict) else parse(rec)
    if sdr is not None:
        sdr = sdr_parse(sdr)
    if not isinstance(core, dict) or core.get("role") != "base":
        raise ValueError("APRS_IS_ONLY_ON_BASE")
    if rec is None and sdr is None and not lora:
        raise ValueError("APRS_NOTHING_ON")
    config = {"role": "base", "database": core["database"], "map_aprs_database": core["map_aprs_database"]}
    config.update(RECEIVE)
    if rec is not None:
        own = login(station, rec["login"])            # checks the station first
        config.update({"map_aprs_is_receive_enabled": True,
                       "map_aprs_live_host": station["server"], "map_aprs_live_port": station["port"],
                       "map_aprs_live_login": own,
                       "map_aprs_live_latitude": station["latitude"], "map_aprs_live_longitude": station["longitude"],
                       "map_aprs_live_radius_km": station["radius_km"]})
    else:                                      # only SDR: never connect anywhere; the filter values are not used
        config.update({"map_aprs_is_receive_enabled": False, "map_aprs_live_login": NO_LOGIN,
                       "map_aprs_live_latitude": 0.0, "map_aprs_live_longitude": 0.0, "map_aprs_live_radius_km": 1.0})
    if sdr is not None:
        config.update({"map_aprs_a2_ipc_enabled": True, "map_aprs_a2_ipc_socket": A2_SOCKET,
                       "map_aprs_a2_receiver_id": A2_RECEIVER})
    if lora:
        config.update({"map_aprs_lora_a2_ipc_enabled": True, "map_aprs_lora_a2_ipc_socket": A2_LORA_SOCKET,
                       "map_aprs_lora_a2_receiver_id": A2_LORA_RECEIVER})
    return config


def unit_text(s):
    """The APRS service, for the role's registered user (layout.selection). Writes only Base's data."""
    return ("[Unit]\nDescription=GuToChat APRS receive (base)\nAfter=network.target gutochat-base-core.service\n"
            "[Service]\nType=simple\n"
            f"User={s['username']}\nGroup={s['groupname']}\n"
            "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/aprsis_entry.py base\n"
            "WorkingDirectory=/var/lib/gutochat/data/base\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nUMask=0077\n"
            "RuntimeDirectory=gutochat-aprs-a2\nRuntimeDirectoryMode=0700\n"
            "NoNewPrivileges=yes\nPrivateDevices=yes\nDevicePolicy=closed\nPrivateTmp=yes\n"
            "ProtectSystem=strict\nProtectHome=yes\nReadWritePaths=/var/lib/gutochat/data/base\n"
            "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\n"
            "RestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictAddressFamilies=AF_UNIX AF_INET AF_INET6\n"
            "Restart=on-failure\nRestartSec=10\n"
            "[Install]\nWantedBy=multi-user.target\n")


def previous_unit_texts(s):
    """Unit texts earlier builds of this package wrote (APRSIS250 b1); replaced without review."""
    return [("[Unit]\nDescription=GuToChat APRS-IS receive (base)\nAfter=network.target gutochat-base-core.service\n"
             "[Service]\nType=simple\n"
             f"User={s['username']}\nGroup={s['groupname']}\n"
             "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/aprsis_entry.py base\n"
             "WorkingDirectory=/var/lib/gutochat/data/base\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nUMask=0077\n"
             "NoNewPrivileges=yes\nPrivateDevices=yes\nDevicePolicy=closed\nPrivateTmp=yes\n"
             "ProtectSystem=strict\nProtectHome=yes\nReadWritePaths=/var/lib/gutochat/data/base\n"
             "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\n"
             "RestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictAddressFamilies=AF_UNIX AF_INET AF_INET6\n"
             "Restart=on-failure\nRestartSec=10\n"
             "[Install]\nWantedBy=multi-user.target\n")]


def previous_sdr_unit_texts(s):
    """SDR unit texts of SDR250 b1 (receiver without start limit, restart after 5 s); replaced without review."""
    now = sdr_unit_texts(s)
    b1 = (now[SDR_UNIT].replace("StartLimitIntervalSec=600\nStartLimitBurst=6\n", "")
          .replace("Restart=on-failure\nRestartSec=15\n", "Restart=on-failure\nRestartSec=5\n"))
    return {SDR_UNIT: [b1], SDR_RELEASE: [], SDR_TIMER: []}


def sdr_unit_texts(s):
    """The SDR receiver (registered user, no network, only USB devices), its retry timer and the root one-shot that
    takes the registered stick from Linux' DVB-TV driver (nothing permanent, no file in /etc/modprobe.d)."""
    release = ("[Unit]\nDescription=GuToChat SDR: free the registered RTL-SDR from the DVB-TV driver (base)\n"
               f"Before={SDR_UNIT}\n"
               "[Service]\nType=oneshot\n"
               "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/sdr_release.py base\n"
               "TimeoutStartSec=10\nNoNewPrivileges=yes\nPrivateTmp=yes\nPrivateNetwork=yes\nPrivateDevices=yes\n"
               "ProtectSystem=strict\nProtectHome=yes\nProtectControlGroups=yes\nProtectKernelLogs=yes\n"
               "ProtectClock=yes\nProtectHostname=yes\nRestrictSUIDSGID=yes\nLockPersonality=yes\n"
               "RestrictRealtime=yes\nRestrictAddressFamilies=AF_UNIX\n")
    receiver = ("[Unit]\nDescription=GuToChat SDR: APRS heard over radio, receive only (base)\n"
                f"Requires={SDR_RELEASE}\nAfter={SDR_RELEASE} {UNIT}\n"
                "StartLimitIntervalSec=600\nStartLimitBurst=6\n"
                "[Service]\nType=simple\n"
                f"User={s['username']}\nGroup={s['groupname']}\nSupplementaryGroups=plugdev\n"
                "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/sdr_entry.py base\n"
                "WorkingDirectory=/var/lib/gutochat/data/base\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nUMask=0077\n"
                "KillMode=control-group\nTimeoutStopSec=10\n"
                "NoNewPrivileges=yes\nPrivateTmp=yes\nPrivateNetwork=yes\n"
                "DevicePolicy=closed\nDeviceAllow=char-usb_device rw\n"
                "ProtectSystem=strict\nProtectHome=yes\nReadOnlyPaths=/var/lib/gutochat/data/base\n"
                "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\nProtectKernelLogs=yes\n"
                "ProtectClock=yes\nProtectHostname=yes\nRestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictRealtime=yes\n"
                "RestrictAddressFamilies=AF_UNIX AF_NETLINK\n"
                "Restart=on-failure\nRestartSec=15\n")
    timer = ("[Unit]\nDescription=GuToChat SDR: start and retry the receiver (base)\n"
             "[Timer]\nOnBootSec=15s\nOnCalendar=*-*-* *:*:00\nAccuracySec=1s\n"
             f"Unit={SDR_UNIT}\nPersistent=false\n"
             "[Install]\nWantedBy=timers.target\n")
    return {SDR_RELEASE: release, SDR_UNIT: receiver, SDR_TIMER: timer}


def lora_unit_texts(s):
    """LORA260 L3: the LoRa APRS receiver (registered user, no network, serial ports read-only) and its retry timer."""
    receiver = ("[Unit]\nDescription=GuToChat LoRa APRS: heard over radio, receive only (base)\n"
                f"After={UNIT}\n"
                "StartLimitIntervalSec=600\nStartLimitBurst=6\n"
                "[Service]\nType=simple\n"
                f"User={s['username']}\nGroup={s['groupname']}\nSupplementaryGroups=dialout\n"
                "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/lora_aprs_entry.py base\n"
                "WorkingDirectory=/var/lib/gutochat/data/base\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nUMask=0077\n"
                "KillMode=control-group\nTimeoutStopSec=10\n"
                "NoNewPrivileges=yes\nPrivateTmp=yes\nPrivateNetwork=yes\n"
                "DevicePolicy=closed\nDeviceAllow=char-ttyUSB r\nDeviceAllow=char-ttyACM r\n"
                "ProtectSystem=strict\nProtectHome=yes\nReadOnlyPaths=/var/lib/gutochat/data/base\n"
                "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\nProtectKernelLogs=yes\n"
                "ProtectClock=yes\nProtectHostname=yes\nRestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictRealtime=yes\n"
                "RestrictAddressFamilies=AF_UNIX\n"
                "Restart=on-failure\nRestartSec=15\n")
    timer = ("[Unit]\nDescription=GuToChat LoRa APRS: start and retry the receiver (base)\n"
             "[Timer]\nOnBootSec=20s\nOnCalendar=*-*-* *:*:30\nAccuracySec=1s\n"
             f"Unit={LORA_UNIT}\nPersistent=false\n"
             "[Install]\nWantedBy=timers.target\n")
    return {LORA_UNIT: receiver, LORA_TIMER: timer}


def igate_parse(raw):
    try:
        rec = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("IGATE_RECORD_INVALID") from None
    if not isinstance(rec, dict) or rec != {"schema_version": SCHEMA}:
        raise ValueError("IGATE_RECORD_INVALID")
    return rec


def igate_call(station):
    """The iGate's APRS-IS login: the station's own call sign and iGate SSID from «Stasjon og kallesignal»."""
    if not isinstance(station, dict) or not isinstance(station.get("callsign"), str):
        raise ValueError("IGATE_NEEDS_STATION")
    call, ssid = station["callsign"], station.get("igate_ssid") or ""
    if not re.fullmatch(CALL_RE, call):
        raise ValueError("IGATE_NEEDS_STATION")
    text = f"{call}-{ssid}" if ssid else call
    if not re.fullmatch(r"[A-Z0-9]{3,6}(?:-[A-Z0-9]{1,2})?", text):      # = the uplink's CALL_RE
        raise ValueError("IGATE_CALL_INVALID")
    return text


def passcode_for(callsign):
    """The APRS-IS passcode belonging to a call sign (= app/BASE/station_identity.aprs_is_passcode)."""
    base = str(callsign).split("-", 1)[0].strip().upper()[:10]
    value = 0x73E2
    for index in range(0, len(base), 2):
        value ^= ord(base[index]) << 8
        if index + 1 < len(base):
            value ^= ord(base[index + 1])
    return value & 0x7FFF


def passcode_bytes(callsign, text):
    """The passcode as stored (digits only, no newline: the uplink's credential loader refuses any line break), if it
    is the one for this call sign; ValueError otherwise. Never echoes the value."""
    if type(text) is not str:
        raise ValueError("IGATE_PASSCODE_INVALID")
    value = text.strip()
    if not re.fullmatch(r"[0-9]{1,5}", value) or int(value, 10) != passcode_for(callsign):
        raise ValueError("IGATE_PASSCODE_NOT_THIS_CALLSIGN")
    return str(int(value, 10)).encode("ascii")


def igate_unit_texts(s):
    """The receive-iGate (registered user): the outbox poller without any network, its start/retry timer, and the
    uplink, which alone may reach the internet and gets the passcode from systemd (LoadCredential)."""
    common = (f"User={s['username']}\nGroup={s['groupname']}\n"
              f"WorkingDirectory={BASE_DATA}\nEnvironment=PYTHONDONTWRITEBYTECODE=1\n"
              f"Environment=GUTOCHAT_CONFIG={BASE_CONFIG_DIR}/config.json\nUMask=0077\n"
              "NoNewPrivileges=yes\nPrivateDevices=yes\nDevicePolicy=closed\nPrivateTmp=yes\n"
              f"ProtectSystem=strict\nProtectHome=yes\nReadWritePaths={BASE_DATA}\n"
              "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\nProtectKernelLogs=yes\n"
              "ProtectClock=yes\nProtectHostname=yes\nRestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictRealtime=yes\n")
    outbox = ("[Unit]\nDescription=GuToChat iGate: queue packets heard over radio, no network (base)\n"
              f"After={UNIT}\n"
              "[Service]\nType=simple\n" + common +
              f"ExecStart=/usr/bin/python3 -B {IGATE_APP}/aprs_igate_boot_entry_v1.py\n"
              "PrivateNetwork=yes\nIPAddressDeny=any\nRestrictAddressFamilies=AF_UNIX\n"
              "Restart=on-failure\nRestartSec=15\n")
    timer = ("[Unit]\nDescription=GuToChat iGate: start and retry the outbox (base)\n"
             "[Timer]\nOnBootSec=30s\nOnCalendar=*-*-* *:*:30\nAccuracySec=1s\n"
             f"Unit={IGATE_OUTBOX}\nPersistent=false\n"
             "[Install]\nWantedBy=timers.target\n")
    uplink = ("[Unit]\nDescription=GuToChat iGate: send queued packets to APRS-IS (base)\n"
              f"Wants=network-online.target\nAfter=network-online.target {UNIT} {IGATE_OUTBOX}\n"
              "[Service]\nType=simple\n" + common +
              f"LoadCredential={PASSCODE_FILE}:{BASE_CONFIG_DIR}/{PASSCODE_FILE}\n"
              f"ExecStart=/usr/bin/python3 -B {IGATE_APP}/aprs_igate_persistent_uplink_v1.py\n"
              "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6\n"
              "Restart=on-failure\nRestartSec=30\nRestartPreventExitStatus=3 4 5\n"
              "[Install]\nWantedBy=multi-user.target\n")
    return {IGATE_OUTBOX: outbox, IGATE_OUTBOX_TIMER: timer, IGATE_UPLINK: uplink}
