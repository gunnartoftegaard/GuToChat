"""Read local USB identity metadata only; never open serial ports or radios.

A radio is known by its USB serial number when that number is unique among the
connected serial devices (/dev/serial/by-id). Several radios with the same USB
serial number (for example CP2102 bridges that all report 0001) are known by the
USB port they are plugged into (/dev/serial/by-path), and must stay in that port.
"""
import hashlib
import json
import pathlib
import stat
import subprocess
from adapter_manifest import validate_inventory, CommissionError

SERIAL = pathlib.Path('/dev/serial')
REQUIRED = ('ID_VENDOR_ID', 'ID_MODEL_ID', 'ID_SERIAL_SHORT')


def udev_properties(path):
    result = subprocess.run(['/usr/bin/udevadm', 'info', '--query=property', '--name=' + pathlib.Path(path).as_posix()],
                            capture_output=True, text=True, timeout=5, check=True)
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)


def serial_key(properties):
    return tuple(properties[k] for k in REQUIRED)


def fingerprint(properties, by_port):
    fields = {k: properties[k] for k in REQUIRED}
    if by_port:
        fields['ID_PATH'] = properties['ID_PATH']
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def _link(path):
    """Stat a /dev/serial symlink to a character device; (device stat, udev properties)."""
    path = pathlib.Path(path)
    if not path.is_symlink():
        raise CommissionError('STABLE_USB_SYMLINK_REQUIRED')
    before = path.stat()
    if not stat.S_ISCHR(before.st_mode):
        raise CommissionError('SERIAL_CHARACTER_DEVICE_REQUIRED')
    properties = udev_properties(path)
    if any(not properties.get(k) for k in REQUIRED):
        raise CommissionError('UNIQUE_USB_SERIAL_REQUIRED')
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_rdev) != (after.st_dev, after.st_ino, after.st_rdev):
        raise CommissionError('USB_CHANGED_DURING_OBSERVATION')
    return after, properties


def _devices(root):
    """All connected USB serial devices: {device number: udev properties}, from by-path and by-id."""
    found = {}
    for folder in ('by-path', 'by-id'):
        directory = root / folder
        if not directory.exists():
            continue
        for link in sorted(directory.iterdir()):
            m, properties = _link(link)
            found.setdefault(m.st_rdev, properties)
    return found


def _shared(properties, devices, rdev):
    """True when another connected device reports the same vendor, model and USB serial number."""
    key = serial_key(properties)
    return any(serial_key(p) == key for number, p in devices.items() if number != rdev)


def _port_link(path, properties):
    """A by-path link must be the one named after the device's own USB port (ID_PATH + '-port<n>')."""
    port = properties.get('ID_PATH')
    if not port or not path.name.startswith(port + '-port') or not path.name[len(port) + 5:].isdigit():
        raise CommissionError('USB_PORT_PATH_REQUIRED')


def observe_path(path, root=None):
    """Observe one registered link. by-id: the serial number must be unique; by-path: the port must match."""
    root = SERIAL if root is None else pathlib.Path(root)
    path = pathlib.Path(path)
    if path.parent == root / 'by-id':
        by_port = False
    elif path.parent == root / 'by-path':
        by_port = True
    else:
        raise CommissionError('STABLE_USB_ID_REQUIRED')
    m, properties = _link(path)
    if by_port:
        _port_link(path, properties)
    elif _shared(properties, _devices(root), m.st_rdev):
        # Another radio with the same USB serial number could take over this by-id link.
        raise CommissionError('USB_IDENTITY_COLLISION')
    value = fingerprint(properties, by_port)
    observed = {'stable_path': path.as_posix(), 'device_number': m.st_rdev, 'identity_sha256': value}
    validate_inventory(observed)
    return value[:24], observed


def inventory(root=None):
    """Connected radios: by-id when the USB serial number is unique, otherwise by-path (USB port)."""
    root = SERIAL if root is None else pathlib.Path(root)
    devices = _devices(root)
    result = {}
    for rdev, properties in sorted(devices.items()):
        by_port = _shared(properties, devices, rdev)
        folder = root / ('by-path' if by_port else 'by-id')
        links = []
        if folder.exists():
            for link in sorted(folder.iterdir()):
                try:
                    if link.is_symlink() and link.stat().st_rdev == rdev:
                        links.append(link)
                except OSError:
                    continue
        if by_port:
            port = properties.get('ID_PATH', '')
            links = [l for l in links if l.name.startswith(port + '-port') and l.name[len(port) + 5:].isdigit()]
        if not links:
            continue     # no stable name for this device: it is not offered
        key, observed = observe_path(links[0], root)
        if key in result:
            raise CommissionError('USB_IDENTITY_COLLISION')
        result[key] = observed
    return result
