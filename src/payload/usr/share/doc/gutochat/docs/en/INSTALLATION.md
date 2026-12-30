# Installing GuToChat 2.6.0

Applies to GuToChat 2.6.0 with driver 4. If the preview package (`gutochat-preview`) is installed, follow the [upgrade](OPERATION_AND_UPGRADES.md) instead. If the machine runs the older installation from the home folder (`~/lorachat-v2`), follow the [move from the older installation](OPERATION_AND_UPGRADES.md#moving-from-the-older-installation).

A clean installation was tested on a Raspberry Pi 5 (4 GB) and a Raspberry Pi 3 Model B+, with a user other than the developer and the setup created with `admin.py setup` in Terminal.

## Requirements

Tested on Raspberry Pi 5 and Raspberry Pi 3 Model B+ with 64-bit Debian 13, Python 3.13, systemd and a local desktop (Wayland on the Pi 5, X11 on the Pi 3). Use an ordinary account with access to administrator authentication. Other Pi models, 32-bit systems and other operating systems have not been tested. The package also permits Ubuntu 24.04, but this report does not establish equivalent hardware acceptance there.

No Waveshare, Meshtastic or RTL-SDR device is required to install and open the core setup. Without a radio adapter, there is no radio messaging route. Install Base, Field or both; their settings and data are separate. A role does not require a particular radio model.

## Install the core package

Use packages and verified checksums from the same release. Open Terminal in the directory containing the verified package:

```bash
sudo apt-get --no-remove install ./gutochat_2.6.0_all.deb
```

Use the filename from the release. Enter your own administrator password locally. The package manager may obtain declared system dependencies from the operating system's repositories. Investigate unexpected removals or major unrelated changes. Do not copy internal test helpers or production databases into a fresh installation.

## Create a setup

Open “GuToChat Setup” from the applications menu, or run this on the local desktop without sudo:

```bash
/usr/bin/python3 -I /usr/lib/gutochat/setup_ui.py
```

Select Norsk or English and Base or Field. Choose “Install new setup”, check the role in the confirmation dialog and authenticate locally. Wait for “The operation is complete”. Close the wizard yourself afterwards. Repeat for the other role only if wanted.

### Region (EU868 or US915)

The region is chosen in the wizard when the setup is installed, and it applies to the role. Choose the same region on Base and Field. A setup without a chosen region, including every setup from before 2.5.8, is EU868.

- **EU868** (Europe and Norway): the private radio link uses 868 MHz or 433 MHz, and radios can be registered on 868 and 433. The airtime limit is 1 %, and the quota box on Base keeps the sync within it.
- **US915** (USA): the private radio link uses 915 MHz (902–927 MHz), and radios can be registered on 915. GuToChat sets no fixed airtime limit; the quota box only shows the use. A Meshtastic radio on 915 must have the Meshtastic region `US`.
- **433 MHz in the USA** is for licensed radio amateurs only, and encrypted traffic is not allowed there (Part 97). The private radio link is encrypted and should therefore not be used on 433 MHz in the USA. GuToChat accepts 433 in US915 but shows a warning.
- 915 MHz has not been tried with a real radio yet. You are responsible for following the rules where the radios are used.

In Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py setup base en <user> --region US915`. Show the region with `admin.py region base`. Change it later with `admin.py region base US915`; the command refuses if the private radio link or a registered radio is outside the new region, so change those first. A copy of the previous region is kept in `/var/lib/gutochat/broker/<role>/backups/`.

Do not use “Install new setup” to overwrite an existing setup. Use “Resume setup” after a controlled upgrade or reinstall. See [operation and upgrades](OPERATION_AND_UPGRADES.md).

While the older installation (`lorad-v2`, `meshbridge-v2` …) runs, a new setup is saved but not started (`INSTALLED_NOT_STARTED`, `LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST`), and “Resume setup” refuses. Stop the older installation first, as described in the [move](OPERATION_AND_UPGRADES.md#moving-from-the-older-installation).

## Open and check

Open Base or Field from the applications menu. Alternatively:

```bash
/usr/bin/python3 -I /usr/lib/gutochat/gui_entry.py base
```

Replace the final word with `field` for Field. Run the GUI as an ordinary user. Check System status and “Setup and devices”. Background services and GUI windows are separate: the services start when the computer starts, the GUI when you log in.

### Open at login

A new setup opens the GUI by itself when the user chosen at installation logs in (on the screen or over remote desktop). Other users get nothing, and a window that is already open gives no new message. The GUI waits until the core answers, for up to 2 minutes. Turn it off or on like this:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py autostart base off
```

Replace `base` with `field`, and `off` with `on`. A setup from before 2.5.0 must be turned on with `on`. Automatic login at startup is an operating system setting (raspi-config), not a GuToChat setting.

## Optional Meshtastic radio

The bundled driver targets arm64 and Python 3.13. Install it only for that combination:

```bash
sudo apt-get --no-remove install ./gutochat-driver-r4.deb
```

Physical radio acceptance covers one Base-connected Heltec V3 with a separately verified 433-MHz configuration and a T433 peer. Registering/selecting a device in GuToChat does not flash firmware or automatically configure region, channel, antenna or transmit power. Check those separately before use. Do not copy settings between different bands without separate verification.

Use the stable USB identity in the radio wizard (“GuToChat Radio modules”) and “Setup and devices”. Register the radio, select it, save the row, check installation and apply through the confirmed action that closes the GUI. Then check recipient acknowledgement and a reply. Avoid another client taking over the Base radio connection concurrently.

**Several radios.** Register one radio at a time. The wizard lists the radios already registered, suggests the next route ID and API port, and offers only USB radios that are not registered. When you add a radio, all radios already registered must be connected and unchanged. A radio with its own USB serial number is known by that number. Several radios with the same serial number (for example CP2102 bridges reporting `0001`) are known by the USB port they are plugged into, and must stay in that port. If such a radio is moved to another port, its adapter does not start (“REGISTERED_USB_CHANGED”). Put it back, or remove it and register it again.

To remove a radio: deselect it in “Setup and devices” and apply, open the wizard, select the radio in the list and press “Remove selected radio”. Only the radio's own files are removed, and the radio itself is not changed. In a terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py unregister-radio base <route ID>`.

Unattended X433 reconnection after reboot is unresolved. See [release notes](RELEASE_NOTES.md). A Field-local radio and map publication do not have equivalent installer acceptance for this release. APRS receive is described [below](#aprs-receive-base-and-aprs-to-field).

## Optional MeshCore radio

MeshCore is a different kind of LoRa radio than Meshtastic. GuToChat uses the «Companion USB» firmware over a USB cable. Flash the radio and set frequency, preset, name and channels with MeshCore's own tools before you register it. GuToChat changes no settings on the radio.

The driver package targets arm64 and Python 3.13. On GitHub its file name has «.» where the version has «~»; the content is the same. Install it before the radio is registered:

```bash
sudo apt-get --no-remove install ./gutochat-meshcore-driver_2.3.25.gutochat20261226.1_arm64.deb
```

Register the radio in the wizard (“GuToChat Radio modules”) in the same way as a Meshtastic radio, but choose the radio type “MeshCore (USB, Companion)”. The channel index is the channel GuToChat sends on when you write to everyone; 0 is the public channel “Public”. In a terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py register-radio --kind meshcore_usb base <USB ID> <route ID> <name> 868 <API port> <channel>`. Select the radio in “Setup and devices” (the Type column shows MeshCore) and apply.

In the window MeshCore is a network of its own. The contacts the radio knows are shown as recipients. A new contact appears once it has sent an advert. You can send to the channel or directly to a contact. A direct message gets “Bekreftet av mottakernode” (confirmed by the receiving node) when the recipient acknowledges it; channel messages have no acknowledgement. A message can be up to 133 bytes. On the channel, the radio's name and “: ” are subtracted. There must be 5 seconds between messages.

A contact that has a position in its advert is shown on the map. MeshCore positions stay local: they are not published and not sent to Field. MeshCore messages are not forwarded between Base and Field, and MeshCore is not used as a clock source.

## Private radio link (Waveshare LoRa HAT)

Base and Field can talk directly over a Waveshare SX1262 LoRa HAT (868 MHz or 433 MHz) on the GPIO header. Each station needs its own HAT.

Tested on two Raspberry Pi 3 Model B+ with a Waveshare SX1262 868 MHz HAT (868.125 MHz): messages both ways acknowledged (ACK) on the first attempt, synchronisation from Base to Field, a power cut on both and a night without errors. The 433 MHz version of the HAT has not been tested with 2.5.0.

Prepare the computer once. The package does not change the boot configuration itself:

1. Run `sudo raspi-config`, choose “Interface Options” → “Serial Port”. Answer **No** to a login shell over serial and **Yes** to the serial port hardware.
2. Raspberry Pi 5 only: add the line `dtparam=uart0=on` to `/boot/firmware/config.txt`.
3. Restart. `ls -l /dev/serial0` should then point to `ttyS0` (Pi 3) or `ttyAMA0` (Pi 4 and 5).

Then turn the radio on for each role:

1. Close the GuToChat window for the role.
2. Open “GuToChat Setup”, choose the role, and fill in frequency, transmit power and air speed under “Private radio link”. The frequency list follows the region. The defaults are 868 MHz (915 MHz in US915), 13 dBm and 2400 bit/s. Base and Field must use the same frequency and air speed.
3. Choose “Turn private radio on” and confirm. The role’s services are stopped and started again. Base gets address 1 and Field address 2.
4. Open GuToChat and check that System status shows the radio as connected.

Alternatively in Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py private-radio base on --frequency 868 --power 13 --air-speed 2400` (replace `base` with `field`, and `on` with `off` to turn it off). The computer is checked before the change; if startup fails, the previous setup is put back. A copy of the previous setup is kept in `/var/lib/gutochat/broker/<role>/backups/`.

The “Private radio link” checkbox in “Setup and devices” shows whether the radio is on. The change itself is made in “GuToChat Setup”, because it needs administrator authentication.

## Clock

At the top of the “Setup and devices” tab the box “Clock” shows the system time, where the clock got its time from (network/NTP, set by hand, hardware clock or the time saved at the last shutdown), when GuToChat last set it, and whether the machine has a hardware clock. The clock is used to accept signed messages.

“Set clock…” is for when the clock is wrong and neither the network nor the other station can correct it. The clock can only be moved forward, at least one minute and at most 30 days, and only while NTP is not synchronized. Every change is confirmed, and above 24 hours it is confirmed twice. The administrator password is required. No services are restarted.

The same can be done in Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py clock-set --epoch <seconds since 1970>` (for example `--epoch $(date -d '2026-12-24 12:00' +%s)`).

## Clock from GPS (Base)

Base can correct its clock from the GPS time in the positions from your own Meshtastic trackers, received directly on Base's Meshtastic radios. This happens only while NTP is not synchronized, only forward (at least one minute, at most 30 days), and only when two different radios have each received a tracker with internal GPS and at least four satellites and the times agree within one minute. Because anyone can send a position on a shared channel, one position is never enough.

Turn it on with the list of trackers, one `--tracker '<radio>=<node ID>'` per tracker (in single quotes, otherwise the shell reads `!` as history), at least two different radios (the radios must be registered with the module wizard):

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py gps-clock base --tracker 'mesh868=!a1b2c3d4' --tracker 'mesh433=!e5f6a7b8'`

Turn it off with `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py gps-clock base --off`. No services are restarted. When the clock has been set from GPS, the box “Clock” shows that as the source.

## Station and call sign

At the top of the “Setup and devices” tab in GuToChat is the box “Station and call sign”.

- **Base:** call sign (no SSID, e.g. LA1ABC), iGate SSID (suggested 10), APRS-IS server and port, and the station’s position (latitude, longitude and radius in km) for APRS receive from APRS-IS. The position may be left empty.
- **Field:** call sign and APRS-IS login (the call sign, optionally with -SSID; receive only, no passcode).

“Check” checks the values. “Save and apply” (Base) or “Save” (Field) asks for confirmation and the administrator password, stops the role’s services, saves in `/etc/gutochat/<role>/config.json` and starts the services again. The radio is away for a few seconds. If startup fails, the previous setup is put back. A copy of the previous setup is kept in `/var/lib/gutochat/broker/<role>/backups/`.

The call sign is used as CALL SIGN in the emergency templates at once.

The same can be done in Terminal, for example `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py station base --callsign LA1ABC --igate-ssid 10 --server euro.aprs2.net --port 14580 --latitude 59.9 --longitude 10.7 --radius-km 200` or `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py station field --callsign LA1ABC --login LA1ABC-7`.

## APRS receive (Base) and APRS to Field

Base can receive APRS in three ways, each with its own switch. All are off at first, and they work independently. GuToChat never transmits over radio.

**From APRS-IS (internet).** Needs a call sign and position in “Station and call sign”. Turn on with your own call sign, optionally with -SSID (receive only, no passcode):

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py aprs-is base on LA1ABC-10`

Turn off with `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py aprs-is base off`.

**Over radio with an RTL-SDR (144.800 MHz).** Works without internet and needs neither call sign nor position.

1. Install the programs from Debian: `sudo apt install rtl-sdr direwolf`
2. Unplug the RTL-SDR stick and plug it in again, so it gets the access the `rtl-sdr` package grants.
3. Have only one RTL-SDR in the machine, and turn on: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr base on`

The stick is registered as it reports itself (USB port, manufacturer and product). If you move it to another USB port, turn SDR off and on again. The receiver runs as your user without network. It takes the stick from Linux’ TV driver each time it starts, and comes back by itself after the stick has been unplugged and plugged in again. Turn off with `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr base off`. Data is never deleted.

**RTL-SDR Blog V4 and V4 Lite** hear nothing with Debian’s driver. `sdr base on` then says so with `"advice": "RTL_SDR_BLOG_DRIVER_NEEDED_FOR_V4"`. Install RTL-SDR Blog’s driver as .deb packages following the vendor’s guide (rtl-sdr.com, “V4 Users Guide”, the section for Debian-based systems), and hold them so `apt upgrade` does not switch back: `sudo apt-mark hold librtlsdr0 librtlsdr-dev rtl-sdr`. GuToChat always uses the system’s `rtl_fm`. RTL-SDR Blog V3 works with Debian’s driver.

**Over radio with a LoRa APRS radio (433.775 MHz).** Works without internet. The radio is a LoRa board (for example a Heltec V3) with CA2RXU's «LoRa APRS iGate» firmware, set up with sending off (`lora.txActive` off) and KISS over USB on (`tnc.enableSerial`) in the radio's own web setup. GuToChat opens the port read-only and never sends anything to the radio.

1. Plug the radio into Base over USB.
2. Turn it on: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py lora-aprs base on`

The command picks the one serial USB device that is not a registered Meshtastic or MeshCore radio, and registers it as it reports itself (USB port, manufacturer and product). With several free devices plugged in, give the USB port, for example `… lora-aprs base on 1-1.3.1` (the ports are listed in `/sys/bus/usb/devices`). The receiver runs as your user without network, and it waits for the radio when it is not plugged in. Heard packets are stored as LoRa APRS and shown on the map on Base. System status on Base shows the row «LoRa APRS (Base)». Turn it off with `… lora-aprs base off`.

**iGate: pass packets heard over radio on to APRS-IS.** Base can be a receive-iGate. Packets the SDR has heard over radio are sent on to APRS-IS with the station’s call sign and iGate SSID from “Station and call sign” (10 suggested). Packets from APRS-IS are never sent back, and GuToChat never transmits over radio. The iGate needs both APRS-IS and SDR on, and your own APRS-IS passcode for the call sign:

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py igate base on`

The first time, the command asks for the passcode without showing it. It is checked against your call sign before anything is saved, and kept in the file `/etc/gutochat/base/aprs-is-passcode`, which only root can read. It is never an argument, and it is never shown or logged. If you changed your call sign, use `… igate base on --new-passcode`. Turn off with `… igate base off`; the passcode is kept. `… igate base forget` (with the iGate off) deletes the passcode. Turn the iGate off before turning APRS-IS or SDR off. GuToChat Base shows under System status whether the iGate is on or off.

**Direwolf for the iGate:** the iGate accepts only packets decoded by Debian’s `direwolf` 1.7.x, unchanged since installation (checked against Debian’s own checksums), with GuToChat’s own direwolf configuration. This works on every architecture and after security updates from Debian.

**Map publication: Base's own Meshtastic node on an MQTT map.** Base can pass its own Meshtastic node on to an MQTT map, for example a regional Meshtastic map. Only what the node itself would upload is sent: its own position and map report. Other nodes are never sent. First set up the node in Meshtastic: MQTT on, "Proxy to client" on, and map report if you want to be on the map. GuToChat never changes settings on the radio. Then switch on with the radio's route (the name from `register-radio`) and the broker, port and root topic of the map you want to use:

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py map-pub base on <route> <broker> <port> <root topic>`

The command reads the node ID from the radio and checks that MQTT and "Proxy to client" are on. The first time it asks for the MQTT user name and password from whoever runs the broker; the password is not shown. They are kept in `/etc/gutochat/base/map-pub-credentials.json`, which only root can read, and are never an argument. Switch off with `… map-pub base off`; the login is kept. `… map-pub base forget` (when map publication is off) removes the login and the setup. New user name or password: `… map-pub base on … --new-login`. GuToChat Base shows whether map publication is on or off under System status, and Field sees the same.

**Note:** the connection to the broker is plain MQTT without encryption, as regional Meshtastic brokers often use port 1883. The user name and password then travel unencrypted. Use a separate login for the map, not a password you use elsewhere.

**APRS to Field.** With parity on (see “Private radio link”), Field asks Base for the APRS stations over LoRa, and Base answers only with stations heard over radio, never from APRS-IS. Field stores them in `/var/lib/gutochat/data/field/`. Turn it off on Field with `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr field off` and on again with `… sdr field on`. Reopen GuToChat Field afterwards. From 2.6.0 Field asks every 15 minutes, and only when Base has something new. Choose another interval with `… sdr field on --interval 300` (5 min), `900` (15 min) or `1800` (30 min). With `… sdr field on --lora off` Field gets only VHF APRS, not LoRa APRS. That saves the most airtime where there is a lot of LoRa APRS. The choices are kept until changed.

## Offline map (MBTiles)

GuToChat ships with no maps. “Map – Offline” shows raster maps you add yourself, in MBTiles format. The map is read locally only, and nothing is downloaded.

**Map file requirements.** The file must be named `*.mbtiles` and contain PNG tiles. Its metadata must have `name`, `format` (png), `attribution`, `bounds` (west,south,east,north) and `minzoom`/`maxzoom` (0–18). Optional are `gutochat_type` (overview, region or mission) and `gutochat_priority`, which steer the automatic choice when several maps cover the same place. If anything is missing, the file is refused with an explanation.

**Attribution and licence.** The `attribution` text is shown below the map. Maps made from OpenStreetMap data must carry “© OpenStreetMap contributors” and follow the ODbL licence. Only use maps you are allowed to use, and only share them if the licence allows it.

**Add a map.** Open “Map – Offline”, press **Install MBTiles…**, choose the file and confirm. The file is copied and checked before use, to `/var/lib/gutochat/data/base/maps/` (or `…/field/maps/`). No sudo is needed. A map with the same file name is never overwritten. Make sure there is at least as much free space as the size of the map file.

**Choose map and view.** Choose the map in the “Offline map” list, or let “Automatic” choose by coverage and priority. Under “Offline viewport”, set the centre (latitude and longitude) and zoom, or press “Center on local data”. One map tile is shown at a time. Positions outside the shown tile are not drawn on the map, but remain in the tables.

**Remove a map.** GuToChat has no delete button. Close the window and delete the file from the map folder.

## Database check

GuToChat checks the database by itself about 10 minutes after each start and
then once a day. The check only reads, so messages and ACKs flow as usual
while it runs. System status shows “OK” when the last check passed, and
“NOT CHECKED” before the first check has run. “CHECK” means a check did run
and did not answer ok; see [troubleshooting](TROUBLESHOOTING.md). Under
“Operations and queue” you can choose “Run database maintenance” at any time
for a full check. “Run self-test” checks connections and does not replace the
database check.
