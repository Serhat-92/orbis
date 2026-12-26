# orbis 1.0.0 — release notes (DRAFT)

> **Draft, not released.** The version is still `1.0.0rc6`. This text moves into the
> CHANGELOG `[1.0.0]` section in the "release: 1.0.0" PR (`release/1.0.0` branch, after
> `scripts/changelog.py build`), after the maintainer decides to ship.
> **Choose one of the two variants** in "Outside contributor check" and delete the other.
> Türkçe özet: sayfanın sonunda.

orbis 1.0.0 is the first stable release of orbis, a reconnaissance and orchestration CLI for
security tools that is scope-checked, previewed and evidence-linked. Use it only on systems you
own or are authorized to test.

## Install

```bash
pip install orbis-recon
```

orbis does not bundle the external tools (Nmap, FFUF, WhatWeb, httpx, Gobuster, DNSx); see the
[installation guide](en/install.md). Every release file on PyPI has a PEP 740 attestation from
`Serhat-92/orbis` (`release.yml`); see [releasing](en/releasing.md) for how to verify it.

## The stability promise starts here

From 1.0.0 on, for all of 1.x, these do not break: the `orbis.sdk` surface and `plugin_api`
"1", the plugin manifest schema, the workspace schema (with automatic migration), CLI exit
codes, `E####` error codes, the `--json` output of 8 commands and the JSON report schema.
Details and the tests that guard them: [stability promise](en/stability.md).

## What is new since 0.6.0

- **Replay:** parse stored raw output again, with a newer parser, without touching the target.
- **Full knowledge base:** every supported parameter of the six core tools explained in English
  and Turkish, checked against each tool's own help; forbidden flags explain why.
- **Correlation level 3:** "these two assets may be the same" suggestions (certificate, body
  and favicon hashes); never merged automatically.
- **Large workspaces:** incremental derivation, streaming reports, paging in the TUI; measured
  targets in [performance.md](performance.md) (in Turkish).
- **English documentation:** README, installation, quickstart, CLI reference, stability
  promise, plugin guide, architecture overview, and more.
- **Release process:** release tags signed by the maintainer, trusted publishing (no API
  token), PEP 740 attestations, and checks after publishing. CI does not verify the tag
  signature.
- **Hardening:** the core validates every command a plugin builds (ADR-013); more raw flags of
  httpx, dnsx, ffuf, gobuster and whatweb are forbidden because they read files, write files or
  reach hosts outside the scope.
- **Security fixes from the pre-release audit (1.0.0rc3):**
  - A forbidden raw flag can no longer be written differently to get past the check: with one
    or two dashes (`-proxy` / `--proxy`) for ffuf, httpx, dnsx and gobuster, or as a single-dash
    long option or a unique prefix (`-datadir`, `--datad`) for nmap and whatweb, which accept
    those spellings.
  - nmap: `--proxies` and `--dns-servers` are forbidden as raw arguments.
  - A name that resolves to an explicitly **excluded** IP is refused for every test type. Before,
    `orbis scope check` allowed it for `active-web` and `intrusive` with only a warning; the
    core web tools were still refused because they pin the resolved IP.
- **English interface (1.0.0rc4):** labels, units, plurals, suggestion reasons and the titles
  of rule findings that stayed in Turkish are translated. `--json` output and reports are
  unchanged.
- **TUI:** a late tab-activation event no longer moves the keyboard focus away from the field
  you chose in the same tab, and no longer takes you back to the tab you just left (1.0.0rc6).
- **Fixes from an internal trial (1.0.0rc6):**
  - An empty option value is refused instead of being treated as "not given". Before,
    `--ports ""` scanned the profile's ports, and `scope add --tests ""` allowed every test
    type, including intrusive ones.
  - Workflow approval keys follow the interface language (`y`/`a`/`n`/`l` in English); an
    invalid answer asks again instead of counting as "no".
  - `orbis --json history` always gives a risk level from the schema, also for refused scans.
  - The preview of a refused target says that it is out of scope and why.

## Breaking changes since 0.6.0

- **Workspace schema 7 → 10** (replay, correlation suggestions, indexes). Old workspaces are
  migrated automatically, with a backup first. Downgrading is not supported.
- **`--json` fixes made before the promise froze them:**
  - `orbis --json scope check` now prints JSON (it used to print text).
  - Timestamps in `--json` output are ISO 8601 with explicit UTC (`2026-12-16T11:57:49.707413Z`).
  - Timestamps in the JSON report are explicit UTC.
  - `workflow status` (list) gives `workflow` as `id@version`, like the single view.
  - A missing `reason` is `null`, not `""`.
- **Default report name (1.0.0rc6):** without `--name`, `orbis report generate` writes
  `reports/report-<UTC time>.<format>` (it was `rapor-<time>`). Existing reports keep their name.

- **nmap: no NSE in raw arguments.** `--script` and its relatives, `-sC` and `-A` are refused as
  raw arguments, because NSE scripts can connect to hosts that did not pass the scope decision
  and can add new targets. Before, `--script` ran as an intrusive scan with typed strong
  approval. The `deep` profile now runs `--script "default and not (external or broadcast)"`
  instead of `-sC`: the default scripts without `http-open-proxy` and `socks-open-proxy`, which
  make requests to an outside site through the target. Its risk level and approval are
  unchanged.

## Outside contributor check

<!-- VARIANT A — feedback arrived. Keep this block and delete variant B. -->
**Variant A (feedback arrived).** An outside contributor wrote an adapter for `<tool>` as a
separate package, using only the plugin guide and `orbis.sdk`, without changing the core. Their
feedback led to these fixes: `<PRs>`.

<!-- VARIANT B — no feedback by 2027-01-03. Keep this block and delete variant A. -->
**Variant B (no feedback).** The Phase 6 criterion "another developer can build an adapter
without changing the core, confirmed by an outside contribution" is **not met yet**. CI walks
the plugin guide end to end on every change and two community adapters (Nuclei, Subfinder) are
built only on `orbis.sdk`, which shows it is technically possible; an outside confirmation is
still missing. The trial is open: [contributor-trial.md](en/contributor-trial.md).

## Known limits

- **Plugins are full code:** approving a plugin runs its code with orbis's rights. `verified`
  is a review mark, not a sandbox. A plugin host and a Linux sandbox are planned for 1.1
  (ADR-010, ADR-011).
- **Scope bypass through a malicious plugin** is only partly reduced: the core re-validates
  every command, but in-process code could change the validation too.
- A plugin's **dependency tree** is not covered by approval or by `verified`.
- Some tools make **their own network probes** that cannot be turned off; these are
  documented.
- Each core tool has real lab fixtures for **one** version only.
- Reports and some `orbis diff` texts are in Turkish only.
- Only Linux is tested.
- The optional local AI module is not part of 1.0 (decision of 2026-12-16; ADR-014 draft).
- Some TUI tests have failed rarely in CI (R16). Two causes were product bugs and are fixed; at
  least one rare failure is still unexplained.
- The `deep` profile's NSE selection relies on the `script.db` of the nmap you installed: a
  script added by hand or tagged with the wrong category is not caught.
- The core has no intrusive raw-argument path any more (NSE was the only one); intrusive scans
  come only from plugins that declare them (for example nuclei).

Full list of changes: [CHANGELOG](../CHANGELOG.md).

---

## Türkçe özet

orbis 1.0.0 ilk kararlı sürümdür; kararlılık taahhüdü bu sürümle başlar
([stability.md](stability.md)). Kurulum: `pip install orbis-recon`. 0.6.0'dan bu yana yenilikler:
replay, tam KB (Türkçe ve İngilizce), korelasyon Seviye 3 önerileri, büyük workspace'ler,
İngilizce belgeler, imzalı ve attestation'lı yayın süreci, plugin komutlarının çekirdekte
yeniden doğrulanması. Kırıcı değişiklikler: workspace şeması 7 → 10 (otomatik göç, geri göç yok)
ve taahhütten önce yapılan `--json` düzeltmeleri; nmap'te ham argümanda NSE yasağı (`deep`
profili sabit bir betik seçimiyle çalışır). Sürüm öncesi denetimin güvenlik düzeltmeleri (rc3):
yasak bayrağın tire sayısı ya da önekle aşılamaması, nmap `--proxies`/`--dns-servers` yasağı,
dışlanmış IP'ye çözülen adın her test türünde reddi. rc4: İngilizce arayüz düzeltmeleri.
rc6 (iç deneme): boş seçenek değerinin reddi, arayüz dilinde onay tuşları, `history`'de her zaman
geçerli risk, reddedilen hedefin açıklaması, TUI'de sekmenin kendiliğinden geri dönmemesi;
varsayılan rapor adı artık `report-<UTC zaman>`.
Harici katkıcı doğrulaması için yukarıdaki iki
varyanttan biri seçilir. Bilinen sınırlar yukarıdaki listede.
