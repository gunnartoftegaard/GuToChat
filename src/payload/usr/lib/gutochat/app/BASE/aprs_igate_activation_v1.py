#!/usr/bin/python3 -I
"""GuToChat 2.5.0 (point 8): the receive-iGate's no-backfill activation boundary, set when the iGate is switched on.

`admin.py igate base on` runs this as the registered user (the owner of the iGate outbox, never root, so the database
and its WAL/SHM files keep their owner):

  prepare                                   wait until the outbox poller has read every receipt, then record a boundary:
                                            everything heard before it stays in the outbox for history but is never sent
  finalize --boundary-id ID --status S      S = activated (before the switch file is written) or rolled_back
  guard                                     the uplink's own check before any connection (read-only)

Every command prints one JSON object (never the passcode: this program does not read it) and exits 0, or prints
{"error": CODE} and exits 1. The uplink refuses to connect without an activated boundary for the running decoder.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aprs_igate_outbox_v1 import IgateOutbox, PublicActivationBoundaryError, ReceiptReader  # noqa: E402
from aprs_igate_policy_v1_rev2 import runtime_provenance_fingerprint, runtime_provenance_matches_expected  # noqa: E402
from aprs_igate_provenance_v1 import measure_runtime_provenance  # noqa: E402

DATA = "/var/lib/gutochat/data/base"
APRS_DB = DATA + "/aprs.sqlite"
OUTBOX_DB = DATA + "/igate-outbox.sqlite3"
WAIT_SECONDS = 90          # the poller scans every few seconds; on a Pi 3 its first start takes ~10 s
RETRY = ("OUTBOX_NOT_CAUGHT_UP_AT_ACTIVATION_BOUNDARY", "OUTBOX_ACTIVATION_SCHEMA_NOT_READY",
         "OUTBOX_ACTIVATION_ENGINE_NOT_READY")


def utcnow():
    return datetime.now(timezone.utc)


def fingerprint(provenance_provider=measure_runtime_provenance):
    provenance = provenance_provider()
    if not runtime_provenance_matches_expected(provenance):
        raise RuntimeError("RUNTIME_PROVENANCE_MISMATCH")
    return runtime_provenance_fingerprint(provenance)


def prepare(*, aprs_db=APRS_DB, outbox_db=OUTBOX_DB, provenance_provider=measure_runtime_provenance, now=utcnow,
            sleep=time.sleep, wait=WAIT_SECONDS, monotonic=time.monotonic):
    """Record a boundary at the newest receipt once the outbox has caught up with it. Retries while the poller is
    starting or behind (a receipt may arrive at any moment); gives up after `wait` seconds."""
    fp = fingerprint(provenance_provider)
    if not os.path.isfile(aprs_db):
        raise RuntimeError("APRS_DB_NOT_PRESENT")
    reader = ReceiptReader(aprs_db)
    stamp = now()
    boundary_id = "act-" + stamp.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(4)
    deadline = monotonic() + wait
    last = "IGATE_OUTBOX_NOT_READY"
    while True:
        if os.path.isfile(outbox_db):
            try:
                top = reader.max_sequence()
                return IgateOutbox(outbox_db).prepare_activation_boundary(
                    boundary_id=boundary_id, source_max_sequence=top, expected_cursor_sequence=top,
                    runtime_provenance_sha256=fp, now=now())
            except PublicActivationBoundaryError as error:
                if str(error) not in RETRY:
                    raise
                last = str(error)
            except sqlite3.OperationalError:             # the poller is creating the outbox, or holds a write lock
                last = "IGATE_OUTBOX_BUSY"
        if monotonic() >= deadline:
            raise RuntimeError(last)
        sleep(1.0)


def finalize(boundary_id, status, *, outbox_db=OUTBOX_DB, now=utcnow):
    IgateOutbox(outbox_db).finalize_activation_boundary(str(boundary_id), status=status, now=now())
    return {"boundary_id": str(boundary_id), "status": status}


def guard(*, outbox_db=OUTBOX_DB, provenance_provider=measure_runtime_provenance):
    return IgateOutbox(outbox_db).public_activation_guard(
        expected_runtime_provenance_sha256=fingerprint(provenance_provider))


def main(argv):
    try:
        if argv[1:] == ["prepare"]:
            result = prepare()
        elif len(argv) == 6 and argv[1] == "finalize" and argv[2] == "--boundary-id" and argv[4] == "--status" \
                and argv[5] in ("activated", "rolled_back") and argv[3].startswith("act-") and len(argv[3]) <= 128:
            result = finalize(argv[3], argv[5])
        elif argv[1:] == ["guard"]:
            result = guard()
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except Exception as error:                            # one short code, never a value from a file
        code = str(error) if str(error).replace("_", "").isalnum() and str(error).isupper() else type(error).__name__
        print(json.dumps({"error": code[:80]}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
