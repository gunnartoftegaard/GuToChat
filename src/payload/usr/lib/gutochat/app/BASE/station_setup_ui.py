"""The box "Stasjon og kallesignal" at the top of "Oppsett og enheter" on the Base (package 2.5.0).

Same fields and checks as the running Base: call sign, iGate SSID, APRS-IS server and port, and the station's
position for the APRS-IS filter. "Lagre og ta i bruk" checks the values, asks for confirmation (the role restarts)
and runs `admin.py station base …` through pkexec in a worker thread; the result comes back through a queue."""
from __future__ import annotations

import queue
import threading

import station_setup

REASONS_NB = dict(LATITUDE_INVALID="ugyldig breddegrad", LONGITUDE_INVALID="ugyldig lengdegrad",
                  RADIUS_INVALID="ugyldig radius", POSITION_INCOMPLETE="både breddegrad og lengdegrad må fylles ut",
                  CALLSIGN_NOT_CONFIGURED="kallesignal mangler", CALLSIGN_PLACEHOLDER="N0CALL er ikke et kallesignal",
                  CALLSIGN_INVALID="ugyldig kallesignal (uten SSID, f.eks. LA1ABC)",
                  IGATE_SSID_INVALID="ugyldig SSID (0–15 eller 1–2 tegn)", IGATE_CALL_INVALID="kallesignalet er for langt for iGate",
                  APRS_IS_SERVER_INVALID="ugyldig servernavn", APRS_IS_PORT_INVALID="ugyldig port",
                  CANCELLED="avbrutt", NOT_AUTHORISED="administratorbekreftelse ble ikke gitt",
                  ADMIN_JOB_RUNNING="en annen oppsettjobb kjører, prøv igjen om litt",
                  REGISTRATION_MISSING="Base er ikke installert på denne maskinen",
                  STATION_CHANGE_FAILED_RESTORED="tjenestene startet ikke; det forrige oppsettet er lagt tilbake og startet",
                  STATION_CHANGE_FAILED_RESTORE_NOT_STARTED="tjenestene startet ikke, heller ikke med det forrige oppsettet; "
                                                            "kjør «GuToChat Oppsett» og velg Gjenoppta",
                  CORE_CONFIGURATION_REVIEW_REQUIRED="oppsettfila er endret utenom GuToChat og må kontrolleres")
REASONS_EN = dict(LATITUDE_INVALID="invalid latitude", LONGITUDE_INVALID="invalid longitude",
                  RADIUS_INVALID="invalid radius", POSITION_INCOMPLETE="both latitude and longitude are needed",
                  CALLSIGN_NOT_CONFIGURED="call sign missing", CALLSIGN_PLACEHOLDER="N0CALL is not a call sign",
                  CALLSIGN_INVALID="invalid call sign (no SSID, e.g. LA1ABC)",
                  IGATE_SSID_INVALID="invalid SSID (0–15 or 1–2 characters)", IGATE_CALL_INVALID="the call sign is too long for the iGate",
                  APRS_IS_SERVER_INVALID="invalid server name", APRS_IS_PORT_INVALID="invalid port",
                  CANCELLED="cancelled", NOT_AUTHORISED="administrator authentication was not given",
                  ADMIN_JOB_RUNNING="another setup job is running, try again shortly",
                  REGISTRATION_MISSING="the Base is not installed on this computer",
                  STATION_CHANGE_FAILED_RESTORED="the services did not start; the previous setup was put back and started",
                  STATION_CHANGE_FAILED_RESTORE_NOT_STARTED="the services did not start, not even with the previous setup; "
                                                            "run “GuToChat Setup” and choose Resume",
                  CORE_CONFIGURATION_REVIEW_REQUIRED="the setup file was changed outside GuToChat and must be checked")

TEXT = {
    "nb": dict(title="Stasjon og kallesignal",
               explain="Kallesignalet brukes av iGate-en og APRS-IS, og som KALLESIGNAL i nødmeldingsmalene. Posisjonen er senteret for "
                       "APRS-mottaket fra APRS-IS (filteret r/breddegrad/lengdegrad/radius). Alt lagres i denne maskinens oppsett.",
               callsign="Kallesignal:", ssid="iGate-SSID (forslag 10):", server="APRS-IS-server:", port="Port:",
               lat="Breddegrad (−90 til 90):", lon="Lengdegrad (−180 til 180):", radius="Radius (km, 1–1000):",
               check="Kontroller", save="Lagre og ta i bruk",
               aprs_off="APRS-IS-mottak og iGate er ikke slått på på denne maskinen. Kallesignal og posisjon lagres og brukes når de slås på.",
               valid="Gyldig: {call} (iGate {login}), {lat}, {lon}, radius {radius} km. Klikk «Lagre og ta i bruk».",
               valid_station="Gyldig: {call} (iGate {login}), uten posisjon. Klikk «Lagre og ta i bruk».",
               confirm_title="Lagre stasjon og kallesignal",
               confirm="Lagre {call} (iGate {login})?\n\nBase-tjenestene stoppes og startes igjen (radioen er borte noen sekunder), "
                       "og systemet ber om administratorbekreftelse.",
               same="Ingenting er endret. Ingenting å lagre.",
               saving="Lagrer og tar i bruk …",
               saved="Lagret. Base-tjenestene er startet igjen med {call}.",
               failed="Ikke lagret: {reason}.",
               reasons=REASONS_NB),
    "en": dict(title="Station and call sign",
               explain="The call sign is used by the iGate and APRS-IS, and as CALL SIGN in the emergency templates. The position is the "
                       "centre for APRS receive from APRS-IS (filter r/latitude/longitude/radius). Everything is stored in this machine's setup.",
               callsign="Call sign:", ssid="iGate SSID (suggested 10):", server="APRS-IS server:", port="Port:",
               lat="Latitude (−90 to 90):", lon="Longitude (−180 to 180):", radius="Radius (km, 1–1000):",
               check="Check", save="Save and apply",
               aprs_off="APRS-IS receive and the iGate are not turned on on this machine. The call sign and position are stored and used when they are.",
               valid="Valid: {call} (iGate {login}), {lat}, {lon}, radius {radius} km. Click “Save and apply”.",
               valid_station="Valid: {call} (iGate {login}), no position. Click “Save and apply”.",
               confirm_title="Save station and call sign",
               confirm="Save {call} (iGate {login})?\n\nThe Base services stop and start again (the radio is away for a few seconds), "
                       "and the system will request administrator authentication.",
               same="Nothing has changed. Nothing to save.",
               saving="Saving and applying …",
               saved="Saved. The Base services were started again with {call}.",
               failed="Not saved: {reason}.",
               reasons=REASONS_EN),
}


class StationBox:
    def __init__(self, parent, app, tk, ttk, *, language="nb", save=None, confirm=None):
        self.app, self.tk = app, tk
        self.t = TEXT["en" if language == "en" else "nb"]
        self.save_call = save or station_setup.save
        if confirm is None:
            from tkinter import messagebox
            confirm = lambda title, text: messagebox.askyesno(title, text, parent=self.frame)
        self.confirm = confirm
        self.results, self.busy, self.poll_id = queue.Queue(), False, None
        position = station_setup.read_position(app.config)
        identity = station_setup.read_station(app.config)
        t = self.t
        self.frame = ttk.LabelFrame(parent, text=t["title"], padding=10)
        ttk.Label(self.frame, text=t["explain"], wraplength=1000).grid(row=0, column=0, columnspan=5, sticky="w",
                                                                       pady=(0, 6))
        self.vars = {}

        def field(row, column, key, label, value, width):
            ttk.Label(self.frame, text=label).grid(row=row, column=column, sticky="w", padx=(0, 12))
            self.vars[key] = tk.StringVar(self.frame, value=value)
            entry = ttk.Entry(self.frame, textvariable=self.vars[key], width=width)
            entry.grid(row=row + 1, column=column, sticky="w", padx=(0, 12))
            return entry
        field(1, 0, "callsign", t["callsign"], identity["callsign"], 12)
        field(1, 1, "igate_ssid", t["ssid"], identity["igate_ssid"], 6)
        field(1, 2, "server", t["server"], identity["server"], 20)
        field(1, 3, "port", t["port"], identity["port"], 7)
        field(3, 0, "latitude", t["lat"], position["latitude"], 16)
        field(3, 1, "longitude", t["lon"], position["longitude"], 16)
        field(3, 2, "radius_km", t["radius"], position["radius_km"], 10)
        self.check_button = ttk.Button(self.frame, text=t["check"], command=self.check)
        self.check_button.grid(row=4, column=3, sticky="w")
        self.save_button = ttk.Button(self.frame, text=t["save"], command=self.save)
        self.save_button.grid(row=4, column=4, sticky="w", padx=(8, 0))
        self.passcode = ttk.Label(self.frame, text="" if position["uses_position"] else t["aprs_off"], wraplength=1000)
        self.passcode.grid(row=5, column=0, columnspan=5, sticky="w", pady=(8, 0))
        self.status = ttk.Label(self.frame, text="", wraplength=1000)
        self.status.grid(row=6, column=0, columnspan=5, sticky="w", pady=(4, 0))

    # -- background work -------------------------------------------------------------------------------------------
    def _run(self, work):
        def target():
            try:
                self.results.put(work())
            except Exception as error:            # a worker never raises into Tk
                self.results.put(dict(ok=False, reason=type(error).__name__))
        threading.Thread(target=target, daemon=True).start()
        if self.poll_id is None:
            self.poll_id = self.frame.after(50, self.poll)

    def poll(self):
        self.poll_id = None
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.poll_id = self.frame.after(50, self.poll)
            return
        self._done(result)

    # -- checking and saving ---------------------------------------------------------------------------------------
    def _reason(self, code):
        return self.t["reasons"].get(code, code)

    def values(self):
        block = station_setup.parse_station(self.vars["callsign"].get(), self.vars["igate_ssid"].get(),
                                            self.vars["server"].get(), self.vars["port"].get())
        position = station_setup.parse_position(self.vars["latitude"].get(), self.vars["longitude"].get(),
                                                self.vars["radius_km"].get())
        return block, position

    def check(self):
        try:
            block, position = self.values()
        except station_setup.StationSetupError as error:
            self.status.configure(text=self.t["failed"].format(reason=self._reason(str(error))))
            return None
        login = station_setup.station_identity.from_config(dict(station=block)).igate_call
        if position:
            self.status.configure(text=self.t["valid"].format(call=block["callsign"], login=login, lat=position[0],
                                                              lon=position[1], radius=position[2]))
        else:
            self.status.configure(text=self.t["valid_station"].format(call=block["callsign"], login=login))
        return block, position, login

    def _unchanged(self, block, position):
        config = self.app.config
        current = config.get("station") if isinstance(config.get("station"), dict) else None
        stored = tuple(config.get(key) for key in station_setup.POSITION_KEYS)
        return current == block and stored == (position if position is not None else (None, None, None))

    def save(self):
        if self.busy:
            return
        checked = self.check()
        if checked is None:
            return
        block, position, login = checked
        if self._unchanged(block, position):
            self.status.configure(text=self.t["same"])
            return
        if not self.confirm(self.t["confirm_title"], self.t["confirm"].format(call=block["callsign"], login=login)):
            return
        self.busy = True
        for widget in (self.check_button, self.save_button):
            widget.state(["disabled"])
        self.status.configure(text=self.t["saving"])
        self.pending = (block, position)
        self._run(lambda: self.save_call(block, position))

    def _done(self, result):
        self.busy = False
        for widget in (self.check_button, self.save_button):
            widget.state(["!disabled"])
        block, position = self.pending
        if not result.get("ok"):
            self.status.configure(text=self.t["failed"].format(reason=self._reason(str(result.get("reason")))))
            return
        station_setup.take_into_use(self.app, block, position)
        if result.get("state") == "UNCHANGED":
            self.status.configure(text=self.t["same"])
        else:
            self.status.configure(text=self.t["saved"].format(call=block["callsign"]))


def add_station_section(panel, app, tk=None, ttk=None, **kwargs):
    """Put the box first in the setup panel."""
    if tk is None or ttk is None:
        import tkinter as tk
        from tkinter import ttk
    box = StationBox(panel, app, tk, ttk, language=getattr(app, "ui_language", "nb"), **kwargs)
    first = panel.pack_slaves()
    if first:
        box.frame.pack(fill="x", pady=(0, 12), before=first[0])
    else:
        box.frame.pack(fill="x", pady=(0, 12))
    app.station_box = box
    return box
