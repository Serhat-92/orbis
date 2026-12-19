# 01 — Getting started

Türkçe: [01 — Başlangıç](../../plugin-guide/01-baslangic.md)

CI **runs the command blocks on this page in order** (`scripts/guide_walk.py`): only the orbis
wheel is installed into a clean virtual environment, and the orbis source tree is not there. If
the guide breaks, CI fails. The example tool is called `acmescan`; use your own tool's name.

## Before you start

- Python 3.12+, `pip`, and orbis installed (`orbis --version`).
- The template folder from the orbis repository: `templates/plugin/`. Below, its path is in the
  `ORBIS_TEMPLATE` variable, for example `export ORBIS_TEMPLATE=~/src/orbis/templates/plugin`.

## 1. Copy the template and rename it

<!-- guide-walk -->
```bash
cp -r "$ORBIS_TEMPLATE" orbis-acmescan
cd orbis-acmescan
python rename.py acmescan
```

`rename.py` changes the package (`orbis_acmescan`), the distribution (`orbis-acmescan`), the
adapter and parser IDs (`acmescan`, `acmescan_jsonl@1`), the class names and the file paths.
The template works as it is: it wraps an imaginary `acmescan` tool that writes JSONL output.

## 2. Install it and run the contract tests

<!-- guide-walk -->
```bash
python -m pip install -e ".[dev]"
orbis plugin test . --verified
python -m pytest -q
```

`orbis plugin test` does not run the tool; it checks 15 rules (SDK001–SDK015). With
`--verified`, warnings count as failures too (for example, fixtures from only one tool version).
Details: [07 — Tests](../../plugin-guide/07-test.md) (in Turkish).

## 3. Approve it and try it end to end

orbis does not load an installed plugin until you approve it (trust model:
[09](../../plugin-guide/09-guven.md), in Turkish). The end-to-end try uses the template's
**fake tool**: it does not use the network; it copies a fixture to the output file.

<!-- guide-walk -->
```bash
orbis init acme-demo --accept-terms
orbis plugin install orbis-acmescan --yes
orbis plugin list --no-health
export ORBIS_TOOLS_ACMESCAN_EXECUTABLE="$PWD/tests/fake_tool/acmescan"
orbis scope add 127.0.0.1 --tests active-web
orbis scan run acmescan http://127.0.0.1:18080/ --yes
orbis assets show 127.0.0.1
```

After the scan, `assets show` lists the target's endpoint and the technologies the fake tool
reported (nginx, PHP), each with its chain of evidence. To try the real tool, unset
`ORBIS_TOOLS_ACMESCAN_EXECUTABLE` and run it only against the lab.

## 4. Fill it in for your own tool

1. [Manifest](02-manifest.md): executable name, version query, profiles, forbidden flags.
2. [Adapter](03-adapter.md): `tool_args()` and, if needed, `target_flag`.
3. [Parser](04-parser.md): the tool's output format.
4. [KB](../../plugin-guide/06-kb.md) (in Turkish): a description for every option in the argv.
5. [Fixtures and goldens](../../plugin-guide/07-test.md) (in Turkish): real output from at least
   two tool versions.
6. Repeat until `orbis plugin test . --verified` passes.
