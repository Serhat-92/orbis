# The lab

Türkçe: [Laboratuvar ortamı](../../lab/README.md)

Targets with a known state, for the integration tests and the [quickstart](quickstart.md)
(spec 17.6). The files are in [`lab/`](../../lab/).

| Target | Address | Known state |
|---|---|---|
| web-static (nginx) | http://127.0.0.1:18080/ | `/admin/` (200), `/backup/` (403), `/uploads/`, `/assets/`, `robots.txt` |
| app A (same nginx, TLS) | https://127.0.0.1:18443/ and https://127.0.0.2:18443/ | Same content, same certificate (`a`), same `favicon.ico`: correlation level 3 "same application" |
| app B (same nginx, TLS) | https://127.0.0.2:18444/ | Different content, different certificate (`b`), different favicon: a negative example. Its 404 page is the same as A's (a favicon false-positive test) |
| ssh | 127.0.0.1:12222 | OpenSSH, password login off |
| dns (CoreDNS) | 127.0.0.1:15353 (UDP+TCP) | Zones `lab.example` and `partner.example`; no forwarding (names outside the lab get REFUSED) |

```bash
lab/gen-certs.sh                      # TLS certificates (lab/certs/, NEVER committed)
docker compose -f lab/docker-compose.yml up -d
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
docker compose -f lab/docker-compose.yml down
```

Without `ORBIS_LAB_URL` / `ORBIS_LAB_DNS`, the integration tests are skipped; in CI
(`ORBIS_LAB_REQUIRED=1`) they fail. Tools run only against the lab.

**The lab targets are exactly and only these address:ports:** `127.0.0.1:{18080,18443,12222,15353}`
and `127.0.0.2:{18443,18444}`. `127.0.0.2` is only for the "two hosts, same application"
scenario (loopback on Linux); the rest of `127.0.0.0/8` is not part of the lab. The network
guard (`tests/netguard.py`, `LAB_ENDPOINTS`) and the scope of the integration tests
(`tests/integration/conftest.py`) use this list.

**TLS certificates** are made with `openssl` by `lab/gen-certs.sh` every time the lab starts
(the same script locally and in CI); `lab/certs/` is in `.gitignore`, and the private key never
enters the repository. CN/SAN are only `localhost`, `127.0.0.1`, `127.0.0.2`; valid for 2 days,
self-signed.

`wordlist-small.txt` is small on purpose: it has paths that exist and paths that do not.

## DNS zones (`lab/coredns/`)

| Name | Answer | Scenario |
|---|---|---|
| `web`, `ssh`, `ns` | 127.0.0.1 | In scope |
| `ext` | 198.51.100.7 | The name is in scope, the IP is not: a network scan must be refused (no packet is sent to this address) |
| `alias` | CNAME → `web` | A chain inside the scope |
| `saas` | CNAME → `svc.partner.example` (198.51.100.8) | The end of the chain is out of scope: a warning |
| `v6` | AAAA 2001:db8::10 | An IPv4 scope does not cover IPv6 |
| `*.wild` | 127.0.0.1 | Wildcard DNS: flagged, does not flood the candidate list |
| `missing` | NXDOMAIN | |

To capture fixtures again:
`ORBIS_LAB_URL=… ORBIS_LAB_DNS=127.0.0.1:15353 python scripts/capture_fixtures.py dnsx`,
or the **Capture fixtures** workflow in GitHub Actions.
