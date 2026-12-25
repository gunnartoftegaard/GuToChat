"""GuToChat 2.5.0 (points 2c-1 and 2c-2): the clock service. Moves the system clock forward for GuToChat's own processes.

Base and Field (Raspberry Pi 3) have no hardware clock. GuToChat's services run as the registered user with
NoNewPrivileges, so they cannot use sudo or pkexec. Instead they send one request to this service over the socket
/run/gutochat-clock.sock (gutochat-clock.socket, systemd socket activation). The service runs as root with only
CAP_SYS_TIME and CAP_FOWNER, and decides with the same rules as «Sett klokke» (clock_admin.py):

- only a user registered for a role (installation.json, uid checked with SO_PEERCRED) may ask;
- only the sources in ALLOWED: «meshtastic-gps» (GPS from the user's own trackers, Base) and «peer-lc3» (a signed
  LC3 frame from the other Pi, only while parity is on for the caller's role, see parity_on); «manual» is never
  accepted here, it needs the administrator password (admin.py clock-set);
- only while NTP is NOT synchronized, only forward, at least 60 s and at most 30 days, only plausible times;
- one request is one JSON line of at most MAX_REQUEST bytes: {"epoch": <int>, "source": "<name>"}; the answer is one
  JSON line with "state" (SET, NOT_AHEAD, NTP_SYNCHRONIZED, ...).
After SET the timesyncd floor is raised and the source is recorded in /var/lib/gutochat/clock/status.json, which
the «Klokke» box shows. No GuToChat service is stopped or started."""
import json
import os
import pathlib
import socket
import stat
import struct
import sys

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat")
STATE = pathlib.Path("/var/lib/gutochat")
ALLOWED = ("meshtastic-gps", "peer-lc3")
ROLES = ("base", "field")
MAX_REQUEST = 256
TIMEOUT_SECONDS = 5


def registered_uids(config=CONFIG, owner=0):
    """The uids registered in /etc/gutochat/<role>/installation.json (root-owned, not writable by others).
    (owner, of the file only, is for tests.)"""
    uids = set()
    for role in ROLES:
        path = config / role / "installation.json"
        try:
            for parent in [path.parent, *path.parent.parents]:
                m = parent.lstat()
                if not stat.S_ISDIR(m.st_mode) or m.st_uid != 0 or m.st_mode & 0o022:
                    raise PermissionError("PROTECTED_PARENT_REQUIRED")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as stream:
                m = os.fstat(stream.fileno())
                if not stat.S_ISREG(m.st_mode) or m.st_uid != owner or m.st_mode & 0o022 or m.st_size > 65536:
                    raise PermissionError("PROTECTED_FILE_REQUIRED")
                selection = json.loads(stream.read())["selection"]
            if selection.get("role") == role and type(selection.get("uid")) is int and selection["uid"] >= 1000:
                uids.add(selection["uid"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return uids


def _protected_bytes(path, owner):
    """The bytes of a root-protected file: every parent a root-owned directory not writable by others, the file
    itself regular, not a link, owned by owner (root; tests only), not writable by others, small."""
    for parent in [path.parent, *path.parent.parents]:
        m = parent.lstat()
        if not stat.S_ISDIR(m.st_mode) or m.st_uid != 0 or m.st_mode & 0o022:
            raise PermissionError("PROTECTED_PARENT_REQUIRED")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        m = os.fstat(stream.fileno())
        if not stat.S_ISREG(m.st_mode) or m.st_uid != owner or m.st_mode & 0o022 or m.st_size > 65536:
            raise PermissionError("PROTECTED_FILE_REQUIRED")
        return stream.read()


def parity_on(uid, config=CONFIG, owner=0):
    """True when a role registered to uid has signed status on (point 14), as admin.py wrote it: Base's links.json
    names a forwarded parity route, Field's parity policy is present and enabled. Only then is «peer-lc3» accepted."""
    if type(uid) is not int:
        return False
    for role in ROLES:
        try:
            selection = json.loads(_protected_bytes(config / role / "installation.json", owner))["selection"]
            if selection.get("role") != role or selection.get("uid") != uid:
                continue
            if role == "base":
                links = json.loads(_protected_bytes(config / role / "links.json", owner))
                route = links.get("parity_route")
                if isinstance(route, str) and route and route in links.get("forward_routes", []):
                    return True
            else:
                policy = json.loads(_protected_bytes(config / role / "field-base-parity-v1.json", owner))
                if policy.get("role") == "field" and policy.get("field_base_parity_enabled") is True:
                    return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return False


def parse(raw):
    """One request line -> (epoch, source), or a refusal word."""
    if len(raw) > MAX_REQUEST or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        return "INVALID_REQUEST"
    try:
        data = json.loads(raw)
    except ValueError:
        return "INVALID_REQUEST"
    if not isinstance(data, dict) or set(data) != {"epoch", "source"}:
        return "INVALID_REQUEST"
    if data["source"] not in ALLOWED:
        return "SOURCE_NOT_ALLOWED"
    if type(data["epoch"]) is not int:
        return "INVALID_TIME"
    return data["epoch"], data["source"]


def clock_folder(folder, owner=0):
    """The record's folder, created by systemd (StateDirectory): must be a root-owned directory not writable by others."""
    m = folder.lstat()
    if not stat.S_ISDIR(m.st_mode) or m.st_uid != owner or m.st_mode & 0o022:
        raise RuntimeError("CLOCK_FOLDER_REVIEW_REQUIRED")


def answer(raw, uid, *, uids=registered_uids, set_clock=None, folder=STATE / "clock", parity=parity_on):
    """The answer dict for one request from peer uid."""
    if uid not in uids():
        return {"state": "NOT_REGISTERED"}
    parsed = parse(raw)
    if isinstance(parsed, str):
        return {"state": parsed}
    epoch, source = parsed
    if source == "peer-lc3" and not parity(uid):
        return {"state": "PARITY_OFF"}
    if set_clock is None:
        sys.path.insert(0, str(CODE))
        from clock_admin import set_clock
    return set_clock(epoch, source, folder, directory=clock_folder)


def peer_uid(conn):
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", creds)[1]


def read_line(conn):
    data = b""
    while len(data) <= MAX_REQUEST and not data.endswith(b"\n"):
        part = conn.recv(MAX_REQUEST + 1 - len(data))
        if not part:
            break
        data += part
    return data


def serve(listener, *, handle=answer, log=print):
    while True:
        conn, _ = listener.accept()
        with conn:
            conn.settimeout(TIMEOUT_SECONDS)
            try:
                uid = peer_uid(conn)
                result = handle(read_line(conn), uid)
            except Exception as error:   # one bad request never stops the service
                uid, result = None, {"state": "FAILED", "reason": type(error).__name__}
            log(json.dumps({"clock_service": dict(uid=uid, **result)}, sort_keys=True), flush=True)
            try:
                conn.sendall((json.dumps(result, sort_keys=True) + "\n").encode())
            except OSError:
                pass


def listener_from_systemd(environ=os.environ):
    if environ.get("LISTEN_PID") != str(os.getpid()) or environ.get("LISTEN_FDS") != "1":
        raise SystemExit("SOCKET_ACTIVATION_REQUIRED")
    return socket.socket(fileno=3)


def main():
    if os.geteuid() != 0:
        raise SystemExit("ROOT_REQUIRED")
    serve(listener_from_systemd())


if __name__ == "__main__":
    main()
