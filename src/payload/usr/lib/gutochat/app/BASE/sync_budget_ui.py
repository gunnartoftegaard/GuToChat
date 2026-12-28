"""QUOTA257: «Synkroniser med Field» per Base radio, within the airtime budget (plan rev4).

The box lists Base's radios, which of them Field gets (links.json forward_routes) and how often
(links.json sync_intervals).  It estimates the airtime with airtime_budget and refuses a choice that would pass
90 % of the limit.  The window has no admin rights: it never writes links.json, it shows the admin.py commands
that make the change (run with sudo), in an order that never passes the budget on the way.
"""
import json

import airtime_budget
import region as region_profile

LINKS_PATH = '/etc/gutochat/base/links.json'
REGION_FOLDER = '/etc/gutochat/base'   # REGION258: region.json (EU868 when missing)
ADMIN = 'sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py'

TEXT = {
    'nb': {
        'title': 'Synkroniser med Field (luftbudsjett)',
        'intro': ('Kryss av radioene Field skal få fra Base, og velg hvor ofte. Grensen er {limit} % sendetid i timen '
                  '({region}) på den private radiolenken. GuToChat tillater opptil {share} % av grensen; resten er '
                  'plass til meldinger. En radio som ikke er krysset av, brukes fortsatt på Base.'),
        'intro_free': ('Kryss av radioene Field skal få fra Base, og velg hvor ofte. Regionen {region} har ingen fast '
                       'grense for sendetid; anslaget viser bruken av den private radiolenken. Båndet deles med andre, '
                       'så velg ikke oftere enn nødvendig. En radio som ikke er krysset av, brukes fortsatt på Base.'),
        'total_free': 'Anslag: Base {base} % · Field {field} % av timen (ingen fast grense i {region}).',
        'columns': ('Radio', 'Navn', 'Type', 'Med Field', 'Takt', 'Base s/t', 'Field s/t'),
        'yes': 'Ja', 'no': 'Nei', 'fixed': 'Ja (fast)',
        'sync': 'Synkroniser med Field', 'interval': 'Takt', 'apply': 'Bruk på valgt radio', 'reset': 'Tilbakestill',
        'copy': 'Kopier kommandoene',
        'minutes': '{n} min',
        'total': 'Anslag: Base {base} % · Field {field} % av {limit} % (tillatt {allowed} %).',
        'over': 'Ikke plass i kvoten: fjern et annet nett eller velg sjeldnere synk.',
        'over_any': 'Ikke plass i kvoten for denne radioen, selv med {n} min: fjern et annet nett først.',
        'parity': 'Denne radioen bærer status, klokke og posisjoner til Field og kan ikke tas bort her.',
        'select': 'Velg en radio i listen.',
        'commands': 'Kommandoer som gjør endringen (kjøres i terminal med sudo; vinduet endrer ikke oppsettet selv):',
        'none': 'Ingen endringer.',
        'field': '# På Field:',
        'unreadable': 'Kunne ikke lese Base sitt synkoppsett (links.json): {error}',
    },
    'en': {
        'title': 'Sync with Field (airtime budget)',
        'intro': ('Tick the radios Field gets from Base, and choose how often. The limit is {limit} % of each hour '
                  '({region}) on the private radio link. GuToChat allows up to {share} % of the limit; the rest is '
                  'room for messages. A radio that is not ticked is still used on Base.'),
        'intro_free': ('Tick the radios Field gets from Base, and choose how often. The region {region} has no fixed '
                       'airtime limit; the estimate shows the use of the private radio link. The band is shared with '
                       'others, so do not sync more often than needed. A radio that is not ticked is still used on Base.'),
        'total_free': 'Estimate: Base {base} % · Field {field} % of the hour (no fixed limit in {region}).',
        'columns': ('Radio', 'Name', 'Type', 'To Field', 'Interval', 'Base s/h', 'Field s/h'),
        'yes': 'Yes', 'no': 'No', 'fixed': 'Yes (fixed)',
        'sync': 'Sync with Field', 'interval': 'Interval', 'apply': 'Apply to selected radio', 'reset': 'Reset',
        'copy': 'Copy the commands',
        'minutes': '{n} min',
        'total': 'Estimate: Base {base} % · Field {field} % of {limit} % (allowed {allowed} %).',
        'over': 'No room in the budget: remove another network or choose a slower sync.',
        'over_any': 'No room in the budget for this radio, even at {n} min: remove another network first.',
        'parity': 'This radio carries status, clock and positions to Field and cannot be removed here.',
        'select': 'Select a radio in the list.',
        'commands': 'Commands that make the change (run in a terminal with sudo; the window does not change the setup itself):',
        'none': 'No changes.',
        'field': '# On Field:',
        'unreadable': "Could not read Base's sync setup (links.json): {error}",
    },
}


def words(language):
    return TEXT['en' if language == 'en' else 'nb']


def percent(seconds, language='nb'):
    text = f'{seconds / 36.0:.2f}'
    return text if language == 'en' else text.replace('.', ',')


def read_links(path=LINKS_PATH):
    """{'forward_routes', 'parity_route', 'sync_intervals'} from Base's links.json; empty when there is none."""
    try:
        with open(path, 'rb') as handle:
            record = json.loads(handle.read(65536))
    except FileNotFoundError:
        return {'forward_routes': [], 'parity_route': None, 'sync_intervals': {}}
    if not isinstance(record, dict) or not isinstance(record.get('forward_routes'), list):
        raise ValueError('LINKS_INVALID')
    intervals = record.get('sync_intervals', {})
    if not isinstance(intervals, dict):
        raise ValueError('LINKS_INVALID')
    return {'forward_routes': [str(r) for r in record['forward_routes']], 'parity_route': record.get('parity_route'),
            'sync_intervals': {str(k): v for k, v in intervals.items()}}


def radios(config):
    """Base's enabled radios as (route, label, kind), Meshtastic first, as in the device table."""
    result = []
    for list_name, kind in (('meshtastic_radios', 'meshtastic'), ('meshcore_radios', 'meshcore')):
        for item in config.get(list_name, []) or []:
            if isinstance(item, dict) and item.get('route_key') and item.get('enabled', True):
                result.append((str(item['route_key']), str(item.get('label', '')), kind))
    return result


def state_from_links(links):
    """{route: interval} for the routes Field gets now."""
    intervals = links.get('sync_intervals', {})
    return {route: intervals.get(route, airtime_budget.DEFAULT_INTERVAL) for route in links.get('forward_routes', [])}


def read_region(folder=REGION_FOLDER):
    """REGION258: Base's region profile name; EU868 when region.json is missing or cannot be read."""
    try:
        return region_profile.read(folder)
    except (OSError, ValueError):
        return region_profile.DEFAULT


def estimate(state, region=airtime_budget.DEFAULT_REGION):
    return airtime_budget.estimate(list(state), dict(state), region)


def fits(state, route, interval, region=airtime_budget.DEFAULT_REGION):
    wanted = dict(state)
    wanted[route] = interval
    return estimate(wanted, region)['ok']


def fastest_fit(state, route, region=airtime_budget.DEFAULT_REGION):
    """The shortest interval at which ``route`` fits, or None when none does."""
    for interval in airtime_budget.INTERVALS:
        if fits(state, route, interval, region):
            return interval
    return None


def change(state, route, synced, interval, parity_route=None, region=airtime_budget.DEFAULT_REGION):
    """New state with ``route`` synced at ``interval`` or not; ValueError with the reason when refused."""
    wanted = dict(state)
    if not synced:
        if route == parity_route:
            raise ValueError('PARITY_USES_ROUTE')
        wanted.pop(route, None)
        return wanted
    if not airtime_budget.valid_interval(interval):
        raise ValueError('SYNC_INTERVAL_INVALID')
    wanted[route] = interval
    if not estimate(wanted, region)['ok']:
        raise ValueError('AIRTIME_BUDGET_EXCEEDED')
    return wanted


def commands(old, new):
    """admin.py lines that turn ``old`` into ``new`` ({route: interval}), freeing airtime before using it:
    removals, then slower intervals, then faster intervals and new radios.  Field's lines come last."""
    off = sorted(set(old) - set(new))
    slower = sorted(r for r in set(old) & set(new) if new[r] > old[r])
    faster = sorted(r for r in set(old) & set(new) if new[r] < old[r])
    added = sorted(set(new) - set(old))
    lines = [f'{ADMIN} gateway base {route} off' for route in off]
    lines += [f'{ADMIN} gateway base {route} on --interval {new[route]}' for route in slower + faster + added]
    field = [f'{ADMIN} gateway field {route} off' for route in off]
    field += [f'{ADMIN} gateway field {route} on' for route in added]
    return lines, field


def add_sync_section(panel, app, tk=None, ttk=None, links_path=LINKS_PATH):
    """Put the box under Base's device table, before the proposal buttons (the status line stays last)."""
    if tk is None or ttk is None:
        import tkinter as tk
        from tkinter import ttk
    box = SyncBox(panel, app, tk, ttk, language=getattr(app, 'ui_language', 'nb'), links_path=links_path)
    slaves = [w for w in panel.pack_slaves() if w is not box.frame]
    status = getattr(panel, 'status', None)
    if status in slaves:
        index = slaves.index(status)
        box.frame.pack(fill='x', pady=(0, 12), before=slaves[index - 1] if index > 0 else status)
    else:
        box.frame.pack(fill='x', pady=(12, 12))
    app.sync_box = box
    return box


class SyncBox:
    def __init__(self, parent, app, tk, ttk, *, language='nb', links_path=LINKS_PATH, region_folder=REGION_FOLDER):
        self.tk, self.ttk = tk, ttk
        self.language = language
        self.w = words(language)
        self.config = getattr(app, 'config', {}) or {}
        self.links_path = links_path
        self.region = read_region(region_folder)
        self.frame = ttk.LabelFrame(parent, text=self.w['title'], padding=10)
        profile = airtime_budget.REGIONS[self.region]
        share = int(round(airtime_budget.WARN_SHARE * 100))
        if profile['limit_percent'] is None:
            intro = self.w['intro_free'].format(region=self.region)
        else:
            intro = self.w['intro'].format(limit=percent(profile['limit_percent'] * 36.0, language), region=self.region,
                                           share=share)
        ttk.Label(self.frame, wraplength=1000, text=intro).pack(anchor='w', pady=(0, 8))
        columns = ('route', 'label', 'kind', 'sync', 'interval', 'base', 'field')
        self.table = ttk.Treeview(self.frame, columns=columns, show='headings', height=5)
        for key, title in zip(columns, self.w['columns']):
            self.table.heading(key, text=title)
            self.table.column(key, width=200 if key == 'label' else 100)
        self.table.pack(fill='x')
        self.table.bind('<<TreeviewSelect>>', self.select)
        form = ttk.Frame(self.frame)
        form.pack(fill='x', pady=8)
        self.synced = tk.BooleanVar(self.frame, value=False)
        self.sync_check = ttk.Checkbutton(form, text=self.w['sync'], variable=self.synced)
        self.sync_check.pack(side='left', padx=(0, 12))
        ttk.Label(form, text=self.w['interval']).pack(side='left')
        self.choices = [self.w['minutes'].format(n=s // 60) for s in airtime_budget.INTERVALS]
        self.interval = ttk.Combobox(form, state='readonly', width=10, values=self.choices)
        self.interval.current(0)
        self.interval.pack(side='left', padx=(4, 12))
        ttk.Button(form, text=self.w['apply'], command=self.apply).pack(side='left', padx=(0, 8))
        ttk.Button(form, text=self.w['reset'], command=self.reset).pack(side='left')
        self.total = ttk.Label(self.frame, text='', wraplength=1000)
        self.total.pack(anchor='w')
        self.reason = ttk.Label(self.frame, text='', wraplength=1000, foreground='#a40000')
        self.reason.pack(anchor='w', pady=(2, 6))
        ttk.Label(self.frame, text=self.w['commands'], wraplength=1000).pack(anchor='w')
        self.text = tk.Text(self.frame, height=5, width=110, wrap='none')
        self.text.pack(fill='x', pady=(2, 4))
        ttk.Button(self.frame, text=self.w['copy'], command=self.copy).pack(anchor='w')
        self.reset()

    def reset(self):
        try:
            self.links = read_links(self.links_path)
            self.reason.configure(text='')
        except (OSError, ValueError) as error:
            self.links = {'forward_routes': [], 'parity_route': None, 'sync_intervals': {}}
            self.reason.configure(text=self.w['unreadable'].format(error=error))
        self.current = state_from_links(self.links)
        self.state = dict(self.current)
        self.refresh()

    def interval_seconds(self):
        index = self.interval.current()
        return airtime_budget.INTERVALS[index if 0 <= index < len(airtime_budget.INTERVALS) else 0]

    def refresh(self):
        self.table.delete(*self.table.get_children())
        result = estimate(self.state, self.region)
        for route, label, kind in radios(self.config):
            row = result['routes'].get(route)
            if row is None:
                values = (route, label, kind, self.w['no'], '', '', '')
            else:
                synced = self.w['fixed'] if route == self.links.get('parity_route') else self.w['yes']
                values = (route, label, kind, synced, self.w['minutes'].format(n=row['interval'] // 60),
                          f"{row['base']:.1f}", f"{row['field']:.1f}")
            self.table.insert('', 'end', iid=route, values=values)
        if result['limit_seconds'] is None:
            total = self.w['total_free'].format(base=percent(result['base'], self.language),
                                                field=percent(result['field'], self.language), region=self.region)
        else:
            total = self.w['total'].format(
                base=percent(result['base'], self.language), field=percent(result['field'], self.language),
                limit=percent(result['limit_seconds'], self.language),
                allowed=percent(result['allowed_seconds'], self.language))
        self.total.configure(text=total)
        base, field = commands(self.current, self.state)
        lines = base + ([self.w['field']] + field if field else [])
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(lines) if lines else self.w['none'])
        self.text.configure(state='disabled')

    def selected(self):
        chosen = self.table.selection()
        return chosen[0] if chosen else None

    def select(self, event=None):
        route = self.selected()
        if route is None:
            return
        self.reason.configure(text='')
        synced = route in self.state
        self.synced.set(synced)
        if synced:
            self.interval.current(airtime_budget.INTERVALS.index(self.state[route]))
        elif fastest_fit(self.state, route, self.region) is not None:
            self.interval.current(airtime_budget.INTERVALS.index(fastest_fit(self.state, route, self.region)))
        parity = route == self.links.get('parity_route')
        possible = synced or fastest_fit(self.state, route, self.region) is not None
        self.sync_check.state(['disabled'] if parity or not possible else ['!disabled'])
        if parity:
            self.reason.configure(text=self.w['parity'])
        elif not possible:
            self.reason.configure(text=self.w['over_any'].format(n=airtime_budget.INTERVALS[-1] // 60))

    def apply(self):
        route = self.selected()
        if route is None:
            self.reason.configure(text=self.w['select'])
            return
        try:
            self.state = change(self.state, route, self.synced.get(), self.interval_seconds(),
                                self.links.get('parity_route'), self.region)
            self.reason.configure(text='')
        except ValueError as error:
            reason = str(error)
            self.reason.configure(text=self.w['parity'] if reason == 'PARITY_USES_ROUTE' else self.w['over'])
        self.refresh()
        if self.table.exists(route):
            self.table.selection_set(route)

    def copy(self):
        base, field = commands(self.current, self.state)
        lines = base + ([self.w['field']] + field if field else [])
        self.frame.clipboard_clear()
        self.frame.clipboard_append('\n'.join(lines))
