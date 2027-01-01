# CLI: language, output modes, exit codes

Türkçe: [CLI](../cli.md)

Every command and option: [CLI reference](cli-reference.md).

## Language (spec 12.7)

The interface is in Turkish and English (`gettext`). The first one that is set wins:

1. The `ORBIS_LANG` environment variable (`tr` or `en`)
2. `orbis config set ui.language en` (or `ORBIS_UI_LANGUAGE`)
3. The system language (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`; for example
   `en_US.UTF-8` → `en`)
4. `tr`

```bash
ORBIS_LANG=en orbis scope check 10.10.10.5
orbis config set ui.language en
```

Translated: command and option help, messages, table headers, error explanations
(what/why/fix), `orbis kb` output (tools, parameters, error codes) and `doctor` output.
**Not translated:** error codes (`E3002`), state values (`COMPLETED`, `UNVERIFIED`), scope
decision reasons (`default-deny`), audit log event names, logs and `--json` field names (stable
schema). Reports and some `orbis diff` texts are still in Turkish.

Contributing translations:

```bash
python scripts/i18n.py update    # extract _() texts from the source, update en.po
# fill in the empty msgstr lines in src/orbis/locale/en/LC_MESSAGES/orbis.po
python scripts/i18n.py compile   # orbis.mo
python scripts/i18n.py check     # missing translations, f-strings, an old .mo (also runs in the tests)
```

The source language is Turkish: the Turkish text inside `_("…")` is the msgid. Texts with
variables are written as `_("{n} tarama").format(n=…)`; `_(f"…")` cannot be translated and is
refused by a test.

## Output modes (spec 6.3)

| Flag | Effect |
|---|---|
| (none) | For people (Rich tables, panels) |
| `--json` | Machine-readable JSON (one document on stdout) |
| `--quiet`, `-q` | Only errors and the result: the human-readable output on stdout is silent; errors (stderr), `--json` and the exit code stay |
| `--no-color` | No colour; the same as the `NO_COLOR` environment variable. Colour never carries information on its own (✔ ⚠ ✖ and text) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | General error (the tool failed, timeout, invalid workflow file) |
| 2 | Usage error (invalid argument or input, `E1xxx`) |
| 3 | Scope refusal (`E3002`; no process started) |
| 4 | Cancelled by the user (Ctrl+C, SIGTERM or a closed terminal while a scan or workflow runs, a declined approval, a cancelled workflow) |
| 5 | Tool not found (`E2001`) |
| 6 | Waiting for approval: a workflow paused in non-interactive mode (specific to orbis) |

0–5 are the table in spec 6.3; 6 is not in the spec and lets scripts tell "waiting" apart from
an error. Source: `src/orbis/cli/exit_codes.py` (table test: `tests/unit/test_exit_codes.py`).
These codes are part of the [stability promise](stability.md).
