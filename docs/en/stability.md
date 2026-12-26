# Stability promise

Türkçe: [Kararlılık taahhüdü](../stability.md)

This document says what orbis will **not break from v1.0.0 on**, for all of v1.x, and how this
is checked. Before v1.0.0 (0.x and the release candidates) these surfaces could still change. Changes
are marked **KIRICI** ("breaking") in the CHANGELOG and are caught by the guards
described here.

Source: [Phase 7 plan](../plans/faz-7.md) (branch 1, `faz-7/stability-contract`, in Turkish),
decisions of 2026-12-16.

## What is promised (for all of v1.x)

| Surface | Promise | Test that guards it |
|---|---|---|
| **`plugin_api` "1" and `orbis.sdk`** | The names in `orbis.sdk.__all__`, their signatures, enum members and constants are not removed in v1.x and do not change meaning; only **additions**. A removal means `plugin_api` "2"; before that, a deprecation warning is given for at least one minor release. | `tests/compat/test_sdk_surface.py` (golden copy: `tests/compat/snapshots/sdk-surface.json`); SDK001–SDK015 contract tests |
| **Plugin manifest schema** | Only optional fields are added to `plugin-manifest-v1.json`. | `tests/compat/test_schema_snapshots.py` |
| **Workspace schema** | A workspace created with v0.6 or later opens in v1.x and is migrated automatically; a backup is made before the migration. Downgrades are not supported. | `tests/compat/test_workspaces.py` (`tests/compat/workspaces/`: a small frozen workspace from each release) |
| **CLI exit codes** | The meaning of 0–6 does not change; new codes are only added. | `tests/compat/test_codes.py`, `tests/unit/test_exit_codes.py` |
| **Error codes** | The meaning of `E####` codes does not change and no code is removed; new codes are added. | `tests/compat/test_codes.py` (the code list in the knowledge base) |
| **CLI `--json` output** | The output of the 8 commands below follows a published schema; fields are only added. | `tests/unit/test_cli_json_schemas.py` (output ↔ schema), `tests/compat/test_schema_snapshots.py` (schema ↔ snapshot) |
| **JSON report schema** | Only optional fields are added to `report-v1.json`; a breaking change means `report-v2`. | `tests/unit/test_report_formats.py` (report ↔ schema), `tests/compat/test_schema_snapshots.py` |

### Commands covered by the `--json` promise

| Command | Schema |
|---|---|
| `orbis --json scan services\|web\|run …` | [cli-scan.json](../schemas/cli-scan.json): a preview (`--dry-run` or a scope refusal) or a result (`--yes`) |
| `orbis --json history` | [cli-history.json](../schemas/cli-history.json): `risk` is always one of the four values in the schema. For a scan rejected before its command was built, it is the profile's risk; for a record that an older release left empty, it is computed from the stored tool and profile; if the tool is no longer installed, it is `intrusive`, meaning "unknown" |
| `orbis --json assets list [--type host\|service\|endpoint\|technology]` | [cli-assets-list.json](../schemas/cli-assets-list.json) |
| `orbis --json findings list` | [cli-findings-list.json](../schemas/cli-findings-list.json) |
| `orbis --json scope check <target>` | [cli-scope-check.json](../schemas/cli-scope-check.json) |
| `orbis --json plugin list` | [cli-plugin-list.json](../schemas/cli-plugin-list.json) |
| `orbis --json workflow status [run]` | [cli-workflow-status.json](../schemas/cli-workflow-status.json): a list or a single run; `workflow run`, `approve` and `resume` also give the single form |
| `orbis --json assets suggestions [--state …]` | [cli-assets-suggestions.json](../schemas/cli-assets-suggestions.json): a list; `accept` and `reject` give the single suggestion |

Other commands also have `--json` output, but it is not promised (it may be added later).

### `--json` rules (all 8 commands)

- **One document, on stdout.** On an error, stdout is empty; the error is written to stderr for
  people to read, and the meaning is in the exit code (the `E####` code is in the message).
  There is no error object on stdout with `--json` in v1.0; if needed, it comes in v1.x as an
  addition (decision of 2026-12-16).
- **Timestamps** are ISO 8601 / RFC 3339, always explicit UTC:
  `2026-12-16T11:57:49.707413Z`. If the microseconds are zero, they are left out
  (`…T05:46:41Z`).
- **Missing means `null`.** An empty string (`""`) is not used for "missing". Lists are never
  `null`; an empty list is `[]`.
- **Order is deterministic.** The sort key of each list is written in the schema's
  `description` field; ties use secondary keys. The same command on the same data gives the same
  order. Hosts are sorted by the text of the IP (`192.0.2.10` comes before `192.0.2.9`), not
  numerically (decision of 2026-12-16).
- **Enum values stay as they are.** How status values are written depends on the concept and is
  frozen: scan, parse, workflow run and task states are UPPER CASE (`COMPLETED`, `PAUSED`);
  risk, test type, finding, scope and plugin values are lower case (`active-light`, `open`,
  `in_scope`, `loaded`). New values can be added; scripts that read them should be ready for an
  unknown value.
- **ID fields:** an item's own ID is `id` in `history`, `findings list` and `plugin list`; it is
  called `scan` in `scan` output and `run` in workflow output. Fields that refer to another
  record use that record's name (for example `scan` in a task). These names are frozen as they
  are (decision of 2026-12-16).

## What is not promised

- Human-readable CLI output, the TUI layout and its shortcuts.
- The look of HTML and Markdown reports, and the knowledge base (KB) texts.
- Every Python module outside `orbis.sdk` (`orbis.core`, `orbis.storage` …).
- Internal details of the workspace directory layout (only opening and migration are
  guaranteed).
- The `--json` output of commands that are not in the table above.

## Knowledge base: "supported parameters"

The KB covers the **supported** parameters of a tool, not **all** of them (Phase 7 decision 5).
For the core tools (nmap, httpx, dnsx, ffuf, gobuster, whatweb), the supported parameters are:

- **the ones used in profiles**, and the flags orbis adds to the command itself (output file,
  target, quiet mode …): they appear in the preview;
- **the flags forbidden in raw arguments**, with an explanation of why (`forbidden_reason`);
- **common options allowed as raw arguments**: a chosen list per tool. The criteria: the option
  is in the tool's own help, it is not forbidden, it does not read or write files, and it is
  useful for reconnaissance. Every flag that has a KB entry but is not in the groups above is in
  this list.

**Coverage criterion** (`scripts/kb_coverage.py`, `tests/unit/test_kb_lint.py`): an entry for
each flag above; Turkish and English text in each entry (every Turkish field has its English
field); a reason for forbidden flags; a verification mark on each entry (`verified`: the tool's
help, man page or official documentation, and the tool's version; an entry that could not be
verified has `verified: false`). Details: [knowledge-base.md](knowledge-base.md).

Community plugins (nuclei, subfinder) carry their own KB; this criterion does not apply to
them. KB texts are not promised: an entry for a parameter stays, but its text can change.

## Breaking change process

1. The snapshots are in `tests/compat/snapshots/`. A change that removes or changes a surface
   breaks the `tests/compat` tests. A change that only adds passes, but the snapshot must be
   updated: `ORBIS_UPDATE_SNAPSHOTS=1 pytest tests/compat`.
2. A PR that changes anything under `tests/compat/snapshots/` must add a `changelog.d/`
   fragment whose text contains **KIRICI** ([changelog.d/README.md](../../changelog.d/README.md)).
   If it is only an addition, the fragment says so (for example "KIRICI değil — yalnızca
   ekleme: …", "not breaking — only an addition"). The "CHANGELOG bekçisi" step of the
   required `test` job in CI (`scripts/check_breaking.py`) checks this.
3. A truly breaking change cannot be made within v1.x. If one is needed, a new version
   (`plugin_api` "2", `report-v2`, a new schema file) is published next to the old one.
