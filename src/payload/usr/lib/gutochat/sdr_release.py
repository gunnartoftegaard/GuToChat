"""GuToChat 2.5.0 (point 9): gutochat-base-sdr-release.service (root, one-shot, before the receiver). Frees only the
registered RTL-SDR from Linux' DVB-TV driver. Nothing permanent: no file in /etc/modprobe.d, no module unloaded.
Stick absent or another stick: exit 0 (the timer tries again); another driver bound: exit 1 (nothing touched)."""
import importlib.util
import json
import os
import pathlib
import sys

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat/base")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv=sys.argv, config=CONFIG, code=CODE, sys_root=None):
    if argv[1:] != ["base"]:
        raise SystemExit("BASE_REQUIRED")
    sys.dont_write_bytecode = True
    aprs_is = _load("gutochat_aprs_is", code / "aprs_is.py")
    usb = _load("gutochat_sdr_usb", code / "sdr_usb.py")
    path = config / aprs_is.SDR_FILE
    try:
        meta = os.lstat(path)
        if meta.st_uid != 0 or meta.st_mode & 0o022 or not path.is_file() or path.is_symlink():
            raise ValueError("SDR_RECORD_NOT_PROTECTED")
        rec = aprs_is.sdr_parse(path.read_bytes())
    except (OSError, ValueError) as error:
        print(json.dumps({"sdr_release": {"state": "OFF", "reason": str(error) if isinstance(error, ValueError)
                                          else "SDR_OFF"}}), flush=True)
        return 0
    result = usb.release(rec, sys_root or usb.SYS)
    print(json.dumps({"sdr_release": result}), flush=True)
    return 1 if result["state"] == "REFUSED" else 0


if __name__ == "__main__":
    sys.exit(main())
