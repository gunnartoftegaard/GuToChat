"""P08 28.11.2026: which Meshtastic node may publish the map, and to which MQTT broker and root topic.

GuToChat must be independent of any one operator, so none of this is in the code any more. It is read from the
root-owned trust anchor that already binds the node (schema v1), with three optional fields:

    /etc/gutochat/map-publication-binding-v1.json  (root:root, not group/other writable)
    {"schema": "gutochat.map.publication.binding.v1", "network": "<route of the radio>",
     "expected_node_id": "!xxxxxxxx",
     "mqtt_broker": "mqtt.example.org", "mqtt_port": 1883, "mqtt_root_topic": "msh/EU_868/XX/Region"}

Anything missing, malformed or writable by others gives an identity with an error: every component then fails
closed (no node matches, no broker is used). The credential and arm files must still agree with these values,
as before. Nothing here touches the network or reads a secret."""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

BINDING_PATH = Path("/etc/gutochat/base/map-publication-binding-v1.json")  # GuToChat 2.5.0: admin.py map-pub
SCHEMA = "gutochat.map.publication.binding.v1"
NETWORK = "mesh868"
DEFAULT_MQTT_PORT = 1883
NODE_RE = re.compile(r"^![0-9a-f]{8}$")
ROUTE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")   # = adapter_entry
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


@dataclass(frozen=True)
class MapPublicationIdentity:
    node_id: str            # canonical "!xxxxxxxx", "" when not configured
    broker: str
    port: int
    root_topic: str
    error: str              # "" when node, broker and topic are all valid
    network: str = ""       # GuToChat 2.5.0: the route (registered radio) whose own node publishes

    @property
    def node_ready(self) -> bool:
        return bool(self.node_id)

    @property
    def ready(self) -> bool:
        return not self.error


def _owner_ok(st: os.stat_result) -> bool:
    return st.st_uid == 0 and st.st_gid == 0 and not (st.st_mode & 0o022) and stat.S_ISREG(st.st_mode)


def _canonical_node(raw: object) -> str:
    text = str(raw or "").strip().lower()
    if text and not text.startswith("!"):
        text = "!" + text
    return text if NODE_RE.fullmatch(text) else ""


def _valid_topic(topic: str) -> bool:
    return (bool(topic) and len(topic.encode("utf-8")) <= 200 and not topic.startswith("/")
            and not topic.endswith("/") and "//" not in topic
            and not any(ch in topic for ch in "#+\x00") and all(ch.isprintable() for ch in topic))


def _none(error: str, node: str = "") -> MapPublicationIdentity:
    return MapPublicationIdentity(node, "", DEFAULT_MQTT_PORT, "", error)


def from_binding(data: object) -> MapPublicationIdentity:
    if (not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("network"), str)
            or not ROUTE_RE.fullmatch(data["network"])):
        return _none("BINDING_INVALID")
    node = _canonical_node(data.get("expected_node_id"))
    if not node:
        return _none("NODE_NOT_CONFIGURED")
    broker = str(data.get("mqtt_broker") or "").strip()
    topic = str(data.get("mqtt_root_topic") or "").strip()
    if not broker or not topic:
        return _none("MQTT_NOT_CONFIGURED", node)
    if not HOST_RE.fullmatch(broker):
        return _none("MQTT_BROKER_INVALID", node)
    try:
        port = int(data.get("mqtt_port", DEFAULT_MQTT_PORT))
    except (TypeError, ValueError, OverflowError):  # 1e400 in JSON is inf; int(inf) overflows
        return _none("MQTT_PORT_INVALID", node)
    if not 1 <= port <= 65535:
        return _none("MQTT_PORT_INVALID", node)
    if not _valid_topic(topic):
        return _none("MQTT_ROOT_TOPIC_INVALID", node)
    return MapPublicationIdentity(node, broker, port, topic, "", data["network"])


def load_identity(path: Path | str = BINDING_PATH) -> MapPublicationIdentity:
    """Never raises."""
    source = Path(path)
    try:
        st = source.stat()
    except OSError:
        return _none("BINDING_NOT_FOUND")
    if not _owner_ok(st):
        return _none("BINDING_TRUST_ANCHOR_PERMISSIONS")
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _none("BINDING_UNREADABLE")
    return from_binding(data)
