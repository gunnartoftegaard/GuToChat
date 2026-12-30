#!/usr/bin/env python3
"""GuToChat 2.6.0 (L1): LoRa APRS receive adapter for a radio with CA2RXU LoRa APRS iGate firmware (KISS over USB).

Receive only. The serial port is opened read-only with DTR and RTS low and is never written to; the radio's own
transmitter is switched off in its firmware (lora.txActive false). Opening the port restarts the radio once (about
10 s), so the port is kept open for as long as the adapter runs.

Input: KISS frames (FEND cmd data FEND) with AX.25 UI frames; the firmware has already removed the LoRa APRS prefix
3c ff 01. Text outside frames (boot and debug lines) is counted and dropped. Output: one A2 event per frame as a
JSON line on stdout, for aprs_a2_client.py, with network "lora_aprs_rf". Nothing else is printed on stdout. The info
field (it may hold a position) is never written to the journal.

Run: python3 lora_aprs_kiss.py --port /dev/serial/by-path/... [--baud 115200]
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

FEND, FESC, TFEND, TFESC = 0xC0, 0xDB, 0xDC, 0xDD
MAX_FRAME = 400          # bytes inside a KISS frame; LoRa APRS payloads are at most 255
MAX_TEXT = 512           # longest text line kept before it is dropped
MAX_DIGIS = 8
SCHEMA = "gutchat.aprs.rx.v1"
NETWORK = "lora_aprs_rf"
DECODER = {"name": "ca2rxu-kiss", "version_contract": "kiss-ax25-ui-v1"}
CALL = re.compile(r"[A-Z0-9]{1,6}")


class Ax25Error(ValueError):
    """The frame is not a usable AX.25 UI frame."""


class KissDecoder:
    """Bytes in, ("frame", cmd, data) and ("text", line) out. Keeps no more than one frame and one text line."""

    def __init__(self):
        self.state = "text"         # "text" between frames, "gap" right after a FEND, "frame" inside one
        self.esc = False
        self.buf = bytearray()
        self.text = bytearray()
        self.dropped = 0            # frames dropped because they were too long or had a bad escape

    def feed(self, data):
        out = []
        for x in data:
            if self.state == "text":
                if x == FEND:
                    self._flush_text(out)
                    self.state = "gap"
                elif x == 0x0A:
                    self._flush_text(out)
                elif len(self.text) < MAX_TEXT:
                    self.text.append(x)
                continue
            if self.state == "gap":                       # after a FEND: another FEND, a command byte, or text
                if x == FEND:
                    continue
                if x <= 0x0F:                               # KISS command byte (port 0); text never starts with one
                    self.state, self.esc, self.buf = "frame", False, bytearray([x])
                else:
                    self.state = "text"
                    self.text.append(x)
                continue
            if x == FEND:                                   # end of frame; it may also open the next one
                if self.buf is not None and not self.esc and len(self.buf) > 1:
                    out.append(("frame", self.buf[0], bytes(self.buf[1:])))
                elif self.buf is None or self.esc:
                    self.dropped += 1
                self.state, self.esc, self.buf = "gap", False, bytearray()
                continue
            if self.buf is None:
                continue                                    # inside a frame that is already dropped
            if self.esc:
                self.esc = False
                if x == TFEND:
                    self.buf.append(FEND)
                elif x == TFESC:
                    self.buf.append(FESC)
                else:
                    self.buf = None
                    continue
            elif x == FESC:
                self.esc = True
                continue
            else:
                self.buf.append(x)
            if len(self.buf) > MAX_FRAME + 1:
                self.buf = None
        return out

    def _flush_text(self, out):
        line = bytes(self.text).strip()
        self.text = bytearray()
        if line:
            out.append(("text", line.decode("ascii", "replace")))


def _address(raw):
    if len(raw) != 7 or any(b & 0x01 for b in raw[:6]):
        raise Ax25Error("address")
    name = bytes(b >> 1 for b in raw[:6]).decode("ascii", "replace").rstrip(" ")
    if not CALL.fullmatch(name):
        raise Ax25Error("callsign")
    ssid = (raw[6] >> 1) & 0x0F
    return (f"{name}-{ssid}" if ssid else name), bool(raw[6] & 0x80), bool(raw[6] & 0x01)


def ax25_to_tnc2(frame):
    """AX.25 UI frame -> (source, destination, [path], information text, TNC2 line)."""
    addrs, i, last = [], 0, False
    while not last:
        if i + 7 > len(frame):
            raise Ax25Error("short")
        call, heard, last = _address(frame[i:i + 7])
        addrs.append((call, heard))
        i += 7
        if len(addrs) > 2 + MAX_DIGIS:
            raise Ax25Error("path")
    if len(addrs) < 2:
        raise Ax25Error("short")
    if frame[i:i + 2] != b"\x03\xf0":
        raise Ax25Error("not UI")
    info = frame[i + 2:]
    if not info:
        raise Ax25Error("empty")
    try:
        text = info.decode("utf-8")
    except UnicodeDecodeError:
        text = info.decode("latin-1")
    text = text.rstrip("\r\n")
    if not text or "\r" in text or "\n" in text or "\x00" in text:
        raise Ax25Error("info")
    destination, source = addrs[0][0], addrs[1][0]
    path = [c + ("*" if h else "") for c, h in addrs[2:]]
    head = source + ">" + destination + ("," + ",".join(path) if path else "")
    return source, destination, path, text, head + ":" + text


def event(frame, received_at):
    source, destination, path, information, raw = ax25_to_tnc2(frame)
    return {"schema": SCHEMA, "received_at": received_at, "network": NETWORK, "direction": "rx",
            "source": source, "destination": destination, "path": path, "information": information,
            "decoder": dict(DECODER), "raw_tnc2": raw}


def now_utc_iso():
    return datetime.now(timezone.utc).isoformat()


def open_port(path, baud=115200):
    """Read-only, raw, no modem control changes on close; DTR and RTS low so the ESP32 runs (not reset/boot mode)."""
    import fcntl
    import termios
    import struct
    fd = os.open(path, os.O_RDONLY | os.O_NOCTTY)
    try:
        attrs = termios.tcgetattr(fd)
        speed = getattr(termios, f"B{int(baud)}")
        attrs[0] = 0                                         # iflag: raw
        attrs[1] = 0                                         # oflag
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL   # no HUPCL: closing does not drop DTR again
        attrs[3] = 0                                         # lflag: no echo, no canonical mode
        attrs[4] = attrs[5] = speed
        attrs[6][termios.VMIN] = 1
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        lines = struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS)
        try:
            fcntl.ioctl(fd, termios.TIOCMBIC, lines)
        except OSError as exc:
            if exc.errno not in (errno.ENOTTY, errno.EINVAL):    # a pseudo terminal (tests) has no modem lines
                raise
    except Exception:
        os.close(fd)
        raise
    return fd


def run(read, write, log, clock=now_utc_iso):
    """Read chunks until read() returns b"" (port gone): one JSON line per good frame. Returns the counters."""
    decoder = KissDecoder()
    counts = {"frames": 0, "events": 0, "rejected": 0, "text": 0}
    while True:
        data = read()
        if not data:
            break
        for kind, *rest in decoder.feed(data):
            if kind == "text":
                counts["text"] += 1
                if counts["text"] == 1 or rest[0].startswith("Starting Station"):
                    log("LORA_APRS_RADIO_TEXT " + rest[0][:80])
                continue
            cmd, frame = rest
            counts["frames"] += 1
            if cmd & 0x0F != 0x00:                           # only data frames carry packets
                counts["rejected"] += 1
                continue
            try:
                ev = event(frame, clock())
            except Ax25Error as exc:
                counts["rejected"] += 1
                log(f"LORA_APRS_FRAME_REJECTED reason={exc} len={len(frame)}")
                continue
            write(json.dumps(ev, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
            counts["events"] += 1
            log(f"LORA_APRS_RX from={ev['source']} len={len(frame)}")
    counts["dropped"] = decoder.dropped
    return counts


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--port", required=True)
    p.add_argument("--baud", type=int, default=115200)
    a = p.parse_args(argv)
    log = lambda text: print(text, file=sys.stderr, flush=True)
    try:
        fd = open_port(a.port, a.baud)
    except OSError as exc:
        log(f"LORA_APRS_PORT_UNAVAILABLE errno={exc.errno}")
        return 2
    log("LORA_APRS_PORT_OPEN receive_only=1")

    def read():
        try:
            return os.read(fd, 4096)
        except OSError:
            return b""

    def write(line):
        sys.stdout.write(line)
        sys.stdout.flush()

    counts = run(read, write, log)
    log("LORA_APRS_PORT_CLOSED " + " ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 3                                                 # the port went away: systemd restarts the adapter


if __name__ == "__main__":
    sys.exit(main())
