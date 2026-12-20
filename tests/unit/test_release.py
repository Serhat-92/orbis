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
    assert errors == []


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


def test_prerelease_goes_to_testpypi_stable_to_pypi(workflow: dict) -> None:  # type: ignore[type-arg]
    jobs = workflow["jobs"]
    assert jobs["publish-testpypi"]["if"] == "needs.verify.outputs.prerelease == 'true'"
    assert jobs["publish-pypi"]["if"] == "needs.verify.outputs.prerelease == 'false'"
    for name in ("build", "publish-testpypi", "publish-pypi"):
        assert "verify" in (
            [jobs[name]["needs"]] if isinstance(jobs[name]["needs"], str) else jobs[name]["needs"]
        )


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
