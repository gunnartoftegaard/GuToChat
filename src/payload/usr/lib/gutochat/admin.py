"""Package lifecycle. Keeps all user data and configuration on removal."""
import argparse
import hashlib
import json
import os
import pathlib
import socket
import stat
import struct
import subprocess
import sys
import time
import contextlib
sys.dont_write_bytecode=True

@contextlib.contextmanager
def job_lock(path=pathlib.Path('/run/gutochat-admin.lock')):
    import fcntl
    protected(path.parent,True)
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        meta=os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid!=0 or meta.st_mode&0o077 or meta.st_nlink!=1:
            raise RuntimeError('ADMIN_LOCK_INVALID')
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('ADMIN_JOB_RUNNING') from None
        yield
    finally:os.close(fd)

def protected(path, directory=False):
    path=pathlib.Path(path)
    if not path.is_absolute() or '..' in path.parts:raise RuntimeError('PROTECTED_ABSOLUTE_PATH_REQUIRED')
    for component in [*reversed(path.parents),path]:
        meta=component.lstat()
        if stat.S_ISLNK(meta.st_mode) or meta.st_uid!=0 or meta.st_mode&0o022:
            raise RuntimeError('PROTECTED_PATH_REQUIRED')
    if directory and not path.is_dir():raise RuntimeError('DIRECTORY_REQUIRED')
    return path

def role_region(cfgdir):
    """REGION258: the role's region profile name (EU868 when region.json is missing)."""
    import region as R
    try:return R.read(cfgdir,protected)
    except ValueError as error:raise RuntimeError(str(error)) from None

def write_new(path, raw, mode=0o600):
    protected(path.parent,True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())

def directory(path,mode=0o755):
    if path.exists() or path.is_symlink():return protected(path,True)
    protected(path.parent,True);path.mkdir(mode=mode);return protected(path,True)

def systemctl(*args,check=True):
    return subprocess.run(['/usr/bin/systemctl',*args],check=check,capture_output=True,text=True,timeout=30)

def module_state(manifest,layout):
    from module_lifecycle import templates,enabled_units,validate_adapter_configs
    role=manifest['selection']['role'];folder=layout.CONFIG/role
    sys.path.insert(0,str(layout.CODE/'runtime'/role.upper()))
    s=layout.selection(**manifest['selection'])
    modules=json.loads(protected(folder/'module_registration.json').read_bytes())
    cfg=json.loads(protected(folder/'config.json').read_bytes())
    registry=json.loads(protected(folder/'registry.json').read_bytes())
    contents=templates(s,cfg,registry,modules,layout)
    adapters={b['config_file']:json.loads(protected(folder/b['config_file']).read_bytes()) for b in registry['bindings'].values()}
    from links_admin import recipe_links
    validate_adapter_configs(cfg,s,registry,modules,adapters,layout,recipe_links(role,folder,cfg,registry,protected))
    return cfg,registry,contents,enabled_units(cfg,registry,layout)

def verify_unit_files(manifest, layout):
    expected=set(layout.unit_names(manifest['selection']['role']))
    if (layout.CONFIG/manifest['selection']['role']/'module_registration.json').exists():expected=set(module_state(manifest,layout)[2])
    if set(manifest['units'])!=expected:raise RuntimeError('UNIT_REGISTRATION_INVALID')
    for name,digest in manifest['units'].items():
        path=layout.UNIT_DIR/name
        if not path.exists() and not path.is_symlink():continue
        protected(path)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise RuntimeError('UNIT_MODIFIED_REVIEW_REQUIRED')

def installed_selection(role,layout):
    """The registered selection of an installed role (2.5.0 point 11: backup runs as that user)."""
    path=layout.CONFIG/role/'installation.json'
    if not path.exists():raise RuntimeError('REGISTRATION_MISSING')
    manifest=json.loads(protected(path).read_bytes())
    if set(manifest)!={'schema_version','selection','units'} or manifest['schema_version']!=1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s=layout.selection(**manifest['selection'])
    if s['role']!=role:raise RuntimeError('ROLE_REGISTRATION_INVALID')
    return s

def deactivate(role,layout):
    path=layout.CONFIG/role/'installation.json'
    if not path.exists() and not path.is_symlink():return {'role':role,'state':'NOT_CONFIGURED','data_preserved':True}
    manifest=json.loads(protected(path).read_bytes())
    if set(manifest)!={'schema_version','selection','units'} or manifest['schema_version']!=1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s=layout.selection(**manifest['selection'])
    if s['role']!=role:raise RuntimeError('ROLE_REGISTRATION_INVALID')
    verify_unit_files(manifest,layout)  # Validate every file before stopping any service.
    import aprs_is_admin  # 2.5.0 (point 7): the APRS-IS service goes with the role
    import map_pub_admin  # 2.5.0 (point 10): the map service goes with the role
    map_pub_admin.on_deactivate(role,s,layout,protected=protected,systemctl=systemctl)
    aprs_is_admin.on_deactivate(role,s,layout,protected=protected,systemctl=systemctl)
    for name in reversed(list(manifest['units'])):
        path=layout.UNIT_DIR/name
        if path.exists():
            systemctl('stop',name);systemctl('disable',name)
            # Recheck after service operations before deleting the known file.
            verify_unit_files(manifest,layout);path.unlink()
    systemctl('daemon-reload')
    return {'role':role,'state':'DEACTIVATED','data_preserved':True,'configuration_preserved':True}

def wait_for_broker(endpoint,timeout=15):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
                sock.settimeout(1);sock.connect(str(endpoint))
                _,uid,_=struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid!=0:raise RuntimeError('BROKER_PEER_NOT_ROOT')
                return
        except OSError:time.sleep(.1)
    raise RuntimeError('BROKER_READY_TIMEOUT')

def activate(role,layout):
    import grp,pwd
    cfgdir=layout.CONFIG/role
    if not (cfgdir/'installation.json').exists():raise RuntimeError('REGISTRATION_MISSING')
    manifest=json.loads(protected(cfgdir/'installation.json').read_bytes())
    if set(manifest)!={'schema_version','selection','units'} or manifest['schema_version']!=1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s=layout.selection(**manifest['selection'])
    if s['role']!=role:raise RuntimeError('ROLE_REGISTRATION_INVALID')
    account=pwd.getpwnam(s['username'])
    if (account.pw_uid,account.pw_gid,grp.getgrgid(account.pw_gid).gr_name)!=(s['uid'],s['gid'],s['groupname']):
        raise RuntimeError('REGISTERED_ACCOUNT_CHANGED')
    if not layout.os_supported():raise RuntimeError('PREVIEW_REQUIRES_SUPPORTED_OS')
    import dependency_probe
    if not dependency_probe.check()['ready']:raise RuntimeError('DEPENDENCIES_MISSING')
    modular=(cfgdir/'module_registration.json').exists()
    if modular:
        cfg,registry,contents,enabled=module_state(manifest,layout)
        port=cfg.get('api_port')
    else:
        cfg=json.loads(protected(cfgdir/'config.json').read_bytes());port=cfg.get('api_port')
        try:radio=layout.radio_from(cfg);station_values=layout.station_from(cfg);gateways=layout.gateways_from(cfg)
        except ValueError:raise RuntimeError('CORE_ONLY_CONFIGURATION_REQUIRED') from None
        if cfg!=layout.configuration(s,port,radio,station_values,gateways):raise RuntimeError('CORE_ONLY_CONFIGURATION_REQUIRED')
        if (cfgdir/'links.json').exists() or (cfgdir/'links.json').is_symlink():raise RuntimeError('LINKS_NEED_RADIO_MODULES')
        if json.loads(protected(cfgdir/'registry.json').read_bytes())!=layout.registry(s):raise RuntimeError('REGISTRY_CHANGED')
        contents=layout.units(s,radio);enabled={name:True for name in contents}
    data=layout.STATE/'data'/role
    if data.is_symlink() or data.stat().st_uid!=s['uid']:raise RuntimeError('DATA_OWNER_CHANGED')
    if manifest['units']!={name:hashlib.sha256(raw).hexdigest() for name,raw in contents.items()}:
        raise RuntimeError('UNIT_TEMPLATE_CHANGED_REVIEW_REQUIRED')
    verify_unit_files(manifest,layout)
    try:
        for name,raw in contents.items():
            path=layout.UNIT_DIR/name
            if not path.exists():
                if systemctl('show','--property=FragmentPath','--value',name).stdout.strip():raise RuntimeError('UNIT_ALREADY_REGISTERED')
                write_new(path,raw,0o644)
        systemctl('daemon-reload')
        for name in contents:
            systemctl('enable' if enabled[name] else 'disable',name)
            if enabled[name]:systemctl('start',name)
            else:systemctl('stop',name)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=1) as sock:
                    sock.sendall(b'{"command":"status"}\n')
                    with sock.makefile('rb') as stream:reply=json.loads(stream.readline(32769))
                if reply.get('ok') is True:break
            except (OSError,ValueError):pass
            time.sleep(.2)
        else:raise RuntimeError('CORE_HEALTH_CHECK_FAILED')
        wait_for_broker(layout.RUN/role/'control.sock')
        for name in contents:
            state=systemctl('is-active',name,check=False).stdout.strip()
            if state!=('active' if enabled[name] else 'inactive'):raise RuntimeError('SERVICE_NOT_ACTIVE')
    except BaseException:
        deactivate(role,layout)
        raise
    import aprs_is_admin  # 2.5.0 (point 7): never fails the role, the radio comes first
    aprs_state=aprs_is_admin.on_activate(role,s,layout,protected=protected,write_new=write_new,systemctl=systemctl,replace_file=replace_file)
    import map_pub_admin  # 2.5.0 (point 10): never fails the role
    map_state=map_pub_admin.on_activate(role,s,layout,protected=protected,write_new=write_new,systemctl=systemctl)
    return {'role':role,'language':s['language'],'state':'INSTALLED','data_preserved':True,'aprs_is':aprs_state,'private_radio':'ON' if cfg.get('private_radio_enabled') is True else 'OFF','radio_modules':sorted(registry['bindings']) if modular else [],'publication':map_state or 'OFF'}

def radio_preflight(serial_port,root=pathlib.Path('/'),group_exists=None):
    """The Pi must offer the radio: Raspberry Pi, the UART as a character device without a login console on it,
    the dialout and gpio groups, a GPIO device, and the serial/GPIO Python libraries. Never changes the system."""
    import grp,importlib.util
    def at(path):return root/str(path).lstrip('/')
    if group_exists is None:
        def group_exists(name):
            try:grp.getgrnam(name);return True
            except KeyError:return False
    try:compatible=at('/proc/device-tree/compatible').read_bytes().split(b'\0')
    except OSError:compatible=[]
    if not any(token.startswith(b'raspberrypi,') for token in compatible):raise RuntimeError('PRIVATE_RADIO_REQUIRES_RASPBERRY_PI')
    device=at(serial_port)
    try:meta=os.stat(device)
    except OSError:raise RuntimeError('RADIO_SERIAL_PORT_MISSING') from None
    if not stat.S_ISCHR(meta.st_mode):raise RuntimeError('RADIO_SERIAL_PORT_MISSING')
    if not all(group_exists(name) for name in ('dialout','gpio')):raise RuntimeError('RADIO_GROUP_MISSING')
    if not (at('/dev/gpiomem').exists() or at('/dev/gpiochip0').exists()):raise RuntimeError('RADIO_GPIO_MISSING')
    try:cmdline=at('/proc/cmdline').read_text().split()
    except OSError:cmdline=[]
    target=os.path.realpath(device)
    for item in cmdline:
        if item.startswith('console=') and os.path.realpath(at('/dev/'+item[8:].split(',')[0]))==target:
            raise RuntimeError('RADIO_SERIAL_CONSOLE_ACTIVE')
    if any(importlib.util.find_spec(name) is None for name in ('serial','RPi')):raise RuntimeError('RADIO_DEPENDENCIES_MISSING')

def default_serial_port(layout,root=pathlib.Path('/')):
    """/dev/serial0 is the UART on the GPIO header when it is enabled (ttyS0 on Pi 3, ttyAMA0 on Pi 4/5)."""
    target='/dev/'+os.path.basename(os.path.realpath(root/'dev/serial0'))
    if target not in layout.RADIO_SERIAL_PORTS:raise RuntimeError('RADIO_SERIAL_PORT_NOT_FOUND')
    return target

def replace_file(path,raw,mode,gid):
    """Atomically replace a root-owned file in a protected folder (new inode, fsync file and folder)."""
    temporary=path.with_name('.'+path.name+'.'+str(os.getpid())+'.tmp')
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        os.write(fd,raw);os.fchown(fd,0,gid);os.fchmod(fd,mode);os.fsync(fd)
    finally:os.close(fd)
    os.replace(temporary,path)
    folder=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(folder)
    finally:os.close(folder)

def private_radio(role,on,settings,layout,preflight=radio_preflight,now=None):
    """Turn the private radio on (with settings) or off for a registered role. The role's services are stopped,
    config.json and installation.json are replaced (copies kept in the broker backups), and the role is started
    again; if that fails, the previous files are put back and started."""
    cfgdir=layout.CONFIG/role
    if not (cfgdir/'installation.json').exists():raise RuntimeError('REGISTRATION_MISSING')
    old_manifest=protected(cfgdir/'installation.json').read_bytes();old_config=protected(cfgdir/'config.json').read_bytes()
    manifest=json.loads(old_manifest);cfg=json.loads(old_config)
    if set(manifest)!={'schema_version','selection','units'} or manifest['schema_version']!=1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s=layout.selection(**manifest['selection'])
    if s['role']!=role:raise RuntimeError('ROLE_REGISTRATION_INVALID')
    try:current=layout.radio_from(cfg);kept_station=layout.station_from(cfg)
    except ValueError:raise RuntimeError('CORE_CONFIGURATION_REVIEW_REQUIRED') from None
    try:wanted=layout.radio(**settings) if on else None
    except (TypeError,ValueError) as error:raise RuntimeError(str(error) if isinstance(error,ValueError) else 'RADIO_VALUE_INVALID') from None
    import region as R;name=role_region(cfgdir)  # REGION258
    if wanted is not None and not R.private_frequency_allowed(name,wanted['frequency']):raise RuntimeError('RADIO_FREQUENCY_NOT_IN_REGION')
    warning=R.private_frequency_warning(name,wanted['frequency']) if wanted is not None else None
    if wanted==current:return {'role':role,'state':'UNCHANGED','private_radio':'ON' if on else 'OFF'}
    if wanted is not None:preflight(wanted['serial_port'])
    from links_admin import read_links
    if wanted is None and read_links(cfgdir,protected)['forward_routes']:raise RuntimeError('GATEWAY_REQUIRES_PRIVATE_RADIO')
    try:new_cfg=layout.configuration(s,cfg.get('api_port'),wanted,kept_station,layout.gateways_from(cfg))
    except ValueError as error:raise RuntimeError(str(error)) from None
    new_cfg['meshtastic_radios']=json.loads(json.dumps(cfg.get('meshtastic_radios')))
    if 'meshcore_radios' in cfg:new_cfg['meshcore_radios']=json.loads(json.dumps(cfg['meshcore_radios']))  # MESHCORE253 F5
    if (cfgdir/'module_registration.json').exists():
        sys.path.insert(0,str(layout.CODE/'runtime'/role.upper()))
        from module_lifecycle import templates
        modules=json.loads(protected(cfgdir/'module_registration.json').read_bytes())
        registry=json.loads(protected(cfgdir/'registry.json').read_bytes())
        contents=templates(s,new_cfg,registry,modules,layout)
    else:contents=layout.units(s,wanted)
    new_manifest=dict(manifest,units={name:hashlib.sha256(raw).hexdigest() for name,raw in contents.items()})
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime(time.time() if now is None else now))
    backup=layout.STATE/'broker'/role/'backups'/('private-radio-'+stamp)
    os.mkdir(backup,0o700)
    write_new(backup/'config.json',old_config);write_new(backup/'installation.json',old_manifest)
    deactivate(role,layout)
    replace_file(cfgdir/'config.json',layout.encoded(new_cfg),0o640,s['gid'])
    replace_file(cfgdir/'installation.json',layout.encoded(new_manifest),0o600,0)
    try:result=activate(role,layout)
    except BaseException:
        replace_file(cfgdir/'config.json',old_config,0o640,s['gid'])
        replace_file(cfgdir/'installation.json',old_manifest,0o600,0)
        try:activate(role,layout);outcome='PRIVATE_RADIO_CHANGE_FAILED_RESTORED'
        except Exception:outcome='PRIVATE_RADIO_CHANGE_FAILED_RESTORE_NOT_STARTED'
        raise RuntimeError(outcome) from None
    return dict(result,state='PRIVATE_RADIO_ON' if on else 'PRIVATE_RADIO_OFF',backup=str(backup),**({'warning':warning} if warning else {}))

def station(role,values,layout,now=None):
    """Save the station and call sign ("Stasjon og kallesignal") for a registered role. Only config.json changes
    (the unit files stay as registered); the role is stopped, the file replaced (copy kept in the broker backups)
    and the role started again; if that fails, the previous file is put back and started."""
    cfgdir=layout.CONFIG/role
    if not (cfgdir/'installation.json').exists():raise RuntimeError('REGISTRATION_MISSING')
    manifest_raw=protected(cfgdir/'installation.json').read_bytes();old_config=protected(cfgdir/'config.json').read_bytes()
    manifest=json.loads(manifest_raw);cfg=json.loads(old_config)
    if set(manifest)!={'schema_version','selection','units'} or manifest['schema_version']!=1:
        raise RuntimeError('INSTALLATION_REGISTRATION_INVALID')
    s=layout.selection(**manifest['selection'])
    if s['role']!=role:raise RuntimeError('ROLE_REGISTRATION_INVALID')
    try:radio=layout.radio_from(cfg);current=layout.station_from(cfg)
    except ValueError:raise RuntimeError('CORE_CONFIGURATION_REVIEW_REQUIRED') from None
    try:wanted=layout.station(role,values)
    except ValueError as error:raise RuntimeError(str(error)) from None
    if wanted==current:return {'role':role,'state':'UNCHANGED','station':wanted}
    try:new_cfg=layout.configuration(s,cfg.get('api_port'),radio,wanted,layout.gateways_from(cfg))
    except ValueError as error:raise RuntimeError(str(error)) from None
    new_cfg['meshtastic_radios']=json.loads(json.dumps(cfg.get('meshtastic_radios')))
    if 'meshcore_radios' in cfg:new_cfg['meshcore_radios']=json.loads(json.dumps(cfg['meshcore_radios']))  # MESHCORE253 F5
    if (cfgdir/'module_registration.json').exists():
        sys.path.insert(0,str(layout.CODE/'runtime'/role.upper()))
        from module_lifecycle import templates
        modules=json.loads(protected(cfgdir/'module_registration.json').read_bytes())
        registry=json.loads(protected(cfgdir/'registry.json').read_bytes())
        contents=templates(s,new_cfg,registry,modules,layout)
    else:contents=layout.units(s,radio)
    if {name:hashlib.sha256(raw).hexdigest() for name,raw in contents.items()}!=manifest['units']:
        raise RuntimeError('UNIT_TEMPLATE_CHANGED_REVIEW_REQUIRED')
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime(time.time() if now is None else now))
    backup=layout.STATE/'broker'/role/'backups'/('station-'+stamp)
    os.mkdir(backup,0o700)
    write_new(backup/'config.json',old_config)
    deactivate(role,layout)
    replace_file(cfgdir/'config.json',layout.encoded(new_cfg),0o640,s['gid'])
    try:result=activate(role,layout)
    except BaseException:
        replace_file(cfgdir/'config.json',old_config,0o640,s['gid'])
        try:activate(role,layout);outcome='STATION_CHANGE_FAILED_RESTORED'
        except Exception:outcome='STATION_CHANGE_FAILED_RESTORE_NOT_STARTED'
        raise RuntimeError(outcome) from None
    return dict(result,state='STATION_SAVED',station=wanted,backup=str(backup))

def autostart(role,on,layout):
    """Parity point 3: GuToChat opens at login for the role's registered user while the flag file
    /etc/gutochat/<role>/autostart exists (root-owned; read by gui_autostart.py). config.json is not touched."""
    cfgdir=layout.CONFIG/role
    if not (cfgdir/'installation.json').exists():raise RuntimeError('REGISTRATION_MISSING')
    protected(cfgdir/'installation.json');protected(cfgdir,True)
    flag=cfgdir/'autostart'
    present=flag.exists() or flag.is_symlink()
    if present:protected(flag)
    if on and not present:write_new(flag,b'1\n',0o644)
    elif not on and present:flag.unlink()
    return {'role':role,'state':'AUTOSTART_ON' if on else 'AUTOSTART_OFF','changed':present!=on}

def setup(role,language,username,layout,region=None):
    import grp,pwd
    account=pwd.getpwnam(username);group=grp.getgrgid(account.pw_gid)
    s=layout.selection(role,language,account.pw_name,group.gr_name,account.pw_uid,account.pw_gid)
    if not layout.os_supported():raise RuntimeError('PREVIEW_REQUIRES_SUPPORTED_OS')
    protected(layout.CODE,True)
    sys.path.insert(0,str(layout.CODE))
    import dependency_probe
    if not dependency_probe.check()['ready']:raise RuntimeError('DEPENDENCIES_MISSING')
    cfgdir=layout.CONFIG/role;data=layout.STATE/'data'/role;broker=layout.STATE/'broker'/role
    # No overwrite, migration, or merging with any pre-existing configuration/data.
    for path in (cfgdir,data,broker):
        if path.exists() or path.is_symlink():raise RuntimeError('EXISTING_INSTALLATION_REVIEW_REQUIRED')
    for name in layout.unit_names(role):
        path=layout.UNIT_DIR/name
        if path.exists() or path.is_symlink() or systemctl('show','--property=FragmentPath','--value',name).stdout.strip():
            raise RuntimeError('UNIT_ALREADY_EXISTS')
    import adopt
    legacy=adopt.legacy_running(systemctl)  # FIX251: the older meshbridge-v2 owns /run/gutochat; save, do not start
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    for path in (layout.CONFIG,layout.STATE,layout.STATE/'data',layout.STATE/'broker',cfgdir,broker,broker/'jobs',broker/'backups'):
        directory(path)
    # Create both data directories while root-owned; relinquish ownership afterwards.
    directory(data,0o700);directory(data/'maps',0o700)
    os.chown(data/'maps',s['uid'],s['gid']);os.chown(data,s['uid'],s['gid'])
    write_new(cfgdir/'config.json',layout.encoded(layout.configuration(s,port)),0o640)
    os.chown(cfgdir/'config.json',0,s['gid'])
    write_new(cfgdir/'registry.json',layout.encoded(layout.registry(s)))
    if region is not None:
        import region as R;write_new(cfgdir/R.FILE,R.encoded(region),0o644)  # REGION258: missing = EU868
    contents=layout.units(s)
    manifest={'schema_version':1,'selection':s,'units':{name:hashlib.sha256(raw).hexdigest() for name,raw in contents.items()}}
    write_new(cfgdir/'installation.json',layout.encoded(manifest))
    write_new(cfgdir/'autostart',b'1\n',0o644)  # point 3: GUI opens at login, as on the running Base/Field
    if legacy:
        import shlex
        return {'role':role,'language':s['language'],'state':'INSTALLED_NOT_STARTED','reason':'LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST',
                'legacy_running':legacy,'next':f"sudo /usr/bin/python3 -I {layout.CODE}/admin.py legacy {role} off {shlex.quote(account.pw_dir)}"}
    return activate(role,layout)

def default_frequency(role,layout):
    """REGION258: the private-radio frequency (whole MHz) used when --frequency is not given."""
    import region as R
    return R.profile(role_region(layout.CONFIG/role))['default_private_mhz']

def region_cmd(role,name,layout,now=None):
    """REGION258: show the role's region profile, or change it when the private radio and every registered
    radio fit the new one. Only region.json changes (copy kept in the broker backups); nothing is restarted."""
    import region as R
    cfgdir=layout.CONFIG/role
    if not (cfgdir/'installation.json').exists():raise RuntimeError('REGISTRATION_MISSING')
    protected(cfgdir/'installation.json')
    current=role_region(cfgdir)
    try:radio=layout.radio_from(json.loads(protected(cfgdir/'config.json').read_bytes()))
    except ValueError:raise RuntimeError('CORE_CONFIGURATION_REVIEW_REQUIRED') from None
    bands=[]
    if (cfgdir/'module_registration.json').exists():
        modules=json.loads(protected(cfgdir/'module_registration.json').read_bytes())
        bands=sorted({str(d.get('band')) for d in modules.get('devices',[]) if isinstance(d,dict)})
    def show(region,state,**extra):
        p=R.profile(region)
        return dict({'role':role,'region':region,'state':state,'limit_percent':p['limit_percent'],'bands':list(p['bands']),
                     'private_frequency_mhz':None if radio is None else radio['frequency']+0.125,'radio_bands':bands},**extra)
    if name is None or name==current:return show(current,'REGION_SHOWN' if name is None else 'UNCHANGED')
    if radio is not None and not R.private_frequency_allowed(name,radio['frequency']):raise RuntimeError('REGION_PRIVATE_FREQUENCY_MISMATCH')
    if any(not R.band_allowed(name,band) for band in bands):raise RuntimeError('REGION_RADIO_BAND_MISMATCH')
    path=cfgdir/R.FILE
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime(time.time() if now is None else now))
    backup=layout.STATE/'broker'/role/'backups'/('region-'+stamp)
    os.mkdir(backup,0o700)
    if path.exists() or path.is_symlink():write_new(backup/R.FILE,protected(path).read_bytes())
    replace_file(path,R.encoded(name),0o644,0)
    warnings=[w for w in ([R.private_frequency_warning(name,radio['frequency'])] if radio else [])+[R.band_warning(name,b) for b in bands] if w]
    return show(name,'REGION_CHANGED',previous=current,backup=str(backup),**({'warning':warnings[0]} if warnings else {}))

def main():
    if os.geteuid()!=0:raise RuntimeError('ADMINISTRATOR_REQUIRED')
    code=protected(pathlib.Path(__file__).absolute()).parent
    if code!=pathlib.Path('/usr/lib/gutochat'):raise RuntimeError('PACKAGE_ENTRY_REQUIRED')
    for filename in ('adopt.py','layout.py','dependency_probe.py','module_lifecycle.py','adapter_manifest.py','links.py','links_admin.py','map_pub.py','map_pub_admin.py','backup.py','aprs_is.py','aprs_is_admin.py','sdr_usb.py'):protected(code/filename)
    protected(code/'region.py')  # REGION258
    sys.path.insert(0,str(code))
    protected(code/'lora_aprs_usb.py')  # LORA260 L3
    import layout
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    p=sub.add_parser('setup');p.add_argument('role',choices=('base','field'));p.add_argument('language',choices=('nb','en'));p.add_argument('username');p.add_argument('--region',choices=('EU868','US915'))
    p=sub.add_parser('deactivate');p.add_argument('role',choices=('base','field','all'))
    p=sub.add_parser('resume');p.add_argument('role',choices=('base','field'))
    p=sub.add_parser('private-radio');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off'));p.add_argument('--serial-port',choices=layout.RADIO_SERIAL_PORTS);p.add_argument('--frequency',type=int,default=None);p.add_argument('--power',type=int,default=13);p.add_argument('--air-speed',type=int,default=2400)
    p=sub.add_parser('station');p.add_argument('role',choices=('base','field'));p.add_argument('--callsign',required=True)
    for name in ('--igate-ssid','--server','--login'):p.add_argument(name)
    p.add_argument('--port',type=int)
    for name in ('--latitude','--longitude','--radius-km'):p.add_argument(name,type=float)
    p=sub.add_parser('autostart');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off'))
    p=sub.add_parser('clock-set');p.add_argument('--epoch',type=int,required=True)
    p=sub.add_parser('gps-clock');p.add_argument('role',choices=('base',));p.add_argument('--tracker',action='append',default=[]);p.add_argument('--off',action='store_true')
    p=sub.add_parser('unregister-radio');p.add_argument('role',choices=('base','field'));p.add_argument('route')
    p=sub.add_parser('register-radio');p.add_argument('--kind',choices=('meshtastic_usb','meshcore_usb'),default='meshtastic_usb');p.add_argument('role',choices=('base','field'));p.add_argument('usb_id');p.add_argument('route');p.add_argument('label');p.add_argument('band',choices=('433','868','915'));p.add_argument('port',type=int);p.add_argument('channel',type=int)
    p=sub.add_parser('pair');p.add_argument('role',choices=('base','field'));p.add_argument('how',choices=('new','join','import','off'));p.add_argument('source',nargs='?');p.add_argument('control_id',nargs='?');p.add_argument('status_id',nargs='?')
    p=sub.add_parser('gateway');p.add_argument('role',choices=('base','field'));p.add_argument('route');p.add_argument('state',choices=('on','off'));p.add_argument('--label');p.add_argument('--interval',type=int)
    p=sub.add_parser('airtime');p.add_argument('role',choices=('base',))  # QUOTA257: read-only estimate
    p=sub.add_parser('region');p.add_argument('role',choices=('base','field'));p.add_argument('name',nargs='?',choices=('EU868','US915'))  # REGION258
    p=sub.add_parser('parity');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off'));p.add_argument('--route')
    p=sub.add_parser('aprs-is');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off'));p.add_argument('login',nargs='?')
    p=sub.add_parser('sdr');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off'))
    p.add_argument('--interval',type=int,choices=(300,900,1800));p.add_argument('--lora',choices=('on','off'))  # LORA260 b4
    p=sub.add_parser('lora-aprs');p.add_argument('role',choices=('base',));p.add_argument('state',choices=('on','off'));p.add_argument('port',nargs='?')  # LORA260 L3
    p=sub.add_parser('igate');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off','forget'));p.add_argument('--new-passcode',action='store_true')
    p=sub.add_parser('backup');p.add_argument('role',choices=('base','field'));p.add_argument('folder');p.add_argument('--full',action='store_true')
    p=sub.add_parser('legacy');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('status','off','on'));p.add_argument('home')
    p=sub.add_parser('adopt');p.add_argument('role',choices=('base','field'));p.add_argument('home');p.add_argument('--dry-run',action='store_true')
    p=sub.add_parser('map-pub');p.add_argument('role',choices=('base','field'));p.add_argument('state',choices=('on','off','forget'))
    for name in ('route','broker','port','root_topic'):p.add_argument(name,nargs='?')
    p.add_argument('--new-login',action='store_true')
    args=parser.parse_args()
    with job_lock():
        if args.action=='setup':result=setup(args.role,args.language,args.username,layout,args.region)
        elif args.action=='resume':
            import adopt
            if adopt.legacy_running(systemctl):raise RuntimeError('LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST')  # FIX251
            result=activate(args.role,layout)
        elif args.action=='private-radio':
            settings=None
            if args.state=='on':
                settings={'serial_port':args.serial_port or default_serial_port(layout),'frequency':args.frequency if args.frequency is not None else default_frequency(args.role,layout),'power':args.power,'air_speed':args.air_speed}
            result=private_radio(args.role,args.state=='on',settings,layout)
        elif args.action=='station':
            own={'base':('igate_ssid','server','port','latitude','longitude','radius_km'),'field':('login',)}[args.role]
            other=[name for name in ('igate_ssid','server','port','latitude','longitude','radius_km','login')
                   if name not in own and getattr(args,name) is not None]
            if other:raise RuntimeError('STATION_OPTION_NOT_FOR_ROLE')
            values={'callsign':args.callsign}
            values.update({name:getattr(args,name) for name in own if getattr(args,name) is not None})
            result=station(args.role,values,layout)
        elif args.action=='autostart':result=autostart(args.role,args.state=='on',layout)
        elif args.action=='clock-set':
            protected(code/'clock_admin.py')
            from clock_admin import set_clock
            result=set_clock(args.epoch,'manual',layout.STATE/'clock',directory=directory)
        elif args.action=='gps-clock':
            protected(code/'gps_clock_setup.py')
            from gps_clock_setup import configure
            result=configure(args.role,args.tracker,args.off,layout,protected=protected,replace_file=replace_file,write_new=write_new)
        elif args.action=='pair':
            from links_admin import pair
            if args.how!='import' and (args.source or args.control_id or args.status_id):raise RuntimeError('PAIR_ARGUMENT_INVALID')
            result=pair(args.role,args.how,layout,protected=protected,write_new=write_new,directory=directory,source=args.source,control_id=args.control_id,status_id=args.status_id)
        elif args.action=='gateway':
            from links_admin import gateway
            if args.role=='base' and args.label is not None:raise RuntimeError('LABEL_ONLY_ON_FIELD')
            result=gateway(args.role,args.route,args.state=='on',args.label,layout,protected=protected,replace_file=replace_file,write_new=write_new,deactivate=deactivate,activate=activate,interval=args.interval)
        elif args.action=='airtime':
            from links_admin import airtime
            result=airtime(args.role,layout,protected=protected)
        elif args.action=='region':result=region_cmd(args.role,args.name,layout)  # REGION258
        elif args.action=='parity':
            from links_admin import parity
            result=parity(args.role,args.state=='on',args.route,layout,protected=protected,replace_file=replace_file,write_new=write_new,deactivate=deactivate,activate=activate)
        elif args.action=='backup':
            import backup
            handed=backup.root_files(layout.CONFIG/args.role,protected) if args.full else None
            result=backup.run_as_user(installed_selection(args.role,layout),args.role,args.folder,args.full,handed=handed)
        elif args.action=='legacy':
            import adopt
            s=installed_selection(args.role,layout)
            if args.state=='status':result=adopt.legacy_status(args.role,args.home,layout,s=s,systemctl=systemctl)
            else:result=adopt.legacy_switch(args.role,args.state,args.home,layout,s=s,systemctl=systemctl,protected=protected,write_new=write_new)
        elif args.action=='adopt':
            import adopt
            result=adopt.run(args.role,args.home,layout,s=installed_selection(args.role,layout),dry_run=args.dry_run,systemctl=systemctl,protected=protected)
        elif args.action=='map-pub':
            from map_pub_admin import configure_map_pub
            import getpass
            result=configure_map_pub(args.role,args.state,layout,protected=protected,replace_file=replace_file,write_new=write_new,systemctl=systemctl,route_key=args.route,broker=args.broker,port=args.port,topic=args.root_topic,ask_user=lambda:input('MQTT user name: '),ask_password=lambda:getpass.getpass('MQTT password: '),new_login=args.new_login)
        elif args.action=='igate':
            from aprs_is_admin import configure_igate
            import getpass
            result=configure_igate(args.role,args.state,layout,protected=protected,replace_file=replace_file,write_new=write_new,systemctl=systemctl,ask=lambda:getpass.getpass('APRS-IS passcode: '),new_passcode=args.new_passcode)
        elif args.action=='lora-aprs':  # LORA260 L3
            from aprs_is_admin import configure_lora
            result=configure_lora(args.role,args.state=='on',layout,protected=protected,replace_file=replace_file,write_new=write_new,systemctl=systemctl,port=args.port)
        elif args.action=='sdr':
            from aprs_is_admin import configure_sdr
            result=configure_sdr(args.role,args.state=='on',layout,protected=protected,replace_file=replace_file,write_new=write_new,systemctl=systemctl,
                                 interval=args.interval,lora=None if args.lora is None else args.lora=='on')  # LORA260 b4
        elif args.action=='aprs-is':
            from aprs_is_admin import configure
            result=configure(args.role,args.state=='on',args.login,layout,protected=protected,replace_file=replace_file,write_new=write_new,systemctl=systemctl)
        elif args.action=='unregister-radio':
            for name in ('module_commission.py','module_install.py','module_change.py','protected_module_store.py','usb_inventory.py','driver_probe.py'):protected(code/name)
            from module_commission import unregister
            from links_admin import read_links
            if args.role=='base' and args.route in read_links(layout.CONFIG/'base',protected)['forward_routes']:raise RuntimeError('GATEWAY_ROUTE_IN_USE')
            from map_pub_admin import read_binding
            bound=read_binding(layout,protected) if args.role=='base' else None
            if bound is not None and bound['network']==args.route:raise RuntimeError('MAP_PUB_ROUTE_IN_USE')
            result=unregister(args.role,args.route,layout)
        elif args.action=='register-radio':
            for name in ('module_commission.py','module_install.py','module_change.py','protected_module_store.py','usb_inventory.py','driver_probe.py'):protected(code/name)
            from module_commission import register
            import region as R;name=role_region(layout.CONFIG/args.role)  # REGION258
            if not R.band_allowed(name,args.band):raise RuntimeError('BAND_NOT_IN_REGION')
            result=register(args.role,args.usb_id,args.route,args.label,args.band,args.port,args.channel,layout,args.kind)
            warning=R.band_warning(name,args.band)
            if warning and isinstance(result,dict):result=dict(result,warning=warning)
        else:result={'roles':[deactivate(role,layout) for role in (('base','field') if args.role=='all' else (args.role,))]}
    print(json.dumps(result))

if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps({'state':'FAILED','error_type':type(error).__name__,'reason':str(error) if isinstance(error,RuntimeError) or (type(error).__name__=='CommissionError' and 0<len(str(error))<=64 and set(str(error))<=set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')) else 'OPERATION_FAILED'}));raise SystemExit(1)
