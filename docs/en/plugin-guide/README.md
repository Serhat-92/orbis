# Plugin guide: adding a new tool to orbis

Türkçe: [Plugin rehberi](../../plugin-guide/README.md)

This guide shows how to write an adapter for a new tool as a separate package, without
touching orbis's source code. A plugin connects to the core only through
[`orbis.sdk`](../../plugins.md#plugin-yazmak-orbissdk) (in Turkish); `orbis plugin test` checks
the contract.

| Chapter | Topic |
|---|---|
| [01 — Getting started](01-getting-started.md) | Copy the template, rename it, test it, install it, try it end to end |
| [02 — Manifest](02-manifest.md) | `manifest.yaml` fields, profiles, forbidden flags, risk |
| [03 — Adapter](03-adapter.md) | `BaseAdapter`, argv order, targets, rules for `build()` |
| [04 — Parser](04-parser.md) | `BaseParser`, observations, broken output, versioning |
| [05 — Coverage](05-coverage.md) | Declaring what was checked |
| [06 — Knowledge base](06-kb.md) | `tool.yaml` and parameter descriptions |
| [07 — Tests](07-tests.md) | Contract rules, fixtures and goldens, capturing real output |
| [08 — Publishing](08-publishing.md) | Packaging, versioning, `plugin_api` compatibility |
| [09 — Trust](09-trust.md) | Trust levels and T5: a plugin is fully privileged code |
| [10 — verified](10-verified.md) | Acceptance criteria and how to apply |

Template: [`templates/plugin/`](../../../templates/plugin/). A working example:
[`tests/fixtures/plugins/orbis-sdk-whatweb`](../../../tests/fixtures/plugins/orbis-sdk-whatweb).

> **Authorized targets only.** Try your plugin against the lab or against systems you have
> written permission to test. The end-to-end example in this guide uses a fake tool and does
> not use the network.
