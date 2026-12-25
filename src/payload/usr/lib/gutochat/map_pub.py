"""GuToChat 2.5.0 (point 10): map publication on Base. Base's own Meshtastic node (MQTT on, "proxy to client")
hands what it would upload to MQTT to its bridge; one service sends that, and nothing else, to the MQTT broker the
user chose. No node, broker, region, user or password is in the code: all of it comes from the user (admin.py
map-pub base on <route> <broker> <port> <root topic>), the node from the radio itself.

Files (all in /etc/gutochat/base, written by admin.py as root):
  map-publication-binding-v1.json  0644  which route and node, broker, port and root topic (no secret)
  map-pub-credentials.json         0600  MQTT user name and password, read only by systemd (LoadCredential)
  map-pub-armed.json               0600  the switch: present = on
Plain MQTT (no TLS), as Base has used since 2026: the user name and password reach the broker unencrypted.
"""
import json
import re

BINDING_FILE = "map-publication-binding-v1.json"
CREDENTIALS_FILE = "map-pub-credentials.json"
ARM_FILE = "map-pub-armed.json"
CONFIG_DIR = "/etc/gutochat/base"
BINDING_PATH = CONFIG_DIR + "/" + BINDING_FILE
ARM_PATH = CONFIG_DIR + "/" + ARM_FILE
DATA = "/var/lib/gutochat/data/base"
FEED_SOCKET = DATA + "/map-pub-feed.sock"                 # made by the route's bridge, read by the service
STATUS_PATH = "/run/gutochat-map-pub/map-pub-host-runtime-status-v1.json"
UNIT = "gutochat-base-map-pub.service"
CREDENTIAL_NAME = "map-pub-credentials.json"
ARM_NAME = "map-pub-armed.json"

BINDING_SCHEMA = "gutochat.map.publication.binding.v1"
CREDENTIALS_SCHEMA = "gutochat.map.pub.host.credentials.v1"
ARM_SCHEMA = "gutochat.map.pub.host.arm.v1"
TARGET_SCOPE = "FULL_DEVICE_SIDE_MQTT_UPLINK_PARITY_UPLINK_ONLY"

ROUTE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")            # = adapter_entry
NODE_RE = re.compile(r"![0-9a-f]{8}")
HOST_RE = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                     r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
USER_RE = re.compile(r"[\x21-\x7e]{1,128}")
PASSWORD_RE = re.compile(r"[\x20-\x7e]{1,256}")


def route(value):
    text = str(value or "")
    if not ROUTE_RE.fullmatch(text):
        raise ValueError("MAP_PUB_ROUTE_INVALID")
    return text


def node(value):
    text = str(value or "").strip().lower()
    if text and not text.startswith("!"):
        text = "!" + text
    if not NODE_RE.fullmatch(text):
        raise ValueError("MAP_PUB_NODE_INVALID")
    return text


def broker(value):
    text = str(value or "").strip()
    if not HOST_RE.fullmatch(text):
        raise ValueError("MAP_PUB_BROKER_INVALID")
    return text


def port(value):
    text = str(value or "").strip()
    if not re.fullmatch(r"[0-9]{1,5}", text) or not 1 <= int(text) <= 65535:
        raise ValueError("MAP_PUB_PORT_INVALID")
    return int(text)


def root_topic(value):
    """Same rule as map_publication_identity: no leading/trailing '/', no '//', no MQTT wildcards, printable."""
    text = str(value or "").strip()
    if (not text or len(text.encode("utf-8")) > 200 or text.startswith("/") or text.endswith("/") or "//" in text
            or any(ch in text for ch in "#+\x00") or not all(ch.isprintable() for ch in text)):
        raise ValueError("MAP_PUB_ROOT_TOPIC_INVALID")
    return text


def binding(route_key, node_id, broker_host, broker_port, topic):
    return {"schema": BINDING_SCHEMA, "network": route(route_key), "expected_node_id": node(node_id),
            "mqtt_broker": broker(broker_host), "mqtt_port": port(broker_port), "mqtt_root_topic": root_topic(topic)}


def parse_binding(raw):
    try:
        data = json.loads(raw)
    except ValueError:
        raise ValueError("MAP_PUB_BINDING_INVALID") from None
    if not isinstance(data, dict) or set(data) != {"schema", "network", "expected_node_id", "mqtt_broker",
                                                   "mqtt_port", "mqtt_root_topic"}:
        raise ValueError("MAP_PUB_BINDING_INVALID")
    try:                                     # exactly what binding() would write (schema, canonical node, int port)
        again = binding(data["network"], data["expected_node_id"], data["mqtt_broker"], str(data["mqtt_port"]),
                        data["mqtt_root_topic"])
    except ValueError:
        raise ValueError("MAP_PUB_BINDING_INVALID") from None
    if again != data:
        raise ValueError("MAP_PUB_BINDING_INVALID")
    return data


def credentials(bound, user, password):
    if not isinstance(user, str) or not USER_RE.fullmatch(user):
        raise ValueError("MAP_PUB_USER_INVALID")
    if not isinstance(password, str) or not PASSWORD_RE.fullmatch(password):
        raise ValueError("MAP_PUB_PASSWORD_INVALID")
    return {"schema": CREDENTIALS_SCHEMA, "source_node_id": bound["expected_node_id"], "broker": bound["mqtt_broker"],
            "port": bound["mqtt_port"], "username": user, "password": password}


def credentials_match(raw, bound):
    """True when stored credentials belong to this node, broker and port (their password is never returned)."""
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    return (isinstance(data, dict) and data.get("schema") == CREDENTIALS_SCHEMA
            and data.get("source_node_id") == bound["expected_node_id"] and data.get("broker") == bound["mqtt_broker"]
            and data.get("port") == bound["mqtt_port"]
            and isinstance(data.get("username"), str) and USER_RE.fullmatch(data["username"]) is not None
            and isinstance(data.get("password"), str) and PASSWORD_RE.fullmatch(data["password"]) is not None)


def arm(bound):
    """The switch: on until switched off (expires_epoch None), for this node, broker and root topic only."""
    return {"schema": ARM_SCHEMA, "armed": True, "node_id": bound["expected_node_id"], "broker": bound["mqtt_broker"],
            "root": bound["mqtt_root_topic"], "target_scope": TARGET_SCOPE, "expires_epoch": None}


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def adapter_unit(route_key):
    return "gutochat-base-mesh-" + route(route_key) + ".service"


def unit_text(s, route_key):
    """The map service, for the registered user (layout.selection): reads the bridge's feed in Base's data folder,
    may reach the network (the broker), writes only its status in /run/gutochat-map-pub."""
    bridge = adapter_unit(route_key)
    return ("[Unit]\nDescription=GuToChat map publication: Base's own node to MQTT (base)\n"
            f"Wants=network-online.target\nAfter=network-online.target {bridge}\n"
            f"ConditionPathExists={ARM_PATH}\n"
            "[Service]\nType=simple\n"
            f"User={s['username']}\nGroup={s['groupname']}\n"
            "ExecStart=/usr/bin/python3 -I /usr/lib/gutochat/map_pub_entry.py\n"
            f"WorkingDirectory={DATA}\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nUMask=0077\n"
            f"LoadCredential={CREDENTIAL_NAME}:{CONFIG_DIR}/{CREDENTIALS_FILE}\n"
            f"LoadCredential={ARM_NAME}:{ARM_PATH}\n"
            "RuntimeDirectory=gutochat-map-pub\nRuntimeDirectoryMode=0700\n"
            "NoNewPrivileges=yes\nPrivateDevices=yes\nDevicePolicy=closed\nPrivateTmp=yes\n"
            "ProtectSystem=strict\nProtectHome=yes\n"
            "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\nProtectKernelLogs=yes\n"
            "ProtectClock=yes\nProtectHostname=yes\nRestrictSUIDSGID=yes\nLockPersonality=yes\nRestrictRealtime=yes\n"
            "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6\n"
            "Restart=always\nRestartSec=5\n"
            "[Install]\nWantedBy=multi-user.target\n")
