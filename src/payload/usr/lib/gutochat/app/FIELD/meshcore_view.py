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
CAPABILITIES = frozenset({"meshcore_local_868", "meshcore_local_433", "meshcore_local_915"})  # REGION258 R2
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


# MCSYNC S4: a MeshCore radio on Base, used from Field over the private link (route mc868, mc433, ...).
_GATEWAY_ROUTE = re.compile(r"mc[0-9]{3}")
NAME_MAX = 32  # bytes in a MeshCore advert name; used on a channel until Base's radio name is known
_REASON_RE = re.compile(r"(MESHCORE_[A-Z_]+)(?::[ ]*[0-9]+)?")


def is_gateway_route(route: Any) -> bool:
    """True for a Base route that is a MeshCore radio (registered as mc + band)."""
    return bool(_GATEWAY_ROUTE.fullmatch(str(route)))


def gateway_text_usage(status: Any, text: str, broadcast: bool) -> tuple[int, int]:
    """(bytes used, limit) for a message Field sends via Base. On a channel Base's radio puts «<its name>: » in
    front; its name comes with Base's identity (GWIDENT), and the longest name is assumed until then."""
    status = status if isinstance(status, dict) else {}
    name = str(status.get("local_name") or "")
    return text_usage({"local_name": name or "x" * NAME_MAX}, text, broadcast)


def explain(text: Any, translate: Any) -> str:
    """A status text with the adapter's reason codes replaced by words (translate(code) gives them)."""
    def words(match: Any) -> str:
        code = match.group(1)
        return (translate(code) or match.group(0)) if code in REASONS else match.group(0)
    return _REASON_RE.sub(words, str(text))


def recipient_nodes(nodes: Any, own_id: Any = "", favorite: Any = None) -> list[dict[str, Any]]:
    """MCSYNC256 b2: the MeshCore contacts a window offers as recipients. Left out: the radio on Base itself (own_id,
    12 or 8 hex, '!' or not) and a 12-hex copy of a contact that is also listed with its 8-hex id.
    b4: newest first by last_heard (the contact's last advert); without a time last; ties keep the given order.
    b5: favourites first (favorite(node) true), as in every other list; then b4's order."""
    nodes = [n for n in nodes if isinstance(n, dict)] if isinstance(nodes, list) else []
    own = str(own_id or "").strip().lower().lstrip("!")[:8]
    short = {str(n.get("id") or "").lower() for n in nodes if _NODE_ID.fullmatch(str(n.get("id") or "").lower())}
    result = []
    for node in nodes:
        ident = str(node.get("id") or "").strip().lower().lstrip("!")
        if len(own) == 8 and ident[:8] == own:
            continue
        if _HEX12.fullmatch(ident) and "!" + ident[:8] in short:
            continue
        result.append(node)
    def rank(node: dict[str, Any]) -> tuple[bool, float]:
        return (not (callable(favorite) and bool(favorite(node))), -heard_time(node))
    return sorted(result, key=rank)


def heard_time(node: Any) -> float:
    """b4: a node's last_heard as seconds, 0 when it has none (or it is not a number)."""
    value = node.get("last_heard") if isinstance(node, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value <= 0:
        return 0.0
    return float(value)


_NETWORK_TYPE = {"waveshare": 0, "mesh_local": 1, KIND: 2}
_BAND = re.compile(r"([0-9]{3})([a-z]*)")


def network_sort_key(network: Any) -> tuple[int, int, str, str]:
    """APRSRX259 b2: one order for every network list on Base and Field: Waveshare, Meshtastic, MeshCore; within a
    type by band (433, 433F, 868, 915: the first three digits in the route, then its letters), then by name.
    A Field route via Base is MeshCore when it is mc + band (is_gateway_route), otherwise Meshtastic."""
    network = network if isinstance(network, dict) else {}
    kind = str(network.get("kind") or "")
    key = str(network.get("key") or "").lower()
    if kind == "mesh_gateway":
        kind = KIND if is_gateway_route(key) else "mesh_local"
    found = _BAND.search(key)
    band = int(found.group(1)) if found else 999
    suffix = found.group(2) if found else key
    return (_NETWORK_TYPE.get(kind, 3), band, suffix, str(network.get("label") or "").lower())
