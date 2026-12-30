"""GuToChat 2.5.0: switch APRS-IS receive, iGate or map publication on Base from a Terminal window.

Runs as the logged-in user. It shows what will happen and the exact command, asks for the values the command needs
(with the stored ones as suggestions), and then runs `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py ...` in the
same Terminal. sudo, the APRS-IS passcode and the MQTT login are asked for by sudo and admin.py themselves; this
program never sees them. Only non-secret values (login call sign, route, broker, port, root topic) are passed on.

    /usr/bin/python3 -I /usr/lib/gutochat/terminal_switch.py base {aprs-is|igate|map-pub|lora-aprs} {on|off|ask} [--lang nb|en]
"""
import json, os, shlex, stat, subprocess, sys

ADMIN = ("/usr/bin/sudo", "/usr/bin/python3", "-I", "/usr/lib/gutochat/admin.py")
CONFIG = "/etc/gutochat/base"
FILES = {"aprs-is": "aprs-is.json", "igate": "aprs-igate.json", "map-pub": "map-publication-binding-v1.json",
         "lora-aprs": "lora-aprs.json"}  # LORA260 L3b
KINDS = ("aprs-is", "igate", "map-pub", "lora-aprs")
ACTIONS = ("on", "off", "ask")

TEXT = {
    "nb": {
        "aprs-is": "APRS-IS-mottak", "igate": "iGate", "map-pub": "Kartpublisering", "lora-aprs": "LoRa APRS",
        "title": "GuToChat – {name} på Base",
        "not_base": "Dette må kjøres på Base (fant ikke {path}).",
        "ask": "Slå {name} på eller av? [p = på, a = av]: ",
        "turn_on": "{name} slås PÅ.", "turn_off": "{name} slås AV.",
        "suggest": "Trykk Enter for å beholde forslaget i [klammer].",
        "login": "Innlogging (kallesignal, eventuelt med -SSID)",
        "route": "Meshtastic-rute (for eksempel mesh868)", "broker": "MQTT-megler", "port": "MQTT-port",
        "topic": "Rotemne",
        "required": "Dette feltet må fylles ut.", "bad": "Ugyldige tegn. Prøv igjen.",
        "secrets": "sudo spør etter passordet ditt. Første gang spør kommandoen også etter passkoden eller MQTT-innloggingen.\nDe vises ikke mens du skriver.",
        "command": "Kommandoen som kjøres:",
        "confirm": "Fortsette? [J/n]: ", "cancelled": "Avbrutt. Ingenting er endret.",
        "ok": "Ferdig. Base-vinduet viser ny status innen 2 minutter.",
        "failed": "Kommandoen stoppet (kode {code}). Grunnen står i meldingen over.",
        "close": "Trykk Enter for å lukke.",
        "needs_aprs_is": "iGate krever at APRS-IS-mottak er PÅ. Slå på APRS-IS-mottak først (knappen APRS-IS i Systemstatus). Ingenting er endret.",
        "hint_igate": "iGate krever at APRS-IS-mottak og SDR er PÅ og at kallesignalet i Oppsett er stasjonens eget.",
        "hint_aprs-is": "Innloggingen er stasjonens kallesignal, eventuelt med -SSID (for eksempel LA1ABC-10). Stasjonen må ha posisjon og radius i Oppsett.",
        "hint_map-pub": "Kartpublisering krever en registrert Meshtastic-radio med MQTT og proxy til klient slått på.",
        "hint_lora-aprs": "LoRa APRS krever at LoRa APRS-radioen (CA2RXU iGate-fastvare, KISS over USB på, sending av) står i Base. Står flere ledige USB-enheter i, kjør admin.py lora-aprs base on <usb-port> (for eksempel 1-1.3.1).",
        "yes": ("", "j", "ja", "y", "yes"), "on": ("p", "på", "pa", "on"), "off": ("a", "av", "off"),
    },
    "en": {
        "aprs-is": "APRS-IS receive", "igate": "iGate", "map-pub": "Map publication", "lora-aprs": "LoRa APRS",
        "title": "GuToChat – {name} on Base",
        "not_base": "This must be run on Base ({path} not found).",
        "ask": "Turn {name} on or off? [1 = on, 0 = off]: ",
        "turn_on": "{name} is turned ON.", "turn_off": "{name} is turned OFF.",
        "suggest": "Press Enter to keep the suggestion in [brackets].",
        "login": "Login (call sign, optionally with -SSID)",
        "route": "Meshtastic route (for example mesh868)", "broker": "MQTT broker", "port": "MQTT port",
        "topic": "Root topic",
        "required": "This field is required.", "bad": "Invalid characters. Try again.",
        "secrets": "sudo asks for your password. The first time, the command also asks for the passcode or the MQTT login.\nThey are not shown while you type.",
        "command": "Command to run:",
        "confirm": "Continue? [Y/n]: ", "cancelled": "Cancelled. Nothing was changed.",
        "ok": "Done. The Base window shows the new state within 2 minutes.",
        "failed": "The command stopped (code {code}). The reason is in the message above.",
        "close": "Press Enter to close.",
        "needs_aprs_is": "iGate needs APRS-IS receive to be ON. Turn APRS-IS receive on first (the APRS-IS button in System status). Nothing was changed.",
        "hint_igate": "iGate needs APRS-IS receive and the SDR to be ON, and the call sign in Setup to be the station's own.",
        "hint_aprs-is": "The login is the station's call sign, optionally with -SSID (for example LA1ABC-10). The station needs a position and radius in Setup.",
        "hint_map-pub": "Map publication needs a registered Meshtastic radio with MQTT and proxy to client turned on.",
        "hint_lora-aprs": "LoRa APRS needs the LoRa APRS radio (CA2RXU iGate firmware, KISS over USB on, sending off) plugged into Base. With several free USB devices plugged in, run admin.py lora-aprs base on <usb-port> (for example 1-1.3.1).",
        "yes": ("", "y", "yes", "j", "ja"), "on": ("1", "on", "p", "på"), "off": ("0", "off", "a", "av"),
    },
}


def language(argv_lang, environ):
    if argv_lang in TEXT:
        return argv_lang
    loc = str(environ.get("LC_ALL") or environ.get("LC_MESSAGES") or environ.get("LANG") or "")
    return "nb" if loc[:2] in ("nb", "no", "nn") else "en"


def read_public(name, config=CONFIG):
    """A stored, non-secret choice file: only a root-owned regular file nobody else can write. None otherwise."""
    path = os.path.join(config, name)
    try:
        meta = os.lstat(path)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022 or meta.st_size > 65536:
            return None
        with open(path, "rb") as f:
            data = json.loads(f.read())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def clean(value):
    text = value.strip()
    if not text or not all(ch.isprintable() for ch in text):
        return None
    return text


def prompt(t, label, default, ask):
    while True:
        shown = f"{t[label]} [{default}]: " if default else f"{t[label]}: "
        raw = ask(shown)
        if not raw.strip() and default:
            return str(default)
        value = clean(raw)
        if value is not None:
            return value
        print(t["required"] if not raw.strip() else t["bad"])


def build(kind, action, t, ask, config=CONFIG):
    """The admin.py arguments (after `admin.py`) for this choice."""
    if action == "off":
        return [kind, "base", "off"]
    if kind in ("igate", "lora-aprs"):  # LORA260 L3b: lora-aprs asks for nothing
        return [kind, "base", "on"]
    print(t["suggest"])
    if kind == "aprs-is":
        stored = read_public(FILES["aprs-is"], config) or {}
        login = stored.get("login") if isinstance(stored.get("login"), str) else ""
        return [kind, "base", "on", "".join(prompt(t, "login", login, ask).split()).upper()]  # b4: no spaces
    stored = read_public(FILES["map-pub"], config) or {}
    values = []
    for label, key in (("route", "network"), ("broker", "mqtt_broker"), ("port", "mqtt_port"), ("topic", "mqtt_root_topic")):
        default = stored.get(key)
        values.append(prompt(t, label, "" if default is None else str(default), ask))
    return [kind, "base", "on", *values]


class _Stop(Exception):
    """APRSRX259 b4: stop before the command, with the reason already printed."""


def main(argv=None, *, ask=input, run=subprocess.run, environ=os.environ, config=CONFIG):
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = None
    if len(argv) >= 2 and argv[-2] == "--lang":
        lang = argv[-1]
        argv = argv[:-2]
    t = TEXT[language(lang, environ)]
    if len(argv) != 3 or argv[0] != "base" or argv[1] not in KINDS or argv[2] not in ACTIONS:
        print(__doc__.strip().splitlines()[-1].strip())
        return 2
    kind, action = argv[1], argv[2]
    name = t[kind]
    print(t["title"].format(name=name))
    print()
    code = 1
    try:
        if not os.path.isdir(config):
            print(t["not_base"].format(path=config))
        else:
            while action == "ask":
                answer = ask(t["ask"].format(name=name)).strip().lower()
                action = "on" if answer in t["on"] else "off" if answer in t["off"] else "ask"
            print(t["turn_on" if action == "on" else "turn_off"].format(name=name))
            if kind == "igate" and action == "on" and not os.path.lexists(os.path.join(config, FILES["aprs-is"])):
                print(t["needs_aprs_is"])  # APRSRX259 b4: say it before sudo
                raise _Stop()
            args = build(kind, action, t, ask, config)
            command = [*ADMIN, *args]
            print()
            print(t["command"])
            print("  " + shlex.join(command))
            print()
            print(t["secrets"])
            if ask(t["confirm"]).strip().lower() not in t["yes"]:
                print(t["cancelled"])
                code = 0
            else:
                code = run(command, check=False).returncode
                print()
                print(t["ok"] if code == 0 else t["failed"].format(code=code))
                if code != 0 and action == "on":
                    print(t["hint_" + kind])  # APRSRX259 b4
    except _Stop:
        code = 1
    except (EOFError, KeyboardInterrupt):
        print()
        print(t["cancelled"])
        code = 130
    try:
        ask(t["close"])
    except (EOFError, KeyboardInterrupt):
        pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
