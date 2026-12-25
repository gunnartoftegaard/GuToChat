"""Fixed package namespace; no paths or service names from user input."""
import json
import pathlib
import re
import platform

CODE = pathlib.Path('/usr/lib/gutochat')
CONFIG = pathlib.Path('/etc/gutochat')
STATE = pathlib.Path('/var/lib/gutochat')
RUN = pathlib.Path('/run/gutochat')
UNIT_DIR = pathlib.Path('/etc/systemd/system')
SUPPORTED_OS = ('ubuntu', '24.04')

def selection(role, language, username, groupname, uid, gid):
    if role not in ('base','field') or language not in ('nb','en'):
        raise ValueError('INVALID_ROLE_OR_LANGUAGE')
    for name in (username,groupname):
        if not isinstance(name,str) or not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}',name):
            raise ValueError('INVALID_ACCOUNT_NAME')
    if type(uid) is not int or type(gid) is not int or uid < 1000 or gid < 1:
        raise ValueError('ORDINARY_ACCOUNT_REQUIRED')
    return dict(role=role,language=language,username=username,groupname=groupname,uid=uid,gid=gid)

def unit_names(role):
    if role not in ('base','field'):raise ValueError('INVALID_ROLE')
    return tuple('gutochat-'+role+'-'+kind+'.service' for kind in ('core','broker'))

# Private radio (Waveshare SX126x LoRa HAT on the GPIO header): UART plus M0/M1 on BCM 22/27 (sx126x.py).
RADIO_KEYS=('serial_port','frequency','power','air_speed','peers')
RADIO_SERIAL_PORTS=('/dev/ttyS0','/dev/ttyAMA0')   # Pi 3 mini UART; Pi 4/5 PL011 on GPIO 14/15
RADIO_POWERS=(10,13,17,22)
RADIO_AIR_SPEEDS=(1200,2400,4800,9600,19200,38400,62500)

def radio(serial_port,frequency=868,power=13,air_speed=2400):
    """Validated private-radio settings: only values the sx126x driver accepts."""
    if serial_port not in RADIO_SERIAL_PORTS:raise ValueError('RADIO_SERIAL_PORT_INVALID')
    if any(type(v) is not int for v in (frequency,power,air_speed)):raise ValueError('RADIO_VALUE_INVALID')
    if not (850<=frequency<=930 or 410<=frequency<=493):raise ValueError('RADIO_FREQUENCY_INVALID')
    if power not in RADIO_POWERS:raise ValueError('RADIO_POWER_INVALID')
    if air_speed not in RADIO_AIR_SPEEDS:raise ValueError('RADIO_AIR_SPEED_INVALID')
    return {'serial_port':serial_port,'frequency':frequency,'power':power,'air_speed':air_speed}

def radio_from(core):
    """The radio settings a stored core configuration uses; None when the private radio is off."""
    if not isinstance(core,dict):raise ValueError('CONFIGURATION_INVALID')
    if core.get('private_radio_enabled') is False:
        if any(key in core for key in RADIO_KEYS):raise ValueError('RADIO_SETTINGS_WITHOUT_RADIO')
        return None
    if core.get('private_radio_enabled') is not True:raise ValueError('RADIO_FLAG_INVALID')
    return radio(core.get('serial_port'),core.get('frequency'),core.get('power'),core.get('air_speed'))

# Station and call sign ("Stasjon og kallesignal"): the same keys and rules as the running Base and Field
# (station_identity.py, station_setup.py, field_station_setup.py), so the APRS code in this package reads them unchanged.
STATION_PLACEHOLDERS=('N0CALL','NOCALL','MYCALL','CALLSIGN')
STATION_CALLSIGN_RE=r'(?=.{3,7}$)[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,3}[A-Z]'
STATION_SSID_RE=r'[A-Z0-9]{1,2}'
STATION_LOGIN_RE=r'[A-Z0-9]{3,6}(?:-[A-Z0-9]{1,2})?'
STATION_HOST_RE=r'(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*'
STATION_VALUES={'base':('callsign','igate_ssid','server','port','latitude','longitude','radius_km'),
                'field':('callsign','login')}
STATION_POSITION_KEYS=('map_aprs_live_latitude','map_aprs_live_longitude','map_aprs_live_radius_km')
STATION_KEYS={'base':('station','station_callsign')+STATION_POSITION_KEYS,'field':('station_callsign','field_aprs_is_login')}

def station_callsign(value):
    if type(value) is not str:raise ValueError('CALLSIGN_INVALID')
    text=value.strip().upper()
    if not text:raise ValueError('CALLSIGN_NOT_CONFIGURED')
    if text in STATION_PLACEHOLDERS:raise ValueError('CALLSIGN_PLACEHOLDER')
    if not re.fullmatch(STATION_CALLSIGN_RE,text):raise ValueError('CALLSIGN_INVALID')
    return text

def _station_number(value,low,high,code):
    if type(value) not in (int,float) or value!=value or not low<=value<=high:raise ValueError(code)
    return float(value)

def station(role,values):
    """Validated, normalised station values for a role (the form's fields); ValueError with the reason code."""
    if role not in STATION_VALUES:raise ValueError('INVALID_ROLE')
    if not isinstance(values,dict) or not set(values)<=set(STATION_VALUES[role]) or 'callsign' not in values:
        raise ValueError('STATION_VALUE_INVALID')
    call=station_callsign(values['callsign'])
    if role=='field':
        login=values.get('login','')
        if type(login) is not str:raise ValueError('LOGIN_INVALID')
        login=login.strip().upper()
        if login:
            base,dash,ssid=login.partition('-')
            if base!=call:raise ValueError('LOGIN_NOT_THIS_CALLSIGN')
            if dash and not re.fullmatch(STATION_SSID_RE,ssid):raise ValueError('LOGIN_SSID_INVALID')
        return {'callsign':call,'login':login or call}
    ssid=values.get('igate_ssid','10');server=values.get('server','euro.aprs2.net');port=values.get('port',14580)
    if type(ssid) is not str:raise ValueError('IGATE_SSID_INVALID')
    ssid=ssid.strip().upper()
    if ssid and (not re.fullmatch(STATION_SSID_RE,ssid) or (ssid.isdigit() and int(ssid)>15)):raise ValueError('IGATE_SSID_INVALID')
    if not re.fullmatch(STATION_LOGIN_RE,call+('-'+ssid if ssid else '')):raise ValueError('IGATE_CALL_INVALID')
    if type(server) is not str or not re.fullmatch(STATION_HOST_RE,server.strip()):raise ValueError('APRS_IS_SERVER_INVALID')
    if type(port) is not int or not 1<=port<=65535:raise ValueError('APRS_IS_PORT_INVALID')
    result={'callsign':call,'igate_ssid':ssid,'server':server.strip(),'port':port,'latitude':None,'longitude':None,'radius_km':None}
    position=[values.get(key) for key in ('latitude','longitude','radius_km')]
    if position[0] is None and position[1] is None:
        if position[2] is not None:raise ValueError('POSITION_INCOMPLETE')
        return result
    if position[0] is None or position[1] is None:raise ValueError('POSITION_INCOMPLETE')
    radius=200.0 if position[2] is None else position[2]
    result.update(latitude=round(_station_number(position[0],-90,90,'LATITUDE_INVALID'),6),
                  longitude=round(_station_number(position[1],-180,180,'LONGITUDE_INVALID'),6),
                  radius_km=round(_station_number(radius,1,1000,'RADIUS_INVALID'),1))
    return result

def station_config(role,values):
    """The configuration keys for normalised station values (station() output)."""
    if role=='field':return {'station_callsign':values['callsign'],'field_aprs_is_login':values['login']}
    keys={'station':{'callsign':values['callsign'],'aprs_is':{'server':values['server'],'port':values['port'],
                                                             'igate_ssid':values['igate_ssid']}},
          'station_callsign':values['callsign']}
    if values['latitude'] is not None:
        keys.update(zip(STATION_POSITION_KEYS,(values['latitude'],values['longitude'],values['radius_km'])))
    return keys

def station_from(core):
    """The station values a stored core configuration uses; None when no station is set. Only the exact keys
    station_config() writes are accepted (no keys of the other role, no partial or hand-edited blocks)."""
    if not isinstance(core,dict) or core.get('role') not in STATION_KEYS:raise ValueError('CONFIGURATION_INVALID')
    role=core['role'];present=[key for keys in STATION_KEYS.values() for key in keys if key in core]
    if not present:return None
    if not set(present)<=set(STATION_KEYS[role]):raise ValueError('STATION_KEYS_OF_OTHER_ROLE')
    if role=='field':values={'callsign':core.get('station_callsign'),'login':core.get('field_aprs_is_login')}
    else:
        block=core.get('station');aprs=block.get('aprs_is') if isinstance(block,dict) else None
        if not isinstance(aprs,dict) or set(block)!={'callsign','aprs_is'} or set(aprs)!={'server','port','igate_ssid'}:
            raise ValueError('STATION_BLOCK_INVALID')
        values={'callsign':block['callsign'],'igate_ssid':aprs['igate_ssid'],'server':aprs['server'],'port':aprs['port']}
        values.update({name:core[key] for name,key in zip(('latitude','longitude','radius_km'),STATION_POSITION_KEYS) if key in core})
    try:normal=station(role,values)
    except ValueError:raise ValueError('STATION_SETTINGS_INVALID') from None
    if station_config(role,normal)!={key:core[key] for key in present}:raise ValueError('STATION_SETTINGS_INVALID')
    return normal

def configuration(s, port, radio_settings=None, station_settings=None, gateways=None):
    s=selection(**s)
    if type(port) is not int or not 1024<=port<=65535:raise ValueError('INVALID_PORT')
    folder=STATE/'data'/s['role']
    core={'role':s['role'],'address':1 if s['role']=='base' else 2,
            'node_name':'GuToChat '+s['role'].capitalize(),'station_name':'GuToChat',
            'ui_language':s['language'],'private_radio_enabled':False,
            'meshtastic_radios':[],'meshtastic_gateways':[],
            'api_host':'127.0.0.1','api_port':port,
            'database':str(folder/'core.sqlite'),'contacts_file':str(folder/'contacts.json'),
            'ui_state_file':str(folder/'ui.json'),'offline_map_directory':str(folder/'maps'),
            'map_aprs_database':str(folder/'aprs.sqlite'),'map_aprs_live_enabled':False,
            'map_aprs_headless_enabled':False,'ui_refresh_interval_seconds':60}
    if radio_settings is not None:
        base=s['role']=='base'
        core.update(private_radio_enabled=True,**radio(**radio_settings),
                    peers=[{'address':2 if base else 1,'name':'GuToChat Field' if base else 'GuToChat Base'}])
    if station_settings is not None:
        core.update(station_config(s['role'],station(s['role'],station_settings)))
    if gateways:
        # 2.5.0 (point 13): Field reaches Base's Meshtastic radios over the private radio.
        if radio_settings is None:raise ValueError('GATEWAY_REQUIRES_PRIVATE_RADIO')
        from links import valid_gateways
        core['meshtastic_gateways']=valid_gateways(s['role'],gateways)
    return core

def gateways_from(core):
    """The gateway list a stored core configuration uses (ValueError if it is not as admin.py writes it)."""
    from links import valid_gateways
    if not isinstance(core,dict):raise ValueError('CONFIGURATION_INVALID')
    return valid_gateways(core.get('role'),core.get('meshtastic_gateways',[]))

def registry(s):
    s=selection(**s);role=s['role']
    return {'schema_version':1,'allowed_uid':s['uid'],'allowed_gid':s['gid'],
            'config_root':str(CONFIG/role),'backup_root':str(STATE/'broker'/role/'backups'),
            'core_file':'config.json','core_unit':unit_names(role)[0],
            'bindings':{},'bound_files':[],'aprs':None}

def units(s, radio_settings=None):
    s=selection(**s);role=s['role'];config=CONFIG/role/'config.json'
    closed='PrivateDevices=yes\nDevicePolicy=closed\n'
    tail='RestrictAddressFamilies=AF_UNIX AF_INET\nIPAddressDeny=any\nIPAddressAllow=127.0.0.1/32\nRestart=on-failure\nRestartSec=3\n'
    common='NoNewPrivileges=yes\n'+closed+tail
    devices=closed
    if radio_settings is not None:
        # Only the core opens the radio: its UART and the GPIO lines (gpiomem on Pi 3, gpiochip via lgpio on Pi 5).
        r=radio(**radio_settings)
        devices=('PrivateDevices=no\nDevicePolicy=closed\nDeviceAllow='+r['serial_port']+' rw\n'
                 'DeviceAllow=/dev/gpiomem rw\nDeviceAllow=char-gpiochip rw\nSupplementaryGroups=dialout gpio\n')
    core=f'[Unit]\nDescription=GuToChat core ({role})\n[Service]\nType=simple\nUser={s["username"]}\nGroup={s["groupname"]}\nExecStart=/usr/bin/python3 -I {CODE}/core_entry.py {role}\nWorkingDirectory={STATE}/data/{role}\nEnvironment=PYTHONDONTWRITEBYTECODE=1\n'+'NoNewPrivileges=yes\n'+devices+tail+'[Install]\nWantedBy=multi-user.target\n'
    broker=f'[Unit]\nDescription=GuToChat protected installer ({role})\n[Service]\nType=simple\nUser=root\nGroup=root\nRuntimeDirectory=gutochat/{role}\nRuntimeDirectoryMode=0755\nExecStart=/usr/bin/python3 -I {CODE}/broker_entry.py {role}\nProtectHome=yes\nProtectSystem=strict\nReadWritePaths={CONFIG}/{role} {STATE}/broker/{role} {RUN}/{role}\n'+common+'[Install]\nWantedBy=multi-user.target\n'
    return dict(zip(unit_names(role),(core.encode(),broker.encode())))

def os_supported(path=pathlib.Path('/etc/os-release'), machine=None, compatible_path=pathlib.Path('/proc/device-tree/compatible')):
    values={}
    for line in path.read_text().splitlines():
        if '=' in line:
            key,value=line.split('=',1);values[key]=value.strip('"')
    identity=(values.get('ID'),values.get('VERSION_ID'))
    if identity==SUPPORTED_OS:return True
    if identity!=('debian','13') or (machine or platform.machine())!='aarch64':return False
    try:compatible=compatible_path.read_bytes().split(b'\0')
    except OSError:return False
    return any(token.startswith(b'raspberrypi,') for token in compatible)

def encoded(value):return (json.dumps(value,indent=2)+'\n').encode()
