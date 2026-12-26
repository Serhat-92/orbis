# 04 — Parser

Türkçe: [04 — Parser](../../plugin-guide/04-parser.md)

A parser turns the tool's raw output file into **observations that never change**. There is no
network, no process and no writing; the same file always gives the same observations (the
golden tests rely on this).

```python
from orbis.sdk import BaseParser, ParseContext, ParseResult, endpoint_observation


class AcmescanJsonlParser(BaseParser):
    id = "acmescan_jsonl"
    version = 1

    def parse(self, raw, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        for line_no, rec in self.jsonl(raw, result):  # a broken line: warning + PARTIAL
            ...
        return result
```

## Rules

- **Status**: `OK` if everything was read (the default); `PARTIAL` with a warning if some
  records were skipped; `FAILED` if the file could not be read at all. A parser does not raise
  exceptions.
- **Location (`locator`)**: every observation carries its place in the raw file (`line:3`,
  `/0/plugins/nginx`); the chain of evidence depends on it.
- **Helpers**: `endpoint_observation`, `technology_observation` (normalizes names), `as_int`,
  `clip` (shortens long text), `self.json()` (size-limited).
- **`self.jsonl(raw, result)` and `self.json(raw)`** (both static, on `BaseParser`):

  | Helper | Returns | On broken input |
  |---|---|---|
  | `self.jsonl(raw: Path, result: ParseResult) -> Iterator[tuple[int, Any]]` | `(line_no, object)` pairs; line numbers start at 1, empty lines are skipped | A line that is not JSON or is longer than 4 MiB is skipped: a `satır N: …` warning is added to `result.warnings` and `result.status` becomes `PARTIAL`. It does not raise. |
  | `self.json(raw: Path) -> Any` | the single JSON document in the file | Raises `ValueError`: a file larger than 256 MiB, or invalid JSON (`json.JSONDecodeError`, a subclass of `ValueError`). Catch it, add a warning and return `FAILED`. |

  If the file does not exist, both raise `OSError` (`FileNotFoundError`); the core calls the
  parser only when the primary output file exists. A parser does not raise (the rule above);
  `orbis plugin test` reports an uncaught exception in SDK014.

  ```python
  # from orbis.sdk import ParseStatus
  try:
      doc = self.json(raw)
  except ValueError as exc:
      result.warnings.append(str(exc))
      result.status = ParseStatus.FAILED
      return result
  ```
- **Names**: `hostname_observation(name, ..., source=…)`. A name from a passive source (without
  an IP) appears in the inventory as a name; if the scope rules do not cover it, it is a
  **candidate** and is never input to a scan (spec 10.5).
- **Findings**: if the tool itself reports a finding (for example a template match), use
  `finding_observation(kind, title, location, ..., severity=…, signal=…, source_id=…, url=…)`.
  Take the severity from the value **the tool** gives; do not make one up. Use
  `signal="direct"` only if the tool really confirmed the condition. When the same kind +
  location + source is reported again, no new finding is opened. An invalid severity or signal
  is a `ValueError`: skip the record and add a warning.
- **Version**: if the output format or the observations you produce change, increase `version`
  and update `output.primary.parser` in the manifest (`acmescan_jsonl@2`). Goldens are kept in a
  folder per version.
- The parser must be in the `parsers` list; the reference in the manifest is resolved from there
  (SDK012). You can also reuse a core parser (for example `whatweb_json@1`).
