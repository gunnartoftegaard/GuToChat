# Installere GuToChat 2.6.0

Gjelder GuToChat 2.6.0 med driver 4. Har du preview-pakken (`gutochat-preview`) installert, følg [oppgraderingen](DRIFT_OG_OPPGRADERING.md) i stedet. Kjører maskinen den eldre driften fra hjemmemappen (`~/lorachat-v2`), følg [flyttingen fra den eldre driften](DRIFT_OG_OPPGRADERING.md#flytte-fra-den-eldre-driften).

Installasjonen er prøvd fra ny på Raspberry Pi 5 (4 GB) og Raspberry Pi 3 Model B+, med en annen bruker enn utvikleren og oppsettet laget med `admin.py setup` i Terminal.

## Det du trenger

Prøvd på Raspberry Pi 5 og Raspberry Pi 3 Model B+ med 64-bit Debian 13, Python 3.13, systemd og et lokalt skrivebord (Wayland på Pi 5, X11 på Pi 3). Bruk en vanlig brukerkonto med adgang til administratorbekreftelse. Andre Raspberry Pi-modeller, 32-bit og øvrige operativsystemer er ikke prøvd. Pakken tillater også Ubuntu 24.04, men denne rapporten fastsetter ikke samme maskinvareaksept der.

Du trenger ingen Waveshare-, Meshtastic- eller RTL-SDR-enhet for å installere og åpne grunnoppsettet. Uten radioadapter har oppsettet ingen radiomeldingsvei. Du kan installere Base, Field eller begge; de har separate innstillinger og data. Base/Field-rollen er ikke et krav om en bestemt radiomodell.

## Installer grunnpakken

Bruk bare pakker med kontrollsummer fra den samme utgivelsen. Åpne Terminal i mappen der den kontrollerte pakken ligger, og kjør:

```bash
sudo apt-get --no-remove install ./gutochat_2.6.0_all.deb
```

Bruk filnavnet fra utgivelsen. Skriv ditt eget administratorpassord lokalt. Pakkebehandleren kan hente oppførte systemavhengigheter fra operativsystemets pakkekilder. Avbryt og undersøk hvis den foreslår uventet fjerning eller andre store endringer. Ikke kopier interne testhjelpere eller driftsdatabaser til en ny installasjon.

## Opprett et oppsett

Åpne «GuToChat Oppsett» fra programmenyen. Alternativt kjører du dette på maskinens eget skrivebord, uten sudo:

```bash
/usr/bin/python3 -I /usr/lib/gutochat/setup_ui.py
```

Velg Norsk eller English og Base eller Field. Velg «Installer nytt oppsett» / «Install new setup», kontroller rollen i dialogen og bekreft lokalt. Vent på «Handlingen er fullført» / «The operation is complete». Du må deretter lukke veiviseren selv. Gjenta for den andre rollen bare hvis du ønsker den.

### Region (EU868 eller US915)

Regionen velges i veiviseren når oppsettet installeres, og den gjelder for rollen. Velg samme region på Base og Field. Et oppsett uten valgt region, også alle oppsett fra før 2.5.8, er EU868.

- **EU868** (Europa og Norge): det private radiosambandet bruker 868 MHz eller 433 MHz, og radioene kan registreres på 868 og 433. Grensen for sendetid er 1 %, og kvoteboksen på Base holder synkroniseringen innenfor den.
- **US915** (USA): det private radiosambandet bruker 915 MHz (902–927 MHz), og radioene kan registreres på 915. GuToChat setter ingen fast grense for sendetid; kvoteboksen viser bare forbruket. En Meshtastic-radio på 915 må ha Meshtastic-regionen `US`.
- **433 MHz i USA** er bare for radioamatører med lisens, og kryptert trafikk er ikke tillatt der (Part 97). Det private radiosambandet er kryptert og bør derfor ikke brukes på 433 MHz i USA. GuToChat godtar 433 i US915, men viser en advarsel.
- 915 MHz er ikke prøvd med ekte radio ennå. Du har selv ansvaret for å følge reglene der radioene brukes.

I Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py setup base nb <bruker> --region US915`. Vis regionen med `admin.py region base`. Bytt senere med `admin.py region base US915`; kommandoen nekter hvis det private radiosambandet eller en registrert radio ligger utenfor den nye regionen, så endre dem først. En kopi av den forrige regionen lagres i `/var/lib/gutochat/broker/<rolle>/backups/`.

Et eksisterende oppsett skal ikke overskrives med «Installer nytt oppsett». Bruk «Gjenoppta oppsett» etter en kontrollert oppgradering eller reinstallasjon. Se [oppgradering og avinstallasjon](DRIFT_OG_OPPGRADERING.md).

Mens den eldre driften (`lorad-v2`, `meshbridge-v2` …) kjører, lagres et nytt oppsett uten å startes (`INSTALLED_NOT_STARTED`, `LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST`), og «Gjenoppta oppsett» nekter. Stopp den eldre driften først, som beskrevet i [flyttingen](DRIFT_OG_OPPGRADERING.md#flytte-fra-den-eldre-driften).

## Åpne og kontroller

Åpne Base eller Field fra programmenyen. Alternativ:

```bash
/usr/bin/python3 -I /usr/lib/gutochat/gui_entry.py base
```

Bytt siste ord til `field` for Field. GUI-en skal kjøres som vanlig bruker. Kontroller Systemstatus og fanen «Oppsett og enheter» / «Setup and devices». Tjenestene og GUI-vinduene er forskjellige: tjenestene starter når maskinen starter, GUI-en når du logger inn.

### Åpne ved innlogging

Et nytt oppsett åpner GUI-en av seg selv når brukeren som ble valgt ved installasjonen logger inn (på skjermen eller med fjernskrivebord). Andre brukere får ingenting, og et vindu som allerede er åpent gir ingen ny melding. GUI-en venter til kjernen svarer, i opptil 2 minutter. Slå av eller på slik:

```bash
sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py autostart base off
```

Bytt `base` med `field`, og `off` med `on`. Et oppsett fra før 2.5.0 må slås på med `on`. Automatisk innlogging ved oppstart er en innstilling i operativsystemet (raspi-config), ikke i GuToChat.

## Valgfri Meshtastic-radio

Den medfølgende driveren er for arm64 og Python 3.13. Installer den bare når denne kombinasjonen passer:

```bash
sudo apt-get --no-remove install ./gutochat-driver-r4.deb
```

Den fysiske radioaksepten gjelder én Heltec V3 på Base, med allerede kontrollert 433-MHz-oppsett, og en T433 som motpart. Registrering og valg i GuToChat er ikke firmwareinstallasjon eller automatisk konfigurering av radioens region, kanal, antenne eller effekt. Kontroller dette separat før bruk. Ingen 868-/433-innstillinger skal kopieres mellom ulike bånd uten egen kontroll.

Bruk radioens stabile USB-identitet i radioveiviseren («GuToChat Radiomoduler») og «Oppsett og enheter». Registrer radioen, velg den, lagre raden, kontroller installasjonen og bruk oppsettet gjennom den bekreftede handlingen som lukker GUI-en. Verifiser deretter mottakskvittering og svar. Ikke la en annen klient overta Base-radioens forbindelse samtidig.

**Flere radioer.** Registrer én radio om gangen. Veiviseren viser radioene som allerede er registrert, foreslår neste rute-ID og API-port, og tilbyr bare USB-radioer som ikke er registrert. Når du legger til en radio, må alle radioene som allerede er registrert, være tilkoblet og uendret. Radioer med eget USB-serienummer kjennes igjen på serienummeret. Flere radioer med samme serienummer (for eksempel CP2102 med `0001`) kjennes igjen på USB-porten de står i, og må stå i samme port. Flyttes en slik radio til en annen port, starter ikke adapteren («REGISTERED_USB_CHANGED»). Sett den tilbake, eller fjern den og registrer den på nytt.

For å fjerne en radio: velg den bort i «Oppsett og enheter» og bruk oppsettet, åpne veiviseren, velg radioen i listen og trykk «Fjern valgt radio». Bare radioens egne filer fjernes, og radioen selv endres ikke. I Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py unregister-radio base <rute-ID>`.

Automatisk X433-tilkobling etter omstart er fortsatt uavklart. Se [kjente begrensninger](VERSJONSNOTATER.md). Field-lokal radio og kartpublisering har ikke fått samme installasjonsaksept i denne utgaven. APRS-mottak er beskrevet [nedenfor](#aprs-mottak-base-og-aprs-til-field).

## Valgfri MeshCore-radio

MeshCore er en annen type LoRa-radio enn Meshtastic. GuToChat bruker fastvaren «Companion USB» over USB-kabel. Flash radioen og still inn frekvens, forhåndsinnstilling, navn og kanaler med MeshCores egne verktøy før du registrerer den. GuToChat endrer ingen innstillinger på radioen.

Driverpakken er for arm64 og Python 3.13. På GitHub har filnavnet «.» der versjonen har «~»; innholdet er det samme. Installer den før radioen registreres:

```bash
sudo apt-get --no-remove install ./gutochat-meshcore-driver_2.3.25.gutochat20261226.1_arm64.deb
```

Registrer radioen i veiviseren («GuToChat Radiomoduler») på samme måte som en Meshtastic-radio, men velg radiotypen «MeshCore (USB, Companion)». Kanalindeksen er kanalen GuToChat sender på når du skriver til alle; 0 er den offentlige kanalen «Public». I Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py register-radio --kind meshcore_usb base <USB-ID> <rute-ID> <navn> 868 <API-port> <kanal>`. Velg radioen i «Oppsett og enheter» (kolonnen Type viser MeshCore) og bruk oppsettet.

I vinduet er MeshCore et eget nett. Kontaktene radioen kjenner, vises som mottakere. En ny kontakt kommer med når den har sendt en kunngjøring (advert). Du kan sende til kanalen eller direkte til en kontakt. En direktemelding får «Bekreftet av mottakernode» når mottakeren kvitterer; kanalmeldinger har ingen kvittering. En melding kan være opptil 133 byte. På kanalen trekkes radioens navn og «: » fra. Det må gå 5 sekunder mellom meldinger.

En kontakt som har posisjon i kunngjøringen sin, vises på kartet. MeshCore-posisjoner holdes lokalt: de publiseres ikke og sendes ikke til Field. MeshCore-meldinger videresendes ikke mellom Base og Field, og MeshCore brukes ikke som klokkekilde.

## Privat radiosamband (Waveshare LoRa-HAT)

Base og Field kan snakke direkte med hverandre over en Waveshare SX1262 LoRa-HAT (868 MHz eller 433 MHz) på GPIO-kontakten. Begge stasjonene trenger hver sin HAT.

Prøvd på to Raspberry Pi 3 Model B+ med Waveshare SX1262 868 MHz-HAT (868,125 MHz): meldinger begge veier med kvittering (ACK) på første forsøk, synkronisering fra Base til Field, strømbrudd på begge og en natt uten feil. 433 MHz-utgaven av HAT-en er ikke prøvd med 2.5.0.

Klargjør maskinen én gang. Pakken endrer ikke oppstartsoppsettet selv:

1. Kjør `sudo raspi-config`, velg «Interface Options» → «Serial Port». Svar **Nei** på innlogging over serieport og **Ja** på serieportens maskinvare.
2. Bare Raspberry Pi 5: legg linja `dtparam=uart0=on` til i `/boot/firmware/config.txt`.
3. Start maskinen på nytt. `ls -l /dev/serial0` skal da peke på `ttyS0` (Pi 3) eller `ttyAMA0` (Pi 4 og 5).

Slå så på radioen for hver rolle:

1. Lukk GuToChat-vinduet for rollen.
2. Åpne «GuToChat Oppsett», velg rolle, og fyll inn frekvens, sendeeffekt og lufthastighet under «Privat radiosamband». Frekvenslisten følger regionen. Standard er 868 MHz (915 MHz i US915), 13 dBm og 2400 bit/s. Base og Field må ha samme frekvens og lufthastighet.
3. Velg «Slå på privat radio» og bekreft. Rollens tjenester stoppes og startes igjen. Base får adresse 1 og Field adresse 2.
4. Åpne GuToChat og kontroller at Systemstatus viser radioen som tilkoblet.

Alternativt i Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py private-radio base on --frequency 868 --power 13 --air-speed 2400` (bytt `base` med `field`, og `on` med `off` for å slå av). Før endringen kontrolleres maskinen; feiler oppstarten, legges det forrige oppsettet tilbake. En kopi av det forrige oppsettet lagres i `/var/lib/gutochat/broker/<rolle>/backups/`.

Avkrysningen «Privat radiosamband» i fanen «Oppsett og enheter» viser om radioen er på. Selve endringen gjøres i «GuToChat Oppsett», fordi den krever administratorbekreftelse.

## Klokke

Øverst i fanen «Oppsett og enheter» viser boksen «Klokke» systemtiden, hvor klokken fikk tiden fra (nett/NTP, satt for hånd, maskinvareklokke eller lagret tid fra forrige avslutning), når GuToChat sist satte den, og om maskinen har maskinvareklokke. Klokken brukes til å godkjenne signerte meldinger.

«Sett klokke…» er for når klokken er feil og verken nett eller den andre stasjonen kan rette den. Klokken kan bare flyttes fremover, minst ett minutt og høyst 30 dager, og bare når NTP ikke er synkronisert. Hver endring bekreftes, og over 24 timer bekreftes den to ganger. Administratorpassordet kreves. Ingen tjenester startes på nytt.

Det samme kan gjøres i Terminal: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py clock-set --epoch <sekunder siden 1970>` (for eksempel `--epoch $(date -d '2026-12-24 12:00' +%s)`).

## Klokke fra GPS (Base)

Base kan rette klokken selv fra GPS-tiden i posisjonene fra dine egne Meshtastic-sporere, mottatt direkte på Base sine Meshtastic-radioer. Det skjer bare når NTP ikke er synkronisert, bare fremover (minst ett minutt, høyst 30 dager), og bare når to ulike radioer har mottatt hver sin sporer med intern GPS og minst fire satellitter og tidene stemmer innen ett minutt. Fordi hvem som helst kan sende en posisjon på en delt kanal, er én posisjon aldri nok.

Slå det på med listen over sporerne, én `--tracker '<radio>=<node-ID>'` per sporer (med enkle anførselstegn, ellers leser skallet `!` som historikk), minst to ulike radioer (radioene må være registrert med modulveiviseren):

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py gps-clock base --tracker 'mesh868=!a1b2c3d4' --tracker 'mesh433=!e5f6a7b8'`

Slå det av med `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py gps-clock base --off`. Ingen tjenester startes på nytt. Når klokken er satt fra GPS, viser boksen «Klokke» det som kilde.

## Stasjon og kallesignal

Øverst i fanen «Oppsett og enheter» i GuToChat ligger boksen «Stasjon og kallesignal».

- **Base:** kallesignal (uten SSID, f.eks. LA1ABC), iGate-SSID (forslag 10), APRS-IS-server og port, og stasjonens posisjon (breddegrad, lengdegrad og radius i km) for APRS-mottaket fra APRS-IS. Posisjonen kan stå tom.
- **Field:** kallesignal og APRS-IS-innlogging (kallesignalet, eventuelt med -SSID; bare mottak, uten passkode).

«Kontroller» sjekker verdiene. «Lagre og ta i bruk» (Base) eller «Lagre» (Field) ber om bekreftelse og administratorpassord, stopper rollens tjenester, lagrer i `/etc/gutochat/<rolle>/config.json` og starter tjenestene igjen. Radioen er borte noen sekunder. Hvis oppstarten feiler, legges det forrige oppsettet tilbake. En kopi av det forrige oppsettet ligger i `/var/lib/gutochat/broker/<rolle>/backups/`.

Kallesignalet brukes som KALLESIGNAL i nødmeldingsmalene med en gang.

Det samme kan gjøres i Terminal, for eksempel `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py station base --callsign LA1ABC --igate-ssid 10 --server euro.aprs2.net --port 14580 --latitude 59.9 --longitude 10.7 --radius-km 200` eller `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py station field --callsign LA1ABC --login LA1ABC-7`.

## APRS-mottak (Base) og APRS til Field

Base kan ta imot APRS på tre måter, hver med sin bryter. Alle er av fra start, og de virker uavhengig av hverandre. GuToChat sender aldri noe over radio.

**Fra APRS-IS (internett).** Krever kallesignal og posisjon i «Stasjon og kallesignal». Slå på med ditt eget kallesignal, eventuelt med -SSID (bare mottak, uten passkode):

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py aprs-is base on LA1ABC-10`

Slå av med `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py aprs-is base off`.

**Over radio med en RTL-SDR (144,800 MHz).** Virker uten internett, og krever verken kallesignal eller posisjon.

1. Installer programmene fra Debian: `sudo apt install rtl-sdr direwolf`
2. Trekk RTL-SDR-pinnen ut og sett den inn igjen, slik at den får tilgangen som `rtl-sdr`-pakken gir.
3. Ha bare én RTL-SDR i maskinen, og slå på: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr base on`

Pinnen registreres slik den oppgir seg selv (USB-port, produsent og produkt). Flytter du den til en annen USB-port, slår du SDR av og på igjen. Mottakeren kjører som din bruker uten nett. Den tar pinnen fra Linux sin TV-driver hver gang den starter, og den kommer tilbake av seg selv etter at pinnen er trukket ut og satt inn igjen. Slå av med `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr base off`. Data slettes aldri.

**RTL-SDR Blog V4 og V4 Lite** hører ingenting med Debian sin driver. Da sier `sdr base on` fra med `"advice": "RTL_SDR_BLOG_DRIVER_NEEDED_FOR_V4"`. Installer RTL-SDR Blog sin driver som .deb-pakker etter leverandørens veiledning (rtl-sdr.com, «V4 Users Guide», avsnittet for Debian-baserte systemer), og hold dem så `apt upgrade` ikke bytter tilbake: `sudo apt-mark hold librtlsdr0 librtlsdr-dev rtl-sdr`. GuToChat bruker alltid systemets `rtl_fm`. RTL-SDR Blog V3 virker med Debian sin driver.

**Over radio med en LoRa APRS-radio (433,775 MHz).** Virker uten internett. Radioen er et LoRa-kort (for eksempel Heltec V3) med CA2RXU sin «LoRa APRS iGate»-fastvare, stilt inn med sending av (`lora.txActive` av) og KISS over USB på (`tnc.enableSerial`) i radioens eget nettoppsett. GuToChat åpner porten bare for lesing og sender aldri noe til radioen.

1. Sett radioen i Base med USB.
2. Slå på: `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py lora-aprs base on`

Kommandoen velger den ene serielle USB-enheten som ikke er en registrert Meshtastic- eller MeshCore-radio, og registrerer den slik den oppgir seg selv (USB-port, produsent og produkt). Står flere ledige enheter i, oppgir du USB-porten, for eksempel `… lora-aprs base on 1-1.3.1` (portene står i `/sys/bus/usb/devices`). Mottakeren kjører som din bruker uten nett, og den venter på radioen hvis den ikke står i. Hørte pakker lagres som LoRa APRS og vises på kartet på Base. Systemstatus på Base viser raden «LoRa APRS (Base)». Slå av med `… lora-aprs base off`.

**iGate: send pakker hørt over radio videre til APRS-IS.** Base kan være en iGate for mottak. Pakker som SDR-en har hørt over radio, sendes videre til APRS-IS med stasjonens kallesignal og iGate-SSID fra «Stasjon og kallesignal» (forslag 10). Pakker fra APRS-IS sendes aldri tilbake, og GuToChat sender aldri noe over radio. iGate krever at både APRS-IS og SDR er på, og din egen APRS-IS-passkode for kallesignalet:

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py igate base on`

Første gang spør kommandoen etter passkoden uten å vise den. Den sjekkes mot kallesignalet ditt før noe lagres, og lagres i fila `/etc/gutochat/base/aprs-is-passcode`, som bare root kan lese. Den gis aldri som argument, og den vises eller logges aldri. Har du byttet kallesignal, bruker du `… igate base on --new-passcode`. Slå av med `… igate base off`; passkoden beholdes. `… igate base forget` (når iGate er av) sletter passkoden. Slå av iGate før du slår av APRS-IS eller SDR. GuToChat Base viser om iGate er på eller av under Systemstatus.

**Direwolf for iGate:** iGate godtar bare pakker dekodet av Debian sin `direwolf` 1.7.x, uendret siden installasjonen (sjekket mot Debian sine egne sjekksummer), og GuToChat sin egen direwolf-konfigurasjon. Det virker på alle maskintyper og etter sikkerhetsoppdateringer fra Debian.

**Kartpublisering: Base sin egen Meshtastic-node på et MQTT-kart.** Base kan sende sin egen Meshtastic-node videre til et MQTT-kart, for eksempel et regionalt Meshtastic-kart. Det som sendes, er bare det noden selv ville lastet opp: egen posisjon og kartrapport. Andre noder sendes aldri. Først stiller du inn noden i Meshtastic: MQTT på, «Proxy to client» på, og kartrapport hvis du vil være på kartet. GuToChat endrer aldri innstillinger på radioen. Så slår du på med ruta til radioen (navnet fra `register-radio`) og megler, port og rotemne for kartet du vil bruke:

`sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py map-pub base on <rute> <megler> <port> <rotemne>`

Kommandoen leser node-ID-en fra radioen og sjekker at MQTT og «Proxy to client» er på. Første gang spør den etter MQTT-brukernavn og -passord fra den som driver megleren; passordet vises ikke. De lagres i `/etc/gutochat/base/map-pub-credentials.json`, som bare root kan lese, og gis aldri som argument. Slå av med `… map-pub base off`; innloggingen beholdes. `… map-pub base forget` (når kartpublisering er av) sletter innlogging og oppsett. Nytt brukernavn eller passord: `… map-pub base on … --new-login`. GuToChat Base viser om kartpublisering er på eller av under Systemstatus, og Field ser det samme.

**Merk:** forbindelsen til megleren er vanlig MQTT uten kryptering, slik regionale Meshtastic-meglere ofte bruker port 1883. Brukernavn og passord går da ukryptert over nettet. Bruk en egen innlogging for kartet, ikke et passord du bruker andre steder.

**APRS til Field.** Med paritet på (se «Privat radiosamband») ber Field Base om APRS-stasjonene over LoRa, og Base svarer bare med stasjoner hørt over radio, aldri fra APRS-IS. Field lagrer dem i `/var/lib/gutochat/data/field/`. Slå det av på Field med `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py sdr field off` og på igjen med `… sdr field on`. Åpne GuToChat Field på nytt etterpå. Fra 2.6.0 spør Field hvert 15. minutt, og bare når Base har noe nytt. Velg et annet intervall med `… sdr field on --interval 300` (5 min), `900` (15 min) eller `1800` (30 min). Med `… sdr field on --lora off` får Field bare VHF APRS, ikke LoRa APRS. Det sparer mest sendetid der det er mye LoRa APRS. Valgene huskes til de endres.

## Offline-kart (MBTiles)

GuToChat har ingen kart med i pakken. «Kart - Offline» viser rasterkart du legger inn selv, i MBTiles-format. Kartet leses bare lokalt, og ingenting lastes ned.

**Krav til kartfilen.** Filen må hete `*.mbtiles` og ha PNG-ruter. Metadata må ha `name`, `format` (png), `attribution`, `bounds` (vest,sør,øst,nord) og `minzoom`/`maxzoom` (0–18). Frivillig er `gutochat_type` (overview, region eller mission) og `gutochat_priority`, som styrer automatisk valg når flere kart dekker samme sted. Mangler noe, avvises filen med en forklaring.

**Kildehenvisning og lisens.** Teksten i `attribution` vises under kartet. Kart laget av OpenStreetMap-data skal ha «© OpenStreetMap contributors» og følger lisensen ODbL. Bruk bare kart du har lov til å bruke, og del dem bare hvis lisensen tillater det.

**Legg inn et kart.** Åpne «Kart - Offline», trykk **Installer MBTiles…**, velg filen og bekreft. Filen kopieres og kontrolleres før den tas i bruk, til `/var/lib/gutochat/data/base/maps/` (eller `…/field/maps/`). Det trengs ikke sudo. Et kart med samme filnavn overskrives aldri. Sørg for minst like mye ledig plass som kartfilen er stor.

**Velg kart og utsnitt.** Velg kartet i lista «Offline-kart», eller la «Automatisk» velge etter dekning og prioritet. Under «Offline viewport» setter du senter (breddegrad og lengdegrad) og zoom, eller trykker «Sentrer på lokale data». Én kartbit vises om gangen. Posisjoner utenfor den viste kartbiten tegnes ikke på kartet, men står fortsatt i tabellene.

**Fjern et kart.** GuToChat har ingen sletteknapp. Lukk vinduet og slett filen fra kartmappa.

## Databasekontroll

GuToChat kontrollerer databasen av seg selv omtrent 10 minutter etter hver
oppstart og deretter én gang i døgnet. Kontrollen bare leser, så meldinger
og ACK går som vanlig mens den kjører. Systemstatus viser «OK» når siste
kontroll var i orden, og «IKKE SJEKKET» før den første kontrollen har kjørt.
«KONTROLLER» betyr at en kontroll faktisk har kjørt og ikke svarte ok. Se da
[feilsøking](FEILSOKING.md). Under «Drift og kø» kan du når som helst velge
«Kjør databasevedlikehold» for en full kontroll. «Kjør selvtest» kontrollerer
forbindelser og erstatter ikke databasekontrollen.
