"""GuToChat 2.6.0 (LORA260 L3): gutochat-base-lora-aprs.service, as the registered user, without network.

The registered LoRa APRS radio (KISS over USB, receive only) -> the package's KISS adapter (opens the port read-only,
never writes) -> the APRS service's LoRa socket (a2-lora.sock). Not ready (radio absent or not the registered one,
port not accessible, the APRS service missing): exit 0, the timer tries again in a minute.
The chain runs as its own process group and is watched: the radio must keep its USB device number (a new number
means it was unplugged); otherwise the group is stopped and the service exits with an error, so systemd restarts it.
"""
import importlib.util
import json
import os
import pathlib
import shlex
import signal
import subprocess
import sys
import time

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat/base")
APP = CODE / "app" / "BASE"
BAUD = "115200"
POLL = 5.0


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _modules(code):
    return _load("gutochat_aprs_is", code / "aprs_is.py"), _load("gutochat_lora_aprs_usb", code / "lora_aprs_usb.py")


def pipeline(node, socket):
    # -B -E -s, not -I: the A2 client imports its neighbours from app/BASE (script directory on sys.path).
    q = shlex.quote
    return (f"/usr/bin/python3 -B -E -s {q(str(APP / 'lora_aprs_kiss.py'))} --port {q(node)} --baud {BAUD}"
            f" | /usr/bin/python3 -B -E -s {q(str(APP / 'aprs_a2_client.py'))} --socket {q(socket)}")


def readiness(config=CONFIG, code=CODE, sys_root=None, exists=os.path.exists, dev_root="/dev",
              access=lambda path: os.access(path, os.R_OK)):
    """(node, socket, None) when the chain can start, else (None, None, reason)."""
    aprs_is, usb = _modules(code)
    try:
        rec = aprs_is.lora_parse((config / aprs_is.LORA_FILE).read_bytes())
    except (OSError, ValueError):
        return None, None, "LORA_APRS_OFF"
    tty, reason = usb.present(rec, sys_root or usb.SYS)
    if tty is None:
        return None, None, reason
    node = os.path.join(dev_root, tty)
    if not exists(node):
        return None, None, "LORA_APRS_NOT_PRESENT"
    if not access(node):
        return None, None, "LORA_APRS_NO_ACCESS"
    if not exists(aprs_is.A2_LORA_SOCKET):
        return None, None, "APRS_SERVICE_NOT_READY"
    return node, aprs_is.A2_LORA_SOCKET, None


def supervise(child, ident, now_ident, sleep=time.sleep):
    """Watch the running chain. Returns (exit code, reason) once it must end."""
    while True:
        code = child.poll()
        if code is not None:
            return (code or 1), "CHAIN_ENDED"
        if now_ident() != ident:
            return 1, "LORA_APRS_REPLUGGED"
        sleep(POLL)


def stop(child, sleep=time.sleep, killpg=os.killpg):
    """Stop the whole chain (its own process group): TERM, then KILL."""
    for sig, wait in ((signal.SIGTERM, 5.0), (signal.SIGKILL, 2.0)):
        try:
            killpg(child.pid, sig)
        except ProcessLookupError:
            return
        waited = 0.0
        while child.poll() is None and waited < wait:
            sleep(0.2)
            waited += 0.2
        if child.poll() is not None:
            return


def main(argv=sys.argv, spawn=None, config=CONFIG, code=CODE, sys_root=None, ready=None, sleep=time.sleep):
    if os.geteuid() == 0 or argv[1:] != ["base"]:
        raise SystemExit("ORDINARY_USER_AND_BASE_REQUIRED")
    node, socket, reason = (ready or readiness)(config, code)
    if node is None:
        print(json.dumps({"lora_aprs": {"event": "deferred", "reason": reason}}), flush=True)
        return 0
    aprs_is, usb = _modules(code)
    rec = aprs_is.lora_parse((config / aprs_is.LORA_FILE).read_bytes())
    root = sys_root or usb.SYS
    ident = usb.identity(rec, root)
    print(json.dumps({"lora_aprs": {"event": "start", "receive_only": True}}), flush=True)
    spawn = spawn or (lambda cmd: subprocess.Popen(cmd, start_new_session=True))
    child = spawn(["/bin/bash", "-o", "pipefail", "-c", pipeline(node, socket)])
    signal.signal(signal.SIGTERM, lambda *_: (stop(child), sys.exit(0)))
    code_, why = supervise(child, ident, lambda: usb.identity(rec, root), sleep)
    stop(child, sleep)
    print(json.dumps({"lora_aprs": {"event": "stopped", "reason": why}}), flush=True)
    return code_


if __name__ == "__main__":
    sys.exit(main())
