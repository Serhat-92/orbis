# 05 — Coverage

Türkçe: [05 — Coverage](../../plugin-guide/05-coverage.md)

Coverage answers the question "what was checked?": finding nothing is not the same as not having
checked. Declare it in the manifest:

```yaml
coverage:
  - check: web_tech
```

`BaseAdapter.coverage()` makes one claim for each target and each rule; the domain (`domain`)
comes from the profile flags (`args:-rate 10`). If you have a more precise domain (for example
the scanned port range), override `coverage_domain()`. A plugin with no coverage declaration, or
one that leaves a target without a claim, is refused by SDK010.

In your parser, do not turn targets that did not answer into made-up observations. Core adapters
can mark the claim of a target that did not answer as `failed` (`assess_coverage`); this hook is
**not** yet part of the stable surface of `orbis.sdk`. If community adapters need it, it will be
added to `plugin_api` 1 in a backward-compatible way.
