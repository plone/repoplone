"""Fixtures of the publishing status: packages, provenance and a mocked network."""

from base64 import b64encode
from pathlib import Path
from repoplone import _types as t

import json
import pytest
import respx


WORKFLOW_PATH = ".github/workflows/release.yml"


@pytest.fixture
def make_package():
    """Build a repoplone package of a family, trusted unless told otherwise."""

    def func(
        name: str,
        package_type: str = "node-volto",
        mode: str = t.PUBLISH_TRUSTED,
        index: str = "",
        enabled: bool = True,
    ) -> t.Package:
        return t.Package(
            enabled=enabled,
            name=name,
            path=Path("."),
            changelog=Path("CHANGELOG.md"),
            towncrier=Path("towncrier.toml"),
            base_package="",
            code_path=Path("."),
            type=package_type,
            publishing_mode=mode,
            publishing_index=index,
        )

    return func


@pytest.fixture
def statement():
    """Encode a provenance statement the way the npm attestation carries it."""

    def func(
        repository: str = "https://github.com/plone/form-block",
        path: str = WORKFLOW_PATH,
    ) -> dict:
        return {
            "_type": "https://in-toto.io/Statement/v1",
            "predicateType": "https://slsa.dev/provenance/v1",
            "predicate": {
                "buildDefinition": {
                    "externalParameters": {
                        "workflow": {
                            "ref": "refs/tags/1.0.0",
                            "repository": repository,
                            "path": path,
                        }
                    }
                }
            },
        }

    return func


@pytest.fixture
def attestations():
    """Wrap a statement in the attestations document of the npm registry."""

    def func(statement: dict, predicate: str = "https://slsa.dev/provenance/v1"):
        payload = b64encode(json.dumps(statement).encode()).decode()
        return {
            "attestations": [
                {
                    "predicateType": predicate,
                    "bundle": {"dsseEnvelope": {"payload": payload}},
                }
            ]
        }

    return func


@pytest.fixture
def network():
    """Mock every request: an unmocked request fails the test.

    Tests that expect no request to a host do not mock that host, so a request
    to it would raise and fail the test.
    """
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router
