"""2.5.0 points 13 and 14: Meshtastic via Base over LoRa (gateway) and signed status/control (LC3) between Base and Field.

Pure helpers and file rules; admin.py writes as root, gui_entry.py and adapter_entry.py only read.
Nothing here opens a radio or the network. The pairing code is never logged and never taken as an argument.
"""
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import stat

CONFIG = pathlib.Path('/etc/gutochat')
LINKS = 'links.json'                       # Base: which Meshtastic routes go to Field, and the signed-status route
CREDENTIALS = 'credentials'                # /etc/gutochat/<role>/credentials, root:<group> 0750
IDS = 'lc3.json'                           # key ids, root:<group> 0640
CONTROL_FILE = 'lc3-auth-v1.key'           # owner = registered user, 0600 (protocol._load_file_backed_key)
STATUS_FILE = 'lc3-status-auth-v1.key'
POLICY = 'field-base-parity-v1.json'       # Field GUI policy, root 0644

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # 32 signs, no 0/O/1/I
CODE_BODY = 24                                  # 120 bits
CODE_CHECK = 2
SALT = b'GUTOCHAT-LC3-PAIR-v1'
ROUTE_RE = r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}'
KEY_ID_RE = r'[A-Za-z0-9_.-]{1,16}'
KEY_RE = rb'hex:[0-9A-Fa-f]{64}\n?'
LC3_PREFIXES = ('GUTOCHAT_LC3_', 'GUTOCHAT_FIELD_BASE_PARITY_POLICY_FILE')
GATEWAY_FIELDS = {'key', 'label', 'enabled', 'gateway_address', 'command_prefix', 'route_key', 'channel_index'}
MAX_GATEWAYS = 16


class LinkError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise LinkError(reason)


# ---------------------------------------------------------------- pairing code and keys

def _check(body):
    digest = hashlib.sha256(b'GUTOCHAT-PAIR-CHECK-v1\0' + body.encode('ascii')).digest()
    return ALPHABET[digest[0] % 32] + ALPHABET[digest[1] % 32]


def new_code(randbelow=secrets.randbelow):
    """A fresh pairing code: 24 random signs (120 bits) and 2 check signs, shown in groups of four."""
    body = ''.join(ALPHABET[randbelow(32)] for _ in range(CODE_BODY))
    text = body + _check(body)
    return '-'.join(text[i:i + 4] for i in range(0, len(text), 4))


def normalize(code):
    """The code's body; LinkError if it is mistyped (wrong length, sign or check)."""
    require(isinstance(code, str), 'PAIRING_CODE_INVALID')
    text = re.sub(r'[\s-]', '', code).upper()
    require(len(text) == CODE_BODY + CODE_CHECK and all(c in ALPHABET for c in text), 'PAIRING_CODE_INVALID')
    body = text[:CODE_BODY]
    require(hmac.compare_digest(text[CODE_BODY:], _check(body)), 'PAIRING_CODE_INVALID')
    return body


def hkdf(ikm, info, length=32, salt=SALT):
    """HKDF-SHA256 (RFC 5869)."""
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out, block, counter = b'', b'', 1
    while len(out) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        out += block
        counter += 1
    return out[:length]


def derive(code):
    """Both keys and their ids from a pairing code. Base and Field get the same values from the same code."""
    ikm = normalize(code).encode('ascii')
    return {'control_key': hkdf(ikm, b'control-key'), 'status_key': hkdf(ikm, b'status-key'),
            'control_key_id': 'c-' + hkdf(ikm, b'control-id', 4).hex(),
            'status_key_id': 's-' + hkdf(ikm, b'status-id', 4).hex()}


def key_bytes(key):
    require(isinstance(key, bytes) and len(key) == 32, 'KEY_INVALID')
    return b'hex:' + key.hex().encode('ascii') + b'\n'


def parse_key(raw):
    """A key file's key; the exact production format only (as protocol._load_file_backed_key)."""
    require(isinstance(raw, bytes) and re.fullmatch(KEY_RE, raw), 'KEY_FORMAT_INVALID')
    return bytes.fromhex(raw[4:68].decode('ascii'))


def ids_record(control_key_id, status_key_id):
    for value in (control_key_id, status_key_id):
        require(isinstance(value, str) and re.fullmatch(KEY_ID_RE, value), 'KEY_ID_INVALID')
    require(control_key_id != status_key_id, 'KEY_ID_INVALID')
    return {'schema_version': 1, 'control_key_id': control_key_id, 'status_key_id': status_key_id}


def valid_ids(record):
    require(isinstance(record, dict) and set(record) == {'schema_version', 'control_key_id', 'status_key_id'}
            and record['schema_version'] == 1, 'KEY_IDS_INVALID')
    return ids_record(record['control_key_id'], record['status_key_id'])


# ---------------------------------------------------------------- gateway (point 13)

def forward_tag(route):
    """Tag on forwarded text, as on the running Base: mesh868 -> MT868, mesh433f -> MT433F."""
    require(isinstance(route, str) and re.fullmatch(ROUTE_RE, route), 'ROUTE_INVALID')
    rest = route[4:] if route.lower().startswith('mesh') and len(route) > 4 else route
    return ('MT' + re.sub(r'[^A-Za-z0-9]', '', rest).upper())[:16]


# QUOTA257: seconds between Field's sync rounds for a forwarded route (as protocol.SYNC_INTERVALS).
SYNC_INTERVALS = (300, 600, 900, 1800, 3600)
DEFAULT_SYNC_INTERVAL = 300


def links_record(forward_routes, parity_route, sync_intervals=None):
    """Base's links.json: routes forwarded to Field and the route that answers signed status/control.
    QUOTA257: sync_intervals {route: seconds} for forwarded routes; 300 s is left out, and so is an empty map."""
    require(isinstance(forward_routes, (list, tuple, set)) and len(forward_routes) <= MAX_GATEWAYS, 'LINKS_INVALID')
    routes = sorted(set(forward_routes))
    require(len(routes) == len(list(forward_routes)) and all(isinstance(r, str) and re.fullmatch(ROUTE_RE, r) for r in routes), 'LINKS_INVALID')
    require(parity_route is None or parity_route in routes, 'PARITY_ROUTE_NOT_FORWARDED')
    record = {'schema_version': 1, 'forward_routes': routes, 'parity_route': parity_route}
    require(sync_intervals is None or isinstance(sync_intervals, dict), 'LINKS_INVALID')
    intervals = {}
    for route, value in sorted((sync_intervals or {}).items()):
        require(route in routes, 'SYNC_INTERVAL_ROUTE_NOT_FORWARDED')
        require(type(value) is int and value in SYNC_INTERVALS, 'SYNC_INTERVAL_INVALID')
        if value != DEFAULT_SYNC_INTERVAL:
            intervals[route] = value
    if intervals:
        record['sync_intervals'] = intervals
    return record


def valid_links(record):
    require(isinstance(record, dict) and set(record) - {'sync_intervals'} == {'schema_version', 'forward_routes', 'parity_route'}
            and record['schema_version'] == 1 and isinstance(record['forward_routes'], list), 'LINKS_INVALID')
    result = links_record(record['forward_routes'], record['parity_route'], record.get('sync_intervals'))
    require(result == record, 'LINKS_INVALID')
    return result


def field_gateway(route, label):
    """One entry in Field's meshtastic_gateways, as on the running Field (gateway868, '@mesh ', Base address 1)."""
    require(isinstance(route, str) and re.fullmatch(ROUTE_RE, route), 'ROUTE_INVALID')
    require(isinstance(label, str) and 0 < len(label.strip()) <= 100 and all(ord(c) >= 32 for c in label), 'LABEL_INVALID')
    suffix = route[4:] if route.lower().startswith('mesh') and len(route) > 4 else route
    prefix = '@mesh ' if route == 'mesh868' else '@' + route + ' '
    return {'key': 'gateway' + suffix, 'label': label.strip(), 'enabled': True, 'gateway_address': 1,
            'command_prefix': prefix, 'route_key': route, 'channel_index': 0}


def valid_gateways(role, items):
    """Field's meshtastic_gateways exactly as field_gateway() makes them; Base has none."""
    require(isinstance(items, list), 'GATEWAYS_INVALID')
    if role != 'field':
        require(items == [], 'GATEWAYS_ONLY_ON_FIELD')
        return []
    require(len(items) <= MAX_GATEWAYS, 'GATEWAYS_INVALID')
    seen = set()
    for item in items:
        require(isinstance(item, dict) and set(item) == GATEWAY_FIELDS, 'GATEWAYS_INVALID')
        require(item == field_gateway(item['route_key'], item['label']), 'GATEWAYS_INVALID')
        for value in (item['route_key'], item['key'], item['command_prefix']):
            require(value not in seen, 'GATEWAY_DUPLICATE')
            seen.add(value)
    return json.loads(json.dumps(items))


# ---------------------------------------------------------------- signed status/control (point 14)

def bridge_parity(route, field_address):
    """Keys Base's Meshtastic module for the parity route gets (values as the running Base). APRS over LoRa:
    Base answers Field's requests with stations heard over radio (SDR, point 9); never APRS-IS."""
    require(type(field_address) is int and 2 <= field_address <= 254, 'FIELD_ADDRESS_INVALID')
    return {'field_base_parity_enabled': True, 'aprs_field_sync_enabled': True,
            'remote_base_control_enabled': True, 'remote_base_control_field_addresses': [field_address],
            'remote_base_control_route': route,
            'remote_base_status_enabled': True, 'remote_base_status_field_addresses': [field_address],
            'remote_base_status_route': route, 'remote_base_status_ttl_seconds': 30}


FIELD_APRS_REPLICA = '/var/lib/gutochat/data/field/aprs-replica.sqlite3'


FIELD_APRS_FILE = 'aprs-field.json'   # LORA260 b4: Field's APRS sync interval and LoRa choice (admin.py sdr field on)
APRS_SYNC_INTERVALS = (300, 900, 1800)
APRS_SYNC_DEFAULT = 900


def field_aprs_settings(raw):
    """LORA260 b4: (interval, lora) from aprs-field.json's bytes; the defaults (900, True) when there is none."""
    if raw is None:
        return APRS_SYNC_DEFAULT, True
    try:
        rec = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError('APRS_FIELD_SETTINGS_INVALID') from None
    require(isinstance(rec, dict) and set(rec) == {'schema_version', 'interval', 'lora'} and rec['schema_version'] == 1
            and type(rec['interval']) is int and rec['interval'] in APRS_SYNC_INTERVALS and type(rec['lora']) is bool,
            'APRS_FIELD_SETTINGS_INVALID')
    return rec['interval'], rec['lora']


def encode_field_aprs(interval, lora):
    require(type(interval) is int and interval in APRS_SYNC_INTERVALS and type(lora) is bool, 'APRS_FIELD_SETTINGS_INVALID')
    return (json.dumps({'schema_version': 1, 'interval': interval, 'lora': lora}, sort_keys=True, indent=2) + '\n').encode('ascii')


def field_policy(route, aprs=True, interval=APRS_SYNC_DEFAULT, lora=True):
    """Field GUI's policy file content (keys accepted by field_base_parity_policy; values as the running Field).
    LORA260 b4: with the APRS sync interval and whether LoRa APRS is asked for."""
    require(isinstance(route, str) and re.fullmatch(ROUTE_RE, route), 'ROUTE_INVALID')
    require(type(interval) is int and interval in APRS_SYNC_INTERVALS and type(lora) is bool, 'APRS_FIELD_SETTINGS_INVALID')
    return {'schema': 'gutochat.field-base-parity.policy.v1', 'role': 'field',
            'field_base_parity_enabled': True, 'aprs_field_sync_enabled': aprs is True,
            'aprs_sync_interval_seconds': interval, 'aprs_sync_lora': lora,
            'aprs_sync_batch_size': 10, 'field_aprs_replica_database': FIELD_APRS_REPLICA,
            'remote_base_control_enabled': True, 'remote_base_control_route': route,
            'remote_base_status_enabled': True, 'remote_base_status_route': route,
            'remote_base_status_ttl_seconds': 600}


def _key_file_ok(path, euid):
    try:
        meta = os.lstat(path)
    except OSError:
        return False
    return (stat.S_ISREG(meta.st_mode) and meta.st_uid == euid and meta.st_size in (68, 69)
            and stat.S_IMODE(meta.st_mode) == 0o600)


def environment(role, purpose, base=CONFIG, euid=None):
    """Environment for the GUI ('gui'), a Meshtastic module ('adapter') or Field's clock probe ('probe', point 6): the
    parity policy path, and the LC3 keys
    when they are complete and correctly owned. Returns (env, reason); reason is None when the keys are in use.
    Base's GUI never signs (as on the running Base); only Field's GUI and Base's module do."""
    require(role in ('base', 'field') and purpose in ('gui', 'adapter', 'probe'), 'ROLE_INVALID')
    folder = pathlib.Path(base) / role
    env = {'GUTOCHAT_FIELD_BASE_PARITY_POLICY_FILE': str(folder / POLICY)}
    if purpose == 'gui' and role == 'base':
        return env, 'NOT_USED_BY_BASE_GUI'
    if purpose == 'probe' and role != 'field':
        return env, 'NOT_USED_BY_BASE'
    creds = folder / CREDENTIALS
    euid = os.geteuid() if euid is None else euid
    try:
        ids = valid_ids(json.loads((creds / IDS).read_text(encoding='ascii')))
    except (OSError, ValueError):
        return env, 'NO_KEYS'
    if not all(_key_file_ok(creds / name, euid) for name in (CONTROL_FILE, STATUS_FILE)):
        return env, 'KEY_FILES_INVALID'
    for prefix, name, key_id, send, required in (
            ('GUTOCHAT_LC3_AUTH', CONTROL_FILE, ids['control_key_id'], '0', '0'),
            ('GUTOCHAT_LC3_STATUS_AUTH', STATUS_FILE, ids['status_key_id'], '1', '1')):
        env.update({prefix + '_KEY_FILE': str(creds / name), prefix + '_KEY_ID': key_id, prefix + '_SEND': send,
                    prefix + '_REQUIRED': required, prefix + '_MAX_SKEW_SECONDS': '300'})
    return env, None


def apply_environment(environ, env):
    """Drop any inherited LC3/policy settings (e.g. from a launcher in the home folder), then set ours."""
    for name in [n for n in environ if n.startswith(LC3_PREFIXES)]:
        del environ[name]
    environ.update(env)
