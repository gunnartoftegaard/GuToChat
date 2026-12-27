"""Fixed root-owned module commission operation. No arbitrary file arguments."""
import hashlib,json,os,pathlib,subprocess
from adapter_manifest import make_recipe,require,ADAPTER_KINDS
from protected_module_store import ProtectedStore,BrokerServices,protected
from usb_inventory import inventory
from module_install import commission
import module_change

DRIVERS={'meshtastic_usb':('/usr/lib/gutochat-meshtastic-driver','driver_probe.py','MESHTASTIC_DRIVER_READY'),
         'meshcore_usb':('/usr/lib/gutochat-meshcore-driver','meshcore_probe.py','MESHCORE_DRIVER_READY')}

def driver_ready(username,kind='meshtastic_usb'):
    folder,probe,answer=DRIVERS[kind]
    root=pathlib.Path(folder)
    if not root.exists():return False  # MESHCORE253 F6: a driver package that is not installed is not ready (a MeshCore-only machine has no Meshtastic driver)
    protected(root,True);lock=root/'FILES.json';protected(lock)
    files=json.loads(lock.read_bytes())
    require(isinstance(files,dict) and len(files)>0,'DRIVER_MANIFEST_REQUIRED')
    for name,want in files.items():
        relative=pathlib.PurePosixPath(name)
        require(not relative.is_absolute() and '..' not in relative.parts and relative.parts[0]=='python','DRIVER_PATH_INVALID')
        file=root.joinpath(*relative.parts);protected(file)
        require(hashlib.sha256(file.read_bytes()).hexdigest()==want,'DRIVER_FILE_CHANGED')
    p=subprocess.run(['/usr/sbin/runuser','-u',username,'--','/usr/bin/python3','-I','/usr/lib/gutochat/'+probe],capture_output=True,text=True,timeout=15)
    return p.returncode==0 and p.stdout.strip()==answer

def drivers_ready(username):
    """MESHCORE253: readiness per radio type, so one driver never authorizes another type's radios."""
    return {kind:driver_ready(username,kind) for kind in ADAPTER_KINDS}

def ensure_gui_closed(uid):
    for folder in pathlib.Path('/proc').iterdir():
        if not folder.name.isdigit():continue
        try:
            if folder.stat().st_uid!=uid:continue
            argv=(folder/'cmdline').read_bytes().split(b'\0')
        except (FileNotFoundError,ProcessLookupError):continue
        require(b'/usr/lib/gutochat/gui_entry.py' not in argv,'GUI_PROCESS_STILL_RUNNING')

def register(role,usb_id,route,label,band,port,channel,layout,kind='meshtastic_usb'):
    require(os.geteuid()==0,'ROOT_INSTALLER_REQUIRED')
    store=ProtectedStore(role)
    if store.read('config','module_registration.json') is not None:
        # 2.5.0: one more radio next to those already registered.
        device={'kind':kind,'usb_id':usb_id,'route_key':route,'label':label,'band':band,'api_port':port,'channel_index':channel}
        return change(role,layout,store,lambda s,deps:module_change.plan_add(store,layout,device,inventory,deps()))
    core=json.loads(store.read('config','config.json')['raw'])
    manifest=json.loads(store.read('config','installation.json')['raw'])
    registry=json.loads(store.read('config','registry.json')['raw'])
    s=layout.selection(**manifest['selection'])
    import pwd,grp
    account=pwd.getpwnam(s['username'])
    require((account.pw_uid,account.pw_gid,grp.getgrgid(account.pw_gid).gr_name)==(s['uid'],s['gid'],s['groupname']),'REGISTERED_ACCOUNT_CHANGED')
    ensure_gui_closed(s['uid'])
    expected=layout.units(s,layout.radio_from(core))
    require(manifest['units']=={n:hashlib.sha256(raw).hexdigest() for n,raw in expected.items()},'CORE_UNIT_TEMPLATE_CHANGED')
    device={'kind':kind,'usb_id':usb_id,'route_key':route,'label':label,'band':band,'api_port':port,'channel_index':channel}
    deps=lambda:drivers_ready(s['username'])
    recipe=make_recipe(core,manifest,registry,[device],inventory(),deps())
    services=BrokerServices(role,list(recipe['units']))
    return commission(recipe,store,services,inventory,deps)


def change(role,layout,store,make):
    """Add or remove one radio in an existing registration (module_change), with the same account and GUI checks."""
    manifest=json.loads(store.read('config','installation.json')['raw'])
    s=layout.selection(**manifest['selection'])
    import pwd,grp
    account=pwd.getpwnam(s['username'])
    require((account.pw_uid,account.pw_gid,grp.getgrgid(account.pw_gid).gr_name)==(s['uid'],s['gid'],s['groupname']),'REGISTERED_ACCOUNT_CHANGED')
    ensure_gui_closed(s['uid'])
    deps=lambda:drivers_ready(s['username'])
    plan=make(s,deps)
    services=BrokerServices(role,plan['units'])
    return module_change.apply(plan,lambda:make(s,deps),store,services)


def unregister(role,route,layout):
    require(os.geteuid()==0,'ROOT_INSTALLER_REQUIRED')
    store=ProtectedStore(role)
    return change(role,layout,store,lambda s,deps:module_change.plan_remove(store,layout,route,deps()))
