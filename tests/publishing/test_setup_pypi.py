"""The PyPI part of ``publishing setup``: values and pages, no writes."""

from repoplone.publishing import setup

import pytest


PROJECT = "https://pypi.org/pypi/acme.theme/json"
FILE = "acme_theme-1.0.0-py3-none-any.whl"
PROVENANCE = f"https://pypi.org/integrity/acme.theme/1.0.0/{FILE}/provenance"
PROJECT_PAGE = (
    "https://pypi.org/manage/project/acme.theme/settings/publishing/"
    "?provider=github&owner=plone&repository=form-block"
    "&workflow_filename=release.yml&environment=release"
)


def _options(**kwargs) -> setup.Options:
    values = {"repository": "plone/form-block", "yes": True}
    values.update(kwargs)
    return setup.Options(**values)


def _project() -> dict:
    return {
        "info": {"name": "acme.theme", "version": "1.0.0"},
        "releases": {
            "1.0.0": [
                {"filename": FILE, "upload_time_iso_8601": "2026-12-01T00:00:00Z"}
            ]
        },
    }


@pytest.fixture
def pypi_settings(settings, make_package):
    return settings([make_package("acme.theme", "python-plone")])


def test_a_missing_project_gets_the_values_and_the_pending_page(
    pypi_settings, network, ui
):
    network.get(PROJECT).respond(status_code=404)
    result = setup.run(pypi_settings, _options(), ui.interaction())
    text = ui.text()
    assert "PyPI Project Name: acme.theme" in text
    assert "Owner: plone" in text
    assert "Repository name: form-block" in text
    assert "Workflow name: release.yml" in text
    assert "Environment name: release" in text
    assert "https://pypi.org/manage/account/publishing/" in text
    item = result.items[0]
    assert item.outcome == "values printed"
    assert item.detail == "add a pending publisher with the values above"
    assert not result.failed


def test_the_pending_page_of_an_organization(pypi_settings, network, ui):
    network.get(PROJECT).respond(status_code=404)
    setup.run(pypi_settings, _options(organization="acme-org"), ui.interaction())
    assert "https://pypi.org/manage/organization/acme-org/publishing/" in ui.text()


def test_an_empty_environment_is_shown_as_left_empty(
    settings, make_package, network, ui
):
    network.get(PROJECT).respond(status_code=404)
    pypi_settings = settings([
        make_package("acme.theme", "python-plone", mode="trusted")
    ])
    setup.run(pypi_settings, _options(environment=""), ui.interaction())
    assert "Environment name: (leave empty)" in ui.text()


def test_a_project_without_provenance_gets_the_project_page(pypi_settings, network, ui):
    network.get(PROJECT).respond(json=_project())
    network.get(PROVENANCE).respond(status_code=404)
    result = setup.run(pypi_settings, _options(), ui.interaction())
    assert PROJECT_PAGE in ui.text()
    assert "(publisher)" in ui.text()
    assert result.items[0].detail == "form pre-filled; check the values and press Add"


def test_a_project_already_published_from_the_workflow_is_left_alone(
    pypi_settings, network, ui
):
    network.get(PROJECT).respond(json=_project())
    network.get(PROVENANCE).respond(
        json={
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
    )
    result = setup.run(pypi_settings, _options(), ui.interaction())
    assert result.items[0].state == "ok"
    assert result.items[0].action == setup.Action.NOTHING
    assert "PyPI has no API" not in ui.text()
    assert "PyPI Project Name" not in ui.text()
    assert not result.failed


def test_open_opens_the_https_pages(pypi_settings, network, ui):
    network.get(PROJECT).respond(status_code=404)
    setup.run(pypi_settings, _options(open_pages=True), ui.interaction())
    assert ui.opened == ["https://pypi.org/manage/account/publishing/"]


def test_without_open_no_page_is_opened(pypi_settings, network, ui):
    network.get(PROJECT).respond(status_code=404)
    setup.run(pypi_settings, _options(), ui.interaction())
    assert ui.opened == []


def test_the_upload_address_gets_the_web_pages(settings, make_package, network, ui):
    network.get(PROJECT).respond(status_code=404)
    pypi_settings = settings([
        make_package(
            "acme.theme", "python-plone", index="https://upload.pypi.org/legacy/"
        )
    ])
    setup.run(pypi_settings, _options(), ui.interaction())
    assert "https://pypi.org/manage/account/publishing/" in ui.text()


def test_a_read_error_fails_the_project_and_writes_nothing(pypi_settings, network, ui):
    network.get(PROJECT).respond(status_code=500)
    result = setup.run(pypi_settings, _options(), ui.interaction())
    assert result.items[0].state == "error"
    assert result.items[0].failed
    assert result.failed
    assert "PyPI Project Name" not in ui.text()
