# Kandidat 20 – mindre radiotid ved posisjonssynk; oppgradering, ren installasjon og meldingsprøve bestått

Program `2.5.0~preview20261212.20b`; uendret valgfri driver
`2.7.9~gutochat20261024.4`. Utgivelsen er merket som en eksperimentell prøveutgave.

## Endringer

- Mindre radiotid når Field synkroniserer posisjoner med Base, med tre nye
  innstillinger i Field-oppsettet. Alle står av som standard. Uten dem oppfører
  Field seg som i kandidat 19, og Base svarer en eldre Field nøyaktig som før.
  - `position_sync_compact`: siste posisjoner og posisjonshistorikk sendes i et
    kompakt format. Det kompakte formatet brukes bare når det gir nøyaktig samme
    data og ikke er lengre enn det gamle; ellers sendes det gamle formatet.
  - `position_sync_latest_from_history` (krever `position_sync_compact`): Field
    henter historikk før siste posisjoner, og Base sender ikke en siste posisjon
    som Field allerede har fått som historikkpunkt.
  - `position_sync_skip_unchanged` (krever `position_sync_compact`): Field hopper
    over posisjonsforespørsler når Base ikke har noe nyere.
- Base må ha kandidat 20 før noen av innstillingene slås på hos Field. Mot en
  eldre Base stopper posisjonssynkroniseringen, men ingen data går tapt.
  Tilbakerulling: fjern innstillingene. Se `docs/no/KANDIDAT20.md`.
- Etter en uavhengig kodegjennomgang (20b): det kompakte formatet velges ikke
  lenger når det blir lengre enn det gamle. Uten rettingen kunne en post med
  uvanlig lange felt stoppe synkroniseringen av den ene posten.
- Kandidat 19-endringene er beholdt: ingen stasjonsidentitet i programfilene,
  ingen klokkehjelper og ingen statusforespørsler med etterslep i klokka.
  Driveren er uendret.

## Aksept 12. desember 2026

Raspberry Pi 5, Debian 13 arm64, Python 3.13.5, samme test-Pi som kandidat 19.
Alle prøvene er gjort med 20b.

- Oppgradering fra 19c til 20b: kontrollert sjekkpunkt før oppgraderingen. Alle
  259 installerte programfiler og alle dokumentfiler stemmer med pakken.
  Innstillinger, begge databaser og markørfiler er bevart, og ingen tabell har
  færre rader. Alle fem tjenester er aktive. Brukeren bekrefter at begge GUI-er
  åpnes og viser database OK.
- Meldingsprøve på 433 MHz: test-Base fikk mottakerkvittering etter 6 s og svar
  fra T433. Ingen melding ble sendt to ganger.
- Ren installasjon av Base og Field for en egen testkonto: kjernetjenestene
  kjører som denne kontoen, eierskap og tilganger er riktige, og innstillinger,
  tjenestefiler og data har ingen spor av den opprinnelige brukeren eller
  vertsnavnet.
- Avinstallasjon med `apt-get remove` beholder innstillinger og data.
  Reinstallasjon og «Gjenoppta» tar dem i bruk igjen. Det opprinnelige oppsettet
  ble deretter tatt tilbake og kontrollert på nytt.
- Test-Pi-en ble startet på nytt én gang mellom oppgraderingen og meldingsprøven.
  Tjenestene kom opp av seg selv, og Meshtastic-adapteren koblet til på første
  forsøk. Dette er én observasjon, ikke en akseptprøve.
- Isolerte prøver (`tools/check.py`, åtte serier) består, også en ny prøve av
  størrelsesvalget i det kompakte formatet. Mutasjoner av rettingen fanges.
  Utgivelsesskanneren finner ingen personlige verdier i kilden eller pakken.
- De to første innstillingene har vært i drift i referanseanlegget siden
  10. desember. `position_sync_skip_unchanged` er ikke prøvd i drift.

Ikke prøvd: innstillingene for posisjonssynk med pakken over radio (de står av på
test-Pi-en), GUI som annen bruker og native kompilering av biblioteker.

## Kjente begrensninger

- Ubetjent X433-tilkobling etter maskinomstart er ikke akseptprøvd. Ved den ene
  omstarten koblet adapteren til på første forsøk.
- Full installasjonsgjenoppretting av pakker, eierskap, tjenester og radiooppsett
  er ikke akseptert.
- Eldre APRS-iGate v1/v2-kømigrering har en urettet `evaluated_epoch`-indeksfeil.
  APRS/iGate og kartpublisering kan ikke settes opp gjennom pakken i denne
  utgaven, og valgfrie, ukonfigurerte APRS-moduler kan vises som degradert/ukjent.
- Rettingen for utdatert fjernstatus fra Base er med, men er ikke prøvd i pakken.
- Noen feildetaljer er engelske i norsk GUI; gamle kartrader kan vises etter
  ugyldige kartkoordinater.
- `apt-get purge` beholder også innstillinger og data. Data fjernes bare manuelt
  fra `/etc/gutochat-preview` og `/var/lib/gutochat-preview`.
- Andre radiokombinasjoner, 868, Waveshare, RTL-SDR/APRS og kartpublisering har
  ikke tilsvarende installasjonsaksept. Driveren krever arm64 og Python 3.13.
- Pakkene er ikke signert. Innholdet kan gjenskapes fra kildegrunnlaget; én byte
  i gzip-hodet avhenger av Python-versjonen, så sha256 for `.deb` kan avvike.

Referanseanlegget kjører egen installasjon og er ikke oppgradert med denne
pakken. Alle planspor beholdes; prøveutgaven fullfører ikke utviklingsplanen.

## Nedlasting

Last ned grunnpakken og SHA256SUMS nedenfor. Meshtastic-driveren er valgfri og krever arm64 og Python 3.13. Tilhørende kilde-/bygge-ZIP finnes i samme utgivelse. Kontroller sjekksummene før installasjon.

## Kandidat 19 / Candidate 19

# Kandidat 19 – oppgradering, ren installasjon og meldingsprøve bestått

Program `2.5.0~preview20261129.19c`; uendret valgfri driver
`2.7.9~gutochat20261024.4`. Utgivelsen er merket som en eksperimentell prøveutgave.

## Endringer

- Stasjonens identitet er tatt ut av programfilene. Kallesignal, iGate-SSID,
  APRS-IS-server, posisjon, node, MQTT-megler og rotemne står ikke lenger i koden.
  Stasjonsidentitet kan ikke settes opp i denne pakken; iGate og kartpublisering
  står derfor av med en tydelig grunn, og chat virker uten kallesignal.
- Programfilene inneholder ingen personlige kallesignaler, node-id-er, vertsnavn
  eller posisjoner. Eksempler i hjelpetekster bruker nøytrale verdier.
- Field: et statussvar fra Base som kommer etter at sekvensen er tidsavbrutt,
  oppdaterer nå lagret status og knappene for fjernstyring. Ventetiden er 90 s
  og kan justeres. Rader som avvises bare fordi et backup-lag er opptatt, prøves
  igjen i en begrenset tid; uten backup-laget er oppførselen som før.
- Etter en uavhengig kodegjennomgang godtar pakken ikke statusforespørsler med
  etterslep i klokka, kaller aldri en klokkehjelper og leser ikke kallesignal
  eller kartbinding fra en annen installasjon. En ugyldig portverdi gir en
  feilkode i stedet for et unntak.
- Fem ubrukte eldre kartpubliseringsfiler er fjernet i hver rolle.
- Kandidat 18-rettelsene for posisjonshistorikk, Field-synk og tidlige
  mottakerkvitteringer er beholdt. Driveren er uendret.

## Aksept 29. november 2026

Raspberry Pi 5, Debian 13 arm64, Python 3.13.5, samme test-Pi som kandidat 18.
Prøvene ble gjort i tre trinn: 19, deretter 19b med rettingene etter
kodegjennomgangen, og til slutt 19c, der bare dokumentasjonen er endret.
Programfilene i 19c er byte-like med 19b.

- Oppgradering fra 18docs1 til 19, fra 19 til 19b og fra 19b til 19c: kontrollert
  sjekkpunkt før hver oppgradering. Alle 289 installerte pakkefiler stemmer med
  pakken. Innstillinger, begge databaser og markørfiler er bevart, og ingen tabell
  har færre rader. Alle fem tjenester er aktive. Brukeren bekrefter at begge GUI-er
  åpnes og viser database OK med 19 og med 19b.
- Meldingsprøve på 433 MHz med 19 og med 19b: test-Base fikk mottakerkvittering
  etter 4–5 s og svar fra T433. Ingen melding ble sendt to ganger.
- Ren installasjon av Base og Field for en egen testkonto (med 19): kjernetjenestene
  kjører som denne kontoen, eierskap og tilganger er riktige, og innstillinger,
  tjenestefiler og data har ingen spor av den opprinnelige brukeren eller
  vertsnavnet.
- Avinstallasjon med `apt-get remove` (med 19) beholder innstillinger og data.
  Reinstallasjon og «Gjenoppta» tar dem i bruk igjen. Det opprinnelige oppsettet
  ble deretter tatt tilbake og kontrollert på nytt.
- Isolerte prøver (`tools/check.py`, sju serier) består for 19c. Egne prøver av
  rettingene i 19b (portverdier, statusforespørsler med gammel tid, klokkehjelper
  og identitetsstier) består, og mutasjoner av dem fanges. Utgivelsesskanneren
  finner ingen personlige verdier i kilden eller pakken.

Ikke prøvd: ren installasjon og avinstallasjon med 19b/19c, GUI som annen bruker,
fysisk Field-synkronisering, maskinomstart og native kompilering av biblioteker.

## Kjente begrensninger

- Ubetjent X433-tilkobling etter maskinomstart er uavklart. Etter tjenestestart
  kobler adapteren til ved første eller andre forsøk.
- Full installasjonsgjenoppretting av pakker, eierskap, tjenester og radiooppsett
  er ikke akseptert.
- Eldre APRS-iGate v1/v2-kømigrering har en urettet `evaluated_epoch`-indeksfeil.
  APRS/iGate og kartpublisering kan ikke settes opp gjennom pakken i denne
  utgaven, og valgfrie, ukonfigurerte APRS-moduler kan vises som degradert/ukjent.
- Rettingen for utdatert fjernstatus fra Base er med, men er ikke prøvd i pakken.
- Noen feildetaljer er engelske i norsk GUI; gamle kartrader kan vises etter
  ugyldige kartkoordinater.
- `apt-get purge` beholder også innstillinger og data. Data fjernes bare manuelt
  fra `/etc/gutochat-preview` og `/var/lib/gutochat-preview`.
- Andre radiokombinasjoner, 868, Waveshare, RTL-SDR/APRS og kartpublisering har
  ikke tilsvarende installasjonsaksept. Driveren krever arm64 og Python 3.13.
- Pakkene er ikke signert. Innholdet kan gjenskapes fra kildegrunnlaget; én byte
  i gzip-hodet avhenger av Python-versjonen, så sha256 for `.deb` kan avvike.

Referanseanlegget kjører egen installasjon og er ikke oppgradert med denne
pakken. Alle planspor beholdes; prøveutgaven fullfører ikke utviklingsplanen.

## Nedlasting

Publiser begge DEB-pakkene, tilhørende kilde-/bygge-ZIP og SHA256SUMS fra RELEASE_ASSETS.json samlet.

## Kandidat 18 / Candidate 18

# Kandidat 18 – oppgradering og meldingsprøve bestått

Program `2.5.0~preview20261024.18docs1`; uendret valgfri driver
`2.7.9~gutochat20261024.4`. Utgivelsen er merket som en eksperimentell prøveutgave.

## Endringer

- Tidligere rettelser for Base-oppstart, ugyldig lengdegrad og tidlige
  mottakerkvitteringer er beholdt.
- Kandidat17 serialiserer kontroll av Field-synkmarkør og lagring av siden.
- Kandidat18 legger til manglende nullable `ingested_epoch` før en indeks for
  eldre posisjonshistorikk opprettes. Initialiseringen serialiseres. Gamle verdier
  beholdes uten oppdiktede historiske innlesingstidspunkter.
- Norske og engelske veiledninger følger pakken. Driver4 har flere merknader;
  selve driverbibliotekene er uendret.

## Aksept 24. oktober 2026

Raspberry Pi5, Debian13 arm64, Python3.13.5:848 installerte pakkefiler kontrollert,
pakkebehandlerens kontroll uten feil. Innstillinger og begge databaser er bevart.
Begge kjernetjenester og X433-adapteren svarer. Brukeren bekrefter at begge GUI-er
åpnes, og at test-Base mottar mottakerkvittering og svar fra T433. Språkinnstillingene
NB/EN er beholdt. Dette var oppgradering, ikke nyinstallasjon av kandidat18,
fysisk Field-synkronisering eller en ny maskinomstartsprøve.

Isolerte prøver på Windows/Pi:18 installasjonskontrakter,10 ACK-tilfeller,5
lagertester,3 prøver av eldre posisjonsdatabaser,8 GUI/kjerne-tester,10 mesh-/
prosessavbruddstester og5 databasekonkurranse-/gjenopprettingsprøver. Dette er
avgrensede kontroller, ikke full sikkerhets- eller belastningsdekning. Native
biblioteker er ikke kompilert på nytt; generell installasjonsgjenoppretting er
ikke godkjent.

## Kjente begrensninger

- Ubetjent X433-gjentilkobling etter omstart er uavklart; ekstra prøve er utsatt.
- Full installasjonsgjenoppretting av pakker, eierskap, tjenester og radiooppsett
  er ikke akseptert. Syntetisk databasegjenoppretting består, men er snevrere.
- Eldre APRS-iGate v1/v2-kømigrering har en urettet `evaluated_epoch`-indeksfeil.
  APRS-oppgraderinger er utenfor prøveutgavens støttede installasjonsomfang.
- Valgfrie, ukonfigurerte APRS-moduler kan vises med degradert/ukjent status.
- Fjernstatus fra Base kan vises PÅ/ON med utdaterte detaljer på drifts-Field.
- Noen feildetaljer er engelske i norsk GUI; gamle kartrader kan vises etter
  ugyldige kartkoordinater.
- Andre radiokombinasjoner,868,Waveshare,RTL-SDR/APRS og kartpublisering har ikke
  tilsvarende installasjonsaksept her. Driveren krever arm64 og Python3.13.
  Andre Pi-modeller og32-bit-systemer er ikke akseptert gjennom prøven.

Driftsmaskinene er ikke oppgradert. Alle35 planspor beholdes; prøveutgaven
fullfører ikke utviklingsplanen. Øvrige store kontroll-/kodeområder er ikke
fremstilt som uttømmende revidert.
