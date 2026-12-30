"""Malformed answers fail one package only; a foreign host is no match."""

from repoplone.publishing import _types as pt
from repoplone.publishing import status
from repoplone.publishing._actions import ActionsProvider
from repoplone.publishing.npm import registry as npm
from types import SimpleNamespace

import pytest


NPM_NAME = "@plone/form-block"
NPM_URL = "https://registry.npmjs.org/@plone%2Fform-block"
NPM_ATTESTATIONS = (
    "https://registry.npmjs.org/-/npm/v1/attestations/@plone%2Fform-block@1.0.0"
)
TARGET = pt.Target(repository="plone/form-block", workflow="release.yml")
PYPI_NAME = "plone.formblock"
PYPI_PROJECT = "https://pypi.org/pypi/plone.formblock/json"
PYPI_FILE = "plone_formblock-1.0.0-py3-none-any.whl"
PYPI_INTEGRITY = (
    f"https://pypi.org/integrity/plone.formblock/1.0.0/{PYPI_FILE}/provenance"
)


def _npm_packument() -> dict:
    return {
        "name": NPM_NAME,
        "dist-tags": {"latest": "1.0.0"},
        "versions": {
            "1.0.0": {
                "version": "1.0.0",
                "_npmUser": {
                    "name": "GitHub Actions",
                    "trustedPublisher": {"id": "github"},
                },
                "dist": {"attestations": {"url": NPM_ATTESTATIONS}},
            }
        },
        "time": {"created": "2026-01-01T00:00:00Z", "1.0.0": "2026-12-01T00:00:00Z"},
    }


def _pypi_project() -> dict:
    return {
        "info": {"name": PYPI_NAME, "version": "1.0.0"},
        "releases": {
            "1.0.0": [
                {"filename": PYPI_FILE, "upload_time_iso_8601": "2026-12-01T00:00:00Z"}
            ]
        },
    }


def _pypi_publisher() -> dict:
    return {
        "attestation_bundles": [
            {
                "publisher": {
                    "kind": "GitHub",
                    "repository": "plone/form-block",
                    "workflow": "release.yml",
                    "environment": "release",
                }
            }
        ]
    }


def _settings(packages, root) -> SimpleNamespace:
    return SimpleNamespace(packages=packages, root_path=root, remote_origin="")


def _healthy_npm(network, attestations, statement) -> None:
    network.get(NPM_URL).respond(json=_npm_packument())
    network.get(NPM_ATTESTATIONS).respond(json=attestations(statement()))


def _healthy_pypi(network) -> None:
    network.get(PYPI_PROJECT).respond(json=_pypi_project())
    network.get(PYPI_INTEGRITY).respond(json=_pypi_publisher())


@pytest.mark.parametrize(
    "predicate",
    [
        ["not", "an", "object"],  # a list where the predicate object should be
        "text",
    ],
)
def test_a_malformed_statement_is_an_error_for_that_package_only(
    make_package, network, attestations, statement, tmp_path, predicate
):
    broken = statement()
    broken["predicate"] = predicate
    network.get(NPM_URL).respond(json=_npm_packument())
    network.get(NPM_ATTESTATIONS).respond(json=attestations(broken))
    _healthy_pypi(network)
    packages = [
        make_package(NPM_NAME, "node-volto"),
        make_package(
            PYPI_NAME, "python-plone", index="https://upload.pypi.org/legacy/"
        ),
    ]
    result = status.check(
        _settings(packages, tmp_path), [], "plone/form-block", None, None
    )
    states = {r.package.name: r.state for r in result.reports}
    assert states == {NPM_NAME: pt.State.ERROR, PYPI_NAME: pt.State.OK}
    assert result.failed


def test_a_malformed_build_definition_is_an_error(
    client_npm, make_package, network, attestations, tmp_path
):
    broken = {"predicate": {"buildDefinition": ["not", "an", "object"]}}
    network.get(NPM_URL).respond(json=_npm_packument())
    network.get(NPM_ATTESTATIONS).respond(json=attestations(broken))
    state, _ = npm.check(
        client_npm, make_package(NPM_NAME, "node-volto"), TARGET, ActionsProvider()
    )
    assert state == pt.State.ERROR


@pytest.fixture
def client_npm():
    with npm.make_client() as client:
        yield client


def test_non_list_npm_attestations_is_an_error(client_npm, make_package, network):
    network.get(NPM_URL).respond(json=_npm_packument())
    network.get(NPM_ATTESTATIONS).respond(json={"attestations": 7})
    state, _ = npm.check(
        client_npm, make_package(NPM_NAME, "node-volto"), TARGET, ActionsProvider()
    )
    assert state == pt.State.ERROR


def test_non_list_pypi_attestation_bundles_is_an_error_for_that_package_only(
    make_package, network, attestations, statement, tmp_path
):
    _healthy_npm(network, attestations, statement)
    network.get(PYPI_PROJECT).respond(json=_pypi_project())
    network.get(PYPI_INTEGRITY).respond(json={"attestation_bundles": 7})
    packages = [
        make_package(NPM_NAME, "node-volto"),
        make_package(
            PYPI_NAME, "python-plone", index="https://upload.pypi.org/legacy/"
        ),
    ]
    result = status.check(
        _settings(packages, tmp_path), [], "plone/form-block", None, None
    )
    states = {r.package.name: r.state for r in result.reports}
    assert states == {NPM_NAME: pt.State.OK, PYPI_NAME: pt.State.ERROR}


def test_a_repository_on_another_host_is_not_a_match(
    client_npm, make_package, network, attestations, statement
):
    network.get(NPM_URL).respond(json=_npm_packument())
    evil = statement(repository="https://evil.example/plone/form-block")
    network.get(NPM_ATTESTATIONS).respond(json=attestations(evil))
    state, _ = npm.check(
        client_npm, make_package(NPM_NAME, "node-volto"), TARGET, ActionsProvider()
    )
    assert state == pt.State.UNCONFIRMED


def test_the_same_repository_on_github_is_still_a_match(
    client_npm, make_package, network, attestations, statement
):
    network.get(NPM_URL).respond(json=_npm_packument())
    network.get(NPM_ATTESTATIONS).respond(json=attestations(statement()))
    state, _ = npm.check(
        client_npm, make_package(NPM_NAME, "node-volto"), TARGET, ActionsProvider()
    )
    assert state == pt.State.OK
