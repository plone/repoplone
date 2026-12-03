from pathlib import Path

import pytest
import shutil
import tomlkit


RESOURCES = Path(__file__).parent / "_resources"


@pytest.fixture(scope="session")
def test_resources_dir() -> Path:
    return RESOURCES


@pytest.fixture
def test_dir(monkeypatch, tmp_path) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def get_resource_file():
    def func(name: str) -> Path:
        return RESOURCES / name

    return func


@pytest.fixture
def repository_toml_factory(test_dir, get_resource_file):
    def func(filename: str) -> Path:
        src = get_resource_file(filename).read_text()
        dst = test_dir / "repository.toml"
        dst.write_text(src)
        return test_dir

    return func


@pytest.fixture
def toml_parse():
    def func(path: Path) -> dict:
        return tomlkit.parse(path.read_text())

    return func


@pytest.fixture
def update_pyproject():
    from repoplone.utils.dependencies import update_pyproject

    def func(
        path: Path,
        package: str,
        version: str,
        constraints: list[str],
        python_versions: list[str] | None = None,
        plone_versions: list[str] | None = None,
    ) -> None:
        update_pyproject(
            path, package, version, constraints, python_versions, plone_versions
        )

    return func


@pytest.fixture
def test_public_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake_distribution"
    dst = tmp_path / "fake_distribution"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_internal_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-project"
    dst = tmp_path / "fake-project"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_internal_project_calver(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-project-calver"
    dst = tmp_path / "fake-project-calver"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_internal_project_from_distribution(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-project-from-distribution"
    dst = tmp_path / "fake-project-from-distribution"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_project_root_changelog(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-project-root-changelog"
    dst = tmp_path / "fake-project-root-changelog"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_frontend_base_package(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "frontend-base-package"
    dst = tmp_path / "frontend-base-package"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_addon(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-addon"
    dst = tmp_path / "fake-addon"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_backend_only_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-backend-only"
    dst = tmp_path / "fake-backend-only"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_frontend_only_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-frontend-only"
    dst = tmp_path / "fake-frontend-only"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_backend_only_no_section_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-backend-only-no-section"
    dst = tmp_path / "fake-backend-only-no-section"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_frontend_only_no_section_project(monkeypatch, tmp_path) -> Path:
    src = RESOURCES / "fake-frontend-only-no-section"
    dst = tmp_path / "fake-frontend-only-no-section"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_multi_package_project(monkeypatch, tmp_path) -> Path:
    """A spec 2 project with two python and two node packages."""
    src = RESOURCES / "fake-multi-package"
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_root_package_project(monkeypatch, tmp_path) -> Path:
    """A spec 2 project with one generic Python package at the root."""
    src = RESOURCES / "fake-root-package"
    dst = tmp_path / "fake-root-package"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_components_project(monkeypatch, tmp_path) -> Path:
    """A spec 2 project declaring backend, volto and aurora components."""
    src = RESOURCES / "fake-components"
    dst = tmp_path / "fake-components"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def test_frontend_root_package_project(monkeypatch, tmp_path) -> Path:
    """A spec 2 frontend-only project whose Volto add-on is the repository."""
    src = RESOURCES / "fake-frontend-root-package"
    dst = tmp_path / "fake-frontend-root-package"
    shutil.copytree(src, dst)
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def bust_path_cache():
    from repoplone.utils import _path

    for name in ("get_cwd_path",):
        func = getattr(_path, name)
        func.cache_clear()


@pytest.fixture
def bust_package_versions_cache():
    from repoplone.utils.dependencies import versions

    for name in ("npm_package_versions", "pypi_package_versions"):
        func = getattr(versions, name)
        func.cache_clear()


@pytest.fixture(scope="session")
def vcr_config():
    return {
        "filter_headers": ["authorization"],
        "ignore_localhost": True,
        "record_mode": "once",
    }


@pytest.fixture(scope="session")
def vcr_cassette_dir(request):
    return str(RESOURCES / "vcr")


@pytest.fixture
def settings(test_public_project, bust_path_cache):
    # get_cwd_path is cached, so without busting it this answers with whichever
    # project a test earlier in the session chdir-ed into.
    from repoplone import settings

    return settings.get_settings()


@pytest.fixture
def initialize_repo():
    from git import Repo
    from repoplone.utils import _git

    def func(path: Path) -> Repo:
        repo = _git._initialize_repo_for_project(path)
        # Initial commit
        git_cmd = repo.git
        git_cmd.config("--local", "user.email", "'foo@example.com'")
        git_cmd.config("--local", "user.name", "'John Doe'")
        git_cmd.add(".")
        git_cmd.commit("-m", "Initial commit")
        # Add a tag
        _git.create_version_tag(repo, "1.0.0a0", "Release 1.0.0a0")
        return repo

    return func


@pytest.fixture
def requests_timeout(monkeypatch):
    import requests

    def mock_get(*args, **kwargs):
        raise requests.ConnectTimeout("Connection timed out")

    monkeypatch.setattr(requests, "get", mock_get)


@pytest.fixture
def set_environment_variables(monkeypatch):
    """Remove environment variables that could interfere with the tests."""
    to_remove = ["GITHUB_TOKEN", "UV_PUBLISH_TOKEN", "NPM_TOKEN"]

    def func(env_vars: dict[str, str]):
        from repoplone.utils import _github

        _github._reset_gh_cli_token_cache()
        for var in to_remove:
            monkeypatch.delenv(var, raising=False)
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)

    return func
