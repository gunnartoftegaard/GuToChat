"""GuToChat 2.5.0 (point 8): the receive-iGate state for GuToChat Base, read-only.

The iGate is switched in Terminal (admin.py igate base on | off, as root); the GUI never runs a privileged helper. Its state
is the switch file /etc/gutochat/base/aprs-igate.json (root-owned, not writable by others), the same file the uplink
checks before every connection, claim and send. The GUI's buttons stay disabled.
"""
from __future__ import annotations

import os
import stat
from typing import Any

from aprs_igate_control_client_v1 import SCHEMA

SWITCH = "/etc/gutochat/base/aprs-igate.json"
ALLOWED_OPERATIONS = frozenset({"status", "activate", "deactivate"})
IN_TERMINAL = "IGATE_SWITCH_IN_TERMINAL"


def _state(path: str = SWITCH) -> str:
    try:
        meta = os.lstat(path)
    except FileNotFoundError:
        return "OFF"
    except OSError:
        return "UNKNOWN_DEGRADED"
    if stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022:
        return "ON"
    return "UNKNOWN_DEGRADED"


def run_operation(operation: str, *, timeout: float | None = None, path: str = SWITCH) -> dict[str, Any]:
    del timeout
    state = _state(path)
    if operation == "status":
        if state == "UNKNOWN_DEGRADED":
            return {"schema": SCHEMA, "operation": "status", "ok": False, "state": state, "changed": False,
                    "result_code": "IGATE_SWITCH_FILE_INVALID"}
        return {"schema": SCHEMA, "operation": "status", "ok": True, "state": state, "changed": False,
                "result_code": "STATUS_" + state, "can_activate": False}
    if operation not in ALLOWED_OPERATIONS:
        operation = "status"
    return {"schema": SCHEMA, "operation": operation, "ok": False, "state": state, "changed": False,
            "result_code": IN_TERMINAL}


def read_status() -> dict[str, Any]:
    return run_operation("status")


def activate() -> dict[str, Any]:
    return run_operation("activate")


def deactivate() -> dict[str, Any]:
    return run_operation("deactivate")
