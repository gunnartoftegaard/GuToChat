"""MESHCORE253 F3+F4: adapter for one MeshCore radio with companion firmware over USB.

- Connects with the meshcore library from /usr/lib/gutochat-meshcore-driver (asyncio, serial 115200).
- The registered USB identity is checked before every connection and every 30 s while connected; at the same time
  a local device query (no radio traffic) shows that the radio still answers.
- Waiting messages are fetched one by one at the start and after every «messages waiting» from the radio.
- Received direct and channel messages are stored as messages of this network (route), through the
  same BridgeStore the Meshtastic adapter uses, so the window and Field sync read them the same way.
- Local JSON API on 127.0.0.1 (one request per line): status, nodes, send, advert.
- F4: send stores the message as sent and hands it to the radio: on the registered channel only, or as a direct
  message to a known contact, which the receiving node confirms (ACK); without ACK in time it is marked not
  confirmed. At most one transmission per MIN_SEND_SECONDS (airtime), text at most TEXT_LIMIT bytes.
  advert announces this node once (zero hop unless flood is asked), at most once per ADVERT_SECONDS.
- Never changes the radio's settings: after the connection only the commands in ALLOWED_COMMANDS are reachable
  (GuardedCommands). Channel keys are not kept. One radio command at a time (lock).
"""
from __future__ import annotations

import asyncio
import math
import hashlib
import json
import logging
import signal
import time
from pathlib import Path
from typing import Any, Callable

LOG = logging.getLogger("meshcore_adapter")
ALLOWED_COMMANDS = frozenset({"send_device_query", "get_contacts", "get_msg", "send_msg", "send_chan_msg", "send_advert"})
TEXT_LIMIT = 133          # bytes (UTF-8) of one MeshCore text message; on a channel the radio adds «name: »
MIN_SEND_SECONDS = 5      # airtime: at most one message per 5 s from this adapter
ADVERT_SECONDS = 60
ACK_MIN_SECONDS = 20
ACK_MAX_SECONDS = 120
RETRY_SECONDS = 5
IDENTITY_SECONDS = 30
MAX_REQUEST = 1024 * 1024
BROADCAST_NUM = 0xFFFFFFFF
SEEN_LIMIT = 4096
DRAIN_LIMIT = 500
FRESH_SECONDS = 300.0     # same window as Meshtastic receive_health
POSITION_BATCH = 8         # F6 b5: at most 8 position writes in a row, so another writer waits well under 0.5 s on a Pi
POSITION_PAUSE = 1.0       # seconds between two such groups (the rest follows in the next pass)
EARLIEST_ADVERT = 1577836800  # 2020-01-01: an older advert time means the sender has no clock; its position is not dated


class GuardedCommands:
    """Only local read commands of the radio are reachable; anything else raises (the wrapped object too)."""
    __slots__ = ("_get",)

    def __init__(self, commands: Any) -> None:
        def get(name: str) -> Any:
            return getattr(commands, name)
        object.__setattr__(self, "_get", get)

    def __getattribute__(self, name: str) -> Any:
        if name not in ALLOWED_COMMANDS:
            raise PermissionError("MESHCORE_COMMAND_NOT_ALLOWED: " + name)
        return object.__getattribute__(self, "_get")(name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise PermissionError("MESHCORE_COMMAND_NOT_ALLOWED")


def node_num(prefix_hex: str) -> int:
    """A stable 32-bit number from a public-key prefix (never 0 or the broadcast number)."""
    value = int(str(prefix_hex)[:8].ljust(8, "0"), 16)
    return value if value not in (0, BROADCAST_NUM) else 1


def name_num(name: str) -> int:
    return node_num(hashlib.sha256(name.encode("utf-8")).hexdigest())


def map_position(contact: Any, now: float) -> dict[str, Any] | None:
    """F5: the advertised position of a contact for the map, or None (no position, 0/0, or no usable advert time)."""
    if not isinstance(contact, dict):
        return None
    lat, lon, heard = contact.get("adv_lat"), contact.get("adv_lon"), contact.get("last_advert")
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon, heard))
    if not numbers or not all(math.isfinite(v) for v in (lat, lon)):
        return None
    if abs(lat) > 90 or abs(lon) > 180 or (lat == 0 and lon == 0):
        return None
    if not EARLIEST_ADVERT <= heard <= now + 300:
        return None
    return {"latitude": float(lat), "longitude": float(lon), "time": int(heard)}


def message_uid(uid_prefix: str, *parts: Any) -> str:
    digest = hashlib.sha256(json.dumps([str(p) for p in parts], ensure_ascii=False).encode("utf-8")).hexdigest()
    return f"{uid_prefix}-{digest[:24]}"


make_uid = message_uid  # S3: send() has a keyword of the same name


def split_channel_text(text: str) -> tuple[str, str]:
    """MeshCore channel text is «Name: message»; the name is the sender's own advert name."""
    head, sep, rest = text.partition(": ")
    if sep and 0 < len(head) <= 32 and "\n" not in head:
        return head, rest
    return "", text


class MeshCoreAdapter:
    def __init__(self, config: dict[str, Any], store: Any, connect: Callable[[str], Any],
                 identity_check: Callable[[], Any], clock: Callable[[], float] = time.time,
                 positions: Any = None) -> None:
        mc = config["meshcore"]
        self.route_key = str(mc["route_key"])
        self.serial_port = str(mc["serial_port"])
        self.api_host = str(mc["api_host"])
        self.api_port = int(mc["api_port"])
        self.channel_index = int(mc["channel_index"])
        self.network_name = str(mc["network_name"])
        self.uid_prefix = str(mc["uid_prefix"])
        self.store = store
        self.connect = connect
        self.identity_check = identity_check
        self.clock = clock
        self.online = False
        self.local: dict[str, Any] = {}
        self.device: dict[str, Any] = {}
        self.contacts: dict[str, dict[str, Any]] = {}
        self.counts = {"direct": 0, "channel": 0, "other_channel": 0, "stored": 0}
        self.last_rx = ""
        self.last_error = ""
        self.connections = 0
        self.seen: dict[str, None] = {}  # recent message ids (in order), so a repeated frame is stored once
        self.mc: Any = None
        self.lock: asyncio.Lock | None = None
        self.pending: dict[str, dict[str, Any]] = {}  # expected ACK code -> message uid, deadline
        self.acks: list[str] = []
        self.contacts_dirty = False
        self.last_send = -1e9
        self.last_advert = -1e9
        self.last_tx = ""
        self.last_answer: float | None = None  # clock() of the last answer from the radio (F5)
        self.positions = positions  # F5: PositionStore for the map (None in tests that do not need it)
        self.position_seen: dict[str, tuple[Any, ...]] = {}
        self.positions_more = False   # F6 b5: positions left for the next pass
        self.positions_next = 0.0
        self.counts.update(sent_channel=0, sent_direct=0, confirmed=0, not_confirmed=0, positions=0)
        self.loop: asyncio.AbstractEventLoop | None = None  # MCSYNC S3: the gateway thread sends through this loop
        self.gateway_done: list[tuple[str, bool, str, str, str]] = []  # S3: (request id, confirmed, status, ack code, uid)
        self.on_gateway_settled: Callable[[str, bool, str, str], Any] | None = None

    # ------------------------------------------------------------------ messages
    def local_num(self) -> int:
        return node_num(self.local.get("public_key", "")) if self.local.get("public_key") else 0

    def contact_name(self, prefix: str) -> str:
        for key, contact in self.contacts.items():
            if str(key).startswith(prefix):
                return str(contact.get("adv_name") or prefix)
        return prefix

    def store_direct(self, payload: dict[str, Any]) -> int | None:
        prefix = str(payload.get("pubkey_prefix", ""))
        text = str(payload.get("text", ""))
        if not prefix or payload.get("txt_type", 0) not in (0, 2):
            return None
        self.counts["direct"] += 1
        uid = message_uid(self.uid_prefix, "direct", prefix, payload.get("sender_timestamp"), text)
        return self._store(uid, node_num(prefix), self.local_num(), self.contact_name(prefix),
                           self.local.get("name", ""), text, payload.get("SNR"), self.channel_index)

    def store_channel(self, payload: dict[str, Any]) -> int | None:
        index = payload.get("channel_idx")
        if index != self.channel_index:
            # Only the channel chosen at registration belongs to this network.
            self.counts["other_channel"] += 1
            return None
        text = str(payload.get("text", ""))
        name, body = split_channel_text(text)
        self.counts["channel"] += 1
        uid = message_uid(self.uid_prefix, "channel", index, payload.get("sender_timestamp"), text)
        return self._store(uid, name_num(name or "?"), BROADCAST_NUM, name or "?", self.network_name,
                           body, payload.get("SNR"), int(index))

    def _store(self, uid: str, source: int, destination: int, source_label: str, destination_label: str,
               text: str, snr: Any, channel: int) -> int | None:
        if uid in self.seen:
            self.counts["repeated"] = self.counts.get("repeated", 0) + 1
            return None
        message_id = self.store.add_meshtastic(
            message_uid=uid, direction="received", source=source, destination=destination,
            source_label=source_label, destination_label=destination_label, text=text,
            packet_rssi=None, snr=float(snr) if isinstance(snr, (int, float)) else None, channel=channel,
            status=f"Mottatt ({self.network_name})", network=self.network_name, route=self.route_key)
        self.counts["stored"] += 1
        self.seen[uid] = None
        while len(self.seen) > SEEN_LIMIT:
            del self.seen[next(iter(self.seen))]
        self.last_rx = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.clock()))
        return message_id

    # ------------------------------------------------------------------ API
    def status(self) -> dict[str, Any]:
        return {
            "online": self.online, "kind": "meshcore_usb", "route_key": self.route_key,
            "network_name": self.network_name, "serial_port": self.serial_port,
            "channel_index": self.channel_index, "local_num": self.local_num(),
            "local_id": str(self.local.get("public_key", ""))[:12], "local_name": self.local.get("name", ""),
            "firmware": self.device.get("ver", ""), "model": self.device.get("model", ""),
            "radio": {k: self.local.get(k) for k in ("radio_freq", "radio_bw", "radio_sf", "radio_cr")},
            "node_count": len(self.contacts), "counts": dict(self.counts), "last_rx": self.last_rx,
            "last_error": self.last_error, "connections": self.connections, "sending": True,
            "last_tx": self.last_tx, "pending_acks": len(self.pending), "text_limit": TEXT_LIMIT,
            "receive_health": self.receive_health(),
        }

    def receive_health(self) -> dict[str, Any]:
        """Same schema as Meshtastic; evidence is the radio's answers (heartbeat, messages), not passive frames."""
        age = None if self.last_answer is None else max(0.0, self.clock() - self.last_answer)
        if not self.online:
            state = "DISCONNECTED"
        elif age is None:
            state = "NO_OBSERVATION"
        elif age <= FRESH_SECONDS:
            state = "RECENT_RECEPTION"
        else:
            state = "NO_RECENT_DATA"
        return {"schema": "gutochat.mesh.receive_health.v1", "state": state, "last_frame_age_seconds": age,
                "fresh_window_seconds": FRESH_SECONDS, "passive_only": False, "evidence": "radio_answers"}

    def nodes(self) -> list[dict[str, Any]]:
        return [{"id": str(key)[:12], "num": node_num(str(key)), "name": str(c.get("adv_name", "")),
                 "type": c.get("type"), "latitude": c.get("adv_lat"), "longitude": c.get("adv_lon"),
                 "last_advert": c.get("last_advert")} for key, c in sorted(self.contacts.items())]

    async def answer(self, request: Any) -> dict[str, Any]:
        command = request.get("command") if isinstance(request, dict) else None
        if command == "status":
            return {"ok": True, "status": self.status()}
        if command == "nodes":
            return {"ok": True, "nodes": self.nodes()}
        if command == "send":
            return await self.send(request)
        if command == "advert":
            return await self.advert(request)
        return {"ok": False, "error": "Ukjent kommando"}

    # ------------------------------------------------------------------ sending (F4)
    def find_contact(self, destination: str) -> tuple[str, dict[str, Any]]:
        prefix = destination.lower()
        if len(prefix) < 12 or any(c not in "0123456789abcdef" for c in prefix):
            raise ValueError("MESHCORE_DESTINATION_INVALID")
        found = [(k, c) for k, c in self.contacts.items() if str(k).lower().startswith(prefix)]
        if not found:
            raise ValueError("MESHCORE_CONTACT_UNKNOWN")
        if len(found) > 1:
            raise ValueError("MESHCORE_CONTACT_AMBIGUOUS")
        return str(found[0][0]).lower(), found[0][1]

    def check_text(self, text: Any, channel: bool) -> str:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("MESHCORE_TEXT_EMPTY")
        limit = TEXT_LIMIT - (len(str(self.local.get("name", "")).encode("utf-8")) + 2 if channel else 0)
        if len(text.encode("utf-8")) > limit:
            raise ValueError(f"MESHCORE_TEXT_TOO_LONG: {limit}")
        if "\0" in text:
            raise ValueError("MESHCORE_TEXT_INVALID")
        return text

    async def send(self, request: dict[str, Any], *, message_uid: str | None = None, gateway_request_id: str = "",
                   source_label: str | None = None) -> dict[str, Any]:
        """The keyword arguments are only for the gateway (MCSYNC S3): the queued message keeps its own uid and
        request id, so Base and Field see one message. The local API never passes them."""
        from meshcore import EventType
        destination = request.get("destination")
        channel = destination in (None, "", "^all", BROADCAST_NUM)
        try:
            text = self.check_text(request.get("text"), channel)
            if channel:
                index = request.get("channel_index", self.channel_index)
                if index != self.channel_index:
                    raise ValueError("MESHCORE_CHANNEL_NOT_ALLOWED")
            else:
                if not isinstance(destination, str):
                    raise ValueError("MESHCORE_DESTINATION_INVALID")
                key, contact = self.find_contact(destination)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        mc, lock = self.mc, self.lock
        if not self.online or mc is None or lock is None:
            return {"ok": False, "error": "MESHCORE_OFFLINE"}
        async with lock:
            now = self.clock()
            if now - self.last_send < MIN_SEND_SECONDS:
                return {"ok": False, "error": "MESHCORE_SEND_TOO_FAST"}
            stamp = int(now)
            if channel:
                result = await mc.commands.send_chan_msg(self.channel_index, text, stamp)
            else:
                result = await mc.commands.send_msg(key, text, stamp)
            self.last_send = now
        if result.type == EventType.ERROR:
            reason = result.payload.get("reason", "") if isinstance(result.payload, dict) else ""
            self.last_error = "MESHCORE_SEND_FAILED: " + str(reason)
            return {"ok": False, "error": self.last_error}
        self.last_tx = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now))
        if channel:
            self.counts["sent_channel"] += 1
            uid = message_uid or make_uid(self.uid_prefix, "sent-channel", self.channel_index, stamp, text)
            fields = dict(destination=BROADCAST_NUM, destination_label=self.network_name, status=f"Overlevert til {self.network_name}")
            code = ""
        else:
            self.counts["sent_direct"] += 1
            uid = message_uid or make_uid(self.uid_prefix, "sent-direct", key[:12], stamp, text)
            fields = dict(destination=node_num(key), destination_label=str(contact.get("adv_name") or key[:12]), status="Venter på mottakernode")
            payload = result.payload if isinstance(result.payload, dict) else {}
            raw = payload.get("expected_ack", b"")
            code = raw.hex() if isinstance(raw, (bytes, bytearray)) else str(raw)
            wait = min(max(float(payload.get("suggested_timeout", 0) or 0) / 1000 * 1.5, ACK_MIN_SECONDS), ACK_MAX_SECONDS)
            if code:
                self.pending[code] = {"uid": uid, "deadline": now + wait, "request_id": gateway_request_id}
        label = str(self.local.get("name", "")) if source_label is None else source_label
        await asyncio.get_running_loop().run_in_executor(None, lambda: self.store.add_meshtastic(
            message_uid=uid, direction="sent", source=self.local_num(), source_label=label,
            text=text, packet_rssi=None, snr=None, channel=self.channel_index, network=self.network_name,
            route=self.route_key, gateway_request_id=gateway_request_id, **fields))
        return {"ok": True, "message_uid": uid, "packet_id": code or uid, "ack_expected": bool(code)}

    async def advert(self, request: dict[str, Any]) -> dict[str, Any]:
        from meshcore import EventType
        mc, lock = self.mc, self.lock
        if not self.online or mc is None or lock is None:
            return {"ok": False, "error": "MESHCORE_OFFLINE"}
        flood = request.get("flood") is True
        async with lock:
            now = self.clock()
            if now - self.last_advert < ADVERT_SECONDS or now - self.last_send < MIN_SEND_SECONDS:
                return {"ok": False, "error": "MESHCORE_SEND_TOO_FAST"}
            result = await mc.commands.send_advert(flood=flood)
            self.last_advert = self.last_send = now
        if result.type == EventType.ERROR:
            return {"ok": False, "error": "MESHCORE_SEND_FAILED"}
        return {"ok": True, "flood": flood}

    def settle(self, reason: str | None = None) -> list[tuple[str, str]]:
        """ACKs received and deadlines passed -> (uid, status) to store; with reason, every pending one."""
        done: list[tuple[str, str]] = []
        for code in self.acks:
            item = self.pending.pop(code, None)
            if item is not None:
                done.append((item["uid"], "Bekreftet av mottakernode")); self.counts["confirmed"] += 1
                if item.get("request_id"):
                    self.gateway_done.append((item["request_id"], True, "Bekreftet av mottakernode", code, item["uid"]))
        self.acks.clear()
        now = self.clock()
        for code, item in list(self.pending.items()):
            if reason is not None or now >= item["deadline"]:
                del self.pending[code]
                done.append((item["uid"], "Ikke bekreftet: " + (reason or "ingen kvittering fra mottakernoden")))
                self.counts["not_confirmed"] += 1
                if item.get("request_id"):
                    self.gateway_done.append((item["request_id"], False, reason or "ingen kvittering fra mottakernoden", code, item["uid"]))
        return done

    async def store_settled(self, reason: str | None = None) -> None:
        settled = self.settle(reason)
        gateway, self.gateway_done = self.gateway_done, []
        hook = self.on_gateway_settled
        if hook is not None and gateway:
            # S3: the gateway completes its queue entry (which also stores the message status) and tells Field.
            handled = {uid for *_, uid in gateway}
            settled = [(uid, status) for uid, status in settled if uid not in handled]
            for request_id, ok, status, code, _uid in gateway:
                try:
                    await asyncio.get_running_loop().run_in_executor(
                        None, lambda r=request_id, o=ok, s=status, c=code: hook(r, o, s, c))
                except Exception as exc:
                    self.last_error = f"{type(exc).__name__}: {exc}"
                    LOG.warning("Base-kø kunne ikke oppdateres: %s", self.last_error)
        for uid, status in settled:
            try:
                await asyncio.get_running_loop().run_in_executor(
                    None, lambda u=uid, s=status: self.store.update_message_status(u, s, route=self.route_key))
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                LOG.warning("MeshCore-status kunne ikke lagres: %s", self.last_error)

    async def handle_api(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await reader.readline()
            if len(line) > MAX_REQUEST:
                response = {"ok": False, "error": "REQUEST_TOO_LARGE"}
            else:
                try:
                    response = await self.answer(json.loads(line.decode("utf-8")))
                except (ValueError, UnicodeDecodeError) as exc:
                    response = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            writer.write((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))
            await writer.drain()
        finally:
            writer.close()

    # ------------------------------------------------------------------ radio
    async def _handle(self, kind: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        loop = asyncio.get_running_loop()
        handler = self.store_direct if kind == "direct" else self.store_channel
        try:
            await loop.run_in_executor(None, handler, payload)
        except Exception as exc:  # one bad message must not stop the adapter
            self.last_error = f"{type(exc).__name__}: {exc}"
            LOG.warning("MeshCore-melding kunne ikke lagres: %s", self.last_error)

    async def drain(self, mc: Any, EventType: Any) -> int:
        """Fetch the radio's waiting messages one by one (each reply is the next message) until it has no more."""
        fetched = 0
        for _ in range(DRAIN_LIMIT):
            async with self.lock:
                result = await mc.commands.get_msg()
            if result.type == EventType.CONTACT_MSG_RECV:
                await self._handle("direct", result.payload)
            elif result.type == EventType.CHANNEL_MSG_RECV:
                await self._handle("channel", result.payload)
            elif result.type in (EventType.NO_MORE_MSGS, EventType.ERROR):
                break
            fetched += 1
        return fetched

    async def heartbeat(self, mc: Any, EventType: Any) -> None:
        """A local device query (no radio traffic): a radio that stops answering is treated as gone."""
        async with self.lock:
            result = await mc.commands.send_device_query()
        if result.type == EventType.ERROR:
            raise ConnectionError("MESHCORE_NO_RESPONSE")
        self.last_answer = self.clock()

    async def refresh_contacts(self, mc: Any, EventType: Any) -> None:
        async with self.lock:
            result = await mc.commands.get_contacts()
        if result.type != EventType.ERROR and isinstance(result.payload, dict):
            self.contacts = dict(result.payload)
            self.store_positions()

    def store_positions(self) -> None:
        """F5: each contact's advertised position goes to the map once per advert (this route only).
        Map publication and Base-Field sync read Meshtastic routes only, so these positions stay local."""
        if self.positions is None:
            return
        now = self.clock()
        self.positions_more = False; self.positions_next = now + POSITION_PAUSE; written = 0
        for key, contact in self.contacts.items():
            position = map_position(contact, now)
            if position is None:
                continue
            mark = (position["time"], position["latitude"], position["longitude"])
            if self.position_seen.get(key) == mark:
                continue
            if written >= POSITION_BATCH:
                self.positions_more = True  # the rest after POSITION_PAUSE, so others reach the database in between
                break
            written += 1
            self.position_seen[key] = mark
            prefix = str(key)[:8].lower()
            if len(prefix) != 8 or any(c not in "0123456789abcdef" for c in prefix) or node_num(prefix) != int(prefix, 16):
                continue  # the map needs '!' + 8 hex equal to the node number (as for Meshtastic)
            try:
                result = self.positions.upsert_latest(self.route_key, "!" + prefix, position,
                                                      num=int(prefix, 16), source="meshcore.advert")
            except Exception as error:  # one bad position must not stop the radio
                LOG.warning("MeshCore-posisjon ikke lagret for %s: %s", str(key)[:12], error)
                continue
            if result in ("created", "updated"):
                self.counts["positions"] += 1

    async def session(self, stop: asyncio.Event) -> None:
        from meshcore import EventType
        self.identity_check()
        mc = await self.connect(self.serial_port)
        if mc is None:
            raise ConnectionError("MESHCORE_NO_RESPONSE")
        lost = asyncio.Event()
        wake = asyncio.Event()
        waiting = asyncio.Event()

        def on_waiting(event: Any) -> None:
            waiting.set(); wake.set()

        def on_lost(event: Any) -> None:
            lost.set(); wake.set()

        def on_ack(event: Any) -> None:
            code = event.payload.get("code") if isinstance(event.payload, dict) else None
            if code:
                self.acks.append(str(code)); wake.set()

        def on_advert(event: Any) -> None:
            self.contacts_dirty = True; wake.set()
        self.lock = asyncio.Lock()
        try:
            mc.set_keep_channel_secrets(False)
            self.local = dict(mc.self_info or {})
            mc.commands = GuardedCommands(mc.commands)
            info = await mc.commands.send_device_query()
            self.device = dict(info.payload) if info.type != EventType.ERROR and isinstance(info.payload, dict) else {}
            contacts = await mc.commands.get_contacts()
            self.contacts = dict(contacts.payload) if contacts.type != EventType.ERROR and isinstance(contacts.payload, dict) else {}
            self.store_positions()
            # Plain (not async) callbacks: the library runs them at once, in order.
            mc.subscribe(EventType.MESSAGES_WAITING, on_waiting)
            mc.subscribe(EventType.DISCONNECTED, on_lost)
            mc.subscribe(EventType.ACK, on_ack)
            mc.subscribe(EventType.NEW_CONTACT, on_advert)
            mc.subscribe(EventType.ADVERTISEMENT, on_advert)
            self.mc = mc
            self.online = True
            self.last_answer = self.clock() if self.device else None  # device query answered
            self.connections += 1
            self.last_error = ""
            LOG.info("MeshCore tilkoblet: %s (%s) på %s", self.local.get("name", ""), self.device.get("ver", ""), self.route_key)
            loop = asyncio.get_running_loop()
            waiting.set()  # messages may wait from before the start
            next_check = loop.time() + IDENTITY_SECONDS
            while not stop.is_set() and not lost.is_set():
                if self.acks or any(loop_item["deadline"] <= self.clock() for loop_item in self.pending.values()):
                    await self.store_settled()
                if self.positions_more and self.clock() >= self.positions_next:
                    self.store_positions()  # F6 b5: the next group of positions
                if self.contacts_dirty:
                    self.contacts_dirty = False
                    await self.refresh_contacts(mc, EventType)
                    continue
                if waiting.is_set():
                    waiting.clear()
                    await self.drain(mc, EventType)
                    continue
                remaining = next_check - loop.time()
                if remaining <= 0:
                    self.identity_check()
                    await self.heartbeat(mc, EventType)
                    next_check = loop.time() + IDENTITY_SECONDS
                    continue
                wake.clear()
                try:
                    await asyncio.wait_for(wake.wait(), timeout=min(remaining, 1.0))
                except asyncio.TimeoutError:
                    pass
            if lost.is_set():
                raise ConnectionError("Forbindelsen til MeshCore-radioen ble brutt")
        finally:
            self.online = False
            self.last_answer = None
            self.mc = None
            await self.store_settled("MeshCore-adapteren ble stoppet" if stop.is_set() and not lost.is_set()
                                     else "forbindelsen til MeshCore-radioen ble brutt")
            try:
                await mc.disconnect()
            except Exception:
                pass

    async def run(self, stop: asyncio.Event) -> None:
        self.loop = asyncio.get_running_loop()
        server = await asyncio.start_server(self.handle_api, self.api_host, self.api_port)
        try:
            while not stop.is_set():
                try:
                    LOG.info("Kobler til MeshCore-radio på %s", self.serial_port)
                    await self.session(stop)
                except Exception as exc:
                    self.last_error = f"{type(exc).__name__}: {exc}"
                    LOG.error("MeshCore-feil; prøver igjen om %s sekunder: %s", RETRY_SECONDS, self.last_error)
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=RETRY_SECONDS)
                    except asyncio.TimeoutError:
                        pass
        finally:
            server.close()
            await server.wait_closed()


def main(config: dict[str, Any], identity_check: Callable[[], Any]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from meshcore import MeshCore
    from bridge_store import BridgeStore
    from position_store import PositionStore
    store = BridgeStore(Path(config["database"]))
    positions = PositionStore(Path(config["database"]))

    async def connect(port: str) -> Any:
        return await MeshCore.create_serial(port, 115200, default_timeout=8)

    adapter = MeshCoreAdapter(config, store, connect, identity_check, positions=positions)
    gateway = None
    if config.get("role") == "base" and config["meshcore"].get("structured_gateway") is True:
        # MCSYNC S1: this route is a gateway; answer Field's IREQ/NREQ over the private LoRa link.
        from meshcore_gateway import MeshCoreGateway
        from node_catalog import NodeCatalog
        gateway = MeshCoreGateway(config, store, NodeCatalog(Path(config["database"])), adapter)
        adapter.on_gateway_settled = gateway.settled  # S3: ACK or no ACK for a message Field sent via Base

    async def runner() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        if gateway is not None:
            gateway.start()
        try:
            await adapter.run(stop)
        finally:
            if gateway is not None:
                gateway.stop()

    asyncio.run(runner())
    return 0
