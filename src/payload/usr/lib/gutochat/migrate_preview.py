"""GuToChat 2.5.0: move an installation made by the gutochat-preview package to the gutochat names.

Runs from the package postinst (configure) as root, after the old package's prerm has deactivated its services:
  /etc/gutochat-preview     -> /etc/gutochat
  /var/lib/gutochat-preview -> /var/lib/gutochat
The stored JSON (config.json, registry.json, installation.json, adapter and module files) is rewritten to the new
paths and service names, and installation.json gets the hashes of the new unit templates, so that
`admin.py resume <role>` registers the services under their new names. Nothing is started here.

Fail closed: any surprise (target already there, old services still registered, a symlink, unreadable JSON) stops
before anything is moved, with a REVIEW_REQUIRED reason. Each rewritten file is kept unchanged as
<state>/migration/pre250/<role>/<file>, and <state>/migration/receipt.json lists every file before and after.
`migrate_preview.py rollback` undoes the move while no new service is registered (before a downgrade)."""
import hashlib
import importlib.util
import json
import os
import pathlib
import stat
import sys
import types

sys.dont_write_bytecode = True
OLD, NEW = "gutochat-preview", "gutochat"
CODE = pathlib.Path(__file__).resolve().parent


def paths(root="/"):
    r = pathlib.Path(root)
    return types.SimpleNamespace(
        old_config=r / "etc" / OLD, old_state=r / "var/lib" / OLD,
        new_config=r / "etc" / NEW, new_state=r / "var/lib" / NEW,
        unit_dir=r / "etc/systemd/system")


def bound_layout(root="/"):
    """layout.py with its fixed paths moved under root (root='/' is the real system)."""
    spec = importlib.util.spec_from_file_location(f"layout_{abs(hash(str(root)))}", CODE / "layout.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if str(root) != "/":
        r = pathlib.Path(root)
        for name in ("CODE", "CONFIG", "STATE", "RUN", "UNIT_DIR"):
            setattr(module, name, r / getattr(module, name).relative_to("/"))
    return module


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(top):
    """Every entry under top: refuse symlinks and anything that is not a file or directory."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(top):
        for name in dirnames + filenames:
            p = pathlib.Path(dirpath) / name
            meta = p.lstat()
            if stat.S_ISLNK(meta.st_mode):
                raise RuntimeError("MIGRATION_SYMLINK_REVIEW_REQUIRED")
            if not (stat.S_ISREG(meta.st_mode) or stat.S_ISDIR(meta.st_mode)):
                raise RuntimeError("MIGRATION_SPECIAL_FILE_REVIEW_REQUIRED")
            rel = str(p.relative_to(top))
            out[rel] = dict(mode=stat.S_IMODE(meta.st_mode), uid=meta.st_uid, gid=meta.st_gid,
                            sha256=sha(p) if stat.S_ISREG(meta.st_mode) else None)
    return out


def rename_value(value):
    if isinstance(value, str):
        return value.replace(OLD, NEW)
    if isinstance(value, list):
        return [rename_value(v) for v in value]
    if isinstance(value, dict):
        return {rename_value(k): rename_value(v) for k, v in value.items()}
    return value


def write_like(path, raw, like):
    """Replace path atomically with raw, keeping like's mode and owner."""
    tmp = path.with_name(path.name + ".migrate-tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, stat.S_IMODE(like.st_mode))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        os.chown(tmp, like.st_uid, like.st_gid)
        os.chmod(tmp, stat.S_IMODE(like.st_mode))
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise


def unit_hashes(manifest, role_dir, layout, admin=None):
    """The unit hashes activate() expects for this (already renamed) registration."""
    if (role_dir / "module_registration.json").exists():
        if admin is None:
            spec = importlib.util.spec_from_file_location("gutochat_admin", CODE / "admin.py")
            admin = importlib.util.module_from_spec(spec); spec.loader.exec_module(admin)
        contents = admin.module_state(manifest, layout)[2]
    else:
        contents = layout.units(manifest["selection"])
    return {name: hashlib.sha256(raw).hexdigest() for name, raw in contents.items()}


def preflight(p):
    has_config, has_state = p.old_config.exists(), p.old_state.exists()
    if not has_config and not has_state:
        return False
    if not (has_config and has_state):
        raise RuntimeError("MIGRATION_PARTIAL_OLD_INSTALLATION_REVIEW_REQUIRED")
    for target in (p.new_config, p.new_state):
        if target.exists() or target.is_symlink():
            raise RuntimeError("MIGRATION_TARGET_EXISTS_REVIEW_REQUIRED")
    for top in (p.old_config, p.old_state):
        if top.is_symlink() or not top.is_dir():
            raise RuntimeError("MIGRATION_SYMLINK_REVIEW_REQUIRED")
    if p.old_config.stat().st_dev != p.old_config.parent.stat().st_dev or \
            p.old_state.stat().st_dev != p.old_state.parent.stat().st_dev:
        raise RuntimeError("MIGRATION_MOUNT_POINT_REVIEW_REQUIRED")
    if p.unit_dir.exists() and any(n.startswith(OLD + "-") for n in os.listdir(p.unit_dir)):
        raise RuntimeError("MIGRATION_OLD_SERVICES_REGISTERED_REVIEW_REQUIRED")
    for role_dir in sorted(x for x in p.old_config.iterdir() if x.is_dir()):
        for f in sorted(role_dir.glob("*.json")):
            try:
                json.loads(f.read_bytes())
            except ValueError:
                raise RuntimeError("MIGRATION_UNREADABLE_JSON_REVIEW_REQUIRED") from None
    return True


def migrate(root="/", admin=None, fail_after=None):
    """fail_after (tests only): raise after that step to prove the undo path."""
    p = paths(root)
    if not preflight(p):
        return {"state": "NOTHING_TO_MIGRATE"}
    before = {"config": inventory(p.old_config), "state": inventory(p.old_state)}
    os.rename(p.old_config, p.new_config)
    try:
        os.rename(p.old_state, p.new_state)
    except BaseException:
        os.rename(p.new_config, p.old_config)
        raise
    keep = p.new_state / "migration" / "pre250"
    rewritten = []
    try:
        if fail_after == "move":
            raise RuntimeError("TEST_FAILURE_AFTER_MOVE")
        layout = bound_layout(root)
        (p.new_state / "migration").mkdir(mode=0o700)
        keep.mkdir(mode=0o700)
        for role_dir in sorted(x for x in p.new_config.iterdir() if x.is_dir()):
            (keep / role_dir.name).mkdir(mode=0o700)
            for f in sorted(role_dir.glob("*.json")):
                raw = f.read_bytes()
                new = (json.dumps(rename_value(json.loads(raw)), indent=2) + "\n").encode()
                if new == raw:
                    continue
                like = f.stat()
                copy = keep / role_dir.name / f.name
                write_like(copy, raw, like); os.chmod(copy, 0o600)
                write_like(f, new, like)
                rewritten.append(f"{role_dir.name}/{f.name}")
            reg = role_dir / "installation.json"
            if reg.exists():
                manifest = json.loads(reg.read_bytes())
                manifest["units"] = unit_hashes(manifest, role_dir, layout, admin)
                if not (keep / role_dir.name / reg.name).exists():
                    write_like(keep / role_dir.name / reg.name, reg.read_bytes(), reg.stat())
                write_like(reg, layout.encoded(manifest), reg.stat())
                if f"{role_dir.name}/installation.json" not in rewritten:
                    rewritten.append(f"{role_dir.name}/installation.json")
            if fail_after == "rewrite":
                raise RuntimeError("TEST_FAILURE_AFTER_REWRITE")
        after = {"config": inventory(p.new_config), "state": inventory(p.new_state)}
        receipt = {"schema_version": 1, "from": OLD, "to": NEW, "rewritten": rewritten,
                   "before": before, "after": after}
        write_like(p.new_state / "migration" / "receipt.json",
                   (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode(),
                   (p.new_state / "migration").stat())
        os.chmod(p.new_state / "migration" / "receipt.json", 0o600)
    except BaseException:
        undo(p, rewritten)
        raise
    return {"state": "MIGRATED", "rewritten": rewritten,
            "next": "run: sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume <base|field>"}


def undo(p, rewritten):
    keep = p.new_state / "migration" / "pre250"
    for rel in reversed(rewritten):
        copy, target = keep / rel, p.new_config / rel
        if copy.exists():
            write_like(target, copy.read_bytes(), target.stat())
    if (p.new_state / "migration").exists():
        aside = p.new_state / f"migration.failed-{os.getpid()}"
        os.rename(p.new_state / "migration", aside)
    os.rename(p.new_state, p.old_state)
    os.rename(p.new_config, p.old_config)


def rollback(root="/"):
    """Undo a finished migration (for a downgrade to gutochat-preview), while no new service is registered."""
    p = paths(root)
    receipt_path = p.new_state / "migration" / "receipt.json"
    if not receipt_path.exists():
        raise RuntimeError("ROLLBACK_NO_MIGRATION_RECEIPT")
    if p.unit_dir.exists() and any(n.startswith(NEW + "-") and n.endswith(".service") for n in os.listdir(p.unit_dir)):
        raise RuntimeError("ROLLBACK_NEW_SERVICES_REGISTERED_DEACTIVATE_FIRST")
    for target in (p.old_config, p.old_state):
        if target.exists() or target.is_symlink():
            raise RuntimeError("ROLLBACK_TARGET_EXISTS_REVIEW_REQUIRED")
    receipt = json.loads(receipt_path.read_bytes())
    undo(p, receipt["rewritten"])
    return {"state": "ROLLED_BACK", "restored": receipt["rewritten"]}


def main(argv):
    # postinst runs `python3 -I`, which leaves this directory off sys.path; admin.py and
    # module_lifecycle (needed for roles with registered modules) are imported from here.
    if str(CODE) not in sys.path:
        sys.path.insert(0, str(CODE))
    if len(argv) != 2 or argv[1] not in ("migrate", "rollback"):
        raise SystemExit("usage: migrate_preview.py migrate|rollback")
    if os.geteuid() != 0:
        raise SystemExit("ROOT_REQUIRED")
    try:
        result = migrate() if argv[1] == "migrate" else rollback()
    except Exception as error:
        print(json.dumps({"state": "FAILED", "reason": str(error) if isinstance(error, RuntimeError) else
                          type(error).__name__}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
