# GuToChat

GuToChat sends messages and positions over your own radio, without a mobile
network or the internet. A fixed station (Base) brings Meshtastic and MeshCore networks
and APRS together in one database and on one offline map, and a field unit (Field) reaches
Base over a private LoRa link. Field sees the status of Base but does not control it.
Read more at [gutochat.no](https://www.gutochat.no/en/).

![How GuToChat fits in: the networks you already have, Base in the middle and Field over private LoRa](docs/img/gutochat-overview-networks-en.webp)

GuToChat provides Base and Field roles. The core requires no mandatory radio;
a radio messaging route requires a selected, configured adapter.

This is GuToChat 2.6.0. It adds LoRa APRS receive on Base
(2.5.9 showed on Field whether APRS-IS receive on Base is on, 2.5.8 added the US915 region, 2.5.3 added MeshCore and the GPLv3 licence). It can move data
from the older installation in the home folder; see [the move](docs/en/OPERATION_AND_UPGRADES.md#moving-from-the-older-installation).
2.5.0 was the first regular release after the preview series (the last was preview20). The package is now named `gutochat` (previously
`gutochat-preview`), and settings and data live in `/etc/gutochat` and
`/var/lib/gutochat`. An installation made by the preview package is moved
automatically during the upgrade; see
[Operation and upgrades](docs/en/OPERATION_AND_UPGRADES.md).

Tested before release (December 2026): clean installation on Raspberry Pi 5 and
Raspberry Pi 3 Model B+ (Debian 13, 64-bit), upgrade from preview20 with real
data, and Base and Field with Waveshare, Meshtastic and RTL-SDR radios running
through a night. See [the test basis](docs/en/RELEASE_NOTES.md#test-basis).

- [Installation](docs/en/INSTALLATION.md)
- [Operation and upgrades](docs/en/OPERATION_AND_UPGRADES.md)
- [Troubleshooting](docs/en/TROUBLESHOOTING.md)
- [Release notes and limitations](docs/en/RELEASE_NOTES.md)
- [Build from source](BUILDING.md)
- [Licence (GPLv3) and source delivery](LICENSING.md)
- [Norsk](README_NO.md)

Contact: post@gutochat.no. [Website](https://www.gutochat.no/en/).
[Repository](https://github.com/gunnartoftegaard/GuToChat).
PayPal/GitHub Sponsors remain planned, without unverified funding links.
