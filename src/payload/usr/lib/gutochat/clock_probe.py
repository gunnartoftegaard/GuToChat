"""GuToChat 2.5.0 (point 6): Field clock probe.

Without network Field has no time source of its own. Point 2c-2 moves Field's clock forward when an authentic
status answer from Base is ahead of it (clock service, source «peer-lc3»), but only a process that asks Base and
verifies the answer does that, and without a probe that is only GuToChat Field when someone refreshes the status.

This probe does what GuToChat Field does for one read-only status request, without a window. It is the probe that
runs on the reference Field since 09.12.2026 (proven off-grid 12.12), with the same rules and schedule:
  * exits at once when NTP is synchronized, or when parity (signed status, point 14) is off;
  * sends one signed BASE_STATUS_REQ (status key, read-only) to Base through the core's local API;
  * waits for the signed BASE_STATUS answer with the same request_id;
  * verifies it with check_freshness=True and check_replay=False: the MAC must be valid, and the clock hook
    (protocol.default_clock_sync -> clock service: only forward, only without NTP, only with parity, at most
    30 days) is called when the answer is ahead of us by more than the window. No nonce is recorded here;
  * repeats every FAST_INTERVAL for FAST_WINDOW, then every SLOW_INTERVAL, until NTP is synchronized or
    MAX_RUNTIME has passed. It does not stop after one SET: Base may itself be corrected later by GPS.

It is started by Field's core (core_entry.py, start_from_core) as the registered user, inside the core's sandbox, and
logs one JSON line per event to the core's journal. Keys come from links.environment('field', 'probe') (the same
status key as GuToChat Field); they are never printed. Only one probe runs at a time (lock in the data folder).
"""
from __future__ import annotations

import fcntl
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import uuid

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat/field")
DATA = pathlib.Path("/var/lib/gutochat/data/field")
POLICY = "field-base-parity-v1.json"
LOCK = "clock-probe.lock"
FAST_INTERVAL = 300.0
FAST_WINDOW = 3600.0
SLOW_INTERVAL = 900.0
MAX_RUNTIME = 6 * 3600.0
REPLY_TIMEOUT = 120.0
POLL_INTERVAL = 3.0
CORE_WAIT = 600.0
RESOURCE = "MAP_PUB"


def log(event, **fields):
    print(json.dumps({"field_clock_probe": dict(event=event, **fields)}, sort_keys=True), flush=True)


class Api:
    """Minimal core API client (same wire format as lorachat's client)."""
    def __init__(self, host, port, timeout=5.0):
        self.host, self.port, self.timeout = host, int(port), timeout

    def call(self, request):
        data = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            sock.sendall(data)
            response = json.loads(sock.makefile("rb").readline().decode("utf-8"))
        if not response.get("ok"):
            raise RuntimeError(str(response.get("error", "API_ERROR")))
        return response


def ntp_synchronized(run=subprocess.run):
    try:
        r = run(["/usr/bin/timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and (r.stdout or "").strip() == "yes"
    except (OSError, subprocess.TimeoutExpired):
        return False


def gateway(config):
    """(route, Base address) exactly as GuToChat Field chooses them for remote Base status."""
    if config.get("field_base_parity_enabled") is not True:
        return None
    control_route = str(config.get("remote_base_control_route", "mesh868"))
    route = str(config.get("remote_base_status_route", control_route))
    for item in config.get("meshtastic_gateways", []) or []:
        if not isinstance(item, dict) or not item.get("enabled", True):
            continue
        if str(item.get("route_key") or item.get("key")) == route:
            return route, int(item.get("gateway_address", 1))
    return None


class Probe:
    def __init__(self, protocol, auth, api, config, *, ntp=ntp_synchronized, now=time.time,
                 monotonic=time.monotonic, sleep=time.sleep, new_id=lambda: uuid.uuid4().hex[:12]):
        self.p, self.auth, self.api, self.config = protocol, auth, api, config
        self.ntp, self.now, self.monotonic, self.sleep, self.new_id = ntp, now, monotonic, sleep, new_id
        self.max_bytes = int(config.get("max_text_bytes", 190))
        self.max_fragments = max(2, min(int(config.get("lc3_max_fragments", 4)), 4))
        self.sync_results = []
        hook = auth.clock_sync

        def recording_hook(stamp):
            ok = bool(hook(stamp)) if hook is not None else False
            self.sync_results.append((int(stamp), ok))
            return ok
        auth.clock_sync = recording_hook if hook is not None else None

    def send_request(self, route, destination, request_id):
        frame = self.p.encode_base_status_request(request_id, route, RESOURCE)
        wire = self.auth.wrap(frame)
        parts = self.p.fragment_frame(wire, max_bytes=self.max_bytes, max_fragments=self.max_fragments)
        policy = self.p.control_transport_policy(frame, destination)
        uids = []
        for part in parts:
            request = {"command": "send", "destination": destination, "text": part}
            request.update(policy)
            uid = str(self.api.call(request).get("message_uid") or "")
            if uid:
                uids.append(uid)
        return uids

    def answers(self, rows, base_address):
        """Complete status envelopes received from Base (MAC checked later)."""
        assembler = self.p.FragmentAssembler(max_fragments=self.max_fragments)
        result = []
        for row in rows:
            if str(row.get("source", "")) != str(base_address):
                continue
            text = str(row.get("text", ""))
            control = self.p.parse_control(text)
            if control and control.get("command") == "FRAGMENT":
                key = ":".join((str(row.get("direction", "")), str(row.get("source", "")),
                                str(row.get("destination", ""))))
                try:
                    complete = assembler.add(control, source_key=key)
                except Exception:
                    continue
                if complete is not None:
                    result.append(complete)
            else:
                result.append(text)
        return [text for text in result if self.auth.is_authenticated_frame(text)]

    def check_answer(self, envelope, request_id):
        """None if not our answer; else the outcome after the freshness check (which may move the clock)."""
        try:
            inner = self.auth.unwrap(envelope, check_freshness=False, check_replay=False)
        except ValueError:
            return None                                   # bad MAC or not a status envelope: ignored
        parsed = self.p.parse_control(inner.text) or {}
        if parsed.get("command") != "BASE_STATUS" or parsed.get("request_id") != request_id:
            return None
        before = len(self.sync_results)
        try:
            self.auth.unwrap(envelope, check_freshness=True, check_replay=False)
            window = "inside"
        except ValueError:
            window = "outside"                            # e.g. Base behind us: never moves the clock
        tried = self.sync_results[before:]
        return dict(stamp=inner.timestamp, ahead=int(inner.timestamp - self.now()), window=window,
                    clock_set=any(ok for _, ok in tried), clock_tried=bool(tried))

    def attempt(self, route, base_address):
        request_id = self.new_id()
        try:
            uids = self.send_request(route, base_address, request_id)
        except Exception as exc:
            log("send_failed", reason=type(exc).__name__)
            return None
        if not uids:
            log("send_failed", reason="NOT_QUEUED")
            return None
        log("request_sent", request_id=request_id, frames=len(uids))
        deadline = self.monotonic() + REPLY_TIMEOUT
        while self.monotonic() < deadline:
            self.sleep(POLL_INTERVAL)
            try:
                rows = self.api.call({"command": "list_controls", "limit": 200}).get("messages", [])
            except Exception as exc:
                log("list_failed", reason=type(exc).__name__)
                continue
            for envelope in self.answers(rows, base_address):
                outcome = self.check_answer(envelope, request_id)
                if outcome is not None:
                    log("answer", request_id=request_id, **outcome)
                    return outcome
        log("no_answer", request_id=request_id)
        return None

    def core_ready(self):
        try:
            self.api.call({"command": "status"})
            return True
        except Exception:
            return False

    def run(self):
        target = gateway(self.config)
        if target is None:
            log("exit", reason="PARITY_OFF")
            return 0
        if not self.auth.enabled:
            log("exit", reason="STATUS_AUTH_NOT_CONFIGURED")
            return 0
        if self.auth.clock_sync is None:
            log("exit", reason="CLOCK_SERVICE_MISSING")
            return 0
        route, base_address = target
        started = self.monotonic()
        while not self.core_ready():                      # started together with the core: wait for its API
            if self.monotonic() - started >= CORE_WAIT:
                log("exit", reason="CORE_NOT_READY")
                return 0
            self.sleep(POLL_INTERVAL)
        while True:
            if self.ntp():
                log("exit", reason="NTP_SYNCHRONIZED")
                return 0
            if self.monotonic() - started >= MAX_RUNTIME:
                log("exit", reason="MAX_RUNTIME")
                return 0
            self.attempt(route, base_address)
            self.sleep(FAST_INTERVAL if self.monotonic() - started < FAST_WINDOW else SLOW_INTERVAL)


def single_instance(folder=DATA):
    """An exclusive lock in the data folder, kept open for the probe's lifetime; None when another probe runs."""
    handle = open(folder / LOCK, "a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def start_from_core(role, *, config=CONFIG, fork=os.fork, popen=subprocess.Popen, waitpid=os.waitpid, exit=os._exit):
    """Called by core_entry.py before the core starts: Field with parity on gets one detached probe. Never raises."""
    if role != "field" or not (config / POLICY).exists():
        return False
    try:
        pid = fork()
        if pid == 0:                                      # child: start the probe, then leave at once
            try:
                popen(["/usr/bin/python3", "-I", str(CODE / "clock_probe.py"), "field"], stdin=subprocess.DEVNULL,
                      close_fds=True)
            finally:
                exit(0)
        waitpid(pid, 0)                                   # the probe is re-parented; the core keeps no child
        return True
    except OSError:
        return False


def main(argv=sys.argv):
    if os.geteuid() == 0 or argv[1:] != ["field"]:
        raise SystemExit("ORDINARY_USER_AND_FIELD_REQUIRED")
    sys.dont_write_bytecode = True
    import importlib.util
    spec = importlib.util.spec_from_file_location("gutochat_links", str(CODE / "links.py"))
    links = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(links)
    env, reason = links.environment("field", "probe")
    links.apply_environment(os.environ, env)
    if reason is not None:
        log("exit", reason=reason)
        return 0
    lock = single_instance()
    if lock is None:
        log("exit", reason="ALREADY_RUNNING")
        return 0
    sys.path.insert(0, str(CODE / "app" / "FIELD"))
    import protocol
    from field_base_parity_policy import apply_field_base_parity_policy
    with open(CONFIG / "config.json", encoding="utf-8") as handle:
        config = apply_field_base_parity_policy(json.load(handle))
    try:
        auth = protocol.StatusAuthenticator.from_environment(None)
    except ValueError as exc:
        log("exit", reason="STATUS_AUTH_INVALID", detail=type(exc).__name__)
        return 0
    api = Api(str(config.get("api_host", "127.0.0.1")), int(config.get("api_port", 8765)))
    return Probe(protocol, auth, api, config).run()


if __name__ == "__main__":
    sys.exit(main())
