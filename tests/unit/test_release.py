"""Yayın betikleri (Faz 7 dal 7): yayın öncesi denetim ve yayın sonrası doğrulamanın ağsız kısmı."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO = Path(__file__).parents[2]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def check() -> ModuleType:
    return _load("release_check")


@pytest.fixture(scope="module")
def verify() -> ModuleType:
    return _load("release_verify")


def _repo(tmp: Path, version: str, init: str | None = None, heading: str | None = None) -> Path:
    (tmp / "src" / "orbis").mkdir(parents=True)
    (tmp / "pyproject.toml").write_text(f'[project]\nname = "orbis-recon"\nversion = "{version}"\n')
    (tmp / "src" / "orbis" / "__init__.py").write_text(
        f'"""x"""\n\n__version__ = "{init or version}"\n'
    )
    (tmp / "CHANGELOG.md").write_text(
        f"# x\n\n## [Unreleased]\n\n{heading or f'## [{version}] - 2026-12-20'}\n"
    )
    return tmp


@pytest.mark.parametrize(
    ("tag", "version", "pre"),
    [("v1.0.0", "1.0.0", False), ("v1.0.0rc1", "1.0.0rc1", True), ("v2.3.4b2", "2.3.4b2", True)],
)
def test_valid_tags(check: ModuleType, tmp_path: Path, tag: str, version: str, pre: bool) -> None:
    assert check.check(tag, _repo(tmp_path, version)) == (version, pre, [])


@pytest.mark.parametrize(
    "tag", ["1.0.0", "v1.0", "v1.0.0-rc1", "v1.0.0.post1", "v1.0.0rc", "vx.y.z"]
)
def test_invalid_tag_format(check: ModuleType, tmp_path: Path, tag: str) -> None:
    _, _, errors = check.check(tag, _repo(tmp_path, "1.0.0"))
    assert errors and "biçimi" in errors[0]


def test_every_mismatch_is_reported(check: ModuleType, tmp_path: Path) -> None:
    repo = _repo(tmp_path, "1.0.0", init="0.9.0", heading="## [0.9.0] - 2026-12-01")
    _, _, errors = check.check("v1.0.0", repo)
    assert len(errors) == 2
    assert any("__version__" in e for e in errors)
    assert any("CHANGELOG" in e for e in errors)


def test_changelog_heading_needs_a_date(check: ModuleType, tmp_path: Path) -> None:
    _, _, errors = check.check("v1.0.0", _repo(tmp_path, "1.0.0", heading="## [1.0.0]"))
    assert errors == ["CHANGELOG.md'de '## [1.0.0] - YYYY-MM-DD' başlığı yok"]


def test_this_repository_matches_its_own_version(check: ModuleType) -> None:
    """Depodaki sürüm, __version__ ve CHANGELOG başlığı tutarlı: etiket atılabilir durumda."""
    import tomllib

    version = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]
    _, _, errors = check.check(f"v{version}", REPO)
    # Sürümler arasında changelog.d/'de parça olması normaldir; sürüm PR'ı onları birleştirir.
    assert [e for e in errors if "changelog.d/" not in e] == []


def test_unmerged_fragments_break_the_release_check(check: ModuleType, tmp_path: Path) -> None:
    repo = _repo(tmp_path, "1.0.0")
    (repo / "changelog.d").mkdir()
    (repo / "changelog.d" / "README.md").write_text("açıklama\n")
    assert check.check("v1.0.0", repo)[2] == []  # README parça sayılmaz
    (repo / "changelog.d" / "120.fixed.md").write_text("- x\n")
    errors = check.check("v1.0.0", repo)[2]
    assert len(errors) == 1 and "120.fixed.md" in errors[0] and "changelog.py build" in errors[0]


def test_runtime_requirements_drop_extras(verify: ModuleType) -> None:
    requires = [
        "typer>=0.12",
        'tomli>=2; python_version < "3.11"',
        'pytest>=8; extra == "dev"',
        "ruff>=0.5 ; extra=='dev'",
    ]
    assert verify.runtime_requirements(requires) == [
        "typer>=0.12",
        'tomli>=2; python_version < "3.11"',
    ]
    assert verify.runtime_requirements(None) == []


def test_urls_point_only_to_the_two_indexes(verify: ModuleType) -> None:
    assert (
        verify.release_url("testpypi", "1.0.0rc1")
        == "https://test.pypi.org/pypi/orbis-recon/1.0.0rc1/json"
    )
    assert (
        verify.provenance_url("pypi", "1.0.0", "orbis_recon-1.0.0-py3-none-any.whl")
        == "https://pypi.org/integrity/orbis-recon/1.0.0/orbis_recon-1.0.0-py3-none-any.whl/provenance"
    )
    assert set(verify.HOSTS) == {"testpypi", "pypi"}
    assert verify.REPOSITORY == "https://github.com/Serhat-92/orbis"


# ------------------------------------------------------------------ release.yml sözleşmesi
@pytest.fixture(scope="module")
def workflow() -> dict:  # type: ignore[type-arg]
    data = yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text())
    assert isinstance(data, dict)
    return data


def test_release_runs_only_from_v_tags(workflow: dict) -> None:  # type: ignore[type-arg]
    triggers = workflow[True]  # PyYAML "on" anahtarını True okur
    assert triggers == {"push": {"tags": ["v*"]}}
    assert workflow["permissions"] == {"contents": "read"}


def test_id_token_only_in_publish_jobs(workflow: dict) -> None:  # type: ignore[type-arg]
    for name, job in workflow["jobs"].items():
        perms = job.get("permissions", {})
        if name in ("publish-testpypi", "publish-pypi"):
            assert perms == {"id-token": "write"}, name
            env = job["environment"]["name"]
            assert env == name.removeprefix("publish-"), name
        else:
            assert "id-token" not in perms, name
            assert "environment" not in job, name


def _needs(job: dict) -> list[str]:  # type: ignore[type-arg]
    needs = job["needs"]
    return [needs] if isinstance(needs, str) else list(needs)


def test_prerelease_goes_to_testpypi_first_then_pypi(workflow: dict) -> None:  # type: ignore[type-arg]
    """Ön sürüm: TestPyPI → doğrulama → PyPI. Kararlı: doğrudan PyPI. İptal edilen çalışma yayımlamaz."""
    jobs = workflow["jobs"]
    assert jobs["publish-testpypi"]["if"] == "needs.verify.outputs.prerelease == 'true'"
    pypi = jobs["publish-pypi"]
    assert set(_needs(pypi)) == {"verify", "build", "publish-testpypi", "verify-testpypi"}
    cond = " ".join(pypi["if"].split())
    assert cond.startswith("!cancelled()") and "always()" not in cond
    assert "needs.verify.result == 'success'" in cond
    assert "needs.build.result == 'success'" in cond
    assert (
        "(needs.verify.outputs.prerelease == 'false' || (needs.publish-testpypi.result == 'success'"
        " && needs.verify-testpypi.result == 'success'))"
    ) in cond
    assert pypi["environment"]["name"] == "pypi"  # kendi onayı korunur
    assert set(_needs(jobs["verify-pypi"])) == {"verify", "publish-pypi"}
    # Koşul açık olmalı: örtük success() kararlı sürümde işi atlatır (aşağıdaki _runs testi).
    assert "needs.publish-pypi.result == 'success'" in jobs["verify-pypi"]["if"]
    for name in ("build", "publish-testpypi", "publish-pypi"):
        assert "verify" in _needs(jobs[name])


def _publish_pypi_runs(
    prerelease: bool, testpypi: str, verify_testpypi: str, cancelled: bool
) -> bool:
    """publish-pypi koşulunun anlamı, iş akışındaki ifadeyle aynı (test aşağıda ifadeyi de denetler)."""
    return not cancelled and (
        not prerelease or (testpypi == "success" and verify_testpypi == "success")
    )


@pytest.mark.parametrize(
    ("prerelease", "testpypi", "verify_testpypi", "cancelled", "runs"),
    [
        (False, "skipped", "skipped", False, True),  # kararlı: TestPyPI atlanır, PyPI'ye gider
        (True, "success", "success", False, True),  # rc: TestPyPI doğrulandı → PyPI
        (True, "success", "failure", False, False),  # rc: TestPyPI doğrulaması kırıldı → PyPI yok
        (True, "failure", "skipped", False, False),  # rc: TestPyPI yüklemesi kırıldı → PyPI yok
        (True, "success", "success", True, False),  # iptal → yayın yok
        (False, "skipped", "skipped", True, False),
    ],
)
def test_publish_pypi_decision_table(
    prerelease: bool, testpypi: str, verify_testpypi: str, cancelled: bool, runs: bool
) -> None:
    assert _publish_pypi_runs(prerelease, testpypi, verify_testpypi, cancelled) is runs


def test_verify_pypi_installs_without_deps_from_pypi_only(workflow: dict) -> None:  # type: ignore[type-arg]
    script = "\n".join(s.get("run", "") for s in workflow["jobs"]["verify-pypi"]["steps"])
    assert "--index-url https://pypi.org/simple/ --no-deps" in script
    assert "release_verify.py files" in script and "--index pypi" in script
    assert "release_verify.py requirements" in script and "release_smoke.sh" in script
    assert "test.pypi.org" not in script


def test_no_token_and_no_mixed_indexes(workflow: dict) -> None:  # type: ignore[type-arg]
    text = (REPO / ".github" / "workflows" / "release.yml").read_text()
    assert "secrets." not in text
    assert "password" not in text
    assert "--extra-index-url" not in re.sub(r"#.*", "", text)
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout"):
                assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "http://pypi.org/x", "https://evil.example/pypi.org/"]
)
def test_only_index_https_urls_are_fetched(verify: ModuleType, url: str) -> None:
    with pytest.raises(ValueError, match="beklenmeyen adres"):
        verify._get(url)


def _runs(jobs: dict, results: dict[str, str], prerelease: bool) -> dict[str, str]:  # type: ignore[type-arg]
    """GitHub'ın iş atlama kuralı: koşulda durum işlevi yoksa örtük ``success()`` eklenir ve bu,
    işin bütün **dolaylı** gereklerinin de başarılı olmasını ister (atlanan iş başarılı sayılmaz)."""

    def ancestors(name: str) -> set[str]:
        direct = set(_needs(jobs[name])) if "needs" in jobs[name] else set()
        return direct.union(*(ancestors(n) for n in direct)) if direct else set()

    out: dict[str, str] = {}
    order = "verify build publish-testpypi verify-testpypi publish-pypi verify-pypi"
    for name in order.split():
        cond = " ".join(str(jobs[name].get("if", "")).split())
        implicit = "cancelled()" not in cond and "always()" not in cond
        ok = not implicit or all(out[n] == "success" for n in ancestors(name))
        for need in ancestors(name):
            cond = cond.replace(f"needs.{need}.result", repr(out[need]))
        cond = cond.removeprefix("${{").removesuffix("}}").strip()
        cond = cond.replace("needs.verify.outputs.prerelease", repr(str(prerelease).lower()))
        cond = cond.replace("!cancelled()", "True").replace("&&", " and ").replace("||", " or ")
        ok = ok and (not cond or bool(eval(cond, {"__builtins__": {}})))  # noqa: S307
        out[name] = results.get(name, "success") if ok else "skipped"
    return out


def test_pypi_release_is_verified_for_stable_and_prerelease(workflow: dict) -> None:  # type: ignore[type-arg]
    """1.0.0 yayınında ``verify-pypi`` atlandı: TestPyPI işleri kararlı sürümde atlanır ve örtük
    ``success()`` dolaylı gerekleri de sayar. Yayımlanan her sürüm PyPI'de doğrulanmalı."""
    jobs = workflow["jobs"]
    assert set(_runs(jobs, {}, prerelease=True)) == set(jobs)
    stable = _runs(jobs, {}, prerelease=False)
    assert stable["publish-testpypi"] == stable["verify-testpypi"] == "skipped"
    assert stable["publish-pypi"] == "success" and stable["verify-pypi"] == "success"
    assert set(_runs(jobs, {}, prerelease=True).values()) == {"success"}
    # Yayın başarısızsa ya da hiç çalışmadıysa doğrulama da çalışmaz.
    assert _runs(jobs, {"publish-pypi": "failure"}, prerelease=False)["verify-pypi"] == "skipped"
    assert _runs(jobs, {"verify": "failure"}, prerelease=False)["verify-pypi"] == "skipped"
