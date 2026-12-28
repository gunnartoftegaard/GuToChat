"""MESHCORE253: BridgeStore moved verbatim out of meshbridge.py, so the MeshCore adapter can use the same
message storage without importing the Meshtastic driver. meshbridge.py imports it from here; the class is
unchanged (tests/test_meshcore_f3.py compares it with 2.5.2)."""
from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import sqlite3
import time
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from message_store import MessageStore
from sqlite_resilience import sqlite_locked_retry

BROADCAST_NUM = 0xFFFFFFFF
LOG = logging.getLogger("meshbridge")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class BridgeStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_journal()
        # Ensure the shared message table exists even when systemd happens to
        # start a Meshtastic bridge before lorad has initialized the database.
        MessageStore(self.db_path)
        self._init_db()

    def _initialize_journal(self) -> None:
        """OFFLINE REVIEW: establish WAL at startup, closing on every exit."""
        def initialize() -> None:
            con = sqlite3.connect(self.db_path, timeout=10)
            try:
                con.execute("PRAGMA busy_timeout=5000")
                mode = con.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise RuntimeError("BridgeStore WAL initialization failed")
            finally:
                con.close()

        sqlite_locked_retry(
            initialize, label="BridgeStore WAL initialization", logger=LOG
        )

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=10)
        try:
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA busy_timeout=5000")
            mode = con.execute("PRAGMA journal_mode").fetchone()[0]
            if str(mode).lower() != "wal":
                raise RuntimeError("BridgeStore requires initialized WAL")
            return con
        except BaseException:
            con.close()
            raise

    @contextmanager
    def _connection(self):
        """Transaction context that always closes the SQLite connection.

        ``sqlite3.Connection`` as a context manager commits or rolls back the
        transaction, but does not close the connection.  Bridge/status paths
        are long-lived processes, so relying on cyclic/GC cleanup can retain
        database and WAL file descriptors for an unbounded interval.
        """
        con = self._connect()
        try:
            with con:
                yield con
        finally:
            con.close()

    @staticmethod
    def _columns(con: sqlite3.Connection, table: str) -> set[str]:
        return {str(row[1]) for row in con.execute(f"PRAGMA table_info({table})")}

    def _init_db(self) -> None:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            columns = self._columns(con, "messages")
            additions = {
                "network": "TEXT NOT NULL DEFAULT 'Waveshare'",
                "source_label": "TEXT",
                "destination_label": "TEXT",
                "snr": "REAL",
                "channel": "INTEGER",
                "gateway_request_id": "TEXT NOT NULL DEFAULT ''",
                "sync_origin": "TEXT NOT NULL DEFAULT ''",
                "remote_message_id": "INTEGER",
            }
            for name, definition in additions.items():
                if name not in columns:
                    con.execute(f"ALTER TABLE messages ADD COLUMN {name} {definition}")
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS bridge_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS mesh_pending (
                    packet_id TEXT PRIMARY KEY,
                    message_uid TEXT NOT NULL,
                    route TEXT NOT NULL,
                    request_id TEXT NOT NULL DEFAULT '',
                    waveshare_source INTEGER,
                    destination TEXT NOT NULL,
                    deadline_epoch REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_network ON messages(network)"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_mesh_pending_deadline "
                "ON mesh_pending(deadline_epoch)"
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS gateway_outbox (
                    request_id TEXT PRIMARY KEY,
                    route TEXT NOT NULL,
                    waveshare_source INTEGER,
                    destination TEXT NOT NULL,
                    channel INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    protocol TEXT NOT NULL DEFAULT 'LC3',
                    state TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    packet_id TEXT NOT NULL DEFAULT '',
                    next_attempt_epoch REAL NOT NULL,
                    expires_epoch REAL NOT NULL,
                    last_error TEXT NOT NULL DEFAULT '',
                    message_uid TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            gateway_columns = self._columns(con, "gateway_outbox")
            gateway_additions = {
                "priority": "INTEGER NOT NULL DEFAULT 100",
                "paused_at_epoch": "REAL",
                "last_attempt_epoch": "REAL",
            }
            for name, definition in gateway_additions.items():
                if name not in gateway_columns:
                    con.execute(
                        f"ALTER TABLE gateway_outbox ADD COLUMN {name} {definition}"
                    )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_gateway_outbox_due "
                "ON gateway_outbox(route, state, next_attempt_epoch)"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_gateway_outbox_expiry "
                "ON gateway_outbox(route, expires_epoch)"
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS message_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    route TEXT NOT NULL,
                    message_uid TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    created_epoch REAL
                )
                """
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_message_events_route_sequence "
                "ON message_events(route, sequence)"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_message_events_retention_epoch "
                "ON message_events(created_epoch, sequence)"
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS control_fragments (
                    route TEXT NOT NULL,
                    waveshare_source INTEGER NOT NULL,
                    transfer_id TEXT NOT NULL,
                    fragment_index INTEGER NOT NULL,
                    fragment_count INTEGER NOT NULL,
                    crc TEXT NOT NULL,
                    payload_text TEXT NOT NULL,
                    created_epoch REAL NOT NULL,
                    PRIMARY KEY(route, waveshare_source, transfer_id, fragment_index)
                )
                """
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_control_fragments_expiry "
                "ON control_fragments(created_epoch)"
            )

    @staticmethod
    def _append_queue_event(
        con: sqlite3.Connection,
        route: str,
        request_id: str,
        event_type: str,
        *,
        state: str = "",
        attempts: int = 0,
        detail: str = "",
    ) -> None:
        """Append privacy-safe Base-queue history without message text."""
        con.execute(
            """
            INSERT INTO queue_events(
                queue_kind, item_id, event_type, state, attempts, detail,
                occurred_at, occurred_epoch
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"gateway:{route}",
                str(request_id),
                str(event_type),
                str(state),
                max(0, int(attempts)),
                str(detail or "")[:500],
                now_iso(),
                time.time(),
            ),
        )

    def gateway_queue_history(
        self, request_id: str, route: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT sequence, event_type, state, attempts, detail,
                       occurred_at, occurred_epoch
                  FROM queue_events
                 WHERE queue_kind = ? AND item_id = ?
                 ORDER BY sequence DESC
                 LIMIT ?
                """,
                (f"gateway:{route}", str(request_id), safe_limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def add_control_fragment(
        self,
        *,
        route: str,
        waveshare_source: int,
        control: dict[str, Any],
        ttl_seconds: float = 300.0,
        max_fragments: int = 4,
    ) -> str | None:
        """Persist and reassemble one LC3 fragment series.

        Mobile→Base transfers may span several durable Waveshare messages.
        Persisting the parts prevents a Base bridge restart between fragments
        from silently losing the logical command.
        """
        transfer_id = str(control.get("transfer_id") or "")
        index = int(control.get("index", 0))
        count = int(control.get("count", 0))
        crc = str(control.get("crc") or "").lower()
        payload = control.get("payload_text")
        hex_chars = frozenset("0123456789abcdef")
        if (
            not 1 <= len(transfer_id) <= 12
            or any(char.lower() not in hex_chars for char in transfer_id)
            or len(crc) != 8
            or any(char not in hex_chars for char in crc)
            or not isinstance(payload, str)
        ):
            raise ValueError("Fragmentet har ugyldig identitet, CRC eller nyttelast")
        if count < 2 or count > max(1, int(max_fragments)) or not 1 <= index <= count:
            raise ValueError("Ugyldig fragmentnummer eller antall")
        current = time.time()
        cutoff = current - max(5.0, float(ttl_seconds))
        with self._connection() as con:
            con.execute("DELETE FROM control_fragments WHERE created_epoch < ?", (cutoff,))
            metadata = con.execute(
                """
                SELECT fragment_count, crc FROM control_fragments
                 WHERE route = ? AND waveshare_source = ? AND transfer_id = ?
                 LIMIT 1
                """,
                (route, int(waveshare_source), transfer_id),
            ).fetchone()
            if metadata is not None and (
                int(metadata["fragment_count"]) != count
                or str(metadata["crc"]).lower() != crc
            ):
                con.execute(
                    "DELETE FROM control_fragments WHERE route = ? "
                    "AND waveshare_source = ? AND transfer_id = ?",
                    (route, int(waveshare_source), transfer_id),
                )
                raise ValueError("Fragmentserien endret antall eller kontrollsum")
            con.execute(
                """
                INSERT INTO control_fragments(
                    route, waveshare_source, transfer_id, fragment_index,
                    fragment_count, crc, payload_text, created_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(route, waveshare_source, transfer_id, fragment_index)
                DO UPDATE SET payload_text = excluded.payload_text,
                              created_epoch = excluded.created_epoch
                """,
                (route, int(waveshare_source), transfer_id, index, count, crc, payload, current),
            )
            rows = con.execute(
                """
                SELECT fragment_index, payload_text FROM control_fragments
                 WHERE route = ? AND waveshare_source = ? AND transfer_id = ?
                 ORDER BY fragment_index
                """,
                (route, int(waveshare_source), transfer_id),
            ).fetchall()
            if len(rows) != count:
                return None
            positions = [int(row["fragment_index"]) for row in rows]
            if positions != list(range(1, count + 1)):
                return None
            complete = "".join(str(row["payload_text"]) for row in rows)
            actual = f"{zlib.crc32(complete.encode('utf-8')) & 0xFFFFFFFF:08x}"
            con.execute(
                "DELETE FROM control_fragments WHERE route = ? "
                "AND waveshare_source = ? AND transfer_id = ?",
                (route, int(waveshare_source), transfer_id),
            )
            if actual != crc:
                raise ValueError("CRC-feil i sammensatt LC3-kontrollmelding")
            return complete

    def get_state(self, key: str) -> str | None:
        with self._connection() as con:
            row = con.execute(
                "SELECT value FROM bridge_state WHERE key = ?", (key,)
            ).fetchone()
        return str(row[0]) if row is not None else None

    def set_state(self, key: str, value: str) -> None:
        with self._connection() as con:
            con.execute(
                """
                INSERT INTO bridge_state(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    def get_state_int(self, key: str) -> int | None:
        value = self.get_state(key)
        return int(value) if value is not None else None

    def set_state_int(self, key: str, value: int) -> None:
        with self._connection() as con:
            con.execute(
                """
                INSERT INTO bridge_state(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    def max_message_id(self) -> int:
        with self._connection() as con:
            row = con.execute("SELECT COALESCE(MAX(id), 0) FROM messages").fetchone()
        return int(row[0])

    def next_received_waveshare(self, after_id: int) -> dict[str, Any] | None:
        with self._connection() as con:
            row = con.execute(
                """
                SELECT * FROM messages
                 WHERE id > ?
                   AND direction = 'received'
                   AND COALESCE(network, 'Waveshare') = 'Waveshare'
                 ORDER BY id ASC
                 LIMIT 1
                """,
                (after_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _message_payload(con: sqlite3.Connection, message_uid: str) -> dict[str, Any] | None:
        row = con.execute(
            "SELECT * FROM messages WHERE message_uid = ? ORDER BY id LIMIT 1",
            (message_uid,),
        ).fetchone()
        return dict(row) if row is not None else None

    @classmethod
    def _append_message_event(
        cls,
        con: sqlite3.Connection,
        route: str,
        message_uid: str,
        event_type: str,
    ) -> None:
        payload = cls._message_payload(con, message_uid)
        if payload is None:
            return
        # Raw radio frames are not useful to Mobile and consume scarce airtime.
        payload.pop("raw_hex", None)
        stamp = now_iso()
        created_epoch = datetime.fromisoformat(stamp).timestamp()
        con.execute(
            """
            INSERT INTO message_events(
                route, message_uid, event_type, payload_json, created_at, created_epoch
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                route,
                message_uid,
                event_type,
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                stamp,
                created_epoch,
            ),
        )

    def add_meshtastic(
        self,
        *,
        message_uid: str,
        direction: str,
        source: int,
        destination: int,
        source_label: str,
        destination_label: str,
        text: str,
        packet_rssi: int | None,
        snr: float | None,
        channel: int,
        status: str,
        network: str,
        route: str,
        raw_hex: str | None = None,
        gateway_request_id: str = "",
        attempts: int = 1,
    ) -> int:
        """Insert or refresh one logical Meshtastic message and append a sync event."""
        timestamp = now_iso()
        with self._connection() as con:
            existing = con.execute(
                "SELECT id, timestamp FROM messages WHERE message_uid = ? ORDER BY id LIMIT 1",
                (message_uid,),
            ).fetchone()
            if existing is None:
                cur = con.execute(
                    """
                    INSERT INTO messages
                    (message_uid, timestamp, direction, source, destination,
                     broadcast, text, packet_rssi, status, raw_hex,
                     ack_rssi, attempts, updated_at, network, source_label,
                     destination_label, snr, channel, gateway_request_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?,
                            ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        message_uid,
                        timestamp,
                        direction,
                        source,
                        destination,
                        1 if destination == BROADCAST_NUM else 0,
                        text,
                        packet_rssi,
                        status,
                        raw_hex,
                        max(1, int(attempts)),
                        timestamp,
                        network,
                        source_label,
                        destination_label,
                        snr,
                        channel,
                        gateway_request_id,
                    ),
                )
                message_id = int(cur.lastrowid)
                event_type = "created"
            else:
                message_id = int(existing["id"])
                con.execute(
                    """
                    UPDATE messages SET
                        direction = ?, source = ?, destination = ?, broadcast = ?,
                        text = ?, packet_rssi = COALESCE(?, packet_rssi),
                        status = ?, raw_hex = COALESCE(?, raw_hex), attempts = ?,
                        updated_at = ?, network = ?, source_label = ?,
                        destination_label = ?, snr = COALESCE(?, snr), channel = ?,
                        gateway_request_id = CASE WHEN ? = '' THEN gateway_request_id ELSE ? END
                     WHERE id = ?
                    """,
                    (
                        direction,
                        source,
                        destination,
                        1 if destination == BROADCAST_NUM else 0,
                        text,
                        packet_rssi,
                        status,
                        raw_hex,
                        max(1, int(attempts)),
                        timestamp,
                        network,
                        source_label,
                        destination_label,
                        snr,
                        channel,
                        gateway_request_id,
                        gateway_request_id,
                        message_id,
                    ),
                )
                event_type = "updated"
            self._append_message_event(con, route, message_uid, event_type)
        return message_id

    def update_message_status(
        self,
        message_uid: str,
        status: str,
        *,
        route: str,
        attempts: int | None = None,
    ) -> bool:
        with self._connection() as con:
            if attempts is None:
                cur = con.execute(
                    "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                    (status, now_iso(), message_uid),
                )
            else:
                cur = con.execute(
                    "UPDATE messages SET status = ?, attempts = ?, updated_at = ? "
                    "WHERE message_uid = ?",
                    (status, max(1, int(attempts)), now_iso(), message_uid),
                )
            if cur.rowcount:
                self._append_message_event(con, route, message_uid, "status")
        return cur.rowcount > 0

    @staticmethod
    def _pending_key(route: str, packet_id: str) -> str:
        # B868 and B433 can independently allocate the same numeric packet ID.
        # Prefixing with the route avoids one bridge replacing the other's row
        # in the shared SQLite database while keeping the existing schema.
        return f"{route}:{packet_id}"

    @staticmethod
    def _pending_radio_id(route: str, stored_id: str) -> str:
        prefix = f"{route}:"
        return stored_id[len(prefix) :] if stored_id.startswith(prefix) else stored_id

    def add_pending(
        self,
        *,
        packet_id: str,
        message_uid: str,
        route: str,
        request_id: str,
        waveshare_source: int | None,
        destination: str | int,
        deadline_epoch: float,
    ) -> None:
        key = self._pending_key(route, packet_id)
        with self._connection() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO mesh_pending(
                    packet_id, message_uid, route, request_id, waveshare_source,
                    destination, deadline_epoch, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key,
                    message_uid,
                    route,
                    request_id,
                    waveshare_source,
                    str(destination),
                    deadline_epoch,
                    now_iso(),
                ),
            )

    def pop_pending(self, packet_id: str, route: str) -> dict[str, Any] | None:
        key = self._pending_key(route, packet_id)
        with self._connection() as con:
            # The raw-ID fallback consumes an unfinished beta3a row during the
            # first 2.1 startup without making it permanently incompatible.
            row = con.execute(
                "SELECT * FROM mesh_pending WHERE route = ? "
                "AND packet_id IN (?, ?) ORDER BY packet_id = ? DESC LIMIT 1",
                (route, key, packet_id, key),
            ).fetchone()
            if row is not None:
                con.execute(
                    "DELETE FROM mesh_pending WHERE packet_id = ?",
                    (str(row["packet_id"]),),
                )
        if row is None:
            return None
        result = dict(row)
        result["packet_id"] = packet_id
        return result

    def expire_pending(self, route: str) -> list[dict[str, Any]]:
        current = time.time()
        with self._connection() as con:
            rows = con.execute(
                "SELECT * FROM mesh_pending WHERE route = ? AND deadline_epoch <= ?",
                (route, current),
            ).fetchall()
            con.execute(
                "DELETE FROM mesh_pending WHERE route = ? AND deadline_epoch <= ?",
                (route, current),
            )
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["packet_id"] = self._pending_radio_id(
                str(item.get("route", "")), str(item.get("packet_id", ""))
            )
            result.append(item)
        return result

    def interrupt_pending(self, route: str) -> list[dict[str, Any]]:
        with self._connection() as con:
            rows = con.execute(
                "SELECT * FROM mesh_pending WHERE route = ?", (route,)
            ).fetchall()
            con.execute("DELETE FROM mesh_pending WHERE route = ?", (route,))
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["packet_id"] = self._pending_radio_id(
                str(item.get("route", "")), str(item.get("packet_id", ""))
            )
            result.append(item)
        return result

    def seed_message_events(self, route: str, network: str) -> int:
        """Create one initial snapshot event for pre-2.1 Meshtastic rows."""
        created = 0
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT message_uid FROM messages m
                 WHERE COALESCE(network, 'Waveshare') = ?
                   AND NOT EXISTS (
                       SELECT 1 FROM message_events e
                        WHERE e.route = ? AND e.message_uid = m.message_uid
                   )
                 ORDER BY id
                """,
                (network, route),
            ).fetchall()
            for row in rows:
                self._append_message_event(con, route, str(row["message_uid"]), "seed")
                created += 1
        return created

    def current_message_sequence(self, route: str) -> int:
        """MCSYNC255 S1a: the newest message sync sequence for ``route`` (0 = none)."""
        with self._connection() as con:
            row = con.execute(
                "SELECT MAX(sequence) FROM message_events WHERE route = ?",
                (route,),
            ).fetchone()
        return int(row[0]) if row is not None and row[0] is not None else 0

    def message_events_since(
        self, route: str, sequence: int, limit: int
    ) -> tuple[list[dict[str, Any]], bool]:
        safe_limit = max(1, min(int(limit), 50))
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT sequence, event_type, payload_json, created_at
                  FROM message_events
                 WHERE route = ? AND sequence > ?
                 ORDER BY sequence ASC
                 LIMIT ?
                """,
                (route, max(0, int(sequence)), safe_limit + 1),
            ).fetchall()
        more = len(rows) > safe_limit
        rows = rows[:safe_limit]
        result: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(str(row["payload_json"]))
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                result.append(
                    {
                        "sequence": int(row["sequence"]),
                        "event_type": str(row["event_type"]),
                        "payload": payload,
                        "created_at": str(row["created_at"]),
                    }
                )
        return result, more

    def enqueue_gateway_request(
        self,
        *,
        request_id: str,
        route: str,
        waveshare_source: int | None,
        destination: str | int,
        channel: int,
        text: str,
        source_label: str,
        protocol: str,
        ttl_hours: float,
        priority: int = 100,
        max_pending: int | None = None,
    ) -> tuple[dict[str, Any], bool]:
        current = time.time()
        stamp = now_iso()
        message_uid = f"gw-{route}-{request_id}"
        with self._connection() as con:
            existing = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
            if existing is not None:
                return dict(existing), False
            if max_pending is not None:
                pending_count = int(
                    con.execute(
                        "SELECT COUNT(*) FROM gateway_outbox WHERE route = ? "
                        "AND state NOT IN ('delivered', 'sent', 'failed')",
                        (route,),
                    ).fetchone()[0]
                )
                if pending_count >= max(1, int(max_pending)):
                    raise RuntimeError(
                        f"Base-køen er full ({pending_count}/{int(max_pending)} poster)"
                    )
            effective_priority = max(0, min(int(priority), 1000))
            con.execute(
                """
                INSERT INTO gateway_outbox(
                    request_id, route, waveshare_source, destination, channel,
                    text, source_label, protocol, state, attempts, packet_id,
                    next_attempt_epoch, expires_epoch, last_error, message_uid,
                    created_at, updated_at, priority, paused_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued', 0, '', ?, ?, '', ?, ?, ?, ?, NULL)
                """,
                (
                    request_id,
                    route,
                    waveshare_source,
                    str(destination),
                    int(channel),
                    text,
                    source_label,
                    protocol,
                    current,
                    current + max(0.1, float(ttl_hours)) * 3600,
                    message_uid,
                    stamp,
                    stamp,
                    effective_priority,
                ),
            )
            row = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
            self._append_queue_event(
                con,
                route,
                request_id,
                "queued",
                state="queued",
                detail="Lagt i varig Meshtastic Base-kø",
            )
        assert row is not None
        return dict(row), True

    def gateway_request(self, request_id: str) -> dict[str, Any] | None:
        with self._connection() as con:
            row = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def recover_gateway_outbox(self, route: str) -> int:
        stamp = now_iso()
        current = time.time()
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT request_id, message_uid FROM gateway_outbox
                 WHERE route = ? AND state IN ('sending', 'waiting_ack')
                """,
                (route,),
            ).fetchall()
            con.execute(
                """
                UPDATE gateway_outbox
                   SET state = 'queued', next_attempt_epoch = ?, packet_id = '',
                       last_error = 'gjenopptatt etter omstart', updated_at = ?
                 WHERE route = ? AND state IN ('sending', 'waiting_ack')
                """,
                (current, stamp, route),
            )
            for row in rows:
                con.execute(
                    "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                    ("Base-kø gjenopptatt etter omstart", stamp, str(row["message_uid"])),
                )
                self._append_message_event(
                    con, route, str(row["message_uid"]), "queue_recovered"
                )
                self._append_queue_event(
                    con,
                    route,
                    str(row["request_id"]),
                    "recovered",
                    state="queued",
                    detail="Gjenopptatt etter tjenesteomstart",
                )
        return len(rows)

    def expire_gateway_requests(self, route: str) -> list[dict[str, Any]]:
        current = time.time()
        stamp = now_iso()
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT * FROM gateway_outbox
                 WHERE route = ? AND state NOT IN ('delivered', 'sent', 'failed', 'expired_hold')
                   AND state <> 'paused'
                   AND expires_epoch <= ?
                """,
                (route, current),
            ).fetchall()
            for row in rows:
                con.execute(
                    """
                    UPDATE gateway_outbox SET state = 'expired_hold',
                           last_error = 'levetid utløpt – beholdt for manuell forlengelse',
                           updated_at = ?
                     WHERE request_id = ?
                    """,
                    (stamp, str(row["request_id"])),
                )
                con.execute(
                    "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                    (
                        "Levetid utløpt – beholdt i Base-kø",
                        stamp,
                        str(row["message_uid"]),
                    ),
                )
                self._append_message_event(
                    con, route, str(row["message_uid"]), "queue_expired"
                )
                self._append_queue_event(
                    con,
                    route,
                    str(row["request_id"]),
                    "expired_hold",
                    state="expired_hold",
                    attempts=int(row["attempts"]),
                    detail="Levetid utløpt; meldingen er beholdt i Base-kø",
                )
            updated_rows = []
            for row in rows:
                updated = con.execute(
                    "SELECT * FROM gateway_outbox WHERE request_id = ?",
                    (str(row["request_id"]),),
                ).fetchone()
                if updated is not None:
                    updated_rows.append(dict(updated))
        return updated_rows

    def next_gateway_due(self, route: str) -> dict[str, Any] | None:
        with self._connection() as con:
            row = con.execute(
                """
                SELECT * FROM gateway_outbox
                 WHERE route = ? AND state IN ('queued', 'retry_wait')
                   AND next_attempt_epoch <= ? AND expires_epoch > ?
                 ORDER BY priority DESC, next_attempt_epoch, created_at LIMIT 1
                """,
                (route, time.time(), time.time()),
            ).fetchone()
        return dict(row) if row is not None else None

    def mark_gateway_sending(self, request_id: str) -> int:
        stamp = now_iso()
        current = time.time()
        with self._connection() as con:
            row = con.execute(
                "SELECT attempts, message_uid, route FROM gateway_outbox WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if row is None:
                raise KeyError(request_id)
            attempts = int(row["attempts"]) + 1
            con.execute(
                """
                UPDATE gateway_outbox SET state = 'sending', attempts = ?,
                       last_attempt_epoch = ?, last_error = '', updated_at = ?
                 WHERE request_id = ?
                """,
                (attempts, current, stamp, request_id),
            )
            con.execute(
                "UPDATE messages SET status = ?, attempts = ?, updated_at = ? "
                "WHERE message_uid = ?",
                (f"Base sender – forsøk {attempts}", attempts, stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, str(row["route"]), str(row["message_uid"]), "queue_sending"
            )
            self._append_queue_event(
                con,
                str(row["route"]),
                request_id,
                "sending",
                state="sending",
                attempts=attempts,
                detail=f"Sender forsøk {attempts}",
            )
        return attempts

    def mark_gateway_waiting(self, request_id: str, packet_id: str, status: str) -> None:
        stamp = now_iso()
        with self._connection() as con:
            row = con.execute(
                "SELECT route, message_uid FROM gateway_outbox WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if row is None:
                return
            con.execute(
                """
                UPDATE gateway_outbox SET state = 'waiting_ack', packet_id = ?,
                       updated_at = ? WHERE request_id = ?
                """,
                (packet_id, stamp, request_id),
            )
            con.execute(
                "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                (status, stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, str(row["route"]), str(row["message_uid"]), "queue_waiting"
            )
            attempts_row = con.execute(
                "SELECT attempts FROM gateway_outbox WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            self._append_queue_event(
                con,
                str(row["route"]),
                request_id,
                "waiting_ack",
                state="waiting_ack",
                attempts=int(attempts_row[0]) if attempts_row else 0,
                detail=status,
            )

    def schedule_gateway_retry(
        self,
        request_id: str,
        *,
        delay_seconds: float,
        error: str,
        status: str,
    ) -> dict[str, Any] | None:
        stamp = now_iso()
        with self._connection() as con:
            row = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
            if row is None:
                return None
            next_attempt = time.time() + max(0.0, float(delay_seconds))
            con.execute(
                """
                UPDATE gateway_outbox SET state = 'retry_wait', packet_id = '',
                       next_attempt_epoch = ?, last_error = ?, updated_at = ?
                 WHERE request_id = ?
                """,
                (next_attempt, error[:500], stamp, request_id),
            )
            con.execute(
                "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                (status, stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, str(row["route"]), str(row["message_uid"]), "queue_retry"
            )
            self._append_queue_event(
                con,
                str(row["route"]),
                request_id,
                "retry_wait",
                state="retry_wait",
                attempts=int(row["attempts"]),
                detail=error or status,
            )
            updated = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
        return dict(updated) if updated is not None else None

    def complete_gateway_request(
        self,
        request_id: str,
        *,
        state: str,
        status: str,
        error: str = "",
    ) -> dict[str, Any] | None:
        stamp = now_iso()
        with self._connection() as con:
            row = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
            if row is None:
                return None
            con.execute(
                """
                UPDATE gateway_outbox SET state = ?, last_error = ?, updated_at = ?
                 WHERE request_id = ?
                """,
                (state, error[:500], stamp, request_id),
            )
            con.execute(
                "UPDATE messages SET status = ?, updated_at = ? WHERE message_uid = ?",
                (status, stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, str(row["route"]), str(row["message_uid"]), f"queue_{state}"
            )
            self._append_queue_event(
                con,
                str(row["route"]),
                request_id,
                "completed" if state in {"delivered", "sent"} else state,
                state=state,
                attempts=int(row["attempts"]),
                detail=error or status,
            )
            updated = con.execute(
                "SELECT * FROM gateway_outbox WHERE request_id = ?", (request_id,)
            ).fetchone()
        return dict(updated) if updated is not None else None

    def gateway_counts(self, route: str) -> dict[str, int]:
        with self._connection() as con:
            rows = con.execute(
                "SELECT state, COUNT(*) AS count FROM gateway_outbox "
                "WHERE route = ? GROUP BY state",
                (route,),
            ).fetchall()
        values = {str(row["state"]): int(row["count"]) for row in rows}
        values["pending"] = sum(
            count for state, count in values.items()
            if state not in {"delivered", "sent", "failed", "expired_hold", "pending"}
        )
        values["held"] = int(values.get("expired_hold", 0))
        return values

    def gateway_outbox_rows(self, route: str) -> list[dict[str, Any]]:
        """Return queue metadata only; message text is deliberately omitted."""
        with self._connection() as con:
            rows = con.execute(
                """
                SELECT request_id, route, waveshare_source, destination, channel,
                       protocol, state, attempts, packet_id, next_attempt_epoch,
                       expires_epoch, last_error, message_uid, created_at, updated_at,
                       priority, paused_at_epoch, last_attempt_epoch
                  FROM gateway_outbox
                 WHERE route = ?
                   AND state NOT IN ('delivered', 'sent', 'failed')
                 ORDER BY created_at
                """,
                (route,),
            ).fetchall()
        return [dict(row) for row in rows]

    def retry_gateway_request(self, request_id: str, route: str) -> bool:
        stamp = now_iso()
        current = time.time()
        with self._connection() as con:
            cur = con.execute(
                """
                UPDATE gateway_outbox
                   SET state = 'queued', next_attempt_epoch = ?, last_error = '',
                       updated_at = ?
                 WHERE request_id = ? AND route = ? AND expires_epoch > ?
                   AND state NOT IN ('delivered', 'sent', 'failed', 'paused')
                """,
                (current, stamp, request_id, route, current),
            )
            if cur.rowcount:
                row = con.execute(
                    "SELECT message_uid, attempts FROM gateway_outbox WHERE request_id = ?",
                    (request_id,),
                ).fetchone()
                if row is not None:
                    con.execute(
                        "UPDATE messages SET status = 'Lagt tilbake i Base-kø', updated_at = ? "
                        "WHERE message_uid = ?",
                        (stamp, str(row[0])),
                    )
                    self._append_queue_event(
                        con,
                        route,
                        request_id,
                        "retry_now",
                        state="queued",
                        attempts=int(row["attempts"]),
                        detail="Bruker ba om nytt forsøk nå",
                    )
        return cur.rowcount > 0

    def renew_gateway_request(
        self,
        request_id: str,
        route: str,
        *,
        ttl_hours: float,
    ) -> bool:
        """Renew a retained Base-queue message after its lifetime expired."""
        stamp = now_iso()
        current = time.time()
        expires = current + max(0.1, float(ttl_hours)) * 3600
        with self._connection() as con:
            row = con.execute(
                "SELECT message_uid, attempts FROM gateway_outbox "
                "WHERE request_id = ? AND route = ? AND state = 'expired_hold'",
                (request_id, route),
            ).fetchone()
            if row is None:
                return False
            con.execute(
                """
                UPDATE gateway_outbox
                   SET state = 'queued', next_attempt_epoch = ?, expires_epoch = ?,
                       last_error = '', updated_at = ?
                 WHERE request_id = ? AND route = ? AND state = 'expired_hold'
                """,
                (current, expires, stamp, request_id, route),
            )
            con.execute(
                "UPDATE messages SET status = 'Levetid forlenget – lagt tilbake i Base-kø', "
                "updated_at = ? WHERE message_uid = ?",
                (stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, route, str(row["message_uid"]), "queue_renewed"
            )
            self._append_queue_event(
                con,
                route,
                request_id,
                "renewed",
                state="queued",
                attempts=int(row["attempts"]),
                detail=f"Levetid forlenget med {float(ttl_hours):g} time(r)",
            )
        return True

    def pause_gateway_request(self, request_id: str, route: str) -> bool:
        stamp = now_iso()
        current = time.time()
        with self._connection() as con:
            row = con.execute(
                "SELECT message_uid FROM gateway_outbox "
                "WHERE request_id = ? AND route = ? "
                "AND state IN ('queued', 'retry_wait')",
                (request_id, route),
            ).fetchone()
            if row is None:
                return False
            con.execute(
                """
                UPDATE gateway_outbox
                   SET state = 'paused', paused_at_epoch = ?, updated_at = ?
                 WHERE request_id = ? AND route = ?
                """,
                (current, stamp, request_id, route),
            )
            con.execute(
                "UPDATE messages SET status = 'Pauset i Base-kø', updated_at = ? "
                "WHERE message_uid = ?",
                (stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, route, str(row["message_uid"]), "queue_paused"
            )
            attempts_row = con.execute(
                "SELECT attempts FROM gateway_outbox WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            self._append_queue_event(
                con,
                route,
                request_id,
                "paused",
                state="paused",
                attempts=int(attempts_row[0]) if attempts_row else 0,
                detail="Pauset av bruker",
            )
        return True

    def resume_gateway_request(self, request_id: str, route: str) -> bool:
        stamp = now_iso()
        current = time.time()
        with self._connection() as con:
            row = con.execute(
                "SELECT message_uid, paused_at_epoch FROM gateway_outbox "
                "WHERE request_id = ? AND route = ? AND state = 'paused'",
                (request_id, route),
            ).fetchone()
            if row is None:
                return False
            paused_at = float(row["paused_at_epoch"] or current)
            paused_duration = max(0.0, current - paused_at)
            con.execute(
                """
                UPDATE gateway_outbox
                   SET state = 'queued', next_attempt_epoch = ?,
                       expires_epoch = expires_epoch + ?, paused_at_epoch = NULL,
                       last_error = '', updated_at = ?
                 WHERE request_id = ? AND route = ? AND state = 'paused'
                """,
                (current, paused_duration, stamp, request_id, route),
            )
            con.execute(
                "UPDATE messages SET status = 'Gjenopptatt i Base-kø', updated_at = ? "
                "WHERE message_uid = ?",
                (stamp, str(row["message_uid"])),
            )
            self._append_message_event(
                con, route, str(row["message_uid"]), "queue_resumed"
            )
            attempts_row = con.execute(
                "SELECT attempts FROM gateway_outbox WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            self._append_queue_event(
                con,
                route,
                request_id,
                "resumed",
                state="queued",
                attempts=int(attempts_row[0]) if attempts_row else 0,
                detail="Gjenopptatt av bruker",
            )
        return True

    def cancel_gateway_request(self, request_id: str, route: str) -> bool:
        stamp = now_iso()
        with self._connection() as con:
            row = con.execute(
                "SELECT message_uid FROM gateway_outbox WHERE request_id = ? AND route = ? "
                "AND state NOT IN ('delivered', 'sent', 'failed')",
                (request_id, route),
            ).fetchone()
            if row is None:
                return False
            con.execute(
                "DELETE FROM gateway_outbox WHERE request_id = ? AND route = ?",
                (request_id, route),
            )
            con.execute(
                "DELETE FROM mesh_pending WHERE request_id = ? AND route = ?",
                (request_id, route),
            )
            con.execute(
                "UPDATE messages SET status = 'Avbrutt av bruker', updated_at = ? "
                "WHERE message_uid = ?",
                (stamp, str(row[0])),
            )
            self._append_queue_event(
                con,
                route,
                request_id,
                "cancelled",
                state="cancelled",
                detail="Avbrutt av bruker",
            )
        return True
