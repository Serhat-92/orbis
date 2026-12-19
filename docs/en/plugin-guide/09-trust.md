# 09 — Trust levels and T5

Türkçe: [09 — Güven seviyeleri ve T5](../../plugin-guide/09-guven.md)

| Level | Source |
|---|---|
| `core` | Adapters that ship with orbis |
| `verified` | A distribution **and version** reviewed by the maintainers (`plugins/data/verified.yaml`) |
| `community` | Other packages that are installed and approved by the user |
| `local` | Developer mode with `orbis plugin dev <folder>` |

The level is decided by the **source**, not by what the manifest claims; the `trust:` field is
ignored. The code of a plugin that is not approved is never imported.

## T5: a community plugin is fully privileged code

An approved plugin runs with **the same rights** as the orbis process: it can read your files,
use the network and write to the workspace database. The contract tests (SDK003, SDK005 …) catch
mistakes in an honest plugin; they **do not stop a malicious plugin**. `verified` is a review
mark, not isolation. Isolation and signing were researched in Phase 6:
[research report](../../research/plugin-isolation.md) (in Turkish).

As a user: approve only plugins whose source you have read or that you trust. `orbis plugin
list` shows each plugin's level and distribution; `orbis plugin revoke` withdraws an approval.
As a plugin author: keep your dependencies few, pin them and check them with `pip-audit`.

## The warning shown to users

In the README and in this guide (the `orbis plugin install` screen gives the same warning in
short):

> **Plugins run code.** When you approve an orbis plugin (`orbis plugin install`), its code
> runs with the same rights as orbis: it can read your files, use the network, see the customer
> data in your workspace and change scan results. The `verified` mark means the maintainers
> reviewed that version; it is not a security boundary. Approve only plugins whose source you
> have read or whose publisher you trust; a new version asks for approval again. Do not use
> community plugins in workspaces with sensitive customer data.

Isolation options and the recommended path: [research report](../../research/plugin-isolation.md)
(in Turkish). ADR-012 and ADR-013 were accepted and implemented in Phase 7 (branch 2); ADR-010
and ADR-011 are "Proposed" and moved to v1.1.
