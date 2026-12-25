"""GuToChat 2.5.0 (point 2c-1): the tracker list for the GPS clock on Base, set with
  admin.py gps-clock base --tracker <radio>=<node id> [--tracker ...]     or     admin.py gps-clock base --off

The list says which of the user's own Meshtastic trackers may set Base's clock, and on which registered Meshtastic
radio (route) each is received. It is written to /etc/gutochat/base/gps-clock.json (root, group = the registered
user's group, 0640), which the Meshtastic modules read again when it changes; no service is stopped or started.
A previous list is copied to the broker backups first. At least two different radios are required, because the clock
is only set when two radios agree (gps_clock.py)."""
import json
import re
import time

ROUTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
NODE = re.compile(r"![0-9a-f]{8}")
MAX_TRACKERS = 8
FILENAME = "gps-clock.json"


def parse(items):
    """['mesh868=!a1b2c3d4', ...] -> {route: [node ids]} (sorted, no duplicates), or RuntimeError."""
    trackers = {}
    for item in items:
        route, sep, node = str(item).partition("=")
        node = node.strip().lower()
        if not sep or not ROUTE.fullmatch(route) or not NODE.fullmatch(node):
            raise RuntimeError("GPS_TRACKER_INVALID")
        trackers.setdefault(route, set()).add(node)
    if any(len(nodes) > MAX_TRACKERS for nodes in trackers.values()):
        raise RuntimeError("GPS_TOO_MANY_TRACKERS")
    if len(trackers) < 2:
        raise RuntimeError("GPS_CLOCK_NEEDS_TWO_RADIOS")
    return {route: sorted(nodes) for route, nodes in sorted(trackers.items())}


def configure(role, items, off, layout, *, protected, replace_file, write_new, now=None):
    if role != "base":
        raise RuntimeError("GPS_CLOCK_BASE_ONLY")
    cfgdir = layout.CONFIG / role
    if not (cfgdir / "installation.json").exists():
        raise RuntimeError("REGISTRATION_MISSING")
    manifest = json.loads(protected(cfgdir / "installation.json").read_bytes())
    if set(manifest) != {"schema_version", "selection", "units"} or manifest["schema_version"] != 1:
        raise RuntimeError("INSTALLATION_REGISTRATION_INVALID")
    s = layout.selection(**manifest["selection"])
    if s["role"] != role:
        raise RuntimeError("ROLE_REGISTRATION_INVALID")
    path = cfgdir / FILENAME
    old = protected(path).read_bytes() if (path.exists() or path.is_symlink()) else None
    if off:
        if items:
            raise RuntimeError("GPS_TRACKERS_WITH_OFF")
        new = None
    else:
        trackers = parse(items)
        registry = json.loads(protected(cfgdir / "registry.json").read_bytes())
        if any(route not in registry.get("bindings", {}) for route in trackers):
            raise RuntimeError("GPS_RADIO_NOT_REGISTERED")
        new = layout.encoded({"schema_version": 1, "trackers": trackers})
    if new == old:
        return {"role": role, "state": "UNCHANGED", "trackers": json.loads(old)["trackers"] if old else None}
    backup = None
    if old is not None:
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() if now is None else now))
        backup = layout.STATE / "broker" / role / "backups" / ("gps-clock-" + stamp)
        backup.mkdir(mode=0o700)
        write_new(backup / FILENAME, old)
    if new is None:
        path.unlink()
        return {"role": role, "state": "GPS_CLOCK_OFF", "backup": str(backup) if backup else None}
    replace_file(path, new, 0o640, s["gid"])
    return {"role": role, "state": "GPS_CLOCK_SAVED", "trackers": json.loads(new)["trackers"],
            "backup": str(backup) if backup else None}
