"""Ordinary-user GUI entry; the broker endpoint is package-specific."""
import os,pathlib,sys
CODE=pathlib.Path('/usr/lib/gutochat')
if os.geteuid()==0 or len(sys.argv)!=2 or sys.argv[1] not in ('base','field'):
    raise SystemExit('ORDINARY_USER_AND_ROLE_REQUIRED')
role=sys.argv[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(CODE/'app'/role.upper()))
import importlib.util
spec=importlib.util.spec_from_file_location('gutochat_links',str(CODE/'links.py'))
links=importlib.util.module_from_spec(spec);spec.loader.exec_module(links)
links.apply_environment(os.environ,links.environment(role,'gui')[0])  # 2.5.0 (point 14)
if role=='base':  # 2.5.0 (point 7): with APRS-IS on, show the service's data instead of connecting
    try:
        _spec=importlib.util.spec_from_file_location('gutochat_aprs_is',str(CODE/'aprs_is.py'))
        _aprs=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_aprs)
        if _aprs.active('/etc/gutochat/base'):
            import hardware_profile_runtime
            def _with_aprs(path,_load=hardware_profile_runtime.load_runtime_config):
                config=_load(path);config.update(_aprs.GUI_KEYS);return config
            hardware_profile_runtime.load_runtime_config=_with_aprs
    except Exception:
        pass
import installer_client,lorachat
installer_client.ENDPOINT='/run/gutochat/'+role+'/control.sock'
sys.argv=['lorachat','--config','/etc/gutochat/'+role+'/config.json']
raise SystemExit(lorachat.main())
