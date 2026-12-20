# Knowledge base (KB): writing entries

Türkçe: [Bilgi tabanı](../knowledge-base.md)

The KB holds the explanations of parameters, tools and error codes that orbis shows in the
preview, in the `orbis kb` commands and in the TUI (spec 5.7). It is data, not code: a
contributor who does not write code can add entries too.

- Parameters: `src/orbis/knowledge/data/tools/<tool>/params/<name>.yaml`
- Tool: `src/orbis/knowledge/data/tools/<tool>/tool.yaml`
- Error codes: `src/orbis/knowledge/data/errors.yaml`

Which parameters get an entry ("supported parameters") and the coverage criterion:
[stability.md](stability.md#knowledge-base-supported-parameters).

## A parameter entry

```yaml
token: -sV
summary: Açık portlarda çalışan servisin adını ve sürümünü bulur.
details: Her açık porta ek sondalar gönderir.
takes_value: false
when_to_use: Port taramasından sonra, sürüme göre araştırma yapılacaksa.
performance: Taramayı belirgin şekilde yavaşlatır.
risk: active-light
requires_root: false
see_also: [--version-light, --version-intensity]
docs: https://nmap.org/book/man-version-detection.html
verified: {source: help, version: "7.993"}
en:
  summary: Finds the name and version of the service on each open port.
  details: Sends extra probes to every open port.
  when_to_use: After a port scan, when you will research by version.
  performance: Makes the scan much slower.
```

The main text is Turkish (the source language); the `en:` block holds the English.

| Field | Meaning |
|---|---|
| `token` | How the flag is written (required). |
| `summary` | One sentence: what it does (required). |
| `details` | One or two more sentences, if needed. |
| `takes_value` | `true` if the flag takes a value (the preview shows the value with the flag). |
| `when_to_use` | When to use it. |
| `performance` | How it affects speed or the load on the target. |
| `risk` | `passive`, `active-light`, `active`, `intrusive` (spec 5.1). |
| `requires_root` | `true` if it needs raw sockets or root. |
| `see_also` | Related flags of the same tool (they must have KB entries). |
| `docs` | An https link to the tool's official documentation. |
| `aliases` | Other spellings of the same flag (for example `-sc` and `-status-code`). |
| `forbidden_reason` | Only for flags forbidden in raw arguments: why. |
| `since`, `until` | If the flag exists only in some versions: `since` included, `until` excluded. |
| `verified` | What the information was checked against (below). |
| `en` | The English of the same text fields. |

If an English field is missing, the Turkish one is shown. This is not accepted for core tools:
the lint test requires the English of every Turkish text field.

## Accuracy

- Every piece of information is checked against **the installed tool's own help**
  (`-h`/`--help`), its **man page** (`man`) or its **official documentation**. Nothing is
  written from memory.
- `verified: {source: help|man|docs, version: "<tool version>"}` says what it was checked
  against.
- Information that could not be checked is not made up. The entry stays with
  `verified: false`; the coverage report lists such entries. The target for core tools is 0.
- Help commands run only in a **namespace without network** (`unshare -rn`); a help command
  that checks for updates or makes another network request is not run.

## Writing style

- Short, plain sentences. One sentence says one thing.
- Do not address the user; write what it does ("Finds the service version.").
- Avoid needless technical terms; if you need one, explain it once.
- The English text must be just as plain: the same information written in English, not a
  word-for-word translation.

## Checks

```bash
python scripts/kb_coverage.py            # coverage table per tool, and what is missing
pytest tests/unit/test_kb_lint.py        # schema, links, coverage (finished tools)
```
