"""GuToChat 2.5.0 (point 10): the map publication switch on Base (admin.py map-pub base on | off | forget), and the
service with the role on deactivate/resume. Root only; the file helpers come from admin.py (protected paths, atomic
writes). The node is read from the radio on the chosen route; the user name and password are asked for (the password
hidden) and never printed, logged or passed as an argument. GuToChat never changes the radio's own settings."""
import json
import socket
import time

import map_pub


def _present(path):
    return path.exists() or path.is_symlink()


def _manifest(layout, protected):
    cfgdir = layout.CONFIG / "base"
    if not (cfgdir / "installation.json").exists():
        raise RuntimeError("REGISTRATION_MISSING")
    manifest = json.loads(protected(cfgdir / "installation.json").read_bytes())
    if set(manifest) != {"schema_version", "selection", "units"} or manifest["schema_version"] != 1:
        raise RuntimeError("INSTALLATION_REGISTRATION_INVALID")
    s = layout.selection(**manifest["selection"])
    if s["role"] != "base":
        raise RuntimeError("ROLE_REGISTRATION_INVALID")
    return s


def read_binding(layout, protected):
    path = layout.CONFIG / "base" / map_pub.BINDING_FILE
    if not _present(path):
        return None
    try:
        return map_pub.parse_binding(protected(path).read_bytes())
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def is_on(layout, protected):
    path = layout.CONFIG / "base" / map_pub.ARM_FILE
    if not _present(path):
        return False
    protected(path)
    return True


def route_port(layout, protected, route_key):
    """The route's local API port, from its registration (a Meshtastic radio of this Base)."""
    cfgdir = layout.CONFIG / "base"
    if not (cfgdir / "module_registration.json").exists():
        raise RuntimeError("MAP_PUB_NEEDS_A_MESHTASTIC_RADIO")
    registry = json.loads(protected(cfgdir / "registry.json").read_bytes())
    item = (registry.get("bindings") or {}).get(route_key)
    if not isinstance(item, dict) or not str(item.get("capability", "")).startswith("meshtastic_local_"):
        raise RuntimeError("MAP_PUB_ROUTE_NOT_A_REGISTERED_MESHTASTIC_RADIO")
    config = json.loads(protected(cfgdir / ("mesh-" + route_key + ".json")).read_bytes())
    mesh = config.get("meshtastic") or {}
    if mesh.get("route_key") != route_key or type(mesh.get("api_port")) is not int:
        raise RuntimeError("MAP_PUB_ROUTE_CONFIGURATION_INVALID")
    return mesh["api_port"]


def ask_bridge(port, request, timeout=5.0):
    wire = (json.dumps(request, separators=(",", ":")) + "\n").encode()
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall(wire)
        line = sock.makefile("rb").readline(1024 * 1024)
    answer = json.loads(line) if line else None
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        raise RuntimeError("MAP_PUB_BRIDGE_NO_ANSWER")
    return answer


def own_node(port, route_key, *, query=ask_bridge, wait=60.0, sleep=time.sleep, clock=time.monotonic):
    """The node on the route, as its bridge sees it, with MQTT and "proxy to client" on (set by the user in
    Meshtastic). Waits up to `wait` seconds for a bridge that was just restarted."""
    deadline = clock() + wait
    reason = "MAP_PUB_BRIDGE_NO_ANSWER"
    while True:
        try:
            status = query(port, {"command": "status"})["status"]
            if status.get("route_key") != route_key:
                raise RuntimeError("MAP_PUB_ROUTE_MISMATCH")
            node_id = map_pub.node(status.get("local_id"))
            device = query(port, {"command": "publication_status", "expected_node_id": node_id})["publication_status"]
            if device.get("publisher_node_id") == node_id and device.get("mqtt_enabled") is not None:
                if device.get("mqtt_enabled") is not True:
                    raise RuntimeError("MAP_PUB_NODE_MQTT_OFF")
                if device.get("proxy_to_client_enabled") is not True:
                    raise RuntimeError("MAP_PUB_NODE_PROXY_TO_CLIENT_OFF")
                return node_id
            reason = "MAP_PUB_NODE_STATE_UNKNOWN"
        except RuntimeError as error:
            if str(error) in ("MAP_PUB_ROUTE_MISMATCH", "MAP_PUB_NODE_MQTT_OFF", "MAP_PUB_NODE_PROXY_TO_CLIENT_OFF"):
                raise
            reason = str(error)
        except (OSError, ValueError, KeyError, TypeError):
            reason = "MAP_PUB_NODE_UNKNOWN"
        if clock() >= deadline:
            raise RuntimeError(reason)
        sleep(2.0)


def _stop(s, layout, *, protected, systemctl, route_key):
    path = layout.UNIT_DIR / map_pub.UNIT
    if not _present(path):
        return False
    texts = {map_pub.unit_text(s, key) for key in ([route_key] if route_key else [])}
    if protected(path).read_bytes().decode("utf-8", "replace") not in texts:
        raise RuntimeError("MAP_PUB_UNIT_MODIFIED_REVIEW_REQUIRED")
    systemctl("stop", map_pub.UNIT)
    systemctl("disable", map_pub.UNIT)
    path.unlink()
    systemctl("daemon-reload")
    return True


def _start(s, layout, route_key, *, protected, write_new, systemctl, sleep, settle):
    path = layout.UNIT_DIR / map_pub.UNIT
    raw = map_pub.unit_text(s, route_key).encode()
    if _present(path):
        if protected(path).read_bytes() != raw:
            raise RuntimeError("MAP_PUB_UNIT_MODIFIED_REVIEW_REQUIRED")
    else:
        if systemctl("show", "--property=FragmentPath", "--value", map_pub.UNIT).stdout.strip():
            raise RuntimeError("UNIT_ALREADY_REGISTERED")
        write_new(path, raw, 0o644)
    systemctl("daemon-reload")
    systemctl("enable", map_pub.UNIT)
    systemctl("restart", map_pub.UNIT)
    sleep(settle)
    state = systemctl("is-active", map_pub.UNIT, check=False).stdout.strip()
    restarts = systemctl("show", map_pub.UNIT, "-p", "NRestarts", "--value", check=False).stdout.strip()
    return state == "active" and restarts == "0"


def _put(path, raw, mode, *, protected, replace_file, write_new):
    if _present(path):
        protected(path)
        replace_file(path, raw, mode, 0)
    else:
        write_new(path, raw, mode)


def configure_map_pub(role, state, layout, *, protected, replace_file, write_new, systemctl, sleep=time.sleep,
                      route_key=None, broker=None, port=None, topic=None, ask_user=None, ask_password=None,
                      new_login=False, query=ask_bridge, settle=8.0, wait=60.0):
    """admin.py map-pub base on <route> <broker> <port> <root topic> [--new-login] | off | forget."""
    if role != "base":
        raise RuntimeError("MAP_PUB_ONLY_ON_BASE")
    if state not in ("on", "off", "forget"):
        raise RuntimeError("MAP_PUB_STATE_INVALID")
    if state != "on" and (new_login or any(v is not None for v in (route_key, broker, port, topic))):
        raise RuntimeError("MAP_PUB_ARGUMENTS_ONLY_WITH_ON")
    s = _manifest(layout, protected)
    cfgdir = layout.CONFIG / "base"
    arm_path, cred_path, bind_path = (cfgdir / map_pub.ARM_FILE, cfgdir / map_pub.CREDENTIALS_FILE,
                                      cfgdir / map_pub.BINDING_FILE)
    current = is_on(layout, protected)
    old_binding = read_binding(layout, protected)
    kw = dict(protected=protected, replace_file=replace_file, write_new=write_new)
    if state == "forget":
        if current:
            raise RuntimeError("MAP_PUB_ON_TURN_IT_OFF_FIRST")
        changed = False
        for path in (cred_path, bind_path):
            if _present(path):
                protected(path)
                path.unlink()
                changed = True
        if old_binding is not None:                   # the bridge stops offering its feed
            systemctl("restart", map_pub.adapter_unit(old_binding["network"]), check=False)
        return {"role": "base", "state": "MAP_PUB_FORGOTTEN", "changed": changed}
    if state == "off":
        if not current:
            return {"role": "base", "state": "MAP_PUB_OFF", "changed": False, "login_kept": _present(cred_path)}
        _stop(s, layout, protected=protected, systemctl=systemctl,
              route_key=old_binding["network"] if old_binding else None)
        protected(arm_path)
        arm_path.unlink()
        return {"role": "base", "state": "MAP_PUB_OFF", "changed": True, "login_kept": _present(cred_path)}
    if None in (route_key, broker, port, topic):
        raise RuntimeError("MAP_PUB_ON_NEEDS_ROUTE_BROKER_PORT_TOPIC")
    try:
        key = map_pub.route(route_key)
        host, number, root = map_pub.broker(broker), map_pub.port(port), map_pub.root_topic(topic)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    api_port = route_port(layout, protected, key)
    node_id = own_node(api_port, key, query=query, wait=wait, sleep=sleep)
    bound = map_pub.binding(key, node_id, host, str(number), root)
    old_raw = {p: (protected(p).read_bytes() if _present(p) else None) for p in (bind_path, cred_path, arm_path)}
    if old_raw[cred_path] is not None and not new_login:
        if not map_pub.credentials_match(old_raw[cred_path].decode("utf-8", "replace"), bound):
            raise RuntimeError("MAP_PUB_STORED_LOGIN_OTHER_NODE_OR_BROKER_USE_NEW_LOGIN")
        cred_raw = None
    else:
        if ask_user is None or ask_password is None:
            raise RuntimeError("MAP_PUB_LOGIN_PROMPT_UNAVAILABLE")
        try:
            cred_raw = map_pub.encode(map_pub.credentials(bound, ask_user(), ask_password()))
        except ValueError as error:
            raise RuntimeError(str(error)) from None
    old_route = old_binding["network"] if old_binding else None

    def restore():
        for path, raw in old_raw.items():
            if raw is None:
                if _present(path):
                    path.unlink()
            else:
                _put(path, raw, 0o644 if path == bind_path else 0o600, **kw)

    try:
        if current:
            _stop(s, layout, protected=protected, systemctl=systemctl, route_key=old_route)
        _put(bind_path, map_pub.encode(bound), 0o644, **kw)
        if cred_raw is not None:
            _put(cred_path, cred_raw, 0o600, **kw)
        _put(arm_path, map_pub.encode(map_pub.arm(bound)), 0o600, **kw)
        for route_name in {key, old_route} - {None}:
            systemctl("restart", map_pub.adapter_unit(route_name))     # the bridge offers its feed (or stops)
        own_node(api_port, key, query=query, wait=wait, sleep=sleep)     # the bridge is back, the node unchanged
        started = _start(s, layout, key, protected=protected, write_new=write_new, systemctl=systemctl,
                         sleep=sleep, settle=settle)
        if not started:
            raise RuntimeError("MAP_PUB_START_FAILED")
    except BaseException:
        try:
            _stop(s, layout, protected=protected, systemctl=systemctl, route_key=key)
        except Exception:
            pass
        restore()
        for route_name in {key, old_route} - {None}:
            systemctl("restart", map_pub.adapter_unit(route_name), check=False)
        if current and old_route is not None:
            try:
                _start(s, layout, old_route, protected=protected, write_new=write_new, systemctl=systemctl,
                       sleep=sleep, settle=settle)
            except Exception:
                pass
        raise
    return {"role": "base", "state": "MAP_PUB_ON", "route": key, "node": node_id, "broker": host, "port": number,
            "root_topic": root, "tls": False, "changed": old_raw[bind_path] != map_pub.encode(bound) or not current
            or cred_raw is not None}


def on_deactivate(role, s, layout, *, protected, systemctl):
    """admin.deactivate: the service goes with the role (switch, binding and login are kept)."""
    if role == "base":
        bound = read_binding(layout, protected)
        _stop(s, layout, protected=protected, systemctl=systemctl, route_key=bound["network"] if bound else None)


def on_activate(role, s, layout, *, protected, write_new, systemctl, sleep=time.sleep):
    """admin.activate: start the service again when the switch is on. Never fails the role: the radio comes first."""
    if role != "base":
        return None
    try:
        if not is_on(layout, protected):
            return "OFF"
        bound = read_binding(layout, protected)
        if bound is None:
            return "START_FAILED"
        return "ON" if _start(s, layout, bound["network"], protected=protected, write_new=write_new,
                              systemctl=systemctl, sleep=sleep, settle=8.0) else "START_FAILED"
    except Exception:
        return "START_FAILED"
