"""GuToChat 2.5.0 (points 7 and 9): the APRS service entry (gutochat-base-aprsis.service), as the registered user.

Reads only the protected files (/etc/gutochat/base/config.json for the station, aprs-is.json for the APRS-IS login,
sdr.json for the SDR switch) and runs the package's receive-only aprs_headless runtime: APRS-IS when that switch is on
(without network it keeps trying, 1-60 s), and the local socket for the SDR receiver when that switch is on. With only
SDR on it never opens a network connection. Writes only Base's APRS database and its status file.
"""
import importlib.util
import json
import os
import pathlib
import signal
import sys
import threading

CODE = pathlib.Path("/usr/lib/gutochat")
CONFIG = pathlib.Path("/etc/gutochat/base")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(config=CONFIG, code=CODE):
    layout = _load("gutochat_layout", code / "layout.py")
    aprs_is = _load("gutochat_aprs_is", code / "aprs_is.py")
    core = json.loads((config / "config.json").read_text(encoding="utf-8"))
    rec = aprs_is.parse((config / aprs_is.FILE).read_bytes()) if (config / aprs_is.FILE).exists() else None
    sdr = aprs_is.sdr_parse((config / aprs_is.SDR_FILE).read_bytes()) if (config / aprs_is.SDR_FILE).exists() else None
    lora = aprs_is.lora_parse((config / aprs_is.LORA_FILE).read_bytes()) if (config / aprs_is.LORA_FILE).exists() else None
    return aprs_is.runtime_config(core, layout.station_from(core), rec, sdr, lora is not None)  # LORA260 L3


def main(argv=sys.argv):
    if os.geteuid() == 0 or argv[1:] != ["base"]:
        raise SystemExit("ORDINARY_USER_AND_BASE_REQUIRED")
    sys.dont_write_bytecode = True
    try:
        config = build()
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"aprs_is": {"event": "exit", "reason": str(error) if isinstance(error, ValueError)
                                      else type(error).__name__}}), flush=True)
        return 2
    sys.path.insert(0, str(CODE / "app" / "BASE"))
    import aprs_headless
    runtime, status_path = aprs_headless.build_headless_runtime_from_config(config)
    a2_server = aprs_headless.build_headless_a2_server_from_config(config, runtime)
    lora_server = aprs_headless.build_headless_a2_server_from_config(config, runtime, "map_aprs_lora_a2",
                                                                     aprs_headless.A2_LORA_NETWORK)  # LORA260 L3
    service = aprs_headless.HeadlessAprsService(runtime, status_path, a2_server=a2_server, lora_a2_server=lora_server)
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    event = {"event": "start", "aprs_is": config["map_aprs_is_receive_enabled"], "sdr": a2_server is not None,
             "lora_aprs": lora_server is not None}
    if config["map_aprs_is_receive_enabled"]:
        event.update(host=config["map_aprs_live_host"], port=config["map_aprs_live_port"],
                     radius_km=config["map_aprs_live_radius_km"])
    print(json.dumps({"aprs_is": event}), flush=True)
    return service.run(stop)


if __name__ == "__main__":
    sys.exit(main())
