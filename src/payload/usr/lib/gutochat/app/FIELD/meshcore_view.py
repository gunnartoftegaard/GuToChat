"""MESHCORE253 F5: what the GuToChat window needs from a local MeshCore adapter, without Tk.

The adapter (meshcore_adapter.py) owns the radio; the window only reads its status and contacts and asks it to send.
A contact is shown like a Meshtastic node: id '!' + the first 8 hex digits of its public key, num = that number (the
same number the adapter stores on received messages and positions), so names, map and messages meet. A direct
message names the contact by the adapter's 12-digit prefix, looked up from the last contact list (contact_keys).
There is no queue: the adapter sends at once or refuses with a reason code.
"""
from __future__ import annotations

import re
from typing import Any

KIND = "meshcore_local"
DEFAULT_TEXT_LIMIT = 133
CAPABILITIES = frozenset({"meshcore_local_868", "meshcore_local_433"})
REASONS = frozenset({
    "MESHCORE_OFFLINE", "MESHCORE_SEND_TOO_FAST", "MESHCORE_CONTACT_UNKNOWN", "MESHCORE_CONTACT_AMBIGUOUS",
    "MESHCORE_DESTINATION_INVALID", "MESHCORE_TEXT_EMPTY", "MESHCORE_TEXT_TOO_LONG", "MESHCORE_TEXT_INVALID",
    "MESHCORE_CHANNEL_NOT_ALLOWED", "MESHCORE_SEND_FAILED",
})
_HEX12 = re.compile(r"[0-9a-f]{12}")
_NODE_ID = re.compile(r"![0-9a-f]{8}")


def network(item: Any) -> dict[str, Any] | None:
    """A window network for one enabled meshcore_radios descriptor, or None."""
    if not isinstance(item, dict) or not item.get("enabled", True):
        return None
    key = str(item.get("route_key") or "")
    port = item.get("api_port")
    if not key or type(port) is not int or str(item.get("api_host", "127.0.0.1")) != "127.0.0.1":
        return None
    channel = item.get("channel_index", 0)
    return {"key": key, "kind": KIND, "label": str(item.get("label") or key), "api_host": "127.0.0.1",
            "api_port": port, "channel_index": channel if type(channel) is int else 0,
            "capability": str(item.get("capability") or "")}


def catalog_row(node: Any) -> dict[str, Any] | None:
    """A node-catalog row for one contact from the adapter's 'nodes' answer, or None if it is not usable."""
    if not isinstance(node, dict):
        return None
    ident = str(node.get("id") or "").lower()
    if not _HEX12.fullmatch(ident):
        return None
    num = int(ident[:8], 16)
    if node.get("num") != num:  # the adapter maps 0 and the broadcast number elsewhere: such a contact is left out
        return None
    name = " ".join(str(node.get("name") or "").split())[:64]
    heard = node.get("last_advert")
    heard = int(heard) if isinstance(heard, (int, float)) and not isinstance(heard, bool) and heard > 0 else None
    return {"id": "!" + ident[:8], "num": num, "long_name": name, "short_name": name[:4], "snr": None, "last_heard": heard}


def contact_keys(nodes: Any) -> dict[str, str | None]:
    """node id '!xxxxxxxx' -> the adapter's 12-digit prefix, or None when two contacts share the id."""
    keys: dict[str, str | None] = {}
    for node in nodes if isinstance(nodes, list) else []:
        row = catalog_row(node)
        if row is None:
            continue
        ident = str(node["id"]).lower()
        keys[row["id"]] = None if row["id"] in keys else ident
    return keys


def destination(recipient: Any, keys: dict[str, str | None]) -> str:
    """The adapter's destination (12 hex digits) for a recipient node id '!xxxxxxxx'."""
    value = str(recipient or "").strip().lower()
    if not _NODE_ID.fullmatch(value):
        raise ValueError("MESHCORE_DESTINATION_INVALID")
    if value not in keys:
        raise ValueError("MESHCORE_CONTACT_UNKNOWN")
    if keys[value] is None:
        raise ValueError("MESHCORE_CONTACT_AMBIGUOUS")
    return str(keys[value])


def send_request(text: str, recipient: Any, broadcast: bool, channel_index: int,
                 keys: dict[str, str | None]) -> dict[str, Any]:
    """The adapter request for one message: the registered channel, or one known contact."""
    if broadcast:
        return {"command": "send", "text": text, "channel_index": int(channel_index)}
    return {"command": "send", "text": text, "destination": destination(recipient, keys)}


def text_usage(status: Any, text: str, broadcast: bool) -> tuple[int, int]:
    """(bytes used, limit). On a channel the radio puts «<its name>: » in front of the text."""
    status = status if isinstance(status, dict) else {}
    limit = status.get("text_limit")
    limit = limit if type(limit) is int and limit > 0 else DEFAULT_TEXT_LIMIT
    if broadcast:
        limit -= len(str(status.get("local_name") or "").encode("utf-8")) + 2
    return len(text.encode("utf-8")), max(0, limit)


def reason_code(error: Any) -> str:
    """The adapter's reason code from an error text such as 'MESHCORE_TEXT_TOO_LONG: 133', or ''."""
    code = str(error).split(":", 1)[0].strip()
    return code if code in REASONS else ""
