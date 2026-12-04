from functools import cache
from packaging.version import InvalidVersion
from packaging.version import Version
from repoplone import _types as t
from repoplone import exceptions
from repoplone.utils._requests import get_remote_data
from urllib.parse import urlparse


def is_valid_version(
    version: Version,
    min_version: Version | None = None,
    max_version: Version | None = None,
    allow_prerelease: bool = False,
) -> bool:
    """Check if version is valid."""
    status = True
    if version.is_prerelease:
        status = allow_prerelease
    if status and min_version:
        status = version >= min_version
    if status and max_version:
        status = version < max_version
    return status


def version_latest(
    versions: list[str],
    min_version: str | None = None,
    max_version: str | None = None,
    allow_prerelease: bool = False,
) -> str | None:
    min_version_ = Version(min_version) if min_version else None
    max_version_ = Version(max_version) if max_version else None
    versions_ = []
    for version in versions:
        try:
            v_info = (Version(version.replace("v", "")), version)
        except InvalidVersion:
            continue
        versions_.append(v_info)

    versions_ = sorted(versions_, reverse=True)
    valid = [
        (version, raw_version)
        for version, raw_version in versions_
        if is_valid_version(version, min_version_, max_version_, allow_prerelease)
    ]
    return valid[0][1] if valid else None


#: npm registry read when a call names none.
NPM_REGISTRY = "https://registry.npmjs.org/"

#: PyPI JSON API read when a call names none.
PYPI_JSON_API = "https://pypi.org/pypi"

#: JSON API base of each PyPI-family host. Only these hosts are checked: any
#: other index has no JSON API repoplone can rely on, so it is not checked.
PYPI_JSON_APIS: dict[str, str] = {
    "upload.pypi.org": "https://pypi.org/pypi",
    "pypi.org": "https://pypi.org/pypi",
    "test.pypi.org": "https://test.pypi.org/pypi",
}


def pypi_json_api(index: str) -> str | None:
    """Return the JSON API base of a PyPI upload index, or ``None``.

    ``https://upload.pypi.org/legacy/`` and ``https://test.pypi.org/legacy/``
    are the upload endpoints of PyPI and TestPyPI; their JSON APIs live under
    ``pypi.org`` and ``test.pypi.org``. Another index answers ``None``: a
    private registry does not publish a JSON API that repoplone can rely on.

    :param index: Upload URL of the registry.
    :returns: The JSON API base, or ``None`` when the index is not PyPI-family.
    """
    host = urlparse(index).hostname or ""
    return PYPI_JSON_APIS.get(host)


def get_npm_package_versions(package: str, registry: str = NPM_REGISTRY) -> list[str]:
    """Get versions for a npm package.

    :param package: Package name.
    :param registry: Registry URL the package document is read from.
    :returns: The versions the package document tags.
    """
    url: str = f"{registry.rstrip('/')}/{package}"
    resp = get_remote_data(
        url, headers={"Accept": "application/vnd.npm.install-v1+json"}
    )
    data = resp.json()
    return list(data["dist-tags"].values())


def get_pypi_package_versions(package: str, api: str = PYPI_JSON_API) -> list[str]:
    """Get versions for a PyPi package.

    :param package: Distribution name.
    :param api: JSON API base to read the package from.
    :returns: The versions the index lists.
    """
    url: str = f"{api.rstrip('/')}/{package}/json"
    resp = get_remote_data(url)
    data = resp.json()
    return list(data.get("releases").keys())


@cache
def pypi_package_versions(
    package_name: str = "Products.CMFPlone", api: str = PYPI_JSON_API
) -> list[str]:
    try:
        versions = sorted(get_pypi_package_versions(package_name, api))
    except exceptions.RepoPloneExternalException as exc:
        raise exceptions.RepoPloneExternalException(
            f"Failed to fetch versions for package {package_name}: {exc}"
        ) from exc
    return versions


@cache
def npm_package_versions(
    package_name: str = "@plone/volto", registry: str = NPM_REGISTRY
) -> list[str]:
    try:
        versions = sorted(get_npm_package_versions(package_name, registry))
    except exceptions.RepoPloneExternalException as exc:
        raise exceptions.RepoPloneExternalException(
            f"Failed to fetch versions for package {package_name}: {exc}"
        ) from exc
    return versions


@cache
def plone_versions() -> list[str]:
    return pypi_package_versions("Products.CMFPlone")


def python_latest_package_version(package_name: str) -> str | None:
    """Latest version for base package."""
    versions = pypi_package_versions(package_name)
    return version_latest(versions, allow_prerelease=True)


def node_latest_package_version(package_name: str) -> str | None:
    """Latest version for base package."""
    versions = npm_package_versions(package_name)
    return version_latest(versions, allow_prerelease=True)


def check_backend_base_package(
    settings: t.RepositorySettings, component: t.Component | None = None
) -> tuple[str, str, str]:
    """Check latest version of a python component's base package.

    :param settings: Repository settings.
    :param component: The component to check; ``settings.backend`` when unset.
    :returns: The base package, its current version and its latest version.
    :raises RuntimeError: If the component is not managed by uv.
    """
    source: t.Component | t.BackendPackage = component or settings.backend
    package_name: str = source.base_package
    if not source.managed_by_uv:
        raise RuntimeError(
            "Backend version check is only available for installations managed by uv."
        )
    current = source.base_package_version

    latest_version = python_latest_package_version(package_name) or "unknown"
    return package_name, current, latest_version


def check_frontend_base_package(
    settings: t.RepositorySettings, component: t.Component | None = None
) -> tuple[str, str, str]:
    """Check latest version of a node component's base package.

    :param settings: Repository settings.
    :param component: The component to check; ``settings.frontend`` when unset.
    :returns: The base package, its current version and its latest version.
    """
    source: t.Component | t.FrontendPackage = component or settings.frontend
    package_name: str = source.base_package
    current = source.base_package_version
    latest_version = node_latest_package_version(package_name) or "unknown"
    return package_name, current, latest_version
