"""Check the trusted publisher of an npm package, from public registry data.

Endpoints, all public and unauthenticated:

- ``GET /{name}``: the packument, with the ``time`` of each version.
- the ``dist.attestations.url`` of a version, when it is on the same host:
  the provenance of its release, as a JSON list of attestations.
"""

from base64 import b64decode
from datetime import datetime
from repoplone import __version__
from repoplone._types import Package
from repoplone.publishing._provider import Provider
from repoplone.publishing._types import State
from repoplone.publishing._types import Target
from typing import Any
from urllib.parse import quote
from urllib.parse import urlsplit

import httpx
import json


REGISTRY = "https://registry.npmjs.org"
REGISTRY_HOST = "registry.npmjs.org"
PROVENANCE_PREDICATE = "https://slsa.dev/provenance/v1"
# Keys of the ``time`` object that are not versions.
TIME_KEYS = ("created", "modified", "unpublished")
# npm's own temporary version, listed while it holds back a first release.
STAGE_VERSION = "0.0.0-stage"


def make_client() -> httpx.Client:
    """Create the HTTP client of the npm registry.

    :returns: A client that follows redirects and waits 30 seconds at most.
    """
    return httpx.Client(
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
        raise ValueError("The registry answered with an unexpected document.")
    return value


def packument(client: httpx.Client, name: str) -> dict[str, Any] | None:
    """Return the packument of a package.

    :param client: npm client.
    :param name: Package name, scoped or not.
    :returns: The packument, or ``None`` when the package does not exist.
    :raises httpx.HTTPError: When the registry cannot be read.
    :raises ValueError: When the answer is not a JSON object.
    """
    response = client.get(f"{REGISTRY}/{quote(name, safe='@')}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return _object(response.json())


def newest_version(data: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Return the most recently published version that is still on the registry.

    The ``latest`` tag can stay on a placeholder, so the time of each version
    decides. Unpublished versions are skipped.

    :param data: The packument.
    :returns: The version and its document, or ``None`` when none is published.
    :raises ValueError: When a time is not an ISO date.
    """
    times = _object(data.get("time") or {})
    versions = _object(data.get("versions") or {})
    newest: tuple[datetime, str] | None = None
    for version, stamp in times.items():
        if version in TIME_KEYS or version not in versions:
            continue
        if version == STAGE_VERSION:
            # Held back by npm, not a release: the package is not on npm yet.
            continue
        when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if newest is None or when > newest[0]:
            newest = (when, version)
    if newest is None:
        return None
    return newest[1], _object(versions[newest[1]])


def provenance(client: httpx.Client, url: str) -> dict[str, Any] | None:
    """Return the provenance statement of a release.

    :param client: npm client.
    :param url: The attestations URL of the version.
    :returns: The decoded in-toto statement of the SLSA predicate, or ``None``
        when the registry has no attestation for the version.
    :raises httpx.HTTPError: When the attestations cannot be read.
    :raises ValueError: When the attestations or the statement are not valid.
    """
    response = client.get(url)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    attestations = _object(response.json()).get("attestations") or []
    if not isinstance(attestations, list):
        raise ValueError("The attestations of the registry are not a list.")
    for attestation in attestations:
        entry = _object(attestation)
        if entry.get("predicateType") != PROVENANCE_PREDICATE:
            continue
        bundle = _object(entry.get("bundle") or {})
        envelope = _object(bundle.get("dsseEnvelope") or {})
        payload = b64decode(str(envelope.get("payload", "")), validate=True)
        return _object(json.loads(payload))
    return None


def escape(name: str) -> str:
    """Escape a package name for a registry path, like ``npa().escapedName``.

    :param name: Package name, scoped or not.
    :returns: The name with the scope slash encoded.
    """
    return quote(name, safe="@")


def error_message(response: httpx.Response) -> str:
    """Return the error the registry gave, for a failed response.

    The text is the registry's own message; it never includes a request path.

    :param response: The failed response.
    :returns: The status code and the registry's message.
    """
    try:
        body = response.json()
    except ValueError:
        detail = response.text.strip()[:300]
    else:
        if isinstance(body, dict):
            detail = str(body.get("error") or body.get("message") or "")
        else:
            detail = str(body)
    return f"status {response.status_code} {detail}".strip()


def check(
    client: httpx.Client,
    package: Package,
    target: Target,
    provider: Provider,
) -> tuple[State, str]:
    """Find out whether the newest npm release came from the target workflow.

    An attestation URL on another host is not requested: the answer is
    ``unconfirmed``.

    :param client: npm client.
    :param package: The package, published on npm.
    :param target: The workflow that should publish.
    :param provider: The publishing provider.
    :returns: The state and a detail for people.
    """
    try:
        data = packument(client, package.name)
        if data is None:
            return State.MISSING, "not on npm yet"
        found = newest_version(data)
        if found is None:
            return State.MISSING, "no version is published on npm yet"
        version, document = found
        attestations = _object(document.get("dist") or {}).get("attestations")
        url = str(_object(attestations or {}).get("url") or "")
        if not url:
            return State.UNCONFIRMED, f"latest published {version} has no provenance"
        if urlsplit(url).hostname != REGISTRY_HOST:
            return (
                State.UNCONFIRMED,
                f"the provenance of {version} is not on the registry: not checked",
            )
        statement = provenance(client, url)
        if statement is None:
            return State.UNCONFIRMED, f"latest published {version} has no provenance"
        if provider.npm_matches(document, statement, target):
            return State.OK, f"{version} was published by this workflow"
        source = provider.npm_source(statement)
        from_text = f" from {source}" if source else ""
        return (
            State.UNCONFIRMED,
            f"latest published {version} came{from_text}, not from "
            f"{target.repository} {target.workflow} with a trusted publisher",
        )
    except (httpx.HTTPError, ValueError) as exc:
        return State.ERROR, str(exc)
