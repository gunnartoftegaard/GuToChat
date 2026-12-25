"""Ordinary-user core entry; no imports from a working directory."""
import os,pathlib,sys
CODE=pathlib.Path('/usr/lib/gutochat')
if os.geteuid()==0 or len(sys.argv)!=2 or sys.argv[1] not in ('base','field'):
    raise SystemExit('ORDINARY_USER_AND_ROLE_REQUIRED')
role=sys.argv[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(CODE/'app'/role.upper()))
try:  # 2.5.0 (point 6): Field with parity on gets the clock probe (clock_probe.py)
    import importlib.util
    spec=importlib.util.spec_from_file_location('gutochat_clock_probe',str(CODE/'clock_probe.py'))
    probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)
    probe.start_from_core(role)
except Exception:
    pass
sys.argv=['lorad','--config','/etc/gutochat/'+role+'/config.json']
import lorad
raise SystemExit(lorad.main())
