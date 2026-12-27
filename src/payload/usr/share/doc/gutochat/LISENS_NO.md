# Lisens og tilhørende kildeleveranse

Copyright (c) 2026 Gunnar Toftegaard.

Fra GuToChat 2.5.3 er den prosjekteide GuToChat/GuToMap-kildekoden og
dokumentasjonen lisensiert under GNU General Public License, versjon 3 eller
(etter ditt valg) en senere versjon (GPL-3.0-or-later). Hele lisensteksten står
i [LICENSE](LICENSE) og [LICENSES/GPL-3.0.txt](LICENSES/GPL-3.0.txt).

Utgivelsene til og med 2.5.2 (preview18 til 2.5.2) ble publisert med det
prosjekteide materialet under MIT-lisensen. Kopier av disse utgivelsene
beholder MIT-tillatelsene de ble gitt med.

Tredjepartskomponenter beholder sine egne lisenser. Tredjepartskode gis ikke
ny lisens.

- `gutochat-meshtastic-driver` inneholder Meshtastic Python 2.7.9
  (GPL-3.0-only) og avhengighetene. Radiokomponentene importerer den i samme
  prosess, så GuToChat sammen med denne driveren distribueres under
  GPLv3-only-vilkår.
- `gutochat-meshcore-driver` inneholder meshcore 2.3.25 (MIT),
  pyserial-asyncio-fast 0.16 og pyserial 3.5 (BSD-3-Clause), pycayennelpp 2.4.0
  (MIT) og pycryptodome 4.8.1 (BSD-2-Clause og deler i det fri). Merknadene fra
  oppstrøm installeres med pakken.

Kildetilgang er del av hver utgivelse, ikke en valgfri betalingstjeneste. Legg
tilhørende kilde-/bygge-ZIP ved alle binærpakkene, med kontrollsummer og lenke
fra samme utgivelse. Binærpakkene skal ikke publiseres alene.
RELEASE_ASSETS.json identifiserer filene. Kildevedlegget inneholder eksakte
prosjekt- og drivertrær, oppstrømskildearkiver og wheels, tilhørende
protokollskjemaer, oppstrømsoppskrifter og opprinnelsesinformasjon.

Verktøyene bygger DEB-pakkene på nytt; de opprinnelige wheels forklarer
bibliotekbytene. Native biblioteker er ikke kompilert fra kilde. Dette er ikke
en erklæring om full juridisk klarering eller en uttømmende gjennomgang av
transitive lisensmerknader.

Grunnlag: [GPLv3 avsnitt 1, 5 og 6](https://www.gnu.org/licenses/gpl.en.html),
[GNU FAQ om kombinerte moduler](https://www.gnu.org/licenses/gpl-faq.en.html#GPLModuleLicense).
