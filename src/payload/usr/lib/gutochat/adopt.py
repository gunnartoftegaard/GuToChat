"""GuToChat 2.5.0: take over the data of an older GuToChat (LoRa Chat 2.x, ~/lorachat-v2) that ran from a home folder.

  sudo admin.py legacy <base|field> status|off|on <home>
      status: which services of the older installation exist and run, and whether it opens at login.
      off:    stops and disables them and moves its login start and its menu entry aside (receipt kept); nothing
              is deleted.
      on:     puts back what every «off» since the last «on» changed (from their receipts).
  sudo admin.py adopt <base|field> <home> [--dry-run]
      copies the message database (messages, positions, nodes), contacts, window state, the APRS database (Base) or
      the APRS copy (Field) and the offline maps from <home> into the role's data folder, as the registered user.

Rules:
- Only for a role installed with admin.py setup and stopped with admin.py deactivate, and only while nothing of the
  older installation runs. The home folder must belong to the registered user.
- The copy is made by the registered user (runuser; never root), so it can read only what that user can read.
- SQLite databases are copied from a private copy with SQLite's backup function and checked with integrity_check
  (never a raw copy of a database that is in use). JSON files must parse. Map files must be MBTiles.
- Nothing in the older folders is changed or deleted. Files the role already had are moved to pre-adopt-<time>/ in
  the data folder, not deleted. A receipt adopt-<time>.json lists every source and copy with sha256.
- Keys, call sign, radios and services are not taken over here: the answer lists the admin.py commands for them
  (pair … import with the existing key files, station, register-radio, …) so the operator runs them knowingly."""
import hashlib, json, os, pathlib, re, shlex, shutil, sqlite3, stat, subprocess, sys, time

CODE = pathlib.Path("/usr/lib/gutochat")
DATA_ROOT = pathlib.Path("/var/lib/gutochat/data")
ROLES = ("base", "field")
SQLITE_MAGIC = b"SQLite format 3\x00"
OLD_CONFIG = ".config/lorachat-v2/config.json"
OLD_KEYS = ".config/lorachat-v2/credentials"
OLD_KEY_FILES = ("lc3-auth-v1.key", "lc3-status-auth-v1.key")
OLD_KEY_IDS = ("fbpa1-k1", "fbpa1s-k1")       # the key ids the older installation uses (LC3SIGN250MAP)
OLD_AUTOSTART = ".config/autostart/lorachat-v2.desktop"
OLD_MENU = ".local/share/applications/lorachat-v2.desktop"     # FIX251: the old menu entry («GuToChat 2.5 beta5»)
OLD_DESKTOP_FILES = (("autostart", OLD_AUTOSTART), ("menu", OLD_MENU))
RESTORED = "restored.json"                                    # FIX251: written by «on» in each receipt it put back
# Services of the older installation (Base and Field, 2.3–2.5 beta, P07); only those that exist are touched.
LEGACY_UNITS = (
    "lorad-v2.service", "lorad.service", "meshbridge-v2.service", "meshbridge.service", "meshbridge433-v2.service",
    "meshbridge433.service", "meshbridge433f-v2.service", "aprsis-v2.service", "aprs-igate-outbox-v2.timer",
    "aprs-igate-outbox-v2.service", "aprs-igate-uplink-persistent-v1.service", "aprs-igate-uplink-v1.service",
    "aprs-a2-rx-v2.timer", "aprs-a2-rx-v2.service", "aprs-a2-ingest-owner-v2.service",
    "gutochat-aprs-a2-v4l-release.service", "gutochat-map-pub-host-control-v1.service",
    "gutochat-map-pub-proxy-v7.service", "p07-witness-sync.service", "p07-checkpoint-renew.service",
    "gutochat-field-clock-probe.service")
LEGACY_PROCESS_MARKERS = (b"/lorachat-v2/", b"p07_anchored_entry.py")
GUI_MARKERS = (b"/usr/lib/gutochat/gui_entry.py",)   # the package's own window keeps the databases open
STAMP_RE = re.compile(r"\d{8}T\d{6}Z")
COPY_TIMEOUT = 3600
SPACE_MARGIN = 64 * 1024 * 1024


class AdoptError(RuntimeError):
    pass


def stamp(clock=time.time):
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(clock()))


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ------------------------------------------------------------------ root side (admin.py)

def home_folder(raw, uid):
    """The older installation's home folder: absolute, a real folder (no link), owned by the registered user."""
    if not isinstance(raw, str) or not raw.startswith("/") or "\x00" in raw or ".." in pathlib.PurePosixPath(raw).parts:
        raise AdoptError("HOME_MUST_BE_ABSOLUTE")
    path = pathlib.Path(os.path.normpath(raw))
    try:
        meta = path.lstat()
    except OSError:
        raise AdoptError("HOME_MISSING") from None
    if stat.S_ISLNK(meta.st_mode) or not stat.S_ISDIR(meta.st_mode):
        raise AdoptError("HOME_MISSING")
    if meta.st_uid != uid:
        raise AdoptError("HOME_NOT_OWNED_BY_REGISTERED_USER")
    return path


def legacy_units(systemctl):
    """{unit: {'active': bool, 'enabled': state}} for the older installation's units that exist on this machine."""
    found = {}
    for name in LEGACY_UNITS:
        fragment = systemctl("show", "--property=FragmentPath", "--value", name, check=False).stdout.strip()
        if not fragment:
            continue
        active = systemctl("is-active", name, check=False).stdout.strip()
        enabled = systemctl("is-enabled", name, check=False).stdout.strip()
        found[name] = {"active": active in ("active", "activating", "reloading"), "enabled": enabled}
    return found


def legacy_processes(proc=pathlib.Path("/proc"), markers=LEGACY_PROCESS_MARKERS):
    """Process ids whose command line runs the older installation (its GUI or its services)."""
    found = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            line = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if any(marker in line for marker in markers):
            found.append(int(entry.name))
    return sorted(found)


def legacy_running(systemctl):
    """FIX251: the older installation's services that run now (one systemctl call; unknown units count as stopped).
    setup and resume refuse to start the role while any runs: the older meshbridge-v2 owns /run/gutochat."""
    states = systemctl("is-active", *LEGACY_UNITS, check=False).stdout.split()
    if len(states) != len(LEGACY_UNITS):
        raise AdoptError("LEGACY_STATE_UNKNOWN")
    return sorted(name for name, state in zip(LEGACY_UNITS, states) if state in ("active", "activating", "reloading"))


def role_stopped(role, layout, protected):
    """The role is registered and stopped (admin.py deactivate removes its unit files)."""
    path = layout.CONFIG / role / "installation.json"
    if not path.exists():
        raise AdoptError("REGISTRATION_MISSING")
    manifest = json.loads(protected(path).read_bytes())
    if any((layout.UNIT_DIR / name).exists() or (layout.UNIT_DIR / name).is_symlink() for name in manifest.get("units", {})):
        raise AdoptError("ROLE_ACTIVE_DEACTIVATE_FIRST")


def legacy_status(role, home, layout, *, s, systemctl, proc=pathlib.Path("/proc")):
    path = home_folder(home, s["uid"])
    units = legacy_units(systemctl)
    answer = {"role": role, "state": "LEGACY_STATUS", "home": str(path), "units": units,
              "running": sorted(name for name, u in units.items() if u["active"]),
              "processes": legacy_processes(proc)}
    for kind, rel in OLD_DESKTOP_FILES:
        answer[kind] = (path / rel).is_file() and not (path / rel).is_symlink()
    return answer


def _receipts(layout, role):
    folder = layout.STATE / "broker" / role / "backups"
    return sorted(p for p in folder.glob("legacy-*") if p.is_dir() and STAMP_RE.fullmatch(p.name[len("legacy-"):]))


def legacy_switch(role, state, home, layout, *, s, systemctl, protected, write_new, now=time.time):
    """off: stop and disable the older services and move its login start aside; on: undo the latest off."""
    path = home_folder(home, s["uid"])
    if state == "off":
        units = {n: u for n, u in legacy_units(systemctl).items() if u["active"] or u["enabled"] == "enabled"}
        when = stamp(now)
        moves = {}                               # kind -> (old file, aside name); login start and menu entry
        for kind, rel in OLD_DESKTOP_FILES:
            old = path / rel
            if old.is_file() and not old.is_symlink():
                aside = old.with_name(old.name + ".PRE_ADOPT250_" + when)
                if aside.exists() or aside.is_symlink():
                    raise AdoptError(kind.upper() + "_ASIDE_EXISTS")
                moves[kind] = (old, aside)
        if not units and not moves:
            return {"role": role, "state": "LEGACY_NOTHING_TO_STOP"}
        receipt_dir = layout.STATE / "broker" / role / "backups" / ("legacy-" + when)
        os.mkdir(receipt_dir, 0o700)
        receipt = {"schema_version": 1, "home": str(path), "units": units}
        for kind, _ in OLD_DESKTOP_FILES:
            receipt[kind] = {"from": str(moves[kind][0]), "to": str(moves[kind][1])} if kind in moves else None
        write_new(receipt_dir / "receipt.json", (json.dumps(receipt, indent=2) + "\n").encode())
        for name, unit in units.items():
            if unit["active"]:
                systemctl("stop", name)
            if unit["enabled"] == "enabled":
                systemctl("disable", name)
        for old, aside in moves.values():
            os.rename(old, aside)                # same folder, same owner; nothing is read or deleted
        answer = {"role": role, "state": "LEGACY_OFF", "stopped": sorted(n for n, u in units.items() if u["active"]),
                  "disabled": sorted(n for n, u in units.items() if u["enabled"] == "enabled")}
        for kind, _ in OLD_DESKTOP_FILES:
            answer[kind + "_moved_to"] = str(moves[kind][1]) if kind in moves else None
        answer["receipt"] = str(receipt_dir / "receipt.json")
        return answer
    if state != "on":
        raise AdoptError("LEGACY_STATE_INVALID")
    receipts = _receipts(layout, role)
    if not receipts:
        raise AdoptError("LEGACY_RECEIPT_MISSING")
    # FIX251: every «off» since the last «on» (a later «off» may only have moved the menu entry aside), newest first.
    # A receipt from before FIX251 has no «menu» and no restored.json.
    pending = [d for d in reversed(receipts) if not (d / RESTORED).exists() and not (d / RESTORED).is_symlink()]
    if not pending:
        return {"role": role, "state": "LEGACY_ALREADY_ON", "receipt": str(receipts[-1] / "receipt.json")}
    loaded = []
    for folder in pending:
        receipt = json.loads(protected(folder / "receipt.json").read_bytes())
        if receipt.get("home") != str(path):
            raise AdoptError("LEGACY_RECEIPT_OTHER_HOME")
        files = []
        for kind, rel in OLD_DESKTOP_FILES:
            if receipt.get(kind):
                src, dst = pathlib.Path(receipt[kind]["to"]), pathlib.Path(receipt[kind]["from"])
                if dst != path / rel or src.parent != dst.parent or not src.name.startswith(dst.name + ".PRE_ADOPT250_"):
                    raise AdoptError("LEGACY_RECEIPT_INVALID")
                files.append((kind, src, dst))
        loaded.append((folder, receipt, files))       # every receipt is checked before anything is changed
    started, enabled = set(), set()
    for _, receipt, _ in loaded:
        for name, unit in receipt["units"].items():
            if name in LEGACY_UNITS:
                if unit["enabled"] == "enabled":
                    enabled.add(name)
                if unit["active"]:
                    started.add(name)
    for name in sorted(enabled):
        systemctl("enable", name)
    for name in sorted(started):
        systemctl("start", name)
    answer = {"role": role, "state": "LEGACY_ON", "started": sorted(started), "enabled": sorted(enabled)}
    for kind, _ in OLD_DESKTOP_FILES:
        answer[kind + "_back"] = None
    for folder, _, files in loaded:
        for kind, src, dst in files:
            if src.is_file() and not src.is_symlink() and not dst.exists() and not dst.is_symlink():
                os.rename(src, dst)
                answer[kind + "_back"] = str(dst)
        write_new(folder / RESTORED, (json.dumps({"restored_at": stamp(now)}) + "\n").encode())
    answer["receipts"] = [str(folder / "receipt.json") for folder, _, _ in loaded]
    return answer


def next_steps(role, answer, layout):
    """The admin.py commands that finish the move; nothing here is run."""
    admin = "sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py"
    steps = []
    if answer.get("keys") == "PRESENT":
        steps.append(f"{admin} pair {role} import {shlex.quote(answer['keys_folder'])} {OLD_KEY_IDS[0]} {OLD_KEY_IDS[1]}")
    station = answer.get("station")
    if isinstance(station, dict):
        try:
            values = layout.station(role, station)
        except ValueError:
            values = None
        if values:
            q = lambda v: shlex.quote(str(v))
            parts = ["--callsign " + q(values["callsign"])]
            if role == "field":
                parts.append("--login " + q(values["login"]))
            else:
                parts += ["--igate-ssid " + q(values["igate_ssid"]), "--server " + q(values["server"]),
                          "--port " + q(values["port"])]
                if values["latitude"] is not None:
                    parts += ["--latitude " + q(values["latitude"]), "--longitude " + q(values["longitude"]),
                              "--radius-km " + q(values["radius_km"])]
            steps.append(f"{admin} station {role} " + " ".join(parts))
    steps.append(f"{admin} resume {role}")
    return steps


def run(role, home, layout, *, s, dry_run, systemctl, protected, run=subprocess.run, proc=pathlib.Path("/proc")):
    """admin.py's side (root): check, then let the registered user copy, then list the next commands."""
    if role not in ROLES or s.get("role") != role:
        raise AdoptError("ADOPT_ROLE_INVALID")
    role_stopped(role, layout, protected)
    path = home_folder(home, s["uid"])
    running = sorted(n for n, u in legacy_units(systemctl).items() if u["active"])
    pids = legacy_processes(proc)
    if running or pids:
        raise AdoptError("LEGACY_RUNNING_STOP_FIRST")
    if legacy_processes(proc, GUI_MARKERS):
        raise AdoptError("GUI_RUNNING_CLOSE_FIRST")
    data = layout.STATE / "data" / role
    argv = ["/usr/sbin/runuser", "-u", s["username"], "--", "/usr/bin/python3", "-I", "-B", str(layout.CODE / "adopt.py"),
            "copy", role, str(path), str(data)] + (["--dry-run"] if dry_run else [])
    try:
        done = run(argv, capture_output=True, text=True, timeout=COPY_TIMEOUT, cwd="/", input="",
                   env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"})
    except subprocess.TimeoutExpired:
        raise AdoptError("ADOPT_TIMEOUT") from None
    lines = (done.stdout or "").strip().splitlines()
    try:
        answer = json.loads(lines[-1]) if lines else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("adopt"), dict):
        raise AdoptError("ADOPT_NO_ANSWER")
    answer = answer["adopt"]
    if "error" in answer:
        raise AdoptError(str(answer["error"]))
    return dict(answer, role=role, state="ADOPT_CHECKED" if dry_run else "ADOPTED", next=next_steps(role, answer, layout))


# ------------------------------------------------------------------ user side (runuser)

def _in_home(raw, home):
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text == "~" or text.startswith("~/"):
        text = str(home) + text[1:]
    path = pathlib.Path(text)
    if not path.is_absolute() or ".." in path.parts:
        raise AdoptError("OLD_PATH_INVALID")
    return path


def sources(role, home, cfg):
    """{name: (kind, source path or None, target name)} from the older configuration, with its own defaults."""
    if not isinstance(cfg, dict):
        raise AdoptError("OLD_CONFIG_INVALID")
    database = _in_home(cfg.get("database"), home)
    if database is None:
        raise AdoptError("OLD_DATABASE_NOT_CONFIGURED")
    contacts = _in_home(cfg.get("contacts_file"), home) or home / ".config/lorachat-v2/contacts.json"
    ui = _in_home(cfg.get("ui_state_file"), home) or contacts.with_name("ui-state.json")
    maps = _in_home(cfg.get("offline_map_directory"), home) or home / ".local/share/gutochat/maps"
    found = {"database": ("sqlite", database, "core.sqlite"), "contacts": ("json", contacts, "contacts.json"),
             "ui_state": ("json", ui, "ui.json"), "maps": ("maps", maps, "maps")}
    aprs = _in_home(cfg.get("map_aprs_database"), home)
    if aprs is not None and aprs != database:     # absent or the same file: APRS lives in the message database
        found["aprs"] = ("sqlite", aprs, "aprs.sqlite")
    if role == "field":
        replica = _in_home(cfg.get("field_aprs_replica_database"), home) or home / ".local/share/lorachat-v2/aprs-replica.sqlite3"
        found["aprs_replica"] = ("sqlite", replica, "aprs-replica.sqlite3")
    targets = [t for _, _, t in found.values()]
    if len(targets) != len(set(targets)) or len({str(p) for _, p, _ in found.values()}) != len(found):
        raise AdoptError("OLD_PATHS_OVERLAP")
    return found


def station_values(role, cfg):
    """The station as the older configuration has it (same keys as 2.5.0); checked again by admin.py's layout."""
    if role == "field":
        call = cfg.get("station_callsign")
        if not isinstance(call, str) or not call.strip():
            return None
        values = {"callsign": call}
        if isinstance(cfg.get("field_aprs_is_login"), str):
            values["login"] = cfg["field_aprs_is_login"]
        return values
    block = cfg.get("station") if isinstance(cfg.get("station"), dict) else {}
    call = block.get("callsign") or cfg.get("station_callsign")
    if not isinstance(call, str) or not call.strip():
        return None
    values = {"callsign": call}
    aprs = block.get("aprs_is") if isinstance(block.get("aprs_is"), dict) else {}
    for key, name in (("igate_ssid", "igate_ssid"), ("server", "server"), ("port", "port")):
        if key in aprs:
            values[name] = aprs[key]
    for name, key in zip(("latitude", "longitude", "radius_km"),
                         ("map_aprs_live_latitude", "map_aprs_live_longitude", "map_aprs_live_radius_km")):
        if key in cfg:
            values[name] = cfg[key]
    return values


def _regular(path):
    try:
        meta = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(meta.st_mode) or not stat.S_ISREG(meta.st_mode):
        raise AdoptError("OLD_FILE_NOT_REGULAR")
    return meta


def _copy_bytes(src, dst):
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as a, open(dst, "xb") as b:
        shutil.copyfileobj(a, b, 1 << 20)
        b.flush()
        os.fsync(b.fileno())


def copy_sqlite(src, dst, work):
    """A checked copy: the file and its -wal/-shm into a private folder, then SQLite's backup into dst."""
    if _regular(src) is None:
        return None
    with open(src, "rb") as stream:
        if stream.read(16) != SQLITE_MAGIC:
            raise AdoptError("OLD_DATABASE_NOT_SQLITE")
    os.mkdir(work, 0o700)
    private = work / "source.sqlite"
    _copy_bytes(src, private)
    for suffix in ("-wal", "-shm"):
        side = pathlib.Path(str(src) + suffix)
        if _regular(side) is not None:
            _copy_bytes(side, pathlib.Path(str(private) + suffix))
    source = sqlite3.connect(str(private))
    try:
        if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise AdoptError("OLD_DATABASE_DAMAGED")
        target = sqlite3.connect(str(dst))
        try:
            source.backup(target)
            ok = target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            tables = [r[0] for r in target.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            counts = {t: target.execute('SELECT COUNT(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tables}
        finally:
            target.close()
    finally:
        source.close()
    shutil.rmtree(work)
    if not ok:
        raise AdoptError("COPY_DAMAGED")
    return {"source": str(src), "bytes": src.stat().st_size, "sha256": sha256_file(src), "copy_sha256": sha256_file(dst),
            "tables": counts}


def copy_json(src, dst):
    if _regular(src) is None:
        return None
    raw = src.read_bytes()
    try:
        json.loads(raw)
    except ValueError:
        raise AdoptError("OLD_JSON_INVALID") from None
    with open(dst, "xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return {"source": str(src), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def copy_maps(src, dst):
    """Every *.mbtiles file (MBTiles = SQLite) of the older map folder; other files stay."""
    os.mkdir(dst, 0o700)
    if not src.is_dir() or src.is_symlink():
        return []
    copied = []
    for path in sorted(src.iterdir()):
        if not path.name.endswith(".mbtiles") or _regular(path) is None:
            continue
        with open(path, "rb") as stream:
            if stream.read(16) != SQLITE_MAGIC:
                continue
        _copy_bytes(path, dst / path.name)
        digest = sha256_file(path)
        if sha256_file(dst / path.name) != digest:
            raise AdoptError("MAP_COPY_MISMATCH")
        copied.append({"source": str(path), "bytes": path.stat().st_size, "sha256": digest})
    return copied


def check_data_folder(data):
    meta = data.lstat()
    if stat.S_ISLNK(meta.st_mode) or not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid() or meta.st_mode & 0o077:
        raise AdoptError("DATA_FOLDER_INVALID")


def _side_files(name):
    return [name] + ([name + "-wal", name + "-shm"] if name.endswith((".sqlite", ".sqlite3")) else [])


def need_space(found, data):
    """Room for a private copy and the checked copy of every database, and one copy of each map."""
    need = SPACE_MARGIN
    for kind, src, _ in found.values():
        if kind == "sqlite":
            for side in ("", "-wal", "-shm"):
                path = pathlib.Path(str(src) + side)
                if path.is_file() and not path.is_symlink():
                    need += 2 * path.stat().st_size
        elif kind == "maps" and src.is_dir() and not src.is_symlink():
            need += sum(p.stat().st_size for p in src.iterdir() if p.name.endswith(".mbtiles") and p.is_file() and not p.is_symlink())
        elif src.is_file() and not src.is_symlink():
            need += src.stat().st_size
    free = os.statvfs(data)
    if free.f_bavail * free.f_frsize < need:
        raise AdoptError("NOT_ENOUGH_SPACE")
    return need


def _status_files(data, name):
    """Files that describe a database (integrity and APRS status, its locks): they belong to the old copy."""
    if not name.endswith((".sqlite", ".sqlite3")):
        return []
    return sorted(p.name for p in data.iterdir() if p.name.startswith(name + ".") and not p.name.endswith(("-wal", "-shm")))


def commit(staging, data, when, names):
    """Move what the role had to pre-adopt-<when>/, then the copies into place; on error, put everything back."""
    aside = data / ("pre-adopt-" + when)
    os.mkdir(aside, 0o700)
    moved, placed = [], []
    try:
        for name in names:
            if name == "maps":
                old = data / "maps"
                if old.exists():
                    (aside / "maps").mkdir(mode=0o700)
                    for item in sorted(old.iterdir()):
                        if (staging / "maps" / item.name).exists():
                            os.rename(item, aside / "maps" / item.name)
                            moved.append((item, aside / "maps" / item.name))
                else:
                    old.mkdir(mode=0o700)
                for item in sorted((staging / "maps").iterdir()):
                    os.rename(item, old / item.name)
                    placed.append(old / item.name)
                continue
            for side in _side_files(name) + _status_files(data, name):
                if (data / side).exists() or (data / side).is_symlink():
                    os.rename(data / side, aside / side)
                    moved.append((data / side, aside / side))
            os.rename(staging / name, data / name)
            placed.append(data / name)
    except BaseException:
        for path in reversed(placed):
            try:
                path.unlink()
            except OSError:
                pass
        for original, now in reversed(moved):
            try:
                os.rename(now, original)
            except OSError:
                pass
        raise
    return aside, moved


def copy(role, home, data, dry_run, clock=time.time, data_root=DATA_ROOT):
    """The registered user's side: read the older installation, copy into the role's data folder."""
    if os.geteuid() == 0:
        raise AdoptError("ADOPT_NOT_AS_ROOT")
    if role not in ROLES:
        raise AdoptError("ADOPT_ROLE_INVALID")
    os.umask(0o077)                                  # every copy is private to the registered user
    home, data = pathlib.Path(home), pathlib.Path(data)
    if data != pathlib.Path(data_root) / role:
        raise AdoptError("DATA_FOLDER_INVALID")
    check_data_folder(data)
    cfg_path = home / OLD_CONFIG
    if _regular(cfg_path) is None:
        raise AdoptError("OLD_CONFIG_MISSING")
    try:
        cfg = json.loads(cfg_path.read_bytes())
    except ValueError:
        raise AdoptError("OLD_CONFIG_INVALID") from None
    found = sources(role, home, cfg)
    keys = home / OLD_KEYS
    key_state = "PRESENT" if all(_regular(keys / n) is not None for n in OLD_KEY_FILES) else "MISSING"
    need_space(found, data)
    when = stamp(clock)
    staging = data / (".adopt-" + when)
    os.mkdir(staging, 0o700)
    report, names = {}, []
    try:
        for name, (kind, src, target) in found.items():
            if kind == "sqlite":
                result = copy_sqlite(src, staging / target, staging / ("work-" + target))
            elif kind == "json":
                result = copy_json(src, staging / target)
            else:
                result = copy_maps(src, staging / target)
            if result is None or result == []:
                report[name] = {"source": str(src), "state": "NOT_FOUND"} if result is None else []
                if name == "database":
                    raise AdoptError("OLD_DATABASE_MISSING")
                if result == []:
                    shutil.rmtree(staging / target)
                continue
            report[name] = result
            names.append(target)
        answer = {"home": str(home), "data": str(data), "copied": report, "keys": key_state,
                  "keys_folder": str(keys) if key_state == "PRESENT" else None,
                  "station": station_values(role, cfg), "old_folders_changed": False}
        if dry_run:
            return dict(answer, dry_run=True)
        aside, moved = commit(staging, data, when, names)
        if not moved:                               # nothing of the role's own was replaced
            aside.rmdir()
            aside = None
        receipt = dict(answer, created_at=when, moved_aside=[str(b) for _, b in moved], aside=aside and str(aside))
        with open(data / ("adopt-" + when + ".json"), "x") as stream:
            stream.write(json.dumps(receipt, indent=2) + "\n")
        return dict(answer, aside=aside and str(aside), moved_aside=len(moved), receipt=str(data / ("adopt-" + when + ".json")))
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv):
    os.umask(0o077)
    try:
        if len(argv) in (5, 6) and argv[1] == "copy" and (len(argv) == 5 or argv[5] == "--dry-run"):
            print(json.dumps({"adopt": copy(argv[2], argv[3], argv[4], len(argv) == 6)}))
            return 0
    except (AdoptError, OSError, sqlite3.Error) as error:
        reason = str(error) if isinstance(error, AdoptError) else "ADOPT_" + type(error).__name__.upper()
        print(json.dumps({"adopt": {"error": reason}}))
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
