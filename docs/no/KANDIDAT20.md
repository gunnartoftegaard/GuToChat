# Kandidat 20 – prøvd på testplattformen

Program: `2.5.0~preview20261212.20b.` Uendret driver4.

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

Oppgradering fra 19c, ren installasjon, avinstallasjon og meldingsprøven på
433 MHz er bestått med 20b, som beskrevet i [versjonsnotatene](VERSJONSNOTATER.md).
Innstillingene for posisjonssynk er ikke prøvd med pakken over radio. Pakken er
ikke signert.
