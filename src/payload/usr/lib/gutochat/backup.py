"""GuToChat 2.5.0 (point 11): backup of one role, in Terminal.

  sudo admin.py backup <base|field> <folder> [--full]
      settings: the product's privacy-minimized backup (preferences, emergency templates, map list, database layout).
      --full:   also a full archive: the role's configuration files and a consistent snapshot of every database, plus
                its other data files. Never keys, passcodes, passwords or switch files; map files are listed, not copied.
  /usr/bin/python3 -I /usr/lib/gutochat/backup.py check <archive.zip>
      checks an archive against its .SHA256 file and its own list of contents (any user, no sudo).

The archives are made by the registered user (runuser; never root), are readable by that user only (0600), are never
written over and are written atomically. Nothing in the role's configuration or data is changed. Restoring is by hand
(see DRIFT_OG_OPPGRADERING.md / OPERATION_AND_UPGRADE.md); a restored role is older than its peer, whose duplicate
checks discard messages it already has."""
import hashlib, json, os, pathlib, re, sqlite3, stat, subprocess, sys, tempfile, time, zipfile
from datetime import datetime

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG_ROOT = pathlib.Path("/etc/gutochat")
DATA_ROOT = pathlib.Path("/var/lib/gutochat/data")
FORMAT = "gutochat.full-backup"
FORMAT_VERSION = 1
ROLES = ("base", "field")
SQLITE_MAGIC = b"SQLite format 3\x00"
# Never in a backup: secrets, and the switches that only make sense together with them.
SECRET_FILES = frozenset({"map-pub-credentials.json", "map-pub-armed.json", "aprs-is-passcode", "aprs-igate.json"})
SECRET_WORDS = re.compile(r"credential|passcode|password|secret|key", re.IGNORECASE)
SKIP_SUFFIXES = ("-wal", "-shm", "-journal", ".lock", ".sock", ".tmp")
SKIP_DIRS = frozenset({"maps"})
FORBIDDEN_TARGETS = (pathlib.Path("/etc"), pathlib.Path("/usr"), pathlib.Path("/var/lib/gutochat"), pathlib.Path("/proc"),
                     pathlib.Path("/sys"), pathlib.Path("/dev"), pathlib.Path("/run"), pathlib.Path("/boot"))
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
# Root-only (0600) registration files: no secrets, but the user cannot read them. admin.py (root) reads them and hands
# them over on stdin, for lookup after a broken SD card; they are never restored (their unit checksums fit only the
# card they came from).
ROOT_FILES = ("installation.json", "module_registration.json", "registry.json")
ROOT_FILES_MAX = 1024 * 1024


class BackupError(RuntimeError):
    pass


def secret(name):
    return name in SECRET_FILES or bool(SECRET_WORDS.search(name))


def target_folder(raw):
    """The folder the archives go to: an absolute, existing folder outside the system's own folders."""
    if not isinstance(raw, str) or not raw.startswith("/") or "\x00" in raw:
        raise BackupError("BACKUP_FOLDER_MUST_BE_ABSOLUTE")
    def system(path):
        return path == pathlib.Path("/") or any(path == p or p in path.parents for p in FORBIDDEN_TARGETS)
    if system(pathlib.Path(os.path.normpath(raw))):
        raise BackupError("BACKUP_FOLDER_NOT_ALLOWED")
    try:
        resolved = pathlib.Path(raw).resolve(strict=True)
    except (OSError, RuntimeError):
        raise BackupError("BACKUP_FOLDER_MISSING") from None
    if system(resolved):                       # also through a link
        raise BackupError("BACKUP_FOLDER_NOT_ALLOWED")
    if not resolved.is_dir():
        raise BackupError("BACKUP_FOLDER_MISSING")
    return resolved


def stamp(clock=time.time):
    moment = datetime.fromtimestamp(clock()).astimezone()
    return moment.strftime("%Y%m%d-%H%M%S"), moment.isoformat(timespec="seconds")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(path):
    """A consistent copy of a SQLite database, read only (the WAL is included; writers are never blocked for long)."""
    with tempfile.TemporaryDirectory() as tmp:
        target = pathlib.Path(tmp) / "copy.sqlite"
        source = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            copy = sqlite3.connect(str(target))
            try:
                source.backup(copy, pages=256, sleep=0.05)
            finally:
                copy.close()
        finally:
            source.close()
        return target.read_bytes()


def _regular(path):
    try:
        meta = path.lstat()
    except OSError:
        return False
    return stat.S_ISREG(meta.st_mode)


def root_files(folder, protected):
    """admin.py's side (root): the registration files of a role, read through admin.py's protected()."""
    out = {}
    for name in ROOT_FILES:
        path = folder / name
        if path.exists() or path.is_symlink():
            out[name] = protected(path).read_bytes().decode("utf-8")
    return out


def given_root_files(raw):
    """The registration files admin.py handed over: only the known names, JSON text, at most ROOT_FILES_MAX in all."""
    if not raw.strip():
        return {}
    if len(raw) > ROOT_FILES_MAX:
        raise BackupError("BACKUP_ROOT_FILES_INVALID")
    try:
        given = json.loads(raw)["root_files"]
        if not isinstance(given, dict) or not set(given) <= set(ROOT_FILES):
            raise ValueError
        for text in given.values():
            if not isinstance(text, str):
                raise ValueError
            json.loads(text)
    except (ValueError, KeyError, TypeError):
        raise BackupError("BACKUP_ROOT_FILES_INVALID") from None
    return {name: text.encode("utf-8") for name, text in given.items()}


def collect(role, config_root=CONFIG_ROOT, data_root=DATA_ROOT, given=None):
    """{archive name: bytes} for the full archive, what was left out (names only), and what admin.py handed over."""
    given = given or {}
    files, left = {}, {"secrets": [], "unreadable": [], "skipped": []}
    handed = []
    config = config_root / role
    for path in sorted(config.iterdir()):
        name = path.name
        if path.is_symlink() or not _regular(path):
            left["skipped"].append("config/" + name)
        elif secret(name):
            left["secrets"].append("config/" + name)
        else:
            try:
                files["config/" + name] = path.read_bytes()
            except OSError:
                if name in given:
                    files["config/" + name] = given[name]
                    handed.append("config/" + name)
                else:
                    left["unreadable"].append("config/" + name)
    data = data_root / role
    databases = []
    for folder, dirs, names in os.walk(data, followlinks=False):
        folder = pathlib.Path(folder)
        rel_folder = folder.relative_to(data)
        for d in sorted(dirs):
            if d in SKIP_DIRS or (folder / d).is_symlink():
                left["skipped"].append(str("data" / rel_folder / d) + "/")
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (folder / d).is_symlink())
        for name in sorted(names):
            path, member = folder / name, str("data" / rel_folder / name)
            if not _regular(path) or name.endswith(SKIP_SUFFIXES):
                left["skipped"].append(member)
                continue
            if secret(name):
                left["secrets"].append(member)
                continue
            try:
                with open(path, "rb") as handle:
                    head = handle.read(16)
                if head == SQLITE_MAGIC:
                    files[member] = snapshot(path)
                    databases.append(member)
                else:
                    files[member] = path.read_bytes()
            except (OSError, sqlite3.Error):
                left["unreadable"].append(member)
    return files, databases, left, handed


def _member(name, data):
    info = zipfile.ZipInfo(name, ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    return info, data


def archive_bytes(payloads):
    with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as buffer:
        with zipfile.ZipFile(buffer, "w") as archive:
            for name in sorted(payloads):
                archive.writestr(*_member(name, payloads[name]))
        buffer.seek(0)
        return buffer.read()


def write_new(path, data):
    """Write a new file atomically, 0600, never over an existing one."""
    if path.exists() or path.is_symlink():
        raise BackupError("BACKUP_FILE_EXISTS")
    fd, tmp = tempfile.mkstemp(prefix=".gutochat-backup-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(tmp, path)                 # fails if the name appeared meanwhile; never replaces
    finally:
        os.unlink(tmp)


def full_backup(role, folder, when, config_root=CONFIG_ROOT, data_root=DATA_ROOT, given=None):
    files, databases, left, handed = collect(role, config_root, data_root, given)
    manifest = {"format": FORMAT, "format_version": FORMAT_VERSION, "role": role, "created_at": when[1],
                "secrets_included": False, "restore": "manual", "lookup_only": handed,
                "databases": databases, "not_included": left,
                "files": {name: {"bytes": len(data), "sha256": sha256(data)} for name, data in sorted(files.items())}}
    payloads = dict(files, **{"manifest.json": (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()})
    raw = archive_bytes(payloads)
    path = folder / f"gutochat-{role}-full-{when[0]}.zip"
    write_new(path, raw)
    write_new(path.with_name(path.name + ".SHA256"), f"{sha256(raw)}  {path.name}\n".encode())
    return {"full": str(path), "full_sha256": sha256(raw), "databases": len(databases), "files": len(files),
            "lookup_only": len(handed),
            "not_included": {k: len(v) for k, v in left.items()}}


def package_version(run=subprocess.run):
    """The installed package's version (the role's config.json has none), or None."""
    try:
        done = run(["/usr/bin/dpkg-query", "-W", "-f", "${Version}", "gutochat"], capture_output=True, text=True,
                   timeout=30, env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    version = (done.stdout or "").strip()
    return version if done.returncode == 0 and re.fullmatch(r"[0-9][0-9A-Za-z.+~:-]{0,63}", version) else None


def settings_backup(role, folder, when, config_root=CONFIG_ROOT, code=CODE, version=package_version):
    app = code / "app" / role.upper()
    sys.path.insert(0, str(code))
    from adapter_bootstrap import role_namespace
    sys.path.insert(1, str(app))
    loaded = sys.modules.get("app")
    if loaded is None:
        role_namespace(app)
    elif list(getattr(loaded, "__path__", [])) != [str(app)]:
        raise BackupError("BACKUP_ROLE_CODE_MIXED")
    import product_backup
    path = folder / f"gutochat-{role}-settings-{when[0]}.zip"
    if path.exists() or path.is_symlink():
        raise BackupError("BACKUP_FILE_EXISTS")
    try:
        result = product_backup.create_product_backup(config_root / role / "config.json", path, created_at=when[1],
                                                      product_version=version())
    except (product_backup.BackupError, ValueError, OSError, sqlite3.Error) as error:
        raise BackupError("BACKUP_SETTINGS_FAILED") from error
    return {"settings": str(result.archive_path), "settings_sha256": result.archive_sha256,
            "product_version": result.manifest["product_version"]}


def check(path):
    """Check an archive against its .SHA256 file and its own list of contents."""
    path = pathlib.Path(path)
    raw = path.read_bytes()
    side = path.with_name(path.name + ".SHA256")
    if not side.exists():
        raise BackupError("BACKUP_SHA256_FILE_MISSING")
    if side.read_text(encoding="ascii").split() != [sha256(raw), path.name]:
        raise BackupError("BACKUP_SHA256_MISMATCH")
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise BackupError("BACKUP_ARCHIVE_DAMAGED")
            names = set(archive.namelist())
            manifest = json.loads(archive.read("manifest.json"))
            files = manifest.get("files")
            if not isinstance(files, dict) or not files:
                raise BackupError("BACKUP_MANIFEST_INVALID")
            for name, entry in files.items():
                if name not in names:
                    raise BackupError("BACKUP_MEMBER_MISSING")
                data = archive.read(name)
                if entry != {"bytes": len(data), "sha256": sha256(data)}:
                    raise BackupError("BACKUP_MEMBER_CHANGED")
            if manifest.get("format") == FORMAT:
                extra = names - set(files) - {"manifest.json"}
                if extra or manifest.get("secrets_included") is not False:
                    raise BackupError("BACKUP_MANIFEST_INVALID")
                if any(secret(pathlib.PurePosixPath(n).name) for n in files):
                    raise BackupError("BACKUP_CONTAINS_SECRET")
                kind = "full"
            elif manifest.get("format") == "gutochat-product-backup":
                kind = "settings"
            else:
                raise BackupError("BACKUP_FORMAT_UNKNOWN")
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise BackupError("BACKUP_ARCHIVE_DAMAGED") from None
    return {"archive": str(path), "kind": kind, "role": manifest.get("role") or manifest.get("source_role"),
            "created_at": manifest.get("created_at"), "files": len(files), "state": "BACKUP_OK"}


def run_as_user(s, role, folder, full, run=subprocess.run, handed=None):
    """admin.py's side (root): make the backup as the registered user and return its answer."""
    if role not in ROLES or s.get("role") != role:
        raise RuntimeError("BACKUP_ROLE_INVALID")
    target = target_folder(folder)
    argv = ["/usr/sbin/runuser", "-u", s["username"], "--", "/usr/bin/python3", "-I", "-B", str(CODE / "backup.py"),
            "create", role, str(target)] + (["--full"] if full else [])
    try:
        done = run(argv, capture_output=True, text=True, timeout=1800, cwd="/",
                   input=json.dumps({"root_files": handed}) if full and handed else "",
                   env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"})
    except subprocess.TimeoutExpired:
        raise RuntimeError("BACKUP_TIMEOUT") from None
    lines = (done.stdout or "").strip().splitlines()
    try:
        answer = json.loads(lines[-1]) if lines else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("backup"), dict):
        raise RuntimeError("BACKUP_NO_ANSWER")
    if "error" in answer["backup"]:
        raise RuntimeError(str(answer["backup"]["error"]))
    return dict(answer["backup"], role=role, state="BACKUP_DONE", restore_performed=False)


def create(role, folder, full, clock=time.time, config_root=CONFIG_ROOT, data_root=DATA_ROOT, code=CODE,
           version=package_version, given=None):
    if role not in ROLES:
        raise BackupError("BACKUP_ROLE_INVALID")
    folder = target_folder(folder)
    when = stamp(clock)
    result = settings_backup(role, folder, when, config_root, code, version)
    if full:
        result.update(full_backup(role, folder, when, config_root, data_root, given))
    return result


def main(argv):
    os.umask(0o077)
    try:
        if len(argv) == 3 and argv[1] == "check":
            print(json.dumps({"backup": check(argv[2])}))
            return 0
        if len(argv) in (4, 5) and argv[1] == "create" and (len(argv) == 4 or argv[4] == "--full"):
            if os.geteuid() == 0:
                raise BackupError("BACKUP_NOT_AS_ROOT")
            full = len(argv) == 5
            given = given_root_files(sys.stdin.read() if full and not sys.stdin.isatty() else "")
            print(json.dumps({"backup": create(argv[2], argv[3], full, given=given)}))
            return 0
    except (BackupError, OSError) as error:
        reason = str(error) if isinstance(error, BackupError) else "BACKUP_" + type(error).__name__.upper()
        print(json.dumps({"backup": {"error": reason}}))
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
