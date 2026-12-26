# Bygge GuToChat 2.5.2 fra kilde

Kjør fra kildemappens rot med Python 3 og en ny utmappe utenfor kildetreet:

```bash
python3 tools/build_project.py --output-dir /path/to/new-output-directory
```

Verktøyet kontrollerer `src/FILES.json`, filmoduser og bygger Debian-arkivet med
eksplisitte mapper. Det installerer ingenting og kompilerer ikke native driverbiblioteker.
Forventet fil: `gutochat_2.5.2_all.deb`.

SHA-256: see / se SHA256SUMS in the release assets / utgivelsesvedleggene.

Innholdet i pakken er reproduserbart. Én byte i gzip-hodet (OS-feltet) avhenger av
Python-versjonen, så sha256 for `.deb` kan avvike med en annen Python. Sammenlign da
de utpakkede `control.tar`- og `data.tar`-arkivene.

Den samsvarende kilde-/byggpakken har også driverens hjul- og kildearkiver,
protokolldefinisjoner, libyaml-/Google Protobuf-kilder, notices og byggeoppskrifter.
Driverbibliotekene kan settes sammen fra de verifiserte hjulfilene; native
nykompilering er ikke utført i dette arbeidet. Se RELEASE_ASSETS.json i
utgivelsesvedleggene og lisensoversikten i LISENS_NO.md.

## Isolerte prøver

Kjør `python3 tools/check.py`. Prøvene bruker syntetiske data og åpner ikke radioer eller driftsdatabaser. Installasjonsprøvene bruker simulerte systemhandlinger.
