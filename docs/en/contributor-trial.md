# Outside contributor trial: write an adapter with the guide

Türkçe: [Harici katkıcı denemesi](../contributor-trial.md)

> This page checks the first item of the Phase 6 definition of done: **"Another developer can
> build a new tool adapter without changing the core source code (confirmed by at least one
> outside contribution)."** Give it to someone who has not seen orbis before. During the task,
> do not ask the orbis developers for help; write down every place where you get stuck. Those
> notes are the real result.

## Task (about 2–4 hours)

1. On a **clean machine** (or a new user account / virtual machine): Linux, Python 3.12+,
   Docker and `git`.
2. Install orbis **from the release candidate on PyPI** (not from the source code):

   ```bash
   python3 -m venv ~/orbis-trial && . ~/orbis-trial/bin/activate
   pip install --pre "orbis-recon==1.0.0rc6"
   orbis --version                     # orbis 1.0.0rc6
   ```

3. Clone the repository at the tag of the same version, for the template, the lab and the
   documentation, but **do not look into or change anything under `src/`**:

   ```bash
   git clone --branch v1.0.0rc6 https://github.com/Serhat-92/orbis orbis-src
   export ORBIS_TEMPLATE="$PWD/orbis-src/templates/plugin"
   ```

   Read only: the [plugin guide](plugin-guide/README.md), [plugins.md](plugins.md) and
   `templates/plugin/` (the template).
4. Start the lab (it listens only on `127.0.0.1`; HTTP on `127.0.0.1:18080`):

   ```bash
   cd orbis-src && lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait web-static && cd ..
   ```

5. Write an orbis adapter for the tool below as a **separate package**: copy the template,
   name it with `python rename.py <name>`, and fill in the manifest, adapter, parser and KB.
6. Capture the tool's **real** output only against the lab target (`http://127.0.0.1:18080/`),
   add it as a fixture (guide chapter 07: clean it with documentation ranges) and make the
   goldens with `orbis plugin test . --update-golden`.
7. Done when:
   - `orbis plugin test .` **passes** (the warning about a single tool version is accepted);
   - after `orbis plugin install <package>`, `orbis plugin list` shows the plugin as `loaded`;
   - `orbis scan run <id> http://127.0.0.1:18080/` against the lab ends as `COMPLETED`, and
     `orbis assets list` / `orbis findings list` show something.
8. Hand in your package (as a repository or an archive) and the feedback form below.

**Rules:** do not scan any target outside the lab. If it looks like you need to change the
core, stop and write that in the form; that is a valid result too.

Note: `rename.py` prints its messages in Turkish only.

## Suggested tool: `wafw00f`

| Criterion | Why |
|---|---|
| Easy to install | `pip install wafw00f` (Python; no Go, no build) |
| Structured output | A JSON output file (`-o <file>.json`, `-f json`). Per record: URL, whether a WAF was detected, the WAF name and vendor |
| Safe against the lab | Few requests to one web target. The lab nginx has no WAF; the expected result is "no WAF" |
| Not in the core | No clash with existing adapters; it needs a new observation mapping (technology or finding) |
| Instructive decisions | Risk level: wafw00f may send attack-like payloads to trigger a WAF, so is it `active` or `active-light`? Forbidden flags: input file `-i`, header file `-H`, proxy `-p`, output `-o`. Following redirects (turned off with `-r`) |

Check the flag names and JSON fields against the `wafw00f -h` output of the version you
install. This page was written without running the tool; a version difference is a real case
the guide should handle.

**Alternative:** `katana` (ProjectDiscovery crawler; JSONL output, a shallow crawl with `-d 1`).
It needs a Go binary. Note: seeing how the guide handles the scope/domain limit flags, so that
it does not follow outside links, is part of the trial.

## Feedback form

Answer these questions briefly when you hand in (bullet points are enough):

1. **Time:** how many hours did it take in total? Where did most of the time go (setup,
   manifest, parser, fixtures, tests)?
2. **First stop:** where did you first get stuck, and what did you look for in the guide but
   not find?
3. **Guide:** which part was wrong, missing or out of date? (page and line)
4. **Template:** did `rename.py` and the template code make your work easier? What did you have
   to delete or change?
5. **SDK:** did you need anything outside `orbis.sdk`? (If yes, what and why; SDK003 refuses
   it.)
6. **Contract tests:** which rule (SDK001–SDK015) failed, and did the error message clearly say
   what to fix?
7. **Core:** did you have to change or read orbis's source code? Which file, and why?
8. **Security:** were the approval screen and the warnings (`orbis plugin install`) clear?
9. **Overall:** on a scale of 1–5, how willing are you to write the next tool, and your most
   important suggestion in one sentence.

## Status

**Waiting for outside confirmation; the trial is open.** The planned window was 2026-12-20 →
2027-01-03. On 2026-12-27 the maintainer decided to ship v1.0.0 before the window ended; no
outside feedback had arrived by then. The first item of the Phase 6 definition of done is
therefore recorded as **not met** in v1.0.0 (Phase 7 plan, branch G), and only a real outside
trial closes it. Fixes from feedback come as separate small PRs. The `plugin_api` and
`orbis.sdk` surface is covered by the [stability promise](stability.md) for all of 1.x.

The guide walk in CI and the two community adapters show that writing an adapter without
touching the core is technically possible. They do not replace an outside contribution.

**Check of this page (2026-12-26):** the steps were walked in a clean environment (a new venv,
a temporary home folder) with `orbis-recon 1.0.0rc6` from PyPI: install and `orbis --version`,
`git clone --branch v1.0.0rc6`, copying the template and `rename.py`,
`orbis plugin test . --verified` (SDK001–SDK015), the template's tests, `orbis plugin install`,
`plugin list` (`loaded`), a scan of `http://127.0.0.1:18080/` with the template's fake tool
(`COMPLETED`), `assets show`, `assets list` and `findings list`. The Docker lab (step 4) was not
started again with rc6: it was checked on 2026-12-23 with `1.0.0rc4` (`web-static` answered on
`http://127.0.0.1:18080/`), and `lab/` has not changed since. **Not checked:** step 6, an
adapter for the real tool and a scan with it; that is the task of the trial. Notes:
`git clone --branch v1.0.0rc6` prints "warning: refs/tags/v1.0.0rc6 … is not a commit!"; this
is normal for a signed (annotated) tag and the right commit is checked out. For a few minutes
after a release, PyPI may not list the new version yet; wait and run `pip install` again. The
output of `rename.py` is in Turkish only.
