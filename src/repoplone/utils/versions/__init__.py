from . import calver
from . import semver
from packaging.version import InvalidVersion
from packaging.version import Version as PyPIVersion
from pathlib import Path
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException
from repoplone.utils._hatch import get_hatch
from repoplone.utils._path import change_cwd

import json
import re


VERSION_PATTERNS = (
    (r"^(a)(\d{1,2})", r"alpha.\2"),
    (r"^(b)(\d{1,2})", r"beta.\2"),
    (r"^(rc)(\d{1,2})", r"rc.\2"),
)


def semver_from_tag(tag: str) -> str | None:
    """Convert a tag into a string with semver version."""
    if not semver.is_semver(tag):
        try:
            version = convert_python_node_version(tag)
        except Exception:
            version = None
    else:
        version = tag
    return version


def convert_python_node_version(version: str) -> str:
    """Converts a PyPI version into a semver version

    :param ver: the PyPI version
    :return: a semver version
    :raises ValueError: if epoch or post parts are used
    """
    pypi_version = PyPIVersion(version)
    pre = None if not pypi_version.pre else "".join([str(i) for i in pypi_version.pre])
    if pre:
        for raw_pattern, replace in VERSION_PATTERNS:
            pattern = re.compile(raw_pattern)
            if re.search(pattern, pre):
                pre = re.sub(pattern, replace, pre)

    if pypi_version.dev is not None:
        # A prerelease, not build metadata: npm drops build metadata, so
        # 1.0.0.dev0 would become 1.0.0, the release it leads to.
        dev = f"dev.{pypi_version.dev}"
        pre = f"{pre}.{dev}" if pre else dev
    parts = list(pypi_version.release)
    if len(parts) == 2:
        parts.append(0)
    major, minor, patch = parts
    version = str(semver.version_from_parts(major, minor, patch, pre))
    return version


def is_post_release(version: str) -> bool:
    """Return whether a PyPI version is a post release, such as ``1.0.0.post1``.

    :param version: the PyPI version
    :returns: True when the version has a post release part
    """
    return PyPIVersion(version).post is not None


def convert_node_python_version(version: str) -> str:
    """Converts a semver version into a PyPI version

    :param version: the semver version
    :return: a PyPI version
    """
    # Parse the semver version
    parsed = semver.Version.parse(version)
    major = parsed.major
    minor = parsed.minor
    patch = parsed.patch
    prerelease = parsed.prerelease
    build = parsed.build

    # Build base version
    pypi_version = f"{major}.{minor}.{patch}"

    # Convert prerelease back to PyPI format
    if prerelease:
        pre_str = str(prerelease)
        # Reverse the patterns: alpha.X -> aX, beta.X -> bX, rc.X -> rcX
        pre_str = re.sub(r"alpha\.(\d+)", r"a\1", pre_str)
        pre_str = re.sub(r"beta\.(\d+)", r"b\1", pre_str)
        pre_str = re.sub(r"rc\.(\d+)", r"rc\1", pre_str)
        pre_str = re.sub(r"\.?dev\.(\d+)", r".dev\1", pre_str)
        pypi_version += pre_str

    # Convert build to dev release
    if build:
        pypi_version += f".dev{build}"

    return pypi_version


def get_repository_version(settings: t.RepositorySettings) -> str:
    """Return the currect repository version."""
    version_path = settings.version_path
    return version_path.read_text().strip()


def get_backend_version(backend_path: Path) -> str:
    """Get the current version used by the backend."""
    hatch = get_hatch()
    with change_cwd(backend_path):
        result = hatch("project", ("metadata"))
    if result.exit_code != 0:
        raise RuntimeError("Error getting backend version")
    metadata = json.loads(result.stdout.strip())
    version = metadata["version"]
    return version


def get_frontend_version(frontend_package_path: Path) -> str:
    """Get the current version used by the frontend."""
    package_json = (frontend_package_path / "package.json").resolve()
    package_data = json.loads(package_json.read_text())
    return package_data["version"]


def update_backend_version(backend_path: Path, version: str) -> str:
    """Update version used by the backend."""
    hatch = get_hatch()
    with change_cwd(backend_path):
        result = hatch("version", version)
    if result.exit_code:
        raise RuntimeError("Error setting backend version")
    return get_backend_version(backend_path)


def update_frontend_version(frontend_package_path: Path, version: str) -> str:
    """Update version used by the frontend."""
    package_json = (frontend_package_path / "package.json").resolve()
    package_data = json.loads(package_json.read_text())
    package_data["version"] = version
    package_json.write_text(json.dumps(package_data, indent=2) + "\n")
    return get_frontend_version(frontend_package_path)


def is_dev_release(version: str) -> bool:
    """Return whether a version is a development version, such as ``1.0.1.dev0``.

    :param version: the PyPI version
    :returns: True when the version has a dev part, False also when it is
        not a valid version
    """
    try:
        return PyPIVersion(version).is_devrelease
    except InvalidVersion:
        return False


def release_of_dev(version: str) -> str:
    """Return the release a development version leads to: ``1.0.1.dev0`` -> ``1.0.1``.

    :param version: a development version, in the PyPI format
    :returns: the version without its dev part
    """
    return re.sub(r"\.dev\d+$", "", str(PyPIVersion(version)))


def development_version(version: str) -> str:
    """Return the development version that follows a release.

    A final release goes to the next micro version, ``1.4.11`` ->
    ``1.4.12.dev0``. A prerelease goes to the next one of its kind,
    ``2.0.0b1`` -> ``2.0.0b2.dev0``.

    :param version: the released version, in the PyPI format
    :returns: the development version, in the PyPI format
    """
    pre = PyPIVersion(version).pre
    bump = f"{pre[0]},dev" if pre else "micro,dev"
    return semver.next_version(bump, version)


def named_version_error(
    settings: t.RepositorySettings, exc: calver.InvalidCalverVersion
) -> RepoPloneException:
    """Return the error for a current version that is not calver, naming its file.

    :param settings: repository settings, which know the version file.
    :param exc: the calver error, whose message names the version found.
    :returns: an error such as ``version.txt: 0.0.0 is not a calver version``.
    """
    relative = settings.version_path.relative_to(settings.root_path).as_posix()
    return RepoPloneException(f"{relative}: {exc.message}")


def next_version(desired_version: str, original_version: str) -> str:
    """Return the next version for this project."""
    if desired_version == "calver":
        return calver.next_version(desired_version, original_version)
    else:
        return semver.next_version(desired_version, original_version)


#: App labels a spec 1 file has always printed, kept so upgrading
#: repoplone never changes the output for an existing project.
LEGACY_APP_NAMES: dict[str, str] = {
    t.FAMILY_PYTHON: "Backend",
    t.FAMILY_NODE: "Frontend",
}


def report_cur_versions(settings: t.RepositorySettings) -> dict:
    sections: list[dict] = []
    cur_versions = {
        "repository": {"title": "Repository", "version": settings.version},
        "sections": sections,
    }
    sections.append({
        "title": "Repository",
        "name": settings.name,
        "version": settings.version,
    })
    # One row per package, so a repository releasing several of them reports
    # every one rather than only the primary of each family. Spec 1 files keep
    # the Backend / Frontend labels they have always printed.
    for package in settings.packages:
        if not package.enabled:
            continue
        title = package.type
        if settings.spec_version == 1:
            title = LEGACY_APP_NAMES.get(package.family, package.type)
        sections.append({
            "title": title,
            "name": package.name,
            "version": package.version,
        })
    return cur_versions


def report_deps_versions(settings: t.RepositorySettings) -> dict:
    sections: list[dict] = []
    cur_versions = {
        "repository": {"title": "Repository", "version": settings.version},
        "sections": sections,
    }
    rows = []
    # One row per app. A Volto app built on a distribution also
    # reports the Volto core it uses; no other app has one.
    for app in settings.apps:
        title = app.name.title()
        rows.append((title, app.base_package, app.base_package_version))
        if app.type == "node-volto" and app.base_package != "@plone/volto":
            rows.append((title, "@plone/volto", app.volto_version))

    for title, package, version in rows:
        sections.append({
            "title": title,
            "name": package,
            "version": version,
        })
    return cur_versions


def report_next_versions(settings: t.RepositorySettings):
    cur_version = settings.version
    version_format = settings.version_format
    versions = []
    if version_format == "calver":
        bumps = calver.bumps()
    elif version_format == "semver":
        bumps = semver.bumps()
    else:
        raise ValueError(f"Unknown version format {version_format}")
    try:
        for bump in bumps:
            nv = next_version(bump, cur_version)
            # A post release has no semantic version form: show it as unavailable
            # rather than the base version, which convert_python_node_version drops.
            nv_semver = (
                "not available"
                if is_post_release(nv)
                else convert_python_node_version(nv)
            )
            versions.append({
                "bump": bump,
                "repository": nv,
                "backend": nv,
                "frontend": nv_semver,
            })
    except calver.InvalidCalverVersion as exc:
        raise named_version_error(settings, exc) from exc
    return versions


FILTERED_BUMPS = {
    "a": ["a", "b", "release"],
    "b": ["b", "rc", "release"],
    "rc": ["rc", "release"],
    "default": ["micro", "minor", "major", "minor,a", "major,a"],
}


def suggested_next_versions(current_version: str) -> list[dict[str, str]]:
    """Return the possible version bumps for a given version.

    For a development version, the first option is the release it leads to,
    keyed by that version: ``1.0.1.dev0`` offers ``1.0.1`` first.
    """
    select = "default"
    version = PyPIVersion(current_version)
    if version.is_prerelease:
        pre = version.pre
        if pre and len(pre) == 2:
            pre_type, _ = pre
            if pre_type in ("a", "b", "rc"):
                select = pre_type
    bumps = (
        FILTERED_BUMPS[select]
        if select in FILTERED_BUMPS
        else FILTERED_BUMPS["default"]
    )
    versions = []
    released = ""
    if version.is_devrelease:
        # A development version leads to its release: offer that first.
        released = release_of_dev(current_version)
        versions.append({released: released})
    for bump in bumps:
        nv = next_version(bump, current_version)
        if nv != released:
            versions.append({bump: nv})
    return versions
