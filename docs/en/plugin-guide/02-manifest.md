# 02 — Manifest

Türkçe: [02 — Manifest](../../plugin-guide/02-manifest.md)

`src/<package>/manifest.yaml` sits next to the adapter and is the plugin's declaration. orbis
validates it without running any code (`orbis plugin validate .`); schema:
[plugin-manifest-v1.json](../../schemas/plugin-manifest-v1.json).

| Field | Meaning |
|---|---|
| `id` | Adapter ID; `[a-z][a-z0-9_]*`; it cannot clash with a core adapter (E2006) |
| `version` | Plugin version (SemVer) |
| `plugin_api` | `"1"`; an unsupported version is refused with `E2005` |
| `tool.executable` | Executable **name** (not a path, does not start with `-`); users can change it with `tools.<id>.executable` |
| `tool.version_command`, `version_regex`, `supported_versions` | Health check in `orbis doctor` |
| `scope_test_type` | The test type in scope rules (`passive`, `active-discovery`, `active-web` …) |
| `risk` | Default risk; a profile can raise it |
| `target_kinds` | `ip`, `cidr`, `hostname`, `url`; anything else is an `InvalidTargetError` |
| `profiles` | Name → `args`, `risk`, `description`; users choose one with `-p` |
| `forbidden_raw_flags` | Flags that **cannot** be given as raw arguments (Advanced Mode) |
| `output.primary` | `argv_template` (`{workdir}/raw.jsonl`), `format`, `parser` (`name@version`) |
| `coverage` | What was checked ([05](05-coverage.md)) |
| `execution` | `default_timeout`, `max_timeout` (seconds) |
| `knowledge` | `tool_doc` and `params_dir` ([06](06-kb.md)) |
| `consumes`, `produces`, `capabilities` | What it takes, what it gives, what it does (known values below) |

## Known values: `consumes`, `produces`, `capabilities`, `coverage.check`

The schema defines these fields as lists of free text (there is no enum); the values below are
the ones the core and the community adapters use in v1.0. A new value is valid, but the core
only understands the ones whose meaning is written here.

| Field | Known values | What the core does with them |
|---|---|---|
| `consumes` | `network_target` (IP, CIDR, name), `web_service` (URL), `hostname` | The static workflow check: can this step's input be fed by what the previous step produces? `network_target` ← `host`, `hostname`; `web_service` ← `service`, `endpoint`, `url`; `hostname` ← `hostname`. An unknown value is fed only by the same name. |
| `produces` | `host`, `service`, `endpoint`, `technology`, `hostname`, `finding`, `os_guess` | If `entity` is not given, `builtin/select` picks the first one produced, in this order: `service`, `endpoint`, `technology`, `hostname`, `host`. `finding` and `os_guess` are for information (they cannot be selected). |
| `capabilities` | `host_discovery`, `port_discovery`, `service_detection`, `http_probe`, `technology_detection`, `content_discovery`, `dns_resolution`, `wildcard_detection`, `vulnerability_scanning`, `subdomain_enumeration` | A declaration only: the v1.0 core does not read this field, and nothing is decided from it. |
| `coverage[].check` | `tcp_ports`, `udp_ports`, `sctp_ports`, `service_version`, `web_paths`, `web_tech`, `http_probe`, `dns_resolve`, `nuclei_templates`, `subdomains_passive` | For the port checks (`tcp_ports`, `udp_ports`, `sctp_ports`, `service_version`) the domain is a port list (`ports:22,80`); for `web_paths` two runs are compared only if the domain is exactly the same. The others are a "this was checked" claim for a target ([05](05-coverage.md)). |

## Forbidden flags

A user must **not** be able to use raw arguments to make the tool read files, write files, read
its own target list, run commands or load a configuration file. Add every such option from the
tool's manual to `forbidden_raw_flags`; the platform adds the output flag itself.
`orbis plugin test` refuses an empty list and a forbidden flag in a profile (SDK008). Some flags
are forbidden for every plugin (for example `-iL`, `-oN`): the manifest does not accept them in
profiles.

## Risk and test type

`risk` decides the user's approval flow (`passive` < `active-light` < `active` < `intrusive`).
Write what the tool really does: profiles that send extra requests, submit forms or try
payloads have a higher risk. `scope_test_type` decides whether the scope allows this scan; a
wrong declaration makes the scope check meaningless.

The core also checks this at run time (ADR-013): the risk of the command that `build()` produces
cannot be lower than what the profile and `param_risk_overrides` give. The test type is either
the one in the manifest or the most restrictive one (`intrusive`); a command that switches to
another type does not run (`E2009`).

## Permission declaration (`permissions`, optional)

```yaml
permissions:
  network: none            # or ["api.example.com:443"]
  read: []                 # paths to read (information)
  write: []
  env: [MYTOOL_TOKEN]      # extra variables the plugin may set with env_overrides
  subprocess: false
```

In v1.0 this section is **declarative**: `orbis plugin install` shows it before approval but
does not enforce it. Enforcement comes with the plugin host and the Linux sandbox
(ADR-010/011, v1.1).

The only part with an effect is `env`: the plugin may set the variables declared here with
`env_overrides`. Variables that carry the tool's own name (for example `DISABLE_NUCLEI_…`) and
`LANG`, `LC_ALL`, `NO_COLOR`, `TERM`, `COLUMNS` are allowed without a declaration. Path, loader
and proxy variables (`PATH`, `LD_*`, `PYTHON*`, `*_PROXY` …) are refused even if declared.

## The health check must not open network connections (rule)

`orbis doctor`, and the suggestions shown after every scan, run a health check to learn the
tool's version. **The health check must never open a network connection.** This includes an
**attempt** to connect to any outside address, not only to the target.

Some tools try to connect out even when asked for their version. Example: ProjectDiscovery's Go
tools (dnsx, httpx, nuclei, subfinder) make a UDP connect to `[2001:4860:4860::8888]:53` at
startup, before they read their flags. This also happens with `-version`, `-h` and `-duc`. For
such a tool:

```yaml
tool:
  executable: mytool
  version_command: ["-version", "-duc"]
  version_regex: "Current Version: v?([0-9.]+)"
  go_module: github.com/example/mytool   # the version is read from the binary's Go build info
```

- **If `go_module` is given**, orbis reads the version from the build information embedded in
  the Go binary and **never runs the tool**. Files installed with `go install` have this
  information. A simple distribution wrapper of the form `exec /absolute/path "$@"` is followed
  one level.
  - If the file is not a Go binary, or is a different module: "not the expected tool" (error).
  - If it is the right module but has no version (`(devel)`): "version unknown" (warning).
  - orbis does not fall back to running the binary.
- For a tool that is **not written in Go** but uses the network in its version query:
  `version_probe_offline: true`. The version command runs only in an empty network namespace
  (`unshare -rn`); if that is not available, it does not run ("version unknown").

To see whether your tool's version query uses the network:
`strace -f -e trace=socket,connect <tool> -version`. orbis's own tests run the health check of
every registered adapter from scratch in a namespace without network, and check that there is
no connection attempt (`tests/integration/test_health_offline.py`).
