"""The npm check: states, the newest version and the attestation host."""

from repoplone.publishing import _types as pt
from repoplone.publishing._actions import ActionsProvider
from repoplone.publishing.npm import registry as npm

import httpx
import pytest


NAME = "@plone/form-block"
URL = "https://registry.npmjs.org/@plone%2Fform-block"
ATTESTATIONS = (
    "https://registry.npmjs.org/-/npm/v1/attestations/@plone%2Fform-block@1.0.0"
)
TARGET = pt.Target(repository="plone/form-block", workflow="release.yml")


def _packument(versions: dict, time: dict, latest: str = "") -> dict:
    return {
        "name": NAME,
        "dist-tags": {"latest": latest or next(iter(versions))},
        "versions": versions,
        "time": {"created": "2026-01-01T00:00:00.000Z", **time},
    }


def _version(attestations: str | None = None, trusted: bool = True) -> dict:
    document = {"version": "1.0.0", "_npmUser": {"name": "GitHub Actions"}}
    if trusted:
        document["_npmUser"]["trustedPublisher"] = {"id": "github"}
    if attestations:
        document["dist"] = {"attestations": {"url": attestations}}
    return document


def _check(client, make_package, network=None, name=NAME):
    package = make_package(name)
    return npm.check(client, package, TARGET, ActionsProvider())


@pytest.fixture
def client():
    with npm.make_client() as client:
        yield client


def test_ok_when_the_newest_release_is_from_the_workflow(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)},
            {"1.0.0": "2026-12-01T10:00:00.000Z"},
        )
    )
    network.get(ATTESTATIONS).respond(json=attestations(statement()))
    state, detail = _check(client, make_package)
    assert state == pt.State.OK
    assert "1.0.0" in detail


def test_newest_version_is_chosen_by_time_not_by_the_latest_tag(
    client, make_package, network, statement, attestations
):
    # The latest tag points at an old placeholder; the newer release came
    # from another workflow, so the answer must be unconfirmed.
    versions = {
        "0.0.1": _version(),
        "1.0.0-beta.1": _version(ATTESTATIONS),
    }
    network.get(URL).respond(
        json=_packument(
            versions,
            {
                "0.0.1": "2026-01-01T00:00:00.000Z",
                "1.0.0-beta.1": "2026-12-01T00:00:00Z",
            },
            latest="0.0.1",
        )
    )
    network.get(ATTESTATIONS).respond(
        json=attestations(statement(path=".github/workflows/other.yml"))
    )
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "1.0.0-beta.1" in detail


def test_unpublished_versions_are_skipped(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)},
            {
                "1.0.0": "2026-12-01T00:00:00Z",
                "1.1.0": "2026-12-30T00:00:00Z",
                "unpublished": "2026-12-31T00:00:00Z",
            },
        )
    )
    network.get(ATTESTATIONS).respond(json=attestations(statement()))
    state, _ = _check(client, make_package)
    assert state == pt.State.OK


def test_provenance_without_a_trusted_publisher_is_unconfirmed(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS, trusted=False)},
            {"1.0.0": "2026-12-01T00:00:00Z"},
        )
    )
    network.get(ATTESTATIONS).respond(json=attestations(statement()))
    state, _ = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED


def test_provenance_from_another_repository_is_unconfirmed(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)},
            {"1.0.0": "2026-12-01T00:00:00Z"},
        )
    )
    other = statement(repository="https://github.com/someone/else")
    network.get(ATTESTATIONS).respond(json=attestations(other))
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "someone/else" in detail


def test_the_repository_is_compared_ignoring_case(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)},
            {"1.0.0": "2026-12-01T00:00:00Z"},
        )
    )
    network.get(ATTESTATIONS).respond(
        json=attestations(statement(repository="https://github.com/Plone/Form-Block"))
    )
    state, _ = _check(client, make_package)
    assert state == pt.State.OK


def test_no_attestation_url_is_unconfirmed_without_a_request(
    client, make_package, network
):
    network.get(URL).respond(
        json=_packument({"1.0.0": _version()}, {"1.0.0": "2026-12-01T00:00:00Z"})
    )
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "no provenance" in detail


def test_attestation_on_another_host_is_not_requested(client, make_package, network):
    # Only the registry host is mocked: a request elsewhere fails the test.
    other = "https://attestations.example.org/1.0.0"
    network.get(URL).respond(
        json=_packument({"1.0.0": _version(other)}, {"1.0.0": "2026-12-01T00:00:00Z"})
    )
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "not checked" in detail
    assert not any(
        call.request.url.host == "attestations.example.org" for call in network.calls
    )


def test_an_attestation_that_is_not_there_is_unconfirmed(client, make_package, network):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)}, {"1.0.0": "2026-12-01T00:00:00Z"}
        )
    )
    network.get(ATTESTATIONS).respond(status_code=404)
    state, _ = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED


def test_a_package_that_is_not_on_npm_is_missing(client, make_package, network):
    network.get(URL).respond(status_code=404)
    state, detail = _check(client, make_package)
    assert state == pt.State.MISSING
    assert "not on npm" in detail


def test_a_package_with_no_published_version_is_missing(client, make_package, network):
    network.get(URL).respond(
        json={"name": NAME, "dist-tags": {}, "versions": {}, "time": {}}
    )
    state, _ = _check(client, make_package)
    assert state == pt.State.MISSING


def test_a_failing_registry_is_an_error(client, make_package, network):
    network.get(URL).respond(status_code=500)
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_failing_attestation_is_an_error_not_no_provenance(
    client, make_package, network
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)}, {"1.0.0": "2026-12-01T00:00:00Z"}
        )
    )
    network.get(ATTESTATIONS).respond(status_code=503)
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


@pytest.mark.parametrize(
    "body",
    [
        b"<html>not json</html>",
        b'["a list, not an object"]',
    ],
)
def test_an_answer_that_is_not_the_expected_json_is_an_error(
    client, make_package, network, body
):
    network.get(URL).respond(content=body)
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_provenance_payload_that_is_not_base64_is_an_error(
    client, make_package, network
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)}, {"1.0.0": "2026-12-01T00:00:00Z"}
        )
    )
    network.get(ATTESTATIONS).respond(
        json={
            "attestations": [
                {
                    "predicateType": "https://slsa.dev/provenance/v1",
                    "bundle": {"dsseEnvelope": {"payload": "!!not base64!!"}},
                }
            ]
        }
    )
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_transport_failure_is_an_error(client, make_package, network):
    network.get(URL).mock(side_effect=httpx.ConnectError("no route"))
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_the_detail_does_not_claim_the_environment(
    client, make_package, network, statement, attestations
):
    network.get(URL).respond(
        json=_packument(
            {"1.0.0": _version(ATTESTATIONS)}, {"1.0.0": "2026-12-01T00:00:00Z"}
        )
    )
    network.get(ATTESTATIONS).respond(json=attestations(statement()))
    _, detail = _check(client, make_package)
    assert "environment" not in detail
