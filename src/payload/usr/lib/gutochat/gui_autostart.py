"""GuToChat 2.5.0 (parity point 3): open the GUI at login, as the running Base and Field do.

The package ships /etc/xdg/autostart/gutochat-base.desktop and gutochat-field.desktop; the desktop starts them for
every user who logs in (on the screen and over RDP). This program decides, READ ONLY, whether the GUI should open,
and does nothing (no window, no dialog) unless all of these hold:
  - autostart is on for the role: /etc/gutochat/<role>/autostart exists, is a plain root-owned file that only root
    can write (set with admin.py autostart <role> on|off; setup turns it on);
  - the role is active and this is its registered user: the user named in User= of the role's core service unit
    (the user chosen at installation; nothing about the developer is written here);
  - no GuToChat window for the role is open already for this user (an RDP login beside the screen gives no
    "already open" dialog).
Then it waits until the core answers on its local API port (at most WAIT_SECONDS; after NOTICE_AFTER seconds a small
zenity note is shown when available) and replaces itself with the ordinary GUI entry (gui_entry.py <role>). After
WAIT_SECONDS it opens the GUI anyway, so the GUI shows its own status, as on the running Base and Field."""
import fcntl
import json
import os
import pwd
import shutil
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

CONFIG = Path("/etc/gutochat")
UNIT_DIR = Path("/etc/systemd/system")
CODE = Path("/usr/lib/gutochat")
PYTHON = "/usr/bin/python3"
ROLES = ("base", "field")
WAIT_SECONDS = 120
POLL_SECONDS = 2.0
NOTICE_AFTER = 3.0
NOTICE = {"nb": "GuToChat venter til kjernen svarer (opptil et par minutter) ...",
          "en": "GuToChat is waiting for the core to answer (up to a couple of minutes) ..."}
ROOT_UID = 0  # the flag must belong to root (tests may point this at their own uid)
LOCK_NAMES = {"base": "gutochat-gui-base.lock", "field": "gutochat-gui-field.lock"}  # = lorachat.GUI_INSTANCE_LOCK_NAME


def autostart_on(role, config=CONFIG):
    flag = config / role / "autostart"
    try:
        meta = flag.lstat()
    except OSError:
        return False
    return stat.S_ISREG(meta.st_mode) and meta.st_uid == ROOT_UID and not meta.st_mode & 0o022


def registered_user(role, unit_dir=UNIT_DIR):
    """The User= of the role's core unit (written by admin.py setup from the user chosen at installation)."""
    try:
        text = (unit_dir / ("gutochat-" + role + "-core.service")).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    users = [line[5:] for line in text.splitlines() if line.startswith("User=")]
    return users[0] if len(users) == 1 and users[0] else None


def login_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return None


def core_settings(role, config=CONFIG):
    """(api_port, language) from the role's config.json (readable by the registered user's group)."""
    try:
        data = json.loads((config / role / "config.json").read_bytes())
        port = data["api_port"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, "en"
    if type(port) is not int or not 1024 <= port <= 65535:
        return None, "en"
    return port, ("nb" if data.get("ui_language") == "nb" else "en")


def skip_reason(role, uid, config=CONFIG, unit_dir=UNIT_DIR):
    if uid == 0:
        return "ROOT"
    if not autostart_on(role, config):
        return "AUTOSTART_OFF"
    user = registered_user(role, unit_dir)
    if user is None:
        return "ROLE_NOT_ACTIVE"
    if login_name(uid) != user:
        return "OTHER_USER"
    return None


def lock_path(role, environ, home):
    runtime = Path(str(environ.get("XDG_RUNTIME_DIR", "") or ""))
    if runtime.is_absolute() and runtime.is_dir():
        return runtime / LOCK_NAMES[role]
    return Path(home) / ".config" / "lorachat-v2" / LOCK_NAMES[role]


def window_open(path):
    """True while a GuToChat window holds the role's single-instance lock. Never creates the lock file."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        os.close(fd)  # closing also lets our own test lock go
    return False


def core_answers(port, timeout=1.0):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout):
            return True
    except OSError:
        return False


def notice(language):
    zenity = shutil.which("zenity")
    if not zenity or not os.environ.get("DISPLAY"):
        return None
    try:
        return subprocess.Popen([zenity, "--progress", "--pulsate", "--no-cancel", "--auto-close",
                                 "--title=GuToChat", "--text=" + NOTICE[language]],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def wait(port, language, *, answers=core_answers, clock=time.monotonic, sleep=time.sleep, show=notice):
    """Returns (ready, seconds waited)."""
    start = clock()
    shown = None
    try:
        while True:
            if port is not None and answers(port):
                return True, round(clock() - start, 1)
            waited = clock() - start
            if waited >= WAIT_SECONDS:
                return False, round(waited, 1)
            if shown is None and waited >= NOTICE_AFTER:
                shown = show(language) or False
            sleep(POLL_SECONDS)
    finally:
        if shown:
            try:
                shown.kill()
                shown.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass


def report(**fields):
    print(json.dumps({"gui_autostart": fields}), file=sys.stderr, flush=True)


def main(argv, *, uid=None, environ=None, home=None, execv=os.execv, waiter=wait, config=CONFIG, unit_dir=UNIT_DIR):
    if len(argv) != 1 or argv[0] not in ROLES:
        print("usage: gui_autostart.py base|field", file=sys.stderr)
        return 2
    role = argv[0]
    uid = os.getuid() if uid is None else uid
    environ = os.environ if environ is None else environ
    reason = skip_reason(role, uid, config, unit_dir)
    if reason is None and window_open(lock_path(role, environ, Path.home() if home is None else home)):
        reason = "ALREADY_OPEN"
    if reason is not None:
        report(role=role, opened=False, reason=reason)
        return 0
    port, language = core_settings(role, config)
    ok, seconds = waiter(port, language)
    report(role=role, opened=True, core_ready=ok, seconds=seconds)
    execv(PYTHON, [PYTHON, "-I", str(CODE / "gui_entry.py"), role])
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
