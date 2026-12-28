"""Fixed installed entry. Uses one serial connection and an optional driver."""
import os,pathlib,re,sys
sys.dont_write_bytecode=True
if os.name!='posix' or os.geteuid()==0 or len(sys.argv)!=3:
    raise SystemExit('ORDINARY_USER_ROLE_AND_ROUTE_REQUIRED')
role,route=sys.argv[1:]
if role not in ('base','field') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',route):
    raise SystemExit('ADAPTER_ARGUMENT_INVALID')
code=pathlib.Path('/usr/lib/gutochat')
sys.path.insert(0,str(code))
from adapter_bootstrap import CODE,DRIVER,MESHCORE_DRIVER,protected_read,validate_config,validate_meshcore_config,guarded_interface,role_namespace
from adapter_manifest import require
from usb_inventory import observe_path
from protected_module_store import protected
mc_path=pathlib.Path('/etc/gutochat')/role/('mc-'+route+'.json')
if mc_path.exists():
    # MESHCORE253 F3: a MeshCore radio (receive only); its own driver, never the Meshtastic one.
    for folder in (CODE,CODE/'app'/role.upper(),MESHCORE_DRIVER):protected(folder,True)
    for name in ('meshcore_adapter.py','adapter_bootstrap.py','usb_inventory.py'):protected(CODE/name)
    protected(CODE/'app'/role.upper()/'bridge_store.py')
    protected(CODE/'app'/role.upper()/'position_store.py')  # MESHCORE253 F5: map positions
    for name in ('protocol.py','node_catalog.py'):protected(CODE/'app'/role.upper()/name)  # MCSYNC S1: answers to Field
    protected(CODE/'meshcore_gateway.py')
    cfg=protected_read(mc_path,os.geteuid(),os.getegid())
    def mc_identity_check():
        _,observed=observe_path(cfg['meshcore']['serial_port'])
        return validate_meshcore_config(cfg,role,route,observed)
    mc_identity_check()
    sys.path.insert(0,str(MESHCORE_DRIVER))
    sys.path.insert(0,str(CODE/'app'/role.upper()))
    role_namespace(CODE/'app'/role.upper())
    import meshcore_adapter
    raise SystemExit(meshcore_adapter.main(cfg,mc_identity_check))
for folder in (CODE,CODE/'app'/role.upper(),DRIVER):protected(folder,True)
path=pathlib.Path('/etc/gutochat')/role/('mesh-'+route+'.json')
cfg=protected_read(path,os.geteuid(),os.getegid())
def identity_check():
    _,observed=observe_path(cfg['meshtastic']['serial_port'])
    return validate_config(cfg,role,route,observed)
band=identity_check()
# 2.5.0 (point 14): keys for signed status/control; never from the home folder or the caller's environment.
protected(CODE/'links.py')
import links
lc3_env,lc3_reason=links.environment(role,'adapter')
require(cfg.get('remote_base_status_enabled') is not True or lc3_reason is None,'LC3_CREDENTIALS_REQUIRED')
links.apply_environment(os.environ,lc3_env if cfg.get('remote_base_status_enabled') is True else {})
sys.path.insert(0,str(DRIVER))
sys.path.insert(0,str(CODE/'app'/role.upper()))
role_namespace(CODE/'app'/role.upper())
import meshbridge
meshbridge.ObservedSerialInterface=guarded_interface(meshbridge.ObservedSerialInterface,band,identity_check)
if role=='base':
    # 2.5.0 (2c-1): GPS from the user's own trackers may move Base's clock forward (off without a tracker list).
    protected(CODE/'gps_clock.py')
    import gps_clock
    gps_clock.install(meshbridge,route)
sys.argv=['meshbridge','--config',str(path)]
raise SystemExit(meshbridge.main())
