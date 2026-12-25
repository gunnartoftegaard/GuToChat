"""GuToChat 2.5.0 (point 9): gutochat-base-sdr.service, as the registered user, without network.
rtl_fm (144.800 MHz, FM, 24 kHz, gain 8.7 dB, as the running Base) -> direwolf (receive only) -> the package's A2
adapter -> the APRS service's local socket. Not ready (stick absent, still held by the TV driver or not accessible,
programs or the APRS service missing): exit 0, the timer tries again in a minute.
SDR250 b2: the chain runs as its own process group and is watched. The stick must keep its USB device number (a new
number means it was unplugged) and rtl_fm must keep delivering samples; otherwise the group is stopped and the service
exits with an error, so systemd frees the stick again and restarts the receiver."""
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
DIREWOLF_CONF = CODE / "sdr-direwolf-rx.conf"
PROGRAMS = {"rtl_fm": "/usr/bin/rtl_fm", "direwolf": "/usr/bin/direwolf", "stdbuf": "/usr/bin/stdbuf"}
FREQ, RATE, GAIN = "144800000", "24000", "8.7"
POLL, GRACE, STALL = 5.0, 20.0, 15.0      # seconds: check interval, start-up allowance, longest gap without samples


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pipeline(socket):
    # -B -E -s, not -I: the A2 scripts import their neighbours from app/BASE (script directory on sys.path).
    q = shlex.quote
    return (f"{q(PROGRAMS['rtl_fm'])} -d 0 -f {FREQ} -M fm -s {RATE} -g {GAIN} -"
            f" | {q(PROGRAMS['stdbuf'])} -oL -eL {q(PROGRAMS['direwolf'])} -t 0 -c {q(str(DIREWOLF_CONF))} -n 1 -r {RATE} -b 16 -"
            f" | /usr/bin/python3 -B -E -s {q(str(APP / 'a2_adapter_process_v1_rev3.py'))} --parser {q(str(APP / 'a2_ingress_parser_v1.py'))}"
            f" | /usr/bin/python3 -B -E -s {q(str(APP / 'aprs_a2_client.py'))} --socket {q(socket)}")


def _modules(code):
    return _load("gutochat_aprs_is", code / "aprs_is.py"), _load("gutochat_sdr_usb", code / "sdr_usb.py")


def readiness(config=CONFIG, code=CODE, sys_root=None, exists=os.path.exists, dev_root="/dev",
              access=lambda path: os.access(path, os.R_OK | os.W_OK)):
    """(socket, None) when the chain can start, else (None, reason)."""
    aprs_is, usb = _modules(code)
    try:
        rec = aprs_is.sdr_parse((config / aprs_is.SDR_FILE).read_bytes())
    except (OSError, ValueError):
        return None, "SDR_OFF"
    missing = [name for name, path in PROGRAMS.items() if not exists(path)]
    if missing:
        return None, "PROGRAM_MISSING:" + ",".join(missing)
    ok, reason = usb.free(rec, sys_root or usb.SYS)
    if not ok:
        return None, reason
    node = usb.device_node(rec, sys_root or usb.SYS, dev_root)
    if node is None:
        return None, "SDR_NOT_PRESENT"
    if not access(node):
        return None, "SDR_NO_ACCESS"       # e.g. plugged in before rtl-sdr's udev rule existed: unplug and replug
    if not exists(aprs_is.A2_SOCKET):
        return None, "APRS_SERVICE_NOT_READY"
    return aprs_is.A2_SOCKET, None


def child_pid(parent, name, proc="/proc"):
    """The pid of the direct child of `parent` whose command is `name`, or None."""
    try:
        entries = os.listdir(proc)
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc, entry, "stat"), encoding="ascii", errors="replace") as handle:
                stat = handle.read()
        except OSError:
            continue
        comm = stat[stat.find("(") + 1:stat.rfind(")")]
        fields = stat[stat.rfind(")") + 2:].split()
        if comm == name and len(fields) > 1 and fields[1] == str(parent):
            return int(entry)
    return None


def written(pid, proc="/proc"):
    """Bytes the process has written so far (wchar), or None."""
    try:
        with open(os.path.join(proc, str(pid), "io"), encoding="ascii") as handle:
            for line in handle:
                if line.startswith("wchar:"):
                    return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


def supervise(child, ident, now_ident, rtl_written, clock=time.monotonic, sleep=time.sleep):
    """Watch the running chain. Returns (exit code, reason) once it must end."""
    started = last_move = clock()
    last = None
    while True:
        code = child.poll()
        if code is not None:
            return (code or 1), "CHAIN_ENDED"
        if now_ident() != ident:
            return 1, "SDR_REPLUGGED"
        value = rtl_written()
        moment = clock()
        if value is not None and value != last:
            last, last_move = value, moment
        if moment - started >= GRACE and moment - last_move >= STALL:
            return 1, "SDR_NO_SAMPLES"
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


def main(argv=sys.argv, spawn=None, config=CONFIG, code=CODE):
    if os.geteuid() == 0 or argv[1:] != ["base"]:
        raise SystemExit("ORDINARY_USER_AND_BASE_REQUIRED")
    socket, reason = readiness(config, code)
    if socket is None:
        print(json.dumps({"sdr": {"event": "deferred", "reason": reason}}), flush=True)
        return 0
    aprs_is, usb = _modules(code)
    rec = aprs_is.sdr_parse((config / aprs_is.SDR_FILE).read_bytes())
    ident = usb.identity(rec)
    print(json.dumps({"sdr": {"event": "start", "frequency_hz": int(FREQ)}}), flush=True)
    spawn = spawn or (lambda cmd: subprocess.Popen(cmd, start_new_session=True))
    child = spawn(["/bin/bash", "-o", "pipefail", "-c", pipeline(socket)])
    signal.signal(signal.SIGTERM, lambda *_: (stop(child), sys.exit(0)))
    state = {"pid": None}

    def rtl_written():
        if state["pid"] is None:
            state["pid"] = child_pid(child.pid, "rtl_fm")
        return None if state["pid"] is None else written(state["pid"])

    code_, why = supervise(child, ident, lambda: usb.identity(rec), rtl_written)
    stop(child)
    print(json.dumps({"sdr": {"event": "stopped", "reason": why}}), flush=True)
    return code_


if __name__ == "__main__":
    sys.exit(main())
