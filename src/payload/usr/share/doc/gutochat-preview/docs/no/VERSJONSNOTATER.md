# Kandidat 20 – klargjort, ikke installert

Program: 2.5.0~preview20261212.20b. Uendret driver4.

Etter en uavhengig kodegjennomgang (20b): det kompakte formatet brukes bare når
det ikke er lengre enn det gamle. En post som kunne sendes før, kan derfor
fortsatt sendes.

Mindre radiotid når Field synkroniserer posisjoner med Base. Endringene er
bakoverkompatible og står av som standard. Uten flaggene under oppfører Field
seg som i kandidat 19, og Base svarer en eldre Field nøyaktig som før.

- `position_sync_compact`: Field ber om siste posisjoner og posisjonshistorikk
  i et kompakt format, og Base svarer kompakt. Det kompakte formatet brukes bare
  når det gir nøyaktig samme data og ikke er lengre enn det gamle; ellers sendes
  det gamle formatet.
- `position_sync_latest_from_history` (krever `position_sync_compact`): Field
  henter historikk før siste posisjoner. Base sender da ikke en siste posisjon
  som Field allerede har fått som historikkpunkt.
- `position_sync_skip_unchanged` (krever `position_sync_compact`): Field hopper
  over posisjonsforespørsler når Base ikke har noe nyere. Dette flagget er ikke
  prøvd i drift.

Flaggene settes til `true` i Field-oppsettet
(`/etc/gutochat-preview/field/config.json`, eies av root) og virker neste gang
Field-vinduet starter. Base må ha kandidat 20 før noen av flaggene slås på hos
Field. Mot en eldre Base stopper posisjonssynkroniseringen, men ingen data går
tapt. Tilbakerulling: fjern flaggene.

Endringene i kandidat 19 gjelder fortsatt: pakken kaller aldri en
klokkehjelper, godtar ikke statusforespørsler med etterslep i klokka og har
ingen stasjonsidentitet i programfilene. iGate og kartpublisering står av, og
chat virker uten kallesignal.

APRS/iGate, kartpublisering, 868, Waveshare og SDR har fortsatt ikke
installasjonsaksept; APRS-inngangene peker på en avslått mappe. Stasjonsfeltet
fra referanseanlegget er ikke med, fordi pakkens oppsett eies av root.

Syntetiske prøver består lokalt. Ingen installasjons-, oppgraderings- eller
radioprøve er gjort med denne kandidaten ennå. Pakken er ikke signert.
Offentlig publisering avventer.

## Kandidat 19 / Candidate 19

# Kandidat 19 – klargjort, ikke installert

Program: 2.5.0~preview20261129.19c. Uendret driver4.

Etter en uavhengig kodegjennomgang: pakken godtar ikke statusforespørsler
med etterslep i klokka, kaller aldri en klokkehjelper og leser ikke kallesignal eller
kartbinding fra en annen installasjon. En ugyldig portverdi gir nå en feilkode i
stedet for et unntak.

Stasjonens identitet er tatt ut av programfilene. Kallesignal, iGate-SSID,
APRS-IS-server, posisjon, node, MQTT-megler og rotemne står ikke lenger i koden.
Stasjonsidentitet kan ikke settes opp i denne pakken; iGate og kartpublisering
står derfor av med en tydelig grunn, og chat virker uten kallesignal. Programfilene inneholder ingen personlige kallesignaler,
node-id-er, vertsnavn eller posisjoner.

Field: et statussvar fra Base som kommer etter at sekvensen er tidsavbrutt,
oppdaterer nå lagret status og knappene for fjernstyring. Ventetiden er 90 s og
kan justeres. Rader som avvises bare fordi et backup-lag er opptatt, prøves igjen
i en begrenset tid. Uten backup-laget er oppførselen som før.

Fem ubrukte eldre kartpubliseringsfiler er fjernet i hver rolle.

APRS/iGate, kartpublisering, 868, Waveshare og SDR har fortsatt ikke
installasjonsaksept; APRS-inngangene peker på en avslått mappe. Stasjonsfeltet
fra referanseanlegget er ikke med, fordi pakkens oppsett eies av root.

Syntetiske prøver består lokalt. Ingen installasjons-, oppgraderings- eller
radioprøve er gjort med denne kandidaten ennå. Pakken er ikke signert.
Offentlig publisering avventer.

## Kandidat 18 / Candidate 18

# Kandidat 18 – klargjort, ikke installert

Program: 2.5.0~preview20261024.18docs1. Uendret driver4.
Posisjonshistorikk fra eldre utgaver får den manglende nullable ingested_epoch-
kolonnen før indeksoppretting. Oppstartene serialiseres under migreringen.
Gamle verdier bevares; tidligere punkter får ingen oppdiktet innlesingstid.
Tre isolerte migrasjons-/databevaringsprøver på begge roller består lokalt og
på Pi. Kandidat17 er fortsatt den installerte, GUI-aksepterte testutgaven.

Norsk/engelsk GitHub-dokumentasjon er nå også inkludert i program­pakken.
Binærpakkene, kildegrunnlaget og den lokale GitHub-kladden er versjonssamordnet.
Ingen ny installasjons-, fysisk radio-/synk- eller omstartsprøve påstås.

Eldre APRS-iGate-køer med v1/v2-tabeller har et separat bekreftet migrasjonsproblem
med evaluated_epoch-indeksen. Denne modulen har ikke samme installasjonsstøtte
som grunnprogrammet/den ene testede 433-adapteren; APRS-oppgradering godkjennes
ikke i denne kandidaten. Ingen driftsdatabase er undersøkt eller endret av prøven.
Åpne kodegjennomgangs- og driftskrav beholdes. Offentlig publisering avventer.


## Kandidat 17 / Candidate 17

# Versjonsnotater – kandidat 17

Program: `2.5.0~preview20261024.17sync1`. Valgfri driver: `2.7.9~gutochat20261024.4`.
Dette er en kladd for en avgrenset prøveutgave. Ingen offentlig utgivelse er opprettet.

- Kandidat 15 rettet behandling av ikke-endelige og svært store lengdegrader.
- Kandidat 16 rettet tap av svært tidlige mottakskvitteringer i begge roller.
- Kandidat 17 serialiserer Field sin cursor-kontroll og lagring av meldingssynkronisering.
- Driver 4 inneholder de supplerende lisensvedleggene. Bibliotekene er uendret fra driver 3.
- Den tidligere Base-oppstartsrettelsen er bevart; Base og Field beholder separate lagringsvarianter.

Test-Pi: Raspberry Pi 5, Debian 13 aarch64, Python 3.13.5. Kandidat 17 er installert;
839 pakkefiler og bevaring av innstillinger/data er kontrollert. Begge GUI-er åpnes,
Base på norsk og Field på engelsk, og begge viser database OK etter full kontroll.
18 installasjonskontrakter, fem lagringsprøver og ti kvitteringskontroller består
lokalt og isolert på Pi. Kvittering/svar med X433/T433 ble fysisk bekreftet i kandidat 16.
Det er ikke en påstått ny radiomeldings-, fysisk Field-synk- eller omstartsprøve i 17.

## Kjente begrensninger

- Ubetjent X433-tilkobling etter omstart er uavklart. Ny omstartsprøve er utsatt etter brukerens ønske.
- Periodisk SQLite-konkurranse, full restart/replay og operativ gjenoppretting er ikke sluttgodkjent.
- Valgfrie testmoduler som ikke er konfigurert kan vise DEGRADED/ukjent i stedet for AV/ikke konfigurert.
- På drifts-Field kom Base-statusene frem som ON etter oppdatering, men ble fortsatt merket utdaterte. Årsaken er ikke fastslått.
- Noen feildetaljer er på engelsk i norsk GUI; karttabellen kan beholde gamle rader etter ugyldig viewport.
- Flere radiokombinasjoner, 868, Waveshare, SDR/APRS og kartpublisering har ikke samme akseptgrunnlag i denne installasjonspakken.

De kjørende driftsmaskinene er egne installasjoner. Ny funksjonalitet på test-Pi
innebærer ikke at driftsmaskinene er oppgradert. Alle 35 planspor og den bevarte
utviklingshistorien videreføres; prøveutgaven gjør ikke hele utviklingsplanen ferdig.
