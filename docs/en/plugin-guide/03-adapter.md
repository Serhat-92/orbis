# 03 — Adapter

Türkçe: [03 — Adaptör](../../plugin-guide/03-adaptor.md)

```python
from orbis.sdk import BaseAdapter, ScanRequest, Target

from .parser import AcmescanJsonlParser


class AcmescanAdapter(BaseAdapter):
    id = "acmescan"
    parsers = (AcmescanJsonlParser(),)
    target_flag = None

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        return ["-silent"]
```

`BaseAdapter.build()` builds the argv in this order:

1. `tool.executable` (or the user's setting, if there is one),
2. the profile's arguments (`profiles.<name>.args`), or none for `custom`,
3. raw arguments (Advanced Mode; a forbidden flag is an `InputError`),
4. `tool_args()`: fixed flags specific to the tool,
5. the output argument (`output.primary.argv_template`, with `{workdir}` filled in),
6. the targets: after the `--` separator if `target_flag = None`, otherwise each target with
   the flag (`-u http://…`).

Targets are validated and normalized before they reach `build()` (`targets()`): values that
start with `-`, contain shell metacharacters, or are not in `target_kinds` become an
`InputError`.

## Rules for `build()`

- **It must be pure**: the same request gives the same argv. It does not start processes, use
  the network or write files (SDK005). Asking for the tool version, resolving DNS or reading the
  wordlist does not happen in `build()`.
- **No shell**: the argv is a list; no `sh -c`, no `env`, no string concatenation (SDK006).
- If you put a value from the user (`request.options`) into the argv, validate it: it must not
  start with `-` and must have the expected form; otherwise raise an `InputError`.
- If you need a different argv layout, override `build()`; the contract tests must still pass.
  `CommandSpec` fields: `tool_id`, `argv`, `targets`, `test_type`, `outputs`, `timeout_s`,
  `risk`, `requires_root`, `ports`, `raw_args`.

## Hooks

| Method | Default | When to override |
|---|---|---|
| `tool_args(request, targets)` | `[]` | Fixed flags specific to the tool |
| `target_args(targets)` | `["--", *targets]` | The tool does not support `--` and `target_flag` is not enough |
| `coverage_domain(spec)` | profile flags | A more precise domain (for example `ports:1-1000`) |
| `coverage(spec)` | each target × each `coverage` rule | What is requested depends on the target |
