# Drift, oppgradering og avinstallasjon

Gjelder GuToChat 2.5.0. Ikke bruk prøvemaskinens private hjelpeskript som generelle installasjonsverktøy.

## Før oppgradering

Lukk GUI-vinduene for oppsettene som berøres. Ta sikkerhetskopi med `admin.py backup <rolle> <mappe> --full` (se «Sikkerhetskopi»). Kopier aldri en aktiv SQLite-fil for hånd.

Installer bare de verifiserte pakkene for den aktuelle utgivelsen. Kontroller at pakkebehandleren ble ferdig uten feil før du gjenopptar. Ikke bruk gamle 13release1-/driver2-pakker; de hadde en kjent utpakkingsfeil.

## Oppgradere fra preview-pakken (`gutochat-preview`)

Fra 2.5.0 heter pakken `gutochat`. Den nye pakken erstatter `gutochat-preview`, så pakkebehandleren må få fjerne den gamle pakken. Kjør derfor kommandoen uten `--no-remove`, fra mappen med pakkene:

```bash
sudo apt-get install ./gutochat_2.5.0_all.deb
```

Legg til `./gutochat-driver-r4.deb` bare hvis oppsettet bruker driveren og maskinen passer. Les oversikten før du godtar: den skal fjerne `gutochat-preview` og ikke noe annet. Avbryt og undersøk hvis den foreslår flere fjerninger.

Dette skjer under oppgraderingen:

1. Den gamle pakken stopper og avregistrerer sine tjenester. Innstillinger og data blir liggende.
2. Den nye pakken flytter `/etc/gutochat-preview` til `/etc/gutochat` og `/var/lib/gutochat-preview` til `/var/lib/gutochat`, og skriver om stier og tjenestenavn i oppsettfilene. Eier og rettigheter beholdes.
3. De opprinnelige oppsettfilene og en kvittering med kontrollsummer før og etter legges i `/var/lib/gutochat/migration/`. De kan inneholde privat informasjon; behold dem til du har kontrollert oppgraderingen.

Flyttingen stopper uten å endre noe hvis noe er uventet, for eksempel at `/etc/gutochat` finnes fra før, at bare én av de gamle mappene finnes, eller at mappene inneholder lenker eller spesialfiler. Feiler den etter at den har begynt, settes alt tilbake. Se [feilsøking](FEILSOKING.md). Ikke flytt mappene manuelt.

Gjenoppta deretter hver installerte rolle (se under). Tjenestene heter nå `gutochat-base-core`, `gutochat-base-broker`, `gutochat-field-core` og `gutochat-field-broker`.

Prøvd på Raspberry Pi 5 med ekte data (Base med én Meshtastic-radio, og Field): flyttingen ga `MIGRATED`, «Gjenoppta oppsett» virket for begge roller, og begge databasene var hele etterpå. Deretter står `gutochat-preview` igjen i pakkelisten som fjernet med oppsettfiler beholdt (`rc`). Det er ufarlig. Om `apt-get purge gutochat-preview` er trygt etterpå, er ikke prøvd; la den stå.

### Gå tilbake til preview-pakken

Bare hvis du må nedgradere. Stopp først 2.5.0-oppsettene, flytt så tilbake:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate all
sudo /usr/bin/python3 -I /usr/lib/gutochat/migrate_preview.py rollback
```

Tilbakeflyttingen legger de opprinnelige oppsettfilene tilbake og flytter mappene til de gamle navnene. Fjern deretter `gutochat`, installer preview-pakken du hadde og gjenoppta oppsettene med den.

Tilbakeflyttingen er prøvd på en kopi av ekte oppsett og data på Raspberry Pi 5: oppsett og data ble byte-like med det de var før. Den er ikke prøvd på en installasjon i drift. Kvitteringen og kopiene havner i `migration.failed-<nummer>/` inne i den gamle datamappa; navnet betyr ikke at noe feilet. Mappa inneholder private kopier; slett den selv når du har kontrollert at alt virker.

## Senere oppgraderinger

Fra 2.5.0 til en nyere `gutochat`-versjon, fra mappen med pakkene:

```bash
sudo apt-get --no-remove install ./gutochat_<versjon>_all.deb
```

Oppgraderingen stopper oppsettene. Gjenoppta dem etterpå.

## Gjenoppta

Åpne oppsettsveiviseren på lokalt skrivebord og velg riktig rolle → «Gjenoppta oppsett». Gjenoppta hver installerte rolle separat. Alternativt, for en allerede opprettet rolle:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume base
```

Bytt siste ord til `field` ved behov. Kontroller Systemstatus, bevarte meldinger og eventuell radiokvittering/svar før vanlig drift fortsetter. En aktiv tjeneste alene beviser ikke at radioen svarer.

## Sikkerhetskopi

Ta kopi i Terminal. Mappen må finnes og ligge utenfor systemmappene, for eksempel på en minnepinne:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py backup base /media/<bruker>/<pinne>
```

- **Uten `--full`:** innstillinger, nødmaler, kartliste og databaseoppsett (`gutochat-base-settings-<tid>.zip`). Ingen meldinger, kontakter, posisjoner eller private nøkler.
- **Med `--full`:** i tillegg `gutochat-base-full-<tid>.zip` med rollens konfigurasjonsfiler (også radioregistreringen, som bare root kan lese; `admin.py` leser den for kopien) og en konsistent kopi av alle databaser (meldinger, kontakter, posisjoner, APRS). Kopien tas mens GuToChat kjører.

Ingen av kopiene inneholder nøkler, passkoder, passord eller bryterfiler for iGate og kartpublisering. Kartfilene listes opp, men kopieres ikke. Kopien lages av den registrerte brukeren og kan bare leses av den brukeren (0600). En eksisterende fil blir aldri overskrevet. Hver kopi får en `.SHA256`-fil ved siden av seg.

Kontroller en kopi (uten sudo):

```bash
/usr/bin/python3 -I /usr/lib/gutochat/backup.py check /media/<bruker>/<pinne>/gutochat-base-full-<tid>.zip
```

Den fulle kopien inneholder private meldinger og posisjoner. Oppbevar den trygt.

## Legge tilbake en full kopi (for hånd)

GuToChat legger ikke tilbake kopier av seg selv. Etter et ødelagt SD-kort:

1. Installer pakken og sett opp rollen med samme bruker (`admin.py setup …`).
2. Stopp rollen: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py deactivate base`.
3. Pakk ut `data/` fra kopien til `/var/lib/gutochat/data/base/`, med den registrerte brukeren som eier og 0600 på filene. Bruk filene i `config/` bare som oppslag; registrer radioer, stasjon og sammenkobling på nytt med `admin.py`. Verdiene for `admin.py register-radio` (USB-ID, rute, navn, bånd, port og kanal) står i `config/registry.json` og `config/module_registration.json`. Legg aldri disse filene eller `config/installation.json` tilbake: de hører til det gamle kortet, og `admin.py` nekter da å starte rollen.
4. Gjenoppta: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py resume base`.
5. Slå på iGate og kartpublisering igjen. Passkoden, MQTT-innloggingen og nøklene for sammenkoblingen skrives inn på nytt.

En rolle som er lagt tilbake, er eldre enn den andre rollen. Meldinger som lå i utboksen da kopien ble tatt, kan bli sendt igjen. Mottakeren kaster meldinger den allerede har, og signerte kontrollmeldinger som er eldre enn 5 minutter avvises.

## Strømbrudd

GuToChat starter igjen av seg selv når strømmen kommer tilbake. Meldinger som ikke var kvittert, ligger i utboksen og sendes på nytt. Mottakeren lagrer en melding bare én gang, selv om den kommer to ganger. Det trengs ingen egen handling. Kontroller Systemstatus og «Drift og kø» etterpå.

## Deaktiver eller fjern programmet

«Deaktiver oppsett» stopper den valgte rollen og beholder dens innstillinger og data. «Gjenoppta oppsett» tar den i bruk igjen. Avinstallasjon av programmet er en annen handling:

```bash
sudo apt-get remove gutochat
```

Fjerning stopper tjenestene og beholder innstillinger og data, også med `purge`. Ikke slett datamapper manuelt, og ikke bruk purge, autoremove eller blind nedgradering som standard feilretting.

Prøvd på Raspberry Pi 5: `apt-get remove gutochat` stoppet tjenestene og lot `/etc/gutochat` og `/var/lib/gutochat` ligge. «Installer nytt oppsett» nekter da (`EXISTING_INSTALLATION_REVIEW_REQUIRED`), så ingenting overskrives. Vil du starte helt på nytt, flytter du begge mappene til side (ikke slett dem) og installerer og setter opp på nytt; det er prøvd. Å installere igjen og gjenoppta det gamle oppsettet etter `remove`, og `purge`, er ikke prøvd for seg.

Innstillinger: `/etc/gutochat/`. Rolledata: `/var/lib/gutochat/data/base/` og `/var/lib/gutochat/data/field/`. Disse kan inneholde privat informasjon og skal ikke legges i en offentlig GitHub-feilmelding eller kildepakke.
