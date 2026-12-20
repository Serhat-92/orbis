# Architecture overview

This page explains how orbis is built: the main parts, how a scan flows through them, where
data is kept, and which rules hold the design together. The decisions behind it are in the
ADRs ([docs/adr/](../adr/), in Turkish).

## The idea in one paragraph

orbis never trusts a tool's output to be "the truth". It runs a tool, keeps the raw output as
evidence, and turns it into **observations** that never change. Everything you see (hosts,
services, endpoints, technologies, findings, diffs, reports) is **derived** from those
observations and can be computed again at any time. Every step that touches a target is
**scope-checked** and **previewed** first.

## Main parts

| Part | Package | What it does |
|---|---|---|
| CLI | `orbis.cli` | Typer commands. Thin: it parses arguments, calls services and prints results. |
| TUI | `orbis.tui` | Textual interface. It uses only the core services and the event bus; it does not import storage, execution, adapters, parsers, SQLAlchemy or `subprocess` (test: `tests/unit/test_tui.py::test_tui_package_only_uses_core_services`). |
| Application core | `orbis.core` | `application.py` is the composition root: the only place where services are wired together. `core/services/` holds the use cases (scan, scope, inventory, findings, diff, suggestions, workflows, reports, replay, curation, candidates). |
| Scope | `orbis.scope` | Scope rules, the evaluator and the DNS resolver. The result is a `ScopeDecision`. |
| Adapters | `orbis.adapters` | One adapter per tool, with a `manifest.yaml` (profiles, forbidden flags, risk, output). An adapter builds a `CommandSpec` (argv, targets, outputs, risk, test type). |
| Plugins | `orbis.plugins`, `orbis.sdk` | Loading, trust levels and the `verified` list. Plugins import only `orbis.sdk`. |
| Execution | `orbis.execution` | The only gate for external processes (ADR-003). |
| Parsers | `orbis.parsers` | Turn raw output files into observations. Each parser has a versioned name (`nmap_xml@1`). |
| Normalization | `orbis.normalize` | One canonical form for each value (IPs, URLs, names …); pure and idempotent. |
| Intelligence | `orbis.intelligence` | Correlation, coverage, diff, findings and similarity, all computed from observations. |
| Workflows | `orbis.workflow` | Workflow definitions and expressions; no code execution (ADR-006). |
| Storage | `orbis.storage` | SQLite (WAL, one writer), Alembic migrations, repositories. |
| Workspace | `orbis.workspace` | The workspace folder layout and path safety (T4). |
| Knowledge base | `orbis.knowledge` | Explanations for tools, parameters and error codes, in Turkish and English. |
| Reporting | `orbis.reporting` | Markdown, HTML and JSON reports. |
| Security | `orbis.security` | The audit log, masking of secrets (T6) and cleaning of terminal output (T9). |

## How a scan flows

```text
orbis scan …            preview                        approval            run
──────────────►  adapter.build() → CommandSpec  ──►  user (or --yes) ──►  execution runner
                 core validation (ADR-013)                                    │ raw output
                 scope decision per target                                    ▼
                 explanation from the KB                                  evidence file
                                                                              │
                 derived data  ◄──  observations (never change)  ◄──  parser ◄┘
                 (inventory, coverage, findings, diff, suggestions)
```

1. **Preview.** The scan service reserves a scan number and asks the adapter for a
   `CommandSpec`. The core validates it for every adapter, built-in or plugin, because a
   plugin's output is not trusted (ADR-013). Each target gets a scope decision. The knowledge base
   explains every parameter. You see the exact command that will run.
2. **Approval.** Nothing runs without approval. `--yes` skips the prompt, but never for
   intrusive tests or `sudo`.
3. **Run.** The execution runner starts the tool without a shell, in its own process group,
   with a timeout and an output size limit. It refuses to start without a valid
   `ScopeDecision`. The raw output is written to the scan folder.
4. **Parse.** The parser turns the raw file into observations. Each observation points to its
   place in the raw file, so every fact has a chain of evidence.
5. **Derive.** Inventory, coverage, findings and suggestions are updated from the observations.

The same flow runs from the CLI, the TUI and workflows. Events (progress, output lines,
results) go through the event bus (`orbis.core.events`); the CLI and the TUI only listen.

## Where data lives

A workspace is one folder (by default under your user data folder; `ORBIS_HOME` changes it):

| Path | Content |
|---|---|
| `project.db` | SQLite database: scans, observations, derived tables, workflow state |
| `scans/<number>/` | Raw tool output for each scan (the evidence) |
| `scope.yaml` | Scope rules |
| `reports/` | Generated reports (reports are written only here) |
| `logs/audit.jsonl` | Append-only audit log, previews included |
| `imports/` | Imported scans (`orbis import nmap`) |

Because observations never change and the raw files are kept:

- `orbis workspace rebuild` recomputes everything derived from all observations;
- `orbis replay` parses a raw file again (for example with a newer parser version) without
  touching the target.

## Rules that hold the design together

- **One gate for processes.** `subprocess` is allowed only in `orbis.execution`; Ruff's
  banned-API rule enforces it (`pyproject.toml`). There is no shell anywhere.
- **No process without a scope decision.** The runner needs a `ScopeDecision`, and the decision
  object cannot be forged.
- **Deny by default.** A target is out of scope unless a rule includes it; an exclude always
  wins; a domain name also needs its resolved IPs in scope for network-level actions.
- **Plugin output is untrusted.** The core checks every `CommandSpec` a plugin builds: argv,
  targets inside the scope decision, forbidden flags, the risk floor, environment, paths, and
  the size and shape of observations (ADR-013).
- **Plugins are full code.** An approved plugin runs with orbis's rights; `verified` is a
  review mark, not a sandbox (ADR-009, ADR-012). Isolation is planned for v1.1 (ADR-010,
  ADR-011).
- **AI is outside the core** (ADR-005). v1.0 has no AI module.
- **Stable surfaces are guarded by tests.** See [stability.md](stability.md).

## Read more

- [Stability promise](stability.md)
- [Plugin guide](plugin-guide/README.md)
- [CLI reference](cli-reference.md)
- Threat model and risks: [docs/risks.md](../risks.md) (in Turkish)
