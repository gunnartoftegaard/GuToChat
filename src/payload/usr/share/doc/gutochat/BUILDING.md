# Build GuToChat 2.5.0 from source

Run from the source root with Python 3 and a new output directory outside the source tree:

```bash
python3 tools/build_project.py --output-dir /path/to/new-output-directory
```

The tool checks `src/FILES.json`, preserves modes and writes explicit directories
in the Debian archive. It installs nothing and does not compile native driver libraries.
Expected file: `gutochat_2.5.0_all.deb`.

SHA-256: see / se SHA256SUMS in the release assets / utgivelsesvedleggene.

Package contents are reproducible. One gzip header byte (the OS field) depends on
the Python version, so the `.deb` sha256 can differ with another Python. Compare
the decompressed `control.tar` and `data.tar` archives instead.

The companion source/build kit also includes driver wheels/sdists, protocol
definitions, libyaml/Google Protobuf sources, notices and upstream build recipes.
Library reassembly from verified wheels has been tested; native recompilation
was not performed. See the accompanying RELEASE_ASSETS.json and LICENSING.md.

## Isolated checks

Run `python3 tools/check.py`. Tests use synthetic data and do not open radios or production databases. Installer contracts mock host effects.
