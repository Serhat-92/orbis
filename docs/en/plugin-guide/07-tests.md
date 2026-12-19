# 07 — Tests

Türkçe: [07 — Test](../../plugin-guide/07-test.md)

```bash
orbis plugin test .                 # 15 rules; exit code 1 on failure
orbis plugin test . --verified      # warnings count as failures too (verified criteria)
orbis plugin test . --update-golden # rewrite the goldens from the parser output
orbis --json plugin test .          # machine-readable
python -m pytest -q                 # pyproject: -p orbis.sdk.pytest_plugin --orbis-verified
```

The list of rules: [plugins.md](../../plugins.md#sözleşme-testleri) (in Turkish). The tests do
not run the tool and do not use the network; they do import the plugin's code.

## Fixtures and goldens

```text
tests/fixtures/<tool version>/<name>.jsonl       raw output
tests/fixtures/<tool version>/<name>.meta.yaml   tool_version, argv, source, variant
tests/golden/<parser@version>/<tool version>/<name>.json
```

- Every fixture needs a `meta.yaml` with a `tool_version` (SDK013).
- `verified` needs fixtures from **at least two tool versions** (spec 18.4): a tool's output
  format drifts between versions, and the parser must read both.
- Add a fixture for broken or partial output too (a line cut in the middle): the `PARTIAL`
  behaviour is fixed in the golden.
- Do not write goldens by hand: `--update-golden` creates them; you **review the diff** and
  commit it.

## Capturing real output

The fixtures in the template are examples; replace them with real output from your own tool.
Capture output **only against the lab** (`lab/docker-compose.yml` in the orbis repository), then
clean it: replace real IPs and domain names with documentation ranges (`192.0.2.0/24`,
`example.com`), remove absolute paths and credentials, and write what you did in the `source`
field of `meta.yaml`.
