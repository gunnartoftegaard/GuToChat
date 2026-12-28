"""REGION258: the region profile for the private link and the radio bands.

The profile is kept in /etc/gutochat/<role>/region.json (root-owned, 0644, readable by the window).  When the file
is missing the role uses EU868, so installations from before 2.5.8 are unchanged.  admin.py setup --region writes
it, and admin.py region <role> <REGION> changes it when the private radio and every registered radio fit.

The private link (Waveshare SX126x HAT, E22) is set in whole MHz: the radio sends at <frequency>.125 MHz.
"""
import json

DEFAULT = 'EU868'
FILE = 'region.json'

# private_mhz: whole-MHz settings allowed for the private link.  bands: radio bands that may be registered.
# amateur_*: allowed only for licensed radio amateurs (no encryption under US Part 97): the result carries a warning.
# limit_percent: the airtime limit per sender and hour; None = no fixed limit (the estimate is shown, nothing refused).
PROFILES = {
    'EU868': {'private_mhz': ((863, 869), (433, 434)), 'default_private_mhz': 868, 'bands': ('868', '433'),
              'amateur_mhz': (), 'amateur_bands': (), 'limit_percent': 1.0},
    'US915': {'private_mhz': ((902, 927), (420, 449)), 'default_private_mhz': 915, 'bands': ('915', '433'),
              'amateur_mhz': ((420, 449),), 'amateur_bands': ('433',), 'limit_percent': None},
}
AMATEUR_WARNING = 'AMATEUR_LICENSE_REQUIRED_NO_ENCRYPTION'


def profile(name):
    if name not in PROFILES:
        raise ValueError('REGION_PROFILE_UNKNOWN')
    return PROFILES[name]


def _within(ranges, mhz):
    return type(mhz) is int and any(low <= mhz <= high for low, high in ranges)


def private_frequency_allowed(name, mhz):
    return _within(profile(name)['private_mhz'], mhz)


def private_frequency_warning(name, mhz):
    return AMATEUR_WARNING if _within(profile(name)['amateur_mhz'], mhz) else None


def band_allowed(name, band):
    return str(band) in profile(name)['bands']


def band_warning(name, band):
    return AMATEUR_WARNING if str(band) in profile(name)['amateur_bands'] else None


def encoded(name):
    profile(name)
    return (json.dumps({'schema_version': 1, 'region': name}, indent=2) + '\n').encode()


def decoded(raw):
    try:
        record = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError('REGION_FILE_INVALID') from None
    if not isinstance(record, dict) or set(record) != {'schema_version', 'region'} or record['schema_version'] != 1 \
            or record['region'] not in PROFILES:
        raise ValueError('REGION_FILE_INVALID')
    return record['region']


def read(folder, protected=None):
    """The role's region name; DEFAULT when the folder has no region.json.  protected: admin.py's path check."""
    import pathlib
    path = pathlib.Path(folder) / FILE
    if not path.exists() and not path.is_symlink():
        return DEFAULT
    raw = (protected(path) if protected is not None else path).read_bytes()
    return decoded(raw)
