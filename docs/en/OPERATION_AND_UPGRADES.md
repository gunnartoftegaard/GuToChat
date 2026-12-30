# Operation, upgrades and removal

Applies to GuToChat 2.6.0. Private test-machine helper scripts are not general installation tools.

## Before upgrading

Close affected GUI windows. Make a backup with `admin.py backup <role> <folder> --full` (see "Backup"). Never copy an active SQLite file by hand.

Install only verified packages for the intended release. Check that package installation completed successfully before resuming. Do not use the old 13release1/driver2 packages; they had a known unpacking failure.

## Upgrading from the preview package (`gutochat-preview`)

From 2.5.0 the package is named `gutochat`. The new package replaces `gutochat-preview`, so the package manager must be allowed to remove the old package. Run the command without `--no-remove`, from the directory containing the packages:

```bash
sudo apt-get install ./gutochat_2.6.0_all.deb
```

Add `./gutochat-driver-r4.deb` only when the setup uses the driver and the machine is compatible. Read the summary before accepting: it should remove `gutochat-preview` and nothing else. Cancel and investigate if it proposes other removals.

During the upgrade:

1. The old package stops and unregisters its services. Settings and data stay in place.
2. The new package moves `/etc/gutochat-preview` to `/etc/gutochat` and `/var/lib/gutochat-preview` to `/var/lib/gutochat`, and rewrites paths and service names in the setup files. Owner and permissions are kept.
3. The original setup files and a receipt with checksums before and after are kept in `/var/lib/gutochat/migration/`. They may contain private information; keep them until you have checked the upgrade.

The move stops without changing anything if something is unexpected, for example if `/etc/gutochat` already exists, only one of the old directories exists, or the directories contain links or special files. If it fails after it has started, everything is put back. See [troubleshooting](TROUBLESHOOTING.md). Do not move the directories by hand.

Then resume each installed role (see below). The services are now named `gutochat-base-core`, `gutochat-base-broker`, `gutochat-field-core` and `gutochat-field-broker`.

Tested on a Raspberry Pi 5 with real data (Base with one Meshtastic radio, and Field): the move reported `MIGRATED`, «Resume setup» worked for both roles, and both databases were intact afterwards. Afterwards `gutochat-preview` remains in the package list as removed with its configuration files kept (`rc`). This is harmless. Whether `apt-get purge gutochat-preview` is safe afterwards has not been tested; leave it.

### Going back to the preview package

Only if you must downgrade. First stop the 2.6.0 setups, then move back:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate all
sudo /usr/bin/python3 -I /usr/lib/gutochat/migrate_preview.py rollback
```

The rollback restores the original setup files and moves the directories back to the old names. Then remove `gutochat`, install the preview package you had and resume the setups with it.

The move back was tested on a copy of real settings and data on a Raspberry Pi 5: settings and data were byte-identical to what they were before. It has not been tested on an installation in use. The receipt and the copies end up in `migration.failed-<number>/` inside the old data folder; the name does not mean that anything failed. The folder holds private copies; delete it yourself once you have checked that everything works.

## Moving from the older installation

Applies to a Base or Field that runs the older GuToChat installation from the home folder (LoRa Chat 2.x in `~/lorachat-v2`, with services such as `lorad-v2` and `meshbridge-v2`). The move copies messages, nodes, positions, contacts, window state, APRS data and offline maps into the package. The older installation is stopped, but it is not changed or deleted, and it can be started again.

In the commands below, `<role>` is `base` or `field`, `<user>` is the user who runs the older installation, and `/home/<user>` is that user's home folder. Use the same user in `setup`.

**Before you start**

- Make a full copy (image) of the memory card. It is the safest way back.
- If you have both Base and Field: move Field first, leave both stopped until both are moved, and start them again at the end. Then the old and the new installation do not synchronise with each other over the radio.
- Close the GuToChat windows. There are no messages between Base and Field while the move is in progress.
- The machine needs a network connection while the packages are installed (apt may fetch dependencies). The radios do not.
- Large databases take time on a Raspberry Pi 3. A Base with an APRS database of about 400 MB took about 20 minutes for the trial run and 10 minutes for the copy.

**1. Install the package.** See the [installation](INSTALLATION.md). On a Base with Meshtastic radios, install the driver too. Cancel if the package manager wants to remove anything.

**2. Create the setup.**

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py setup <role> en <user>
```

While the older installation runs, the setup is saved but not started. The answer is then `INSTALLED_NOT_STARTED` with `LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST`. That is correct: the older `meshbridge-v2` owns `/run/gutochat`, and the new services cannot start until it is stopped. Do not run `setup` again. If the older installation does not run, the setup starts as usual (`INSTALLED`); then run `deactivate <role>` before step 4.

**3. Stop the older installation.**

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py legacy <role> status /home/<user>
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py legacy <role> off /home/<user>
```

`status` changes nothing. `off` stops and disables the older services, and moves the older login start (`~/.config/autostart/lorachat-v2.desktop`) and the older menu entry (`~/.local/share/applications/lorachat-v2.desktop`) aside as `….PRE_ADOPT250_<time>`. Nothing is deleted. The receipt is kept in `/var/lib/gutochat/broker/<role>/backups/legacy-<time>/`. The menu may need a new login before the older menu entry disappears.

**4. Take over the data.** Do a trial run first. It changes nothing:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py adopt <role> /home/<user> --dry-run
```

Continue only if the answer is `ADOPT_CHECKED`, then run:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py adopt <role> /home/<user>
```

The answer is `ADOPTED`. The copy is made by the user, not by root. Each database is checked before and after the copy. Files the role already had are moved to `pre-adopt-<time>/` in the data folder. `adopt` refuses if the older installation still runs (`LEGACY_RUNNING_STOP_FIRST`), if the GuToChat window is open (`GUI_RUNNING_CLOSE_FIRST`) or if the role is started (`ROLE_ACTIVE_DEACTIVATE_FIRST`; run `deactivate <role>` first). The answer also lists the next commands (`next`).

**5. Keys and station.** Use the commands from `next`. The keys are read from the files. They are not shown and not written in the command:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py pair <role> import /home/<user>/.config/lorachat-v2/credentials fbpa1-k1 fbpa1s-k1
```

Then `station <role> …` with the call sign and the other values as `next` shows them. The values come from the older setup and are checked by the package's rules. See [station and call sign](INSTALLATION.md#station-and-call-sign).

**6. Radios.** Set up the radios again with `private-radio`, `register-radio` (Meshtastic on Base), `gateway` and `parity`, as in the [installation](INSTALLATION.md). The radio setup is not taken over automatically.

**7. Start and choose the radios.**

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume <role>
```

`register-radio` only registers the radio. It must also be chosen: open GuToChat, go to the “Setup and devices” tab, choose the radios, and press “Save proposal…”, “Check installation” and “Apply and close GuToChat…”. Open the window again. Check that old messages, nodes and map points are shown, and send a test message each way with a delivery receipt.

**8. APRS, iGate, map and clock (Base).** Turn on `aprs-is`, `sdr`, `igate`, `map-pub` and `gps-clock` as in the [installation](INSTALLATION.md#aprs-receive-base-and-aprs-to-field). These transmit under your call sign. The iGate passcode and the MQTT login are not taken over and must be typed in again. The iGate does not send packets heard before the move.

**9. Restart.** A new setup opens the window at login. Restart the machine once, and check that the services and the window come up by themselves, and that test messages get a receipt.

**Not taken over by `adopt`:** keys (imported in step 5), radios, GPS clock, parity, iGate, APRS-IS and map publication (steps 6–8). The older files in `/etc/gutochat` and `/var/lib/gutochat` have other names than the package's and are left untouched.

**Way back.** Stop the new role and start the older installation again:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate <role>
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py legacy <role> on /home/<user>
```

`legacy on` puts back everything that every `legacy off` since the last `on` changed: the services, the login start and the menu entry. Messages that arrived in the new installation in the meantime exist only there.

**Afterwards.** The older installation stays stopped. Remove it only when you are sure you do not need it, and make a backup first.

## Later upgrades

From 2.5.0 to a newer `gutochat` version, from the directory containing the packages:

```bash
sudo apt-get --no-remove install ./gutochat_<version>_all.deb
```

For example from 2.5.8 to 2.6.0: `./gutochat_2.6.0_all.deb`. The upgrade stops the setups. Resume them afterwards.

## Resume

Open the setup wizard on the local desktop, select the correct role and choose “Resume setup”. Resume each installed role separately. Alternatively, for an existing role:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume base
```

Replace the final word with `field` when needed. Check status, retained messages and any radio acknowledgement/reply before normal operation. An active service alone does not establish a working radio connection.

## Backup

Make a backup in Terminal. The folder must exist and be outside the system folders, for example on a USB stick:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py backup base /media/<user>/<stick>
```

- **Without `--full`:** settings, emergency templates, map list and database layout (`gutochat-base-settings-<time>.zip`). No messages, contacts, positions or private keys.
- **With `--full`:** also `gutochat-base-full-<time>.zip` with the role's configuration files (including the radio registration, which only root can read; `admin.py` reads it for the backup) and a consistent copy of every database (messages, contacts, positions, APRS), taken while GuToChat runs.

No backup contains keys, passcodes, passwords or the switch files of the iGate and map publication. Map files are listed, not copied. The backup is made by the registered user and only that user can read it (0600). An existing file is never overwritten. Each backup gets a `.SHA256` file next to it.

Check a backup (no sudo):

```bash
/usr/bin/python3 -I /usr/lib/gutochat/backup.py check /media/<user>/<stick>/gutochat-base-full-<time>.zip
```

The full backup contains private messages and positions. Keep it safe.

## Restoring a full backup (by hand)

GuToChat never restores a backup by itself. After a broken SD card:

1. Install the package and set up the role with the same user and the same region (`admin.py setup … --region <region>`). The region is in `config/region.json` in the copy; without that file the region is EU868.
2. Stop the role: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate base`.
3. Unpack `data/` from the backup to `/var/lib/gutochat/data/base/`, owned by the registered user with mode 0600. Use the files in `config/` for reference only; register radios, station and pairing again with `admin.py`. The values for `admin.py register-radio` (USB id, route, label, band, port and channel) are in `config/registry.json` and `config/module_registration.json`. Never put these files or `config/installation.json` back: they belong to the old card, and `admin.py` then refuses to start the role.
4. Resume: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume base`.
5. Turn the iGate and map publication on again; the passcode, the MQTT login and the pairing keys are entered again.

A restored role is older than its peer. Messages that were in the outbox when the backup was made may be sent again; the receiver discards messages it already has, and signed control messages older than 5 minutes are refused.

## Power loss

GuToChat starts again by itself when the power returns. Messages that were not acknowledged stay in the outbox and are sent again; the receiver stores a message only once, even if it arrives twice. No action is needed. Check System status and "Operation and queue" afterwards.

## Deactivate or remove

“Deactivate setup” stops the selected role while retaining settings and data. “Resume setup” activates it again. Removing the program is a separate action:

```bash
sudo apt-get remove gutochat
```

Removal stops the services and keeps settings and data, also with `purge`. Do not manually delete data directories, and do not use purge, autoremove or blind downgrades as a routine repair.

Tested on a Raspberry Pi 5: `apt-get remove gutochat` stopped the services and left `/etc/gutochat` and `/var/lib/gutochat` in place. «Install new setup» then refuses (`EXISTING_INSTALLATION_REVIEW_REQUIRED`), so nothing is overwritten. To start completely afresh, move both folders aside (do not delete them), then install and set up again; this was tested. Reinstalling and resuming the old setup after `remove`, and `purge`, have not been tested on their own.

Settings: `/etc/gutochat/`. Role data: `/var/lib/gutochat/data/base/` and `/var/lib/gutochat/data/field/`. These may contain private information; do not attach them to public GitHub issues or source distributions.
