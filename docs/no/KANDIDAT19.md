# Kandidat 19 – klargjort, ikke installert

Program: `2.5.0~preview20261129.19c.` Uendret driver4.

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
