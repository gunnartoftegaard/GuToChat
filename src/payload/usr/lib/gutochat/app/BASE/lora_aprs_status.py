"""GuToChat 2.6.0 (LORA260 L3b): the LoRa APRS switch as the Base window shows it, read without sudo.

ON: switched on and the receiver runs. WAITING: switched on, the receiver waits for the radio (its timer retries every
minute). OFF: not switched on. DEGRADED: switched on, but neither the receiver nor its timer runs, or the switch file
cannot be trusted. Reads only the switch file's metadata and systemctl is-active; never the radio or its port.
"""
import os
import stat
import subprocess

CHOICE = "/etc/gutochat/base/lora-aprs.json"
UNIT = "gutochat-base-lora-aprs.service"
TIMER = "gutochat-base-lora-aprs.timer"
SYSTEMCTL = "/usr/bin/systemctl"
STATES = ("ON", "WAITING", "OFF", "DEGRADED")


def _active(name, runner):
    try:
        cp = runner((SYSTEMCTL, "is-active", name), text=True, capture_output=True, check=False, timeout=5.0)
    except Exception:
        return None
    return str(cp.stdout).strip() == "active"


def read_state(*, runner=subprocess.run, choice_path=CHOICE):
    try:
        meta = os.lstat(choice_path)
    except FileNotFoundError:
        return "OFF"
    except OSError:
        return "DEGRADED"
    if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
        return "DEGRADED"
    unit = _active(UNIT, runner)
    if unit:
        return "ON"
    if unit is not None and _active(TIMER, runner):
        return "WAITING"
    return "DEGRADED"
