from .parser import parse_config
from dynaconf.base import LazySettings
from pathlib import Path
from repoplone import _types as t
from repoplone import utils
from repoplone.exceptions import RepoPloneException
from repoplone.release.config import build_release_steps
from repoplone.utils import _git as git_utils
from repoplone.utils._github import derive_issues_url
from repoplone.utils._path import get_cwd_path
from typing import Any

import warnings


DEPRECATIONS: dict[str, dict] = {
    "repository.managed_by_uv": {
        "path": ("REPOSITORY", "managed_by_uv"),
        "version": "1.0.0",
    },
    "backend.path": {
        "path": ("BACKEND", "path"),
        "version": "1.0.0",
    },
    "frontend.path": {
        "path": ("FRONTEND", "path"),
        "version": "1.0.0",
    },
    "repository.compose": {
        "path": ("REPOSITORY", "compose"),
        "data_type": str,
        "version": "1.0.0",
    },
}


def _check_deprecations(raw_settings: LazySettings) -> list[str]:
    """List deprecations found in repository.toml."""
    deprecations = []
    as_dict: dict = raw_settings.as_dict()
    for key, info in DEPRECATIONS.items():
        value: Any = as_dict
        for item in info["path"]:
            value = value.get(item, None)
            if value is None:
                break
        version = info["version"]
        data_type = info.get("data_type")
        if data_type and isinstance(value, data_type):
            deprecations.append(
                f"Setting {key} as `{data_type.__name__}` is deprecated "
                f"and will be removed in version {version}"
            )
        elif value and not data_type:
            deprecations.append(
                f"Setting {key} is deprecated and will be removed in version {version}"
            )
    return deprecations


def _get_compose_path(root_path: Path, raw_settings: LazySettings) -> list[Path]:
    paths = []
    raw_compose = raw_settings.repository.compose
    if isinstance(raw_compose, str):
        raw_compose = [raw_compose]
    for compose_file in raw_compose:
        paths.append(root_path / compose_file)
    return paths


def _check_spec_version(raw_settings: LazySettings) -> None:
    """Refuse a repository.toml written for a specification this version does not read.

    A missing ``spec_version`` and the specification 1 (int or string) are accepted.
    Anything else would be read without error and yield no packages, so it stops here.

    :raises RepoPloneException: When the file declares an unsupported specification.
    """
    spec_version = raw_settings.get("spec_version", None)
    if spec_version is None:
        return
    if not isinstance(spec_version, bool) and str(spec_version) == "1":
        return
    raise RepoPloneException(
        f"repository.toml uses specification {spec_version}, which needs repoplone 2. "
        'Run this repository with `uvx --from "repoplone>=2" repoplone`, '
        "or pin repoplone 2 in the project."
    )


def _get_raw_settings(cwd_path: Path) -> LazySettings:
    raw_settings = parse_config(cwd_path)
    _check_spec_version(raw_settings)
    try:
        _ = raw_settings.repository.name
    except AttributeError:
        raise RuntimeError() from None
    for deprecation in _check_deprecations(raw_settings):
        warnings.warn(deprecation, DeprecationWarning, 1)
    return raw_settings


def _get_settings(cwd_path: Path) -> t.RepositorySettings:
    """Given a path to a repository root or repository.toml

    return repository settings."""
    raw_settings = _get_raw_settings(cwd_path)
    repository = raw_settings.repository
    root_path: Path = repository.__root__
    name: str = repository.name
    container_images_prefix: str = repository.get("container_images_prefix", "") or ""
    root_changelog: Path = root_path / repository.changelog
    version_path: Path = root_path / repository.version
    version: str = version_path.read_text().strip()
    version_format: str = repository.get("version_format", "semver")
    compose_path: list[Path] = _get_compose_path(root_path, raw_settings)
    repository_towncrier: dict = repository.get("towncrier", {})
    backend = utils.get_backend(root_path, raw_settings)
    managed_by_uv = backend.managed_by_uv
    frontend = utils.get_frontend(root_path, raw_settings)
    towncrier = utils.get_towncrier_settings(
        root_path, backend, frontend, repository_towncrier
    )
    changelogs = utils.get_changelogs(root_changelog, backend, frontend)
    remote_origin = git_utils.remote_origin(root_path)
    issues_url: str = repository.get("issues_url", "") or ""
    if not issues_url:
        issues_url = derive_issues_url(remote_origin)
    raw_release = repository.get("release", None)
    if hasattr(raw_release, "to_dict"):
        raw_release = raw_release.to_dict()
    release_steps = build_release_steps(raw_release)
    return t.RepositorySettings(
        name=name,
        managed_by_uv=managed_by_uv,
        root_path=root_path,
        version=version,
        version_format=version_format,
        container_images_prefix=container_images_prefix,
        backend=backend,
        frontend=frontend,
        version_path=version_path,
        compose_path=compose_path,
        towncrier=towncrier,
        changelogs=changelogs,
        release_steps=release_steps,
        remote_origin=remote_origin,
        issues_url=issues_url,
    )


def get_settings() -> t.RepositorySettings:
    """Return base settings."""
    cwd_path = get_cwd_path()
    return _get_settings(cwd_path)
