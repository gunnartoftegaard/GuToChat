import copy
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from device_setup import selection_from_config, create_plan, save_plan

TEXT = {
 'nb': ['Oppsett og enheter', 'Velg ønsket oppsett. Kontroller installasjonen før du tar endringer i bruk.',
        'Privat radiosamband (Waveshare eller støttet adapter)', 'Meshtastic- og MeshCore-enheter på denne maskinen',
        'Rute-ID', 'Navn', 'API-port', 'Kanal', 'Valgt', 'Legg til / oppdater', 'Fjern valgt',
        'Kontroller forslag', 'Lagre forslag…', 'Tilbakestill til dagens oppsett',
        'SDR, APRS og kartpublisering beholdes som i dagens oppsett. Nye USB-enheter og tjenester må konfigureres før aktivering.',
        'Forslaget er ikke tatt i bruk. Endringer: {count}. Kontrollert aktivering med backup, profilkontroll og USB-/tjenestekontroll gjenstår.',
        'Ugyldig oppsett', 'Forslaget er lagret. Dagens oppsett er uendret.', 'Oppsett',
        'Ikke valgt', 'Velg en rad for å redigere eller fjerne den. Ny rute-ID oppretter en ny enhet. API-porten tilhører en lokal Meshtastic-tjeneste; den oppretter ikke tjenesten.',
        'Fjern den gamle raden først dersom rute-ID skal endres.', 'Type'],
 'en': ['Setup and devices', 'Choose your setup. Check the installation before applying changes.',
        'Private radio link (Waveshare or supported adapter)', 'Meshtastic and MeshCore devices on this computer',
        'Route ID', 'Name', 'API port', 'Channel', 'Selected', 'Add / update', 'Remove selected',
        'Check proposal', 'Save proposal…', 'Reset to current setup',
        'SDR, APRS and map publication retain their current configuration. New USB devices and services must be configured before activation.',
        'Proposal not applied. Changes: {count}. Controlled activation with backup, profile validation and USB/service checks is still required.',
        'Invalid setup', 'Proposal saved. The current setup is unchanged.', 'Setup',
        'Not selected', 'Select a row to edit or remove it. A new route ID creates a new device. The API port belongs to a local Meshtastic service; it does not create that service.',
        'Remove the old row first when changing its route ID.', 'Type']}

class SetupPanel(ttk.Frame):
    def __init__(self, parent, config, language):
        super().__init__(parent, padding=12)
        self.config = config
        self.words = TEXT['en' if language == 'en' else 'nb']
        self.selection = selection_from_config(config)
        self.private = tk.BooleanVar(self, value=self.selection['private_radio_enabled'])
        ttk.Label(self, text=self.words[1], wraplength=1000).pack(anchor='w', pady=(0, 12))
        ttk.Checkbutton(self, text=self.words[2], variable=self.private, command=self.invalidate).pack(anchor='w')
        ttk.Label(self, text=self.words[3]).pack(anchor='w', pady=(14, 5))
        self.table = ttk.Treeview(self, columns=('type', 'route', 'label', 'port', 'channel', 'enabled'), show='headings', height=6)
        for key, word in zip(self.table['columns'], [self.words[22]] + self.words[4:9]):
            self.table.heading(key, text=word); self.table.column(key, width=110 if key == 'type' else 160)
        self.table.pack(fill='x'); self.table.bind('<<TreeviewSelect>>', self.select_row)
        form = ttk.Frame(self); form.pack(fill='x', pady=10)
        self.fields = {}
        for column, key in enumerate(('route_key', 'label', 'api_port', 'channel_index')):
            ttk.Label(form, text=self.words[4 + column]).grid(row=0, column=column, sticky='w')
            entry = ttk.Entry(form, width=24 if column < 2 else 10)
            entry.grid(row=1, column=column, padx=(0, 8)); self.fields[key] = entry
        self.enabled = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(form, text=self.words[8], variable=self.enabled).grid(row=1, column=4)
        ttk.Button(form, text=self.words[9], command=self.upsert).grid(row=1, column=5, padx=10)
        ttk.Button(form, text=self.words[10], command=self.remove).grid(row=1, column=6)
        ttk.Label(self, text=self.words[20], wraplength=1050).pack(anchor='w', pady=(0, 12))
        ttk.Label(self, text=self.words[14], wraplength=1050).pack(anchor='w', pady=(0, 12))
        buttons = ttk.Frame(self); buttons.pack(fill='x')
        for index, action in ((11, self.check), (12, self.save), (13, self.reset)):
            ttk.Button(buttons, text=self.words[index], command=action).pack(side='left', padx=(0, 8))
        self.status = ttk.Label(self, text='', wraplength=1050); self.status.pack(anchor='w', pady=12)
        self.refresh_table()
        import os,pathlib
        module_wizard=pathlib.Path('/usr/lib/gutochat/module_setup_ui.py')
        if os.name=='posix' and module_wizard.is_file():
            def open_modules():
                import subprocess
                args=['/usr/bin/python3','-I',str(module_wizard)]
                if language=='en':args.append('--english')
                subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            ttk.Button(buttons,text='Install radio module…' if language=='en' else 'Installer radiomodul…',command=open_modules).pack(side='left',padx=(0,8))

    def invalidate(self):
        if hasattr(self, "setup_backend"):
            from setup_ui_control import invalidate
            invalidate(self)
        self.status.configure(text=self.words[1])

    # MESHCORE253 F5: Meshtastic and MeshCore rows share the table; a row id is '<list>:<index>'.
    LISTS = (('meshtastic_radios', 'Meshtastic'), ('meshcore_radios', 'MeshCore'))

    def refresh_table(self):
        self.table.delete(*self.table.get_children())
        for list_name, type_name in self.LISTS:
            for index, item in enumerate(self.selection.get(list_name, [])):
                self.table.insert('', 'end', iid=f'{list_name}:{index}', values=(type_name, item['route_key'], item['label'], item['api_port'], item['channel_index'], self.words[8] if item['enabled'] else self.words[19]))
        self.invalidate()

    def selected_row(self):
        selected = self.table.selection()
        if not selected: return None, None
        list_name, index = selected[0].split(':')
        return list_name, int(index)

    def select_row(self, event=None):
        list_name, index = self.selected_row()
        if list_name is None: return
        item = self.selection[list_name][index]
        for key, entry in self.fields.items():
            entry.delete(0, 'end'); entry.insert(0, str(item[key]))
        self.enabled.set(item['enabled'])

    def desired(self):
        result = copy.deepcopy(self.selection)
        result['private_radio_enabled'] = self.private.get()
        return result

    def upsert(self):
        try:
            item = {key: entry.get().strip() for key, entry in self.fields.items()}
            item.update(api_port=int(item['api_port']), channel_index=int(item['channel_index']), enabled=self.enabled.get(), api_host='127.0.0.1')
            list_name, index = self.selected_row()
            if list_name is not None and self.selection[list_name][index]['route_key'] != item['route_key']:
                raise ValueError(self.words[21])
            # An existing route stays in its own list; a new route is a Meshtastic row (MeshCore rows come from registration).
            target = next((name for name, _ in self.LISTS if any(old['route_key'] == item['route_key'] for old in self.selection.get(name, []))), list_name or 'meshtastic_radios')
            desired = self.desired()
            desired[target] = [old for old in desired[target] if old['route_key'] != item['route_key']] + [item]
            create_plan(self.config, desired)
            self.selection = desired; self.refresh_table()
        except (ValueError, TypeError) as error:
            messagebox.showerror(self.words[16], str(error), parent=self)

    def remove(self):
        list_name, index = self.selected_row()
        if list_name is not None:
            del self.selection[list_name][index]; self.refresh_table()
            for entry in self.fields.values(): entry.delete(0, 'end')  # LORA260 L3b: the removed radio's values go too

    def check(self):
        try:
            plan = create_plan(self.config, self.desired())
            self.status.configure(text=self.words[15].format(count=len(plan['changes'])))
            return plan
        except (ValueError, TypeError) as error:
            messagebox.showerror(self.words[16], str(error), parent=self)
            return None

    def save(self):
        plan = self.check()
        if plan is None: return
        path = filedialog.asksaveasfilename(parent=self, title=self.words[12], defaultextension='.json', initialfile='GuToChat_setup_proposal.json', filetypes=[('JSON', '*.json')])
        if not path: return
        try:
            save_plan(path, plan)
            self.status.configure(text=self.words[17])
        except OSError as error:
            messagebox.showerror(self.words[16], str(error), parent=self)

    def reset(self):
        self.selection = selection_from_config(self.config)
        self.private.set(self.selection['private_radio_enabled'])
        for entry in self.fields.values(): entry.delete(0, 'end')
        self.refresh_table()

class ScrollHost(ttk.Frame):
    """2.5.2: the setup tab scrolls when the window is lower than its content, so every button can be reached."""
    def __init__(self, parent, stretch=False):
        super().__init__(parent)
        background = ttk.Style(self).lookup('TFrame', 'background') or None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=background)
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.content = None
        self.stretch = stretch  # MESHCORE253 F6 b4: a tab whose lists and maps fill a high window
        self.window = None
        self.canvas.bind('<Configure>', self.fit)
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.bind_all(sequence, self.wheel, add='+')

    def hold(self, content):
        self.content = content
        self.window = self.canvas.create_window(0, 0, window=content, anchor='nw')
        content.bind('<Configure>', self.region, add='+')
        if self.stretch:
            self.after(1000, self.track)

    def region(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all') or (0, 0, 0, 0))

    def fit(self, event):
        if self.window is not None:
            self.canvas.itemconfigure(self.window, width=event.width)
            if self.stretch:
                self.canvas.itemconfigure(self.window, height=max(self.content.winfo_reqheight(), event.height))
        self.region()

    def scrollable(self):
        return self.content is not None and self.content.winfo_reqheight() > self.canvas.winfo_height()

    def track(self):
        """MESHCORE253 F6 b4: follow the content's wanted height (new rows, longer texts), so nothing is cut off."""
        try:
            if self.window is not None:
                want = max(self.content.winfo_reqheight(), self.canvas.winfo_height())
                if str(self.canvas.itemcget(self.window, 'height')) != str(want):
                    self.canvas.itemconfigure(self.window, height=want)
                    self.region()
            self.after(1000, self.track)
        except tk.TclError:
            pass  # the window is closing

    def wheel(self, event):
        widget = event.widget
        if not isinstance(widget, tk.Misc) or not str(widget).startswith(str(self)) or not self.scrollable():
            return None
        if widget is not self.canvas and widget.winfo_class() in ('Treeview', 'Text', 'Listbox', 'TCombobox', 'Spinbox', 'TSpinbox'):
            return None  # lists and text fields scroll themselves
        up = getattr(event, 'num', 0) == 4 or getattr(event, 'delta', 0) > 0
        self.canvas.yview_scroll(-1 if up else 1, 'units')
        return 'break'

class ScrollNotebook(ttk.Notebook):
    """MESHCORE253 F6 b4: every tab scrolls like «Oppsett og enheter». page() gives the frame a tab is built in;
    the callers keep using that frame as the tab (add, insert, select), and select() names it back."""
    def __init__(self, parent, **options):
        super().__init__(parent, **options)
        self.hosts = {}
        self.contents = {}

    def page(self):
        host = ScrollHost(self, stretch=True)
        content = ttk.Frame(host.canvas)
        host.hold(content)
        self.hosts[str(content)] = host
        self.contents[str(host)] = content
        return content

    def host(self, tab):
        return self.hosts.get(str(tab), tab)

    def add(self, child, **options):
        return super().add(self.host(child), **options)

    def insert(self, pos, child, **options):
        return super().insert(self.host(pos), self.host(child), **options)

    def select(self, tab_id=None):
        if tab_id is None:
            current = super().select()
            content = self.contents.get(str(current))
            return str(content) if content is not None else current
        return super().select(self.host(tab_id))

    def tab(self, tab_id, option=None, **options):
        return super().tab(self.host(tab_id), option, **options)

    def index(self, tab_id):
        return super().index(self.host(tab_id))

def add_setup_tab(app):
    app.setup_scroll = ScrollHost(app.notebook)
    app.setup_panel = SetupPanel(app.setup_scroll.canvas, app.config, app.ui_language)
    app.setup_scroll.hold(app.setup_panel)
    app.notebook.insert(app.help_tab, app.setup_scroll, text=app.setup_panel.words[0])
    from setup_ui_control import attach
    backend=app.setup_coordinator
    registered=getattr(backend,'registered_adapters',[]) if backend is not None else []
    if registered:
        from adapter_catalog import merge_registered
        from device_setup import create_plan
        desired=merge_registered(app.setup_panel.selection,registered)
        create_plan(app.config,desired)
        app.setup_panel.selection=desired
        app.setup_panel.refresh_table()
    attach(app.setup_panel, backend, app._close, app.ui_language)
    try:  # 2.5.0: the station's call sign, APRS-IS settings and position at the top of the tab
        from station_setup_ui import add_station_section
        add_station_section(app.setup_panel, app)
    except Exception as error:
        import sys
        print(f"Station setup not shown: {type(error).__name__}: {error}", file=sys.stderr)
    try:  # 2.5.0: the «Klokke» box first in the tab, above the station box (as on the running Base/Field)
        from clock_view import add_clock_section
        add_clock_section(app.setup_panel, app, "base")
    except Exception as error:
        import sys
        print(f"Clock box not shown: {type(error).__name__}: {error}", file=sys.stderr)
    try:  # QUOTA257: «Synkroniser med Field» per radio within the airtime budget, under the device table
        from sync_budget_ui import add_sync_section
        add_sync_section(app.setup_panel, app)
    except Exception as error:
        import sys
        print(f"Sync box not shown: {type(error).__name__}: {error}", file=sys.stderr)
