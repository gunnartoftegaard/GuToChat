# GuToChat 2.5.3

Application: 2.5.3. Unchanged driver4 (`gutochat-meshtastic-driver` 2.7.9~gutochat20261024.4).
New, optional driver package for MeshCore (`gutochat-meshcore-driver` 2.3.25~gutochat20261226.1).

Upgrade from 2.5.2 with
`sudo apt-get --no-remove install ./gutochat_2.5.3_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).

- **MeshCore as a new radio type.** A MeshCore radio with the «Companion USB»
  firmware can be registered next to the Meshtastic radios, on Base and on
  Field. Choose the radio type «MeshCore (USB, Companion)» in «Install radio
  module», or use `admin.py register-radio --kind meshcore_usb`. The driver
  package must be installed first. See [the installation guide](INSTALLATION.md#optional-meshcore-radio).
- **Messages.** In the window MeshCore is a network of its own. You can send to
  the channel or directly to a contact. A direct message gets «Bekreftet av
  mottakernode» (confirmed by the receiving node) when the recipient
  acknowledges it. Received messages are stored like Meshtastic messages, with
  the radio's name as the network.
- **Contacts and map.** The contacts the radio knows are shown as recipients. A
  contact that has a position in its advert is shown on the map. MeshCore
  positions stay local: they are not published and not sent to Field.
- **Setup and devices** has a new Type column (Meshtastic or MeshCore).
- **Licence: GPLv3.** From 2.5.3, GuToChat's own code and documentation are
  licensed under the GNU General Public License version 3 or later
  (GPL-3.0-or-later). The releases up to and including 2.5.2 were released
  under MIT, and copies of them keep the MIT terms. See [LICENSING.md](../../LICENSING.md).
- **Version 2.5.3** in the window («Program version 2.5.3»), in the help text, in
  the setup wizard and in the version given to APRS-IS. The window title is
  still «GuToChat 2.5».

Everything else is as in 2.5.2 (see below).

## Known limitations

- MeshCore: only the «Companion USB» firmware over a USB cable. GuToChat
  changes no settings on the radio; frequency, preset, name and channels are
  set with MeshCore's own tools. MeshCore messages are not forwarded between
  Base and Field, and MeshCore is not used as a clock source. The driver
  package is for arm64 and Python 3.13 only.
- RTL-SDR Blog V4 and V4 Lite hear nothing with Debian's driver; see «APRS
  receive» in [the installation guide](INSTALLATION.md). RTL-SDR Blog V3 has
  been tested.
- Legacy APRS-iGate queues have a separate unfixed migration defect and are not
  accepted for upgrades.
- A Meshtastic radio can occasionally stop answering when it connects («Timed
  out waiting for connection completion» in the journal). Unplug it and plug it
  in again.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit systems and other operating systems
  have not been tested.
- The move from the older installation is done in Terminal. Keys, radios, GPS
  clock, parity, iGate, APRS-IS and map publication are not taken over by
  `adopt` and are set up with `admin.py`, as described in the move.
- The offline map shows one map tile at a time, and no maps come with the
  package.
- The package is not signed. Check the files with `SHA256SUMS` from the same
  release.

## Test basis

- **Synthetic tests:** the whole test set and `tools/check.py` against the built
  package; two builds give byte-identical packages. The MeshCore adapter has
  been tried against a simulated radio with the real library, and
  registration, selection, activation, window and map have been tried with
  their own tests and mutations.
- **Real radio:** a Heltec V3 868 MHz with «Companion USB» against a Heltec
  HTIT-Tracker 868 MHz with «Companion BLE»: receiving and sending on channel 0
  («Public») and a direct message with acknowledgement. The map with a real
  position and MeshCore on 433 MHz have not been tried.
- Other test basis is as for 2.5.2 (see below).

## Earlier releases

### GuToChat 2.5.2

Application: 2.5.2. Unchanged driver4 (`gutochat-meshtastic-driver` 2.7.9~gutochat20261024.4).

Corrective release after 2.5.1. Upgrade from 2.5.1 with
`sudo apt-get --no-remove install ./gutochat_2.5.2_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).

- **Locked database in the Meshtastic bridge.** When another service held the
  database locked for a while (for example right after start), the bridge's
  queue loop wrote «database is locked» with a traceback in the journal. The
  loop tried again a second later, so nothing was lost. Now it is one warning
  without traceback: «Databasen er låst av en annen tjeneste (n. gang på rad)».
  If the lock lasts six turns in a row, the error is logged with a traceback as
  before.
- **«Oppsett og enheter» (Setup and devices) scrolls.** On a low screen or in a
  small window the tab can now be scrolled with the scroll bar or the mouse
  wheel, so the buttons at the bottom can always be reached. Lists and text
  fields in the tab scroll as before.
- **Version 2.5.2** in the window («Program version 2.5.2»), in the help text, in
  the setup wizard and in the version given to APRS-IS. The window title is
  still «GuToChat 2.5».

Everything else is as in 2.5.1 (see below).

#### Known limitations (2.5.2)

- RTL-SDR Blog V4 and V4 Lite hear nothing with Debian's driver; see «APRS
  receive» in [the installation guide](INSTALLATION.md). RTL-SDR Blog V3 has
  been tested.
- Legacy APRS-iGate queues have a separate unfixed migration defect and are not
  accepted for upgrades.
- A Meshtastic radio can occasionally stop answering when it connects («Timed
  out waiting for connection completion» in the journal). Unplug it and plug it
  in again.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit systems and other operating systems
  have not been tested.
- The move from the older installation is done in Terminal. Keys, radios, GPS
  clock, parity, iGate, APRS-IS and map publication are not taken over by
  `adopt` and are set up with `admin.py`, as described in the move.
- The offline map shows one map tile at a time, and no maps come with the
  package.
- The package is not signed. Check the files with `SHA256SUMS` from the same
  release.

#### Test basis (2.5.2)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The lock in the queue
  loop is tested with a fake bridge (short and long locks, other errors). The
  scrolling is tested in a low window on a hidden display, for Base and Field.
- **Lock times:** on a copy of a Base database the bridge's own start steps
  held the write lock for under 1 ms each.
- Other test basis as for 2.5.1 (see below).

### GuToChat 2.5.1

Application: 2.5.1. Unchanged driver4 (`gutochat-meshtastic-driver` 2.7.9~gutochat20261024.4).

Corrective release after 2.5.0. Upgrade from 2.5.0 with
`sudo apt-get --no-remove install ./gutochat_2.5.1_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).

- **Moving from the older installation.** The new commands
  `admin.py legacy <role> status|off|on <home>` and
  `admin.py adopt <role> <home> [--dry-run]` take over messages, nodes,
  positions, contacts, APRS data and offline maps from an older GuToChat that
  runs from the home folder (`~/lorachat-v2`). The older installation is
  stopped, but not changed or deleted. See
  [the move](OPERATION_AND_UPGRADES.md#moving-from-the-older-installation).
- **`legacy off`** moves both the older login start and the older menu entry
  aside. `legacy on` puts back everything that every `off` since the last `on`
  changed.
- **`setup` and `resume` while the older installation runs.** The setup is
  saved but not started (`INSTALLED_NOT_STARTED`,
  `LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST`), and `resume` refuses with the same
  code. Before, the start failed with `BROKER_READY_TIMEOUT`.
- **The node list at start.** While a Meshtastic radio connected, the journal
  could show «Kunne ikke lese nodelisten» (`dictionary changed size during
  iteration`). The error was caught but left tracebacks. The node list is now
  read as a copy.
- **Version 2.5.1** in the window (“Program version 2.5.1”), in the help text,
  in the setup wizard and in the version reported to APRS-IS. The window title
  is still “GuToChat 2.5”.

Everything else is as in 2.5.0 (see below).

#### Known limitations (2.5.1)

- RTL-SDR Blog V4 and V4 Lite hear nothing with Debian's driver; see «APRS
  receive» in [the installation guide](INSTALLATION.md). RTL-SDR Blog V3 has
  been tested.
- Legacy APRS-iGate queues have a separate unfixed migration defect and are not
  accepted for upgrades.
- A Meshtastic radio can occasionally stop answering when it connects («Timed
  out waiting for connection completion» in the journal). Unplug it and plug it
  in again.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit systems and other operating systems
  have not been tested.
- The move from the older installation is done in Terminal. Keys, radios, GPS
  clock, parity, iGate, APRS-IS and map publication are not taken over by
  `adopt` and are set up with `admin.py`, as described in the move.
- The offline map shows one map tile at a time, and no maps come with the
  package.
- The package is not signed. Check the files with `SHA256SUMS` from the same
  release.

#### Test basis (2.5.1)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The menu entry,
  `legacy on` with several receipts and `setup`/`resume` while the older
  installation runs are covered by synthetic tests.
- **Move with real data** on two Raspberry Pi 3 Model B+ (Base and Field), first
  on test cards with a copy of the data and then on machines in use: all
  messages, nodes, positions and APRS points came along, the integrity check was
  ok, and messages went both ways with ACK afterwards and after a restart. The
  iGate sent no packets heard before the move.
- **Upgrade from 2.5.0:** the maintainer scripts and service templates are the
  same as in 2.5.0. The package manager's simulation shows an upgrade from
  2.5.0, not a new installation. Upgrades with data between 2.5.0 builds were
  tested on Pi 5 and Pi 3.
- **Upgrade from 2.5.0 with data on test cards:** on two Raspberry Pi 3 Model B+
  (Base and Field) with 2.5.0 and data, 2.5.1 was installed with
  `sudo apt-get --no-remove install ./gutochat_2.5.1_all.deb`, and the roles were
  resumed with `resume`. All services started without restarts, and messages
  went both ways with ACK.
- **Node list:** synthetic test with a node list that grows while it is read.
  On the test cards the error did not appear after a start with the fix.
- Other test basis as for 2.5.0 (see below).

### GuToChat 2.5.0

Application: 2.5.0. Unchanged driver4 (`gutochat-meshtastic-driver` 2.7.9~gutochat20261024.4).

First regular release after the preview series. Changes since preview20:

- **New name.** The package is named `gutochat` (previously
  `gutochat-preview`). The program lives in `/usr/lib/gutochat`, settings in
  `/etc/gutochat` and data in `/var/lib/gutochat`. The services are named
  `gutochat-base-core`, `gutochat-base-broker`, `gutochat-field-core` and
  `gutochat-field-broker`, and the menu entries are “GuToChat Base”,
  “GuToChat Field”, “GuToChat Setup” and “GuToChat Radio Modules”.
- **Automatic move on upgrade.** An installation made by `gutochat-preview` is
  moved to the new names, with a receipt and a copy of the original setup files
  in `/var/lib/gutochat/migration/`, and can be moved back. The upgrade must be
  run without `--no-remove`; see
  [Operation and upgrades](OPERATION_AND_UPGRADES.md).
- **Version 2.5.0 everywhere**, including the window title (“GuToChat 2.5”),
  the help text and the version reported to APRS-IS.
- **One window per role.** A second Base or Field window of the same role is
  refused with the message “GuToChat is already open in another session.
  Please use that window.” Base and Field can still be open at the same time
  on one machine.

New in 2.5.0, so that the package can do everything Base and Field could in the
preview series:

- **Private radio link** between Base and Field with the Waveshare LoRa HAT
  (SX1262 868 MHz), with ACK.
- **Station and call sign**, and a **clock** that can be set from radio or GPS
  (Base).
- **Start at login** for Base and Field.
- **APRS receive on Base** from APRS-IS and from RTL-SDR, and **APRS to Field**
  over LoRa.
- **Receive iGate** (RTL-SDR → APRS-IS) and **map publication** of Base's own
  Meshtastic node to an MQTT map. Both are switched on and off in Terminal on
  Base. The buttons in System status open Terminal with the command. On Field
  the buttons show the command, which can be copied.
- **Backup** with `admin.py backup`, optionally with `--full`.
- **Automatic database check** about 10 minutes after start and then once a
  day. Before the first check, System status shows “NOT CHECKED”.
- **Offline map (MBTiles):** position markers are now placed by the map's own
  coordinates. The map no longer blinks when new points arrive, and the status
  line no longer sticks on “Refreshing …”. See “Offline map” in the
  [installation guide](INSTALLATION.md).

The preview20 and preview19 changes still apply: the position flags are off by
default, the package never calls a clock helper, does not accept status
requests from a lagging clock and has no station identity in the program files.
iGate and map publication stay off, and chat works without a callsign.

#### Known limitations (2.5.0)

- RTL-SDR Blog V4 and V4 Lite hear nothing with Debian's driver; see «APRS
  receive» in [the installation guide](INSTALLATION.md). RTL-SDR Blog V3 has
  been tested.
- Legacy APRS-iGate queues have a separate unfixed migration defect and are not
  accepted for upgrades.
- A Meshtastic radio can occasionally stop answering when it connects («Timed
  out waiting for connection completion» in the journal). Unplug it and plug it
  in again.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit systems and other operating systems
  have not been tested.
- Moving from an older GuToChat that runs from the home folder is not part of
  2.5.0.
- The offline map shows one map tile at a time, and no maps come with the
  package.
- The package is not signed. Check the files with `SHA256SUMS` from the same
  release.

#### Test basis (2.5.0)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages.
- **Clean installation:** Raspberry Pi 5 and Raspberry Pi 3 Model B+ (Debian 13,
  64-bit), with a user who is not the developer.
- **Upgrade:** from preview20 with real data (Pi 5), and from earlier 2.5.0
  builds with data kept (Pi 5 and Pi 3).
- **Removal:** `remove` keeps settings and data; new setup after the folders were
  moved aside (Pi 5).
- **Radio, Base and Field on two Pi 3 B+:** Waveshare SX1262 868 MHz both ways
  with ACK; three Meshtastic radios on Base that reconnect after a restart;
  Meshtastic via Base from Field with Base's status shown on Field; RTL-SDR
  Blog V3 → iGate → APRS-IS; map publication to MQTT; power cut; clock step while
  the window is open; backup; offline map with an MBTiles map of Lillehammer on
  Base and Field.
- **Operation:** about 10 hours on four machines without restarts, errors or
  growing memory.

### Preview20 (candidate 20b)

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
(`/etc/gutochat/field/config.json`, owned by root); they take effect the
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

### Kandidat 19 / Candidate 19

## Candidate19 – prepared, not installed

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

### Kandidat 18 / Candidate 18

## Candidate18 – prepared, not installed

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


### Kandidat 17 / Candidate 17

## Release notes – candidate 17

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

### Known limitations

- Unattended X433 reconnection after reboot remains unresolved; the user deferred reboot retesting.
- Periodic SQLite contention and complete restart/replay/operational restore are not finally accepted.
- Unconfigured optional test modules may display DEGRADED/unknown rather than OFF/not configured.
- Production Field received Base status ON after refresh but still marked it stale; cause unconfirmed.
- Some error details remain English in Norwegian GUI; old map rows may remain after invalid viewport input.
- Other radio combinations,868,Waveshare,SDR/APRS and map publication lack equivalent installer acceptance.

Production machines are separate installations. Test-Pi functionality does not mean
production has been upgraded. All 35 roadmap tracks and preserved development history
remain; the preview does not complete the full development plan.
