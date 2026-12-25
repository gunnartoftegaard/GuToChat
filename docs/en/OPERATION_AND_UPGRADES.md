# Operation, upgrades and removal

Applies to GuToChat 2.5.0. Private test-machine helper scripts are not general installation tools.

## Before upgrading

Close affected GUI windows. Make a backup with `admin.py backup <role> <folder> --full` (see "Backup"). Never copy an active SQLite file by hand.

Install only verified packages for the intended release. Check that package installation completed successfully before resuming. Do not use the old 13release1/driver2 packages; they had a known unpacking failure.

## Upgrading from the preview package (`gutochat-preview`)

From 2.5.0 the package is named `gutochat`. The new package replaces `gutochat-preview`, so the package manager must be allowed to remove the old package. Run the command without `--no-remove`, from the directory containing the packages:

```bash
sudo apt-get install ./gutochat_2.5.0_all.deb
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

Only if you must downgrade. First stop the 2.5.0 setups, then move back:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate all
sudo /usr/bin/python3 -I /usr/lib/gutochat/migrate_preview.py rollback
```

The rollback restores the original setup files and moves the directories back to the old names. Then remove `gutochat`, install the preview package you had and resume the setups with it.

The move back was tested on a copy of real settings and data on a Raspberry Pi 5: settings and data were byte-identical to what they were before. It has not been tested on an installation in use. The receipt and the copies end up in `migration.failed-<number>/` inside the old data folder; the name does not mean that anything failed. The folder holds private copies; delete it yourself once you have checked that everything works.

## Later upgrades

From 2.5.0 to a newer `gutochat` version, from the directory containing the packages:

```bash
sudo apt-get --no-remove install ./gutochat_<version>_all.deb
```

The upgrade stops the setups. Resume them afterwards.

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

1. Install the package and set up the role with the same user (`admin.py setup …`).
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
