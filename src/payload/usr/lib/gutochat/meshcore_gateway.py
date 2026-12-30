"""MCSYNC S1-S3: the MeshCore adapter on Base answers Field over the private LoRa link (IREQ, NREQ, MREQ, SEND).

- Only on Base, and only when this route is a gateway (`structured_gateway`, set by `admin.py gateway base <route> on`).
- Reads Field's frames from the same received private-LoRa messages as the Meshtastic bridges, with its own cursor,
  and answers only requests for its own route. Signed status and control belong to the Meshtastic parity route:
  this adapter has no keys, and a signed frame is ignored. LC2 (old Field) is ignored.
- IREQ: info (version, network name, online, number of contacts) and the radio's own identity (12 hex of its key).
- NREQ: the radio's contacts as nodes (id = the first 12 hex of the public key), with revisions from the node
  catalog, so Field only gets what changed. For an NQ/NM requester the cursors say there are no positions (not
  offered), and for NM they give this route's newest message sequence, so Field asks MR only when there is news.
- S2, MREQ: the route's message events (received and sent MeshCore messages, as the adapter stores them) after
  Field's sequence, in batches, as the Meshtastic bridge answers them.
- S2, live: a newly received MeshCore message is also sent to Field at once (MESHIN, as the Meshtastic bridge does),
  so Field does not wait for the next sync. If that fails, MREQ still brings it.
- S3, SEND: Field's message is stored in the same durable Base queue as the Meshtastic bridges use (one row per
  request id, so a repeated SEND is not sent twice), and Field gets the queue state (Q). The queue is sent through the
  adapter's own send (the same checks and pace as a message from the Base window): a channel message is then
  «handed over» (A); a direct message waits for the node's ACK and becomes delivered (D) or, after the last try,
  not delivered (N). Errors that a new try cannot fix (unknown contact, too long text, wrong channel) end at once.
  A restart puts unfinished entries back in the queue, as the Meshtastic bridge does.
- Answers go through lorad's local API, fragmented as the Meshtastic bridge does. S4: PREQ/HREQ get an empty answer
  (PD/HD with no entries): this route has no positions or history, and Field does not wait in vain when its
  «nothing new» marker is off.
- Never changes the radio; sends on MeshCore only what Field asked to send.
"""
from __future__ import annotations

import asyncio
import json
import logging
import socket
import threading
import time
from datetime import datetime
from typing import Any, Callable

from protocol import (
    ControlAuthenticator,
    StatusAuthenticator,
    control_transport_policy,
    encode_gateway_ack,
    encode_gateway_delivered,
    encode_gateway_error,
    encode_gateway_identity,
    encode_gateway_nak,
    encode_gateway_queued,
    encode_info,
    links_sync_interval,
    encode_mesh_in,
    encode_message_done,
    encode_message_sync,
    encode_node,
    encode_nodes_done,
    encode_position_history_done,
    encode_positions_done,
    fragment_frame,
    parse_control,
)

LOG = logging.getLogger("meshcore_gateway")
APP_VERSION = "2.6.0"
POLL_SECONDS = 1.0
ERROR_PAUSE_SECONDS = 3.0
SUPPORTED = frozenset({"IREQ", "NREQ", "MREQ", "SEND", "PREQ", "HREQ"})
QUEUE_TTL_HOURS = 24.0
QUEUE_MAX_PENDING = 100
MAX_ATTEMPTS = 3            # a direct message without ACK is tried at most this often (airtime)
RETRY_SECONDS = 60.0
RETRY_MAX_SECONDS = 900.0
RADIO_TIMEOUT = 30.0
# Answers from the adapter's send that a new try cannot change.
PERMANENT = ("MESHCORE_DESTINATION_INVALID", "MESHCORE_CONTACT_UNKNOWN", "MESHCORE_CONTACT_AMBIGUOUS",
             "MESHCORE_TEXT_EMPTY", "MESHCORE_TEXT_TOO_LONG", "MESHCORE_TEXT_INVALID", "MESHCORE_CHANNEL_NOT_ALLOWED")
MESSAGE_BATCH = 10
PUSH_BATCH = 10
HEX = frozenset("0123456789abcdef")
BROADCAST_NUM = 0xFFFFFFFF


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def lorad_call(host: str, port: int, request: dict[str, Any]) -> dict[str, Any]:
    """One request to lorad's local API (the same line format as the Meshtastic bridge)."""
    data = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
    with socket.create_connection((host, port), timeout=3.0) as sock:
        sock.sendall(data)
        response = json.loads(sock.makefile("rb").readline().decode("utf-8"))
    if not response.get("ok"):
        raise RuntimeError(response.get("error", "Ukjent API-feil"))
    return response


def contact_id(key: Any) -> str | None:
    """The first 12 hex of a contact's public key, or None for anything else."""
    value = str(key).lower()[:12]
    return value if len(value) == 12 and set(value) <= HEX else None


def send_destination(value: Any) -> str | None:
    """Field's destination for this route: "^all" for the channel, or the 12 hex of a contact, or (b2) the 8 hex the
    windows use as node id (the gateway finds the contact); None if neither."""
    text = str(value).strip().lower()
    if text in ("^all", "*", "broadcast", str(BROADCAST_NUM)):
        return "^all"
    text = text[1:] if text.startswith("!") else text
    return text if len(text) in (8, 12) and set(text) <= HEX else None


def node_row_id(node_id: str) -> str:
    """b2: the node id a contact has in Base's catalog and windows ('!' + 8 hex, as meshcore_view.catalog_row)."""
    return "!" + node_id[:8]


def is_window_id(value: Any) -> bool:
    """b2: True for a catalog row in the windows' form; 12-hex rows from 2.5.6 b1 are left out."""
    text = str(value).lower()
    return len(text) == 9 and text.startswith("!") and set(text[1:]) <= HEX


def contact_num(node_id: str) -> int:
    """The same 32-bit number the adapter uses (meshcore_adapter.node_num) and protocol.meshcore_num gives Field."""
    value = int(node_id[:8], 16)
    return value if value not in (0, BROADCAST_NUM) else 1


class MeshCoreGateway:
    def __init__(self, config: dict[str, Any], store: Any, catalog: Any, adapter: Any, *,
                 send: Callable[[dict[str, Any]], Any] | None = None,
                 radio_send: Callable[..., dict[str, Any]] | None = None) -> None:
        mesh = config["meshcore"]
        self.route_key = str(mesh["route_key"])
        self.network_name = str(mesh["network_name"])
        self.cursor_key = str(mesh["cursor_key"])
        self.gateway_address = int(config["address"])
        self.lorad_host = str(config.get("api_host", "127.0.0.1"))
        self.lorad_port = int(config.get("api_port", 8765))
        self.max_control_bytes = int(config.get("max_text_bytes", 190))
        self.max_fragments = max(2, min(int(config.get("lc3_max_fragments", 4)), 4))
        self.store = store
        self.catalog = catalog
        self.adapter = adapter
        self.send = send or (lambda request: lorad_call(self.lorad_host, self.lorad_port, request))
        self.radio_send = radio_send or self._radio_send
        self.auth = ControlAuthenticator(None)
        self.recovered = False
        self.cursor: int | None = None
        target = mesh.get("forward_inbound_to")
        self.forward_to = int(target) if type(target) is int and 2 <= target <= 254 else None
        self.pushed: int | None = None  # newest message sequence already looked at for live forwarding
        self.synced: tuple[Any, ...] | None = None
        self.counts = {"answered": 0, "ignored": 0, "signed_ignored": 0, "pushed": 0, "queued": 0, "radio_sent": 0}
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    # ------------------------------------------------------------------ contacts as nodes
    def contact_nodes(self) -> list[dict[str, Any]]:
        nodes = []
        for key, contact in sorted(dict(self.adapter.contacts).items()):
            node_id = contact_id(key)
            if node_id is None or not isinstance(contact, dict):
                continue
            heard = contact.get("last_advert")
            if contact_num(node_id) != int(node_id[:8], 16):
                continue  # as the Base window: such a contact has no node number of its own
            name = " ".join(str(contact.get("adv_name") or "").split())[:64]
            nodes.append({"num": contact_num(node_id), "id": node_row_id(node_id),
                          "long_name": name, "short_name": name[:4],
                          "last_heard": int(heard) if isinstance(heard, int) and not isinstance(heard, bool) and heard > 0 else None,
                          "snr": None, "last_updated": now_iso()})
        return nodes

    def window_nodes(self, since_revision: int = 0) -> list[dict[str, Any]]:
        """b2: the catalog rows for Field, without 12-hex rows a 2.5.6 b1 gateway wrote."""
        return [n for n in self.catalog.list_nodes(self.route_key, since_revision) if is_window_id(n.get("node_id"))]

    def resolve(self, destination: str) -> str:
        """b2: the 12 hex of the one contact a destination names (12 hex as is; 8 hex by prefix)."""
        if destination == "^all" or len(destination) == 12:
            return destination
        found = {contact_id(k) for k in dict(self.adapter.contacts) if str(k).lower().startswith(destination)}
        found.discard(None)
        if not found:
            raise ValueError("MESHCORE_CONTACT_UNKNOWN")
        if len(found) > 1:
            raise ValueError("MESHCORE_CONTACT_AMBIGUOUS")
        return found.pop()

    def sync_catalog(self) -> None:
        """Write the contacts to the node catalog when they changed (the catalog gives the revisions)."""
        nodes = self.contact_nodes()
        mark = tuple((n["id"], n["long_name"], n["last_heard"]) for n in nodes)
        if nodes and mark != self.synced:
            self.catalog.upsert_many(self.route_key, nodes, source=self.network_name)
        self.synced = mark

    # ------------------------------------------------------------------ answers
    def send_control(self, destination: int, text: str) -> None:
        frames = fragment_frame(self.auth.encode_outbound(text), max_bytes=self.max_control_bytes,
                                max_fragments=self.max_fragments)
        policy = control_transport_policy(text, destination)
        for frame in frames:
            request = {"command": "send", "destination": int(destination), "text": frame}
            request.update(policy)
            self.send(request)

    def handle(self, row: dict[str, Any]) -> bool:
        """True when the frame was for this route (answered or ignored on purpose)."""
        source = int(row.get("source", 0))
        raw_text = str(row.get("text", ""))
        control = parse_control(raw_text)
        if control and control.get("command") == "FRAGMENT":
            try:
                assembled = self.store.add_control_fragment(route=self.route_key, waveshare_source=source,
                                                            control=control, max_fragments=self.max_fragments)
            except Exception as exc:
                LOG.warning("Avviser ugyldig LC3-fragment fra %s: %s", source, exc)
                return True
            if assembled is None:
                return True
            raw_text = assembled
        if ControlAuthenticator.is_authenticated_frame(raw_text) or StatusAuthenticator.is_authenticated_frame(raw_text):
            self.counts["signed_ignored"] += 1
            return True  # signed status/control is for the Meshtastic parity route
        control = parse_control(raw_text)
        if not control or control.get("route") != self.route_key:
            return False
        command = str(control.get("command", ""))
        if str(control.get("protocol", "LC3")) != "LC3" or command not in SUPPORTED:
            self.counts["ignored"] += 1
            LOG.debug("Ingen MeshCore-svar på %s fra %s", command, source)
            return True
        request_id = str(control.get("request_id", ""))
        if command == "SEND":
            self.queue_send(source, request_id, control)
            self.counts["answered"] += 1
            return True
        self.sync_catalog()
        if command == "IREQ":
            self.send_control(source, encode_info(request_id, self.route_key, APP_VERSION, self.network_name,
                                                  bool(self.adapter.online), len(self.window_nodes()),
                                                  sync_interval=(links_sync_interval(self.route_key)  # QUOTA257
                                                                 if control.get("interval") else None)))
            own = contact_id(dict(self.adapter.local).get("public_key", ""))
            if own is not None:
                self.send_control(source, encode_gateway_identity(request_id, self.route_key, own,
                                                                  str(self.adapter.local.get("name", "")), ""))
        elif command == "PREQ":
            self.send_control(source, encode_positions_done(request_id, self.route_key, 0, 0))
        elif command == "HREQ":
            self.send_control(source, encode_position_history_done(
                request_id, self.route_key, int(control.get("since_sequence", 0) or 0), 0, False))
        elif command == "MREQ":
            since = int(control.get("since_sequence", 0))
            events, more = self.store.message_events_since(self.route_key, since,
                                                           int(control.get("limit", MESSAGE_BATCH)))
            last = since
            for event in events:
                last = int(event["sequence"])
                self.send_control(source, encode_message_sync(request_id, self.route_key, last,
                                                              str(event["event_type"]), dict(event["payload"])))
            self.send_control(source, encode_message_done(request_id, self.route_key, last, len(events), more))
        else:
            rows = self.window_nodes(int(control.get("since_revision", 0)))
            for node in rows:
                self.send_control(source, encode_node(
                    request_id, self.route_key, int(node["num"]), str(node["node_id"]),
                    str(node.get("short_name", "")), str(node.get("long_name", "")),
                    revision=int(node.get("revision", 0)), last_heard=node.get("last_heard"), snr=node.get("snr")))
            cursors: dict[str, Any] = {}
            if control.get("cursors"):
                cursors = {"position_revision": 0, "history_sequence": 0}  # no positions on this route
                if control.get("all_cursors"):
                    cursors.update(message_sequence=int(self.store.current_message_sequence(self.route_key)),
                                   aprs_sequence=None)  # no APRS on this route
            self.send_control(source, encode_nodes_done(
                request_id, self.route_key, len(rows), total_count=len(self.window_nodes()),
                revision=self.catalog.current_revision(self.route_key), **cursors))
        self.counts["answered"] += 1
        return True

    # ------------------------------------------------------------------ S3: sending for Field
    def notify_queue(self, row: dict[str, Any], detail: str = "") -> None:
        source = row.get("waveshare_source")
        if source in (None, ""):
            return
        try:
            self.send_control(int(source), encode_gateway_queued(
                str(row["request_id"]), self.route_key, str(row.get("state", "queued")), int(row.get("attempts", 0)),
                row.get("next_attempt_epoch"), detail or str(row.get("last_error", ""))))
        except Exception as exc:
            LOG.warning("Base-køstatus ikke sendt til Field: %s", exc)

    def notify_final(self, row: dict[str, Any], ok: bool, packet_id: str = "", reason: str = "") -> None:
        source = row.get("waveshare_source")
        if source in (None, ""):
            return
        destination = str(row.get("destination", "^all"))
        try:
            frame = (encode_gateway_delivered(str(row["request_id"]), self.route_key, packet_id, destination) if ok
                     else encode_gateway_nak(str(row["request_id"]), self.route_key, packet_id, destination, reason))
            self.send_control(int(source), frame)
        except Exception as exc:
            LOG.warning("Sluttstatus ikke sendt til Field: %s", exc)

    def queue_send(self, source: int, request_id: str, control: dict[str, Any]) -> None:
        destination = send_destination(control.get("destination", "^all"))
        if destination is None or not request_id:
            self.send_control(source, encode_gateway_error(request_id, self.route_key, "MESHCORE_DESTINATION_INVALID"))
            return
        try:
            destination = self.resolve(destination)
        except ValueError as exc:  # b2: an 8-hex id with no or more than one contact
            self.send_control(source, encode_gateway_error(request_id, self.route_key, str(exc)))
            return
        text = str(control.get("text", ""))
        channel = int(control.get("channel", 0))
        try:
            row, created = self.store.enqueue_gateway_request(
                request_id=request_id, route=self.route_key, waveshare_source=source, destination=destination,
                channel=channel, text=text, source_label=f"Waveshare {source}", protocol="LC3",
                ttl_hours=QUEUE_TTL_HOURS, priority=100, max_pending=QUEUE_MAX_PENDING)
        except Exception as exc:  # e.g. the queue is full
            self.send_control(source, encode_gateway_error(request_id, self.route_key, f"{type(exc).__name__}: {exc}"))
            return
        if created:
            num = BROADCAST_NUM if destination == "^all" else contact_num(destination)
            label = "Broadcast" if destination == "^all" else self.contact_label(destination)
            self.store.add_meshtastic(
                message_uid=str(row["message_uid"]), direction="sent", source=int(self.adapter.local_num()),
                destination=num, source_label=f"Waveshare {source}", destination_label=label, text=text,
                packet_rssi=None, snr=None, channel=channel, status="Lagret i Base-kø", network=self.network_name,
                route=self.route_key, gateway_request_id=request_id)
            self.counts["queued"] += 1
        self.notify_queue(row, "lagret varig på Base" if created else "")

    def contact_label(self, node_id: str) -> str:
        for key, contact in dict(self.adapter.contacts).items():
            if contact_id(key) == node_id and isinstance(contact, dict):
                return str(contact.get("adv_name") or node_id)
        return node_id

    def _radio_send(self, request: dict[str, Any], **extra: Any) -> dict[str, Any]:
        loop = getattr(self.adapter, "loop", None)
        if loop is None or not loop.is_running():
            return {"ok": False, "error": "MESHCORE_OFFLINE"}
        future = asyncio.run_coroutine_threadsafe(self.adapter.send(request, **extra), loop)
        return future.result(timeout=RADIO_TIMEOUT)

    @staticmethod
    def retry_delay(attempts: int) -> float:
        return min(RETRY_SECONDS * (2 ** max(0, min(int(attempts) - 1, 8))), RETRY_MAX_SECONDS)

    def fail(self, request_id: str, reason: str, packet_id: str = "") -> None:
        failed = self.store.complete_gateway_request(request_id, state="failed", status=f"Ikke levert: {reason}",
                                                     error=reason)
        if failed is not None:
            self.notify_final(failed, False, packet_id, reason)

    def process_outbox(self) -> bool:
        """Send the next due queued message. True when something was tried."""
        if not self.recovered:
            self.recovered = True
            self.store.recover_gateway_outbox(self.route_key)  # unfinished after a restart: back in the queue
        for expired in self.store.expire_gateway_requests(self.route_key):
            self.notify_queue(expired, "levetid utløpt – beholdt i Base-kø")
        item = self.store.next_gateway_due(self.route_key)
        if item is None:
            return False
        request_id = str(item["request_id"])
        if int(item.get("attempts", 0)) >= MAX_ATTEMPTS:
            self.fail(request_id, "maksimalt antall Base-forsøk brukt")
            return True
        if not self.adapter.online:
            updated = self.store.schedule_gateway_retry(request_id, delay_seconds=RETRY_SECONDS,
                                                        error="MeshCore-radioen er frakoblet",
                                                        status="Base-kø: venter på MeshCore-radio")
            if updated is not None:
                self.notify_queue(updated, "MeshCore-radioen er frakoblet")
            return False
        attempts = self.store.mark_gateway_sending(request_id)
        destination = str(item["destination"])
        request = {"command": "send", "text": str(item["text"]), "channel_index": int(item["channel"])}
        if destination != "^all":
            request["destination"] = destination
        try:
            result = self.radio_send(request, message_uid=str(item["message_uid"]), gateway_request_id=request_id,
                                     source_label=str(item["source_label"]))
        except Exception as exc:
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if result.get("ok"):
            self.counts["radio_sent"] += 1
            packet_id = str(result.get("packet_id", ""))
            current = self.store.gateway_request(request_id)
            if current is not None and current.get("state") == "sending":  # the ACK may already have come
                if result.get("ack_expected"):
                    self.store.mark_gateway_waiting(request_id, packet_id, "Venter på mottakernode")
                else:
                    self.store.complete_gateway_request(request_id, state="sent",
                                                        status=f"Overlevert til {self.network_name}")
            source = item.get("waveshare_source")
            if source not in (None, ""):
                self.send_control(int(source), encode_gateway_ack(request_id, self.route_key, packet_id, destination))
            return True
        error = str(result.get("error", "ukjent feil"))
        if error.startswith(PERMANENT):
            self.fail(request_id, error)
            return True
        updated = self.store.schedule_gateway_retry(request_id, delay_seconds=self.retry_delay(attempts), error=error,
                                                    status="Base-kø: sendefeil – prøver senere")
        if updated is not None:
            self.notify_queue(updated, error)
        return True

    def settled(self, request_id: str, ok: bool, status: str, code: str) -> None:
        """Called by the adapter (in its executor) when a direct message got its ACK or not."""
        row = self.store.gateway_request(request_id)
        if row is None or row.get("state") not in ("sending", "waiting_ack"):
            return
        if ok:
            done = self.store.complete_gateway_request(request_id, state="delivered", status=status)
            if done is not None:
                self.notify_final(done, True, code)
            return
        if int(row.get("attempts", 0)) >= MAX_ATTEMPTS:
            self.fail(request_id, status, code)
            return
        updated = self.store.schedule_gateway_retry(request_id, delay_seconds=self.retry_delay(int(row.get("attempts", 0))),
                                                    error=status, status=f"Ikke bekreftet: {status} – prøver igjen")
        if updated is not None:
            self.notify_queue(updated, status)

    # ------------------------------------------------------------------ polling
    def init_cursor(self) -> int:
        cursor = self.store.get_state_int(self.cursor_key)
        if cursor is None:
            cursor = self.store.max_message_id()  # only frames that arrive from now on
            self.store.set_state_int(self.cursor_key, cursor)
        self.cursor = cursor
        return cursor

    def poll_once(self) -> bool:
        if self.cursor is None:
            self.init_cursor()
        row = self.store.next_received_waveshare(self.cursor)
        if row is None:
            return False
        if int(row.get("destination", 0)) == self.gateway_address:
            try:
                self.handle(row)
            except Exception:
                LOG.exception("Kunne ikke svare Field for %s", self.route_key)
        self.cursor = int(row["id"])
        self.store.set_state_int(self.cursor_key, self.cursor)
        return True

    def push_new(self) -> bool:
        """S2: send newly received messages of this route to Field at once (MESHIN). Each event is looked at once;
        a failed send is not repeated (Field's MREQ brings the message)."""
        if self.forward_to is None:
            return False
        if self.pushed is None:
            self.pushed = int(self.store.current_message_sequence(self.route_key))  # only what arrives from now on
            return False
        events, more = self.store.message_events_since(self.route_key, self.pushed, PUSH_BATCH)
        for event in events:
            self.pushed = int(event["sequence"])
            payload = dict(event["payload"])
            if str(event["event_type"]) != "created" or payload.get("direction") != "received":
                continue
            try:
                source = int(payload.get("source", 0)) & 0xFFFFFFFF
                destination = int(payload.get("destination", BROADCAST_NUM))
                frame = encode_mesh_in(self.route_key, f"!{source:08x}", str(payload.get("source_label", "")),
                                       "^all" if destination == BROADCAST_NUM else destination,
                                       int(payload.get("channel") or 0), str(payload.get("text", "")),
                                       message_uid=str(payload.get("message_uid", "")))
                self.send_control(self.forward_to, frame)
                self.counts["pushed"] += 1
            except Exception as exc:
                LOG.warning("MeshCore-melding ikke videresendt nå (kommer med neste synk): %s", exc)
        return more

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                busy = self.poll_once()
                if not busy:
                    busy = self.push_new()
                if not busy:
                    busy = self.process_outbox()
            except Exception as exc:
                LOG.warning("MeshCore-gateway venter: %s: %s", type(exc).__name__, exc)
                self.stop_event.wait(ERROR_PAUSE_SECONDS)
                continue
            if not busy:
                self.stop_event.wait(POLL_SECONDS)

    def start(self) -> None:
        self.thread = threading.Thread(target=self.run, name="meshcore-gateway-" + self.route_key, daemon=True)
        self.thread.start()
        LOG.info("MeshCore-gateway svarer Field for %s", self.route_key)

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
