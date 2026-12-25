"""Keeps GuToChat's Tk timers running when the wall clock is stepped (finding 23.12.2026, GUICLOCK250).

Tcl/Tk 8.6 times `after` by the wall clock. A timer that is waiting when the clock is stepped back by N seconds goes off
N seconds late; every periodic task of the window (messages, map, status, clock, the answer to «Oppdater nå») is such a
timer, so the window stands still for as long as the step (NTP correcting a fast clock, or a clock set by hand).
A step forward makes the waiting timers go off at once.

install(root) wraps tkinter's `after` and `after_cancel` (once per process): each timer remembers when it is due on the
monotonic clock, and callers keep the ids they were given, so `after_cancel` works as before. A watcher thread compares
the wall clock with the monotonic clock every CHECK_S seconds; after a step of more than STEP_S seconds either way it
wakes the Tk thread of each installed root through a pipe (the thread never calls Tk). The Tk thread then re-arms every
waiting timer with the time it had left. `after(ms)` without a function and `after_idle` are not timed and stay as they
are."""
import itertools, os, threading, time, tkinter

CHECK_S = 0.5
STEP_S = 2.0
ATTRIBUTE = "_gutochat_clock_step_guard"
PREFIX = "gutochat-after#"

_original_after = tkinter.Misc.after
_original_cancel = tkinter.Misc.after_cancel
_timers = {}                    # our id -> [widget, Tcl id, monotonic due time, callback]
_numbers = itertools.count(1)
_pipes = []                     # write ends, one per installed root
_lock = threading.Lock()
_state = {"patched": False, "watcher": None, "rearmed": 0}


def guarded_after(self, ms, func=None, *args):
    if func is None:
        return _original_after(self, ms)
    if ms == "idle":                    # after_idle: not timed
        return _original_after(self, ms, func, *args)
    ident = PREFIX + str(next(_numbers))

    def callback():
        _timers.pop(ident, None)
        func(*args)
    try:
        callback.__name__ = func.__name__
    except AttributeError:
        pass
    delay = max(0, int(ms))
    _timers[ident] = [self, _original_after(self, delay, callback), time.monotonic() + delay / 1000, callback]
    return ident


def guarded_cancel(self, id):
    entry = _timers.pop(id, None) if isinstance(id, str) else None
    if entry is None:
        return _original_cancel(self, id)
    return _original_cancel(entry[0], entry[1])


def _exists(widget):
    """False for a destroyed widget; True for a Tcl interpreter without Tk (no winfo command)."""
    try:
        return bool(widget.winfo_exists())
    except tkinter.TclError:
        return True


def rearm(now=None):
    """Give every waiting timer a new Tcl timer with the time it has left. Returns how many were re-armed."""
    now = time.monotonic() if now is None else now
    count = 0
    for ident, entry in list(_timers.items()):
        widget, tcl_id, due, callback = entry
        try:
            if not _exists(widget):
                raise tkinter.TclError("gone")
            _original_cancel(widget, tcl_id)
            entry[1] = _original_after(widget, max(0, int((due - now) * 1000)), callback)
            count += 1
        except (tkinter.TclError, RuntimeError):
            _timers.pop(ident, None)
    _state["rearmed"] += count
    return count


def stepped(previous, current, limit=STEP_S):
    """True when the wall clock moved against the monotonic clock by more than limit seconds (offsets in seconds)."""
    return abs(current - previous) > limit


def offset(wall=time.time, mono=time.monotonic):
    return wall() - mono()


def _watch(sleep=time.sleep, read=offset):
    last = read()
    while True:
        sleep(CHECK_S)
        now = read()
        if stepped(last, now):
            with _lock:
                for fd in list(_pipes):
                    try:
                        os.write(fd, b"s")
                    except BlockingIOError:
                        pass            # the pipe is full: a wake-up is already waiting
                    except OSError:
                        _pipes.remove(fd)
        last = now


def install(root):
    """Guard the timers of this process and wake root's Tk thread after a clock step. Safe to call again."""
    if getattr(root, ATTRIBUTE, False):
        return
    if not _state["patched"]:
        tkinter.Misc.after = guarded_after
        tkinter.Misc.after_cancel = guarded_cancel
        _state["patched"] = True
    read_end, write_end = os.pipe()
    os.set_blocking(read_end, False)
    os.set_blocking(write_end, False)

    def wake(fd, mask):
        try:
            os.read(fd, 4096)
        except BlockingIOError:
            return
        rearm()
    root.tk.createfilehandler(read_end, tkinter.READABLE, wake)
    with _lock:
        _pipes.append(write_end)
    setattr(root, ATTRIBUTE, True)
    if _state["watcher"] is None:
        _state["watcher"] = threading.Thread(target=_watch, daemon=True, name="gutochat-clock-step-guard")
        _state["watcher"].start()
