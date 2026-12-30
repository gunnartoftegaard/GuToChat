# GuToChat 2.6.0

Application: 2.6.0. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.8 with
`sudo apt-get --no-remove install ./gutochat_2.6.0_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field. 2.5.9 was not released on its own; its changes are
listed under 2.5.9 below and are part of 2.6.0.

- **LoRa APRS on Base, receive only.** A LoRa APRS radio (for example a Heltec
  V3 with CA2RXU's «LoRa APRS iGate» firmware, sending off and KISS over USB on)
  can be plugged into Base. Turn it on with
  `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py lora-aprs base on`.
  Heard packets are stored in the APRS database on Base and shown on the map,
  marked as LoRa APRS. The receiver runs as your user without network, opens
  the port read-only and never sends anything to the radio. See
  [Installation](INSTALLATION.md#aprs-receive-base-and-aprs-to-field).
- **System status on Base** has a new row, «LoRa APRS (Base)», that shows ON,
  WAITING (waiting for the radio), OFF or DEGRADED, and a button that turns
  LoRa APRS on and off in Terminal.
- **«Remove selected»** in «Setup and devices» now clears the fields, so
  «Check installation» works after a radio was removed.
- **LoRa APRS on Field.** With APRS to Field on (as for VHF APRS), Field also
  gets the LoRa APRS stations from Base over the private link, marked as LoRa
  APRS on the map. It needs 2.6.0 on both Base and Field; with an older Base or
  Field only VHF APRS is synchronised, as before.
- **Less airtime for APRS to Field.** Field asks Base for APRS every 15
  minutes (before: every 5), and skips the round when Base has heard nothing new
  over radio. With `sdr field on --interval 300|900|1800` you choose the
  interval, and with `--lora off` Field gets only VHF APRS. Measured on the
  reference, the APRS sync used about 0.33 % of Base's airtime with 5 minutes
  and LoRa APRS.
- **Search in Map – Online.** Map – Online has «Node ID or name» with «Apply
  filter» and «Reset», with the same search as Map – Offline. The filter
  applies to the latest position, tracks and «Center on local data». The time
  column now shows local time, as in Map – Offline.
- **Version 2.6.0** in the window, in the help text, in the setup wizard and in
  the version given to APRS-IS. The window title now follows the program
  version and shows «GuToChat 2.6 - Base» and «GuToChat 2.6 - Field».

Everything else is as in 2.5.9 (see below).

## Known limitations

- LoRa APRS packets that Base stored before Field got 2.6.0 are not fetched to
  Field afterwards. The stations come along with their next packet.
- The iGate does not pass LoRa APRS packets on to APRS-IS; it still sends only
  what the SDR heard.
- KISS from the CA2RXU firmware has no signal strength (RSSI/SNR), so it is not
  shown for LoRa APRS stations.
- GuToChat does not set up the firmware in the LoRa APRS radio. Frequency,
  sending off and KISS over USB are set in the radio's own web setup.
- Field shows only whether APRS-IS receive on Base is chosen and running, not
  whether it is connected to APRS-IS at the moment. System status on Base shows
  that.
- **915 MHz has not been tried with a real radio.** The Waveshare SX1262
  915 MHz HAT and Meshtastic and MeshCore radios on 915 are tested only with
  synthetic tests.
- You are responsible for following the rules where the radios are used. In
  the USA it is not settled whether a single-channel LoRa link is allowed under
  Part 15, and GuToChat does not check it.
- GuToChat does not set the region in the radios. Meshtastic and MeshCore
  radios are set with their own tools; GuToChat only checks that a Meshtastic
  radio has the right region.
- Only the regions EU868 and US915 exist.
- The estimate is for quiet networks. Many messages, new nodes and positions
  use more. GuToChat's own send control in lorad is still the last guard.
- Field cannot yet choose a slower interval itself. Base does that.
- MeshCore via Base gives Field no positions; MeshCore positions are shown on
  Base's map.
- The setup wizard has no step for Base routes; use `admin.py gateway`.
- MeshCore: only the «Companion USB» firmware over a USB cable. GuToChat
  changes no settings on the radio; frequency, preset, name and channels are
  set with MeshCore's own tools. MeshCore is not used as a clock source. The driver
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

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The KISS decoder, the
  LoRa socket in the APRS service, the `lora-aprs` switch, the System status
  row, «Remove selected», LoRa APRS to Field (also against a Base and a Field
  with 2.5.9) and the search in Map – Online have their own tests and are tried
  with mutations.
- **Real radio:** KISS frames from a Heltec V3 with CA2RXU iGate 4.0.4 on a Base
  were played through the decoder: every packet came out right, also from
  stations heard via digipeaters.
- Other test basis is as for 2.5.9 (see below).

## Earlier releases

### GuToChat 2.5.9

Application: 2.5.9. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.8 with
`sudo apt-get --no-remove install ./gutochat_2.5.9_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field.

- **Direct APRS-IS (Base) on Field.** System status on Field has a new row that
  shows whether APRS-IS receive on Base is ON or OFF. Field fetches the status
  from Base together with map publication and the iGate, over the private radio
  link. The row only shows status; receive is still switched in Terminal on
  Base (`admin.py aprs-is`). A Base with 2.5.8 or older does not know the
  question, and the row then shows that the status is unknown.
- **Clearer texts on Field.** The rows with status from Base show ON and OFF in
  the window language, as on Base. The row «Direct APRS-IS (Field)» now says
  that Field does not connect to APRS-IS itself.
- **The same network order.** Base and Field show the networks in the same
  order in the status line and in every list: Waveshare first, then
  Meshtastic, then MeshCore, and within each type 433, 433F, 868 and 915.
- **APRS-IS on Base uses only GuToChat.** The row «Direct APRS-IS (Base)» and
  the button on Base show and switch APRS-IS receive in GuToChat
  (`admin.py aprs-is`). On a machine that also has the older installation in
  the home folder they used the older service before, and `admin.py resume`
  could then refuse to start. The row shows OFF when APRS-IS receive is not
  turned on, also while the service runs for the SDR, and Field gets the same answer.
- **Clearer in Terminal.** The APRS-IS login may be typed with spaces
  (`LA1ABC -10` becomes `LA1ABC-10`). iGate stops before sudo and says so
  when APRS-IS receive is not on. When a command to turn something on fails,
  it says what it needs.
- **Version 2.5.9** in the window, in the help text, in the setup wizard and in
  the version given to APRS-IS. The window title is still «GuToChat 2.5».

Everything else is as in 2.5.8 (see below).

#### Known limitations (2.5.9)

- Field shows only whether APRS-IS receive on Base is chosen and running, not
  whether it is connected to APRS-IS at the moment. System status on Base shows
  that.
- **915 MHz has not been tried with a real radio.** The Waveshare SX1262
  915 MHz HAT and Meshtastic and MeshCore radios on 915 are tested only with
  synthetic tests.
- You are responsible for following the rules where the radios are used. In
  the USA it is not settled whether a single-channel LoRa link is allowed under
  Part 15, and GuToChat does not check it.
- GuToChat does not set the region in the radios. Meshtastic and MeshCore
  radios are set with their own tools; GuToChat only checks that a Meshtastic
  radio has the right region.
- Only the regions EU868 and US915 exist.
- The estimate is for quiet networks. Many messages, new nodes and positions
  use more. GuToChat's own send control in lorad is still the last guard.
- Field cannot yet choose a slower interval itself. Base does that.
- MeshCore via Base gives Field no positions; MeshCore positions are shown on
  Base's map.
- The setup wizard has no step for Base routes; use `admin.py gateway`.
- MeshCore: only the «Companion USB» firmware over a USB cable. GuToChat
  changes no settings on the radio; frequency, preset, name and channels are
  set with MeshCore's own tools. MeshCore is not used as a clock source. The driver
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

#### Test basis (2.5.9)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The new row is tested
  with its own tests for the answer from Base, for Field asking one thing at a
  time, and for a Base with 2.5.8, and with mutations.
- Other test basis is as for 2.5.8 (see below).

### GuToChat 2.5.8

Application: 2.5.8. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.7 with
`sudo apt-get --no-remove install ./gutochat_2.5.8_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field.

- **Region at installation.** “GuToChat Setup” now offers a choice between
  EU868 (Europe and Norway) and US915 (USA). The region applies to the role;
  choose the same region on Base and Field. A setup from before 2.5.8 is EU868
  and works as before.
  - In Terminal: `admin.py setup <role> <language> <user> --region US915`.
    `admin.py region <role>` shows the region, and
    `admin.py region <role> US915` changes it. The change is refused if the
    private radio link or a registered radio is outside the new region.
- **US915.** The private radio link uses 915 MHz (902–927 MHz), and Meshtastic
  and MeshCore radios can be registered on 915. A Meshtastic radio on 915 must
  have the Meshtastic region `US`. The quota box on Base shows the use but sets
  no fixed limit, as the USA has no percentage limit for airtime.
- **433 MHz in the USA** is for licensed radio amateurs only, and encrypted
  traffic is not allowed there (Part 97). GuToChat accepts 433 in US915 but
  shows a warning in the wizard, in the radio module window and in the answer
  from `admin.py`.
- **Lists follow the region.** The frequency list for the private radio link
  and the band list in “GuToChat Radio Modules” show only what the region
  allows. `admin.py` refuses a frequency or band outside the region
  (`RADIO_FREQUENCY_NOT_IN_REGION`, `BAND_NOT_IN_REGION`).
- **The right frequency in GuToChat.** The network name, System status, the
  message route and the quick guide show the frequency the private radio link
  actually uses, for example “Privat Waveshare 915”. With 868 all is as before.
- **Version 2.5.8** in the window, the help text, the setup wizard and the
  version reported to APRS-IS. The window title is still “GuToChat 2.5”.

In EU868 everything else is as in 2.5.7 (see below).

#### Known limitations (2.5.8)

- **915 MHz has not been tried with a real radio.** The Waveshare SX1262
  915 MHz HAT and Meshtastic and MeshCore radios on 915 are tested only with
  synthetic tests.
- You are responsible for following the rules where the radios are used. In
  the USA it is not settled whether a single-channel LoRa link is allowed under
  Part 15, and GuToChat does not check it.
- GuToChat does not set the region in the radios. Meshtastic and MeshCore
  radios are set with their own tools; GuToChat only checks that a Meshtastic
  radio has the right region.
- Only the regions EU868 and US915 exist.
- The estimate is for quiet networks. Many messages, new nodes and positions
  use more. GuToChat's own send control in lorad is still the last guard.
- Field cannot yet choose a slower interval itself. Base does that.
- MeshCore via Base gives Field no positions; MeshCore positions are shown on
  Base's map.
- The setup wizard has no step for Base routes; use `admin.py gateway`.
- MeshCore: only the «Companion USB» firmware over a USB cable. GuToChat
  changes no settings on the radio; frequency, preset, name and channels are
  set with MeshCore's own tools. MeshCore is not used as a clock source. The driver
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

#### Test basis (2.5.8)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The region is tested
  with its own tests for the profiles, `admin.py`, the quota box, adapter
  start-up, the wizard and the radio module window (also in windows on a hidden
  display), and with mutations.
- **Airtime with 2.5.7**, measured from the lorad journal on the test cards in
  a quiet hour: Base 22.7 s/hour (0.63 %) and Field 18.1 s/hour (0.50 %). EU868
  is unchanged in 2.5.8.
- Other test basis is as for 2.5.7 (see below).

### GuToChat 2.5.7

Application: 2.5.7. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.6 with
`sudo apt-get --no-remove install ./gutochat_2.5.7_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field.

- **Airtime budget for the private link.** Every network Base syncs to Field
  uses radio time on the private LoRa link. In the EU the limit is 1 % of
  each hour. GuToChat now estimates it and stays below 90 % of the limit; the
  rest is room for messages.
  - **The box «Sync with Field»** under the device list in «Setup and devices»
    on Base shows every radio, whether Field gets it, how often, and the
    estimate for Base and Field. A radio that does not fit cannot be ticked,
    and the box says why.
  - The window does not change the setup itself. It shows the `admin.py`
    commands that make the change, in an order that never passes the limit on
    the way.
  - `admin.py gateway base <route> on --interval <seconds>` chooses the
    interval (300, 600, 900, 1800 or 3600). The command refuses with
    `AIRTIME_BUDGET_EXCEEDED` when the limit would be passed. Changing only the
    interval restarts no services.
  - `admin.py airtime base` shows the estimate without changing anything.
- **Field follows Base's interval.** Base gives Field the interval for each
  network in its answer to info. Field then syncs only that often. «Sync now»
  works as before.
- **Info less often.** Field asks Base for a network's info and identity at
  most every 30 minutes instead of every round. This applies to all networks,
  Meshtastic too, and saves the most radio time. A network is not counted as
  out of date until two intervals have passed.
- **Version 2.5.7** in the window, in the help text, in the setup wizard and in
  the version given to APRS-IS. The window title is still «GuToChat 2.5».

Both computers should have 2.5.7. A Field with 2.5.6 against a Base with 2.5.7
works as before, with a 5-minute interval and info every round.

Everything else is as in 2.5.6 (see below).

#### Known limitations (2.5.7)

- The estimate is for quiet networks. Many messages, new nodes and positions
  use more. GuToChat's own send control in lorad is still the last guard.
- Only the EU 868 region profile (1 %) exists. Other regions, for example 915,
  come later.
- Field cannot yet choose a slower interval itself. Base does that.
- MeshCore via Base gives Field no positions; MeshCore positions are shown on
  Base's map.
- The setup wizard has no step for Base routes; use `admin.py gateway`.
- MeshCore: only the «Companion USB» firmware over a USB cable. GuToChat
  changes no settings on the radio; frequency, preset, name and channels are
  set with MeshCore's own tools. MeshCore is not used as a clock source. The driver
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

#### Test basis (2.5.7)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The airtime budget is
  tested with its own tests for the estimate, the protocol, `admin.py`, Field's
  interval and the box (also in a window on a hidden display), and with
  mutations.
- **The estimate** is checked against airtime measured from the lorad journal
  on the test cards: 21.7 s/hour with 2.5.5 and 46.5 s/hour with 2.5.6 (with
  two MeshCore networks every 5 minutes).
- Other test basis is as for 2.5.6 (see below).

### GuToChat 2.5.6

Application: 2.5.6. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.5 with
`sudo apt-get --no-remove install ./gutochat_2.5.6_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field.

- **MeshCore via Base.** A MeshCore radio on Base can now be used from Field
  over the private LoRa link, in the same way as a Meshtastic radio on Base:
  - Turn it on on Base with `admin.py gateway base mc868 on` and on Field with
    `admin.py gateway field mc868 on`. Field calls the network «MeshCore 868».
  - Field gets the contacts of Base's radio as recipients and the MeshCore
    messages Base receives, both at once and when it syncs.
  - Field can send to a contact or on the channel. The message goes into the
    durable Base queue and is sent by Base's radio. A direct message waits for
    the recipient's acknowledgement and is tried at most three times.
  - The character counter uses MeshCore's limit (133 bytes; on a channel minus
    the name of Base's radio). Refusals are shown in words, for example that
    the radio on Base does not know the recipient.
- **Parity** (signed status and control) can still only be on a Meshtastic
  radio. `admin.py parity` refuses a MeshCore route.
- **Version 2.5.6** in the window, in the help text, in the setup wizard and in
  the version given to APRS-IS. The window title is still «GuToChat 2.5».

Everything else is as in 2.5.5 (see below).

#### Known limitations (2.5.6)

- MeshCore via Base gives Field no positions; MeshCore positions are shown on
  Base's map.
- There is no airtime budget in the setup yet. Keep the number of networks
  synced to Field low; GuToChat's own send control in lorad is still the guard.
- The setup wizard has no step for Base routes; use `admin.py gateway`.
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

#### Test basis (2.5.6)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. MeshCore via Base is
  tested with its own tests for answers, messages, the Base queue,
  acknowledgements, the Field window and the registration, and with mutations.
- Other test basis is as for 2.5.5 (see below).

### GuToChat 2.5.5

Application: 2.5.5. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.4 with
`sudo apt-get --no-remove install ./gutochat_2.5.5_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).
Upgrade both Base and Field: the saving only works when both have 2.5.5.

- **Less radio time between Base and Field.** When Field asks Base for nodes,
  it now also learns whether Base has new positions, new position history, new
  messages or new APRS observations. Field only asks for what is new. Before,
  many rounds with empty answers went over the private LoRa link. When Base
  has something new, Field asks at once, so messages arrive as fast as before.
  A manual sync always asks.
- **Older Base:** Field asks a Base with 2.5.4 or older exactly as before.
- **Can be turned off:** the setting `sync_skip_unchanged` in Field's
  configuration (on by default). It also turns on skipping unchanged positions
  (SYNCLEAN).
- **Version 2.5.5** in the window («Programversjon 2.5.5»), in the help text, in
  the setup wizard and in the version given to APRS-IS. The window title is
  still «GuToChat 2.5».

Everything else is as in 2.5.4 (see below).

#### Known limitations (2.5.5)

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

#### Test basis (2.5.5)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The new marker is
  tested with its own tests for the frame format, Base's answer and Field, and
  with mutations.
- Other test basis is as for 2.5.4 (see below).

### GuToChat 2.5.4

Application: 2.5.4. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Unchanged MeshCore driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Upgrade from 2.5.3 with
`sudo apt-get --no-remove install ./gutochat_2.5.4_all.deb` and resume each
role afterwards. Settings and data are kept; see
[Operation and upgrades](OPERATION_AND_UPGRADES.md#later-upgrades).

- **Map – Offline keeps the center you type.** With an offline map file
  (MBTiles) the application wrote the middle of the positions into the
  latitude, longitude and zoom fields every time new data came in, so what you
  typed was gone after a few seconds. Now the fields stay as they are as soon
  as you start changing them. «Center on local data» fills them in again. Base
  and Field.
- **A comma as decimal sign** is accepted in the center fields (61,5 is the same as 61.5).
- **The name of the MeshCore driver** in the installation guide is the name the
  file gets when it is downloaded from GitHub
  (`gutochat-meshcore-driver_2.3.25.gutochat20261226.1_arm64.deb`). GitHub
  replaces «~» with «.» in the name. The content is the same.
- **Version 2.5.4** in the window («Programversjon 2.5.4»), in the help text, in
  the setup wizard and in the version given to APRS-IS. The window title is
  still «GuToChat 2.5».

Everything else is as in 2.5.3 (see below).

#### Known limitations (2.5.4)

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

#### Test basis (2.5.4)

- **Synthetic tests:** the whole test suite and `tools/check.py` against the
  built package; two builds give byte-identical packages. The Map – Offline fix
  is tested with its own tests for Base and Field, a window test and mutations.
- **Real radio:** a MeshCore position from a Heltec HTIT-Tracker 868 MHz is
  shown in the position history and on Map – Offline on Base (2.5.3).
- Other test basis is as for 2.5.3 (see below).

### GuToChat 2.5.3

Application: 2.5.3. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
New, optional driver package for MeshCore (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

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

#### Known limitations (2.5.3)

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

#### Test basis (2.5.3)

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

### GuToChat 2.5.2

Application: 2.5.2. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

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

Application: 2.5.1. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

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

Application: 2.5.0. Unchanged driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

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

Application `2.5.0~preview20261212.20b`; unchanged driver4.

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

Application `2.5.0~preview20261129.19c`; unchanged driver4.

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
