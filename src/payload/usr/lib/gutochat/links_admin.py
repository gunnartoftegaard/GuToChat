"""GuToChat 2.5.0, points 13 and 14, as root through admin.py:

  admin.py pair <role> new                       Base (or the first): make a pairing code, show it once on this terminal
  admin.py pair <role> join                      the other: type the same code at a hidden prompt
  admin.py pair <role> import <folder> <control id> <status id>   keep existing key files (moving from the running setup)
  admin.py pair <role> off                       remove the keys (copies kept in the broker backups)
  admin.py gateway base <route> on|off           Base forwards this Meshtastic radio to Field over the private radio
  admin.py gateway field <route> on|off [--label]  Field reaches that radio through Base (same route name as on Base)
  admin.py parity <role> on --route <route> | off  signed status and control between Field and Base on that route

Keys: /etc/gutochat/<role>/credentials/ (root:<group> 0750); the two key files belong to the registered user (0600,
as protocol._load_file_backed_key requires); lc3.json with the key ids is root:<group> 0640. The pairing code is never
an argument, never in the JSON output and never in the journal. Nothing is sent over a radio or a network."""
import getpass
import json
import os
import pathlib
import stat
import sys
import time

import links as L

ROOT = 0   # owner of the protected files (tests run unprivileged and set their own uid)


def _registration(role, layout, protected):
    cfgdir = layout.CONFIG / role
    if not (cfgdir / 'installation.json').exists():
        raise RuntimeError('REGISTRATION_MISSING')
    manifest = json.loads(protected(cfgdir / 'installation.json').read_bytes())
    if set(manifest) != {'schema_version', 'selection', 'units'} or manifest['schema_version'] != 1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s = layout.selection(**manifest['selection'])
    if s['role'] != role:
        raise RuntimeError('ROLE_REGISTRATION_INVALID')
    cfg = json.loads(protected(cfgdir / 'config.json').read_bytes())
    return cfgdir, manifest, s, cfg


def _backup(layout, role, label, now):
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(time.time() if now is None else now))
    base = layout.STATE / 'broker' / role / 'backups' / (label + '-' + stamp)
    for n in range(1, 100):
        folder = base if n == 1 else base.with_name(base.name + '-' + str(n))   # two changes in the same second
        try:
            os.mkdir(folder, 0o700)
            return folder
        except FileExistsError:
            continue
    raise RuntimeError('BACKUP_FOLDER_BUSY')


def _present(path):
    return path.exists() or path.is_symlink()


# ---------------------------------------------------------------- keys (point 14)

def credentials_state(cfgdir, s, protected):
    """'NONE' or 'COMPLETE'; RuntimeError for anything half-made or with wrong owner or rights."""
    creds = cfgdir / L.CREDENTIALS
    if not _present(creds):
        return 'NONE'
    meta = creds.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != ROOT or meta.st_gid != s['gid'] or stat.S_IMODE(meta.st_mode) != 0o750:
        raise RuntimeError('CREDENTIALS_FOLDER_INVALID')
    names = {p.name for p in creds.iterdir()}
    if not names:
        return 'NONE'
    if names != {L.CONTROL_FILE, L.STATUS_FILE, L.IDS}:
        raise RuntimeError('CREDENTIALS_INCOMPLETE')
    for name in (L.CONTROL_FILE, L.STATUS_FILE):
        m = (creds / name).lstat()
        if not stat.S_ISREG(m.st_mode) or m.st_uid != s['uid'] or stat.S_IMODE(m.st_mode) != 0o600 or m.st_nlink != 1:
            raise RuntimeError('KEY_FILE_RIGHTS_INVALID')
        L.parse_key((creds / name).read_bytes())
    m = (creds / L.IDS).lstat()
    if not stat.S_ISREG(m.st_mode) or m.st_uid != ROOT or m.st_gid != s['gid'] or stat.S_IMODE(m.st_mode) != 0o640:
        raise RuntimeError('KEY_IDS_RIGHTS_INVALID')
    try:
        L.valid_ids(json.loads((creds / L.IDS).read_bytes()))
    except ValueError:
        raise RuntimeError('KEY_IDS_INVALID') from None
    return 'COMPLETE'


def _read_source_key(folder, name):
    path = folder / name
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_size not in (68, 69) or stat.S_IMODE(meta.st_mode) & 0o077:
            raise RuntimeError('SOURCE_KEY_FILE_INVALID')
        raw = os.read(fd, 70)
    finally:
        os.close(fd)
    try:
        return L.parse_key(raw)
    except ValueError:
        raise RuntimeError('SOURCE_KEY_FILE_INVALID') from None


def _show_on_terminal(text):
    fd = os.open('/dev/tty', os.O_WRONLY | os.O_NOCTTY)
    try:
        os.write(fd, text.encode('utf-8'))
    finally:
        os.close(fd)


def _ask_on_terminal():
    if not sys.stdin.isatty():
        raise RuntimeError('PAIRING_NEEDS_TERMINAL')
    return getpass.getpass('Sammenkoblingskode / pairing code: ')


def _parity_on(role, cfgdir, protected):
    if role == 'base':
        path = cfgdir / L.LINKS
        if not _present(path):
            return False
        try:
            return L.valid_links(json.loads(protected(path).read_bytes()))['parity_route'] is not None
        except ValueError:
            raise RuntimeError('LINKS_INVALID') from None
    return _present(cfgdir / L.POLICY)


def pair(role, action, layout, *, protected, write_new, directory, source=None, control_id=None, status_id=None,
         ask=_ask_on_terminal, show=_show_on_terminal, terminal=None, new_code=L.new_code, now=None):
    cfgdir, _, s, _ = _registration(role, layout, protected)
    state = credentials_state(cfgdir, s, protected)
    creds = cfgdir / L.CREDENTIALS
    if action == 'off':
        if state == 'NONE':
            return {'role': role, 'state': 'UNCHANGED', 'keys': 'NONE'}
        if _parity_on(role, cfgdir, protected):
            raise RuntimeError('PARITY_USES_KEYS')
        backup = _backup(layout, role, 'pair', now)
        for name in (L.CONTROL_FILE, L.STATUS_FILE, L.IDS):
            write_new(backup / name, (creds / name).read_bytes())
        for name in (L.IDS, L.CONTROL_FILE, L.STATUS_FILE):
            (creds / name).unlink()
        creds.rmdir()
        return {'role': role, 'state': 'UNPAIRED', 'backup': str(backup)}
    if state != 'NONE':
        raise RuntimeError('KEYS_EXIST')
    if action == 'new':
        if not (sys.stdout.isatty() if terminal is None else terminal):
            raise RuntimeError('PAIRING_NEEDS_TERMINAL')
        code = new_code()
        derived = L.derive(code)
    elif action == 'join':
        try:
            derived = L.derive(ask())
        except ValueError:
            raise RuntimeError('PAIRING_CODE_INVALID') from None
    elif action == 'import':
        folder = pathlib.Path(str(source or ''))
        if not folder.is_absolute() or '..' in folder.parts:
            raise RuntimeError('SOURCE_FOLDER_INVALID')
        try:
            ids = L.ids_record(control_id, status_id)
        except ValueError:
            raise RuntimeError('KEY_ID_INVALID') from None
        derived = {'control_key': _read_source_key(folder, L.CONTROL_FILE), 'status_key': _read_source_key(folder, L.STATUS_FILE),
                   'control_key_id': ids['control_key_id'], 'status_key_id': ids['status_key_id']}
        if derived['control_key'] == derived['status_key']:
            raise RuntimeError('SOURCE_KEYS_IDENTICAL')
    else:
        raise RuntimeError('PAIR_ACTION_INVALID')
    ids = L.ids_record(derived['control_key_id'], derived['status_key_id'])
    if not _present(creds):
        directory(creds, 0o750)
    os.chown(creds, ROOT, s['gid'])
    os.chmod(creds, 0o750)
    written = []
    try:
        for name, key in ((L.CONTROL_FILE, derived['control_key']), (L.STATUS_FILE, derived['status_key'])):
            write_new(creds / name, L.key_bytes(key), 0o600)
            written.append(creds / name)
            os.chown(creds / name, s['uid'], s['gid'])
        write_new(creds / L.IDS, layout.encoded(ids), 0o640)
        written.append(creds / L.IDS)
        os.chown(creds / L.IDS, ROOT, s['gid'])
        credentials_state(cfgdir, s, protected)
    except BaseException:
        for path in reversed(written):
            path.unlink()
        raise
    if action == 'new':
        show('\nSammenkoblingskode (skriv den inn på den andre maskinen med «pair <rolle> join»):\n'
             'Pairing code (type it on the other machine with "pair <role> join"):\n\n    ' + code + '\n\n')
    return {'role': role, 'state': 'PAIRED', 'how': action, 'control_key_id': ids['control_key_id'],
            'status_key_id': ids['status_key_id']}


# ---------------------------------------------------------------- gateway and parity (points 13 and 14)

def read_links(cfgdir, protected):
    path = cfgdir / L.LINKS
    if not _present(path):
        return L.links_record([], None)
    try:
        return L.valid_links(json.loads(protected(path).read_bytes()))
    except ValueError:
        raise RuntimeError('LINKS_INVALID') from None


def field_address(cfg):
    peers = cfg.get('peers')
    if cfg.get('private_radio_enabled') is not True or not isinstance(peers, list) or len(peers) != 1:
        raise RuntimeError('GATEWAY_REQUIRES_PRIVATE_RADIO')
    return peers[0]['address']


def recipe_links(role, cfgdir, cfg, registry, protected):
    """What make_recipe gets for Base's adapters (None when nothing is forwarded); checks links.json against the setup."""
    if role != 'base':
        if _present(cfgdir / L.LINKS):
            raise RuntimeError('LINKS_ONLY_ON_BASE')
        return None
    record = read_links(cfgdir, protected)
    if not record['forward_routes']:
        return None
    if any(route not in registry.get('bindings', {}) for route in record['forward_routes']):
        raise RuntimeError('GATEWAY_ROUTE_NOT_REGISTERED')
    return {'forward_routes': list(record['forward_routes']), 'parity_route': record['parity_route'],
            'field_address': field_address(cfg)}


def _adapter_configs(layout, cfgdir, s, cfg, registry, links_value, protected, routes):
    """New bytes of the adapter configs for these routes, as make_recipe gives them with links_value, keeping each file's
    own api_port and channel_index (chosen in the module setup)."""
    from adapter_manifest import make_recipe
    modules = json.loads(protected(cfgdir / 'module_registration.json').read_bytes())
    basic = layout.configuration(s, cfg['api_port'])
    recipe = make_recipe(basic, {'schema_version': 1, 'selection': s, 'units': {}}, layout.registry(s),
                         modules['devices'], modules['inventory'], True, links=links_value)
    result = {}
    for route in routes:
        name = registry['bindings'][route]['config_file']
        current = json.loads(protected(cfgdir / name).read_bytes())
        new = recipe['configs'][name]
        section = 'meshcore' if name.startswith('mc-') else 'meshtastic'  # MCSYNC S1: a MeshCore radio as gateway
        for field in ('api_port', 'channel_index'):
            new[section][field] = current[section][field]
        result[name] = layout.encoded(new)
    return result


def _apply(role, layout, cfgdir, files, *, protected, replace_file, write_new, deactivate, activate, label, now):
    """Replace these files (name -> (bytes or None to remove, mode, gid)) with the role stopped; put the old ones back
    and start again if the start fails. Copies of the old files go to the broker backups."""
    old = {name: (protected(cfgdir / name).read_bytes() if _present(cfgdir / name) else None) for name in files}
    backup = _backup(layout, role, label, now)
    for name, raw in old.items():
        if raw is not None:
            write_new(backup / name, raw)
    deactivate(role, layout)

    def put(name, raw, mode, gid):
        if raw is None:
            if _present(cfgdir / name):
                (cfgdir / name).unlink()
        else:
            replace_file(cfgdir / name, raw, mode, gid)
    for name, (raw, mode, gid) in files.items():
        put(name, raw, mode, gid)
    try:
        result = activate(role, layout)
    except BaseException:
        for name, (_, mode, gid) in files.items():
            put(name, old[name], mode, gid)
        try:
            activate(role, layout)
            outcome = label.upper() + '_CHANGE_FAILED_RESTORED'
        except Exception:
            outcome = label.upper() + '_CHANGE_FAILED_RESTORE_NOT_STARTED'
        raise RuntimeError(outcome) from None
    return result, backup


def _region(cfgdir, protected):
    """REGION258: Base's region profile name (EU868 when region.json is missing)."""
    import region as R
    try:
        return R.read(cfgdir, protected)
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def airtime(role, layout, *, protected, region=None):
    """QUOTA257: the airtime estimate for the routes Base syncs to Field (read-only)."""
    import airtime_budget
    if role != 'base':
        raise RuntimeError('AIRTIME_ONLY_ON_BASE')
    cfgdir, _, s, cfg = _registration(role, layout, protected)
    record = read_links(cfgdir, protected)
    try:
        result = airtime_budget.estimate(record['forward_routes'], record.get('sync_intervals', {}),
                                         region or _region(cfgdir, protected))
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    rounded = {key: round(value, 1) for key, value in result.items() if isinstance(value, float)}
    rows = {route: dict(row, base=round(row['base'], 1), field=round(row['field'], 1))
            for route, row in result['routes'].items()}
    return dict(result, **rounded, routes=rows, role=role, state='AIRTIME_OK' if result['ok'] else 'AIRTIME_OVER_BUDGET')


def _budget(routes, intervals, region=None):
    """QUOTA257: refuse a change that would pass 90 % of the limit on Base or Field."""
    import airtime_budget
    try:
        return airtime_budget.check(routes, intervals, region or airtime_budget.DEFAULT_REGION)
    except ValueError as error:
        raise RuntimeError(str(error)) from None


def gateway(role, route, on, label, layout, *, protected, replace_file, write_new, deactivate, activate, now=None,
            interval=None):
    cfgdir, _, s, cfg = _registration(role, layout, protected)
    try:
        L.forward_tag(route)
    except ValueError:
        raise RuntimeError('ROUTE_INVALID') from None
    registry = json.loads(protected(cfgdir / 'registry.json').read_bytes())
    if role == 'base':
        record = read_links(cfgdir, protected)
        routes = set(record['forward_routes'])
        intervals = dict(record.get('sync_intervals', {}))
        if on:
            field_address(cfg)
            if route not in registry.get('bindings', {}):
                raise RuntimeError('GATEWAY_ROUTE_NOT_REGISTERED')
            routes.add(route)
            if interval is not None:
                if type(interval) is not int or interval not in L.SYNC_INTERVALS:
                    raise RuntimeError('SYNC_INTERVAL_INVALID')
                intervals[route] = interval
            _budget(routes, intervals, _region(cfgdir, protected))  # QUOTA257, REGION258
        else:
            if interval is not None:
                raise RuntimeError('INTERVAL_WITH_OFF')
            if record['parity_route'] == route:
                raise RuntimeError('PARITY_USES_ROUTE')
            routes.discard(route)
            intervals.pop(route, None)
        new = L.links_record(sorted(routes), record['parity_route'], intervals)
        if new == record:
            return {'role': role, 'state': 'UNCHANGED', 'forward_routes': new['forward_routes']}
        if new['forward_routes'] == record['forward_routes']:
            # QUOTA257: only the interval changed. The adapters read it from links.json at the next info
            # request, so nothing is stopped or started; the old file goes to the broker backups.
            backup = _backup(layout, role, 'interval', now)
            write_new(backup / L.LINKS, protected(cfgdir / L.LINKS).read_bytes())
            replace_file(cfgdir / L.LINKS, layout.encoded(new), 0o644, 0)
            return {'role': role, 'state': 'INTERVAL_CHANGED', 'route': route,
                    'interval': new.get('sync_intervals', {}).get(route, L.DEFAULT_SYNC_INTERVAL),
                    'forward_routes': new['forward_routes'], 'backup': str(backup)}
        links_value = None if not new['forward_routes'] else {
            'forward_routes': new['forward_routes'], 'parity_route': new['parity_route'], 'field_address': field_address(cfg)}
        files = {name: (raw, 0o640, s['gid']) for name, raw in
                 _adapter_configs(layout, cfgdir, s, cfg, registry, links_value, protected, [route]).items()}
        files[L.LINKS] = (layout.encoded(new) if new['forward_routes'] else None, 0o644, 0)
        result, backup = _apply(role, layout, cfgdir, files, protected=protected, replace_file=replace_file,
                                write_new=write_new, deactivate=deactivate, activate=activate, label='gateway', now=now)
        return dict(result, state='GATEWAY_ON' if on else 'GATEWAY_OFF', route=route,
                    forward_routes=new['forward_routes'], backup=str(backup))
    if interval is not None:
        raise RuntimeError('INTERVAL_ONLY_ON_BASE')  # QUOTA257: Field follows what Base gives in INFO
    # Field: the gateway list in config.json.
    try:
        radio = layout.radio_from(cfg)
        station = layout.station_from(cfg)
        current = layout.gateways_from(cfg)
    except ValueError:
        raise RuntimeError('CORE_CONFIGURATION_REVIEW_REQUIRED') from None
    kept = [g for g in current if g['route_key'] != route]
    if on:
        if radio is None:
            raise RuntimeError('GATEWAY_REQUIRES_PRIVATE_RADIO')
        suffix = route[4:] if route.lower().startswith('mesh') and len(route) > 4 else route
        try:
            # MCSYNC S4: a MeshCore radio on Base (mc868, mc433, ...) is «MeshCore 868» on Field.
            meshcore = len(route) == 5 and route.startswith('mc') and route[2:].isdigit()
            default = ('MeshCore ' + route[2:]) if meshcore else ('Meshtastic ' + suffix.upper())
            entry = L.field_gateway(route, label or default)
        except ValueError as error:
            raise RuntimeError(str(error)) from None
        wanted = kept + [entry]
    else:
        policy = cfgdir / L.POLICY
        if _present(policy) and json.loads(protected(policy).read_bytes()).get('remote_base_status_route') == route:
            raise RuntimeError('PARITY_USES_ROUTE')
        wanted = kept
    if wanted == current:
        return {'role': role, 'state': 'UNCHANGED', 'gateways': [g['route_key'] for g in current]}
    try:
        new_cfg = layout.configuration(s, cfg.get('api_port'), radio, station, wanted)
    except ValueError as error:
        raise RuntimeError(str(error)) from None
    new_cfg['meshtastic_radios'] = json.loads(json.dumps(cfg.get('meshtastic_radios')))
    if 'meshcore_radios' in cfg:  # MESHCORE253 F5: keep the MeshCore selection
        new_cfg['meshcore_radios'] = json.loads(json.dumps(cfg['meshcore_radios']))
    result, backup = _apply(role, layout, cfgdir, {'config.json': (layout.encoded(new_cfg), 0o640, s['gid'])},
                            protected=protected, replace_file=replace_file, write_new=write_new,
                            deactivate=deactivate, activate=activate, label='gateway', now=now)
    return dict(result, state='GATEWAY_ON' if on else 'GATEWAY_OFF', route=route,
                gateways=[g['route_key'] for g in wanted], backup=str(backup))


def parity(role, on, route, layout, *, protected, replace_file, write_new, deactivate, activate, now=None):
    cfgdir, _, s, cfg = _registration(role, layout, protected)
    if on:
        if credentials_state(cfgdir, s, protected) != 'COMPLETE':
            raise RuntimeError('PAIRING_REQUIRED')
        if route is None:
            raise RuntimeError('ROUTE_REQUIRED')
    elif route is not None:
        raise RuntimeError('ROUTE_WITH_OFF')
    if role == 'base':
        registry = json.loads(protected(cfgdir / 'registry.json').read_bytes())
        record = read_links(cfgdir, protected)
        if on and route not in record['forward_routes']:
            raise RuntimeError('GATEWAY_REQUIRED_FOR_ROUTE')
        new = L.links_record(record['forward_routes'], route if on else None, record.get('sync_intervals'))
        if new == record:
            return {'role': role, 'state': 'UNCHANGED', 'parity_route': new['parity_route']}
        touched = sorted({r for r in (record['parity_route'], new['parity_route']) if r is not None})
        links_value = {'forward_routes': new['forward_routes'], 'parity_route': new['parity_route'],
                       'field_address': field_address(cfg)}
        files = {name: (raw, 0o640, s['gid']) for name, raw in
                 _adapter_configs(layout, cfgdir, s, cfg, registry, links_value, protected, touched).items()}
        files[L.LINKS] = (layout.encoded(new), 0o644, 0)
        result, backup = _apply(role, layout, cfgdir, files, protected=protected, replace_file=replace_file,
                                write_new=write_new, deactivate=deactivate, activate=activate, label='parity', now=now)
        return dict(result, state='PARITY_ON' if on else 'PARITY_OFF', parity_route=new['parity_route'], backup=str(backup))
    # Field: the GUI's policy file; read when GuToChat opens, so no service is restarted.
    path = cfgdir / L.POLICY
    old = protected(path).read_bytes() if _present(path) else None
    if on:
        try:
            gateways = [g['route_key'] for g in layout.gateways_from(cfg)]
        except ValueError:
            raise RuntimeError('CORE_CONFIGURATION_REVIEW_REQUIRED') from None
        if route not in gateways:
            raise RuntimeError('GATEWAY_REQUIRED_FOR_ROUTE')
        sfile = cfgdir / L.FIELD_APRS_FILE  # LORA260 b4: keep the APRS interval and LoRa choice
        try:
            interval, lora = L.field_aprs_settings(protected(sfile).read_bytes() if _present(sfile) else None)
        except ValueError as error:
            raise RuntimeError(str(error)) from None
        new = layout.encoded(L.field_policy(route, aprs=not _present(cfgdir / 'aprs-field-off.json'),
                                            interval=interval, lora=lora))
    else:
        new = None
    if new == old:
        return {'role': role, 'state': 'UNCHANGED'}
    backup = None
    if old is not None:
        backup = _backup(layout, role, 'parity', now)
        write_new(backup / L.POLICY, old)
    if new is None:
        path.unlink()
    else:
        replace_file(path, new, 0o644, 0)
    return {'role': role, 'state': 'PARITY_ON' if on else 'PARITY_OFF', 'parity_route': route if on else None,
            'gui': 'REOPEN_GUTOCHAT', 'backup': str(backup) if backup else None}
