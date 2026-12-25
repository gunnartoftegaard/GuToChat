"""GuToChat 2.5.0 (point 10): the map publication service entry (gutochat-base-map-pub.service), as the registered user.

Reads the root-owned binding (route, node, broker, port, root topic) and the route's own adapter configuration (only
for its local API port), then runs the package's publish-only MQTT runtime: it reads what Base's own node hands its
bridge (the feed socket in Base's data folder) and sends exactly that to the broker, while the switch
(/etc/gutochat/base/map-pub-armed.json) is on and the node still has MQTT and "proxy to client" on. The user name
and password come only from systemd (LoadCredential); nothing secret is printed.
"""
import json
import os
import pathlib
import sys

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat/base")


def arguments(config=CONFIG, code=CODE, uid=None, gid=None):
    """The runtime's arguments, from the protected files only. Raises ValueError(code) when anything is missing."""
    sys.path.insert(0, str(code))
    import map_pub
    from adapter_bootstrap import protected_read
    bound = map_pub.parse_binding((config / map_pub.BINDING_FILE).read_bytes())
    adapter = protected_read(config / ("mesh-" + bound["network"] + ".json"),
                             os.geteuid() if uid is None else uid, os.getegid() if gid is None else gid)
    mesh = adapter.get("meshtastic") if isinstance(adapter, dict) else None
    if not isinstance(mesh, dict) or mesh.get("route_key") != bound["network"] or mesh.get("api_host") != "127.0.0.1" \
            or type(mesh.get("api_port")) is not int or not 1024 <= mesh["api_port"] <= 65535:
        raise ValueError("MAP_PUB_ROUTE_CONFIGURATION_INVALID")
    return ["map_pub_proxy_runtime_v7r3", "--feed-socket", map_pub.FEED_SOCKET,
            "--credential-name", map_pub.CREDENTIAL_NAME, "--arm-name", map_pub.ARM_NAME,
            "--arm-source-path", map_pub.ARM_PATH, "--control-port", str(mesh["api_port"]),
            "--runtime-status-path", map_pub.STATUS_PATH, "--production-network-enable"]


def main(argv=sys.argv):
    if os.geteuid() == 0 or argv[1:]:
        raise SystemExit("ORDINARY_USER_REQUIRED")
    sys.dont_write_bytecode = True
    try:
        args = arguments()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        reason = str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__
        print(json.dumps({"map_pub": {"event": "exit", "reason": reason}}), flush=True)
        return 2
    from adapter_bootstrap import role_namespace
    sys.path.insert(0, str(CODE / "app" / "BASE"))
    role_namespace(CODE / "app" / "BASE")
    import map_pub_proxy_runtime_v7r3 as runtime
    print(json.dumps({"map_pub": {"event": "start", "control_port": int(args[args.index("--control-port") + 1])}}),
          flush=True)
    sys.argv = args
    runtime.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
