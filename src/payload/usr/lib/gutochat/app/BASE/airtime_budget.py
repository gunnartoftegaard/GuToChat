"""QUOTA257: airtime budget for the private Base<->Field link (plan rev4, «Luftbudsjett i oppsettet»).

Every Base radio that is synced to Field («Synkroniser med Field», links.json forward_routes) costs radio time
on the private link, on Base and on Field.  This module estimates that cost in seconds per hour and checks it
against the limit of the region profile.  It opens no database and sends nothing.

The model is the one from S0 (MCSYNC255 s0/airtime_journal.py, verified against the lorad journal):
3.33 ms per byte + 50 ms per frame, 3 header bytes, an ACK is 28 bytes.  Frame sizes are the measured ones
for a quiet route (nothing new, so the «nothing new» marker from S1a skips messages and positions):

- Field asks NQ/NM (about 21 bytes) every round; Base answers ND (about 43 bytes); each side ACKs the other.
- Field asks IR (about 24 bytes) every info round; Base answers INFO (about 57) and GWIDENT (about 37).
  From QUOTA257 info is asked at most every INFO_INTERVAL seconds, never more often than the round.

The fixed part (clock, status, positions and history, APRS on the parity route) does not depend on the boxes;
it is the 2.5.5 measurement (27.12.2026 18:15-19:15, test cards) minus the modelled sync of mesh868 then.
Traffic (messages, new nodes) comes on top; the check therefore only allows WARN_SHARE of the limit.
"""

MS_PER_BYTE = 3.33
MS_PER_FRAME = 50.0
HEADER = 3
ACK_BYTES = 28

INTERVALS = (300, 600, 900, 1800, 3600)   # seconds between sync rounds that may be chosen per radio
DEFAULT_INTERVAL = 300
INFO_INTERVAL = 1800                      # info and identity at most this often (from QUOTA257)
WARN_SHARE = 0.9                          # plan rev4: warn and refuse above 90 % of the limit

# Region profiles (REGION258, from region.py): limit in percent of each hour for the private link.  EU 868
# (ETSI EN 300 220) 1 %; US 915 None = no fixed limit (FCC has no duty-cycle limit): estimated, nothing refused.
import region as _region
REGIONS = {name: {'limit_percent': p['limit_percent']} for name, p in _region.PROFILES.items()}
DEFAULT_REGION = _region.DEFAULT

# Measured frame sizes (bytes of text) per radio kind for a quiet route.
SIZES = {
    'meshtastic': {'base_nodes': 43, 'base_info': (54, 49), 'field_nodes': 31, 'field_info': 25},
    'meshcore': {'base_nodes': 43, 'base_info': (57, 37), 'field_nodes': 21, 'field_info': 24},
}

# The frame model gives 4-10 % less than the journal (2.5.6 b5, 28.12 11:25-12:25: Base 46.5, Field 34.4 s/h);
# route costs are therefore multiplied by ROUTE_MARGIN.
ROUTE_MARGIN = 1.1

# Fixed part in seconds per hour: the 2.5.5 measurement (Base 21.7, Field 16.0 s/h) minus mesh868's modelled
# sync then (info every round), with ROUTE_MARGIN.
FIXED = {'base': 8.9, 'field': 5.9}


def frame_seconds(size):
    return ((int(size) + HEADER) * MS_PER_BYTE + MS_PER_FRAME) / 1000.0


def valid_interval(value):
    return type(value) is int and value in INTERVALS


def route_kind(route):
    """'meshcore' for mc868, mc433, ...; 'meshtastic' otherwise (mesh868, mesh433f, ...)."""
    text = str(route)
    return 'meshcore' if len(text) == 5 and text.startswith('mc') and text[2:].isdigit() else 'meshtastic'


def route_cost(kind, interval, info_interval=INFO_INTERVAL):
    """Seconds per hour for one quiet synced route: {'base': s, 'field': s}."""
    sizes = SIZES['meshcore' if kind == 'meshcore' else 'meshtastic']
    interval = int(interval) if valid_interval(interval) else DEFAULT_INTERVAL
    rounds = 3600.0 / interval
    info_rounds = 3600.0 / max(int(info_interval), interval)
    ack = frame_seconds(ACK_BYTES)
    base = rounds * (frame_seconds(sizes['base_nodes']) + ack)
    base += info_rounds * (sum(frame_seconds(s) for s in sizes['base_info']) + ack)
    field = rounds * (frame_seconds(sizes['field_nodes']) + ack)
    field += info_rounds * (frame_seconds(sizes['field_info']) + 2 * ack)
    return {'base': base * ROUTE_MARGIN, 'field': field * ROUTE_MARGIN}


def estimate(routes, intervals=None, region=DEFAULT_REGION, info_interval=INFO_INTERVAL):
    """Estimate for these synced routes.  intervals: {route: seconds}; missing routes use DEFAULT_INTERVAL.

    Returns {'region', 'limit_seconds', 'allowed_seconds', 'fixed', 'routes': {route: {...}}, 'base', 'field',
    'base_percent', 'field_percent', 'ok'} where base/field are seconds per hour in total."""
    profile = REGIONS.get(region)
    if profile is None:
        raise ValueError('REGION_PROFILE_UNKNOWN')
    limit = None if profile['limit_percent'] is None else 3600.0 * profile['limit_percent'] / 100.0
    intervals = dict(intervals or {})
    rows = {}
    total = dict(FIXED)
    for route in sorted(set(routes)):
        interval = intervals.get(route, DEFAULT_INTERVAL)
        if not valid_interval(interval):
            raise ValueError('SYNC_INTERVAL_INVALID')
        cost = route_cost(route_kind(route), interval, info_interval)
        rows[route] = {'kind': route_kind(route), 'interval': interval, 'base': cost['base'], 'field': cost['field']}
        total['base'] += cost['base']
        total['field'] += cost['field']
    allowed = None if limit is None else limit * WARN_SHARE
    return {'region': region, 'limit_seconds': limit, 'allowed_seconds': allowed, 'fixed': dict(FIXED),
            'routes': rows, 'base': total['base'], 'field': total['field'],
            'base_percent': total['base'] / 36.0, 'field_percent': total['field'] / 36.0,
            'ok': allowed is None or (total['base'] <= allowed and total['field'] <= allowed)}


def check(routes, intervals=None, region=DEFAULT_REGION):
    """The estimate, or ValueError('AIRTIME_BUDGET_EXCEEDED') when Base or Field would pass WARN_SHARE of the limit."""
    result = estimate(routes, intervals, region)
    if not result['ok']:
        raise ValueError('AIRTIME_BUDGET_EXCEEDED')
    return result


def fits(routes, intervals, route, interval, region=DEFAULT_REGION):
    """True when ``route`` at ``interval`` can be added to (or changed in) the synced routes within the budget."""
    wanted = dict(intervals or {})
    wanted[route] = interval
    return estimate(set(routes) | {route}, wanted, region)['ok']
