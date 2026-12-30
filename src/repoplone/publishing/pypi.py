"""Check the trusted publisher of a PyPI project, from public registry data.

Endpoints, all public and unauthenticated, on ``https://pypi.org``:

- ``GET /pypi/{name}/json``: the project, with its releases and their files.
- ``GET /integrity/{name}/{version}/{filename}/provenance``: the publishers
  that signed a release file. A file without provenance answers 404.
"""

from repoplone import __version__
from repoplone._types import Package
from repoplone.publishing._provider import Provider
from repoplone.publishing._types import State
from repoplone.publishing._types import Target
from typing import Any
from urllib.parse import quote

import httpx


API = "https://pypi.org/"
INTEGRITY_ACCEPT = "application/vnd.pypi.integrity.v1+json"


def make_client() -> httpx.Client:
    """Create the HTTP client of PyPI.

    :returns: A client that follows redirects and waits 30 seconds at most.
    """
    return httpx.Client(
        base_url=API,
        headers={
            "accept": "application/json",
            "user-agent": f"repoplone/{__version__}",
        },
        follow_redirects=True,
        timeout=httpx.Timeout(30.0, connect=15.0),
    )


def _object(value: Any) -> dict[str, Any]:
    """Return the value when it is a JSON object.

    :param value: A value of a JSON answer.
    :returns: The value.
    :raises ValueError: When it is not an object.
    """
    if not isinstance(value, dict):
        raise ValueError("PyPI answered with an unexpected document.")
    return value


def project(client: httpx.Client, name: str) -> dict[str, Any] | None:
    """Return the JSON API data of a project.

    :param client: PyPI client.
    :param name: Project name.
    :returns: The data, or ``None`` when the project does not exist.
    :raises httpx.HTTPError: When PyPI cannot be read.
    :raises ValueError: When the answer is not a JSON object.
    """
    response = client.get(f"pypi/{quote(name, safe='')}/json")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return _object(response.json())


def newest_release(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Return the release uploaded most recently, with its files.

    ``info.version`` can be an older final release than the newest prerelease,
    so the upload time of the files decides. A project with no uploaded file
    falls back to ``info.version`` and its (empty) file list.

    :param data: The JSON API data of the project.
    :returns: The version and its files.
    :raises ValueError: When the data has an unexpected shape.
    """
    releases = _object(data.get("releases") or {})
    newest: tuple[str, str, list[dict[str, Any]]] | None = None
    for version, files in releases.items():
        if not isinstance(files, list) or not files:
            continue
        entries = [_object(entry) for entry in files]
        uploaded = max(
            str(entry.get("upload_time_iso_8601") or "") for entry in entries
        )
        if newest is None or uploaded > newest[0]:
            newest = (uploaded, version, entries)
    if newest is not None:
        return newest[1], newest[2]
    info = _object(data.get("info") or {})
    return str(info.get("version") or ""), []


def check(
    client: httpx.Client,
    package: Package,
    target: Target,
    provider: Provider,
) -> tuple[State, str]:
    """Find out whether the newest PyPI release came from the target workflow.

    Repository, workflow and environment are compared. A release file with no
    provenance (404) is skipped; any other failure is an error.

    :param client: PyPI client.
    :param package: The project, published on PyPI.
    :param target: The workflow that should publish.
    :param provider: The publishing provider.
    :returns: The state and a detail for people.
    """
    try:
        data = project(client, package.name)
        if data is None:
            return State.MISSING, "not on PyPI yet"
        version, files = newest_release(data)
        if not files:
            return State.UNCONFIRMED, f"{version or 'no release'} has no files"
        sources: list[str] = []
        for file in files:
            name = quote(package.name, safe="")
            path = (
                f"integrity/{name}/{quote(version, safe='')}/"
                f"{quote(str(file.get('filename', '')), safe='')}/provenance"
            )
            response = client.get(path, headers={"accept": INTEGRITY_ACCEPT})
            if response.status_code == 404:
                continue
            response.raise_for_status()
            bundles = _object(response.json()).get("attestation_bundles") or []
            if not isinstance(bundles, list):
                raise ValueError("The attestation bundles of PyPI are not a list.")
            for bundle in bundles:
                publisher = _object(_object(bundle).get("publisher") or {})
                if provider.pypi_matches(publisher, target):
                    return State.OK, f"{version} was published by this workflow"
                sources.append(provider.pypi_source(publisher))
        if not sources:
            return State.UNCONFIRMED, f"{version} has no provenance"
        found = ", ".join(sorted(set(sources)))
        return (
            State.UNCONFIRMED,
            f"{version} was published by {found}, not by this workflow",
        )
    except (httpx.HTTPError, ValueError) as exc:
        return State.ERROR, str(exc)
