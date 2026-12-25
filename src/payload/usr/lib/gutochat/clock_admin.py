"""GuToChat 2.5.0: move the system clock forward by hand, for «Sett klokke…» in the «Klokke» box.

Called only through admin.py (root), as  admin.py clock-set --epoch <int>. The rules are those of the running
Base/Field clock helper (gutochat-time-set, P08 22.11.2026), unchanged:
- only while NTP is NOT synchronized (status unknown: refuse);
- only forward, at least MIN_STEP_SECONDS ahead (otherwise nothing to do), at most MAX_JUMP_SECONDS ahead,
  and only plausible times;
- only the known sources. From the command line only «manual» (2.5.0 point 2b); «meshtastic-gps» (point 2c-1) comes
  only through the clock service (clock_service.py), which never accepts «manual». «peer-lc3» (point 2c-2, LoRa) also
  comes only through the clock service, and only while parity is on.
After setting, the mtime of /var/lib/systemd/timesync/clock is raised, so systemd-timesyncd starts from at least this
time after the next restart, and the source is recorded in <state>/clock/status.json (0644) for the clock view.
Writing the record never changes the result: the clock is already set. No service is stopped or started."""
import os
import pathlib
import subprocess
import time

SOURCES = ("manual", "meshtastic-gps", "peer-lc3")
MIN_STEP_SECONDS = 60
MAX_JUMP_SECONDS = 30 * 86400
EARLIEST, LATEST = 1_700_000_000, 4_102_444_800       # 2023-11-14 .. 2100-01-01
TIMESYNC_CLOCK = pathlib.Path("/var/lib/systemd/timesync/clock")
BOOT_ID = pathlib.Path("/proc/sys/kernel/random/boot_id")
STATUS_NAME = "status.json"


def ntp_synchronized(run=subprocess.run):
    """True / False from timedatectl; None when it cannot be read."""
    try:
        r = run(["/usr/bin/timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    value = (r.stdout or "").strip()
    if r.returncode != 0 or value not in ("yes", "no"):
        return None
    return value == "yes"


def decide(epoch, source, now, synchronized):
    if source not in SOURCES:
        return "INVALID_SOURCE"
    if type(epoch) is not int or not EARLIEST < epoch < LATEST:
        return "INVALID_TIME"
    if synchronized is None:
        return "NTP_STATUS_UNKNOWN"
    if synchronized:
        return "NTP_SYNCHRONIZED"
    delta = epoch - now
    if delta < MIN_STEP_SECONDS:
        return "NOT_AHEAD"
    if delta > MAX_JUMP_SECONDS:
        return "JUMP_TOO_LARGE"
    return "SET"


def write_status(folder, record, directory):
    """Replace <folder>/status.json with record (0644). directory(folder) creates or checks the folder (admin.py's
    protected directory: root-owned, not writable by others, no links)."""
    import json
    directory(folder)
    tmp = folder / (STATUS_NAME + ".tmp")
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w") as handle:
        json.dump(record, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(tmp, 0o644)
    os.replace(tmp, folder / STATUS_NAME)


def set_clock(epoch, source, folder, *, directory, now=time.time, synchronized=ntp_synchronized, setter=None,
              floor=TIMESYNC_CLOCK, boot_id=BOOT_ID):
    """Decide, and set the clock only for SET. Returns admin.py's result dict: state is the decision."""
    before = now()
    result = decide(epoch, source, int(before), synchronized())
    out = dict(state=result, source=source, epoch=epoch, before=int(before))
    if type(epoch) is int:
        out["delta"] = epoch - int(before)
    if result != "SET":
        return out
    (setter or (lambda t: time.clock_settime(time.CLOCK_REALTIME, t)))(float(epoch))
    try:
        os.utime(floor, (epoch, epoch))
        out["floor"] = "updated"
    except OSError as error:
        out["floor"] = "not updated: " + type(error).__name__
    out["after"] = int(now())
    try:
        boot = pathlib.Path(boot_id).read_text().strip()
    except OSError:
        boot = ""
    try:
        write_status(pathlib.Path(folder), dict(source=source, epoch=epoch, before=out["before"], delta=out["delta"],
                                                set_at=out["after"], boot_id=boot), directory)
        out["status"] = "written"
    except (OSError, RuntimeError) as error:
        out["status"] = "not written: " + (str(error) if isinstance(error, RuntimeError) else type(error).__name__)
    return out
