"""Only public GUI selection fields; never expose USB IDs, paths or secrets."""
from adapter_manifest import require


def catalog(bindings,configs):
    result=[]
    for route,binding in sorted(bindings.items()):
        # MESHCORE253 F5: a MeshCore radio is offered marked 'adapter': 'meshcore'; merge_registered puts it in its own list.
        if binding.get('capability','').startswith('meshcore_local_'):
            require(binding['config_file']=='mc-'+route+'.json','CATALOG_BINDING_INVALID')
            mc=configs[binding['config_file']]['meshcore']
            require(mc['route_key']==route and mc['serial_port']==binding['serial_port'],'CATALOG_IDENTITY_INVALID')
            result.append({'route_key':route,'label':mc['network_name'],'enabled':False,'api_host':'127.0.0.1','api_port':mc['api_port'],'channel_index':mc['channel_index'],'adapter':'meshcore'})
            continue
        require(binding['config_file']=='mesh-'+route+'.json','CATALOG_BINDING_INVALID')
        mesh=configs[binding['config_file']]['meshtastic']
        require(mesh['route_key']==route and mesh['serial_port']==binding['serial_port'],'CATALOG_IDENTITY_INVALID')
        item={'route_key':route,'label':mesh['network_name'],'enabled':False,'api_host':'127.0.0.1','api_port':mesh['api_port'],'channel_index':mesh['channel_index']}
        result.append(item)
    from device_setup import validate_selection
    # The caller checks the actual core port as well before emitting a proposal.
    plain=[{k:v for k,v in item.items() if k!='adapter'} for item in result]
    validate_selection({'private_radio_enabled':False,'meshtastic_radios':[i for i,r in zip(plain,result) if 'adapter' not in r],
                        'meshcore_radios':[i for i,r in zip(plain,result) if r.get('adapter')=='meshcore']},0)
    return result


def merge_registered(current,registered):
    """Keep actual current choices; add registered-but-unselected devices disabled."""
    import copy
    selection=copy.deepcopy(current)
    selection.setdefault('meshcore_radios',[])
    known={item['route_key'] for item in selection['meshtastic_radios']+selection['meshcore_radios']}
    for item in registered:
        if item['route_key'] not in known:
            new={k:copy.deepcopy(v) for k,v in item.items() if k!='adapter'};new['enabled']=False
            target='meshcore_radios' if item.get('adapter')=='meshcore' else 'meshtastic_radios'
            selection[target].append(new);known.add(item['route_key'])
    return selection
