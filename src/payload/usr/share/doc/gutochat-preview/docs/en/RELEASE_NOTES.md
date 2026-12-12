# Candidate20 – prepared, not installed

Application 2.5.0~preview20261212.20b; unchanged driver4.

After an independent code review (20b): the compact format is only used when it
is not longer than the old one. A record that could be sent before can therefore
still be sent.

Less airtime when Field synchronises positions with Base. The changes are
backward compatible and off by default. Without the flags below, Field behaves
as in candidate 19, and Base answers an older Field exactly as before.

- `position_sync_compact`: Field asks for latest positions and position history
  in a compact format, and Base answers compactly. The compact format is only
  used when it gives exactly the same data and is not longer than the old frame;
  otherwise the old format is sent.
- `position_sync_latest_from_history` (requires `position_sync_compact`): Field
  fetches history before latest positions. Base then does not send a latest
  position that Field already received as a history point.
- `position_sync_skip_unchanged` (requires `position_sync_compact`): Field skips
  position requests when Base has nothing newer. This flag has not been tested
  in operation.

Set the flags to `true` in the Field settings
(`/etc/gutochat-preview/field/config.json`, owned by root); they take effect the
next time the Field window starts. Base must run candidate 20 before any flag is
turned on at Field. Against an older Base, position sync stops, but no data is
lost. Rollback: remove the flags.

The candidate 19 changes still apply: the package never calls a clock helper,
does not accept status requests from a lagging clock and has no station identity
in the program files. iGate and map publication stay off, and chat works without
a callsign.

APRS/iGate, map publication, 868, Waveshare and SDR still lack installation
acceptance; the APRS entry points use a disabled directory. The station panel of
the reference installation is not included because the package settings are
root-owned.

Synthetic tests pass locally. No installation, upgrade or RF test has been run
with this candidate yet. The package is not signed. Public release is pending.

## Kandidat 19 / Candidate 19

# Candidate19 – prepared, not installed

Application 2.5.0~preview20261129.19c; unchanged driver4.

After an independent code review: the package does not accept status requests
from a lagging clock, never calls a clock helper and does not read callsign or map
binding from another installation. An invalid port value now gives an error code
instead of an exception.

Station identity is no longer part of the program files. Callsign, iGate SSID,
APRS-IS server, position, node, MQTT broker and root topic are no longer in the
code. Station identity cannot be set up in this package, so iGate and map
publication stay off with a clear reason; chat works without a callsign. The program files contain no personal
callsigns, node IDs, host names or positions.

Field: a Base status reply that arrives after the sequence timed out now updates
the stored status and the remote-control buttons. The timeout is 90 s and
configurable. Rows refused only because a backup layer is busy are retried for a
bounded time. Without the backup layer, behaviour is unchanged.

Five unused older map-publication files were removed from each role.

APRS/iGate, map publication, 868, Waveshare and SDR still lack installation
acceptance; the APRS entry points use a disabled directory. The station panel of
the reference installation is not included because the package settings are
root-owned.

Synthetic tests pass locally. No installation, upgrade or RF test has been run
with this candidate yet. The package is not signed. Public release is pending.

## Kandidat 18 / Candidate 18

# Candidate18 – prepared, not installed

Application2.5.0~preview20261024.18docs1; unchanged driver4.
Legacy position-history tables receive nullable ingested_epoch before index
creation, under a serialized initialization transaction. All prior values are
retained; no synthetic historical ingestion time is backfilled. Three isolated
upgrade/retention tests for both roles pass locally and on Pi. Candidate17
remains the installed, GUI-accepted test baseline.

Updated bilingual GitHub documentation is now included in the application
package. Source/build inputs and the local repository draft are version-aligned.
No new installation, physical RF/sync or reboot acceptance claimed.

Legacy APRS-iGate v1/v2 queues have a separate confirmed evaluated_epoch index
migration defect. APRS upgrades are not accepted in this limited installer scope;
no production database was inspected or modified by the synthetic reproduction.
Remaining code review/operational gates and the public release decision remain open.


## Kandidat 17 / Candidate 17

# Release notes – candidate 17

Application `2.5.0~preview20261024.17sync1`; optional driver `2.7.9~gutochat20261024.4`.
Draft for a limited preview. No public release has been created.

- Candidate 15 fixed non-finite/extreme longitude handling.
- Candidate 16 fixed loss of very early recipient acknowledgements in both roles.
- Candidate 17 serializes Field message-sync cursor validation and page storage.
- Driver 4 includes additional notices; library bytes are unchanged from driver 3.
- The earlier Base startup fix and separate Base/Field storage implementations are retained.

Test platform: Raspberry Pi 5, Debian 13 aarch64, Python 3.13.5. Candidate 17 is installed;
839 payload files and configuration/data retention were verified. Both GUIs open,
Base in Norwegian and Field in English, and display database OK after full checks.
18 installer contracts, five storage tests and ten acknowledgement checks pass locally
and in isolation on the Pi. X433/T433 physical ACK/reply was accepted in candidate 16.
No new 17 RF-message, physical Field-sync or reboot acceptance is claimed.

## Known limitations

- Unattended X433 reconnection after reboot remains unresolved; the user deferred reboot retesting.
- Periodic SQLite contention and complete restart/replay/operational restore are not finally accepted.
- Unconfigured optional test modules may display DEGRADED/unknown rather than OFF/not configured.
- Production Field received Base status ON after refresh but still marked it stale; cause unconfirmed.
- Some error details remain English in Norwegian GUI; old map rows may remain after invalid viewport input.
- Other radio combinations,868,Waveshare,SDR/APRS and map publication lack equivalent installer acceptance.

Production machines are separate installations. Test-Pi functionality does not mean
production has been upgraded. All 35 roadmap tracks and preserved development history
remain; the preview does not complete the full development plan.
