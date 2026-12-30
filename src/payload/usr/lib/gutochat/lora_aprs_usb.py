"""GuToChat 2.6.0 (LORA260 L3): find the LoRa APRS radio in sysfs.

The radio is a LoRa board with CA2RXU's LoRa APRS iGate firmware (KISS over a USB serial bridge, sending off). It is
known by its USB port and the strings it reports; nothing is fixed in the code. This module reads sysfs and resolves
the /dev/serial links of the registered mesh radios only. It never opens a serial port: opening one resets an ESP32
radio, and the mesh radios belong to their own adapters.
"""
import os
import pathlib
import re

SYS = pathlib.Path("/sys")
TTY_RE = re.compile(r"tty(USB|ACM)[0-9]{1,3}")


def _text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _ttys(dev):
    """The serial device names of one USB device (cp210x/ch34x: <if>/ttyUSBn; cdc_acm: <if>/tty/ttyACMn)."""
    names = set()
    for iface in dev.parent.glob(dev.name + ":*"):
        for item in list(iface.glob("tty*")) + list(iface.glob("tty/tty*")):
            if TTY_RE.fullmatch(item.name):
                names.add(item.name)
    return sorted(names)


def serial_devices(sys_root=SYS):
    """Every USB device with a serial port: [{"port", "manufacturer", "product", "serial", "tty"}], by port."""
    root = pathlib.Path(sys_root) / "bus" / "usb" / "devices"
    found = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return found
    for dev in entries:
        if ":" in dev.name or "-" not in dev.name:
            continue
        ttys = _ttys(dev)
        if len(ttys) != 1:
            continue                                   # none, or a device with several ports: not a LoRa APRS radio
        found.append({"port": dev.name, "manufacturer": _text(dev / "manufacturer") or "",
                      "product": _text(dev / "product") or "", "serial": _text(dev / "serial") or "", "tty": ttys[0]})
    return sorted(found, key=lambda d: d["port"])


def taken_nodes(stable_paths):
    """The /dev nodes the registered mesh radios use now (their /dev/serial links resolved)."""
    nodes = set()
    for path in stable_paths:
        if isinstance(path, str) and path.startswith("/dev/serial/"):
            nodes.add(os.path.realpath(path))
    return nodes


def record_for_present(taken=(), port=None, sys_root=SYS, dev_root="/dev"):
    """The record for `admin.py lora-aprs base on [usb-port]`: exactly one serial USB device that is not a registered
    mesh radio (or the one at the given USB port)."""
    taken = set(taken)
    found = [d for d in serial_devices(sys_root) if os.path.join(dev_root, d["tty"]) not in taken]
    if port is not None:
        found = [d for d in found if d["port"] == port]
    if not found:
        raise RuntimeError("LORA_APRS_NOT_FOUND")
    if len(found) != 1:
        raise RuntimeError("LORA_APRS_MORE_THAN_ONE")         # give the USB port: admin.py lora-aprs base on <port>
    rec = {k: found[0][k] for k in ("port", "manufacturer", "product", "serial")}
    return dict(rec, schema_version=1)


def present(rec, sys_root=SYS):
    """(tty name, None) when the registered radio sits where it was registered, else (None, reason)."""
    for dev in serial_devices(sys_root):
        if dev["port"] == rec["port"]:
            if any(dev[k] != rec[k] for k in ("manufacturer", "product", "serial")):
                return None, "LORA_APRS_NOT_THE_REGISTERED_ONE"
            return dev["tty"], None
    return None, "LORA_APRS_NOT_PRESENT"


def identity(rec, sys_root=SYS):
    """(bus, device number) of the radio now, or None. A new device number means it was unplugged."""
    dev = pathlib.Path(sys_root) / "bus" / "usb" / "devices" / rec["port"]
    try:
        return int(_text(dev / "busnum")), int(_text(dev / "devnum"))
    except (TypeError, ValueError):
        return None
