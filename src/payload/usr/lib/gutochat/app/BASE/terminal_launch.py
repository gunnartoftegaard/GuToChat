"""GuToChat 2.5.0: open the Terminal switch for APRS-IS receive, iGate or map publication on Base, or show the command.

Base: the buttons open a Terminal window running terminal_switch.py; the window never runs sudo and never sees a
secret. Field: the buttons show the command to run on Base, with a Copy button (for remote desktop/VNC).
"""
import shlex, shutil, subprocess

SWITCH = ("/usr/bin/python3", "-I", "/usr/lib/gutochat/terminal_switch.py")
TERMINALS = ("x-terminal-emulator", "lxterminal")
KINDS = ("aprs-is", "igate", "map-pub", "lora-aprs")  # LORA260 L3b: lora-aprs


def command(kind, action, lang=None):
    if kind not in KINDS or action not in ("on", "off", "ask"):
        raise ValueError("TERMINAL_SWITCH_INVALID")
    argv = [*SWITCH, "base", kind, action]
    if lang in ("nb", "en"):
        argv += ["--lang", lang]
    return argv


def command_text(kind, action, lang=None):
    return shlex.join(command(kind, action, lang))


def launch(kind, action, lang=None, *, which=shutil.which, popen=subprocess.Popen):
    """Open a Terminal window with the switch. True if a Terminal was started; nothing else is ever run."""
    argv = command(kind, action, lang)
    for name in TERMINALS:
        path = which(name)
        if not path:
            continue
        try:
            popen([path, "-e", *argv], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
        except OSError:
            continue
        return True
    return False


def show_commands(parent, title, body, commands, texts):
    """A small window with an explanation and each command in a selectable field with a Copy button.

    commands: [(label, command_text), ...]. texts: {"copy", "copied", "close"}.
    """
    import tkinter as tk
    from tkinter import ttk
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=body, justify="left", wraplength=640).pack(anchor="w", pady=(0, 10))
    fields = []
    for label, text in commands:
        ttk.Label(frame, text=label).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(2, 8))
        entry = ttk.Entry(row, width=max(40, min(len(text) + 2, 110)))
        entry.insert(0, text)
        entry.configure(state="readonly")
        entry.pack(side="left", fill="x", expand=True)
        status = ttk.Label(row, text="")

        def copy(value=text, label_widget=status):
            dialog.clipboard_clear()
            dialog.clipboard_append(value)
            label_widget.configure(text=texts["copied"])

        ttk.Button(row, text=texts["copy"], command=copy).pack(side="left", padx=(6, 0))
        status.pack(side="left", padx=(6, 0))
        fields.append((entry, copy))
    ttk.Button(frame, text=texts["close"], command=dialog.destroy).pack(anchor="e")
    dialog.fields = fields
    return dialog
