# Third-party tools and licenses

Türkçe: [Üçüncü taraf araçlar](../third-party.md)

orbis **does not bundle or distribute** external tools. It only calls the binaries that users
install on their own systems, as separate processes, and reads their output (spec 18.2). The
licenses below belong to those tools; orbis's license (Apache-2.0) does not cover them.

## Tools orbis calls

| Tool | License | How it is used | Note |
|---|---|---|---|
| Nmap | NPSL (Nmap Public Source License) | The installed `nmap` binary is called | NPSL sets conditions for products that redistribute Nmap; orbis does not distribute Nmap. |
| FFUF | MIT | The installed `ffuf` binary | |
| Gobuster | Apache-2.0 | The installed `gobuster` binary | |
| WhatWeb | GPL-2.0 | The installed `whatweb` program | No GPL code is included in orbis; it runs as a separate process. |
| httpx (ProjectDiscovery) | MIT | The installed `httpx` binary | The Python `httpx` CLI is a different project. Update checks are off with `-duc`. |
| dnsx (ProjectDiscovery) | MIT | The installed `dnsx` binary | Update checks are off with `-duc`; queries go only to the given resolver (`-r`). |

## Tools called by community adapters (`plugins/`, separate packages)

| Tool | License | How it is used | Note |
|---|---|---|---|
| Nuclei (ProjectDiscovery) | MIT | The installed `nuclei` binary (the `orbis-nuclei` plugin) | `-duc -ni -ept dns,whois` are required; templates come from the user's `nuclei-templates` folder or a local path with `-t`; orbis does not download or bundle templates. `plugins/orbis-nuclei/lab-templates` in this repository belongs to orbis (Apache-2.0). |
| Subfinder (ProjectDiscovery) | MIT | The installed `subfinder` binary (the `orbis-subfinder` plugin) | `-duc` is required; the API keys of passive sources are in the tool's own configuration; orbis does not read them. |

## Lab images (test environment only, `lab/docker-compose.yml`)

| Image | License | Pinned digest (multi-arch index) | Note |
|---|---|---|---|
| `nginx:1.27-alpine` | BSD-2-Clause (nginx) | `sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10` | Web target with a known state |
| `coredns/coredns:1.12.1` | Apache-2.0 | `sha256:e8c262566636e6bc340ece6473b0eed193cad045384401529721ddbe6463d31c` | Lab DNS; no forward plugin, no query leaves the lab |
| `linuxserver/openssh-server:latest` | GPL-3.0 (image), OpenSSH: BSD-style | `sha256:8cdd15198d23b44b2d5f2c229927f02f02a4cdce2e11cb430d0ef406160fb210` | Lab SSH target |

Images are pinned in `lab/docker-compose.yml` by **tag + digest** (`name:tag@sha256:…`). Docker
uses the digest, not the tag: if the tag moves to other content, the lab does not change.
`tests/unit/test_workflow_pins.py` checks that every image is pinned by digest.

To update (maintainer; registry metadata only, no image is pulled):

```bash
repo=coredns/coredns; tag=1.12.1
tok=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$repo:pull" | jq -r .token)
curl -sI -H "Authorization: Bearer $tok" \
  -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' \
  "https://registry-1.docker.io/v2/$repo/manifests/$tag" | grep -i docker-content-digest
```

(For `nginx`, the repository name is `library/nginx`.) The new digest is written to the compose
file and recorded in the CHANGELOG.

## Python dependencies (direct)

| Package | License |
|---|---|
| typer | MIT |
| rich | MIT |
| pydantic | MIT |
| PyYAML | MIT |
| SQLAlchemy | MIT |
| Alembic | MIT |
| defusedxml | PSF-2.0 |
| platformdirs | MIT |
| Jinja2 | BSD-3-Clause |
| dnspython | ISC |
| Textual | MIT |

Locked versions are in `uv.lock`; CI scans for known vulnerabilities with `pip-audit`.
