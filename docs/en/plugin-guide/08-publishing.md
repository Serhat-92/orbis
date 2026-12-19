# 08 — Publishing

Türkçe: [08 — Yayın](../../plugin-guide/08-yayin.md)

- **Package name**: `orbis-<tool>`; entry point group `orbis.plugins`, with the manifest `id` as
  the name.
- **Dependency**: `orbis-recon` (do not set a lower bound). Compatibility is decided by
  `plugin_api` in the manifest, not by the platform version: an unsupported version is refused
  with a clear error (`E2005`), and the platform does not crash. Before a `plugin_api` is
  removed, a warning is given for at least one minor platform release.
- **Versioning**: SemVer. The user's approval is tied to the package version; every new version
  asks for approval again (`orbis plugin install`). This is on purpose (T12).
- **Release**: to PyPI with trusted publishing, without a long-lived API key. The CI workflow in
  the template runs the contract tests and `pip-audit`.
- **Changelog**: write down parser version changes (`@2`) and risk or test type changes
  clearly; the user's approval depends on them.

What the user does to install it:

```bash
pip install orbis-acmescan
orbis plugin install orbis-acmescan    # reads the warning, approves
```

orbis does not download the package itself; for a package that is not installed it gives
`E2008`.
