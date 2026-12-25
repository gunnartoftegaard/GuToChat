"""GuToChat 2.5.0 (point 9): find the RTL-SDR in sysfs and free it from Linux' DVB-TV driver. Reads sysfs only;
writes only the driver's unbind file (root, the registered stick only). Works for RTL-SDR Blog V3 and V4 alike: no
product name or serial number is fixed in the code; the stick is identified by what it reports and its USB port."""
import os
import pathlib

VID = "0bda"
PID = "2838"
DVB_DRIVER = "dvb_usb_rtl28xxu"
SYS = pathlib.Path("/sys")


def _text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def sticks(sys_root=SYS):
    """Every RTL2832U stick on the bus: [{"port", "manufacturer", "product", "serial"}], sorted by port."""
    root = pathlib.Path(sys_root) / "bus" / "usb" / "devices"
    found = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return found
    for dev in entries:
        if ":" in dev.name or "-" not in dev.name:
            continue
        if (_text(dev / "idVendor") or "").lower() != VID or (_text(dev / "idProduct") or "").lower() != PID:
            continue
        found.append({"port": dev.name, "manufacturer": _text(dev / "manufacturer") or "",
                      "product": _text(dev / "product") or "", "serial": _text(dev / "serial") or ""})
    return sorted(found, key=lambda d: d["port"])


def record_for_present(sys_root=SYS):
    """The record for `admin.py sdr base on`: exactly one RTL-SDR must be plugged in."""
    found = sticks(sys_root)
    if not found:
        raise RuntimeError("SDR_NOT_FOUND")
    if len(found) != 1:
        raise RuntimeError("SDR_MORE_THAN_ONE")
    return dict(found[0], schema_version=1)


def registered(rec, sys_root=SYS):
    """(True, None) when the registered stick is the only RTL-SDR and sits where it was registered;
    otherwise (False, reason). rtl_fm then uses device index 0."""
    found = sticks(sys_root)
    if not found:
        return False, "SDR_NOT_PRESENT"
    if len(found) != 1:
        return False, "SDR_MORE_THAN_ONE"
    want = {k: rec[k] for k in ("port", "manufacturer", "product", "serial")}
    if found[0] != want:
        return False, "SDR_NOT_THE_REGISTERED_ONE"
    return True, None


def interfaces(port, sys_root=SYS):
    """[(interface, driver or None)] of the stick at this port."""
    root = pathlib.Path(sys_root) / "bus" / "usb" / "devices"
    result = []
    for iface in sorted(root.glob(port + ":*"), key=lambda p: p.name):
        link = iface / "driver"
        result.append((iface.name, os.path.basename(os.readlink(link)) if link.is_symlink() else None))
    return result


def release(rec, sys_root=SYS, write=None):
    """Unbind the registered stick's interfaces from the DVB-TV driver. Absent or not the registered one: no-op
    (the timer tries again). Any other driver bound: refused (never touch what is not ours)."""
    ok, reason = registered(rec, sys_root)
    if not ok:
        return {"state": "NOT_READY", "reason": reason}
    bound = interfaces(rec["port"], sys_root)
    other = [(i, d) for i, d in bound if d not in (None, DVB_DRIVER)]
    if other:
        return {"state": "REFUSED", "reason": "SDR_OTHER_DRIVER", "interfaces": [i for i, _ in other]}
    todo = [i for i, d in bound if d == DVB_DRIVER]
    if not todo:
        return {"state": "FREE"}
    unbind = pathlib.Path(sys_root) / "bus" / "usb" / "drivers" / DVB_DRIVER / "unbind"
    for name in todo:
        if write is None:
            with open(unbind, "w", encoding="ascii") as handle:
                handle.write(name + "\n")
        else:
            write(unbind, name)
    return {"state": "RELEASED", "interfaces": todo}


def identity(rec, sys_root=SYS):
    """(bus, device number) of the registered stick now, or None. A new device number means it was unplugged."""
    dev = pathlib.Path(sys_root) / "bus" / "usb" / "devices" / rec["port"]
    try:
        return int(_text(dev / "busnum")), int(_text(dev / "devnum"))
    except (TypeError, ValueError):
        return None


def device_node(rec, sys_root=SYS, dev_root="/dev"):
    """The usbfs node rtl_fm opens (/dev/bus/usb/BBB/DDD), or None."""
    ident = identity(rec, sys_root)
    if ident is None:
        return None
    return os.path.join(dev_root, "bus", "usb", "%03d" % ident[0], "%03d" % ident[1])


def free(rec, sys_root=SYS):
    """For the receiver: the registered stick is present and no driver holds it."""
    ok, reason = registered(rec, sys_root)
    if not ok:
        return False, reason
    if any(d is not None for _, d in interfaces(rec["port"], sys_root)):
        return False, "SDR_HELD_BY_DRIVER"
    return True, None
