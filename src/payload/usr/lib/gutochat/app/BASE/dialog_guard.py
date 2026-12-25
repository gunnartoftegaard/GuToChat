"""Keeps GuToChat's dialogs on top of their window (finding C1, 22.12.2026).

On the Raspberry Pi 5 desktop (Wayland/labwc with XWayland) a Tk dialog can be mapped *under* the window it belongs to.
A message box holds Tk's grab, so the hidden box blocks the whole window: «Lukk», X and Enter do nothing.
`raise`, `-topmost` and `lower` do not help there; withdrawing and mapping the dialog again (remap) puts it on top.

install(root) starts a small check on the Tk root every INTERVAL_MS. It remaps a dialog when
  - a transient toplevel (message box, file dialog, own dialog window) lies under its master in the stacking order, or
  - the toplevel holding the grab is not the topmost of the application's mapped toplevels,
and then gives keyboard focus back to the dialog's last focused widget. Each window is remapped at most MAX_REMAPS times
while it stays mapped, so a window manager that never agrees cannot cause a loop. On X11 (Raspberry Pi 3 desktop) the
dialogs are already on top and the check does nothing.
"""
import tkinter as tk

INTERVAL_MS = 400
MAX_REMAPS = 3
ATTRIBUTE = "_gutochat_dialog_guard"


def stacking(tk_app):
    """Mapped toplevels of the application, bottom to top."""
    return [str(w) for w in tk_app.splitlist(tk_app.call("wm", "stackorder", "."))]


def hidden_dialogs(tk_app, order):
    """Toplevels that must come up: transients under their master, and a grab holder that is not on top."""
    position = {w: i for i, w in enumerate(order)}
    found = []
    for window in order:
        master = str(tk_app.call("wm", "transient", window))
        if master and master in position and position[window] < position[master]:
            found.append(window)
    for grabbed in tk_app.splitlist(tk_app.call("grab", "current")):
        top = str(tk_app.call("winfo", "toplevel", str(grabbed)))
        if top != "." and top in position and position[top] != len(order) - 1 and top not in found:
            found.append(top)
    return found


def remap(tk_app, window):
    """Withdraw and map again (the only thing labwc honours), then give the dialog its keyboard focus back."""
    focus = str(tk_app.call("focus", "-lastfor", window))
    tk_app.call("wm", "withdraw", window)
    tk_app.call("update", "idletasks")
    tk_app.call("wm", "deiconify", window)
    tk_app.call("focus", "-force", focus or window)


def check(tk_app, counts):
    """One round. Returns the windows remapped this round. counts: path -> remaps while mapped."""
    order = stacking(tk_app)
    for gone in [w for w in counts if w not in order]:
        del counts[gone]           # Tk reuses paths such as .__tk__messagebox: a new box starts from zero
    done = []
    for window in hidden_dialogs(tk_app, order):
        if counts.get(window, 0) >= MAX_REMAPS:
            continue
        counts[window] = counts.get(window, 0) + 1
        remap(tk_app, window)
        done.append(window)
    return done


def install(root):
    """Start the check on this Tk root (idempotent). Never raises: the guard must not stop the window from opening."""
    if getattr(root, ATTRIBUTE, False):
        return False
    try:
        setattr(root, ATTRIBUTE, True)
    except Exception:
        return False
    counts = {}

    def tick():
        try:
            check(root.tk, counts)
        except tk.TclError:
            pass                   # a window closed between two calls; try again next round
        try:
            root.after(INTERVAL_MS, tick)
        except (tk.TclError, RuntimeError):
            return                 # the root is gone

    try:
        root.after(INTERVAL_MS, tick)
    except (tk.TclError, RuntimeError):
        return False
    return True
