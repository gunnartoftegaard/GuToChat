# Licensing and matching source delivery

Copyright (c) 2026 Gunnar Toftegaard.

From GuToChat 2.5.3, the project-owned GuToChat/GuToMap source code and
documentation are licensed under the GNU General Public License, version 3 or
(at your option) any later version (GPL-3.0-or-later). The full licence text is
in [LICENSE](LICENSE) and [LICENSES/GPL-3.0.txt](LICENSES/GPL-3.0.txt).

The releases up to and including 2.5.2 (preview18 to 2.5.2) were published with
the project-owned material under the MIT licence. Copies of those releases keep
the MIT permissions they were given.

Third-party components keep their own licences. No third-party code is
relicensed.

- `gutochat-meshtastic-driver` bundles Meshtastic Python 2.7.9 (GPL-3.0-only)
  and its dependencies. The radio components import it in the same process, so
  GuToChat together with this driver is distributed under GPLv3-only terms.
- `gutochat-meshcore-driver` bundles meshcore 2.3.25 (MIT), pyserial-asyncio-fast
  0.16 and pyserial 3.5 (BSD-3-Clause), pycayennelpp 2.4.0 (MIT) and
  pycryptodome 4.8.1 (BSD-2-Clause and public domain parts). The upstream
  notices are installed with the package.

Source access is part of each release, not an optional paid service. Publish
the matching source/build ZIP next to all binary packages, with checksums and a
link from the same release. Do not publish the binary packages alone.
RELEASE_ASSETS.json identifies the exact files. The source ZIP contains the
exact project and driver trees, the upstream source archives and wheels, the
matching protocol schemas, upstream recipes and provenance.

The supplied tools rebuild the DEB packages; the original wheels account for
the library bytes. Native libraries have not been compiled from source. This is
not a claim of complete legal clearance or of an exhaustive review of
transitive notices.

References: [GPLv3 sections 1, 5 and 6](https://www.gnu.org/licenses/gpl.en.html),
[GNU FAQ on combined modules](https://www.gnu.org/licenses/gpl-faq.en.html#GPLModuleLicense).
