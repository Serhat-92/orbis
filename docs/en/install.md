# Installation

CI runs the marked commands on this page after installing only the orbis package into a clean
environment (`scripts/guide_walk.py`).

orbis is a Python command-line program. It runs external security tools (Nmap, FFUF,
WhatWeb, httpx, Gobuster, DNSx), but it does not bundle them: you install them yourself.

> **Pre-alpha.** APIs, CLI output and data formats can still change; breaking changes are
> marked in the [CHANGELOG](../../CHANGELOG.md). What stays stable from v1.0 is listed in
> [stability.md](stability.md).

## Requirements

- Linux. CI tests on Ubuntu; other systems are not tested.
- Python 3.12 or newer.
- `git`.
- Docker, only if you want to use the local lab ([Quickstart](quickstart.md)).

## Install orbis

There is **no stable release yet**. Release candidates are on PyPI as pre-releases. Until
v1.0.0, `pip install orbis-recon` also installs the newest release candidate, because pip falls
back to pre-releases when a project has no stable release. Be explicit:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install --pre orbis-recon
```

Or install it from source:

```bash
git clone https://github.com/Serhat-92/orbis && cd orbis
python3 -m venv .venv && . .venv/bin/activate
pip install .
```

Check that the command works:

<!-- guide-walk -->
```bash
orbis --version
```

With [uv](https://docs.astral.sh/uv/), `uv sync` creates the same environment in `.venv`.
To work on orbis itself, install the development extras: `pip install -e '.[dev]'` or
`uv sync --extra dev`.

## Install the external tools

You only need the tools you want to use. The versions below are the ones CI tests with.

| Tool | Tested version | How to get it |
|---|---|---|
| Nmap | distribution package | `apt install nmap` (or your package manager) |
| Gobuster | distribution package | `apt install gobuster` |
| FFUF | 2.3.0 | release binary from [github.com/ffuf/ffuf/releases](https://github.com/ffuf/ffuf/releases) |
| httpx | 1.13.0 | `go install github.com/projectdiscovery/httpx/cmd/httpx@v1.13.0` |
| DNSx | 1.3.1 | `go install github.com/projectdiscovery/dnsx/cmd/dnsx@v1.3.1` |
| WhatWeb | 0.6.4 | `git clone --branch v0.6.4 https://github.com/urbanadventurer/WhatWeb` (needs Ruby) |

Some distribution packages are a problem:

- The `whatweb` 0.6.3 package on Ubuntu 26.04 does not start (it cannot find its own
  libraries). Use the upstream v0.6.4 release.
- The Python package `httpx` also installs a program called `httpx`. It is a different tool.
  `orbis doctor` detects this and tells you.

## Check the installation

```bash
orbis doctor
```

`orbis doctor` shows which tools it found, their versions, and programs that have the right
name but are the wrong tool. It exits with code 1 if a tool is missing or is the wrong
program, so you can use it in scripts.

## Tell orbis where a tool is

If a tool is not on your `PATH`, or `orbis doctor` found the wrong program, give its path:

<!-- guide-walk -->
```bash
orbis config set tools.httpx.executable ~/go/bin/httpx
```

The same setting works as an environment variable: `ORBIS_TOOLS_HTTPX_EXECUTABLE`. The
settings file is `~/.config/orbis/config.toml`; environment variables (`ORBIS_*`) win over it.

## Wordlists

FFUF and Gobuster need a wordlist. orbis does not ship wordlists. If
[SecLists](https://github.com/danielmiessler/SecLists) is in one of these places, orbis finds
it:

- `/usr/share/seclists`
- `/usr/share/wordlists/seclists`
- `/opt/SecLists`
- `/opt/homebrew/share/seclists`

Otherwise, set a wordlist for each profile (`fast`, `standard`, `deep`):

```bash
orbis config set wordlists.web.standard /path/to/wordlist.txt
```

You can also pass one per scan: `--wordlist`.

## Language

The interface is in Turkish and English. To use English:

<!-- guide-walk -->
```bash
orbis config set ui.language en      # or, for one command: ORBIS_LANG=en orbis …
```

Without a setting, orbis follows your system language (`LANG` and similar) and falls back to
Turkish.

## Root

orbis refuses to run as root. Some Nmap options need root (`-sS`, `-O`). For those, orbis
runs only the tool with `sudo`, once, and asks you first:

```bash
sudo -v                                        # cache your sudo login; orbis never sees the password
orbis scan services 127.0.0.1 --ports 12222 --advanced --raw-args "-sS" --sudo
```

Next: [Quickstart](quickstart.md).
