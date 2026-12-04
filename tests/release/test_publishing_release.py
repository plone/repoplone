"""Cover how a release uses the publishing mode and index of each package.

``local`` uploads to the package's index and checks the registry there;
``trusted`` sets the version and changelog, and leaves the upload and the
authentication check to the CI workflow; ``none`` is never published.
"""

from pathlib import Path
from repoplone import _types as t
from repoplone import settings as settings_utils
from repoplone.integrations.release_it import ReleaseIt
from repoplone.integrations.uv import UV
from repoplone.utils import release as release_utils

import pytest
import shutil


TEST_INDEX = "https://test.pypi.org/legacy/"


@pytest.fixture
def settings(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    shutil.copy(
        test_resources_dir / "publishing" / "table.toml", dst / "repository.toml"
    )
    monkeypatch.chdir(dst)
    return settings_utils.get_settings()


def _package(settings, name: str) -> t.Package:
    return next(package for package in settings.packages if package.name == name)


class _Result:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture
def backend_calls(monkeypatch):
    """Record what a backend release writes and uploads."""
    recorded: dict[str, list] = {"version": [], "changelog": [], "publish": []}
    monkeypatch.setattr(release_utils.PoCompile, "run", lambda self: None)
    monkeypatch.setattr(release_utils, "already_published", lambda package, v: False)
    monkeypatch.setattr(release_utils, "list_release_files", lambda *a, **k: [])
    monkeypatch.setattr(release_utils, "remove_release_files", lambda *a, **k: None)
    monkeypatch.setattr(
        release_utils,
        "update_backend_version",
        lambda path, version: recorded["version"].append(version),
    )
    monkeypatch.setattr(
        release_utils,
        "update_backend_changelog",
        lambda *args, **kwargs: recorded["changelog"].append("built") or "",
    )

    class _UV:
        def __init__(self, path):
            pass

        def build(self):
            pass

        def publish(self, index=""):
            recorded["publish"].append(index)

    monkeypatch.setattr(release_utils, "UV", _UV)
    return recorded


def test_a_trusted_package_sets_the_version_and_skips_the_upload(
    settings, backend_calls
):
    theme = _package(settings, "acme.theme")
    release_utils.release_backend(settings, theme, "1.1.0", dry_run=False)
    assert backend_calls["version"] == ["1.1.0"]
    assert backend_calls["changelog"] == ["built"]
    assert backend_calls["publish"] == []


def test_a_local_package_uploads_to_its_index(settings, backend_calls):
    core = _package(settings, "acme.core")
    release_utils.release_backend(settings, core, "1.1.0", dry_run=False)
    assert backend_calls["publish"] == [TEST_INDEX]


def test_uv_publish_passes_the_index_as_publish_url(monkeypatch):
    seen: list[list[str]] = []

    def fake_run(self, command, args, env=None):
        seen.append([command, *args])
        return _Result(0, "", "")

    monkeypatch.setattr(UV, "_run", fake_run)
    assert UV(Path(".")).publish(TEST_INDEX) is True
    assert seen == [["uv", "publish", "--publish-url", TEST_INDEX]]


def test_uv_publish_without_an_index_keeps_uv_default(monkeypatch):
    seen: list[list[str]] = []

    def fake_run(self, command, args, env=None):
        seen.append([command, *args])
        return _Result(0, "", "")

    monkeypatch.setattr(UV, "_run", fake_run)
    UV(Path(".")).publish()
    assert seen == [["uv", "publish"]]


def test_sanity_check_authenticates_each_publishing_index_once(settings, monkeypatch):
    """Trusted and none packages are not checked; local ones check their index."""
    uv_indexes: list[str] = []
    npm_indexes: list[str] = []

    class _UV:
        min_version = UV.min_version

        def __init__(self, path):
            pass

        def check_authentication(self, index=""):
            uv_indexes.append(index)
            return True

        def check_version(self):
            return True

    class _ReleaseIt:
        def __init__(self, path):
            pass

        def check_authentication(self, index=""):
            npm_indexes.append(index)
            return True

    monkeypatch.setattr(release_utils, "UV", _UV)
    monkeypatch.setattr(release_utils, "ReleaseIt", _ReleaseIt)
    monkeypatch.setattr(release_utils, "gh_check_token", lambda settings: "token")
    result = release_utils.sanity_check(settings)
    assert result.errors == []
    assert uv_indexes == [TEST_INDEX]
    assert npm_indexes == ["https://registry.npmjs.org/"]


def test_already_published_reads_the_index_json_api(settings, monkeypatch):
    seen: list[tuple[str, str]] = []

    def lookup(package_name: str = "", api: str = "") -> list[str]:
        seen.append((package_name, api))
        return ["1.0.0"]

    monkeypatch.setattr(release_utils.dep_versions, "pypi_package_versions", lookup)
    core = _package(settings, "acme.core")
    assert release_utils.already_published(core, "1.0.0") is True
    assert seen == [("acme.core", "https://test.pypi.org/pypi")]


def test_an_index_without_a_known_api_is_not_checked(settings, monkeypatch):
    """Skipping the check is the documented limit: nothing is guessed."""
    seen: list[str] = []
    monkeypatch.setattr(
        release_utils.dep_versions,
        "pypi_package_versions",
        lambda *a, **k: seen.append("asked") or ["1.0.0"],
    )
    core = _package(settings, "acme.core")
    core.publishing_index = "https://devpi.example.com/root/pypi/"
    assert release_utils.already_published(core, "1.0.0") is False
    assert seen == []


def test_npm_already_published_reads_the_package_index(settings, monkeypatch):
    seen: list[tuple[str, str]] = []

    def lookup(package_name: str = "", registry: str = "") -> list[str]:
        seen.append((package_name, registry))
        return []

    monkeypatch.setattr(release_utils.dep_versions, "npm_package_versions", lookup)
    theme = _package(settings, "@acme/volto-theme")
    assert release_utils.already_published(theme, "1.0.0") is False
    assert seen == [("@acme/volto-theme", "https://registry.npmjs.org/")]


def test_release_it_receives_the_index(settings, monkeypatch):
    seen: list[dict] = []

    class _ReleaseIt:
        def __init__(self, path):
            pass

        def run(self, dry_run, publish, version, bump=True, index=""):
            seen.append({"index": index, "publish": publish, "bump": bump})
            return True

    monkeypatch.setattr(release_utils, "ReleaseIt", _ReleaseIt)
    monkeypatch.setattr(release_utils, "already_published", lambda package, v: False)
    theme = _package(settings, "@acme/volto-theme")
    release_utils.release_frontend(settings, theme, "1.1.0", dry_run=False)
    assert seen == [
        {"index": "https://registry.npmjs.org/", "publish": True, "bump": True}
    ]


def test_release_it_passes_the_index_to_npm_through_the_environment(monkeypatch):
    seen: list[dict] = []

    def fake_run(self, command, args, env=None):
        seen.append({"command": command, "env": env})
        return _Result(0)

    monkeypatch.setattr(ReleaseIt, "_run", fake_run)
    ReleaseIt(Path(".")).run(
        dry_run=False, publish=True, version="1.1.0", index="https://npm.example.com/"
    )
    assert seen[0]["env"] == {"npm_config_registry": "https://npm.example.com/"}


def test_release_it_without_an_index_leaves_the_environment_alone(monkeypatch):
    seen: list[dict] = []

    def fake_run(self, command, args, env=None):
        seen.append({"env": env})
        return _Result(0)

    monkeypatch.setattr(ReleaseIt, "_run", fake_run)
    ReleaseIt(Path(".")).run(dry_run=False, publish=True, version="1.1.0")
    assert seen == [{"env": None}]
