"""GuToChat 2.5.0 (points 7, 8 and 9): the APRS switches on Base (admin.py aprs-is / sdr / igate) and on Field
(admin.py sdr field: ask Base for APRS over LoRa or not), and the APRS services with the role on deactivate/resume.
Root only; the file helpers come from admin.py (protected paths, atomic writes)."""
import json
import re
import subprocess
import time

import aprs_is


def _manifest(layout, protected, role="base"):
    cfgdir = layout.CONFIG / role
    if not (cfgdir / "installation.json").exists():
        raise RuntimeError("REGISTRATION_MISSING")
    manifest = json.loads(protected(cfgdir / "installation.json").read_bytes())
    if set(manifest) != {"schema_version", "selection", "units"} or manifest["schema_version"] != 1:
        raise RuntimeError("INSTALLATION_REGISTRATION_INVALID")
    s = layout.selection(**manifest["selection"])
    if s["role"] != role:
        raise RuntimeError("ROLE_REGISTRATION_INVALID")
    return s


def _present(path):
    return path.exists() or path.is_symlink()


def read_record(layout, protected):
    path = layout.CONFIG / "base" / aprs_is.FILE
    if not _present(path):
        return None
    try:
        return aprs_is.parse(protected(path).read_bytes())
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def read_sdr(layout, protected):
    path = layout.CONFIG / "base" / aprs_is.SDR_FILE
    if not _present(path):
        return None
    try:
        return aprs_is.sdr_parse(protected(path).read_bytes())
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def read_lora(layout, protected):
    path = layout.CONFIG / "base" / aprs_is.LORA_FILE
    if not _present(path):
        return None
    try:
        return aprs_is.lora_parse(protected(path).read_bytes())
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def igate_on(layout, protected):
    path = layout.CONFIG / "base" / aprs_is.IGATE_FILE
    if not _present(path):
        return False
    try:
        aprs_is.igate_parse(protected(path).read_bytes())
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    return True


def _ours(name, s):
    """The unit texts this package may stop and remove (current, and earlier builds of this package)."""
    if name == aprs_is.UNIT:
        return [aprs_is.unit_text(s)] + aprs_is.previous_unit_texts(s)
    if name in aprs_is.IGATE_UNITS:
        return [aprs_is.igate_unit_texts(s)[name]]
    if name in (aprs_is.LORA_UNIT, aprs_is.LORA_TIMER):
        return [aprs_is.lora_unit_texts(s)[name]]
    return [aprs_is.sdr_unit_texts(s)[name]] + aprs_is.previous_sdr_unit_texts(s)[name]


def _remove(name, s, layout, *, protected, systemctl):
    path = layout.UNIT_DIR / name
    if not _present(path):
        return False
    if protected(path).read_bytes().decode("utf-8", "replace") not in _ours(name, s):
        raise RuntimeError("APRS_UNIT_MODIFIED_REVIEW_REQUIRED")
    systemctl("stop", name)
    systemctl("disable", name)
    if protected(path).read_bytes().decode("utf-8", "replace") not in _ours(name, s):   # recheck after stopping
        raise RuntimeError("APRS_UNIT_MODIFIED_REVIEW_REQUIRED")
    path.unlink()
    return True


def _write(name, text, s, layout, *, protected, replace_file, write_new, systemctl):
    path = layout.UNIT_DIR / name
    raw = text.encode()
    if _present(path):
        current = protected(path).read_bytes()
        if current == raw:
            return
        if current.decode("utf-8", "replace") not in _ours(name, s):
            raise RuntimeError("APRS_UNIT_MODIFIED_REVIEW_REQUIRED")
        replace_file(path, raw, 0o644, 0)                  # an earlier build of this package: replaced
        return
    if systemctl("show", "--property=FragmentPath", "--value", name).stdout.strip():
        raise RuntimeError("UNIT_ALREADY_REGISTERED")
    write_new(path, raw, 0o644)


def stop_all(s, layout, *, protected, systemctl):
    """Stop and remove every APRS unit of this package (iGate first, then SDR). True if any was there."""
    order = aprs_is.IGATE_UNITS + (aprs_is.LORA_TIMER, aprs_is.LORA_UNIT,
                                   aprs_is.SDR_TIMER, aprs_is.SDR_UNIT, aprs_is.SDR_RELEASE, aprs_is.UNIT)
    for name in order:                                                                       # check all before any stop
        path = layout.UNIT_DIR / name
        if _present(path) and protected(path).read_bytes().decode("utf-8", "replace") not in _ours(name, s):
            raise RuntimeError("APRS_UNIT_MODIFIED_REVIEW_REQUIRED")
    removed = False
    for name in order:
        removed = _remove(name, s, layout, protected=protected, systemctl=systemctl) or removed
    if removed:
        systemctl("daemon-reload")
    return removed


def activation_runner(s, run=subprocess.run):
    """The iGate's activation boundary, run as the registered user (the outbox's owner, never root): a function of
    the command's arguments that returns its JSON answer, or raises RuntimeError(IGATE_ACTIVATION_<code>)."""
    def activation(*args):
        argv = ["/usr/sbin/runuser", "-u", s["username"], "--", "/usr/bin/python3", "-I", "-B", aprs_is.IGATE_ACTIVATION, *args]
        try:
            done = run(argv, capture_output=True, text=True, timeout=150, cwd=aprs_is.BASE_DATA,
                       env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"})
        except subprocess.TimeoutExpired:
            raise RuntimeError("IGATE_ACTIVATION_TIMEOUT") from None
        lines = (done.stdout or "").strip().splitlines()
        try:
            answer = json.loads(lines[-1]) if lines else None
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise RuntimeError("IGATE_ACTIVATION_NO_ANSWER")
        if done.returncode != 0 or "error" in answer:
            code = str(answer.get("error", "FAILED"))
            raise RuntimeError("IGATE_ACTIVATION_" + (code if re.fullmatch(r"[A-Za-z0-9_]{1,80}", code) else "FAILED"))
        return answer
    return activation


def start_all(s, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep, settle=8.0, activate=None):
    """Write and start the units the switches ask for. True when the APRS service is active without restarts
    (the SDR receiver may wait for its stick: its timer retries every minute). With `activate` (the iGate switched
    on from off) a no-backfill boundary is set once the outbox has caught up, and activated before the uplink starts;
    if the uplink then does not run, the boundary is rolled back."""
    aprs_on = read_record(layout, protected) is not None
    sdr = read_sdr(layout, protected)
    lora = read_lora(layout, protected)
    igate = igate_on(layout, protected) and aprs_on and sdr is not None
    if not aprs_on and sdr is None and lora is None:
        return None
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new, systemctl=systemctl)
    _write(aprs_is.UNIT, aprs_is.unit_text(s), s, layout, **kw)
    if sdr is not None:
        for name, text in aprs_is.sdr_unit_texts(s).items():
            _write(name, text, s, layout, **kw)
    if lora is not None:
        for name, text in aprs_is.lora_unit_texts(s).items():
            _write(name, text, s, layout, **kw)
    if igate:
        for name, text in aprs_is.igate_unit_texts(s).items():
            _write(name, text, s, layout, **kw)
    systemctl("daemon-reload")
    systemctl("enable", aprs_is.UNIT)
    systemctl("restart", aprs_is.UNIT)
    sleep(settle)
    state = systemctl("is-active", aprs_is.UNIT, check=False).stdout.strip()
    restarts = systemctl("show", aprs_is.UNIT, "-p", "NRestarts", "--value", check=False).stdout.strip()
    if sdr is not None:
        systemctl("enable", aprs_is.SDR_TIMER)
        systemctl("start", aprs_is.SDR_TIMER)
        systemctl("start", "--no-block", aprs_is.SDR_UNIT)
    if lora is not None:
        systemctl("enable", aprs_is.LORA_TIMER)
        systemctl("start", aprs_is.LORA_TIMER)
        systemctl("start", "--no-block", aprs_is.LORA_UNIT)
    if igate:
        systemctl("enable", aprs_is.IGATE_OUTBOX_TIMER)
        systemctl("start", aprs_is.IGATE_OUTBOX_TIMER)
        systemctl("start", "--no-block", aprs_is.IGATE_OUTBOX)
        boundary = activate("prepare")["boundary_id"] if activate is not None else None

        def roll_back():
            if boundary is not None:
                try:
                    activate("finalize", "--boundary-id", boundary, "--status", "rolled_back")
                except Exception:
                    pass
        try:
            if boundary is not None:
                activate("finalize", "--boundary-id", boundary, "--status", "activated")
            systemctl("enable", aprs_is.IGATE_UPLINK)
            systemctl("restart", aprs_is.IGATE_UPLINK)
            sleep(settle)
            up = systemctl("is-active", aprs_is.IGATE_UPLINK, check=False).stdout.strip()
        except BaseException:
            roll_back()
            raise
        if up != "active":
            roll_back()
        state = state if up == "active" else "IGATE_" + (up or "unknown")
    return state == "active" and restarts == "0"


def _put(path, raw, *, protected, replace_file, write_new):
    if _present(path):
        protected(path)
        replace_file(path, raw, 0o644, 0)
    else:
        write_new(path, raw, 0o644)


def _switch(layout, name, new_raw, *, protected, replace_file, write_new, systemctl, sleep, activate=None):
    """Set one switch file (None = off), then apply both switches; on a failed start put everything back."""
    s = _manifest(layout, protected)
    path = layout.CONFIG / "base" / name
    old_raw = protected(path).read_bytes() if _present(path) else None
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new)
    stop_all(s, layout, protected=protected, systemctl=systemctl)

    def restore():
        if old_raw is None:
            if _present(path):
                path.unlink()
        else:
            _put(path, old_raw, **kw)

    if new_raw is None:
        if old_raw is not None:
            path.unlink()
    else:
        _put(path, new_raw, **kw)
    try:
        started = start_all(s, layout, systemctl=systemctl, sleep=sleep, activate=activate, **kw)
    except BaseException:
        stop_all(s, layout, protected=protected, systemctl=systemctl)
        restore()
        raise
    if started is False:
        stop_all(s, layout, protected=protected, systemctl=systemctl)          # never leave a failing service behind
        restore()
        raise RuntimeError("APRS_START_FAILED")
    return old_raw


def configure(role, on, login, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep):
    """admin.py aprs-is base on <login> | off."""
    if role != "base":
        raise RuntimeError("APRS_IS_ONLY_ON_BASE")
    _manifest(layout, protected)
    current = read_record(layout, protected)
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new, systemctl=systemctl, sleep=sleep)
    if not on:
        if login is not None:
            raise RuntimeError("APRS_IS_LOGIN_ONLY_WITH_ON")
        if current is None:
            return {"role": "base", "state": "APRS_IS_OFF", "changed": False}
        if igate_on(layout, protected):
            raise RuntimeError("IGATE_ON_TURN_IT_OFF_FIRST")
        _switch(layout, aprs_is.FILE, None, **kw)
        return {"role": "base", "state": "APRS_IS_OFF", "changed": True}
    cfgdir = layout.CONFIG / "base"
    core = json.loads(protected(cfgdir / "config.json").read_bytes())
    try:
        station = layout.station_from(core)
        rec = aprs_is.record(station, login)
        aprs_is.runtime_config(core, station, rec, read_sdr(layout, protected), read_lora(layout, protected) is not None)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    except KeyError:
        raise RuntimeError("APRS_IS_CORE_CONFIGURATION_INVALID") from None
    _switch(layout, aprs_is.FILE, aprs_is.encode(rec), **kw)
    return {"role": "base", "state": "APRS_IS_ON", "login": rec["login"], "changed": rec != current}


V4_HINT = re.compile(r"\bV4", re.IGNORECASE)


def configure_sdr(role, on, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep,
                  find=None, programs=None, interval=None, lora=None):
    """admin.py sdr base on | off (the receiver), sdr field on | off (ask Base for APRS over LoRa).
    LORA260 b4: sdr field on [--interval 300|900|1800] [--lora on|off]."""
    if role == "field":
        return _field(on, layout, protected=protected, replace_file=replace_file, write_new=write_new,
                      interval=interval, lora=lora)
    if role != "base":
        raise RuntimeError("ROLE_INVALID")
    if interval is not None or lora is not None:
        raise RuntimeError("APRS_FIELD_OPTIONS_ONLY_ON_FIELD")
    _manifest(layout, protected)
    current = read_sdr(layout, protected)
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new, systemctl=systemctl, sleep=sleep)
    if not on:
        if current is None:
            return {"role": "base", "state": "SDR_OFF", "changed": False}
        if igate_on(layout, protected):
            raise RuntimeError("IGATE_ON_TURN_IT_OFF_FIRST")
        _switch(layout, aprs_is.SDR_FILE, None, **kw)
        return {"role": "base", "state": "SDR_OFF", "changed": True}
    import os
    missing = [p for p in (programs or ("/usr/bin/rtl_fm", "/usr/bin/direwolf")) if not os.path.exists(p)]
    if missing:
        raise RuntimeError("SDR_PROGRAMS_MISSING")            # sudo apt install rtl-sdr direwolf
    if find is None:
        import sdr_usb
        find = sdr_usb.record_for_present
    rec = aprs_is.sdr_parse(find())
    core = json.loads(protected(layout.CONFIG / "base" / "config.json").read_bytes())
    try:
        station = layout.station_from(core)
        aprs = read_record(layout, protected)
        aprs_is.runtime_config(core, station, aprs, rec, read_lora(layout, protected) is not None)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    except KeyError:
        raise RuntimeError("APRS_IS_CORE_CONFIGURATION_INVALID") from None
    _switch(layout, aprs_is.SDR_FILE, aprs_is.encode(rec), **kw)
    result = {"role": "base", "state": "SDR_ON", "port": rec["port"], "product": rec["product"], "changed": rec != current}
    if V4_HINT.search(rec["product"]):
        # RTL-SDR Blog V4 / V4 Lite: Debian's librtlsdr opens them but hears nothing (proven 23.12). The system's
        # rtl_fm is still used; the user installs RTL-SDR Blog's driver as .deb (see INSTALLASJON.md).
        result["advice"] = "RTL_SDR_BLOG_DRIVER_NEEDED_FOR_V4"
    return result


def configure_igate(role, state, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep,
                    ask=None, new_passcode=False, run=subprocess.run):
    """admin.py igate base on [--new-passcode] | off | forget. On needs APRS-IS and SDR on and the station's call sign.
    The passcode is asked for (hidden) the first time or with --new-passcode, checked against the station's own call
    sign and kept as a root-only file; it is never an argument, never printed and never logged. Off keeps it; forget
    (only when off) removes it. Switching on from off sets a no-backfill boundary: what was heard before is never sent."""
    if role != "base":
        raise RuntimeError("IGATE_ONLY_ON_BASE")
    if state not in ("on", "off", "forget"):
        raise RuntimeError("IGATE_STATE_INVALID")
    _manifest(layout, protected)
    cfgdir = layout.CONFIG / "base"
    secret = cfgdir / aprs_is.PASSCODE_FILE
    current = igate_on(layout, protected)
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new, systemctl=systemctl, sleep=sleep)
    if state == "forget":
        if current:
            raise RuntimeError("IGATE_ON_TURN_IT_OFF_FIRST")
        if not _present(secret):
            return {"role": "base", "state": "IGATE_PASSCODE_FORGOTTEN", "changed": False}
        protected(secret)
        secret.unlink()
        return {"role": "base", "state": "IGATE_PASSCODE_FORGOTTEN", "changed": True}
    if state == "off":
        if new_passcode:
            raise RuntimeError("IGATE_NEW_PASSCODE_ONLY_WITH_ON")
        if not current:
            return {"role": "base", "state": "IGATE_OFF", "changed": False, "passcode_kept": _present(secret)}
        _switch(layout, aprs_is.IGATE_FILE, None, **kw)
        return {"role": "base", "state": "IGATE_OFF", "changed": True, "passcode_kept": _present(secret)}
    if read_record(layout, protected) is None:
        raise RuntimeError("IGATE_NEEDS_APRS_IS")
    if read_sdr(layout, protected) is None:
        raise RuntimeError("IGATE_NEEDS_SDR")
    core = json.loads(protected(cfgdir / "config.json").read_bytes())
    try:
        station = layout.station_from(core)
        call = aprs_is.igate_call(station)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    old_secret = protected(secret).read_bytes() if _present(secret) else None
    if old_secret is not None and not new_passcode:
        try:
            aprs_is.passcode_bytes(station["callsign"], old_secret.decode("ascii", "replace"))
        except ValueError:
            raise RuntimeError("IGATE_STORED_PASSCODE_NOT_THIS_CALLSIGN_USE_NEW_PASSCODE") from None
        raw = None
    else:
        if ask is None:
            raise RuntimeError("IGATE_PASSCODE_PROMPT_UNAVAILABLE")
        try:
            raw = aprs_is.passcode_bytes(station["callsign"], ask())
        except ValueError as error:
            raise RuntimeError(str(error)) from None
    if raw is not None:
        if old_secret is None:
            write_new(secret, raw, 0o600)
        else:
            protected(secret)
            replace_file(secret, raw, 0o600, 0)
    try:
        activate = None if current else activation_runner(_manifest(layout, protected), run)   # off -> on: a new boundary
        _switch(layout, aprs_is.IGATE_FILE, aprs_is.encode({"schema_version": aprs_is.SCHEMA}), activate=activate, **kw)
    except BaseException:
        if raw is not None:                     # a new passcode that never ran: put the old state back
            if old_secret is None:
                if _present(secret):
                    secret.unlink()
            else:
                replace_file(secret, old_secret, 0o600, 0)
        try:                                    # APRS receive (and SDR) keep running without the iGate
            start_all(_manifest(layout, protected), layout, protected=protected, replace_file=replace_file,
                      write_new=write_new, systemctl=systemctl, sleep=sleep)
        except Exception:
            pass
        raise
    return {"role": "base", "state": "IGATE_ON", "login": call, "changed": not current or raw is not None}


def _mesh_serial_paths(layout, protected):
    """The /dev/serial links of the registered mesh radios (never opened; only resolved to exclude them)."""
    path = layout.CONFIG / "base" / "module_registration.json"
    if not _present(path):
        return []
    data = json.loads(protected(path).read_bytes())
    return [item.get("stable_path") for item in data.get("inventory", []) if isinstance(item, dict)]


def configure_lora(role, on, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep,
                   port=None, find=None):
    """LORA260 L3: admin.py lora-aprs base on [usb-port] | off. The iGate does not depend on it."""
    if role != "base":
        raise RuntimeError("LORA_APRS_ONLY_ON_BASE")
    if not on and port is not None:
        raise RuntimeError("LORA_APRS_PORT_ONLY_WITH_ON")
    _manifest(layout, protected)
    current = read_lora(layout, protected)
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new, systemctl=systemctl, sleep=sleep)
    if not on:
        if current is None:
            return {"role": "base", "state": "LORA_APRS_OFF", "changed": False}
        _switch(layout, aprs_is.LORA_FILE, None, **kw)
        return {"role": "base", "state": "LORA_APRS_OFF", "changed": True}
    if find is None:
        import lora_aprs_usb
        find = lambda taken, port: lora_aprs_usb.record_for_present(lora_aprs_usb.taken_nodes(taken), port)
    rec = aprs_is.lora_parse(find(_mesh_serial_paths(layout, protected), port))
    core = json.loads(protected(layout.CONFIG / "base" / "config.json").read_bytes())
    try:
        station = layout.station_from(core)
        aprs_is.runtime_config(core, station, read_record(layout, protected), read_sdr(layout, protected), True)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    except KeyError:
        raise RuntimeError("APRS_IS_CORE_CONFIGURATION_INVALID") from None
    _switch(layout, aprs_is.LORA_FILE, aprs_is.encode(rec), **kw)
    return {"role": "base", "state": "LORA_APRS_ON", "port": rec["port"], "product": rec["product"],
            "changed": rec != current}


def _field(on, layout, *, protected, replace_file, write_new, interval=None, lora=None):
    """Field: APRS over LoRa from Base is on with parity unless this is off. Rewrites the GUI's parity policy (if
    parity is on); GuToChat Field reads it when it opens. LORA260 b4: with on, --interval and --lora are kept in
    aprs-field.json (written only when they change)."""
    import links as L
    _manifest(layout, protected, "field")
    cfgdir = layout.CONFIG / "field"
    if not on and (interval is not None or lora is not None):
        raise RuntimeError("APRS_FIELD_OPTIONS_ONLY_WITH_ON")
    sfile = cfgdir / L.FIELD_APRS_FILE
    try:
        old_interval, old_lora = L.field_aprs_settings(protected(sfile).read_bytes() if _present(sfile) else None)
        new_interval = old_interval if interval is None else interval
        new_lora = old_lora if lora is None else lora
        settings = L.encode_field_aprs(new_interval, new_lora)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    settings_changed = (new_interval, new_lora) != (old_interval, old_lora)
    if settings_changed:
        if _present(sfile):
            replace_file(sfile, settings, 0o644, 0)
        else:
            write_new(sfile, settings, 0o644)
    off = cfgdir / aprs_is.FIELD_OFF_FILE
    was_on = not _present(off)
    if on and not was_on:
        protected(off)
        off.unlink()
    elif not on and was_on:
        write_new(off, aprs_is.encode({"schema_version": 1}), 0o644)
    policy = cfgdir / L.POLICY
    if _present(policy):
        route = json.loads(protected(policy).read_bytes())["remote_base_control_route"]
        replace_file(policy, layout.encoded(L.field_policy(route, aprs=on, interval=new_interval, lora=new_lora)), 0o644, 0)
    return {"role": "field", "state": "APRS_FROM_BASE_ON" if on else "APRS_FROM_BASE_OFF",
            "changed": on != was_on or settings_changed, "parity": _present(policy),
            "interval": new_interval, "lora": new_lora}


def on_deactivate(role, s, layout, *, protected, systemctl):
    """admin.deactivate: the services go with the role (the switches are kept)."""
    if role == "base":
        stop_all(s, layout, protected=protected, systemctl=systemctl)


def on_activate(role, s, layout, *, protected, write_new, systemctl, replace_file=None, sleep=time.sleep):
    """admin.activate: start the services again when a switch is on. Never fails the role: the radio comes first."""
    if role != "base":
        return None
    try:
        started = start_all(s, layout, protected=protected, replace_file=replace_file, write_new=write_new,
                            systemctl=systemctl, sleep=sleep)
    except Exception:
        return "START_FAILED"
    return "OFF" if started is None else "ON" if started else "START_FAILED"
