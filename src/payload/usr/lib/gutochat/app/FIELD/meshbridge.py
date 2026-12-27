#!/usr/bin/env python3
from __future__ import annotations

from contextlib import contextmanager

import argparse
import json
import logging
import signal
import socket
import socketserver
import sqlite3
import threading
import time
import uuid
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from api_security import is_loopback_client
from capabilities import network_capability_allowed, runtime_capability_view

from mesh_receive_health import observed_interface_class, receive_health_snapshot, transport_failure

import meshtastic.serial_interface
from pubsub import pub

from message_store import MessageStore
from lc3_replay_store import LC3ReplayStore
from node_catalog import NodeCatalog
from position_store import PositionStore
from protocol import (
    ControlAuthenticator,
    canonical_meshtastic_id,
    destination_to_num,
    encode_gateway_ack,
    encode_gateway_delivered,
    encode_gateway_error,
    encode_gateway_nak,
    encode_gateway_queued,
    encode_gateway_identity,
    encode_info,
    encode_mesh_in,
    encode_message_done,
    encode_message_sync,
    encode_position_history_done,
    encode_position_history_sync,
    encode_position_sync,
    encode_positions_done,
    encode_node,
    encode_nodes_done,
    fragment_frame,
    parse_control,
    control_transport_policy,
    parse_routing_result,
)


from sqlite_resilience import is_sqlite_lock_error, sqlite_locked_retry

# A locked database in the pending/queue loop is retried after one second. Short locks while other services
# start are expected; only this many locked turns in a row are logged as an error with traceback.
PENDING_LOCK_WARN_LIMIT = 6

LOG = logging.getLogger("meshbridge")
BROADCAST_NUM = 0xFFFFFFFF
APP_VERSION = "2.5.3"


ObservedSerialInterface = observed_interface_class(meshtastic.serial_interface.SerialInterface)

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def json_api_call(host: str, port: int, request: dict[str, Any]) -> dict[str, Any]:
    data = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
    with socket.create_connection((host, port), timeout=3.0) as sock:
        sock.sendall(data)
        response = json.loads(sock.makefile("rb").readline().decode("utf-8"))
    if not response.get("ok"):
        raise RuntimeError(response.get("error", "Ukjent API-feil"))
    return response


from bridge_store import BridgeStore  # noqa: E402  MESHCORE253: moved verbatim to bridge_store.py


class MeshBridge:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        mesh = config["meshtastic"]
        self.capability_view = runtime_capability_view(config)
        allowed, required_capability = network_capability_allowed(config, "mesh_local", mesh)
        if self.capability_view["enforced"] and not allowed:
            raise ValueError(
                "Hardware profile does not enable the configured Meshtastic radio capability: "
                + str(required_capability or "unmapped")
            )
        self.serial_port = str(mesh["serial_port"])
        self.api_host = str(mesh.get("api_host", "127.0.0.1"))
        self.api_port = int(mesh.get("api_port", 8766))
        self.channel_index = int(mesh.get("channel_index", 0))
        # 2.5.0: default prefix per route, like Field's gateway entries ("@mesh " only for mesh868).
        _route = str(mesh.get("route_key", ""))
        self.command_prefix = str(mesh.get("command_prefix", "@mesh " if _route in ("", "mesh868") else "@" + _route + " "))
        self.network_name = str(mesh.get("network_name", "Meshtastic"))
        self.cursor_key = str(mesh.get("cursor_key", "waveshare_cursor"))
        self.forward_tag = str(mesh.get("forward_tag", "MT"))
        self.uid_prefix = str(mesh.get("uid_prefix", f"mt-{self.api_port}"))
        self.route_key = str(mesh.get("route_key", f"mesh-{self.api_port}"))
        self.structured_gateway = bool(mesh.get("structured_gateway", True))
        self.mesh_ack_timeout = float(mesh.get("ack_timeout_seconds", 75.0))
        self.gateway_address = int(mesh.get("gateway_address", config["address"]))
        self.max_control_bytes = int(config.get("max_text_bytes", 190))
        self.max_fragments = max(2, min(int(config.get("lc3_max_fragments", 4)), 4))
        self.gateway_retry_seconds = max(
            10.0, float(mesh.get("store_forward_retry_seconds", 300.0))
        )
        self.gateway_retry_max_seconds = max(
            self.gateway_retry_seconds,
            float(mesh.get("store_forward_retry_max_seconds", 3600.0)),
        )
        self.gateway_ttl_hours = max(
            0.1, float(mesh.get("store_forward_ttl_hours", 24.0))
        )
        self.gateway_max_pending = max(
            10, int(mesh.get("store_forward_max_pending", 500))
        )
        self.gateway_max_attempts = max(
            1, int(mesh.get("store_forward_max_attempts", 30))
        )
        self.message_sync_batch_size = max(
            1, min(int(mesh.get("message_sync_batch_size", 10)), 50)
        )
        self.position_history_sync_batch_size = max(
            1,
            min(
                int(
                    mesh.get(
                        "position_history_sync_batch_size",
                        self.message_sync_batch_size,
                    )
                ),
                50,
            ),
        )
        # 2.5.0: latest positions are answered in pages of this size (see PREQ).
        self.position_sync_batch_size = max(1, min(int(mesh.get("position_sync_batch_size", self.position_history_sync_batch_size)), 50))
        value = mesh.get("forward_inbound_to")
        self.forward_inbound_to = int(value) if value not in (None, "", 0) else None
        self.lorad_host = str(config.get("api_host", "127.0.0.1"))
        self.lorad_port = int(config.get("api_port", 8765))
        db_path = Path(config["database"])
        self.store = BridgeStore(db_path)
        self.catalog = NodeCatalog(db_path)
        self.position_store = PositionStore(db_path)
        self.interrupted_pending = self.store.interrupt_pending(self.route_key)
        recovered_gateway = self.store.recover_gateway_outbox(self.route_key)
        seeded_events = self.store.seed_message_events(self.route_key, self.network_name)
        if recovered_gateway:
            LOG.info("Gjenopptar %s gatewaymelding(er) i Base-kø", recovered_gateway)
        if seeded_events:
            LOG.info("Opprettet %s start-hendelser for meldingssynkronisering", seeded_events)
        self.interface: Any = None
        self.online = False
        self.last_error = ""
        self.last_rx = ""
        self.last_tx = ""
        self.local_num = 0
        self.local_id = ""
        self.local_name = "Meshtastic"
        self.local_short_name = ""
        self.stop_event = threading.Event()
        self.connection_lost = threading.Event()
        self.send_lock = threading.Lock()
        self.control_auth = ControlAuthenticator.from_environment(
            LC3ReplayStore(db_path)
        )
        if self.control_auth.enabled:
            LOG.info(
                "LC3-auth konfigurert (send=%s, required=%s, key_id=%s)",
                self.control_auth.send_authenticated,
                self.control_auth.require_authenticated,
                self.control_auth.key_id,
            )

        cursor = self.store.get_state_int(self.cursor_key)
        if cursor is None:
            cursor = self.store.max_message_id()
            self.store.set_state_int(self.cursor_key, cursor)
        self.ws_cursor = cursor

        pub.subscribe(self._on_receive_text, "meshtastic.receive.text")
        pub.subscribe(self._on_receive_position, "meshtastic.receive.position")
        pub.subscribe(self._on_connection, "meshtastic.connection.established")
        pub.subscribe(self._on_connection_lost, "meshtastic.connection.lost")
        pub.subscribe(self._on_node_updated, "meshtastic.node.updated")

    def start(self) -> None:
        threading.Thread(target=self._mesh_loop, name="meshtastic", daemon=True).start()
        threading.Thread(target=self._waveshare_poll_loop, name="ws-poll", daemon=True).start()
        threading.Thread(target=self._pending_loop, name="mesh-ack", daemon=True).start()

    def stop(self) -> None:
        self.stop_event.set()
        try:
            if self.interface is not None:
                self.interface.close()
        except Exception:
            LOG.exception("Kunne ikke lukke Meshtastic-grensesnittet")

    def _bind_receive_interface(self, interface: Any) -> None:
        self.interface = interface

    def _mesh_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.connection_lost.clear()
                LOG.info("Kobler til Meshtastic-radio på %s", self.serial_port)
                self.interface = ObservedSerialInterface(
                    devPath=self.serial_port,
                    _guto_bind_interface=self._bind_receive_interface,
                )
                self.online = True
                self.last_error = ""
                self._refresh_identity()
                self._sync_node_catalog()
                LOG.info(
                    "Meshtastic tilkoblet: %s (%s), node %s",
                    self.local_name,
                    self.local_id or "ukjent ID",
                    self.local_num,
                )
                while not self.stop_event.wait(0.5):
                    if self.connection_lost.is_set():
                        raise ConnectionError("Forbindelsen til Meshtastic-radioen ble brutt")
                    failure = transport_failure(self.interface)
                    if failure:
                        raise ConnectionError("Meshtastic-mottak utilgjengelig: " + failure)
            except Exception as exc:
                self.online = False
                self.last_error = f"{type(exc).__name__}: {exc}"
                LOG.exception("Meshtastic-feil; prøver igjen om 5 sekunder")
                try:
                    if self.interface is not None:
                        self.interface.close()
                except Exception:
                    pass
                self.interface = None
                self.stop_event.wait(5)

    def _refresh_identity(self) -> None:
        if self.interface is None:
            return
        try:
            info = getattr(self.interface, "myInfo", None)
            for attr in ("my_node_num", "myNodeNum"):
                value = getattr(info, attr, None)
                if value:
                    self.local_num = int(value)
                    break
            if not self.local_num:
                local_node = getattr(self.interface, "localNode", None)
                value = getattr(local_node, "nodeNum", None)
                if value:
                    self.local_num = int(value)
        except Exception:
            LOG.exception("Kunne ikke lese lokal node-ID")
        if self.local_num:
            self.local_id = f"!{self.local_num:08x}"
        try:
            node = self.interface.nodesByNum.get(self.local_num, {})
            user = node.get("user", {}) if isinstance(node, dict) else {}
            self.local_name = (
                user.get("longName")
                or user.get("shortName")
                or self.local_id
                or "Meshtastic"
            )
            self.local_short_name = str(user.get("shortName") or "")
            self.local_id = user.get("id") or self.local_id
        except Exception:
            pass

    def _on_connection(self, interface: Any, topic: Any = None) -> None:
        # Initial construction is attested by _mesh_loop; ignore stale callbacks.
        if interface is not self.interface:
            return
        self.online = True
        self.connection_lost.clear()
        self._refresh_identity()
        self._sync_node_catalog()

    def _on_connection_lost(self, interface: Any, topic: Any = None) -> None:
        if interface is not self.interface:
            return
        self.online = False
        self.connection_lost.set()

    def _on_node_updated(
        self,
        node: Any = None,
        interface: Any = None,
    ) -> None:
        """Handle both old and new Meshtastic node-update callback shapes.

        Recent Meshtastic releases publish both ``node`` and ``interface``.
        Listing ``interface`` explicitly is important because pypubsub validates
        subscriber argument names before dispatch and does not treat ``**kwargs``
        as an accepted optional topic argument.
        """
        if interface is not None and interface is not self.interface:
            return
        try:
            self._sync_node_catalog()
        except Exception:
            LOG.exception("Kunne ikke oppdatere varig nodekatalog")

    @staticmethod
    def _decoded_position(packet: dict[str, Any]) -> dict[str, Any] | None:
        """Return the decoded Meshtastic position mapping when present.

        Current Meshtastic releases publish ``decoded.position`` on the
        ``meshtastic.receive.position`` topic.  Accepting a coordinate mapping
        directly in ``decoded`` as a conservative fallback keeps synthetic
        tests and older packet shapes useful without decoding raw protobuf
        payloads in LoRa Chat.
        """
        decoded = packet.get("decoded")
        if not isinstance(decoded, dict):
            return None
        position = decoded.get("position")
        if isinstance(position, dict):
            return position
        coordinate_names = {
            "latitudeI", "longitudeI", "latitude_i", "longitude_i",
            "latitude", "longitude",
        }
        if any(name in decoded for name in coordinate_names):
            return decoded
        return None

    def _on_receive_position(
        self,
        packet: dict[str, Any],
        interface: Any = None,
    ) -> None:
        """Validate and persist a decoded Meshtastic position packet.

        This callback atomically appends a deduplicated history point and
        updates the local latest-position snapshot when the observation is
        newer or better.  It deliberately does not transmit from the receive
        callback; Base-to-Mobile synchronization remains a separate bounded
        control exchange.
        """
        if interface is not None and interface is not self.interface:
            return
        if interface is not None:
            self.interface = interface
        try:
            if not isinstance(packet, dict):
                return
            position = self._decoded_position(packet)
            if position is None:
                LOG.debug("Ignorerer posisjonshendelse uten dekodet posisjon")
                return

            source_num_raw = packet.get("from")
            source_num = int(source_num_raw) if source_num_raw not in (None, "") else 0
            if self.local_num and source_num == self.local_num:
                return
            source_id = str(packet.get("fromId") or "").strip()
            if not source_id and source_num:
                source_id = f"!{source_num:08x}"
            if not source_id:
                LOG.warning("Avviser Meshtastic-posisjon uten avsender-ID")
                return

            result = self.position_store.upsert_latest(
                self.route_key,
                source_id,
                position,
                num=source_num if source_num else None,
                packet_rx_epoch=packet.get("rxTime"),
                source="meshtastic.receive.position",
                packet_id=packet.get("id") or "",
                channel=packet.get("channel"),
                rx_rssi=packet.get("rxRssi"),
                rx_snr=packet.get("rxSnr"),
            )
            if result in {"created", "updated"}:
                self.last_rx = now_iso()
                self._sync_node_catalog()
                LOG.info(
                    "Meshtastic-posisjon %s for %s på %s",
                    "lagret" if result == "created" else "oppdatert",
                    source_id,
                    self.route_key,
                )
            elif result == "suspicious":
                LOG.warning(
                    "Avviser mistenkelig Meshtastic-posisjon fra %s "
                    "(presisjonsmidtpunkt-signatur)",
                    source_id,
                )
            elif result == "invalid":
                LOG.warning("Avviser ugyldig Meshtastic-posisjon fra %s", source_id)
        except Exception as exc:
            self.last_error = f"Posisjonsfeil: {type(exc).__name__}: {exc}"
            LOG.exception("Kunne ikke behandle Meshtastic-posisjon")

    @staticmethod
    def _decoded_text(packet: dict[str, Any]) -> str:
        decoded = packet.get("decoded", {})
        text = decoded.get("text")
        if isinstance(text, str):
            return text
        payload = decoded.get("payload")
        if isinstance(payload, bytes):
            return payload.decode("utf-8", errors="replace")
        if isinstance(payload, str):
            return payload
        return ""

    @staticmethod
    def _clean_node_name(value: Any) -> str:
        return " ".join(str(value or "").split())

    @classmethod
    def _unambiguous_node_label(
        cls,
        node_num: int,
        fallback_id: str,
        nodes: list[dict[str, Any]],
    ) -> str:
        canonical_id = canonical_meshtastic_id(fallback_id, node_num=node_num)
        target: dict[str, Any] | None = None
        for node in nodes:
            try:
                candidate_num = int(node.get("num", -1))
            except (TypeError, ValueError):
                candidate_num = -1
            if candidate_num == node_num:
                target = node
                break
        if target is None:
            return canonical_id
        long_name = cls._clean_node_name(target.get("long_name"))
        short_name = cls._clean_node_name(target.get("short_name"))
        target_id = canonical_meshtastic_id(
            target.get("id") or target.get("node_id") or canonical_id,
            node_num=node_num,
        )
        ambiguous = False
        if long_name:
            for candidate in nodes:
                try:
                    candidate_num = int(candidate.get("num", -1))
                except (TypeError, ValueError):
                    candidate_num = -1
                candidate_name = cls._clean_node_name(
                    candidate.get("long_name")
                )
                if (
                    candidate_num != node_num
                    and candidate_name
                    and candidate_name.casefold() == long_name.casefold()
                ):
                    ambiguous = True
                    break
        if ambiguous:
            if short_name and short_name.casefold() != long_name.casefold():
                return f"{long_name} / {short_name} ({target_id})"
            return f"{long_name} ({target_id})"
        return long_name or short_name or target_id

    def _node_label(self, node_num: int, fallback_id: str = "") -> str:
        canonical_fallback = canonical_meshtastic_id(
            fallback_id, node_num=node_num
        )
        try:
            if self.interface is not None:
                nodes: list[dict[str, Any]] = []
                for candidate_num, candidate in list(self.interface.nodesByNum.items()):
                    if not isinstance(candidate, dict):
                        continue
                    user = candidate.get("user", {})
                    nodes.append(
                        {
                            "num": int(candidate_num),
                            "id": user.get("id", f"!{int(candidate_num):08x}"),
                            "long_name": user.get("longName", ""),
                            "short_name": user.get("shortName", ""),
                        }
                    )
                if nodes:
                    return self._unambiguous_node_label(
                        node_num, canonical_fallback, nodes
                    )
        except Exception:
            pass
        catalog_nodes = self.catalog.list_nodes(self.route_key)
        if catalog_nodes:
            return self._unambiguous_node_label(
                node_num, canonical_fallback, catalog_nodes
            )
        return canonical_fallback

    def _live_nodes(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        if self.interface is None:
            return result
        try:
            for node_num, node in list(self.interface.nodesByNum.items()):
                user = node.get("user", {}) if isinstance(node, dict) else {}
                result.append(
                    {
                        "num": int(node_num),
                        "id": user.get("id", f"!{int(node_num):08x}"),
                        "long_name": user.get("longName", ""),
                        "short_name": user.get("shortName", ""),
                        "last_heard": node.get("lastHeard") if isinstance(node, dict) else None,
                        "snr": node.get("snr") if isinstance(node, dict) else None,
                        "last_updated": now_iso(),
                    }
                )
        except Exception:
            LOG.exception("Kunne ikke lese nodelisten")
        return result

    def _sync_node_catalog(self) -> None:
        nodes = self._live_nodes()
        if nodes:
            self.catalog.upsert_many(self.route_key, nodes, source=self.network_name)

    def nodes(self, since_revision: int = 0) -> list[dict[str, Any]]:
        self._sync_node_catalog()
        rows = self.catalog.list_nodes(self.route_key, since_revision)
        result: list[dict[str, Any]] = []
        for row in rows:
            result.append(
                {
                    "num": int(row["num"]),
                    "id": str(row["node_id"]),
                    "long_name": str(row.get("long_name", "")),
                    "short_name": str(row.get("short_name", "")),
                    "last_heard": row.get("last_heard"),
                    "snr": row.get("snr"),
                    "revision": int(row.get("revision", 0)),
                    "last_updated": str(row.get("last_updated", "")),
                }
            )
        return result

    def positions(self, since_revision: int = 0) -> list[dict[str, Any]]:
        """Return latest positions for this bridge route only."""
        return self.position_store.list_latest(
            self.route_key,
            since_revision=since_revision,
        )

    def position(self, node_id: Any) -> dict[str, Any] | None:
        """Return one latest position for this bridge route."""
        return self.position_store.get_latest(self.route_key, node_id)

    def position_status(self) -> dict[str, Any]:
        """Return route-scoped position metadata without coordinates."""
        return self.position_store.aggregate_status(self.route_key)

    def position_history(
        self,
        *,
        since_sequence: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Return one bounded history batch for this bridge route."""
        return self.position_store.history_since(
            self.route_key,
            since_sequence,
            limit,
        )

    def _client_protocol_key(self, waveshare_source: int) -> str:
        return f"client_protocol:{self.route_key}:{int(waveshare_source)}"

    def _remember_client_protocol(self, waveshare_source: int, protocol_name: str) -> None:
        value = "LC3" if str(protocol_name).upper() == "LC3" else "LC2"
        self.store.set_state(self._client_protocol_key(waveshare_source), value)

    def _client_protocol(self, waveshare_source: int) -> str:
        # Default to LC2 until the peer has explicitly sent an LC3 request.
        # This keeps Base-first upgrades safe for a still-running beta3a Mobile.
        return self.store.get_state(self._client_protocol_key(waveshare_source)) or "LC2"

    def _send_waveshare_control(self, destination: int, text: str) -> None:
        wire_text = self.control_auth.encode_outbound(text)
        frames = fragment_frame(
            wire_text,
            max_bytes=self.max_control_bytes,
            max_fragments=self.max_fragments,
        )
        policy = control_transport_policy(text, destination)
        for frame in frames:
            request = {
                "command": "send",
                "destination": int(destination),
                "text": frame,
            }
            request.update(policy)
            json_api_call(self.lorad_host, self.lorad_port, request)

    @staticmethod
    def _friendly_routing_reason(reason: str) -> str:
        values = {
            "NO_RESPONSE": "ingen svar fra mottakernoden",
            "NO_ROUTE": "ingen kjent rute",
            "MAX_RETRANSMIT": "maksimalt antall nye forsøk brukt",
            "DUTY_CYCLE_LIMIT": "sendebegrensning/duty cycle",
            "BAD_REQUEST": "ugyldig forespørsel",
            "NOT_AUTHORIZED": "ikke autorisert",
            "PKI_FAILED": "kryptering eller nøkkelkontroll feilet",
            "UKJENT_SVAR": "ukjent svar fra radioen",
        }
        return values.get(reason, reason.replace("_", " ").lower())

    @staticmethod
    def _gateway_retryable(reason: str) -> bool:
        return reason in {
            "NO_RESPONSE",
            "NO_ROUTE",
            "MAX_RETRANSMIT",
            "DUTY_CYCLE_LIMIT",
            "UKJENT_SVAR",
            "TIMEOUT",
            "RADIO_OFFLINE",
            "BRIDGE_RESTART",
        }

    def _gateway_retry_delay(self, attempts: int) -> float:
        """Exponential retry delay capped at the configured maximum."""
        exponent = max(0, min(int(attempts) - 1, 8))
        return min(
            self.gateway_retry_seconds * (2 ** exponent),
            self.gateway_retry_max_seconds,
        )

    @staticmethod
    def _queue_legacy(row: dict[str, Any] | None) -> bool:
        return bool(row and str(row.get("protocol", "LC3")).upper() == "LC2")

    def _notify_queue_state(self, row: dict[str, Any], detail: str = "") -> None:
        source = row.get("waveshare_source")
        if source in (None, "") or self._queue_legacy(row):
            return
        try:
            self._send_waveshare_control(
                int(source),
                encode_gateway_queued(
                    str(row["request_id"]),
                    self.route_key,
                    str(row.get("state", "queued")),
                    int(row.get("attempts", 0)),
                    row.get("next_attempt_epoch"),
                    detail or str(row.get("last_error", "")),
                ),
            )
        except Exception:
            LOG.exception("Kunne ikke sende Base-køstatus til Mobile")

    def _notify_gateway_final(
        self,
        row: dict[str, Any],
        *,
        ok: bool,
        packet_id: str = "",
        reason: str = "",
    ) -> None:
        source = row.get("waveshare_source")
        request_id = str(row.get("request_id") or "")
        if source in (None, "") or not request_id:
            return
        legacy = self._queue_legacy(row)
        destination = str(row.get("destination", "^all"))
        try:
            if ok:
                control = encode_gateway_delivered(
                    request_id,
                    self.route_key,
                    packet_id,
                    destination,
                    legacy=legacy,
                )
            else:
                control = encode_gateway_nak(
                    request_id,
                    self.route_key,
                    packet_id,
                    destination,
                    reason,
                    legacy=legacy,
                )
            self._send_waveshare_control(int(source), control)
        except Exception:
            LOG.exception("Kunne ikke sende sluttstatus for Base-kø")

    def _handle_gateway_failure(
        self,
        pending: dict[str, Any],
        *,
        reason_code: str,
        friendly: str,
    ) -> None:
        request_id = str(pending.get("request_id") or "")
        queue_row = self.store.gateway_request(request_id) if request_id else None
        message_uid = str(pending["message_uid"])
        if queue_row is None:
            self.store.update_message_status(
                message_uid,
                f"Ikke bekreftet: {friendly}",
                route=self.route_key,
            )
            source = pending.get("waveshare_source")
            if source not in (None, "") and request_id:
                try:
                    self._send_waveshare_control(
                        int(source),
                        encode_gateway_nak(
                            request_id,
                            self.route_key,
                            str(pending.get("packet_id", "")),
                            str(pending["destination"]),
                            friendly,
                            legacy=False,
                        ),
                    )
                except Exception:
                    LOG.exception("Kunne ikke sende Meshtastic-feil til Mobile")
            return

        attempts = int(queue_row.get("attempts", 0))
        expires = float(queue_row.get("expires_epoch", 0))
        can_retry = (
            self._gateway_retryable(reason_code)
            and attempts < self.gateway_max_attempts
            and expires > time.time()
        )
        if can_retry:
            status = f"Base-kø: nytt forsøk senere ({friendly})"
            updated = self.store.schedule_gateway_retry(
                request_id,
                delay_seconds=self._gateway_retry_delay(attempts),
                error=friendly,
                status=status,
            )
            if updated is not None:
                self._notify_queue_state(updated, friendly)
            LOG.warning(
                "Gatewayforespørsel %s beholdes i Base-kø etter %s",
                request_id,
                friendly,
            )
            return

        failed = self.store.complete_gateway_request(
            request_id,
            state="failed",
            status=f"Ikke levert: {friendly}",
            error=friendly,
        )
        if failed is not None:
            self._notify_gateway_final(
                failed,
                ok=False,
                packet_id=str(pending.get("packet_id", "")),
                reason=friendly,
            )
        LOG.warning("Gatewayforespørsel %s feilet endelig: %s", request_id, friendly)

    def _handle_mesh_response(self, context: dict[str, Any], packet: dict[str, Any]) -> None:
        packet_id = str(context.get("packet_id", ""))
        if not packet_id:
            return
        pending = self.store.pop_pending(packet_id, self.route_key)
        if pending is None:
            return
        pending["packet_id"] = packet_id
        ok, reason = parse_routing_result(packet)
        message_uid = str(pending["message_uid"])
        request_id = str(pending.get("request_id") or "")
        queue_row = self.store.gateway_request(request_id) if request_id else None
        if ok:
            if queue_row is not None:
                completed = self.store.complete_gateway_request(
                    request_id,
                    state="delivered",
                    status="Bekreftet av mottakernode",
                )
                if completed is not None:
                    self._notify_gateway_final(completed, ok=True, packet_id=packet_id)
            else:
                self.store.update_message_status(
                    message_uid,
                    "Bekreftet av mottakernode",
                    route=self.route_key,
                )
                source = pending.get("waveshare_source")
                if source not in (None, "") and request_id:
                    self._send_waveshare_control(
                        int(source),
                        encode_gateway_delivered(
                            request_id,
                            self.route_key,
                            packet_id,
                            str(pending["destination"]),
                        ),
                    )
            LOG.info("Meshtastic ACK for pakke %s", packet_id)
            return

        friendly = self._friendly_routing_reason(reason)
        self._handle_gateway_failure(
            pending,
            reason_code=reason,
            friendly=friendly,
        )
        LOG.warning("Meshtastic NAK for pakke %s: %s", packet_id, friendly)

    def _queue_gateway_message(
        self,
        *,
        request_id: str,
        destination: str | int,
        channel: int,
        text: str,
        source_label: str,
        waveshare_source: int | None,
        protocol_name: str,
        priority: int = 100,
    ) -> tuple[dict[str, Any], bool]:
        row, created = self.store.enqueue_gateway_request(
            request_id=request_id,
            route=self.route_key,
            waveshare_source=waveshare_source,
            destination=destination,
            channel=channel,
            text=text,
            source_label=source_label,
            protocol=protocol_name,
            ttl_hours=self.gateway_ttl_hours,
            priority=priority,
            max_pending=self.gateway_max_pending,
        )
        if created:
            destination_num = destination_to_num(destination)
            self.store.add_meshtastic(
                message_uid=str(row["message_uid"]),
                direction="sent",
                source=self.local_num,
                destination=destination_num,
                source_label=source_label,
                destination_label=(
                    "Broadcast"
                    if destination_num == BROADCAST_NUM
                    else self._node_label(destination_num)
                ),
                text=text,
                packet_rssi=None,
                snr=None,
                channel=channel,
                status="Lagret i Base-kø",
                network=self.network_name,
                route=self.route_key,
                gateway_request_id=request_id,
            )
        self._notify_queue_state(row, "lagret varig på Base")
        return row, created

    def _process_gateway_outbox(self) -> None:
        for expired in self.store.expire_gateway_requests(self.route_key):
            self._notify_queue_state(
                expired,
                "levetid utløpt – beholdt i Base-kø",
            )

        item = self.store.next_gateway_due(self.route_key)
        if item is None:
            return
        request_id = str(item["request_id"])
        if int(item.get("attempts", 0)) >= self.gateway_max_attempts:
            failed = self.store.complete_gateway_request(
                request_id,
                state="failed",
                status="Ikke levert: maksimalt antall Base-forsøk brukt",
                error="maksimalt antall Base-forsøk brukt",
            )
            if failed is not None:
                self._notify_gateway_final(
                    failed,
                    ok=False,
                    reason="maksimalt antall Base-forsøk brukt",
                )
            return
        if not self.online or self.interface is None:
            updated = self.store.schedule_gateway_retry(
                request_id,
                delay_seconds=self.gateway_retry_seconds,
                error="Meshtastic-radioen er frakoblet",
                status="Base-kø: venter på Meshtastic-radio",
            )
            if updated is not None:
                self._notify_queue_state(updated, "Meshtastic-radioen er frakoblet")
            return

        attempts = self.store.mark_gateway_sending(request_id)
        destination = str(item["destination"])
        try:
            packet_id = self.send_text(
                str(item["text"]),
                destination,
                int(item["channel"]),
                source_label=str(item["source_label"]),
                gateway_request_id=request_id,
                gateway_source=(
                    int(item["waveshare_source"])
                    if item.get("waveshare_source") not in (None, "")
                    else None
                ),
                logical_message_uid=str(item["message_uid"]),
                attempts=attempts,
            )
            direct = destination_to_num(destination) != BROADCAST_NUM
            current = self.store.gateway_request(request_id)
            # A synthetic/test interface or a very fast radio can invoke the
            # ACK callback before send_text() returns.  Do not overwrite an
            # already delivered, failed or rescheduled queue state.
            if direct and current is not None and current.get("state") == "sending":
                self.store.mark_gateway_waiting(
                    request_id, packet_id, "Venter på mottakernode"
                )
            elif not direct and current is not None and current.get("state") == "sending":
                self.store.complete_gateway_request(
                    request_id,
                    state="sent",
                    status="Overlevert til Meshtastic-radio",
                )
            source = item.get("waveshare_source")
            if source not in (None, ""):
                self._send_waveshare_control(
                    int(source),
                    encode_gateway_ack(
                        request_id,
                        self.route_key,
                        packet_id,
                        destination,
                        legacy=self._queue_legacy(item),
                    ),
                )
        except Exception as exc:
            friendly = f"{type(exc).__name__}: {exc}"
            updated = self.store.schedule_gateway_retry(
                request_id,
                delay_seconds=self._gateway_retry_delay(attempts),
                error=friendly,
                status="Base-kø: sendefeil – prøver senere",
            )
            if updated is not None:
                self._notify_queue_state(updated, friendly)
            LOG.exception("Gatewayforespørsel %s beholdes etter sendefeil", request_id)

    def _pending_loop(self) -> None:
        while not self.stop_event.wait(1.0):
            try:
                # A queued request is already reset to 'queued' on service start.
                remaining: list[dict[str, Any]] = []
                for row in self.interrupted_pending:
                    request_id = str(row.get("request_id") or "")
                    if request_id and self.store.gateway_request(request_id) is not None:
                        continue
                    source = row.get("waveshare_source")
                    if source in (None, "") or not request_id:
                        self.store.update_message_status(
                            str(row["message_uid"]),
                            "Ikke bekreftet: brotjenesten startet på nytt",
                            route=self.route_key,
                        )
                        continue
                    try:
                        self._send_waveshare_control(
                            int(source),
                            encode_gateway_nak(
                                request_id,
                                self.route_key,
                                str(row["packet_id"]),
                                str(row["destination"]),
                                "brotjenesten startet på nytt før kvittering",
                            ),
                        )
                    except Exception:
                        remaining.append(row)
                self.interrupted_pending = remaining

                for row in self.store.expire_pending(self.route_key):
                    row["packet_id"] = str(row.get("packet_id", ""))
                    self._handle_gateway_failure(
                        row,
                        reason_code="TIMEOUT",
                        friendly="tidsavbrudd uten kvittering fra mottakernoden",
                    )

                self._process_gateway_outbox()
            except Exception as exc:
                streak = (getattr(self, "_pending_lock_streak", 0) + 1) if is_sqlite_lock_error(exc) else 0
                self._pending_lock_streak = streak
                if 0 < streak < PENDING_LOCK_WARN_LIMIT:
                    LOG.warning(
                        "Databasen er låst av en annen tjeneste (%s. gang på rad); "
                        "pending/kø-loop prøver igjen om ett sekund",
                        streak,
                    )
                else:
                    LOG.exception(
                        "Feil i Meshtastic pending/kø-loop; prøver igjen om ett sekund"
                    )
            else:
                self._pending_lock_streak = 0

    def _handle_gateway_control(self, row: dict[str, Any]) -> bool:
        source = int(row.get("source", 0))
        raw_text = str(row.get("text", ""))
        control = parse_control(raw_text)
        if control and control.get("command") == "FRAGMENT":
            try:
                assembled = self.store.add_control_fragment(
                    route=self.route_key,
                    waveshare_source=source,
                    control=control,
                    max_fragments=self.max_fragments,
                )
            except Exception as exc:
                LOG.warning("Avviser ugyldig LC3-fragment fra %s: %s", source, exc)
                return True
            if assembled is None:
                return True
            raw_text = assembled
        try:
            raw_text, _verified = self.control_auth.decode_inbound(
                raw_text,
                live=True,
            )
        except ValueError as exc:
            if raw_text.startswith("~L3|"):
                if not self.control_auth.enabled:
                    # 2.5.0: LC3 control belongs to the parity bridge; this one has no keys.
                    LOG.debug("Ignorerer LC3-kontroll fra %s: ikke paritetsrute", source)
                    return True
                LOG.warning("Avviser LC3-kontroll fra %s: %s", source, exc)
                return True
            return False
        control = parse_control(raw_text)
        if not control or control.get("route") != self.route_key:
            return False
        command = str(control.get("command", ""))
        request_id = str(control.get("request_id", ""))
        protocol_name = str(control.get("protocol", "LC3"))
        legacy = protocol_name == "LC2"
        if source:
            self._remember_client_protocol(source, protocol_name)
        try:
            if command == "SEND":
                self._queue_gateway_message(
                    request_id=request_id,
                    destination=control.get("destination", "^all"),
                    channel=int(control.get("channel", self.channel_index)),
                    text=str(control["text"]),
                    source_label=f"Waveshare {source}",
                    waveshare_source=source,
                    protocol_name=protocol_name,
                )
                return True
            if command == "NREQ":
                since = int(control.get("since_revision", 0))
                nodes = self.nodes(since)
                for node in nodes:
                    self._send_waveshare_control(
                        source,
                        encode_node(
                            request_id,
                            self.route_key,
                            int(node["num"]),
                            str(node["id"]),
                            str(node.get("short_name", "")),
                            str(node.get("long_name", "")),
                            revision=int(node.get("revision", 0)),
                            last_heard=node.get("last_heard"),
                            snr=node.get("snr"),
                            legacy=legacy,
                        ),
                    )
                self._send_waveshare_control(
                    source,
                    encode_nodes_done(
                        request_id,
                        self.route_key,
                        len(nodes),
                        total_count=self.catalog.count(self.route_key),
                        revision=self.catalog.current_revision(self.route_key),
                        legacy=legacy,
                    ),
                )
                return True
            if command == "IREQ":
                self._refresh_identity()
                self._sync_node_catalog()
                self._send_waveshare_control(
                    source,
                    encode_info(
                        request_id,
                        self.route_key,
                        APP_VERSION,
                        self.network_name,
                        self.online,
                        self.catalog.count(self.route_key),
                        legacy=legacy,
                    ),
                )
                if not legacy and self.local_id:
                    self._send_waveshare_control(
                        source,
                        encode_gateway_identity(
                            request_id,
                            self.route_key,
                            self.local_id,
                            self.local_name,
                            self.local_short_name,
                        ),
                    )
                return True
            if command == "PREQ":
                since = int(control.get("since_revision", 0))
                # 2.5.0: one page, so every answer and PD get out within their lifetime.
                rows = self.position_store.list_latest(
                    self.route_key, since_revision=since
                )
                page = rows[: self.position_sync_batch_size]
                while page and len(page) < len(rows) and int(rows[len(page)].get("revision", 0)) == int(page[-1].get("revision", 0)):
                    page.append(rows[len(page)])
                page_revision = int(page[-1].get("revision", 0)) if page else None
                positions = list(page)
                for position in positions:
                    self._send_waveshare_control(
                        source,
                        encode_position_sync(
                            request_id,
                            self.route_key,
                            int(position.get("revision", 0)),
                            position,
                        ),
                    )
                self._send_waveshare_control(
                    source,
                    encode_positions_done(
                        request_id,
                        self.route_key,
                        page_revision if page_revision is not None else self.position_store.current_revision(self.route_key),
                        len(positions),
                    ),
                )
                return True
            if command == "HREQ":
                since = int(control.get("since_sequence", 0))
                limit = int(
                    control.get(
                        "limit",
                        self.position_history_sync_batch_size,
                    )
                )
                positions, more = self.position_store.history_since(
                    self.route_key,
                    since,
                    limit,
                )
                last_sequence = since
                for position in positions:
                    last_sequence = int(position.get("sequence", last_sequence))
                    self._send_waveshare_control(
                        source,
                        encode_position_history_sync(
                            request_id,
                            self.route_key,
                            last_sequence,
                            position,
                        ),
                    )
                if not positions and not more:
                    last_sequence = self.position_store.current_history_sequence(
                        self.route_key
                    )
                self._send_waveshare_control(
                    source,
                    encode_position_history_done(
                        request_id,
                        self.route_key,
                        last_sequence,
                        len(positions),
                        more,
                    ),
                )
                return True
            if command == "MREQ":
                events, more = self.store.message_events_since(
                    self.route_key,
                    int(control.get("since_sequence", 0)),
                    int(control.get("limit", self.message_sync_batch_size)),
                )
                last_sequence = int(control.get("since_sequence", 0))
                for event in events:
                    last_sequence = int(event["sequence"])
                    self._send_waveshare_control(
                        source,
                        encode_message_sync(
                            request_id,
                            self.route_key,
                            last_sequence,
                            str(event["event_type"]),
                            dict(event["payload"]),
                        ),
                    )
                self._send_waveshare_control(
                    source,
                    encode_message_done(
                        request_id,
                        self.route_key,
                        last_sequence,
                        len(events),
                        more,
                    ),
                )
                return True
        except Exception as exc:
            LOG.exception("Strukturert gatewaykommando feilet")
            if source and request_id:
                try:
                    self._send_waveshare_control(
                        source,
                        encode_gateway_error(
                            request_id,
                            self.route_key,
                            f"{type(exc).__name__}: {exc}",
                            legacy=legacy,
                        ),
                    )
                except Exception:
                    LOG.exception("Kunne ikke sende gateway-feilmelding")
            return True
        return False

    def _on_receive_text(self, packet: dict[str, Any], interface: Any = None) -> None:
        if interface is not None and interface is not self.interface:
            return
        try:
            text = self._decoded_text(packet).strip()
            if not text:
                return
            source = int(packet.get("from", 0))
            if self.local_num and source == self.local_num:
                return
            destination = int(packet.get("to", BROADCAST_NUM))
            source_id = str(packet.get("fromId", ""))
            source_label = self._node_label(source, source_id)
            destination_label = (
                "Broadcast"
                if destination == BROADCAST_NUM
                else self._node_label(destination, str(packet.get("toId", "")))
            )
            packet_id = packet.get("id") or uuid.uuid4().hex[:12]
            rssi_raw = packet.get("rxRssi")
            snr_raw = packet.get("rxSnr")
            channel = int(packet.get("channel", self.channel_index))
            rssi = int(rssi_raw) if rssi_raw is not None else None
            snr = float(snr_raw) if snr_raw is not None else None
            self.store.add_meshtastic(
                message_uid=f"{self.uid_prefix}-{packet_id}",
                direction="received",
                source=source,
                destination=destination,
                source_label=source_label,
                destination_label=destination_label,
                text=text,
                packet_rssi=rssi,
                snr=snr,
                channel=channel,
                status=f"Mottatt ({self.network_name})",
                network=self.network_name,
                route=self.route_key,
            )
            self._sync_node_catalog()
            self.last_rx = now_iso()
            LOG.info(
                "Meshtastic mottatt fra %s (%s UTF-8-byte)",
                source_label, len(text.encode("utf-8")),
            )

            if self.forward_inbound_to is not None:
                forwarded = None
                if self.structured_gateway:
                    peer_protocol = self._client_protocol(self.forward_inbound_to)
                    forwarded = encode_mesh_in(
                        self.route_key,
                        source_id or f"!{source:08x}",
                        source_label,
                        "^all" if destination == BROADCAST_NUM else destination,
                        channel,
                        text,
                        message_uid=f"{self.uid_prefix}-{packet_id}",
                        legacy=peer_protocol != "LC3",
                    )
                if forwarded is None:
                    forwarded = f"[{self.forward_tag} {source_label}] {text}"
                self._send_waveshare_control(self.forward_inbound_to, forwarded)
                LOG.info(
                    "Videresendt Meshtastic-melding til Waveshare-adresse %s",
                    self.forward_inbound_to,
                )
        except Exception as exc:
            self.last_error = f"Mottaksfeil: {type(exc).__name__}: {exc}"
            LOG.exception("Kunne ikke behandle Meshtastic-melding")

    def send_text(
        self,
        text: str,
        destination: str | int = "^all",
        channel_index: int | None = None,
        source_label: str | None = None,
        gateway_request_id: str = "",
        gateway_source: int | None = None,
        logical_message_uid: str = "",
        attempts: int = 1,
    ) -> str:
        text = text.strip()
        if not text:
            raise ValueError("Meldingen er tom")
        if len(text.encode("utf-8")) > 220:
            raise ValueError("Meshtastic-meldingen er for lang; maks 220 UTF-8-byte")
        if not self.online or transport_failure(self.interface):
            raise RuntimeError("Meshtastic-radioen er ikke tilkoblet")
        channel = self.channel_index if channel_index is None else int(channel_index)
        destination_num = destination_to_num(destination)
        direct = destination_num != BROADCAST_NUM
        context: dict[str, Any] = {"packet_id": "", "early_response": None}
        context_lock = threading.Lock()

        def onAckNak(packet: dict[str, Any]) -> None:
            # Meshtastic normally invokes this asynchronously. Keep the code
            # correct even if a very fast response arrives before sendText()
            # has returned the packet ID and the pending row has been stored.
            with context_lock:
                if not context.get("packet_id"):
                    context["early_response"] = packet
                    return
            self._handle_mesh_response(context, packet)

        with self.send_lock:
            packet = self.interface.sendText(
                text,
                destinationId=destination,
                wantAck=direct,
                onResponse=onAckNak if direct else None,
                channelIndex=channel,
            )
        packet_id = str(getattr(packet, "id", None) or uuid.uuid4().hex[:12])
        # Publish the packet ID to callbacks only after the pending row exists.
        # Until then the callback buffers its response under context_lock.
        destination_label = (
            "Broadcast" if not direct else self._node_label(destination_num)
        )
        message_uid = logical_message_uid or f"{self.uid_prefix}-{packet_id}"
        status = "Venter på mottakernode" if direct else "Overlevert til Meshtastic-radio"
        self.store.add_meshtastic(
            message_uid=message_uid,
            direction="sent",
            source=self.local_num,
            destination=destination_num,
            source_label=source_label or self.local_name,
            destination_label=destination_label,
            text=text,
            packet_rssi=None,
            snr=None,
            channel=channel,
            status=status,
            network=self.network_name,
            route=self.route_key,
            gateway_request_id=gateway_request_id,
            attempts=attempts,
        )
        early_response: dict[str, Any] | None = None
        if direct:
            self.store.add_pending(
                packet_id=packet_id,
                message_uid=message_uid,
                route=self.route_key,
                request_id=gateway_request_id,
                waveshare_source=gateway_source,
                destination=destination,
                deadline_epoch=time.time() + self.mesh_ack_timeout,
            )
            with context_lock:
                context["packet_id"] = packet_id
                early = context.get("early_response")
                if isinstance(early, dict):
                    early_response = early
                    context["early_response"] = None
        else:
            with context_lock:
                context["packet_id"] = packet_id
        if early_response is not None:
            self._handle_mesh_response(context, early_response)
        self.last_tx = now_iso()
        LOG.info(
            "Meshtastic sendt til %s (%s UTF-8-byte)",
            destination_label, len(text.encode("utf-8")),
        )
        return packet_id

    def _waveshare_poll_loop(self) -> None:
        while not self.stop_event.wait(1.0):
            try:
                row = self.store.next_received_waveshare(self.ws_cursor)
                if row is None:
                    continue
                row_id = int(row["id"])
                text = str(row.get("text", ""))
                destination = int(row.get("destination", 0))
                if destination == self.gateway_address:
                    handled = self._handle_gateway_control(row)
                    if not handled and text.startswith(self.command_prefix):
                        body = text[len(self.command_prefix) :].strip()
                        if body:
                            source = int(row.get("source", 0))
                            self.send_text(
                                f"[WS-{source}] {body}",
                                source_label=f"Waveshare {source}",
                            )
                self.ws_cursor = row_id
                self.store.set_state_int(self.cursor_key, self.ws_cursor)
            except Exception as exc:
                self.last_error = f"Gateway-feil: {type(exc).__name__}: {exc}"
                LOG.exception("Kunne ikke behandle Waveshare→Meshtastic")
                self.stop_event.wait(3)

    def status(self) -> dict[str, Any]:
        self._refresh_identity()
        self._sync_node_catalog()
        gateway_counts = self.store.gateway_counts(self.route_key)
        receive_health = receive_health_snapshot(self.interface, self.online)
        return {
            "online": self.online and receive_health["state"] != "DISCONNECTED",
            "receive_health": receive_health,
            "serial_port": self.serial_port,
            "network_name": self.network_name,
            "cursor_key": self.cursor_key,
            "local_num": self.local_num,
            "local_id": self.local_id,
            "local_name": self.local_name,
            "local_short_name": self.local_short_name,
            "channel_index": self.channel_index,
            "node_count": self.catalog.count(self.route_key),
            "node_revision": self.catalog.current_revision(self.route_key),
            "last_rx": self.last_rx,
            "last_tx": self.last_tx,
            "last_error": self.last_error,
            "forward_inbound_to": self.forward_inbound_to,
            "command_prefix": self.command_prefix,
            "route_key": self.route_key,
            "service_version": APP_VERSION,
            "structured_gateway": self.structured_gateway,
            "mesh_ack_timeout_seconds": self.mesh_ack_timeout,
            "lc3_max_fragments": self.max_fragments,
            "gateway_store_forward_pending": gateway_counts.get("pending", 0),
            "gateway_store_forward_counts": gateway_counts,
            "gateway_store_forward_retry_seconds": self.gateway_retry_seconds,
            "gateway_store_forward_retry_max_seconds": self.gateway_retry_max_seconds,
            "gateway_store_forward_ttl_hours": self.gateway_ttl_hours,
            "gateway_store_forward_max_pending": self.gateway_max_pending,
            "gateway_store_forward_max_attempts": self.gateway_max_attempts,
            "message_sync_batch_size": self.message_sync_batch_size,
            "position_history_sync_batch_size": (
                self.position_history_sync_batch_size
            ),
            "position_status": self.position_status(),
            "protocol": "LC3",
            "capability_policy": dict(self.capability_view),
        }


class ApiHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        bridge: MeshBridge = self.server.bridge  # type: ignore[attr-defined]
        try:
            request = json.loads(self.rfile.readline(1024 * 1024).decode("utf-8"))
            command = request.get("command")
            if command == "status":
                response = {"ok": True, "status": bridge.status()}
            elif command == "nodes":
                since = int(request.get("since_revision", 0))
                response = {
                    "ok": True,
                    "nodes": bridge.nodes(since),
                    "revision": bridge.catalog.current_revision(bridge.route_key),
                    "total_count": bridge.catalog.count(bridge.route_key),
                }
            elif command == "positions":
                since = int(request.get("since_revision", 0))
                response = {
                    "ok": True,
                    "positions": bridge.positions(since),
                    "revision": bridge.position_store.current_revision(
                        bridge.route_key
                    ),
                    "total_count": bridge.position_store.count(bridge.route_key),
                    "route_key": bridge.route_key,
                }
            elif command == "position":
                node_id = request.get("node_id")
                if node_id in (None, ""):
                    raise ValueError("node_id mangler")
                position = bridge.position(node_id)
                response = {
                    "ok": True,
                    "found": position is not None,
                    "position": position,
                    "revision": bridge.position_store.current_revision(
                        bridge.route_key
                    ),
                    "route_key": bridge.route_key,
                }
            elif command == "position_status":
                response = {
                    "ok": True,
                    "position_status": bridge.position_status(),
                }
            elif command == "position_history":
                since = int(request.get("since_sequence", 0))
                limit = int(request.get("limit", 50))
                positions, more = bridge.position_history(
                    since_sequence=since,
                    limit=limit,
                )
                response = {
                    "ok": True,
                    "positions": positions,
                    "sequence": (
                        int(positions[-1]["sequence"])
                        if positions
                        else bridge.position_store.current_history_sequence(
                            bridge.route_key
                        )
                    ),
                    "more": more,
                    "total_count": bridge.position_store.history_count(
                        bridge.route_key
                    ),
                    "route_key": bridge.route_key,
                }
            elif command == "outbox":
                response = {
                    "ok": True,
                    "outbox": bridge.store.gateway_outbox_rows(bridge.route_key),
                }
            elif command == "outbox_history":
                response = {
                    "ok": True,
                    "history": bridge.store.gateway_queue_history(
                        str(request["request_id"]),
                        bridge.route_key,
                        int(request.get("limit", 50)),
                    ),
                }
            elif command == "retry":
                ok = bridge.store.retry_gateway_request(
                    str(request["request_id"]), bridge.route_key
                )
                response = {"ok": ok, "error": "Fant ikke meldingen i Base-køen"}
            elif command == "pause":
                ok = bridge.store.pause_gateway_request(
                    str(request["request_id"]), bridge.route_key
                )
                response = {
                    "ok": ok,
                    "error": "Meldingen kunne ikke pauses (den kan være aktiv eller ferdig)",
                }
            elif command == "resume":
                ok = bridge.store.resume_gateway_request(
                    str(request["request_id"]), bridge.route_key
                )
                response = {
                    "ok": ok,
                    "error": "Fant ikke en pauset melding i Base-køen",
                }
            elif command == "renew":
                ok = bridge.store.renew_gateway_request(
                    str(request["request_id"]),
                    bridge.route_key,
                    ttl_hours=float(
                        request.get("ttl_hours", bridge.gateway_ttl_hours)
                    ),
                )
                response = {
                    "ok": ok,
                    "error": "Fant ikke en utløpt, beholdt melding i Base-køen",
                }
            elif command == "cancel":
                ok = bridge.store.cancel_gateway_request(
                    str(request["request_id"]), bridge.route_key
                )
                response = {"ok": ok, "error": "Fant ikke meldingen i Base-køen"}
            elif command == "queue":
                destination = request.get("destination", "^all")
                request_id = str(request.get("request_id") or uuid.uuid4().hex[:12])
                row, created = bridge._queue_gateway_message(
                    request_id=request_id,
                    destination=destination,
                    channel=int(request.get("channel_index", bridge.channel_index)),
                    text=str(request["text"]),
                    source_label=str(request.get("source_label") or bridge.local_name),
                    waveshare_source=None,
                    protocol_name="LC3",
                    priority=int(request.get("priority", 100)),
                )
                response = {
                    "ok": True,
                    "request_id": request_id,
                    "queued": True,
                    "created": created,
                    "state": row.get("state"),
                }
            elif command == "send":
                destination = request.get("destination", "^all")
                packet_id = bridge.send_text(
                    str(request["text"]),
                    destination,
                    int(request.get("channel_index", bridge.channel_index)),
                )
                response = {
                    "ok": True,
                    "packet_id": packet_id,
                    "ack_expected": destination_to_num(destination) != BROADCAST_NUM,
                }
            else:
                response = {"ok": False, "error": "Ukjent kommando"}
        except Exception as exc:
            response = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        self.wfile.write((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))


class ApiServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def verify_request(self, request: Any, client_address: Any) -> bool:
        # Defense in depth: hardware profiles already require 127.0.0.1, but
        # reject non-loopback peers even if a legacy/custom config binds wider.
        return is_loopback_client(client_address)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    from hardware_profile_runtime import load_runtime_config

    config = load_runtime_config(Path(args.config))
    bridge = MeshBridge(config)
    bridge.start()
    server = ApiServer((bridge.api_host, bridge.api_port), ApiHandler)
    server.bridge = bridge  # type: ignore[attr-defined]

    def request_stop(signum: int, frame: Any) -> None:
        LOG.info("Stoppsignal mottatt")
        bridge.stop()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    LOG.info("Meshtastic API lytter på %s:%s", bridge.api_host, bridge.api_port)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        bridge.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
