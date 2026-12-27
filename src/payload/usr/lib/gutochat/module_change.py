"""Add one more radio to, or remove one radio from, an existing module registration.

The first registration stays in module_install.commission. Here the whole recipe is
derived again from ALL registered radios, the same way module_lifecycle validates it
at every start, so a change can never leave files that the next start rejects.
Only the added (or removed) radio's own files change, together with the three
registration records. Same protected store, backup, journal and rollback as the
first registration; the adapter is never started here.
"""
import copy
import hashlib
import json
from adapter_manifest import make_recipe, require

RECORDS = ('registry.json', 'module_registration.json', 'installation.json')


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _state(store):
    core = json.loads(store.read('config', 'config.json')['raw'])
    manifest = json.loads(store.read('config', 'installation.json')['raw'])
    registry = json.loads(store.read('config', 'registry.json')['raw'])
    raw = store.read('config', 'module_registration.json')
    modules = json.loads(raw['raw']) if raw else None
    return core, manifest, registry, modules


def _recipe(layout, core, manifest, devices, inventory, ready):
    """The recipe for exactly these radios, derived like module_lifecycle.templates."""
    s = layout.selection(**manifest['selection'])
    core_units = layout.units(s, layout.radio_from(core))
    base = {'schema_version': 1, 'selection': s,
            'units': {n: sha(b) for n, b in core_units.items()}}
    basic = layout.configuration(s, core.get('api_port'))
    return make_recipe(basic, base, layout.registry(s), devices, inventory, ready), core_units


def _check_current(layout, core, manifest, registry, modules, ready):
    """The stored registration must be exactly what its own radios give; returns that recipe."""
    require(isinstance(modules, dict) and set(modules) == {'schema_version', 'devices', 'inventory'}
            and modules['schema_version'] == 1, 'MODULE_REGISTRATION_INVALID')
    recipe, core_units = _recipe(layout, core, manifest, modules['devices'], modules['inventory'], ready)
    require(registry == recipe['registry'], 'MODULE_REGISTRY_CHANGED')
    expected = {n: sha(b) for n, b in core_units.items()}
    expected.update({n: sha(t.encode()) for n, t in recipe['units'].items()})
    require(manifest['units'] == expected, 'CORE_UNIT_TEMPLATE_CHANGED')
    return recipe


def plan_add(store, layout, device, observe_inventory, ready):
    """Files to write to register one more radio. Every registered radio must be connected and unchanged."""
    core, manifest, registry, modules = _state(store)
    current = _check_current(layout, core, manifest, registry, modules, ready)
    found = observe_inventory()
    for usb_id, observed in modules['inventory'].items():
        require(usb_id in found, 'REGISTERED_RADIO_NOT_CONNECTED')
        require(found[usb_id] == observed, 'REGISTERED_USB_CHANGED')
    require(device['usb_id'] in found, 'USB_NOT_OBSERVED')
    require(device['usb_id'] not in modules['inventory'], 'RADIO_ALREADY_REGISTERED')
    inventory = dict(modules['inventory'], **{device['usb_id']: found[device['usb_id']]})
    devices = modules['devices'] + [device]
    recipe, _ = _recipe(layout, core, manifest, devices, inventory, ready)
    route = device['route_key']
    binding = recipe['registry']['bindings'][route]
    s = manifest['selection']
    for name, text in current['units'].items():
        require(recipe['units'][name] == text, 'EXISTING_ADAPTER_CHANGED')
    manifest_after = copy.deepcopy(manifest)
    manifest_after['units'][binding['unit']] = sha(recipe['units'][binding['unit']].encode())
    writes = {
        ('config', binding['config_file']): {'raw': encoded(recipe['configs'][binding['config_file']]), 'mode': 0o640, 'gid': s['gid']},
        ('unit', binding['unit']): {'raw': recipe['units'][binding['unit']].encode(), 'mode': 0o644, 'gid': 0},
        ('config', 'registry.json'): {'raw': encoded(recipe['registry']), 'mode': 0o600, 'gid': 0},
        ('config', 'module_registration.json'): {'raw': encoded({'schema_version': 1, 'devices': devices, 'inventory': inventory}), 'mode': 0o600, 'gid': 0},
        ('config', 'installation.json'): {'raw': encoded(manifest_after), 'mode': 0o600, 'gid': 0},
    }
    return {'action': 'ADD', 'route': route, 'writes': writes, 'removes': [], 'new_unit': binding['unit'],
            'units': sorted(recipe['units']), 'routes': sorted(recipe['registry']['bindings'])}


def plan_remove(store, layout, route, ready):
    """Files to change to remove one registered radio. It must be deselected first; it need not be connected."""
    core, manifest, registry, modules = _state(store)
    require(modules is not None, 'NO_RADIO_REGISTERED')
    current = _check_current(layout, core, manifest, registry, modules, ready)
    require(route in current['registry']['bindings'], 'ADAPTER_NOT_REGISTERED')
    require(route not in [r.get('route_key') for r in core.get('meshtastic_radios', []) + core.get('meshcore_radios', [])], 'RADIO_STILL_SELECTED')
    binding = current['registry']['bindings'][route]
    gone = [d for d in modules['devices'] if d['route_key'] == route]
    devices = [d for d in modules['devices'] if d['route_key'] != route]
    inventory = {k: v for k, v in modules['inventory'].items() if k not in {d['usb_id'] for d in gone}}
    s = layout.selection(**manifest['selection'])
    manifest_after = copy.deepcopy(manifest)
    del manifest_after['units'][binding['unit']]
    removes = [('config', binding['config_file']), ('unit', binding['unit'])]
    writes = {('config', 'installation.json'): {'raw': encoded(manifest_after), 'mode': 0o600, 'gid': 0}}
    if devices:
        recipe, _ = _recipe(layout, core, manifest, devices, inventory, ready)
        for name, text in recipe['units'].items():
            require(current['units'][name] == text, 'EXISTING_ADAPTER_CHANGED')
        writes[('config', 'registry.json')] = {'raw': encoded(recipe['registry']), 'mode': 0o600, 'gid': 0}
        writes[('config', 'module_registration.json')] = {'raw': encoded({'schema_version': 1, 'devices': devices, 'inventory': inventory}), 'mode': 0o600, 'gid': 0}
        routes = sorted(recipe['registry']['bindings'])
    else:
        # The last radio: back to a core-only installation, exactly as module_lifecycle expects without modules.
        writes[('config', 'registry.json')] = {'raw': encoded(layout.registry(s)), 'mode': 0o600, 'gid': 0}
        removes.append(('config', 'module_registration.json'))
        routes = []
    return {'action': 'REMOVE', 'route': route, 'writes': writes, 'removes': removes, 'old_unit': binding['unit'],
            'units': sorted(current['registry']['bindings'][r]['unit'] for r in current['registry']['bindings']), 'routes': routes}


def apply(plan, make_plan, store, services):
    """Write the plan with backup, journal and rollback. make_plan() must give the same plan again after the broker stops."""
    keys = list(plan['writes']) + list(plan['removes'])
    require(len(set(keys)) == len(keys), 'PLAN_INVALID')
    before = {key: store.read(*key) for key in keys}
    for key in plan['writes']:
        if key[1] not in RECORDS:
            require(before[key] is None, 'ADAPTER_FILE_ALREADY_EXISTS')
    for key in plan['removes']:
        require(before[key] is not None, 'ADAPTER_FILE_MISSING')
    if plan['action'] == 'REMOVE':
        require(services.adapter_inactive_disabled(plan['old_unit']), 'ADAPTER_STILL_ACTIVE')
    broker = services.snapshot_broker()
    require(broker['active'] is True, 'BROKER_MUST_BE_RUNNING')
    store.backup(before)
    record = {'state': 'BACKED_UP', 'action': plan['action'], 'route': plan['route'],
              'files': [{'space': space, 'name': name, 'old_sha256': sha(before[(space, name)]['raw']) if before[(space, name)] else None}
                        for space, name in keys]}
    store.journal(record)
    done = []
    try:
        services.stop_broker()
        require(make_plan() == plan, 'PLAN_CHANGED')
        record['state'] = 'WRITING'
        store.journal(record)
        for key, meta in plan['writes'].items():
            done.append(key)
            store.write(*key, meta=meta, expected=before[key])
        for key in plan['removes']:
            done.append(key)
            store.remove(*key, expected=before[key])
        services.reload()
        if plan['action'] == 'ADD':
            require(services.adapter_inactive_disabled(plan['new_unit']), 'ADAPTER_ACTIVATED_EXTERNALLY')
        services.start_broker()
        require(services.broker_healthy(), 'BROKER_HEALTH_CHECK_FAILED')
        for key, meta in plan['writes'].items():
            require(store.read(*key) == meta, 'INSTALL_POSTCHECK_FAILED')
        for key in plan['removes']:
            require(store.read(*key) is None, 'INSTALL_POSTCHECK_FAILED')
        record['state'] = 'COMPLETE_DISABLED'
        store.journal(record)
        return {'state': 'REGISTERED' if plan['action'] == 'ADD' else 'UNREGISTERED', 'route': plan['route'],
                'registered_routes': plan['routes'], 'activation': 'NOT_STARTED'}
    except Exception:
        record['state'] = 'ROLLING_BACK'
        store.journal(record)
        try:
            services.stop_broker()
            for key in reversed(done):
                current = store.read(*key)
                if current == before[key]:
                    continue
                if key in plan['writes']:
                    require(current == plan['writes'][key], 'EXTERNAL_CHANGE_REQUIRES_REVIEW')
                    if before[key] is None:
                        store.remove(*key, expected=current)
                    else:
                        store.write(*key, meta=before[key], expected=current)
                else:
                    require(current is None, 'EXTERNAL_CHANGE_REQUIRES_REVIEW')
                    store.write(*key, meta=before[key], expected=None)
            services.reload()
            if broker['active']:
                services.start_broker()
            require(services.broker_healthy(), 'ROLLBACK_BROKER_HEALTH_FAILED')
            for key, meta in before.items():
                require(store.read(*key) == meta, 'ROLLBACK_POSTCHECK_FAILED')
            record['state'] = 'ROLLED_BACK'
            store.journal(record)
            return {'state': 'ROLLED_BACK', 'route': plan['route'], 'activation': 'NOT_STARTED'}
        except Exception:
            record['state'] = 'ROLLBACK_FAILED_REVIEW_REQUIRED'
            store.journal(record)
            store.block_new_operations()
            raise
