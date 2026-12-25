"""GuToChat 2.5.0 (point 2c-1): Base moves its clock forward from the GPS time in position reports from the user's
own trackers, received directly on Base's Meshtastic radios. Ported from the running Base (gutochat_gps_clock.py,
P08 22.11.2026); the rules are unchanged, only the paths and the way the clock is set are the package's.

Positions on a shared Meshtastic channel are not authenticated: anyone can send a position with any node id.
So one report is never enough. The rule:

- only on Base, only when the tracker list /etc/gutochat/base/gps-clock.json exists (set with
  admin.py gps-clock); without it nothing happens;
- only direct radio receptions ("meshtastic.receive.position") from a listed tracker on its listed radio (route),
  with GPS time ("time"), internal GPS (location_source 2) and at least MIN_SATS satellites;
- each radio's module records its latest observation with the boot clock (CLOCK_BOOTTIME), so an observation can
  be carried forward exactly while the wall clock is wrong; other boots are ignored;
- at least AGREE observations from DIFFERENT radios, each at most MAX_AGE_SECONDS old, must give the same current
  time within AGREE_SECONDS; the earliest of the agreeing estimates is used;
- only if that is at least MIN_AHEAD_SECONDS ahead of our clock is the clock service asked (source
  meshtastic-gps). The service itself refuses when NTP is synchronized, when the step is backwards or more than
  30 days.

The tracker list is read again when it changes, so no module has to be restarted. Errors here never affect the
position store: the product's own result is always returned unchanged."""
import json
import os
import re
import socket
import stat
import time
from pathlib import Path

CONFIG = Path("/etc/gutochat/base/gps-clock.json")
STATE = Path("/var/lib/gutochat/data/base/gps-clock")
SOCKET = "/run/gutochat-clock.sock"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
SOURCE = "meshtastic.receive.position"
LOC_INTERNAL = 2
MIN_SATS = 4
AGREE = 2
AGREE_SECONDS = 60
MAX_AGE_SECONDS = 3 * 3600
MIN_AHEAD_SECONDS = 60
MIN_INTERVAL_SECONDS = 60
EARLIEST, LATEST = 1_700_000_000, 4_102_444_800
ROUTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
NODE = re.compile(r"![0-9a-f]{8}")
MAX_TRACKERS = 8


def boot_id(path=BOOT_ID):
    return path.read_text().strip()


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def ask_service(epoch, path=SOCKET, timeout=15):
    """Ask the clock service to move the clock forward to epoch. True when it answers SET."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall((json.dumps({"epoch": int(epoch), "source": "meshtastic-gps"}) + "\n").encode())
            data = b""
            while not data.endswith(b"\n") and len(data) < 4096:
                part = s.recv(4096)
                if not part:
                    break
                data += part
        return json.loads(data).get("state") == "SET"
    except (OSError, ValueError, AttributeError):
        return False


def trackers_from(data):
    """{"schema_version": 1, "trackers": {"mesh868": ["!a1b2c3d4"], ...}} -> {route: {node ids}}, or None."""
    try:
        if data.get("schema_version") != 1 or set(data) != {"schema_version", "trackers"}:
            return None
        result = {}
        for route, nodes in data["trackers"].items():
            if not ROUTE.fullmatch(route) or not isinstance(nodes, list) or not 0 < len(nodes) <= MAX_TRACKERS:
                return None
            if not all(isinstance(n, str) and NODE.fullmatch(n) for n in nodes):
                return None
            result[route] = set(nodes)
    except (AttributeError, TypeError):
        return None
    return result or None


def load_trackers(path=CONFIG, gid=None, owner=0):
    """The tracker list, if the file is root-owned, 0640, of our group, under root-owned folders; else None.
    (owner, of the file only, is for tests.)"""
    gid = os.getegid() if gid is None else gid
    try:
        for parent in reversed(path.parents):
            m = parent.lstat()
            if not stat.S_ISDIR(m.st_mode) or m.st_uid != 0 or m.st_mode & 0o022:
                return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            m = os.fstat(stream.fileno())
            if not stat.S_ISREG(m.st_mode) or m.st_uid != owner or m.st_gid != gid or stat.S_IMODE(m.st_mode) != 0o640 \
                    or m.st_size > 16384:
                return None
            return trackers_from(json.loads(stream.read()))
    except (OSError, ValueError):
        return None


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def gps_epoch(position):
    """The GPS time of a report that may be used, else None."""
    if not isinstance(position, dict):
        return None
    epoch = _int(position.get("time"))
    source = position.get("location_source", position.get("locationSource"))
    if source == "LOC_INTERNAL":
        source = LOC_INTERNAL
    sats = _int(position.get("sats_in_view", position.get("satsInView")))
    if epoch is None or not EARLIEST < epoch < LATEST or _int(source) != LOC_INTERNAL:
        return None
    if sats is None or sats < MIN_SATS:
        return None
    return epoch


class GpsClock:
    def __init__(self, route, *, trackers=load_trackers, state=STATE, set_clock=ask_service, now=time.time,
                 boot=boottime, boot_id=boot_id, monotonic=time.monotonic):
        self.route, self.load, self.state = route, trackers, Path(state)
        self.set_clock, self.now, self.boot, self.boot_id, self.monotonic = set_clock, now, boot, boot_id, monotonic
        self._last_attempt = None

    def observe(self, node_id, position, source):
        """Record one report (if usable) and set the clock when enough radios agree. Returns the decision."""
        if source != SOURCE:
            return "IGNORED"
        trackers = self.load()
        if trackers is None:
            return "OFF"
        if str(node_id) not in trackers.get(self.route, ()):
            return "IGNORED"
        epoch = gps_epoch(position)
        if epoch is None:
            return "NOT_GPS"
        current_boot = self.boot_id()
        self._record(dict(boot=current_boot, node=str(node_id), gps=epoch, at=self.boot()))
        estimate = self.agreed_now(trackers, current_boot)
        if estimate is None:
            return "NO_AGREEMENT"
        if estimate - self.now() < MIN_AHEAD_SECONDS:
            return "IN_STEP"
        if self._last_attempt is not None and self.monotonic() - self._last_attempt < MIN_INTERVAL_SECONDS:
            return "RATE_LIMITED"
        self._last_attempt = self.monotonic()
        return "SET" if self.set_clock(int(estimate)) else "REFUSED"

    def _record(self, observation):
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = self.state / f"obs-{self.route}.json"
        tmp = target.with_name(target.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(observation, sort_keys=True))
        os.replace(tmp, target)

    def agreed_now(self, trackers, current_boot):
        """Earliest current time on which AGREE different radios agree, or None."""
        now_boot = self.boot()
        estimates = []
        for route, nodes in trackers.items():
            try:
                o = json.loads((self.state / f"obs-{route}.json").read_bytes())
                age = now_boot - float(o["at"])
                if (o["boot"] != current_boot or str(o["node"]) not in nodes or not 0 <= age <= MAX_AGE_SECONDS
                        or type(o["gps"]) is not int):
                    continue
            except (OSError, ValueError, KeyError, TypeError):
                continue
            estimates.append(o["gps"] + age)
        estimates.sort()
        for i, low in enumerate(estimates):
            group = [e for e in estimates[i:] if e - low <= AGREE_SECONDS]
            if len(group) >= AGREE:
                return low
        return None


def install(module, route, **options):
    """Wrap the Meshtastic module's PositionStore (meshbridge) in this process. Inactive without a tracker list."""
    clock = GpsClock(route, **options)
    original = module.PositionStore

    class GpsClockPositionStore(original):
        def upsert_latest(self, network, node_id, position, *args, **kwargs):
            result = super().upsert_latest(network, node_id, position, *args, **kwargs)
            try:
                if result not in ("invalid", "suspicious") and network == route:
                    clock.observe(node_id, position, kwargs.get("source"))
            except Exception:
                pass
            return result

    module.PositionStore = GpsClockPositionStore
    return clock
