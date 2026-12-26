# Quickstart: your first scan in the local lab

Türkçe: [Hızlı başlangıç](../quickstart.md)

This page takes about five minutes. You scan a small lab that runs on your own machine,
look at what orbis found, and write a report. You need orbis and the external tools installed
first: see [Installation](install.md).

Run every command from the root of the orbis repository (the folder you cloned). The lab
files (`lab/…`) are there.

## 1. Start the lab

The lab is a set of Docker containers ([details](lab.md)). It listens only on loopback
addresses:

| Address:port | What |
|---|---|
| `127.0.0.1:18080` | web server (HTTP); a target of the scans on this page |
| `127.0.0.1:12222` | SSH server; a target of the scans on this page |
| `127.0.0.1:18443`, `127.0.0.2:18443` | the same application over TLS (correlation level 3) |
| `127.0.0.2:18444` | a different application over TLS (a negative example) |
| `127.0.0.1:15353` (UDP+TCP) | DNS (CoreDNS, `lab.example`) |

This page scans only the first two. The scope keeps the others out: `127.0.0.2` is not in it,
and the port rule leaves out the other ports of `127.0.0.1`.

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
```

## 2. Create a workspace and set the scope

A workspace holds the scans, raw outputs and results of one engagement. orbis scans nothing
that is outside the scope you define.

<!-- guide-walk -->
```bash
orbis init lab --accept-terms                          # workspace + one-time authorized-use statement
orbis scope add 127.0.0.1 --tests active-discovery,active-web
orbis scope add 12222,18080 --kind port                # only the lab ports
```

`--accept-terms` accepts the authorized-use statement without a prompt. Without it, orbis asks
you once.

## 3. Preview, then run a service scan

`--dry-run` shows the exact command, what each parameter means and the scope decision. Nothing
runs.

<!-- guide-walk -->
```bash
orbis scan services 127.0.0.1 --ports 12222,18080 --dry-run
orbis scan services 127.0.0.1 --ports 12222,18080 --yes
```

Without `--yes`, orbis shows the same preview and asks for your approval before it runs the
tool. `--yes` never skips the approval for intrusive tests or for `sudo`.

## 4. Follow the suggestions

After the scan, orbis suggests next steps, for example a WhatWeb scan of the web server it
found.

<!-- guide-walk -->
```bash
orbis suggest                                          # e.g. [1] whatweb → http://127.0.0.1:18080/
orbis suggest run 1 --yes
orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt --yes
```

## 5. Look at the results and write a report

<!-- guide-walk -->
```bash
orbis assets show 127.0.0.1                            # one tree; each fact shows its source
orbis findings list
orbis report generate --format html                    # one HTML file in the workspace's reports/
```

Every service, endpoint and finding in the report links back to the scan, the raw output file
and the place in that file where it came from.

## The same flow in the terminal interface

You can do the same with the keyboard only (`n` new, `ctrl+s` sends a form, `Enter` runs the
action on the selected row, `?` lists all shortcuts):

```bash
orbis tui                      # Scans: n → ctrl+s → preview → y · Dashboard: Enter on a suggestion · Reports: n → ctrl+s
```

## The same discovery as one workflow

A workflow runs several steps in order. The FFUF step asks for approval: `y` yes, `a` all of
this step, `n` no, `l` later (Enter means no).

```bash
orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080
```

## Good to know

- With a port rule in the scope, a scan that does not give its ports (for example
  `--profile fast`, the 100 most common ports) is refused before it runs. It cannot touch
  other services on the same machine.
- Stop the lab when you are done:
  `docker compose -f lab/docker-compose.yml down`.
- Next: [CLI reference](cli-reference.md) for every command and option.
