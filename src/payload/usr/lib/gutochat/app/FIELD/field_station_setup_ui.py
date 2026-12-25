"""The box "Stasjon og kallesignal" at the top of "Oppsett og enheter" on the Field (package 2.5.0).

Call sign and APRS-IS login, with the same checks as the running Field. "Lagre" checks the values, asks for
confirmation (the role restarts) and runs `admin.py station field …` through pkexec in a worker thread. The
emergency templates use the new call sign at once. The login follows the call sign while typing when it was empty
or belonged to the previous call sign (its SSID is kept)."""
from __future__ import annotations

import queue
import threading

import field_station_setup as fs

TEXT = {
    "nb": dict(title="Stasjon og kallesignal",
               explain="Kallesignalet brukes som forslag i nødmeldingsmalene og for innlogging på APRS-IS (bare mottak, "
                       "uten passkode). Det lagres i denne maskinens oppsett.",
               callsign="Kallesignal (uten SSID):", login="APRS-IS-innlogging (kallesignal, eventuelt -SSID):",
               save="Lagre",
               confirm_title="Lagre kallesignal",
               confirm="Lagre kallesignalet {call} og APRS-IS-innloggingen {login}?\n\nField-tjenestene stoppes og startes igjen "
                       "(radioen er borte noen sekunder), og systemet ber om administratorbekreftelse.",
               same="Ingenting er endret. Ingenting å lagre.",
               saving="Lagrer …",
               saved="Lagret: {call}, APRS-IS-innlogging {login}. Nødmeldingsmalene bruker det nye kallesignalet nå.",
               saved_restart="Lagret: {call}, APRS-IS-innlogging {login}. APRS-IS er allerede slått på i denne økta, "
                             "så den nye innloggingen brukes etter neste start av GuToChat.",
               failed="Ikke lagret: {reason}.",
               reasons=dict(CALLSIGN_NOT_CONFIGURED="kallesignal mangler", CALLSIGN_PLACEHOLDER="N0CALL er ikke et kallesignal",
                            CALLSIGN_INVALID="ugyldig kallesignal (uten SSID, f.eks. LA1ABC)",
                            LOGIN_NOT_THIS_CALLSIGN="innloggingen må være kallesignalet, eventuelt med -SSID",
                            LOGIN_SSID_INVALID="ugyldig SSID i innloggingen (1–2 bokstaver eller tall)",
                            CANCELLED="avbrutt", NOT_AUTHORISED="administratorbekreftelse ble ikke gitt",
                            ADMIN_JOB_RUNNING="en annen oppsettjobb kjører, prøv igjen om litt",
                            REGISTRATION_MISSING="Field er ikke installert på denne maskinen",
                            STATION_CHANGE_FAILED_RESTORED="tjenestene startet ikke; det forrige oppsettet er lagt tilbake og startet",
                            STATION_CHANGE_FAILED_RESTORE_NOT_STARTED="tjenestene startet ikke, heller ikke med det forrige oppsettet; "
                                                                      "kjør «GuToChat Oppsett» og velg Gjenoppta",
                            CORE_CONFIGURATION_REVIEW_REQUIRED="oppsettfila er endret utenom GuToChat og må kontrolleres")),
    "en": dict(title="Station and call sign",
               explain="The call sign is the suggestion in the emergency templates and the APRS-IS login (receive only, "
                       "no passcode). It is stored in this machine's setup.",
               callsign="Call sign (no SSID):", login="APRS-IS login (call sign, optionally -SSID):",
               save="Save",
               confirm_title="Save call sign",
               confirm="Save the call sign {call} and the APRS-IS login {login}?\n\nThe Field services stop and start again "
                       "(the radio is away for a few seconds), and the system will request administrator authentication.",
               same="Nothing has changed. Nothing to save.",
               saving="Saving …",
               saved="Saved: {call}, APRS-IS login {login}. The emergency templates use the new call sign now.",
               saved_restart="Saved: {call}, APRS-IS login {login}. APRS-IS is already switched on in this session, "
                             "so the new login is used after the next start of GuToChat.",
               failed="Not saved: {reason}.",
               reasons=dict(CALLSIGN_NOT_CONFIGURED="call sign missing", CALLSIGN_PLACEHOLDER="N0CALL is not a call sign",
                            CALLSIGN_INVALID="invalid call sign (no SSID, e.g. LA1ABC)",
                            LOGIN_NOT_THIS_CALLSIGN="the login must be the call sign, optionally with -SSID",
                            LOGIN_SSID_INVALID="invalid SSID in the login (1–2 letters or digits)",
                            CANCELLED="cancelled", NOT_AUTHORISED="administrator authentication was not given",
                            ADMIN_JOB_RUNNING="another setup job is running, try again shortly",
                            REGISTRATION_MISSING="the Field is not installed on this computer",
                            STATION_CHANGE_FAILED_RESTORED="the services did not start; the previous setup was put back and started",
                            STATION_CHANGE_FAILED_RESTORE_NOT_STARTED="the services did not start, not even with the previous setup; "
                                                                      "run “GuToChat Setup” and choose Resume",
                            CORE_CONFIGURATION_REVIEW_REQUIRED="the setup file was changed outside GuToChat and must be checked")),
}


class FieldStationBox:
    def __init__(self, parent, app, tk, ttk, *, language="nb", save=None, confirm=None):
        self.app = app
        self.t = TEXT["en" if language == "en" else "nb"]
        self.save_call = save or fs.save
        if confirm is None:
            from tkinter import messagebox
            confirm = lambda title, text: messagebox.askyesno(title, text, parent=self.frame)
        self.confirm = confirm
        self.results, self.busy, self.poll_id, self.pending = queue.Queue(), False, None, None
        current = fs.read_station(app.config)
        t = self.t
        self.frame = ttk.LabelFrame(parent, text=t["title"], padding=10)
        ttk.Label(self.frame, text=t["explain"], wraplength=1000).grid(row=0, column=0, columnspan=3, sticky="w",
                                                                       pady=(0, 6))
        self.vars = {}
        for column, key in enumerate(("callsign", "login")):
            ttk.Label(self.frame, text=t[key]).grid(row=1, column=column, sticky="w", padx=(0, 12))
            self.vars[key] = tk.StringVar(self.frame, value=current[key])
            ttk.Entry(self.frame, textvariable=self.vars[key], width=14 if key == "callsign" else 18).grid(
                row=2, column=column, sticky="w", padx=(0, 12))
        self.save_button = ttk.Button(self.frame, text=t["save"], command=self.save)
        self.save_button.grid(row=2, column=2, sticky="w")
        self.status = ttk.Label(self.frame, text="", wraplength=1000)
        self.status.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.previous_call = current["callsign"]
        self.vars["callsign"].trace_add("write", lambda *_args: self.follow())

    def follow(self):
        """Let the login follow the call sign while it is empty or belongs to the previous call sign."""
        call = self.vars["callsign"].get().strip().upper()
        login = self.vars["login"].get().strip().upper()
        if not login or login.partition("-")[0] == self.previous_call:
            self.vars["login"].set(fs.follow_login(login, call) if call else "")
        self.previous_call = call

    def _reason(self, code):
        return self.t["reasons"].get(code, code)

    def save(self):
        if self.busy:
            return "busy"
        try:
            call, login = fs.parse_station(self.vars["callsign"].get(), self.vars["login"].get())
        except fs.FieldStationError as error:
            self.status.configure(text=self.t["failed"].format(reason=self._reason(str(error))))
            return None
        current = fs.read_station(self.app.config)
        if (call, login) == (current["callsign"], current["login"]):
            self.status.configure(text=self.t["same"])
            return "same"
        if not self.confirm(self.t["confirm_title"], self.t["confirm"].format(call=call, login=login)):
            return "declined"
        self.busy, self.pending = True, (call, login)
        self.save_button.state(["disabled"])
        self.status.configure(text=self.t["saving"])

        def target():
            try:
                self.results.put(self.save_call(call, login))
            except Exception as error:            # a worker never raises into Tk
                self.results.put(dict(ok=False, reason=type(error).__name__))
        threading.Thread(target=target, daemon=True).start()
        if self.poll_id is None:
            self.poll_id = self.frame.after(50, self.poll)
        return "saving"

    def poll(self):
        self.poll_id = None
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.poll_id = self.frame.after(50, self.poll)
            return
        self._done(result)

    def _done(self, result):
        self.busy = False
        self.save_button.state(["!disabled"])
        call, login = self.pending
        if not result.get("ok"):
            self.status.configure(text=self.t["failed"].format(reason=self._reason(str(result.get("reason")))))
            return
        restart = fs.take_into_use(self.app, call, login)
        self.vars["callsign"].set(call)
        self.vars["login"].set(login)
        if result.get("state") == "UNCHANGED":
            self.status.configure(text=self.t["same"])
        else:
            self.status.configure(text=self.t["saved_restart" if restart else "saved"].format(call=call, login=login))


def add_station_section(panel, app, tk=None, ttk=None, **kwargs):
    """Put the box first in the setup panel."""
    if tk is None or ttk is None:
        import tkinter as tk
        from tkinter import ttk
    box = FieldStationBox(panel, app, tk, ttk, language=getattr(app, "ui_language", "nb"), **kwargs)
    first = panel.pack_slaves()
    if first:
        box.frame.pack(fill="x", pady=(0, 12), before=first[0])
    else:
        box.frame.pack(fill="x", pady=(0, 12))
    app.station_box = box
    return box
