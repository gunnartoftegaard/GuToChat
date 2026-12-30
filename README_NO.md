# GuToChat – norsk

GuToChat sender meldinger og posisjoner over egen radio, uten mobilnett og internett.
En fast stasjon (Base) samler Meshtastic- og MeshCore-nett og APRS i én database og på ett
offline-kart, og en feltstasjon (Field) når Base over en privat LoRa-forbindelse.
Field ser status for Base, men styrer den ikke. Les mer på [gutochat.no](https://www.gutochat.no/no/).

![Slik passer GuToChat inn: nettene du har fra før, Base i midten og Field over privat LoRa](docs/img/gutochat-oversikt-nett-no.webp)

GuToChat har rollene Base og Field. Grunnprogrammet krever ingen radio; en
radiomeldingsvei krever en valgt og konfigurert adapter.

Dette er GuToChat 2.6.0. Den legger til LoRa APRS-mottak på Base
(2.5.9 viste på Field om APRS-IS-mottaket på Base er på, 2.5.8 la til regionen US915, 2.5.3 la til MeshCore og GPLv3-lisensen). Den kan flytte data
fra den eldre driften i hjemmemappa; se [flyttingen](docs/no/DRIFT_OG_OPPGRADERING.md#flytte-fra-den-eldre-driften).
2.5.0 var den første ordinære utgaven etter preview-rekken (siste var preview20). Pakken heter nå `gutochat` (før `gutochat-preview`),
og innstillinger og data ligger i `/etc/gutochat` og `/var/lib/gutochat`.
En installasjon fra preview-pakken flyttes automatisk ved oppgradering; se
[Drift og oppgradering](docs/no/DRIFT_OG_OPPGRADERING.md).

Prøvd før utgivelsen (desember 2026): installasjon fra ny på Raspberry Pi 5 og
Raspberry Pi 3 Model B+ (Debian 13, 64-bit), oppgradering fra preview20 med
ekte data, og Base og Field med Waveshare-, Meshtastic- og RTL-SDR-radioer i
drift gjennom en natt. Se [prøvegrunnlaget](docs/no/VERSJONSNOTATER.md#prøvegrunnlag).

- [Installasjon](docs/no/INSTALLASJON.md)
- [Drift og oppgradering](docs/no/DRIFT_OG_OPPGRADERING.md)
- [Feilsøking](docs/no/FEILSOKING.md)
- [Versjonsnotater og begrensninger](docs/no/VERSJONSNOTATER.md)
- [Bygge fra kilde](BYGGING_NO.md)
- [Lisens (GPLv3) og kildeleveranse](LISENS_NO.md)
- [English](README.md)

Kontakt: post@gutochat.no. [Nettside](https://www.gutochat.no/no/).
[GitHub-lager](https://github.com/gunnartoftegaard/GuToChat).
PayPal/GitHub Sponsors er planlagt; betalingslenker er ikke lagt til.
