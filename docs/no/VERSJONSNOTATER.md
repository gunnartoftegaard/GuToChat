# GuToChat 2.6.0

Program: 2.6.0. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.8 med
`sudo apt-get --no-remove install ./gutochat_2.6.0_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field. 2.5.9 ble ikke utgitt for seg; endringene står
under 2.5.9 nedenfor og er med i 2.6.0.

- **LoRa APRS på Base, bare mottak.** En LoRa APRS-radio (for eksempel Heltec
  V3 med CA2RXU sin «LoRa APRS iGate»-fastvare, sending av og KISS over USB på)
  kan stå i Base. Slå på med
  `sudo /usr/bin/python3 -I /usr/lib/gutochat/admin.py lora-aprs base on`.
  Hørte pakker lagres i APRS-databasen på Base og vises på kartet merket som
  LoRa APRS. Mottakeren kjører som din bruker uten nett, åpner porten bare for
  lesing og sender aldri noe til radioen. Se
  [Installasjon](INSTALLASJON.md#aprs-mottak-base-og-aprs-til-field).
- **Systemstatus på Base** har en ny rad, «LoRa APRS (Base)», som viser PÅ,
  VENTER (venter på radioen), AV eller DEGRADED, og en knapp som slår LoRa APRS
  av og på i Terminal.
- **«Fjern valgt»** i «Oppsett og enheter» tømmer nå feltene, så «Kontroller
  installasjon» virker etter at en radio er fjernet.
- **LoRa APRS på Field.** Med APRS til Field på (som for VHF APRS) får Field
  også LoRa APRS-stasjonene fra Base over det private sambandet, merket som
  LoRa APRS på kartet. Det krever 2.6.0 på både Base og Field; med en eldre
  Base eller Field synkes bare VHF APRS, som før.
- **Mindre sendetid for APRS til Field.** Field spør Base om APRS hvert 15.
  minutt (før hvert 5.), og hopper over runden når Base ikke har hørt noe nytt
  over radio. Med `sdr field on --interval 300|900|1800` velger du intervallet,
  og med `--lora off` får Field bare VHF APRS. Målt på referansen brukte
  APRS-synken ca. 0,33 % av Base sin sendetid med 5 minutter og LoRa APRS.
- **Søk i Kart – Online.** Kart – Online har «Node-ID eller navn» med «Bruk
  filter» og «Nullstill», med samme søk som i Kart – Offline. Filteret gjelder
  siste posisjon, spor og «Sentrer på lokale data». Tid-kolonnen viser nå
  lokal tid, som i Kart – Offline.
- **Versjon 2.6.0** i vinduet, i hjelpeteksten, i oppsettsveiviseren og i
  versjonen som oppgis til APRS-IS. Vindustittelen følger nå programversjonen
  og viser «GuToChat 2.6 - Base» og «GuToChat 2.6 - Field».

Alt annet er som i 2.5.9 (se under).

## Kjente begrensninger

- LoRa APRS-pakker som Base lagret før Field fikk 2.6.0, hentes ikke til Field
  i ettertid. Stasjonene kommer med ved neste pakke.
- iGate sender ikke LoRa APRS-pakker videre til APRS-IS; den sender fortsatt
  bare det SDR-en har hørt.
- KISS fra CA2RXU-fastvaren har ikke signalstyrke (RSSI/SNR), så den vises ikke
  for LoRa APRS-stasjoner.
- GuToChat stiller ikke inn fastvaren i LoRa APRS-radioen. Frekvens, sending av
  og KISS over USB stilles inn i radioens eget nettoppsett.
- Field viser bare om APRS-IS-mottaket på Base er valgt og kjører, ikke om det
  er tilkoblet APRS-IS i øyeblikket. Det ser du i Systemstatus på Base.
- **915 MHz er ikke prøvd med ekte radio.** Waveshare SX1262 915 MHz-HAT og
  Meshtastic- og MeshCore-radioer på 915 er bare prøvd med syntetiske tester.
- Du har selv ansvaret for å følge reglene der radioene brukes. I USA er det
  ikke avklart om en LoRa-lenke på én kanal er tillatt under Part 15, og
  GuToChat kontrollerer ikke det.
- GuToChat stiller ikke inn regionen i radioene. Meshtastic- og
  MeshCore-radioer stilles inn med sine egne verktøy; GuToChat kontrollerer
  bare at en Meshtastic-radio har riktig region.
- Bare regionene EU868 og US915 finnes.
- Anslaget gjelder stille nett. Mange meldinger, nye noder og posisjoner bruker
  mer. GuToChat sin egen sendekontroll i lorad er fortsatt siste vakt.
- Field kan ennå ikke velge en langsommere takt selv. Det gjør Base.
- MeshCore via Base gir ikke posisjoner til Field; MeshCore-posisjoner vises på
  Base sitt kart.
- Veiviseren har ikke noe steg for Base-ruter; bruk `admin.py gateway`.
- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

## Prøvegrunnlag

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. KISS-dekoderen, LoRa-kontakten i
  APRS-tjenesten, bryteren `lora-aprs`, raden i Systemstatus, «Fjern valgt»,
  LoRa APRS til Field (også mot en Base og en Field med 2.5.9) og søket i Kart –
  Online har egne tester og er prøvd med mutasjoner.
- **Ekte radio:** KISS-rammer fra en Heltec V3 med CA2RXU iGate 4.0.4 på en Base
  er spilt av gjennom dekoderen: alle pakkene ble riktige, også fra stasjoner
  hørt via digipeatere.
- Øvrig prøvegrunnlag er som for 2.5.9 (se under).

## Tidligere utgaver

### GuToChat 2.5.9

Program: 2.5.9. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.8 med
`sudo apt-get --no-remove install ./gutochat_2.5.9_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field.

- **Direkte APRS-IS (Base) på Field.** Systemstatus på Field har en ny rad som
  viser om APRS-IS-mottaket på Base er PÅ eller AV. Field henter statusen fra
  Base sammen med kartpubliseringen og iGate, over det private
  radiosambandet. Raden viser bare status; mottaket slås fortsatt av og på i
  Terminal på Base (`admin.py aprs-is`). En Base med 2.5.8 eller eldre kjenner
  ikke spørsmålet, og raden viser da at statusen er ukjent.
- **Tydeligere tekster på Field.** Radene med status fra Base viser PÅ og AV,
  som på Base, i stedet for ON og OFF. Raden «Direkte APRS-IS (Field)» sier nå
  at Field ikke kobler seg til APRS-IS selv.
- **Samme rekkefølge på nettene.** Base og Field viser nettene i samme
  rekkefølge i statuslinjen og i alle lister: Waveshare først, så Meshtastic,
  så MeshCore, og innenfor hver type 433, 433F, 868 og 915.
- **APRS-IS på Base bruker bare GuToChat.** Raden «Direkte APRS-IS (Base)» og
  knappen på Base viser og slår av og på APRS-IS-mottaket i GuToChat
  (`admin.py aprs-is`). På en maskin som også har den eldre driften i
  hjemmemappen, brukte de før den eldre tjenesten, og da kunne
  `admin.py resume` nekte å starte. Raden viser AV når APRS-IS-mottaket ikke er
  slått på, også når tjenesten kjører for SDR-en, og Field får samme svar.
- **Tydeligere i Terminal.** Innloggingen til APRS-IS kan skrives med
  mellomrom (`LA1ABC -10` blir `LA1ABC-10`). iGate stopper før sudo og sier
  fra når APRS-IS-mottaket ikke er på. Når en kommando for å slå noe på
  feiler, står det hva den trenger.
- **Versjon 2.5.9** i vinduet, i hjelpeteksten, i oppsettsveiviseren og i
  versjonen som oppgis til APRS-IS. Vindustittelen er fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.8 (se under).

#### Kjente begrensninger (2.5.9)

- Field viser bare om APRS-IS-mottaket på Base er valgt og kjører, ikke om det
  er tilkoblet APRS-IS i øyeblikket. Det ser du i Systemstatus på Base.
- **915 MHz er ikke prøvd med ekte radio.** Waveshare SX1262 915 MHz-HAT og
  Meshtastic- og MeshCore-radioer på 915 er bare prøvd med syntetiske tester.
- Du har selv ansvaret for å følge reglene der radioene brukes. I USA er det
  ikke avklart om en LoRa-lenke på én kanal er tillatt under Part 15, og
  GuToChat kontrollerer ikke det.
- GuToChat stiller ikke inn regionen i radioene. Meshtastic- og
  MeshCore-radioer stilles inn med sine egne verktøy; GuToChat kontrollerer
  bare at en Meshtastic-radio har riktig region.
- Bare regionene EU868 og US915 finnes.
- Anslaget gjelder stille nett. Mange meldinger, nye noder og posisjoner bruker
  mer. GuToChat sin egen sendekontroll i lorad er fortsatt siste vakt.
- Field kan ennå ikke velge en langsommere takt selv. Det gjør Base.
- MeshCore via Base gir ikke posisjoner til Field; MeshCore-posisjoner vises på
  Base sitt kart.
- Veiviseren har ikke noe steg for Base-ruter; bruk `admin.py gateway`.
- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.9)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Den nye raden er prøvd med egne tester
  for svaret fra Base, for at Field spør om én ting om gangen, og for en Base
  med 2.5.8, og med mutasjoner.
- Øvrig prøvegrunnlag er som for 2.5.8 (se under).

### GuToChat 2.5.8

Program: 2.5.8. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.7 med
`sudo apt-get --no-remove install ./gutochat_2.5.8_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field.

- **Region ved installasjon.** «GuToChat Oppsett» har nå et valg mellom
  EU868 (Europa og Norge) og US915 (USA). Regionen gjelder for rollen; velg
  samme region på Base og Field. Et oppsett fra før 2.5.8 er EU868 og virker
  som før.
  - I Terminal: `admin.py setup <rolle> <språk> <bruker> --region US915`.
    `admin.py region <rolle>` viser regionen, og
    `admin.py region <rolle> US915` bytter den. Byttet nektes hvis det private
    radiosambandet eller en registrert radio ligger utenfor den nye regionen.
- **US915.** Det private radiosambandet bruker 915 MHz (902–927 MHz), og
  Meshtastic- og MeshCore-radioer kan registreres på 915. En Meshtastic-radio
  på 915 må ha Meshtastic-regionen `US`. Kvoteboksen på Base viser forbruket,
  men setter ingen fast grense, for USA har ingen prosentgrense for sendetid.
- **433 MHz i USA** er bare for radioamatører med lisens, og kryptert trafikk
  er ikke tillatt der (Part 97). GuToChat godtar 433 i US915, men viser en
  advarsel i veiviseren, i radiomodulvinduet og i svaret fra `admin.py`.
- **Lister etter region.** Frekvenslisten for det private radiosambandet og
  båndlisten i «GuToChat Radiomoduler» viser bare det som er tillatt i
  regionen. `admin.py` avviser en frekvens eller et bånd utenfor regionen
  (`RADIO_FREQUENCY_NOT_IN_REGION`, `BAND_NOT_IN_REGION`).
- **Riktig frekvens i GuToChat.** Nettverksnavnet, Systemstatus, meldingsveien
  og hurtigveiledningen viser frekvensen det private radiosambandet faktisk
  bruker, for eksempel «Privat Waveshare 915». Med 868 er alt som før.
- **Versjon 2.5.8** i vinduet, i hjelpeteksten, i oppsettsveiviseren og i
  versjonen som oppgis til APRS-IS. Vindustittelen er fortsatt «GuToChat 2.5».

I EU868 er alt annet som i 2.5.7 (se under).

#### Kjente begrensninger (2.5.8)

- **915 MHz er ikke prøvd med ekte radio.** Waveshare SX1262 915 MHz-HAT og
  Meshtastic- og MeshCore-radioer på 915 er bare prøvd med syntetiske tester.
- Du har selv ansvaret for å følge reglene der radioene brukes. I USA er det
  ikke avklart om en LoRa-lenke på én kanal er tillatt under Part 15, og
  GuToChat kontrollerer ikke det.
- GuToChat stiller ikke inn regionen i radioene. Meshtastic- og
  MeshCore-radioer stilles inn med sine egne verktøy; GuToChat kontrollerer
  bare at en Meshtastic-radio har riktig region.
- Bare regionene EU868 og US915 finnes.
- Anslaget gjelder stille nett. Mange meldinger, nye noder og posisjoner bruker
  mer. GuToChat sin egen sendekontroll i lorad er fortsatt siste vakt.
- Field kan ennå ikke velge en langsommere takt selv. Det gjør Base.
- MeshCore via Base gir ikke posisjoner til Field; MeshCore-posisjoner vises på
  Base sitt kart.
- Veiviseren har ikke noe steg for Base-ruter; bruk `admin.py gateway`.
- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.8)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Regionen er prøvd med egne tester for
  profilene, `admin.py`, kvoteboksen, adapterstarten, veiviseren og
  radiomodulvinduet (også i vinduer på skjult skjerm), og med mutasjoner.
- **Luftbruk med 2.5.7**, målt fra lorad-journalen på testkortene i en stille
  time: Base 22,7 s/time (0,63 %) og Field 18,1 s/time (0,50 %). EU868 er
  uendret i 2.5.8.
- Øvrig prøvegrunnlag er som for 2.5.7 (se under).

### GuToChat 2.5.7

Program: 2.5.7. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.6 med
`sudo apt-get --no-remove install ./gutochat_2.5.7_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field.

- **Luftbudsjett for den private lenken.** Hvert nett som Base synkroniserer
  til Field, bruker sendetid på den private LoRa-lenken. I EU er grensen 1 %
  av hver time. GuToChat regner nå ut et anslag og holder seg under 90 % av
  grensen; resten er plass til meldinger.
  - **Boksen «Synkroniser med Field»** under enhetslisten i «Oppsett og
    enheter» på Base viser hver radio, om Field får den, hvor ofte, og
    anslaget for Base og Field. En radio som ikke får plass, kan ikke krysses
    av, og boksen sier hvorfor.
  - Vinduet endrer ikke oppsettet selv. Det viser `admin.py`-kommandoene som
    gjør endringen, i en rekkefølge som aldri går over grensen underveis.
  - `admin.py gateway base <rute> on --interval <sekunder>` velger takten
    (300, 600, 900, 1800 eller 3600). Kommandoen nekter med
    `AIRTIME_BUDGET_EXCEEDED` når grensen ville blitt passert. Å bare endre
    takten starter ingen tjenester på nytt.
  - `admin.py airtime base` viser anslaget, uten å endre noe.
- **Field følger takten fra Base.** Base sender takten for hvert nett til Field
  i svaret på info. Field synkroniserer da bare så ofte. «Synkroniser nå» virker
  som før.
- **Info sjeldnere.** Field spør Base om info og identitet for et nett høyst
  hvert 30. minutt i stedet for hver runde. Dette gjelder alle nett, også
  Meshtastic, og sparer mest sendetid. Et nett regnes ikke som utdatert før
  det har gått to takter.
- **Versjon 2.5.7** i vinduet, i hjelpeteksten, i oppsettsveiviseren og i
  versjonen som oppgis til APRS-IS. Vindustittelen er fortsatt «GuToChat 2.5».

Begge maskinene bør ha 2.5.7. En Field med 2.5.6 mot en Base med 2.5.7 virker
som før, med 5 minutters takt og info hver runde.

Alt annet er som i 2.5.6 (se under).

#### Kjente begrensninger (2.5.7)

- Anslaget gjelder stille nett. Mange meldinger, nye noder og posisjoner bruker
  mer. GuToChat sin egen sendekontroll i lorad er fortsatt siste vakt.
- Bare regionsprofilen EU 868 (1 %) finnes. Andre regioner, for eksempel 915,
  kommer senere.
- Field kan ennå ikke velge en langsommere takt selv. Det gjør Base.
- MeshCore via Base gir ikke posisjoner til Field; MeshCore-posisjoner vises på
  Base sitt kart.
- Veiviseren har ikke noe steg for Base-ruter; bruk `admin.py gateway`.
- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.7)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Luftbudsjettet er prøvd med egne
  tester for anslaget, protokollen, `admin.py`, Field-takten og boksen (også
  i et vindu på skjult skjerm), og med mutasjoner.
- **Anslaget** er kontrollert mot målt luftbruk fra lorad-journalen på
  testkortene: 21,7 s/time med 2.5.5 og 46,5 s/time med 2.5.6 (med to
  MeshCore-nett hvert 5. minutt).
- Øvrig prøvegrunnlag er som for 2.5.6 (se under).

### GuToChat 2.5.6

Program: 2.5.6. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.5 med
`sudo apt-get --no-remove install ./gutochat_2.5.6_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field.

- **MeshCore via Base.** En MeshCore-radio på Base kan nå brukes fra Field over
  den private LoRa-lenken, på samme måte som en Meshtastic-radio på Base:
  - Slå den på på Base med `admin.py gateway base mc868 on` og på Field med
    `admin.py gateway field mc868 on`. Field kaller nettet «MeshCore 868».
  - Field får kontaktene i Base-radioen som mottakere og MeshCore-meldingene
    som Base tar imot, både med en gang og ved synkronisering.
  - Field kan sende til en kontakt eller på kanalen. Meldingen legges i den
    varige Base-køen og sendes av Base-radioen. En direktemelding venter på
    kvittering fra mottakeren og prøves høyst tre ganger.
  - Tegntelleren bruker MeshCore-grensen (133 byte; på kanal minus Base-radioens
    navn). Avvisninger vises med ord, for eksempel at radioen på Base ikke
    kjenner mottakeren.
- **Paritet** (signert status og styring) kan fortsatt bare ligge på en
  Meshtastic-radio. `admin.py parity` nekter en MeshCore-rute.
- **Versjon 2.5.6** i vinduet, i hjelpeteksten, i oppsettsveiviseren og i
  versjonen som oppgis til APRS-IS. Vindustittelen er fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.5 (se under).

#### Kjente begrensninger (2.5.6)

- MeshCore via Base gir ikke posisjoner til Field; MeshCore-posisjoner vises på
  Base sitt kart.
- Det finnes ennå ikke noe luftbudsjett i oppsettet. Hold antall nett som
  synkroniseres til Field lavt; GuToChat sin egen sendekontroll i lorad er
  fortsatt vakten.
- Veiviseren har ikke noe steg for Base-ruter; bruk `admin.py gateway`.
- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore-meldinger
  videresendes ikke mellom Base og Field, og MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.6)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. MeshCore via Base er prøvd med egne
  tester for svar, meldinger, Base-kø, kvittering, Field-vinduet og
  registreringen, og med mutasjoner.
- Øvrig prøvegrunnlag er som for 2.5.5 (se under).

### GuToChat 2.5.5

Program: 2.5.5. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.4 med
`sudo apt-get --no-remove install ./gutochat_2.5.5_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).
Oppgrader både Base og Field: besparelsen virker først når begge har 2.5.5.

- **Mindre sendetid mellom Base og Field.** Når Field spør Base om noder, får
  den nå også vite om Base har nye posisjoner, ny posisjonshistorikk, nye
  meldinger eller nye APRS-observasjoner. Field spør bare om det som er nytt.
  Før gikk mange runder med tomme svar på den private LoRa-lenken. Har Base
  noe nytt, spør Field med en gang, så meldinger kommer like raskt som før.
  Manuell synkronisering spør alltid.
- **Eldre Base:** Field spør en Base med 2.5.4 eller eldre akkurat som før.
- **Kan slås av:** innstillingen `sync_skip_unchanged` i Field sitt oppsett
  (standard på). Den slår også på hoppingen over uendrede posisjoner
  (SYNCLEAN).
- **Versjon 2.5.5** i vinduet («Programversjon 2.5.5»), i hjelpeteksten, i
  oppsettsveiviseren og i versjonen som oppgis til APRS-IS. Vindustittelen er
  fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.4 (se under).

#### Kjente begrensninger (2.5.5)

- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore-meldinger
  videresendes ikke mellom Base og Field, og MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.5)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Den nye markøren er prøvd med egne
  tester for meldingsformatet, Base-svaret og Field, og med mutasjoner.
- Øvrig prøvegrunnlag er som for 2.5.4 (se under).

### GuToChat 2.5.4

Program: 2.5.4. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Uendret MeshCore-driver (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.3 med
`sudo apt-get --no-remove install ./gutochat_2.5.4_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).

- **Kart – Offline beholder senteret du skriver.** Med en offline-kartfil
  (MBTiles) skrev programmet midtpunktet av posisjonene inn i feltene for
  breddegrad, lengdegrad og zoom hver gang nye data kom inn. Det du skrev,
  forsvant derfor etter noen sekunder. Nå blir feltene stående så snart du
  begynner å endre dem. «Sentrer på lokale data» fyller dem ut igjen. Gjelder
  Base og Field.
- **Komma som desimaltegn** godtas i senterfeltene (61,5 er det samme som 61.5).
- **Navnet på MeshCore-driveren** i installasjonen er navnet filen får når den
  lastes ned fra GitHub (`gutochat-meshcore-driver_2.3.25.gutochat20261226.1_arm64.deb`).
  GitHub bytter ut «~» med «.» i navnet. Innholdet er det samme.
- **Versjon 2.5.4** i vinduet («Programversjon 2.5.4»), i hjelpeteksten, i
  oppsettsveiviseren og i versjonen som oppgis til APRS-IS. Vindustittelen er
  fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.3 (se under).

#### Kjente begrensninger (2.5.4)

- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore-meldinger
  videresendes ikke mellom Base og Field, og MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.4)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Rettingen i Kart – Offline er prøvd
  med egne tester for Base og Field, en vindustest og mutasjoner.
- **Ekte radio:** en MeshCore-posisjon fra en Heltec HTIT-Tracker 868 MHz er
  vist i posisjonshistorikken og på Kart – Offline på Base (2.5.3).
- Øvrig prøvegrunnlag er som for 2.5.3 (se under).

### GuToChat 2.5.3

Program: 2.5.3. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).
Ny, valgfri driverpakke for MeshCore (`gutochat-meshcore-driver` `2.3.25~gutochat20261226.1`).

Oppgrader fra 2.5.2 med
`sudo apt-get --no-remove install ./gutochat_2.5.3_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).

- **MeshCore som ny radiotype.** En MeshCore-radio med fastvaren «Companion USB»
  kan registreres ved siden av Meshtastic-radioene, på Base og på Field. Velg
  radiotypen «MeshCore (USB, Companion)» i «Installer radiomodul», eller bruk
  `admin.py register-radio --kind meshcore_usb`. Driverpakken må være
  installert først. Se [installasjonen](INSTALLASJON.md#valgfri-meshcore-radio).
- **Meldinger.** I vinduet er MeshCore et eget nett. Du kan sende til kanalen
  eller direkte til en kontakt. En direktemelding får «Bekreftet av
  mottakernode» når mottakeren kvitterer. Mottatte meldinger lagres som
  Meshtastic-meldinger, med radioens navn som nett.
- **Kontakter og kart.** Kontaktene radioen kjenner, vises som mottakere. En
  kontakt som har posisjon i kunngjøringen sin, vises på kartet. MeshCore-
  posisjoner holdes lokalt: de publiseres ikke og sendes ikke til Field.
- **Oppsett og enheter** har en ny kolonne Type (Meshtastic eller MeshCore).
- **Lisens: GPLv3.** Fra 2.5.3 er GuToChat sin egen kode og dokumentasjon lisensiert
  under GNU General Public License versjon 3 eller senere (GPL-3.0-or-later).
  Utgivelsene til og med 2.5.2 ble gitt ut under MIT, og kopier av dem beholder
  MIT-vilkårene. Se [LISENS_NO.md](../../LISENS_NO.md).
- **Versjon 2.5.3** i vinduet («Programversjon 2.5.3»), i hjelpeteksten, i
  oppsettsveiviseren og i versjonen som oppgis til APRS-IS. Vindustittelen er
  fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.2 (se under).

#### Kjente begrensninger (2.5.3)

- MeshCore: bare fastvaren «Companion USB» over USB-kabel. GuToChat endrer
  ingen innstillinger på radioen; frekvens, forhåndsinnstilling, navn og
  kanaler stilles inn med MeshCores egne verktøy. MeshCore-meldinger
  videresendes ikke mellom Base og Field, og MeshCore brukes ikke som
  klokkekilde. Driverpakken er bare for arm64 og Python 3.13.
- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.3)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. MeshCore-adapteren er prøvd mot en
  simulert radio med det ekte biblioteket, og registrering, valg, aktivering,
  vindu og kart er prøvd med egne tester og mutasjoner.
- **Ekte radio:** en Heltec V3 868 MHz med «Companion USB» mot en Heltec
  HTIT-Tracker 868 MHz med «Companion BLE»: mottak og sending på kanal 0
  («Public») og en direktemelding med kvittering. Kartet med en ekte posisjon
  og MeshCore på 433 MHz er ikke prøvd.
- Øvrig prøvegrunnlag er som for 2.5.2 (se under).

### GuToChat 2.5.2

Program: 2.5.2. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

Rettelsesutgave etter 2.5.1. Oppgrader fra 2.5.1 med
`sudo apt-get --no-remove install ./gutochat_2.5.2_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).

- **Låst database i Meshtastic-broen.** Når en annen tjeneste holdt databasen
  låst en stund (for eksempel rett etter oppstart), skrev broens kø-løkke
  «database is locked» med traceback i journalen. Løkka prøvde igjen sekundet
  etter, så ingenting gikk tapt. Nå blir det én advarsel uten traceback:
  «Databasen er låst av en annen tjeneste (n. gang på rad)». Varer låsen seks
  runder på rad, logges feilen med traceback som før.
- **«Oppsett og enheter» kan rulles.** På en lav skjerm eller i et lite vindu
  kan fanen nå rulles med rullefeltet eller musehjulet, så knappene nederst
  alltid kan nås. Lister og tekstfelt i fanen ruller som før.
- **Versjon 2.5.2** i vinduet («Programversjon 2.5.2»), i hjelpeteksten, i
  oppsettsveiviseren og i versjonen som oppgis til APRS-IS. Vindustittelen er
  fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.1 (se under).

#### Kjente begrensninger (2.5.2)

- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.2)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Låsen i kø-løkka er prøvd med en falsk
  bro (korte og lange låser, andre feil). Rullingen er prøvd i et lavt vindu på
  en skjult skjerm, for Base og Field.
- **Låsetider:** på en kopi av en Base-database holdt broens egne
  oppstartssteg skrivelåsen under 1 ms hver.
- Øvrig prøvegrunnlag er som for 2.5.1 (se under).

### GuToChat 2.5.1

Program: 2.5.1. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

Rettelsesutgave etter 2.5.0. Oppgrader fra 2.5.0 med
`sudo apt-get --no-remove install ./gutochat_2.5.1_all.deb` og gjenoppta hver
rolle etterpå. Innstillinger og data beholdes; se
[Drift og oppgradering](DRIFT_OG_OPPGRADERING.md#senere-oppgraderinger).

- **Flytting fra den eldre driften.** De nye kommandoene
  `admin.py legacy <rolle> status|off|on <hjemmemappe>` og
  `admin.py adopt <rolle> <hjemmemappe> [--dry-run]` tar over meldinger, noder,
  posisjoner, kontakter, APRS-data og offline-kart fra en eldre GuToChat som
  kjører fra hjemmemappa (`~/lorachat-v2`). Den eldre driften stoppes, men
  endres og slettes ikke. Se
  [flyttingen](DRIFT_OG_OPPGRADERING.md#flytte-fra-den-eldre-driften).
- **`legacy off`** flytter både den eldre oppstarten ved innlogging og det
  eldre menypunktet til side. `legacy on` setter tilbake alt som hver `off`
  siden forrige `on` endret.
- **`setup` og `resume` mens den eldre driften kjører.** Oppsettet lagres, men
  startes ikke (`INSTALLED_NOT_STARTED`, `LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST`),
  og `resume` nekter med samme kode. Før stoppet oppstarten med
  `BROKER_READY_TIMEOUT`.
- **Nodelisten ved oppstart.** Mens en Meshtastic-radio kobles til, kunne
  journalen få «Kunne ikke lese nodelisten» (`dictionary changed size during
  iteration`). Feilen ble fanget, men ga tracebacks. Nodelisten leses nå som en
  kopi.
- **Versjon 2.5.1** i vinduet («Programversjon 2.5.1»), i hjelpeteksten, i
  oppsettsveiviseren og i versjonen som oppgis til APRS-IS. Vindustittelen er
  fortsatt «GuToChat 2.5».

Alt annet er som i 2.5.0 (se under).

#### Kjente begrensninger (2.5.1)

- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flyttingen fra den eldre driften gjøres i Terminal. Nøkler, radioer,
  GPS-klokke, paritet, iGate, APRS-IS og kartpublisering tas ikke over av
  `adopt` og settes opp med `admin.py`, som beskrevet i flyttingen.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.1)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker. Menypunktet, `legacy on` med flere
  kvitteringer og `setup`/`resume` mens den eldre driften kjører er prøvd med
  syntetiske prøver.
- **Flytting med ekte data** på to Raspberry Pi 3 Model B+ (Base og Field),
  først på testkort med en kopi av dataene og så på maskiner i drift: alle
  meldinger, noder, posisjoner og APRS-punkter kom med, integritetskontrollen
  var ok, og meldinger gikk begge veier med ACK etterpå og etter omstart.
  iGate sendte ingen pakker som var hørt før flyttingen.
- **Oppgradering fra 2.5.0:** vedlikeholdsskriptene og tjenestemalene er de
  samme som i 2.5.0. Pakkebehandlerens simulering viser en oppgradering fra
  2.5.0, ikke en ny installasjon. Oppgradering med data mellom 2.5.0-bygg er
  prøvd på Pi 5 og Pi 3.
- **Oppgradering fra 2.5.0 med data på testkort:** på to Raspberry Pi 3 Model B+
  (Base og Field) med 2.5.0 og data ble 2.5.1 installert med
  `sudo apt-get --no-remove install ./gutochat_2.5.1_all.deb`, og rollene ble
  gjenopptatt med `resume`. Alle tjenester startet uten omstarter, og meldinger
  gikk begge veier med ACK.
- **Nodelisten:** syntetisk prøve med en nodeliste som vokser mens den leses.
  På testkortene kom feilen ikke etter oppstart med rettingen.
- Øvrig prøvegrunnlag er som for 2.5.0 (se under).

### GuToChat 2.5.0

Program: 2.5.0. Uendret driver4 (`gutochat-meshtastic-driver` `2.7.9~gutochat20261024.4`).

Første ordinære utgave etter preview-rekken. Endringer siden preview20:

- **Nytt navn.** Pakken heter `gutochat` (før `gutochat-preview`). Programmet
  ligger i `/usr/lib/gutochat`, innstillinger i `/etc/gutochat` og data i
  `/var/lib/gutochat`. Tjenestene heter `gutochat-base-core`,
  `gutochat-base-broker`, `gutochat-field-core` og `gutochat-field-broker`,
  og menyoppføringene heter «GuToChat Base», «GuToChat Field», «GuToChat
  Oppsett» og «GuToChat Radiomoduler».
- **Automatisk flytting ved oppgradering.** En installasjon fra
  `gutochat-preview` flyttes til de nye navnene, med kvittering og kopi av de
  opprinnelige oppsettfilene i `/var/lib/gutochat/migration/`, og kan flyttes
  tilbake. Oppgraderingen må kjøres uten `--no-remove`; se
  [Drift og oppgradering](DRIFT_OG_OPPGRADERING.md).
- **Versjon 2.5.0 overalt**, også i vindustittelen («GuToChat 2.5»), i
  hjelpeteksten og i versjonen som oppgis til APRS-IS.
- **Bare ett vindu per rolle.** Et andre Base- eller Field-vindu i samme rolle
  avvises med meldingen «GuToChat er allerede åpent i en annen økt. Bruk det
  vinduet.» Base og Field kan fortsatt være åpne samtidig på samme maskin.

Nytt i 2.5.0, slik at pakken kan alt Base og Field kunne i preview-rekken:

- **Privat radiosamband** mellom Base og Field med Waveshare LoRa-HAT (SX1262
  868 MHz), med ACK.
- **Stasjon og kallesignal**, og **klokke** som kan stilles fra radio eller GPS
  (Base).
- **Start ved innlogging** for Base og Field.
- **APRS-mottak på Base** fra APRS-IS og fra RTL-SDR, og **APRS til Field**
  over LoRa.
- **Mottaks-iGate** (RTL-SDR → APRS-IS) og **kartpublisering** av Base sin egen
  Meshtastic-node til et MQTT-kart. Begge slås av og på i Terminal på Base.
  Knappene i Systemstatus åpner Terminal med kommandoen. På Field viser
  knappene kommandoen, som kan kopieres.
- **Sikkerhetskopi** med `admin.py backup`, eventuelt med `--full`.
- **Automatisk databasekontroll** omtrent 10 minutter etter start og deretter
  én gang i døgnet. Før første kontroll viser Systemstatus «IKKE SJEKKET».
- **Offline-kart (MBTiles):** posisjonsmerkene plasseres nå etter kartets egne
  koordinater. Kartet blinker ikke når nye punkter kommer, og statuslinjen blir
  ikke stående på «Oppdaterer …». Se «Offline-kart» i
  [installasjonen](INSTALLASJON.md).

Endringene i preview20 og preview19 gjelder fortsatt: posisjonsflaggene står av
som standard, pakken kaller aldri en klokkehjelper, godtar ikke
statusforespørsler med etterslep i klokka og har ingen stasjonsidentitet i
programfilene. iGate og kartpublisering står av, og chat virker uten kallesignal.

#### Kjente begrensninger (2.5.0)

- RTL-SDR Blog V4 og V4 Lite hører ingenting med Debian sin driver; se
  «APRS-mottak» i [installasjonen](INSTALLASJON.md). RTL-SDR Blog V3 er prøvd.
- Eldre APRS-iGate-køer har et separat urettet migrasjonsproblem og har ikke
  godkjent oppgraderingsstøtte.
- En Meshtastic-radio kan av og til bli stående uten å svare når den kobles til
  («Timed out waiting for connection completion» i journalen). Trekk den ut og
  sett den inn igjen.
- Waveshare 433 MHz, Raspberry Pi 4, 32-bit og andre operativsystemer er ikke
  prøvd.
- Flytting fra en eldre GuToChat som kjører fra hjemmemappa er ikke med i 2.5.0.
- Offline-kart viser én kartbit om gangen, og ingen kart følger med pakken.
- Pakken er ikke signert. Kontroller filene med `SHA256SUMS` fra samme utgivelse.

#### Prøvegrunnlag (2.5.0)

- **Syntetiske prøver:** hele testsettet og `tools/check.py` mot den bygde
  pakken; to bygg gir byte-like pakker.
- **Installasjon fra ny:** Raspberry Pi 5 og Raspberry Pi 3 Model B+ (Debian 13,
  64-bit), med en bruker som ikke er utvikleren.
- **Oppgradering:** fra preview20 med ekte data (Pi 5), og fra tidligere
  2.5.0-bygg med data beholdt (Pi 5 og Pi 3).
- **Fjerning:** `remove` beholder innstillinger og data; nytt oppsett etter at
  mappene er flyttet til side (Pi 5).
- **Radio, Base og Field på to Pi 3 B+:** Waveshare SX1262 868 MHz begge veier
  med ACK; tre Meshtastic-radioer på Base som kobler til igjen etter omstart;
  Meshtastic via Base fra Field med Base sin status vist på Field; RTL-SDR
  Blog V3 → iGate → APRS-IS; kartpublisering til MQTT; strømbrudd; klokkeflytt
  mens vinduet er åpent; sikkerhetskopi; offline-kart med et MBTiles-kart over
  Lillehammer på Base og Field.
- **Drift:** omtrent 10 timer på fire maskiner uten omstarter, feil eller
  voksende minne.

### Preview20 (kandidat 20b)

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
(`/etc/gutochat/field/config.json`, eies av root) og virker neste gang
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

### Kandidat 19 / Candidate 19

## Kandidat 19 – klargjort, ikke installert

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

### Kandidat 18 / Candidate 18

## Kandidat 18 – klargjort, ikke installert

Program: `2.5.0~preview20261024.18docs1.` Uendret driver4.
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


### Kandidat 17 / Candidate 17

## Versjonsnotater – kandidat 17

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

### Kjente begrensninger

- Ubetjent X433-tilkobling etter omstart er uavklart. Ny omstartsprøve er utsatt etter brukerens ønske.
- Periodisk SQLite-konkurranse, full restart/replay og operativ gjenoppretting er ikke sluttgodkjent.
- Valgfrie testmoduler som ikke er konfigurert kan vise DEGRADED/ukjent i stedet for AV/ikke konfigurert.
- På drifts-Field kom Base-statusene frem som ON etter oppdatering, men ble fortsatt merket utdaterte. Årsaken er ikke fastslått.
- Noen feildetaljer er på engelsk i norsk GUI; karttabellen kan beholde gamle rader etter ugyldig viewport.
- Flere radiokombinasjoner, 868, Waveshare, SDR/APRS og kartpublisering har ikke samme akseptgrunnlag i denne installasjonspakken.

De kjørende driftsmaskinene er egne installasjoner. Ny funksjonalitet på test-Pi
innebærer ikke at driftsmaskinene er oppgradert. Alle 35 planspor og den bevarte
utviklingshistorien videreføres; prøveutgaven gjør ikke hele utviklingsplanen ferdig.
