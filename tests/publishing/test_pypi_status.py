"""The PyPI check: states, environment, the newest release and integrity errors."""

from repoplone.publishing import _types as pt
from repoplone.publishing import pypi
from repoplone.publishing._actions import ActionsProvider

import httpx
import pytest


NAME = "plone.formblock"
PROJECT = "https://pypi.org/pypi/plone.formblock/json"
TARGET = pt.Target(
    repository="plone/form-block", workflow="release.yml", environment="release"
)


def _file(version: str, uploaded: str) -> dict:
    return {
        "filename": f"plone_formblock-{version}-py3-none-any.whl",
        "upload_time_iso_8601": uploaded,
    }


def _project(releases: dict, info_version: str) -> dict:
    return {
        "info": {"name": NAME, "version": info_version},
        "releases": releases,
    }


def _integrity(url_version: str, filename: str) -> str:
    return (
        f"https://pypi.org/integrity/plone.formblock/{url_version}/"
        f"{filename}/provenance"
    )


def _publisher(**fields) -> dict:
    publisher = {
        "kind": "GitHub",
        "repository": "plone/form-block",
        "workflow": "release.yml",
        "environment": "release",
    }
    publisher.update(fields)
    return {"attestation_bundles": [{"publisher": publisher}]}


@pytest.fixture
def client():
    with pypi.make_client() as client:
        yield client


def _check(client, make_package, target=TARGET):
    package = make_package(
        NAME, "python-plone", index="https://upload.pypi.org/legacy/"
    )
    return pypi.check(client, package, target, ActionsProvider())


def _one_release(version="1.0.0b1", filename=None):
    filename = filename or f"plone_formblock-{version}-py3-none-any.whl"
    releases = {version: [_file(version, "2026-12-01T00:00:00Z")]}
    return _project(releases, version), _integrity(version, filename)


def test_ok_when_the_release_is_from_the_repository_workflow_and_environment(
    client, make_package, network
):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher())
    state, detail = _check(client, make_package)
    assert state == pt.State.OK
    assert "1.0.0b1" in detail


def test_the_environment_is_compared(client, make_package, network):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher(environment="staging"))
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "staging" in detail


def test_a_publisher_without_environment_does_not_match_a_target_with_one(
    client, make_package, network
):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher(environment=None))
    state, _ = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED


def test_no_environment_target_matches_a_publisher_without_one(
    client, make_package, network
):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher(environment=None))
    target = pt.Target(repository="plone/form-block", workflow="release.yml")
    state, _ = _check(client, make_package, target)
    assert state == pt.State.OK


def test_the_repository_is_compared_ignoring_case(client, make_package, network):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher(repository="Plone/Form-Block"))
    state, _ = _check(client, make_package)
    assert state == pt.State.OK


def test_a_release_from_another_workflow_is_unconfirmed(client, make_package, network):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(json=_publisher(workflow="other.yml"))
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "other.yml" in detail


def test_a_release_without_provenance_is_unconfirmed(client, make_package, network):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(status_code=404)
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "no provenance" in detail


def test_the_newest_upload_is_checked_not_only_info_version(
    client, make_package, network
):
    # info.version is the final release; the newest upload is a prerelease
    # from another workflow, so the answer is unconfirmed.
    releases = {
        "1.0.0": [_file("1.0.0", "2026-06-01T00:00:00Z")],
        "1.1.0b1": [
            {
                "filename": "plone_formblock-1.1.0b1-py3-none-any.whl",
                "upload_time_iso_8601": "2026-12-01T00:00:00Z",
            }
        ],
    }
    network.get(PROJECT).respond(json=_project(releases, "1.0.0"))
    network.get(
        _integrity("1.1.0b1", "plone_formblock-1.1.0b1-py3-none-any.whl")
    ).respond(json=_publisher(workflow="other.yml"))
    state, detail = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
    assert "1.1.0b1" in detail


def test_a_project_that_is_not_on_pypi_is_missing(client, make_package, network):
    network.get(PROJECT).respond(status_code=404)
    state, detail = _check(client, make_package)
    assert state == pt.State.MISSING
    assert "not on PyPI" in detail


def test_a_failing_project_read_is_an_error(client, make_package, network):
    network.get(PROJECT).respond(status_code=500)
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_failing_integrity_read_is_an_error_not_no_provenance(
    client, make_package, network
):
    data, url = _one_release()
    network.get(PROJECT).respond(json=data)
    network.get(url).respond(status_code=502)
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_project_answer_that_is_not_json_is_an_error(client, make_package, network):
    network.get(PROJECT).respond(content=b"<html>down</html>")
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_transport_failure_is_an_error(client, make_package, network):
    network.get(PROJECT).mock(side_effect=httpx.ConnectError("no route"))
    state, _ = _check(client, make_package)
    assert state == pt.State.ERROR


def test_a_project_without_files_is_unconfirmed(client, make_package, network):
    network.get(PROJECT).respond(json=_project({}, ""))
    state, _ = _check(client, make_package)
    assert state == pt.State.UNCONFIRMED
