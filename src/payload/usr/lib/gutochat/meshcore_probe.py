"""MESHCORE253 F3: optional MeshCore dependency probe; imports run only as the ordinary account."""
import os,pathlib,sys
sys.dont_write_bytecode=True
if os.name!='posix' or os.geteuid()==0:raise SystemExit('ORDINARY_ACCOUNT_REQUIRED')
root=pathlib.Path('/usr/lib/gutochat-meshcore-driver/python')
sys.path.insert(0,str(root))
import meshcore,serial,serial_asyncio_fast,cayennelpp,Crypto.Cipher.AES
print('MESHCORE_DRIVER_READY')
