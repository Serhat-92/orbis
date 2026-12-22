# orbis

> A modular reconnaissance and orchestration platform for security testing, **for authorized
> targets only.** PyPI distribution name `orbis-recon`; the command and Python package are
> `orbis`.
>
> Türkçe: [README.tr.md](https://github.com/Serhat-92/orbis/blob/main/README.tr.md)

orbis is a command-line tool that runs security tools (Nmap, FFUF, WhatWeb, httpx, Gobuster,
DNSx) in a way that is **scope-checked**, **previewed** and **evidence-linked**. Each tool output
becomes a set of observations that never change. The inventory of hosts, services, endpoints
and findings is derived from these observations, so you can compare it reliably over time.

> ⚠ **Responsible use.** Use orbis only on your own systems, in tests you have written
> permission for, in labs and in CTFs. The scope manager is a guard rail, not a legal permit.
> Unauthorized scanning is a crime in many countries (in Türkiye: TCK articles 243–245).
> orbis has no exploit modules and does not build its own vulnerability signature database.

## Why orbis?

Other projects chain recon tools too. Three things make orbis different:

- **Preview.** Before anything runs, orbis shows the exact command, what each parameter
  means, the scope decision and the coverage it will record. The command that runs is exactly
  the command you saw.
- **Evidence.** Every service, endpoint and finding in a report traces back to the scan that
  produced it, the raw output file, the place in that file and the (masked) command.
- **Scope-aware diff.** Something counts as "removed" only if the new run really covered it
  and did not find it. A narrower second scan says "unverified" instead of raising a false
  alarm.

## Status

`v1.0.0rc5` (release candidate), **pre-alpha until v1.0.0**: APIs, CLI output and data formats can still change. Breaking changes
are marked in the [CHANGELOG](https://github.com/Serhat-92/orbis/blob/main/CHANGELOG.md). What will not break from v1.0 on (SDK, workspace
schema, exit and error codes, the `--json` output of 8 commands, the JSON report) is listed in
[docs/en/stability.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/stability.md).

- New tool adapters are separate packages; they do not touch the core
  ([plugin guide](https://github.com/Serhat-92/orbis/blob/main/docs/en/plugin-guide/README.md), template `templates/plugin/`, `orbis.sdk`,
  15 contract rules checked by `orbis plugin test`). Example community adapters:
  [Subfinder](https://github.com/Serhat-92/orbis/blob/main/plugins/orbis-subfinder/README.md) and [Nuclei](https://github.com/Serhat-92/orbis/blob/main/plugins/orbis-nuclei/README.md).
- Terminal interface `orbis tui` ([docs/tui.md](https://github.com/Serhat-92/orbis/blob/main/docs/tui.md)), HTML and JSON reports
  ([docs/reports.md](https://github.com/Serhat-92/orbis/blob/main/docs/reports.md)), workflows ([docs/workflows.md](https://github.com/Serhat-92/orbis/blob/main/docs/workflows.md)),
  scope-aware diff, candidates, correlation, findings.
- The interface is in Turkish and English (`ORBIS_LANG=en`). Most documentation is in Turkish;
  the core documents are being translated (see below).
- Roadmap: [docs/roadmap.md](https://github.com/Serhat-92/orbis/blob/main/docs/roadmap.md). End-to-end records with real tools:
  [docs/demo.md](https://github.com/Serhat-92/orbis/blob/main/docs/demo.md).

> **Breaking change in v0.6.0:** external plugins (`orbis.plugins` entry points) are **not
> imported until you approve them** (`orbis plugin install <distribution>`); the `trust:`
> claim in a manifest is ignored; an incompatible `plugin_api` is refused with `E2005`; the
> output of `orbis plugin list` changed. See the [CHANGELOG](https://github.com/Serhat-92/orbis/blob/main/CHANGELOG.md).

## Documentation in English

- [Installation](https://github.com/Serhat-92/orbis/blob/main/docs/en/install.md)
- [Quickstart](https://github.com/Serhat-92/orbis/blob/main/docs/en/quickstart.md): your first scan in the local lab
- [CLI reference](https://github.com/Serhat-92/orbis/blob/main/docs/en/cli-reference.md): every command and option
- [CLI basics](https://github.com/Serhat-92/orbis/blob/main/docs/en/cli.md): language, output modes, exit codes
- [The lab](https://github.com/Serhat-92/orbis/blob/main/docs/en/lab.md): the local test targets
- [Stability promise](https://github.com/Serhat-92/orbis/blob/main/docs/en/stability.md): what will not break from v1.0 on
- [Plugin guide](https://github.com/Serhat-92/orbis/blob/main/docs/en/plugin-guide/README.md): add a new tool as a separate package
- [Architecture overview](https://github.com/Serhat-92/orbis/blob/main/docs/en/architecture.md): the main parts and how a scan flows
- [Releasing](https://github.com/Serhat-92/orbis/blob/main/docs/en/releasing.md): how orbis is published and how to verify a release

## Installation

There is **no stable release yet**: release candidates are on PyPI as pre-releases
(`pip install --pre orbis-recon`), and the first stable release will be v1.0.0. You can also
install from source. orbis does not bundle the external tools. Full steps, tool versions and
settings: [docs/en/install.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/install.md).

```bash
git clone https://github.com/Serhat-92/orbis && cd orbis
python3 -m venv .venv && . .venv/bin/activate && pip install .
orbis doctor                   # which tools are installed, which versions, any wrong programs?
```

## Five-minute start (local lab)

The lab in this repository opens two ports, only on `127.0.0.1`: nginx on `18080` and OpenSSH
on `12222`. Step by step: [docs/en/quickstart.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/quickstart.md).

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait

orbis init lab                                         # workspace + one-time authorized-use statement
orbis scope add 127.0.0.1 --tests active-discovery,active-web
orbis scope add 12222,18080 --kind port                # only the lab ports
orbis scan services 127.0.0.1 --ports 12222,18080      # preview → approve → run
orbis suggest                                          # e.g. [1] whatweb → http://127.0.0.1:18080/
orbis suggest run 1
orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt
orbis assets show 127.0.0.1                            # one tree; each fact shows its source
orbis findings list
orbis report generate --format html                    # reports/…html: one file, CSP, no JS (md and json too)
```

## Comparing changes

In the lab, `/admin` was deleted, `/secret` was added and SSH was stopped. Then Nmap ran again,
only on port 18080, with a **narrower** profile ([full record](https://github.com/Serhat-92/orbis/blob/main/docs/demo.md); the interface
language was Turkish):

```text
$ orbis diff --last 2 --changes-only
Karşılaştırma: tarama 0001+0002+0003 → 0004+0005+0006
  NEW           http://127.0.0.1:18080/secret        301
  CHANGED       http://127.0.0.1:18080/robots.txt    content_length: 51 → 851
  REMOVED       http://127.0.0.1:18080/admin         (aynı wordlist ile kontrol edildi, bulunamadı)
  UNVERIFIED    127.0.0.1  tcp/12222                 (yeni çalışma bu portu tamamlanmış olarak kapsamadı)
Özet: 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan, 8 değişmeyen
```

`/admin` is REMOVED because the same wordlist checked it and did not find it. SSH really was
stopped, but the second scan did not cover port 12222, so orbis shows it as UNVERIFIED, not
REMOVED. The report has the same comparison in its "Changes" section.

## Commands (summary)

Every command and option: [CLI reference](https://github.com/Serhat-92/orbis/blob/main/docs/en/cli-reference.md).

```bash
orbis scope check <target>                     # decision and reason (runs nothing)
orbis scan services <ip> --ports 22,80 --dry-run
orbis scan web <url> --tool whatweb|httpx
orbis scan run ffuf|gobuster|dnsx …
orbis import nmap ./old-scan.xml               # a scan made outside orbis (origin=import)
orbis history · orbis assets list [--type service|endpoint|technology] [--limit N --offset M]
orbis diff 0001 0004 [--type service] [--changes-only] · orbis diff --last 2 [--tool nmap]
orbis scope candidates [accept|reject <value>] # names/IPs found but not yet in or out of scope
orbis assets resolve <ip:tcp/port> --attr product --value nginx   # preferred value when sources disagree
orbis assets merge <canonical> <alias> · orbis assets unmerge <alias>
orbis findings list|show F-0001 · orbis findings status F-0001 false_positive --note "…"
orbis workflow list                                    # templates: web-recon-basic, quick-inventory, dns-recon
orbis workflow validate|show web-recon-basic -i target=10.10.10.5   # validation and risk summary
orbis workflow run web-recon-basic -i target=10.10.10.5 [--dry-run]   # summary + approval, then tasks (docs/workflows.md)
orbis workflow approve R-0001 dirs --all · resume · status · history · cancel
orbis --json <command>                         # JSON output for scripts (schemas: docs/stability.md)
orbis --quiet <command> · orbis --no-color <command>  # only errors/result · no colour
orbis report generate -f html|json [-o copy] [--diff 0001 0004]
orbis replay 0004 [--parser nmap_xml@2] · orbis replay diff|apply 0004 P-0001   # parse raw output again (docs/replay.md)
orbis assets suggestions · accept|reject S-0001   # "may be the same asset" suggestions; never merges by itself (docs/correlation-l3.md)
orbis workspace rebuild                        # recompute everything derived from all observations (docs/performance.md)
orbis tui                                      # terminal interface (docs/tui.md)
```

For parameters that need root (`-sS`, `-O` …), orbis does not run as root. Only the tool
process is elevated, once:

```bash
sudo -v                                        # cache your sudo login (orbis never sees the password)
orbis scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
```

## Plugins

```bash
pip install ./plugins/orbis-nuclei          # you install the package; orbis downloads nothing
orbis plugin list                           # source, trust level, plugin_api, state
orbis plugin install orbis-nuclei           # shows a warning, asks for approval, then loads it
orbis plugin test ./my-plugin --verified    # contract tests for your own plugin
```

> **Plugins run code.** When you approve an orbis plugin (`orbis plugin install`), its code
> runs with the same rights as orbis: it can read your files, use the network, see the customer
> data in your workspace and change scan results. The `verified` mark means the maintainers
> reviewed that version; it is not a security boundary. Approve only plugins whose source you
> have read or whose publisher you trust; a new version asks for approval again. Do not use
> community plugins in workspaces with sensitive customer data.

Isolation and signing research: [docs/research/plugin-isolation.md](https://github.com/Serhat-92/orbis/blob/main/docs/research/plugin-isolation.md).

## Security design (summary)

| Measure | Where |
|---|---|
| Deny by default, exclude always wins, test type and time window | `scope/evaluator.py` |
| Domain name → the resolved IP must be in scope too (network-level actions); IP pinning in Nmap | `scope/evaluator.py`, `scope/resolver.py` |
| No process starts without a `ScopeDecision`; the decision object cannot be forged | `execution/runner.py` |
| No shell, argv tuple, `--` end of options, targets starting with `-` are refused (T1/T2) | `execution/`, `adapters/nmap` |
| `subprocess` only inside `execution/` (Ruff banned-api) | `pyproject.toml` |
| Process group, SIGTERM→SIGKILL, timeout, output size limit | `execution/runner.py` |
| XML with defusedxml (T3), workspace name and path validation (T4) | `parsers/`, `workspace/` |
| Masking (T6), ANSI/OSC cleaning (T9), refusing to run as root (T11) | `security/`, `cli/main.py` |
| Append-only `audit.jsonl` (previews included) | `security/audit.py` |
| Web tools do not follow redirects; flags that read or write files or run commands are forbidden (ffuf `-input-cmd`, WhatWeb `--custom-plugin` …) | `adapters/*/manifest.yaml` |
| Every value in a report is escaped (T8) and masked (T6); reports are written under `reports/` (an extra copy elsewhere only if you ask with `-o`) | `reporting/` |
| No `eval` in suggestion and workflow filters (ADR-006); candidates are never input to suggestions | `workflow/` |
| Workspace and home directory paths are shortened in report commands (`<workspace>`, `~/`) | `reporting/markdown.py` |

Risk status: [docs/risks.md](https://github.com/Serhat-92/orbis/blob/main/docs/risks.md) (in Turkish). Third-party tools and licenses:
[docs/en/third-party.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/third-party.md).

## Development

```bash
ruff check . && ruff format --check .
mypy
pytest --cov --cov-report=json && python scripts/coverage_gate.py   # unit + property + security + coverage thresholds
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait   # only the lab address:ports
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
```

Integration tests run only against the lab (in CI, on every PR). Security reports: privately
through [GitHub security advisories](https://github.com/Serhat-92/orbis/security/advisories/new)
(see [SECURITY.md](https://github.com/Serhat-92/orbis/blob/main/SECURITY.md)). Contributing: [CONTRIBUTING.md](https://github.com/Serhat-92/orbis/blob/main/CONTRIBUTING.md).

## License

Apache-2.0 (see [docs/adr/0007-license.md](https://github.com/Serhat-92/orbis/blob/main/docs/adr/0007-license.md)).
