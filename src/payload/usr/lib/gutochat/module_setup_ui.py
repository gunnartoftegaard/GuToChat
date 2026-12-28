"""Bilingual optional radio registration; fixed argv, local authentication.

2.5.0: several radios. The wizard lists the radios already registered for the
role (from the adapter files the user may read), offers only USB radios that are
not registered, suggests a free route ID and API port, and can remove a radio
that is no longer selected in Setup and devices.
"""
import json,os,pathlib,queue,re,subprocess,sys,threading
sys.dont_write_bytecode=True
if os.name!='posix' or os.geteuid()==0:raise SystemExit('USE_ORDINARY_DESKTOP_ACCOUNT')
CODE=pathlib.Path('/usr/lib/gutochat');sys.path.insert(0,str(CODE))
CONFIG=pathlib.Path('/etc/gutochat')
FIRST_PORT=23001
KINDS={'meshtastic_usb':{'nb':'Meshtastic (USB)','en':'Meshtastic (USB)'},'meshcore_usb':{'nb':'MeshCore (USB, Companion)','en':'MeshCore (USB, Companion)'}}  # MESHCORE253 F6
from usb_inventory import inventory
from adapter_manifest import validate_device

TEXT={
 'nb':{'title':'Installer radiomodul','help':'Koble til én ledig radio om gangen med riktig antenne. Lukk GuToChat Base og Field før registrering. Radioen registreres avslått; velg og aktiver den senere i Oppsett og enheter. Frekvensoppsett endres ikke. Radioer med samme USB-serienummer kjennes igjen på USB-porten: la dem stå i samme port.','scan':'Finn USB-radioer','usb':'USB-enhet','role':'Oppsett','kind':'Radiotype','band':'Radioens frekvensbånd','route':'Rute-ID','label':'Navn','port':'Lokal API-port','channel':'Kanalindeks','apply':'Registrer radio','confirm':'Registrere denne radioen avslått for {role}?','done':'Radioen er registrert, men ikke aktivert. Åpne GuToChat og velg radioen i Oppsett og enheter.','failed':'Registreringen er ikke fullført. Årsak: {reason}','busy':'Venter på administratorbekreftelse og kontroll …','empty':'Ingen nye USB-radioer funnet.','close':'Lukk','registered':'Registrerte radioer','none':'Ingen radioer er registrert for dette oppsettet.','remove':'Fjern valgt radio','remove_confirm':'Fjerne radioen «{route}» fra {role}? Velg den bort i Oppsett og enheter først. Radioen selv endres ikke.','removed':'Radioen er fjernet.','remove_failed':'Radioen er ikke fjernet. Årsak: {reason}','pick':'Velg en registrert radio i listen først.','usb_port':'USB-port','usb_id':'USB-ID'},
 'en':{'title':'Install radio module','help':'Connect one spare radio at a time with a suitable antenna. Close GuToChat Base and Field before registration. The radio is registered disabled; select and activate it later in Setup and devices. Radio settings are not changed. Radios with the same USB serial number are known by their USB port: keep them in the same port.','scan':'Find USB radios','usb':'USB device','role':'Setup','kind':'Radio type','band':'Radio frequency band','route':'Route ID','label':'Name','port':'Local API port','channel':'Channel index','apply':'Register radio','confirm':'Register this radio disabled for {role}?','done':'The radio is registered, but not activated. Open GuToChat and select it in Setup and devices.','failed':'Registration is not complete. Reason: {reason}','busy':'Waiting for administrator confirmation and checks …','empty':'No new USB radios found.','close':'Close','registered':'Registered radios','none':'No radios are registered for this setup.','remove':'Remove selected radio','remove_confirm':'Remove the radio “{route}” from {role}? Deselect it in Setup and devices first. The radio itself is not changed.','removed':'The radio is removed.','remove_failed':'The radio is not removed. Reason: {reason}','pick':'Select a registered radio in the list first.','usb_port':'USB port','usb_id':'USB ID'}}


# REGION258 R4: the bands follow the role's region (region.json); 433 in US915 needs an amateur licence.
TEXT['nb']['amateur']='433 MHz krever radioamatørlisens i USA, og kryptert trafikk er ikke tillatt der (Part 97). Du har selv ansvaret for å følge reglene.'
TEXT['en']['amateur']='433 MHz requires an amateur radio licence in the USA, and encrypted traffic is not allowed there (Part 97). You are responsible for following the rules.'
AMATEUR_WARNING='AMATEUR_LICENSE_REQUIRED_NO_ENCRYPTION'

def bands_for(role,root=CONFIG):
    """REGION258 R4: (region name, bands) for the role; EU868 when region.json is missing or unreadable."""
    import region
    try:name=region.read(pathlib.Path(root)/role)
    except (OSError,ValueError):name=region.DEFAULT
    return name,region.profile(name)['bands']

def band_warning(region_name,band):
    import region
    return region.band_warning(region_name,band)

def registered(role,root=CONFIG):
    """Radios registered for the role, from the adapter files (0640, the user's group). Unreadable files are skipped."""
    found=[]
    folder=pathlib.Path(root)/role
    # MESHCORE253: MeshCore radios (mc-*.json) take routes and API ports too, so they are listed as well.
    try:files=[(path,'mesh-','meshtastic') for path in sorted(folder.glob('mesh-*.json'))]+[(path,'mc-','meshcore') for path in sorted(folder.glob('mc-*.json'))]
    except OSError:return found
    for path,prefix,part in files:
        try:mesh=json.loads(path.read_text()).get(part) or {}
        except (OSError,ValueError):continue
        route=mesh.get('route_key')
        if not isinstance(route,str) or path.name!=prefix+route+'.json':continue
        found.append({'route':route,'label':str(mesh.get('network_name','')),'port':mesh.get('api_port'),
                      'serial_port':str(mesh.get('serial_port','')),'capability':str(mesh.get('capability',''))})
    return found


def suggest(radios,band,kind='meshtastic_usb'):
    """A free route ID (mesh<band>, mesh<band>b, ...) and the next free API port."""
    routes={r['route'] for r in radios}
    base=('mc' if kind=='meshcore_usb' else 'mesh')+(band if band in ('433','868','915') else '')  # MESHCORE253 F6 b4: mc<band> for MeshCore; REGION258 R2: 915
    route=base
    for letter in 'bcdefghijklmnop':
        if route not in routes:break
        route=base+letter
    ports=[r['port'] for r in radios if type(r['port']) is int]
    port=max(ports+[FIRST_PORT-1])+1
    return route,str(port)


def unregistered(found,radios):
    """USB radios from the inventory that are not registered yet: {link name: usb id}."""
    used={r['serial_port'] for r in radios}
    return {pathlib.PurePosixPath(v['stable_path']).name:k for k,v in found.items() if v['stable_path'] not in used}


if __name__=='__main__':
    import tkinter as tk
    from tkinter import ttk,messagebox
    import clock_step_guard
    import dialog_guard

    class Wizard(tk.Tk):
        def __init__(self):
            super().__init__();clock_step_guard.install(self);dialog_guard.install(self);self.lang='en' if '--english' in sys.argv else 'nb';self.words=TEXT[self.lang]
            self.title(self.words['title']);self.active=False;self.result=queue.Queue();self.usb={};self.radios=[]
            self.protocol('WM_DELETE_WINDOW',self.close)
            frame=ttk.Frame(self,padding=18);frame.pack(fill='both',expand=True)
            ttk.Label(frame,text=self.words['help'],wraplength=650).grid(row=0,column=0,columnspan=2,sticky='w',pady=10)
            self.values={};self.controls=[]
            kinds=tuple(KINDS[k][self.lang] for k in KINDS)
            for row,(name,default,choices) in enumerate([('role','base',('base','field')),('kind',kinds[0],kinds),('usb','',()),('band','',('433','868','915')),('route','',None),('label','',None),('port',str(FIRST_PORT),None),('channel','0',None)],1):
                value=tk.StringVar(self,value=default);self.values[name]=value
                ttk.Label(frame,text=self.words[name]).grid(row=row,column=0,sticky='w',padx=(0,12),pady=4)
                control=ttk.Combobox(frame,textvariable=value,values=choices,state='readonly') if choices is not None else ttk.Entry(frame,textvariable=value)
                control.grid(row=row,column=1,sticky='ew');self.controls.append(control)
                if name=='usb':self.usb_box=control
                if name=='band':self.band_box=control  # REGION258 R4
            self.values['role'].trace_add('write',lambda *a:self.scan())
            self.values['band'].trace_add('write',lambda *a:self.fill())
            self.values['kind'].trace_add('write',lambda *a:self.fill())  # MESHCORE253 F6 b4
            buttons=ttk.Frame(frame);buttons.grid(row=9,column=0,columnspan=2,pady=12)
            for label,action in [('scan',self.scan),('apply',self.apply),('close',self.close)]:
                button=ttk.Button(buttons,text=self.words[label],command=action);button.pack(side='left',padx=4);self.controls.append(button)
            ttk.Label(frame,text=self.words['registered']).grid(row=10,column=0,columnspan=2,sticky='w',pady=(8,2))
            columns=('route','label','port','usb_port')
            self.table=ttk.Treeview(frame,columns=columns,show='headings',height=5,selectmode='browse')
            for column in columns:self.table.heading(column,text=self.words[column])
            self.table.grid(row=11,column=0,columnspan=2,sticky='ew')
            remove=ttk.Button(frame,text=self.words['remove'],command=self.remove);remove.grid(row=12,column=0,sticky='w',pady=6);self.controls.append(remove)
            self.status=tk.StringVar(self);ttk.Label(frame,textvariable=self.status,wraplength=650).grid(row=13,column=0,columnspan=2,sticky='w')
            self.warning=tk.StringVar(self);ttk.Label(frame,textvariable=self.warning,wraplength=650,foreground='#a40000').grid(row=14,column=0,columnspan=2,sticky='w')  # REGION258 R4
            self.scan()
        def close(self):
            if not self.active:self.destroy()
        def fill(self):
            kind={KINDS[k][self.lang]:k for k in KINDS}.get(self.values['kind'].get(),'meshtastic_usb')
            route,port=suggest(self.radios,self.values['band'].get(),kind)
            self.values['route'].set(route);self.values['port'].set(port)
            name='MeshCore' if kind=='meshcore_usb' else 'Meshtastic'
            if not self.values['label'].get().strip() or self.values['label'].get().split(' ')[0] in ('Meshtastic','MeshCore'):
                self.values['label'].set((name+' '+self.values['band'].get()).strip())
            self.warning.set(self.words['amateur'] if band_warning(getattr(self,'region','EU868'),self.values['band'].get()) else '')  # REGION258 R4
        def scan(self):
            self.region,bands=bands_for(self.values['role'].get());self.band_box.configure(values=bands)  # REGION258 R4
            if self.values['band'].get() not in bands:self.values['band'].set('')
            self.radios=registered(self.values['role'].get())
            self.table.delete(*self.table.get_children())
            for r in self.radios:self.table.insert('','end',iid=r['route'],values=(r['route'],r['label'],r['port'],pathlib.PurePosixPath(r['serial_port']).name))
            try:
                self.usb=unregistered(inventory(),self.radios)
                self.usb_box.configure(values=tuple(self.usb));self.values['usb'].set(next(iter(self.usb),''))
                self.status.set('' if self.usb else self.words['empty'])
            except Exception:self.status.set(self.words['failed'].format(reason='USB_OBSERVATION_FAILED'))
            if not self.radios and not self.status.get():self.status.set(self.words['none'])
            self.fill()
        def run(self,argv,ok_state,ok_text,fail_text):
            try:p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            except OSError:self.status.set(fail_text.format(reason='AUTHENTICATION_UNAVAILABLE'));return
            self.active=True;self.status.set(self.words['busy'])
            for control in self.controls:control.configure(state='disabled')
            def collect():
                raw,_=p.communicate();self.result.put((p.returncode,raw))
            threading.Thread(target=collect,daemon=True).start()
            def poll():
                try:code,raw=self.result.get_nowait()
                except queue.Empty:self.after(150,poll);return
                try:record=json.loads(raw)
                except ValueError:record={}
                self.active=False
                for control in self.controls:control.configure(state='normal')
                for control in self.controls[:4]:control.configure(state='readonly')
                ok=code==0 and record.get('state') in ok_state
                self.status.set(ok_text if ok else fail_text.format(reason=record.get('reason',record.get('state','AUTHENTICATION_FAILED_OR_CANCELLED'))))
                if ok and record.get('warning')==AMATEUR_WARNING:self.status.set(ok_text+' '+self.words['amateur'])  # REGION258 R4
                if ok:
                    message=self.status.get();self.scan();self.status.set(message)
            self.after(150,poll)
        def apply(self):
            if self.active:return
            try:
                v={k:x.get().strip() for k,x in self.values.items()};usb=self.usb[v['usb']]
                kind={KINDS[k][self.lang]:k for k in KINDS}[v['kind']]
                validate_device({'kind':kind,'route_key':v['route'],'label':v['label'],'band':v['band'],'usb_id':usb,'api_port':int(v['port']),'channel_index':int(v['channel'])})
            except (ValueError,KeyError):messagebox.showerror(self.words['title'],self.words['failed'].format(reason='INVALID_SELECTION'),parent=self);return
            if not messagebox.askokcancel(self.words['title'],self.words['confirm'].format(role=v['role'].capitalize()),parent=self):return
            argv=['/usr/bin/pkexec','/usr/bin/python3','-I',str(CODE/'admin.py'),'register-radio','--kind',kind,v['role'],usb,v['route'],v['label'],v['band'],v['port'],v['channel']]
            self.run(argv,('COMPLETE_DISABLED','REGISTERED'),self.words['done'],self.words['failed'])
        def remove(self):
            if self.active:return
            chosen=self.table.selection()
            if not chosen:self.status.set(self.words['pick']);return
            route=chosen[0];role=self.values['role'].get()
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',route):return
            if not messagebox.askokcancel(self.words['title'],self.words['remove_confirm'].format(route=route,role=role.capitalize()),parent=self):return
            argv=['/usr/bin/pkexec','/usr/bin/python3','-I',str(CODE/'admin.py'),'unregister-radio',role,route]
            self.run(argv,('UNREGISTERED',),self.words['removed'],self.words['remove_failed'])

    Wizard().mainloop()
