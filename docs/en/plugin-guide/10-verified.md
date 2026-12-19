# 10 — `verified`: acceptance criteria and how to apply

Türkçe: [10 — verified](../../plugin-guide/10-verified.md)

`verified` shows that the maintainers reviewed **a specific version** of a plugin. It is a
review mark; it does not give isolation ([09](09-trust.md)).

## Criteria (spec 18.4)

Automatic (`orbis plugin test . --verified` must pass):

- [ ] Valid manifest, supported `plugin_api` (SDK002)
- [ ] Declared risk level and test type (the manifest schema requires them)
- [ ] Fixtures + goldens for at least **two tool versions** (SDK013, SDK014)
- [ ] A KB entry for every parameter in the argv (SDK011)
- [ ] No shell (SDK006), a pure `build()` (SDK005), targets after `--` (SDK007, SDK009)
- [ ] `forbidden_raw_flags` declared (SDK008), coverage declared (SDK010)
- [ ] Imports only from `orbis.sdk` (SDK003)

Review (by a maintainer):

- [ ] Risk and test type match what the tool really does; high-risk actions are in a separate
  profile
- [ ] `forbidden_raw_flags` covers all of the tool's file, command and configuration flags
- [ ] Fixtures are real tool output (lab), cleaned; the source in `meta.yaml` is clear
- [ ] The plugin code does no network, process or file access (only the platform runs the tool)
- [ ] Few, pinned dependencies; `pip-audit` is clean; the license is compatible
- [ ] Released with trusted publishing; the repository and the PyPI owner match

## How to apply

1. CI is green in the plugin repository (`orbis plugin test . --verified`, `pytest`,
   `pip-audit`).
2. In the orbis repository, open an issue titled **"Plugin verified başvurusu"** ("plugin
   verified application"): distribution name, version, repository link, and the checklist above.
3. A maintainer reviews it; findings are closed in the issue.
4. The maintainer checks the release's PyPI attestation (PEP 740) with
   `pypi-attestations`/`sigstore`; the publisher identity (repository and workflow) must be the
   expected one. This happens before the entry is added to the list, not at install time
   (ADR-012).
5. If it is accepted, a PR adds the distribution to `src/orbis/plugins/data/verified.yaml`,
   with these values **for each reviewed version**: a hash of the installed files
   (`files_sha256`), the wheel hash (`wheel_sha256`) and the publisher (`publisher`). The entry
   is made with `python scripts/verified_entry.py <distribution> --wheel <wheel> --publisher
   <identity>`. It is published with the next orbis release.
6. **When loading:** orbis hashes the installed distribution's `.py`/`.yaml` files and compares
   them with the list (no network).
   - If the hash does not match (files changed after installation, or a different build with
     the same version number), the plugin becomes `community`, and approval is asked again,
     tied to that installation.
   - If the list has a wheel hash, `orbis plugin install` suggests a hash-pinned install line
     (`pip install --require-hashes`).
7. New plugin versions need a new review; a version that was not reviewed, or that has no
   hash, stays at the `community` level.
