# Plugins: installing, trust, checking

Türkçe: [Plugin'ler](../plugins.md)

New tool adapters are added to orbis as Python packages (the `orbis.plugins` entry point
group, spec 6.5). This page covers the **user** side; to write a plugin, see the
[plugin guide](plugin-guide/README.md).

> ⚠ **Python plugins run in the same process as the platform, with the same rights.** A
> plugin can read your files, use the network and start processes; orbis does not prevent
> this. Trust levels are an **approval gate**, not a sandbox (T5). Approve only packages you
> trust. Real isolation was researched in Phase 6 and is planned for v1.1 (ADR-010, ADR-011).

## Trust levels

The level depends on **where** the plugin is loaded from; the `trust:` claim in the manifest
of an external plugin is ignored (a plugin cannot declare itself `core` or `verified`).

| Level | Source | Loading |
|---|---|---|
| `core` | The orbis package itself | Always |
| `verified` | A distribution + version reviewed by the maintainers (a read-only list that ships with orbis) | After one approval with `orbis plugin install` |
| `community` | Every other installed plugin package | After a clear warning and approval with `orbis plugin install` |
| `local` | A folder under development | Only with `orbis plugin dev <folder>`; a warning on every load |

**The code of a plugin that is not approved is never imported.** `plugin list` and `doctor`
show it as waiting for approval. The approval is stored with the distribution name **and
version** (`~/.config/orbis/config.toml`, `plugins.acknowledged.*`); when the package is
updated, approval is asked again. For `verified`, orbis compares a hash of the installed files
with the list (ADR-012); if they do not match, the plugin is treated as `community`.

## Commands

```bash
uv pip install orbis-example-plugin        # you install the package; orbis downloads nothing
orbis plugin list                          # ID, version, source, trust, plugin_api, health, state
orbis plugin install orbis-example-plugin  # shows a warning, asks for approval, then loads it
orbis plugin revoke orbis-example-plugin   # withdraw the approval: its code is not loaded again

orbis plugin validate ./my-plugin          # manifest + pyproject (no code runs)
orbis plugin dev ./my-plugin               # developer mode (local); to turn it off: --off
orbis plugin test ./my-plugin              # SDK contract tests (below); the tool does not run
```

`orbis plugin install` only finds packages that are **already installed** with pip or uv; if
the package is not installed, it shows `E2008` and the install command.

## Error codes

| Code | Meaning |
|---|---|
| `E2003` | The manifest does not match the schema (unknown field, forbidden flag, `executable` with a path …) |
| `E2005` | `plugin_api` is missing, invalid or not supported; this is checked **before** the schema |
| `E2006` | ID clash: two plugins with the same ID, or the ID of a core adapter |
| `E2007` | The plugin could not be loaded, or it does not meet the Adapter contract |
| `E2008` | `plugin install`: the package is not installed, or it is not an orbis plugin |
| `E2009` | The core refused a command the plugin built (ADR-013, see below) |

An error in a plugin affects only that plugin; the platform and the other plugins keep working.
Details: `orbis kb error E2005`.

## The `plugin_api` version

The plugin API version (`plugin_api: "1"`) is independent of the platform version: while orbis
goes 0.6, 0.7 …, the plugin contract stays `1` as long as it does not change. Before a version
is removed, a warning is given for at least one minor platform release (spec 18.5).

**`plugin_api` "1" is "host-ready":** plugin code could run in a separate process (ADR-010,
v1.1). So:

- The input of `build()` (`ScanRequest`), its output (`CommandSpec`) and the observations of
  `parse()` must survive a round trip through JSON: lists instead of tuples, ISO text instead
  of `datetime`, no sets (SDK015).
- **The health check opens no network connection:** the version query that `orbis doctor` and
  the suggestions run never tries to connect to any outside address. Tools that use the network
  in their version query use `tool.go_module` (the version is read from the binary; the tool
  does not run) or `tool.version_probe_offline` ([guide](plugin-guide/02-manifest.md)).
- **Parser versions live side by side** (replay, [replay.md](../replay.md), in Turkish): a
  version that changes the parser's behaviour comes with a new `version`; the old version stays
  in the `parsers` list for at least one minor plugin release. This way, stored raw output can
  be compared with the old and the new version.
- A plugin must not rely on process state shared between calls (module-level caches, core
  objects).
- The core validates plugin output again as untrusted data (ADR-013): a target without a scope
  decision, a lowered risk, an input/output file flag, an environment variable that changes a
  path, or observations over the limits are not accepted (`E2009`; for observations, a warning
  and `PARTIAL`).

## Manifest schema

JSON Schema (draft 2020-12): [schemas/plugin-manifest-v1.json](../schemas/plugin-manifest-v1.json).
It is generated from the Pydantic model and compared with the model in a test. Extra rules
(beyond the schema): `plugin_api` must be one of the supported versions; the `trust` claim of
an external plugin is ignored.

## Writing a plugin: `orbis.sdk`

Step-by-step guide and template: [plugin guide](plugin-guide/README.md), `templates/plugin/`.

Plugins connect to the core **only through `orbis.sdk`**. Internal modules such as
`orbis.core`, `orbis.storage` and `orbis.adapters` are not a contract and can change without
notice; `orbis plugin test` refuses a plugin that imports them (SDK003). The SDK version is the
same as `plugin_api` (`orbis.sdk.SDK_VERSION`): a breaking change in the SDK means a new
`plugin_api`.

| Name | What it is for |
|---|---|
| `BaseAdapter` | A manifest-driven adapter: target validation, profile/raw arguments, forbidden flags, risk, timeout, output argument, explanation (KB) and coverage are built in |
| `BaseParser` | Parser base: `observation()`, `jsonl()` (a broken line → warning + `PARTIAL`), `json()` (size-limited) |
| `CommandSpec`, `ScanRequest`, `CoverageClaim`, `OutputFile` | Data types of the adapter contract |
| `ParseContext`, `ParseResult`, `ParseStatus`, `Observation`, `OBS_*` | Parser contract |
| `endpoint_observation`, `technology_observation`, `service_key`, `technology_key`, `as_int`, `clip` | Observation builders and helpers |
| `hostname_observation` | A discovered name; a name without an IP (passive source) becomes a **candidate** in the inventory, never input to a scan |
| `finding_observation`, `SEVERITIES`, `SIGNALS` | A finding the tool reports directly (kind, title, and severity from the tool; a `direct` signal → `firm`) |
| `Target`, `TargetKind`, `classify_target`, `normalize_*` | Target classification and normalization |
| `InputError`, `InvalidTargetError`, `OrbisError`, `Risk`, `TestType` | Errors and constants |

### Folder layout

```text
my-plugin/
  pyproject.toml                      [project.entry-points."orbis.plugins"] mytool = "pkg.adapter:MyAdapter"
  src/pkg/adapter.py                  class MyAdapter(BaseAdapter)
  src/pkg/parser.py                   class MyParser(BaseParser)
  src/pkg/manifest.yaml               in the same folder as adapter.py (default)
  src/pkg/knowledge/tool.yaml         tool description
  src/pkg/knowledge/params/*.yaml     one entry for every option in the argv (token, summary, takes_value)
  tests/fixtures/<tool version>/<name>.<ext>        real or synthetic raw output
  tests/fixtures/<tool version>/<name>.meta.yaml    tool_version, argv, source
  tests/golden/<parser@version>/<tool version>/<name>.json   parser output (made by --update-golden)
```

A working example: [tests/fixtures/plugins/orbis-sdk-whatweb](../../tests/fixtures/plugins/orbis-sdk-whatweb)
(WhatWeb: a 15-line adapter and its own parser; no change in the core).

```python
from orbis.sdk import BaseAdapter, ScanRequest, Target
from .parser import MyParser


class MyAdapter(BaseAdapter):
    id = "mytool"  # the same as manifest.id
    parsers = (MyParser(),)  # output.primary.parser in the manifest is resolved from here
    target_flag = None  # None: targets after "--"; or a flag such as "-u"

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        return ["--no-color"]  # fixed flags specific to the tool
```

`build()` builds the argv in this order: tool, profile arguments, raw arguments, `tool_args()`,
the output argument (`output.primary.argv_template`), targets (`target_args()`). If you need a
different layout, you can override `build()`; the contract tests must still pass.

### Contract tests

```bash
orbis plugin test ./my-plugin                   # for people; exit code 1 on failure
orbis --json plugin test ./my-plugin            # machine-readable
orbis plugin test ./my-plugin --update-golden   # rewrite the goldens from the parser output
orbis plugin test ./my-plugin --verified        # verified criteria: warnings count as failures too
pytest -p orbis.sdk.pytest_plugin               # in the plugin repository: each rule is a separate test
```

| Rule | Check |
|---|---|
| SDK001 | An `orbis.plugins` entry point in `pyproject.toml` |
| SDK002 | The manifest is valid and `plugin_api` is supported |
| SDK003 | The source imports only `orbis.sdk` (AST) |
| SDK004 | The entry point loads; Adapter contract; `id` = `manifest.id` |
| SDK005 | `build()` is pure: same request → same argv; no process, no network, no writing to the work folder |
| SDK006 | No shell: `argv[0]` is the tool in the manifest; no `sh -c`, no `env` |
| SDK007 | Targets that start with `-` or contain shell metacharacters are refused with `InputError` (T1) |
| SDK008 | `forbidden_raw_flags` is declared, refused in raw arguments, and not in profiles |
| SDK009 | Targets come after `--` or as the value of `target_flag` |
| SDK010 | There is a coverage declaration, and a claim is made for each target |
| SDK011 | The KB has `tool.yaml` and an entry for every option in the argv |
| SDK012 | The primary parser is in the plugin's `parsers` list (or is a core parser) |
| SDK013 | Fixtures and `meta.yaml` (`tool_version`); only one tool version is a warning — `verified` needs at least two (18.4) |
| SDK014 | Every fixture has a golden, and the parser output is the same as it |
| SDK015 | "Host-ready": every profile's `CommandSpec` and every fixture's observations survive a JSON round trip (`orbis.plugins.wire`) |

The tests **do not run** the tool and do not use the network; the example targets are from
documentation ranges (192.0.2.0/24, `app.example.com`). The plugin code, however, is imported:
checking a plugin you do not trust with `plugin test` means running it.

## Community adapters

In the repository, but outside the core package, as separate distributions (only `orbis.sdk`):

| Package | Tool | Behaviour |
|---|---|---|
| [`plugins/orbis-subfinder`](../../plugins/orbis-subfinder/README.md) | Subfinder | PASSIVE; the names it finds are scope **candidates**, never input to a scan |
| [`plugins/orbis-nuclei`](../../plugins/orbis-nuclei/README.md) | Nuclei | Risk from the template tags; intrusive tags → INTRUSIVE + strong approval |

Install: `pip install ./plugins/orbis-nuclei` and `orbis plugin install orbis-nuclei`. Plugin
changes cannot touch the core: the `plugin-isolation` job in CI fails if `plugins/` and
`src/orbis/` change in the same PR; a core addition is a separate PR.
