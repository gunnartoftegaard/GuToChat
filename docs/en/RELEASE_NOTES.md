# Candidate 19 – upgrade, clean install and messaging trial passed

Application `2.5.0~preview20261129.19c`; unchanged optional driver
`2.7.9~gutochat20261024.4`. This release is marked as an experimental prerelease.

## Changes

- Station identity is no longer part of the program files. Callsign, iGate SSID,
  APRS-IS server, position, node, MQTT broker and root topic are no longer in the
  code. Station identity cannot be set up in this package, so iGate and map
  publication stay off with a clear reason; chat works without a callsign.
- The program files contain no personal callsigns, node IDs, host names or
  positions. Examples in help texts use neutral values.
- Field: a Base status reply that arrives after the sequence timed out now
  updates the stored status and the remote-control buttons. The timeout is 90 s
  and configurable. Rows refused only because a backup layer is busy are retried
  for a bounded time; without the backup layer, behaviour is unchanged.
- After an independent code review, the package does not accept status requests
  from a lagging clock, never calls a clock helper and does not read callsign or
  map binding from another installation. An invalid port value gives an error code
  instead of an exception.
- Five unused older map-publication files were removed from each role.
- Candidate 18 fixes for position history, Field sync and early recipient
  acknowledgements are retained. The driver is unchanged.

## Acceptance on 29 November 2026

Raspberry Pi 5, Debian 13 arm64, Python 3.13.5, the same test Pi as candidate 18.
The trials ran in three steps: 19, then 19b with the fixes from the code review,
and finally 19c, which only changes documentation. The program files in 19c are
byte-identical to 19b.

- Upgrades from 18docs1 to 19, 19 to 19b and 19b to 19c: verified checkpoint
  before each upgrade. All 289 installed payload files match the package.
  Settings, both databases and marker files are retained, and no table has fewer
  rows. All five services are active. The user confirms both GUI windows open
  and show database OK with 19 and with 19b.
- 433-MHz messaging trial with 19 and with 19b: the test Base received the
  recipient ACK after 4–5 s and a reply from T433. No message was sent twice.
- Clean install of Base and Field for a separate test account (with 19): the core
  services run as that account, ownership and permissions are correct, and
  settings, unit files and data contain no trace of the original user or host
  name.
- Removal with `apt-get remove` (with 19) keeps settings and data. Reinstalling and
  "Resume" bring them back into use. The original setup was then restored and
  checked again.
- Isolated checks (`tools/check.py`, seven suites) pass for 19c. Dedicated tests
  of the 19b fixes (port values, status requests with an old time stamp, clock
  helper and identity paths) pass, and their mutations are caught. The release
  scanner finds no personal values in the source or the package.

Not tested: clean install and removal with 19b/19c, GUI as another user, physical
Field sync, machine reboot and native library recompilation.

## Known limitations

- Unattended X433 reconnection after a machine reboot remains unresolved. After
  a service start the adapter connects on the first or second attempt.
- Full installation recovery of packages, ownership, services and radio settings
  is not accepted.
- Legacy APRS-iGate v1/v2 queue migration has an unfixed `evaluated_epoch` index
  defect. APRS/iGate and map publication cannot be set up through the package in
  this release, and optional unconfigured APRS modules can show degraded/unknown.
- The fix for stale remote Base status is included but not tested in the package.
- Some error details remain English in Norwegian; old map rows can remain after
  invalid viewport input.
- `apt-get purge` also keeps settings and data. Data is removed only manually
  from `/etc/gutochat-preview` and `/var/lib/gutochat-preview`.
- Other radio combinations, 868, Waveshare, RTL-SDR/APRS and map publication do
  not have equivalent installer acceptance. The driver requires arm64 and
  Python 3.13.
- The packages are not signed. Their contents can be rebuilt from the source
  kit; one gzip header byte depends on the Python version, so a rebuilt `.deb`
  can have a different sha256.

The reference installation runs its own setup and was not upgraded with this
package. All plan tracks are retained; the preview does not complete the
development plan.

## Downloads

Publish both DEBs, the matching source/build ZIP and SHA256SUMS listed in RELEASE_ASSETS.json together.

## Kandidat 18 / Candidate 18

# Candidate 18 – upgrade and messaging trial passed

Application `2.5.0~preview20261024.18docs1`; unchanged optional driver
`2.7.9~gutochat20261024.4`. This release is marked as an experimental prerelease.

## Changes

- Earlier fixes for Base startup, non-finite longitude input and early recipient
  acknowledgements are retained.
- Candidate 17 serializes Field sync-cursor validation and page storage.
- Candidate 18 adds the missing nullable `ingested_epoch` before creating a legacy
  position-history index. Initialization is serialized; prior values are retained
  without inventing historical ingestion timestamps.
- Bilingual package guides are included. Driver4 contains additional notices;
  driver libraries are unchanged.

## Acceptance on 24 October 2026

Raspberry Pi 5, Debian13 arm64, Python3.13.5:848 installed payload files verified;
package-manager audit clean. Configurations and both databases retained. Both
core services and the optional X433 adapter are healthy. The user confirms both
GUI windows open and the test Base receives recipient ACK and reply from T433.
NB/EN language settings are retained. This was an upgrade trial, not a fresh
candidate18 install, physical Field sync or new machine reboot trial.

Isolated Windows/Pi checks:18 installer contracts,10 ACK cases,5 storage tests,
3 legacy-position upgrade tests,8 GUI/core tests,10 mesh/process-interruption
tests and5 contention/full synthetic SQLite-restore tests. These are bounded
checks, not exhaustive security or workload coverage. No native recompilation
or general live-installation restoration is claimed.

## Known limitations

- Unattended X433 reconnection after reboot remains unresolved; extra reboot
  retesting was deferred.
- Full installation recovery of packages, ownership, services and radio settings
  is not accepted. Synthetic database restore passed; this is a narrower check.
- Legacy APRS-iGate v1/v2 queue migration has an unfixed `evaluated_epoch` index
  defect. APRS upgrades are outside this preview's supported installer scope.
- Optional unconfigured APRS modules can show degraded/unknown status.
- Remote Base status can display ON with stale details in production Field.
- Some error details remain English in Norwegian; old map rows can remain after
  invalid viewport input.
- Other radio combinations,868,Waveshare,RTL-SDR/APRS and map publication do not
  have equivalent installer acceptance here. The optional driver requires arm64
  and Python3.13. Other Pi models and32-bit systems are not accepted by this trial.

Production installations were not upgraded. All35 development-plan tracks remain;
the preview does not complete the development plan. Larger remaining control/code
review areas are not represented as exhaustively audited.
