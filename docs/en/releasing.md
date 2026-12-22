# Releasing

Türkçe: [Yayın süreci](../releasing.md)

orbis is published to PyPI as `orbis-recon`, only from GitHub Actions, only from a signed `v*`
tag, with **trusted publishing** (no API token) and **PEP 740 attestations**. The workflow is
[`.github/workflows/release.yml`](../../.github/workflows/release.yml).

```text
stable      vX.Y.Z       verify ─► build ─► publish-pypi ─► verify-pypi
pre-release vX.Y.ZrcN    verify ─► build ─► publish-testpypi ─► verify-testpypi ─► publish-pypi ─► verify-pypi
```

| Job | What it does | If it fails |
|---|---|---|
| `verify` | The tag is `vX.Y.Z` or `vX.Y.Z{a,b,rc}N`; it matches `project.version` in `pyproject.toml`, `orbis.__version__` and a `## [X.Y.Z…] - YYYY-MM-DD` heading in `CHANGELOG.md`; no unmerged fragment is left in `changelog.d/` (`scripts/release_check.py`) | Nothing is built or published |
| `build` | `uv build` (sdist + wheel); installs only the wheel in a clean venv and runs a smoke test (`scripts/release_smoke.sh`: version, `orbis doctor`, scope, KB; no network, no tool runs) | Nothing is published |
| `publish-testpypi` | Pre-releases only; `testpypi` environment: **waits for your approval** | Nothing goes to PyPI |
| `publish-pypi` | Stable releases directly; pre-releases **only after** `publish-testpypi` and `verify-testpypi` passed; `pypi` environment: **waits for your approval** (a second, separate approval for a pre-release). Does not start if the run was cancelled | — |
| `verify-testpypi` / `verify-pypi` | The files on the index are the same as the built ones (sha256); each file's attestation is verified against `https://github.com/Serhat-92/orbis`; clean install and smoke test. From TestPyPI only `orbis-recon` is installed (`--no-deps`); its dependencies come only from PyPI (the two indexes are never mixed). On PyPI the same: `orbis-recon` with `--no-deps`, then its dependencies | The release is visible but not confirmed: investigate before announcing |

## One-time setup

### PyPI and TestPyPI (maintainer account)

Separate accounts on [pypi.org](https://pypi.org) and [test.pypi.org](https://test.pypi.org),
both with 2FA. In each: Account → Publishing → "Add a new pending publisher" → GitHub:

| Field | PyPI | TestPyPI |
|---|---|---|
| PyPI Project Name | `orbis-recon` | `orbis-recon` |
| Owner | `Serhat-92` | `Serhat-92` |
| Repository name | `orbis` | `orbis` |
| Workflow name | `release.yml` | `release.yml` |
| Environment name | `pypi` | `testpypi` |

Write the workflow name exactly: no path, no spaces. A pending publisher **does not reserve the
name**: publish soon after creating it.

### GitHub (done for this repository)

- Environments `testpypi` and `pypi`: required reviewer `Serhat-92`, "Prevent self-review" off
  (a single maintainer must be able to approve), deployments only from tags matching `v*`.
- Tag rulesets for `v*`: `etiket-olusturma` (only repository admins can create tags) and
  `etiket-koruma` (nobody can update, force-move or delete a tag).

## Release checklist

1. `main` is green; `tests/compat` passes; every **KIRICI** (breaking) change is in
   `[Unreleased]` or in a `changelog.d/*.breaking.md` fragment
   (`python scripts/changelog.py pending` lists them).
2. Open the release PR from a `release/X.Y.Z` branch (the CHANGELOG guard allows changes to
   `CHANGELOG.md` only on these branches). It sets the version in `pyproject.toml`,
   `src/orbis/__init__.py` and `uv.lock` and merges the fragments:

   ```bash
   python scripts/changelog.py build --version X.Y.Z --date YYYY-MM-DD
   ```

   The `[Unreleased]` entries and all fragments move into `## [X.Y.Z] - YYYY-MM-DD` (add the
   known limits by hand) and the fragment files are deleted. If any fragment is left, CI and
   `release_check.py` stop. Merge it.
3. Create and push a **signed** tag on the merge commit (your signing key must be set up in
   git):

   ```bash
   git switch main && git pull --ff-only
   git tag -s v1.0.0rc1 -m "orbis 1.0.0rc1"
   git tag -v v1.0.0rc1
   git push origin v1.0.0rc1
   ```

4. In the Actions tab, open the `release` run and approve the environment (`testpypi` for a
   pre-release, `pypi` for a stable release).
5. Check that the `verify-testpypi` / `verify-pypi` job is green.
6. A release candidate goes to TestPyPI first and, after that passes and you approve again, to
   PyPI. The stable `vX.Y.Z` goes to PyPI directly.

## Pre-releases on PyPI

Release candidates (`a`, `b`, `rc`) are also published to PyPI. pip prefers stable releases,
but **if a project has no stable release, pip falls back to pre-releases**. So:

```bash
pip install orbis-recon               # before v1.0.0: the newest release candidate (pip's fallback)
                                      # from v1.0.0 on: the newest stable release only
pip install --pre orbis-recon         # the newest release, pre-releases included
pip install orbis-recon==1.0.0rc2     # exactly this version
```

Checked on PyPI with orbis-recon 1.0.0rc2: `pip install --dry-run orbis-recon` (without
`--pre`) reports "Would install orbis-recon-1.0.0rc2".

## Yanking a broken release

A version on PyPI **cannot be uploaded again**: a file name can never be reused, even after the
release is deleted. Deleting a release is possible but does not free the version and breaks
everyone who pinned it. So a broken release is not deleted; it is **yanked**:

1. On pypi.org: the project → Manage → Releases → the version → Options → **Yank**, with a
   reason (for example "broken install, use 1.0.0rc3").
2. A yanked version stays downloadable for anyone who pins it exactly (`==`), but pip no longer
   picks it for a range or for `pip install orbis-recon` (PEP 592).
3. Fix the problem with a **new** version and a new tag. The `v*` tags cannot be moved or
   deleted (ruleset).

TestPyPI works the same way, but it is a test index: its data can be cleaned up by PyPI.

A tag cannot be moved or deleted (ruleset). If a release is broken, fix it with a new version
number.

## Installing a release

```bash
pip install orbis-recon==1.0.0
```

To pin every file by hash (the whole dependency tree):

```bash
echo "orbis-recon==1.0.0" > requirements.in
uv pip compile --generate-hashes requirements.in -o requirements.txt
pip install --require-hashes -r requirements.txt
```

To check an attestation yourself:

```bash
pip install pypi-attestations
pypi-attestations verify pypi --repository https://github.com/Serhat-92/orbis \
  pypi:orbis_recon-1.0.0-py3-none-any.whl
```

To try a release candidate from TestPyPI, install **only** `orbis-recon` from there and its
dependencies from PyPI. Do not use `--extra-index-url`: pip would take the highest version of
any package from either index.

```bash
python3 -m venv rc && . rc/bin/activate
pip install --index-url https://test.pypi.org/simple/ --no-deps orbis-recon==1.0.0rc1
python -c "from importlib.metadata import requires; print('\n'.join(r for r in requires('orbis-recon') if 'extra' not in r))" > reqs.txt
pip install --index-url https://pypi.org/simple/ -r reqs.txt
orbis --version
```
