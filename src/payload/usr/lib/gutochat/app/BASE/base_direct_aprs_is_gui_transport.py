from __future__ import annotations

import json
import os
import stat
import subprocess
from typing import Any, Mapping, Sequence

from base_direct_aprs_is_control import (
    DirectAprsIsPolicy,
    DirectAprsIsSnapshot,
    SERVICE,
)

HELPER = "/usr/local/libexec/gutochat-base-direct-aprs-is-control"
SUDO = "/usr/bin/sudo"
PACKAGE_CHOICE = "/etc/gutochat/base/aprs-is.json"
PACKAGE_UNIT = "gutochat-base-aprsis.service"
SYSTEMCTL = "/usr/bin/systemctl"
PACKAGE_STATES = frozenset({"ON", "OFF", "ENABLED_INACTIVE", "ACTIVE_DISABLED"})
ALLOWED_ACTIONS = frozenset({"status", "on", "off"})


class BaseDirectAprsIsBackendError(RuntimeError):
    pass


def _argv(action: str) -> tuple[str, ...]:
    if action not in ALLOWED_ACTIONS:
        raise BaseDirectAprsIsBackendError("unsupported_action")
    return (SUDO, "-n", HELPER, action)


def helper_available(path: str = HELPER) -> bool:
    """True only for a root-owned regular file that group/others cannot write. No process is started."""
    try:
        meta = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022


def _run(
    action: str,
    *,
    runner=subprocess.run,
    timeout: float = 35.0,
) -> dict[str, Any]:
    argv = _argv(action)
    if not helper_available():
        raise BaseDirectAprsIsBackendError("helper_missing")
    try:
        cp = runner(
            argv,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except Exception as exc:
        raise BaseDirectAprsIsBackendError("helper_exec_failed") from exc

    if cp.returncode != 0:
        raise BaseDirectAprsIsBackendError("helper_nonzero")
    try:
        data = json.loads(cp.stdout)
    except Exception as exc:
        raise BaseDirectAprsIsBackendError("helper_invalid_json") from exc
    if not isinstance(data, dict):
        raise BaseDirectAprsIsBackendError("helper_invalid_reply")
    if data.get("service") != SERVICE:
        raise BaseDirectAprsIsBackendError("helper_wrong_service")
    return data


def _snapshot_from_helper_mapping(data: Mapping[str, object]) -> DirectAprsIsSnapshot:
    policy_obj = data.get("policy")
    headless_obj = data.get("headless")
    if not isinstance(policy_obj, Mapping):
        raise BaseDirectAprsIsBackendError("helper_policy_missing")
    if not isinstance(headless_obj, Mapping):
        raise BaseDirectAprsIsBackendError("helper_headless_missing")

    return DirectAprsIsSnapshot(
        active=bool(data.get("active", False)),
        enabled=bool(data.get("enabled", False)),
        headless_fresh=bool(headless_obj.get("fresh", False)),
        headless_running=bool(headless_obj.get("running", False)),
        headless_connected=bool(headless_obj.get("connected", False)),
        headless_error=str(headless_obj.get("error", "") or ""),
        policy=DirectAprsIsPolicy(
            receive_only=bool(policy_obj.get("receive_only", False)),
            aprs_transmit=bool(policy_obj.get("aprs_transmit", False)),
            cross_network_routing=bool(policy_obj.get("cross_network_routing", False)),
        ),
    )


def read_package_state(*, runner=subprocess.run, choice_path: str = PACKAGE_CHOICE) -> str:
    """APRS-IS receive as GuToChat 2.5.0 runs it (admin.py aprs-is). Reads without sudo.

    ON: chosen and running. OFF: not chosen. ENABLED_INACTIVE: chosen but not running.
    APRSRX259 b3: not chosen is OFF also while the service runs, because the same service serves the SDR (a2-rx.sock)
    and then connects nowhere. ACTIVE_DISABLED is no longer returned (kept in PACKAGE_STATES for older callers).
    """
    try:
        meta = os.lstat(choice_path)
    except FileNotFoundError:
        chosen = False
    except OSError as exc:
        raise BaseDirectAprsIsBackendError("package_choice_unreadable") from exc
    else:
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
            raise BaseDirectAprsIsBackendError("package_choice_untrusted")
        chosen = True
    try:
        cp = runner((SYSTEMCTL, "is-active", PACKAGE_UNIT), text=True, capture_output=True, check=False, timeout=5.0)
    except Exception as exc:
        raise BaseDirectAprsIsBackendError("package_unit_unreadable") from exc
    active = str(cp.stdout).strip() == "active"
    if not chosen:
        return "OFF"
    return "ON" if active else "ENABLED_INACTIVE"


def read_status(*, runner=subprocess.run) -> DirectAprsIsSnapshot:
    reply = _run("status", runner=runner, timeout=10.0)
    if reply.get("ok") is not True or reply.get("action") != "status":
        raise BaseDirectAprsIsBackendError("helper_status_failed")
    after = reply.get("after")
    if not isinstance(after, Mapping):
        raise BaseDirectAprsIsBackendError("helper_status_missing_after")
    return _snapshot_from_helper_mapping(after)


def set_enabled(target_on: bool, *, runner=subprocess.run) -> dict[str, Any]:
    action = "on" if target_on else "off"
    reply = _run(action, runner=runner, timeout=35.0)
    if reply.get("action") != action:
        raise BaseDirectAprsIsBackendError("helper_action_mismatch")
    return reply
