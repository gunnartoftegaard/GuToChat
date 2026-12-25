"""GuToChat 2.5.0 (point 2b): «Sett klokke…» in the «Klokke» box, as on the running Base/Field (P08 23.11.2026),
without the developer's sudo rule.

For when neither the network, the other Pi nor GPS can set the clock: the user enters the correct date and time,
and admin.py clock-set (root, through pkexec: the administrator password is asked for) sets it as «satt for hånd».
admin.py keeps the running helper's limits: only while NTP is not synchronized, only forward, at least 60 s and at
most 30 days. Here, in addition:
  * the dialog is prefilled with the Pi's current time, so only what is wrong has to be changed;
  * every change is confirmed with "from X to Y"; a step of more than SECOND_CONFIRM_SECONDS is confirmed twice
    (a typing error would move this Pi far ahead, and the other Pi follows authentic frames that are ahead);
  * the call runs in a worker thread, so the window keeps drawing while the password is asked for;
  * the arguments are passed as a list, never as a shell string."""
import json
import subprocess
import time

ADMIN = "/usr/lib/gutochat/admin.py"
COMMAND_TIMEOUT = 300
SECOND_CONFIRM_SECONDS = 24 * 3600
MAX_STEP_SECONDS = 30 * 86400          # the helper's own limit, shown before the call

TEXT = {
    "nb": {
        "button": "Sett klokke…",
        "title": "Sett klokke",
        "explain": ("Bruk dette bare når klokken på denne Pi-en er feil og verken nett, Base eller GPS kan rette den. "
                    "Klokken kan bare flyttes fremover, høyst 30 dager, og bare når NTP ikke er synkronisert. "
                    "Du blir bedt om administratorpassordet."),
        "now": "Klokken på denne Pi-en nå: {now}",
        "ntp_yes": "NTP: synkronisert (klokken er riktig, ingenting å gjøre).",
        "ntp_no": "NTP: ikke synkronisert.",
        "ntp_unknown": "NTP: status ukjent.",
        "date": "Dato (DD.MM.ÅÅÅÅ)",
        "time": "Tid (TT:MM)",
        "set": "Sett",
        "cancel": "Avbryt",
        "invalid": "Ugyldig dato eller tid. Bruk DD.MM.ÅÅÅÅ og TT:MM.",
        "confirm": "Flytte klokken fra\n{old}\ntil\n{new}?",
        "confirm_big": ("ADVARSEL: dette er {hours} timer frem. En feil her kan ikke rettes uten nett, og den andre "
                        "Pi-en kan følge etter. Er {new} riktig?"),
        "not_ahead": "Den nye tiden er ikke minst ett minutt foran klokken. Ingenting endret.",
        "too_far": "Mer enn 30 dager frem er ikke tillatt. Ingenting endret.",
        "SET": "Klokken er satt til {new}.",
        "NTP_SYNCHRONIZED": "NTP er synkronisert; klokken styres av nettet. Ingenting endret.",
        "NTP_STATUS_UNKNOWN": "NTP-status kunne ikke leses. Ingenting endret.",
        "NOT_AHEAD": "Den nye tiden er ikke foran klokken. Ingenting endret.",
        "JUMP_TOO_LARGE": "Mer enn 30 dager frem er ikke tillatt. Ingenting endret.",
        "CANCELLED": "Avbrutt. Ingenting endret.",
        "NOT_AUTHORISED": "Ikke godkjent. Ingenting endret.",
        "busy": "Klokken settes allerede. Vent.",
        "failed": "Klokken kunne ikke settes ({reason}). Ingenting endret.",
    },
    "en": {
        "button": "Set clock…",
        "title": "Set clock",
        "explain": ("Use this only when this Pi's clock is wrong and neither network, Base nor GPS can correct it. "
                    "The clock can only be moved forward, at most 30 days, and only while NTP is not synchronized. "
                    "You will be asked for the administrator password."),
        "now": "This Pi's clock now: {now}",
        "ntp_yes": "NTP: synchronized (the clock is right, nothing to do).",
        "ntp_no": "NTP: not synchronized.",
        "ntp_unknown": "NTP: status unknown.",
        "date": "Date (DD.MM.YYYY)",
        "time": "Time (HH:MM)",
        "set": "Set",
        "cancel": "Cancel",
        "invalid": "Invalid date or time. Use DD.MM.YYYY and HH:MM.",
        "confirm": "Move the clock from\n{old}\nto\n{new}?",
        "confirm_big": ("WARNING: this is {hours} hours ahead. A mistake cannot be undone without network, and the "
                        "other Pi may follow. Is {new} correct?"),
        "not_ahead": "The new time is not at least one minute ahead of the clock. Nothing changed.",
        "too_far": "More than 30 days ahead is not allowed. Nothing changed.",
        "SET": "The clock is set to {new}.",
        "NTP_SYNCHRONIZED": "NTP is synchronized; the network keeps the clock. Nothing changed.",
        "NTP_STATUS_UNKNOWN": "NTP status could not be read. Nothing changed.",
        "NOT_AHEAD": "The new time is not ahead of the clock. Nothing changed.",
        "JUMP_TOO_LARGE": "More than 30 days ahead is not allowed. Nothing changed.",
        "CANCELLED": "Cancelled. Nothing changed.",
        "NOT_AUTHORISED": "Not authorised. Nothing changed.",
        "busy": "The clock is already being set. Please wait.",
        "failed": "The clock could not be set ({reason}). Nothing changed.",
    },
}


def texts(language):
    return TEXT.get(language, TEXT["nb"]) if isinstance(language, str) else TEXT["nb"]


def show(epoch):
    return time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(epoch))


def parse(date_text, time_text):
    """Local DD.MM.YYYY and HH:MM -> epoch, or None."""
    try:
        parts = time.strptime(f"{date_text.strip()} {time_text.strip()}", "%d.%m.%Y %H:%M")
    except (ValueError, AttributeError):
        return None
    epoch = int(time.mktime(parts))
    return epoch if 1_700_000_000 < epoch < 4_102_444_800 else None


def plan(now, target):
    """What the dialog does for a valid target: ('reject', key) or ('confirm', twice?)."""
    step = target - int(now)
    if step < 60:
        return "reject", "not_ahead"
    if step > MAX_STEP_SECONDS:
        return "reject", "too_far"
    return "confirm", step > SECOND_CONFIRM_SECONDS


def ntp_state(run=subprocess.run):
    try:
        r = run(["/usr/bin/timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                capture_output=True, text=True, timeout=10)
        value = (r.stdout or "").strip()
        return {"yes": "ntp_yes", "no": "ntp_no"}.get(value, "ntp_unknown") if r.returncode == 0 else "ntp_unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "ntp_unknown"


RESULTS = ("SET", "NTP_SYNCHRONIZED", "NTP_STATUS_UNKNOWN", "NOT_AHEAD", "JUMP_TOO_LARGE")


def command(epoch):
    return ["/usr/bin/pkexec", "/usr/bin/python3", "-I", ADMIN, "clock-set", "--epoch", str(int(epoch))]


def set_clock(epoch, run=subprocess.run):
    """Call admin.py clock-set through pkexec; returns (result word, reason)."""
    try:
        r = run(command(epoch), capture_output=True, text=True, timeout=COMMAND_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return "FAILED", "admin"
    if r.returncode == 126:
        return "CANCELLED", ""
    if r.returncode == 127:
        return "NOT_AUTHORISED", ""
    try:
        lines = (r.stdout or "").strip().splitlines()
        data = json.loads(lines[-1]) if lines else None
    except ValueError:
        data = None
    result = data.get("state") if isinstance(data, dict) else None
    if result in RESULTS:
        return result, ""
    if result == "FAILED":
        return "FAILED", str(data.get("reason") or "admin")
    return "FAILED", str(result or r.returncode)


def thread_runner(widget, poll_ms=200):
    """runner(work, done): work() in a worker thread, done(*result) back in Tk's thread."""
    import queue
    import threading

    def run(work, done):
        results = queue.Queue()

        def target():
            try:
                results.put(work())
            except Exception:
                results.put(("FAILED", "admin"))
        threading.Thread(target=target, daemon=True).start()

        def poll():
            try:
                result = results.get_nowait()
            except queue.Empty:
                widget.after(poll_ms, poll)
                return
            done(*result)
        widget.after(poll_ms, poll)
    return run


def message(result, reason, new, t):
    if result == "FAILED":
        return t["failed"].format(reason=reason)
    return t[result].format(new=show(new))


class ClockDialog:
    """The dialog's decisions, separate from Tk so they can be tested; ui supplies ask/info/error. runner(work, done)
    runs the setter (default: at once, in this thread); on_done(result) is called when it has answered."""
    def __init__(self, t, ui, now=time.time, setter=set_clock, runner=None, on_done=None):
        self.t, self.ui, self.now, self.setter = t, ui, now, setter
        self.runner = runner or (lambda work, done: done(*work()))
        self.on_done = on_done
        self.busy = False

    def submit(self, date_text, time_text):
        if self.busy:
            return self.ui.error(self.t["busy"]) or "busy"
        target = parse(date_text, time_text)
        if target is None:
            return self.ui.error(self.t["invalid"]) or "invalid"
        current = int(self.now())
        decision, detail = plan(current, target)
        if decision == "reject":
            return self.ui.error(self.t[detail]) or detail
        if not self.ui.ask(self.t["confirm"].format(old=show(current), new=show(target))):
            return "cancelled"
        if detail and not self.ui.ask(self.t["confirm_big"].format(hours=(target - current) // 3600,
                                                                   new=show(target))):
            return "cancelled"
        self.busy = True
        answer = {}

        def done(result, reason):
            self.busy = False
            answer["result"] = result
            (self.ui.info if result == "SET" else self.ui.error)(message(result, reason, target, self.t))
            if self.on_done is not None:
                self.on_done(result)
        self.runner(lambda: self.setter(target), done)
        return answer.get("result", "saving")


TICK_MS = 1000
REFILL = ("not_ahead", "NOT_AHEAD")


def open_dialog(app, tk, ttk, messagebox, language, now=time.time):
    """The window. The line with the Pi's clock is redrawn every second while the window is open, and after a
    "not ahead" answer the fields are filled with the clock as it is then, so a window left open never shows an
    old time as the current one."""
    t = texts(language)
    window = tk.Toplevel(app)
    window.title(t["title"])
    window.transient(app)
    frame = ttk.Frame(window, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=t["explain"], wraplength=460).pack(fill="x", pady=(0, 8))
    now_var = tk.StringVar(value=t["now"].format(now=show(now())))
    ttk.Label(frame, textvariable=now_var).pack(fill="x")
    ttk.Label(frame, text=t[ntp_state()]).pack(fill="x", pady=(0, 8))
    fields = ttk.Frame(frame)
    fields.pack(fill="x")
    date_var = tk.StringVar()
    time_var = tk.StringVar()

    def fill():
        moment = time.localtime(now())
        date_var.set(time.strftime("%d.%m.%Y", moment))
        time_var.set(time.strftime("%H:%M", moment))
    fill()

    def tick():
        try:
            if not window.winfo_exists():
                return
            now_var.set(t["now"].format(now=show(now())))
            window.after(TICK_MS, tick)
        except tk.TclError:
            pass
    window.after(TICK_MS, tick)
    ttk.Label(fields, text=t["date"]).grid(row=0, column=0, sticky="w")
    ttk.Entry(fields, textvariable=date_var, width=12).grid(row=0, column=1, sticky="w", padx=(6, 0))
    ttk.Label(fields, text=t["time"]).grid(row=1, column=0, sticky="w")
    ttk.Entry(fields, textvariable=time_var, width=8).grid(row=1, column=1, sticky="w", padx=(6, 0))

    class Ui:
        ask = staticmethod(lambda text: messagebox.askyesno(t["title"], text, parent=window))
        info = staticmethod(lambda text: messagebox.showinfo(t["title"], text, parent=window))
        error = staticmethod(lambda text: messagebox.showwarning(t["title"], text, parent=window))

    def finished(result):
        if result in REFILL:
            fill()
        if result == "SET":
            try:
                window.destroy()
            except Exception:
                pass
    dialog = ClockDialog(t, Ui(), now=now, runner=thread_runner(app), on_done=finished)

    def submit():
        if dialog.submit(date_var.get(), time_var.get()) in REFILL:
            fill()
    buttons = ttk.Frame(frame, padding=(0, 10, 0, 0))
    buttons.pack(fill="x")
    ttk.Button(buttons, text=t["cancel"], command=window.destroy).pack(side="right")
    ttk.Button(buttons, text=t["set"], command=submit).pack(side="right", padx=(0, 6))
    return window
