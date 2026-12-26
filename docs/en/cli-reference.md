# CLI reference

> Generated from the command tree by `scripts/cli_reference.py`; do not edit by hand.
>
> Other language: [Türkçe](../cli-reference.md).

## `orbis`

Modular cybersecurity reconnaissance and orchestration platform — for authorized targets only.

```text
orbis [OPTIONS] COMMAND [ARGS]...
```

| Options | |
|---|---|
| `-w, --workspace <str>` | Workspace for this command |
| `--i-know-what-i-am-doing` | Allow running as root (not recommended) |
| `--version` | Print the version and exit |
| `--json` | Machine-readable JSON output |
| `-q, --quiet` | Only errors and the result (exit code, --json output) |
| `--no-color` | Output without colour (same as NO_COLOR) |

| Commands | |
|---|---|
| `init` | Create a new workspace and make it active. |
| `history` | Scan history. |
| `doctor` | Health check of tools and adapters. |
| `diff` | Compare two runs, scope-aware (New / Changed / Removed / Unverified). |
| `tui` | Open the terminal interface (keyboard: ? lists all shortcuts). |
| `workspace` | Workspace management. |
| `scope` | Authorized target scope. |
| `scan` | Start a scan (preview + scope + approval). |
| `assets` | Derived asset inventory. |
| `findings` | Findings and their status life cycle. |
| `workflow` | Workflow definitions (Phase 4: validation and summary). |
| `kb` | Built-in knowledge base. |
| `suggest` | Next-step suggestions (workflow v1). |
| `report` | Report generation. |
| `import` | Import external scans. |
| `config` | User configuration (config.toml). |
| `plugin` | Plugins: discovery, validation, acknowledgement. |
| `replay` | Re-parse raw output without touching the target (replay). |

### `orbis init`

Create a new workspace and make it active.

```text
orbis init [OPTIONS] {name}
```

| Arguments | |
|---|---|
| `name <str>` | Workspace name (a-z, 0-9, . _ -) [required] |

| Options | |
|---|---|
| `--advanced` | Start in Advanced Mode |
| `--accept-terms` | Accept the authorized-use statement non-interactively |

### `orbis history`

Scan history.

```text
orbis history [OPTIONS]
```

| Options | |
|---|---|
| `--limit <int range>` | [default: 30; x>=1] |
| `--offset <int range>` | Number of records to skip from the start [default: 0; x>=0] |

### `orbis doctor`

Health check of tools and adapters.

```text
orbis doctor [OPTIONS]
```

### `orbis diff`

Compare two runs, scope-aware (New / Changed / Removed / Unverified).

```text
orbis diff [OPTIONS] [old] [new]
```

| Arguments | |
|---|---|
| `old <str>` | Old scan(s): 0001 or 0001,0002 |
| `new <str>` | New scan(s) |

| Options | |
|---|---|
| `--last <int>` | Last two runs: for each tool+target, the latest scan against the one before it |
| `--tool <str>` | With --last: only this tool |
| `--type <list[host\|service\|endpoint\|technology]>` | Only these entity types (may be given more than once) |
| `--changes-only` | Hide UNCHANGED rows |

### `orbis tui`

Open the terminal interface (keyboard: ? lists all shortcuts).

```text
orbis tui [OPTIONS]
```

### `orbis workspace`

Workspace management.

```text
orbis workspace [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `list` | List workspaces. |
| `use` | Select the active workspace. |
| `info` | Summary of the active workspace. |
| `rebuild` | Recompute everything derived from all observations (inventory, scope, conflicts, findings). |

#### `orbis workspace list`

List workspaces.

```text
orbis workspace list [OPTIONS]
```

#### `orbis workspace use`

Select the active workspace.

```text
orbis workspace use [OPTIONS] {name}
```

| Arguments | |
|---|---|
| `name <str>` | Workspace name [required] |

#### `orbis workspace info`

Summary of the active workspace.

```text
orbis workspace info [OPTIONS]
```

#### `orbis workspace rebuild`

Recompute everything derived from all observations (inventory, scope, conflicts, findings).

Derivation after scans is incremental; this command is a full re-evaluation. Decisions (finding statuses, merges, resolutions, suggestion decisions) are kept. Uses no network.

```text
orbis workspace rebuild [OPTIONS]
```

### `orbis scope`

Authorized target scope.

```text
orbis scope [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `add` | Add an include rule to the scope. |
| `exclude` | Exclude a target (exclude always wins). |
| `remove` | Remove a rule. |
| `list` | List scope rules. |
| `check` | Show the scope decision for a target (runs nothing). |
| `candidates` | Discovered names and IPs waiting for a scope decision (candidate flow). |

#### `orbis scope add`

Add an include rule to the scope.

```text
orbis scope add [OPTIONS] {target}
```

| Arguments | |
|---|---|
| `target <str>` | IP, CIDR, domain name, *.wildcard, URL or port list [required] |

| Options | |
|---|---|
| `--tests <str>` | e.g. active-discovery,active-web |
| `--kind <domain\|wildcard\|ip\|cidr\|url\|port>` | Set the rule kind explicitly |
| `--note <str>` | Note to store with the rule |
| `-y, --yes` | Skip the wide-CIDR confirmation |

#### `orbis scope exclude`

Exclude a target (exclude always wins).

```text
orbis scope exclude [OPTIONS] {target}
```

| Arguments | |
|---|---|
| `target <str>` | IP, CIDR, domain name, *.wildcard, URL or port list [required] |

| Options | |
|---|---|
| `--kind <domain\|wildcard\|ip\|cidr\|url\|port>` |  |
| `--note <str>` | Note to store with the rule |

#### `orbis scope remove`

Remove a rule.

```text
orbis scope remove [OPTIONS] {rule_id}
```

| Arguments | |
|---|---|
| `rule_id <str>` | Rule ID, e.g. r1 (scope list) [required] |

#### `orbis scope list`

List scope rules.

```text
orbis scope list [OPTIONS]
```

#### `orbis scope check`

Show the scope decision for a target (runs nothing).

```text
orbis scope check [OPTIONS] {target}
```

| Arguments | |
|---|---|
| `target <str>` | Target: IP, domain name or URL [required] |

| Options | |
|---|---|
| `--test <passive\|active-discovery\|active-web\|intrusive>` | Test type [default: active-discovery] |
| `--ports <str>` | Port list, e.g. 22,80 (also checked against port rules) |

#### `orbis scope candidates`

Discovered names and IPs waiting for a scope decision (candidate flow).

```text
orbis scope candidates [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `accept` | Add a candidate to the scope (new include rule). |
| `reject` | Exclude a candidate (new exclude rule). |

#### `orbis scope candidates accept`

Add a candidate to the scope (new include rule).

```text
orbis scope candidates accept [OPTIONS] {value}
```

| Arguments | |
|---|---|
| `value <str>` | Candidate name or IP (from scope candidates) [required] |

| Options | |
|---|---|
| `--tests <str>` | e.g. active-discovery,active-web |
| `--note <str>` | Note to store with the rule |

#### `orbis scope candidates reject`

Exclude a candidate (new exclude rule).

```text
orbis scope candidates reject [OPTIONS] {value}
```

| Arguments | |
|---|---|
| `value <str>` | Candidate name or IP (from scope candidates) [required] |

| Options | |
|---|---|
| `--note <str>` | Note to store with the rule |

### `orbis scan`

Start a scan (preview + scope + approval).

```text
orbis scan [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `services` | Port and service discovery (Nmap). |
| `web` | Web technology detection (WhatWeb or httpx). |
| `run` | Run a specific adapter directly. |

#### `orbis scan services`

Port and service discovery (Nmap).

```text
orbis scan services [OPTIONS] {targets}...
```

| Arguments | |
|---|---|
| `targets... <list[str]>` | IP, CIDR or domain name [required] |

| Options | |
|---|---|
| `-p, --profile <str>` | fast \| standard \| deep \| custom [default: standard] |
| `--ports <str>` | Open port list, e.g. 22,80,8000-8100 |
| `--raw-args <str>` | Advanced Mode: extra nmap arguments |
| `--advanced` | Advanced Mode for this command |
| `--dry-run` | Preview only, do not run |
| `-y, --yes` | Skip approval (except INTRUSIVE and sudo) |
| `--explain / --no-explain` | Show parameter explanations (default: on, except in Advanced Mode) |
| `--timeout <int>` | Timeout in seconds (if not given, the profile's value) |
| `--sudo` | For parameters that need root, run only the tool with sudo |

#### `orbis scan web`

Web technology detection (WhatWeb or httpx).

```text
orbis scan web [OPTIONS] {urls}...
```

| Arguments | |
|---|---|
| `urls... <list[str]>` | http(s) URLs [required] |

| Options | |
|---|---|
| `-t, --tool <str>` | whatweb \| httpx [default: whatweb] |
| `-p, --profile <str>` | [default: standard] |
| `--raw-args <str>` | Advanced Mode: extra raw arguments for the tool; forbidden flags are refused |
| `--advanced` | Advanced Mode for this command |
| `--dry-run` | Preview only, do not run |
| `-y, --yes` | Skip approval (except INTRUSIVE and sudo) |
| `--explain / --no-explain` | Show parameter explanations (default: on, except in Advanced Mode) |
| `--timeout <int>` | Timeout in seconds (if not given, the profile's value) |
| `--favicon` | httpx: also probe /favicon.ico on each URL's own origin as a separate target (correlation level 3; with its own scope decision) |

#### `orbis scan run`

Run a specific adapter directly.

```text
orbis scan run [OPTIONS] {adapter} {targets}...
```

| Arguments | |
|---|---|
| `adapter <str>` | Adapter: nmap, ffuf, gobuster, whatweb, httpx … [required] |
| `targets... <list[str]>` | Target(s) [required] |

| Options | |
|---|---|
| `-p, --profile <str>` | [default: standard] |
| `-w, --wordlist <path>` | Wordlist (ffuf, gobuster) |
| `--ports <str>` | Port list, e.g. 22,80,8000-8100 (nmap only) |
| `--raw-args <str>` | Advanced Mode: extra raw arguments for the tool; forbidden flags are refused |
| `--advanced` | Advanced Mode for this command |
| `--dry-run` | Preview only, do not run |
| `-y, --yes` | Skip approval (except INTRUSIVE and sudo) |
| `--explain / --no-explain` | Show parameter explanations (default: on, except in Advanced Mode) |
| `--timeout <int>` | Timeout in seconds (if not given, the profile's value) |
| `--sudo` | For parameters that need root, run only the tool with sudo |

### `orbis assets`

Derived asset inventory.

```text
orbis assets [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `list` | List assets (page by page with --limit/--offset; the order does not change). |
| `show` | Asset tree and its sources (evidence chain). |
| `resolve` | Choose the preferred value of a conflicting attribute (observations are not deleted). |
| `merge` | Link two records as the same asset. |
| `unmerge` | Undo a merge. |
| `suggestions` | Correlation level 3: 'these two records may be the same asset' suggestions. |

#### `orbis assets list`

List assets (page by page with --limit/--offset; the order does not change).

```text
orbis assets list [OPTIONS]
```

| Options | |
|---|---|
| `--type <str>` | host \| service \| endpoint \| technology [default: host] |
| `--limit <int range>` | At most this many records [x>=1] |
| `--offset <int range>` | Number of records to skip from the start [default: 0; x>=0] |

#### `orbis assets show`

Asset tree and its sources (evidence chain).

```text
orbis assets show [OPTIONS] {ip}
```

| Arguments | |
|---|---|
| `ip <str>` | IP address [required] |

#### `orbis assets resolve`

Choose the preferred value of a conflicting attribute (observations are not deleted).

```text
orbis assets resolve [OPTIONS] {service}
```

| Arguments | |
|---|---|
| `service <str>` | Service: 192.0.2.10:tcp/80 or 192.0.2.10:80 [required] |

| Options | |
|---|---|
| `--attr <str>` | state \| product \| version [required] |
| `--value <str>` | One of the observed values |
| `--note <str>` | Why this value (written to the audit log) |
| `--clear` | Remove the resolution; the reliability table applies |

#### `orbis assets merge`

Link two records as the same asset. Reversible; does not widen the scope.

```text
orbis assets merge [OPTIONS] {canonical} {alias}
```

| Arguments | |
|---|---|
| `canonical <str>` | Canonical record (IP or name) [required] |
| `alias <str>` | Record to link to the canonical record [required] |

| Options | |
|---|---|
| `--note <str>` | Note to store with the decision |

#### `orbis assets unmerge`

Undo a merge.

```text
orbis assets unmerge [OPTIONS] {alias}
```

| Arguments | |
|---|---|
| `alias <str>` | Alias record to detach [required] |

#### `orbis assets suggestions`

Correlation level 3: 'these two records may be the same asset' suggestions. Never merges on its own; accept = assets merge, reject is permanent.

```text
orbis assets suggestions [OPTIONS] COMMAND [ARGS]...
```

| Options | |
|---|---|
| `--state <str>` | open \| accepted \| rejected \| all (default: open) [default: open] |

| Commands | |
|---|---|
| `accept` | Accept a suggestion: merges the two records (assets merge); to undo: assets unmerge. |
| `reject` | Reject a suggestion: the decision is recorded and the same pair is never suggested again. |

#### `orbis assets suggestions accept`

Accept a suggestion: merges the two records (assets merge); to undo: assets unmerge.

```text
orbis assets suggestions accept [OPTIONS] {short_id}
```

| Arguments | |
|---|---|
| `short_id <str>` | Suggestion ID (S-0001) [required] |

| Options | |
|---|---|
| `--canonical <str>` | Canonical record (default: A in the suggestion) |
| `--note <str>` | Note to store with the decision |

#### `orbis assets suggestions reject`

Reject a suggestion: the decision is recorded and the same pair is never suggested again.

```text
orbis assets suggestions reject [OPTIONS] {short_id}
```

| Arguments | |
|---|---|
| `short_id <str>` | Suggestion ID (S-0001) [required] |

| Options | |
|---|---|
| `--note <str>` | Note to store with the decision |

### `orbis findings`

Findings and their status life cycle.

```text
orbis findings [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `list` | List findings (page by page with --limit/--offset; the order does not change). |
| `show` | Finding details, evidence chain and status history. |
| `status` | Change a finding's status (recorded and audited). |

#### `orbis findings list`

List findings (page by page with --limit/--offset; the order does not change).

```text
orbis findings list [OPTIONS]
```

| Options | |
|---|---|
| `--status <str>` | open \| confirmed \| resolved \| false_positive \| accepted_risk |
| `--severity <str>` | info \| low \| … \| critical |
| `--limit <int range>` | At most this many records [x>=1] |
| `--offset <int range>` | Number of records to skip from the start [default: 0; x>=0] |

#### `orbis findings show`

Finding details, evidence chain and status history.

```text
orbis findings show [OPTIONS] {finding_id}
```

| Arguments | |
|---|---|
| `finding_id <str>` | Example: F-0001 [required] |

#### `orbis findings status`

Change a finding's status (recorded and audited).

```text
orbis findings status [OPTIONS] {finding_id} {new}
```

| Arguments | |
|---|---|
| `finding_id <str>` | Example: F-0001 [required] |
| `new <str>` | open \| confirmed \| resolved \| false_positive \| accepted_risk [required] |

| Options | |
|---|---|
| `--note <str>` | Reason (required for false_positive/accepted_risk) |

### `orbis workflow`

Workflow definitions (Phase 4: validation and summary).

```text
orbis workflow [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `validate` | Schema, dependency, cycle, type and adapter checks. |
| `show` | Summary to show before running: steps, risk, test types, approvals, scope. |
| `run` | Run a workflow: first a risk summary and approval, then the tasks (exit: 0 done, 1 error, 4 cancelled, 6 waiting for approval). |
| `resume` | Resume where it stopped. |
| `approve` | Approve a task waiting for approval and resume the run. |
| `decline` | Reject a task waiting for approval (DECLINED; never retried). |
| `status` | Run and task states. |
| `cancel` | Cancel a run: the executing process, if any, gets SIGTERM (tools are terminated with their process groups); otherwise the state becomes CANCELLED directly. |
| `list` | Workflow templates shipped with orbis. |
| `history` | Workflow run history (newest first). |

#### `orbis workflow validate`

Schema, dependency, cycle, type and adapter checks.

```text
orbis workflow validate [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <str>` | Workflow YAML file or template name (workflow list) [required] |

| Options | |
|---|---|
| `-i, --input <list[str]>` | name=value (for the scope check) |
| `--check-tools / --no-check-tools` | tool health [default: check-tools] |

#### `orbis workflow show`

Summary to show before running: steps, risk, test types, approvals, scope.

```text
orbis workflow show [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <str>` | Workflow YAML file or template name (workflow list) [required] |

| Options | |
|---|---|
| `-i, --input <list[str]>` | name=value (for the scope check) |
| `--check-tools / --no-check-tools` | tool health [default: check-tools] |

#### `orbis workflow run`

Run a workflow: first a risk summary and approval, then the tasks (exit: 0 done, 1 error, 4 cancelled, 6 waiting for approval).

```text
orbis workflow run [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <str>` | Workflow YAML file or template name (workflow list) [required] |

| Options | |
|---|---|
| `-i, --input <list[str]>` | name=value |
| `-y, --yes` | Skip the start confirmation (step approvals are separate) |
| `--non-interactive` | Stop at a step that needs approval (continue with workflow approve) |
| `--dry-run` | Preview only: no run is created, no process starts |

#### `orbis workflow resume`

Resume where it stopped. Completed tasks do not run again; interrupted ones ask for approval.

```text
orbis workflow resume [OPTIONS] {run_id}
```

| Arguments | |
|---|---|
| `run_id <str>` | Run ID, e.g. R-0001 [required] |

| Options | |
|---|---|
| `--non-interactive` | Stop at a step that needs approval (continue with workflow approve) |

#### `orbis workflow approve`

Approve a task waiting for approval and resume the run. An INTRUSIVE task needs strong approval.

```text
orbis workflow approve [OPTIONS] {run_id} {task}
```

| Arguments | |
|---|---|
| `run_id <str>` | Run ID [required] |
| `task <str>` | Task label (step[item]) or step ID [required] |

| Options | |
|---|---|
| `--all` | All items of the step waiting for approval |
| `--no-continue` | Approve only, do not resume |
| `--non-interactive` | Stop at a step that needs approval (continue with workflow approve) |

#### `orbis workflow decline`

Reject a task waiting for approval (DECLINED; never retried).

```text
orbis workflow decline [OPTIONS] {run_id} {task}
```

| Arguments | |
|---|---|
| `run_id <str>` | Run ID [required] |
| `task <str>` | Task label or step ID [required] |

| Options | |
|---|---|
| `--all` | All items of the step waiting for approval |
| `--no-continue` | Only decline, do not resume |

#### `orbis workflow status`

Run and task states.

```text
orbis workflow status [OPTIONS] [run_id]
```

| Arguments | |
|---|---|
| `run_id <str>` | All runs if empty |

#### `orbis workflow cancel`

Cancel a run: the executing process, if any, gets SIGTERM (tools are terminated with their process groups); otherwise the state becomes CANCELLED directly.

```text
orbis workflow cancel [OPTIONS] {run_id}
```

| Arguments | |
|---|---|
| `run_id <str>` | Run ID [required] |

#### `orbis workflow list`

Workflow templates shipped with orbis.

```text
orbis workflow list [OPTIONS]
```

#### `orbis workflow history`

Workflow run history (newest first).

```text
orbis workflow history [OPTIONS]
```

| Options | |
|---|---|
| `-n, --limit <int>` | [default: 20] |

### `orbis kb`

Built-in knowledge base.

```text
orbis kb [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `tool` | Tool description. |
| `param` | Parameter description (e.g. |
| `error` | Error code description. |

#### `orbis kb tool`

Tool description.

```text
orbis kb tool [OPTIONS] {tool}
```

| Arguments | |
|---|---|
| `tool <str>` | Tool, e.g. nmap [required] |

#### `orbis kb param`

Parameter description (e.g. orbis kb param nmap -- -sV).

```text
orbis kb param [OPTIONS] {tool} {param}
```

| Arguments | |
|---|---|
| `tool <str>` | Tool, e.g. nmap [required] |
| `param <str>` | Parameter, e.g. -sV (if it starts with a dash, put -- before it) [required] |

#### `orbis kb error`

Error code description.

```text
orbis kb error [OPTIONS] {code}
```

| Arguments | |
|---|---|
| `code <str>` | Error code, e.g. E1001 [required] |

### `orbis suggest`

Next-step suggestions (workflow v1).

```text
orbis suggest [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `run` | Preview a suggestion; run it if approved. |

#### `orbis suggest run`

Preview a suggestion; run it if approved.

```text
orbis suggest run [OPTIONS] {number}
```

| Arguments | |
|---|---|
| `number <int>` | Suggestion number [required] |

| Options | |
|---|---|
| `--dry-run` | Preview only, do not run |
| `-y, --yes` | Skip approval (except INTRUSIVE and sudo) |

### `orbis report`

Report generation.

```text
orbis report [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `generate` | Generate an evidence-linked report (Markdown, single-file HTML or JSON with a schema). |

#### `orbis report generate`

Generate an evidence-linked report (Markdown, single-file HTML or JSON with a schema).

```text
orbis report generate [OPTIONS]
```

| Options | |
|---|---|
| `-f, --format <str>` | md \| html \| json [default: md] |
| `--name <str>` | File name (under reports/; if not given, report-<UTC time>) |
| `-o, --output <path>` | Path for an extra copy; never overwrites an existing file (the report is still written under reports/) |
| `--diff OLD NEW` | Compare these scans in the Changes section (e.g. --diff 0001 0004 or 0001,0002 0003); default is the last two runs |

### `orbis import`

Import external scans.

```text
orbis import [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `nmap` | Import an Nmap scan that was run outside the platform. |

#### `orbis import nmap`

Import an Nmap scan that was run outside the platform.

```text
orbis import nmap [OPTIONS] {file}
```

| Arguments | |
|---|---|
| `file <path>` | Nmap XML output (-oX) [required] |

### `orbis config`

User configuration (config.toml).

```text
orbis config [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `get` | Show the value of a setting. |
| `set` | Write a setting to config.toml. |
| `list` | List all settings. |

#### `orbis config get`

Show the value of a setting.

```text
orbis config get [OPTIONS] {key}
```

| Arguments | |
|---|---|
| `key <str>` | Key, e.g. ui.language [required] |

#### `orbis config set`

Write a setting to config.toml.

```text
orbis config set [OPTIONS] {key} {value}
```

| Arguments | |
|---|---|
| `key <str>` | Key, e.g. ui.language [required] |
| `value <str>` | Value [required] |

#### `orbis config list`

List all settings.

```text
orbis config list [OPTIONS]
```

### `orbis plugin`

Plugins: discovery, validation, acknowledgement.

```text
orbis plugin [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `list` | Plugins: ID, version, source, trust, plugin_api, health and status. |
| `validate` | Validate the manifest and package definition (plugin code is not run). |
| `test` | Run the SDK contract tests on a plugin (its code is imported on this machine; the tool is not run). |
| `dev` | Load a local plugin in developer mode (trust: local). |
| `install` | Acknowledge an installed plugin package (no download). |
| `revoke` | Revoke a plugin package's acknowledgement (its code is no longer loaded; the package stays installed). |

#### `orbis plugin list`

Plugins: ID, version, source, trust, plugin_api, health and status.

```text
orbis plugin list [OPTIONS]
```

| Options | |
|---|---|
| `--health / --no-health` | Also check tool health (version query) [default: health] |

#### `orbis plugin validate`

Validate the manifest and package definition (plugin code is not run).

```text
orbis plugin validate [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <path>` | Plugin directory or manifest file [required] |

#### `orbis plugin test`

Run the SDK contract tests on a plugin (its code is imported on this machine; the tool is not run).

```text
orbis plugin test [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <path>` | Plugin directory (pyproject.toml) [required] |

| Options | |
|---|---|
| `--update-golden` | Rewrite golden files from parser output |
| `--verified` | verified acceptance criteria: warnings count as failures |

#### `orbis plugin dev`

Load a local plugin in developer mode (trust: local). The code runs on this machine.

```text
orbis plugin dev [OPTIONS] {path}
```

| Arguments | |
|---|---|
| `path <path>` | Directory of the plugin under development (pyproject.toml) [required] |

| Options | |
|---|---|
| `--off` | Remove from developer mode |

#### `orbis plugin install`

Acknowledge an installed plugin package (no download). Without acknowledgement its code is not loaded.

```text
orbis plugin install [OPTIONS] {dist_name}
```

| Arguments | |
|---|---|
| `dist_name <str>` | Distribution name installed with pip/uv [required] |

| Options | |
|---|---|
| `-y, --yes` | I have read the warning; acknowledge |

#### `orbis plugin revoke`

Revoke a plugin package's acknowledgement (its code is no longer loaded; the package stays installed).

```text
orbis plugin revoke [OPTIONS] {dist_name}
```

| Arguments | |
|---|---|
| `dist_name <str>` | Distribution name [required] |

### `orbis replay`

Re-parse raw output without touching the target (replay).

```text
orbis replay [OPTIONS] COMMAND [ARGS]...
```

| Commands | |
|---|---|
| `run` | Re-parse the raw output; new observations are stored separately, the inventory is not changed. |
| `diff` | Active vs replay observations: added, removed, changed (type + subject key). |
| `apply` | Make the replay observations active; the inventory is re-derived. |
| `list` | Replay records. |

#### `orbis replay run`

Re-parse the raw output; new observations are stored separately, the inventory is not changed.

```text
orbis replay run [OPTIONS] {scan}
```

| Arguments | |
|---|---|
| `scan <str>` | Scan ID, e.g. 0001 [required] |

| Options | |
|---|---|
| `--parser <str>` | Parser id@version (default: the scan's) |

#### `orbis replay diff`

Active vs replay observations: added, removed, changed (type + subject key).

```text
orbis replay diff [OPTIONS] {scan} [replay]
```

| Arguments | |
|---|---|
| `scan <str>` | Scan ID [required] |
| `replay <str>` | Replay ID (default: the latest) |

#### `orbis replay apply`

Make the replay observations active; the inventory is re-derived. Old observations are not deleted.

```text
orbis replay apply [OPTIONS] {scan} {replay}
```

| Arguments | |
|---|---|
| `scan <str>` | Scan ID [required] |
| `replay <str>` | Replay ID, e.g. P-0001 [required] |

| Options | |
|---|---|
| `-y, --yes` | Do not ask for confirmation |

#### `orbis replay list`

Replay records.

```text
orbis replay list [OPTIONS] [scan]
```

| Arguments | |
|---|---|
| `scan <str>` | Scan ID (all if empty) |
