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
