# Candidate19 – prepared, not installed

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
