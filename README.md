<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-light.svg">
  <img alt="orbis — scope-checked, previewed and evidence-linked recon orchestration" src="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-dark.svg" width="860">
</picture>

**Run your recon tools so that nothing starts outside your scope, nothing runs before you have
seen the exact command, and every result can be traced back to the output that produced it.**

[![PyPI](https://img.shields.io/pypi/v/orbis-recon?color=38BDF8&label=pypi%20orbis-recon)](https://pypi.org/project/orbis-recon/)
[![Python](https://img.shields.io/pypi/pyversions/orbis-recon?color=38BDF8)](https://pypi.org/project/orbis-recon/)
[![License](https://img.shields.io/badge/license-Apache--2.0-34D399)](https://github.com/Serhat-92/orbis/blob/main/LICENSE)
[![CI](https://github.com/Serhat-92/orbis/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Serhat-92/orbis/actions/workflows/ci.yml)

[See it run](#see-it-run) · [Try it in 2 minutes](#try-it-in-2-minutes) ·
[What makes it different](#what-makes-it-different) · [How it works](#how-it-works) ·
[The interface](#the-interface) · [Documentation](#documentation)

**English** · [Türkçe](https://github.com/Serhat-92/orbis/blob/main/README.tr.md)

</div>

> ⚠ **For authorized targets only.** Use orbis on your own systems, in tests you have written
> permission for, in labs and in CTFs. The scope manager is a guard rail, not a legal permit.
> Unauthorized scanning is a crime in many countries (in Türkiye: TCK articles 243–245).
> orbis has no exploit modules and does not build its own vulnerability signature database.

orbis is a command-line tool (with a terminal interface) that drives Nmap, FFUF, WhatWeb, httpx,
Gobuster and DNSx. Every tool output becomes a set of observations that never change; the
inventory of hosts, services, endpoints and findings is derived from those observations, so you
can compare it reliably over time. PyPI distribution name `orbis-recon`; the command and the
Python package are `orbis`.

## See it run

A real session against a local listener on `127.0.0.1:8000`: scope rules, the command preview,
the evidence-linked asset tree, and a target outside the scope being refused before anything runs.

![orbis demo: scope, preview, evidence, refusal](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/orbis-demo.gif)

## Try it in 2 minutes

No Docker, no clone. orbis does not bundle the external tools, so install Nmap from your own
package manager.

```bash
pipx install orbis-recon          # or: pip install orbis-recon
sudo pacman -S nmap               # apt/dnf/brew install nmap — whichever your system uses
orbis doctor                      # which tools are installed, which versions, any wrong programs?
```

In a second terminal, start a target you own — an empty directory is enough:

```bash
mkdir -p /tmp/orbis-target && cd /tmp/orbis-target
python3 -m http.server 8000 --bind 127.0.0.1
```

Back in the first terminal:

```bash
orbis init demo --accept-terms                   # --accept-terms accepts the responsible-use statement
orbis scope add 127.0.0.1 --tests active-discovery
orbis scope add 8000 --kind port                 # only this port, nothing else on the host
orbis scan services 127.0.0.1 --ports 8000       # preview → your approval → run
orbis assets show 127.0.0.1                      # one tree; every fact shows its source
```

The last command prints the inventory with its evidence:

```text
127.0.0.1  localhost
├── First: 2026-12-27 12:03  Last: 2026-12-27 12:03
└── 8000/tcp http  SimpleHTTPServer 0.6
    └── source: scan 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[1])
```

Try a target you did not put in scope — nothing runs:

```text
$ orbis scan services 10.10.10.5 --ports 8000
  10.10.10.5    Target (out of scope: default-deny; will not run)
✖ Rejected: 10.10.10.5: default-deny
```

Next: the [quickstart](https://github.com/Serhat-92/orbis/blob/main/docs/en/quickstart.md) runs
the same flow against the repository lab (web, SSH, DNS and TLS targets on loopback), adds
WhatWeb and FFUF, and writes a report.

## What makes it different

Other projects chain recon tools too. Three things set orbis apart:

| 🔍 Preview | 🧾 Evidence | 🪢 Scope-aware diff |
|---|---|---|
| Before anything runs, orbis shows the exact command, what each parameter means, the scope decision and the coverage it will record. The command that runs is exactly the command you saw. | Every service, endpoint and finding traces back to the scan that produced it, the raw output file, the place in that file and the (masked) command. | Something counts as "removed" only if the new run really covered it and did not find it. A narrower second scan says "unverified" instead of raising a false alarm. |

What that last one looks like. In the lab, `/admin` was deleted, `/secret` was added and the SSH
container was stopped; then the second run covered **only** port 18080, with the same wordlist:

```text
$ orbis diff --last 2 --changes-only
Comparison: scan 0001+0003 → 0004+0005
  STATUS        VARLIK                               AYRINTI
  NEW           http://127.0.0.1:18080/secret        301
  CHANGED       http://127.0.0.1:18080/robots.txt    content_length: 51 → 128
  REMOVED       http://127.0.0.1:18080/admin         (aynı wordlist ile kontrol edildi, bulunamadı)
  UNVERIFIED    127.0.0.1  tcp/12222                 (yeni çalışma bu portu tamamlanmış olarak kapsamadı)
Summary: 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan, 6 değişmeyen
```

`/admin` is REMOVED because the same wordlist checked it and did not find it. SSH really was
stopped, but the second run did not cover port 12222, so orbis says UNVERIFIED instead.

> **Note on language.** The CLI and the terminal interface are Turkish and English
> (`ORBIS_LANG=en`), but a few labels — the ones you can see in the `diff` output above — and the
> HTML/Markdown report are still Turkish in v1.0.0. Translating them is in progress; the output
> above is a real English-locale run, not a mock-up.

## How it works

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-light.svg">
  <img alt="orbis flow: scope, preview, run, observations, inventory, report and diff" src="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-dark.svg" width="680">
</picture>
</div>

More detail: [architecture overview](https://github.com/Serhat-92/orbis/blob/main/docs/en/architecture.md).

## The interface

The same work, keyboard only: `orbis tui` ([docs](https://github.com/Serhat-92/orbis/blob/main/docs/tui.md)).

| Assets: inventory and its sources | Scans: command, exit code, evidence files |
|---|---|
| [![orbis TUI assets pane](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/tui-en-assets.png)](https://github.com/Serhat-92/orbis/blob/main/docs/images/tui-en-assets.png) | [![orbis TUI scans pane](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/tui-en-scans.png)](https://github.com/Serhat-92/orbis/blob/main/docs/images/tui-en-scans.png) |

`orbis report generate --format html` writes a single self-contained HTML file (CSP, no
JavaScript; Markdown and JSON too). Every finding carries its evidence: the raw output file, the
place inside it, the SHA-256 and the masked command.

![A finding in the HTML report, with its evidence file, SHA-256 and command](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/report-evidence.png)

Reports are Turkish in v1.0.0 (see the note above).
[Report documentation](https://github.com/Serhat-92/orbis/blob/main/docs/reports.md) ·
[example report](https://github.com/Serhat-92/orbis/blob/main/docs/examples/lab-report.html).

## Status

`v1.0.0` is the first stable release. What will not break during v1.x — the SDK, the workspace
schema, exit and error codes, the `--json` output of 8 commands and the JSON report — is listed
in [stability.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/stability.md). Changes:
[CHANGELOG](https://github.com/Serhat-92/orbis/blob/main/CHANGELOG.md). What is planned next:
[roadmap](https://github.com/Serhat-92/orbis/blob/main/docs/roadmap.md).

New tool adapters are separate packages and do not touch the core
([plugin guide](https://github.com/Serhat-92/orbis/blob/main/docs/en/plugin-guide/README.md),
template `templates/plugin/`, `orbis.sdk`, 15 contract rules checked by `orbis plugin test`).
Example adapters: [Subfinder](https://github.com/Serhat-92/orbis/blob/main/plugins/orbis-subfinder/README.md)
and [Nuclei](https://github.com/Serhat-92/orbis/blob/main/plugins/orbis-nuclei/README.md).

## Documentation

- [Installation](https://github.com/Serhat-92/orbis/blob/main/docs/en/install.md) ·
  [Quickstart](https://github.com/Serhat-92/orbis/blob/main/docs/en/quickstart.md) ·
  [The lab](https://github.com/Serhat-92/orbis/blob/main/docs/en/lab.md)
- [CLI reference](https://github.com/Serhat-92/orbis/blob/main/docs/en/cli-reference.md) ·
  [CLI basics](https://github.com/Serhat-92/orbis/blob/main/docs/en/cli.md) ·
  [Terminal interface](https://github.com/Serhat-92/orbis/blob/main/docs/tui.md)
- [Architecture](https://github.com/Serhat-92/orbis/blob/main/docs/en/architecture.md) ·
  [Stability promise](https://github.com/Serhat-92/orbis/blob/main/docs/en/stability.md) ·
  [Releasing](https://github.com/Serhat-92/orbis/blob/main/docs/en/releasing.md)
- [Plugin guide](https://github.com/Serhat-92/orbis/blob/main/docs/en/plugin-guide/README.md) ·
  [Workflows](https://github.com/Serhat-92/orbis/blob/main/docs/workflows.md) ·
  [Reports](https://github.com/Serhat-92/orbis/blob/main/docs/reports.md) ·
  [End-to-end records](https://github.com/Serhat-92/orbis/blob/main/docs/demo.md)

Most of the documentation is in Turkish; the core documents above are in English.

<details>
<summary><b>All commands at a glance</b></summary>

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
orbis workflow run web-recon-basic -i target=10.10.10.5 [--dry-run]   # summary + approval, then tasks
orbis workflow approve R-0001 dirs --all · resume · status · history · cancel
orbis --json <command>                         # JSON output for scripts (schemas: docs/en/stability.md)
orbis --quiet <command> · orbis --no-color <command>  # only errors/result · no colour
orbis report generate -f html|json [-o copy] [--diff 0001 0004]
orbis replay 0004 [--parser nmap_xml@2] · orbis replay diff|apply 0004 P-0001   # parse raw output again
orbis assets suggestions · accept|reject S-0001   # "may be the same asset" suggestions; never merges by itself
orbis workspace rebuild                        # recompute everything derived from all observations
orbis tui                                      # terminal interface
```

For parameters that need root (`-sS`, `-O` …), orbis does not run as root. Only the tool process
is elevated, once:

```bash
sudo -v                                        # cache your sudo login (orbis never sees the password)
orbis scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
```

</details>

<details>
<summary><b>Security design</b></summary>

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

**Plugins run code.** When you approve an orbis plugin (`orbis plugin install`), its code runs
with the same rights as orbis: it can read your files, use the network, see the customer data in
your workspace and change scan results. The `verified` mark means the maintainers reviewed that
version; it is not a security boundary. Approve only plugins whose source you have read or whose
publisher you trust; a new version asks for approval again.

Risk status: [docs/risks.md](https://github.com/Serhat-92/orbis/blob/main/docs/risks.md) (in
Turkish). Third-party tools and licenses:
[docs/en/third-party.md](https://github.com/Serhat-92/orbis/blob/main/docs/en/third-party.md).
Isolation and signing research:
[docs/research/plugin-isolation.md](https://github.com/Serhat-92/orbis/blob/main/docs/research/plugin-isolation.md).

</details>

<details>
<summary><b>Development and installing from source</b></summary>

```bash
git clone https://github.com/Serhat-92/orbis && cd orbis
uv sync --extra dev            # or: python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'
orbis doctor

ruff check . && ruff format --check .
mypy
pytest --cov --cov-report=json && python scripts/coverage_gate.py   # unit + property + security + coverage thresholds
```

The repository lab is a few Docker containers that listen on loopback only:
`127.0.0.1:18080` (nginx), `127.0.0.1:12222` (OpenSSH), `127.0.0.1:18443` and `127.0.0.2:18443`
(the same app over TLS), `127.0.0.2:18444` (a different app over TLS) and `127.0.0.1:15353`
(DNS, UDP and TCP).

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
docker compose -f lab/docker-compose.yml down
```

Integration tests run only against this lab (in CI, on every PR). Contributing:
[CONTRIBUTING.md](https://github.com/Serhat-92/orbis/blob/main/CONTRIBUTING.md). Security
reports: privately through
[GitHub security advisories](https://github.com/Serhat-92/orbis/security/advisories/new) (see
[SECURITY.md](https://github.com/Serhat-92/orbis/blob/main/SECURITY.md)).

</details>

## We are looking for feedback

orbis is new: v1.0.0 is its first stable release and it has no outside users yet. The most useful
thing you can do is run the two-minute start above and tell us where it felt wrong — a confusing
message, a missing option, a preview that did not tell you what you needed to know.
[Open an issue](https://github.com/Serhat-92/orbis/issues/new/choose) — a one-line note about
what confused you is enough.

**Writing an adapter?** A new tool is a separate package; the core does not change. Start with
the [plugin guide](https://github.com/Serhat-92/orbis/blob/main/docs/en/plugin-guide/README.md)
and the `templates/plugin/` template, and run `orbis plugin test ./my-plugin`. If you are willing
to do it cold, without help from the maintainers, the
[outside contributor trial](https://github.com/Serhat-92/orbis/blob/main/docs/en/contributor-trial.md)
is written for exactly that: your notes about where you got stuck are the real result.

## License

Apache-2.0 — see [LICENSE](https://github.com/Serhat-92/orbis/blob/main/LICENSE) and
[ADR-0007](https://github.com/Serhat-92/orbis/blob/main/docs/adr/0007-license.md).
