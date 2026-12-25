"""GuToChat 2.5.0 (point 2b): the «Klokke» box at the top of the «Oppsett og enheter» tab, as on the running
Base/Field (P08 23.11.2026, with the CLOCKTAB change of 15.12.2026), without P07.

Shows the system time (every second), where the clock got its time from, when GuToChat last set it, and whether
the machine has a hardware clock (RTC). «Sett klokke…» opens clock_set's dialog.

Where the time came from, in this order:
  1. NTP synchronized: the network keeps the clock;
  2. otherwise GuToChat's record (/var/lib/gutochat/clock/status.json) when it was written in THIS boot:
     set by hand (2.5.0); the other Pi over LoRa, GPS from own trackers or a Meshtastic message once point 2c
     writes them;
  3. otherwise an RTC that set the clock at boot (Raspberry Pi 5 with battery);
  4. otherwise the time saved at the last shutdown (systemd-timesyncd): shown as uncertain, it may lag.
A record from an earlier boot is shown as history only. Reading anything that fails shows «ukjent», never an error
in the tab. The sources are read only while the box can be seen, at most every REFRESH_MS: `timedatectl show`
starts systemd-timedated over D-Bus, so reading it every 30 s all day would start it ~2800 times a day. A refresh
while hidden only marks the box stale; the next tick (every second) that finds it visible reads at once."""
import json
import os
import subprocess
import time
from pathlib import Path

import clock_set

STATUS_FILE = Path("/var/lib/gutochat/clock/status.json")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
RTC = Path("/sys/class/rtc/rtc0")
MODEL = Path("/proc/device-tree/model")
TICK_MS = 1000
REFRESH_MS = 30_000

TEXT = {
    "nb": {
        "title": "Klokke",
        "explain": ("Klokken brukes til å godkjenne signerte meldinger. «Sett klokke» virker med en gang, "
                    "i motsetning til oppsettet under, som først må kontrolleres."),
        "now": "Systemtid nå:",
        "source": "Kilde:",
        "last": "Sist satt av GuToChat:",
        "rtc": "Maskinvareklokke:",
        "ntp": "NTP (nett), synkronisert{server}",
        "server": " med {server}",
        "peer-lc3": "{peer} over LoRa",
        "meshtastic-gps": "GPS fra egne Meshtastic-sporere",
        "meshtastic-rx": "Meshtastic-melding",
        "manual": "Satt for hånd",
        "meshcore": "MeshCore",
        "unknown_source": "ukjent kilde ({source})",
        "since": "{label}, kl. {at}",
        "rtc_boot": "Maskinvareklokke (RTC) ved oppstart",
        "saved": "Lagret tid fra forrige avslutning. Usikker: kan ligge bak",
        "ntp_unknown": " (NTP-status ukjent)",
        "never": "aldri",
        "last_text": "{label}, {at}, flyttet {step} frem{old}",
        "old_boot": " (før siste oppstart)",
        "rtc_yes": "finnes{boot}",
        "rtc_yes_boot": ", satte klokken ved oppstart",
        "rtc_none": "ingen{model}",
        "unknown": "ukjent",
        "d": "d", "h": "t", "m": "min", "s": "s",
    },
    "en": {
        "title": "Clock",
        "explain": ("The clock is used to accept signed messages. «Set clock» takes effect at once, unlike the "
                    "setup below, which must be checked first."),
        "now": "System time now:",
        "source": "Source:",
        "last": "Last set by GuToChat:",
        "rtc": "Hardware clock:",
        "ntp": "NTP (network), synchronized{server}",
        "server": " with {server}",
        "peer-lc3": "{peer} over LoRa",
        "meshtastic-gps": "GPS from own Meshtastic trackers",
        "meshtastic-rx": "Meshtastic message",
        "manual": "Set by hand",
        "meshcore": "MeshCore",
        "unknown_source": "unknown source ({source})",
        "since": "{label}, at {at}",
        "rtc_boot": "Hardware clock (RTC) at boot",
        "saved": "Time saved at the last shutdown. Uncertain: may lag",
        "ntp_unknown": " (NTP status unknown)",
        "never": "never",
        "last_text": "{label}, {at}, moved {step} ahead{old}",
        "old_boot": " (before the last boot)",
        "rtc_yes": "present{boot}",
        "rtc_yes_boot": ", set the clock at boot",
        "rtc_none": "none{model}",
        "unknown": "unknown",
        "d": "d", "h": "h", "m": "min", "s": "s",
    },
}
PEER = {"field": "Base", "base": "Field"}


def texts(language):
    return TEXT.get(language, TEXT["nb"]) if isinstance(language, str) else TEXT["nb"]


def show(epoch):
    return time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(epoch))


def step_text(seconds, t):
    """Largest two units: 3 d 4 t, 2 t 5 min, 7 min, 45 s."""
    seconds = max(0, int(seconds))
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            parts.append(f"{seconds // size} {t[unit]}")
            seconds %= size
    if not parts:
        return f"{seconds} {t['s']}"
    return " ".join(parts[:2])


def source_label(source, role, t):
    if source == "peer-lc3":
        return t["peer-lc3"].format(peer=PEER.get(role, "den andre Pi-en" if t is TEXT["nb"] else "the other Pi"))
    if source in ("meshtastic-gps", "meshtastic-rx", "manual", "meshcore"):
        return t[source]
    return t["unknown_source"].format(source=source)


def describe(*, now, ntp, server, record, boot, rtc, rtc_boot, model, role, language):
    """The four lines of the box, from what was read. ntp: 'yes' | 'no' | 'unknown'."""
    t = texts(language)
    current = bool(record) and bool(boot) and record.get("boot_id") == boot
    if ntp == "yes":
        source = t["ntp"].format(server=t["server"].format(server=server) if server else "")
    elif current:
        source = t["since"].format(label=source_label(record["source"], role, t), at=show(record["set_at"]))
    elif rtc and rtc_boot:
        source = t["rtc_boot"]
    else:
        source = t["saved"]
    if ntp == "unknown":
        source += t["ntp_unknown"]
    if record:
        last = t["last_text"].format(label=source_label(record["source"], role, t), at=show(record["set_at"]),
                                     step=step_text(record["delta"], t), old="" if current else t["old_boot"])
    else:
        last = t["never"]
    if rtc:
        hardware = t["rtc_yes"].format(boot=t["rtc_yes_boot"] if rtc_boot else "")
    else:
        hardware = t["rtc_none"].format(model=f" ({model})" if model else "")
    return dict(now=show(now), source=source, last=last, rtc=hardware)


def read_record(path=STATUS_FILE):
    """The helper's record, or None when missing or not exactly what the helper writes."""
    try:
        record = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or not isinstance(record.get("source"), str):
        return None
    if not all(type(record.get(k)) is int for k in ("epoch", "before", "delta", "set_at")):
        return None
    if not isinstance(record.get("boot_id"), str):
        return None
    return record


def read_text(path):
    try:
        return Path(path).read_text().replace("\0", "").strip()
    except OSError:
        return ""


def ntp_status(run=subprocess.run):
    """('yes' | 'no' | 'unknown', server name or '')."""
    try:
        r = run(["/usr/bin/timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                capture_output=True, text=True, timeout=5)
        value = (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        value = ""
    state = value if value in ("yes", "no") else "unknown"
    server = ""
    if state == "yes":
        try:
            r = run(["/usr/bin/timedatectl", "show-timesync", "-p", "ServerName", "--value"],
                    capture_output=True, text=True, timeout=5)
            server = (r.stdout or "").strip() if r.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            server = ""
    return state, server


def read_all(*, ntp=ntp_status, status=STATUS_FILE, boot_id=BOOT_ID, rtc=RTC, model=MODEL):
    state, server = ntp()
    present = Path(rtc).exists()
    return dict(ntp=state, server=server, record=read_record(status), boot=read_text(boot_id),
                rtc=present, rtc_boot=present and read_text(Path(rtc) / "hctosys") == "1", model=read_text(model))


class ClockBox:
    """The box's widgets and timers. reader() -> read_all() result; now() -> epoch."""
    def __init__(self, parent, tk, ttk, messagebox, *, language, role, reader=None, now=time.time,
                 helper_exists=None):
        self.tk, self.language, self.role, self.now = tk, language, role, now
        self.reader = reader or (lambda: read_all())
        t = texts(language)
        self.frame = ttk.LabelFrame(parent, text=t["title"], padding=10)
        ttk.Label(self.frame, text=t["explain"], wraplength=1000).grid(row=0, column=0, columnspan=3, sticky="w",
                                                                       pady=(0, 6))
        self.values = {}
        for row, key in enumerate(("now", "source", "last", "rtc"), start=1):
            ttk.Label(self.frame, text=t[key]).grid(row=row, column=0, sticky="w", padx=(0, 10))
            self.values[key] = ttk.Label(self.frame, text=t["unknown"])
            self.values[key].grid(row=row, column=1, sticky="w")
        self.frame.columnconfigure(1, weight=1)
        self.button = None
        if (helper_exists or os.path.exists)(clock_set.ADMIN):
            self.button = ttk.Button(self.frame, text=clock_set.texts(language)["button"],
                                     command=lambda: self.open_set(tk, ttk, messagebox))
            self.button.grid(row=1, column=2, rowspan=4, sticky="se")
        self.read = None
        self.stale = True
        self.refresh()
        self.tick()

    def alive(self):
        try:
            return bool(self.frame.winfo_exists())
        except Exception:
            return False

    def viewable(self):
        try:
            return bool(self.frame.winfo_viewable())
        except Exception:
            return False

    def refresh(self):
        if not self.alive():
            return
        if self.viewable():
            self.reread()
        else:
            self.stale = True
        self.frame.after(REFRESH_MS, self.refresh)

    def render(self):
        t = texts(self.language)
        if self.read is None:
            lines = dict(now=show(self.now()), source=t["unknown"], last=t["unknown"], rtc=t["unknown"])
        else:
            lines = describe(now=self.now(), role=self.role, language=self.language, **self.read)
        for key, label in self.values.items():
            label.configure(text=lines[key])

    def tick(self):
        if not self.alive():
            return
        self.values["now"].configure(text=show(self.now()))
        if self.stale and self.viewable():
            self.reread()
        self.frame.after(TICK_MS, self.tick)

    def open_set(self, tk, ttk, messagebox):
        window = clock_set.open_dialog(self.frame.winfo_toplevel(), tk, ttk, messagebox, self.language)
        window.bind("<Destroy>", lambda event: self.reread() if event.widget is window else None)
        return window

    def reread(self):
        if not self.alive():
            return
        self.stale = False
        try:
            self.read = self.reader()
        except Exception:
            self.read = None
        self.render()


def add_clock_section(panel, app, role, *, helper_exists=None):
    """Put the clock box first in the setup panel (above the station box). Called from setup_ui.add_setup_tab inside
    try/except: any failure leaves the tab as it was."""
    import tkinter as tk
    from tkinter import ttk, messagebox
    first = panel.pack_slaves()
    box = ClockBox(panel, tk, ttk, messagebox,
                   language=getattr(app, "ui_language", "nb"), role=role, helper_exists=helper_exists)
    if first:
        box.frame.pack(fill="x", pady=(0, 12), before=first[0])
    else:
        box.frame.pack(fill="x", pady=(0, 12))
    app.clock_box = box
    return box
