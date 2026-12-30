"""Selection of packages, the index rule and the provider's input rules."""

from repoplone import _types as t
from repoplone import exceptions
from repoplone.publishing import _actions as actions
from repoplone.publishing import status
from repoplone.publishing._types import State
from types import SimpleNamespace

import pytest


def _settings(packages, root, remote_origin=""):
    return SimpleNamespace(
        packages=packages, root_path=root, remote_origin=remote_origin
    )


def test_trusted_keeps_enabled_trusted_packages_in_order(make_package):
    packages = [
        make_package("a", mode=t.PUBLISH_LOCAL),
        make_package("b"),
        make_package("c", enabled=False),
        make_package("d", mode=t.PUBLISH_NONE),
        make_package("e"),
    ]
    assert [p.name for p in status.trusted(packages)] == ["b", "e"]


def test_an_unknown_name_is_an_error_that_lists_the_known_ones(make_package):
    packages = [make_package("acme.core", "python-plone"), make_package("@acme/x")]
    with pytest.raises(exceptions.RepoPloneException) as error:
        status.select(packages, ["nope"])
    assert "acme.core" in error.value.message
    assert "@acme/x" in error.value.message


@pytest.mark.parametrize("mode", [t.PUBLISH_LOCAL, t.PUBLISH_NONE])
def test_a_named_package_with_another_mode_says_to_set_trusted(make_package, mode):
    packages = [make_package("acme.core", "python-plone", mode=mode)]
    with pytest.raises(exceptions.RepoPloneException) as error:
        status.select(packages, ["acme.core"])
    assert f"mode {mode!r}" in error.value.message
    assert 'mode = "trusted"' in error.value.message


def test_a_named_disabled_package_is_an_error(make_package):
    packages = [make_package("acme.core", enabled=False)]
    with pytest.raises(exceptions.RepoPloneException) as error:
        status.select(packages, ["acme.core"])
    assert "disabled" in error.value.message


def test_a_repeated_name_is_checked_once(make_package):
    packages = [make_package("acme.core")]
    chosen = status.select(packages, ["acme.core", "acme.core"])
    assert [p.name for p in chosen] == ["acme.core"]


def test_no_trusted_package_checks_nothing_and_needs_no_repository(
    make_package, tmp_path, network
):
    settings = _settings([make_package("a", mode=t.PUBLISH_LOCAL)], tmp_path)
    result = status.check(settings, [], None, None, None)
    assert result.reports == []
    assert result.repository is None
    assert network.calls.call_count == 0


@pytest.mark.parametrize(
    "index",
    [
        "https://test.pypi.org/legacy/",
        "https://example.org/simple/",
        "https://npm.example.org/",
    ],
)
def test_an_index_that_is_not_npmjs_or_pypi_is_unsupported_without_a_request(
    make_package, tmp_path, network, index
):
    settings = _settings(
        [make_package("acme.core", "python-plone", index=index)], tmp_path
    )
    result = status.check(settings, [], "plone/form-block", None, None)
    assert [r.state for r in result.reports] == [State.UNSUPPORTED]
    assert network.calls.call_count == 0


def test_the_upload_address_of_pypi_is_checked_on_pypi(make_package, tmp_path, network):
    network.get("https://pypi.org/pypi/acme.core/json").respond(status_code=404)
    settings = _settings(
        [
            make_package(
                "acme.core", "python-plone", index="https://upload.pypi.org/legacy/"
            )
        ],
        tmp_path,
    )
    result = status.check(settings, [], "plone/form-block", None, None)
    assert [r.state for r in result.reports] == [State.MISSING]


def test_an_empty_environment_means_none(make_package, tmp_path, network):
    settings = _settings([], tmp_path)
    result = status.check(settings, [], "plone/form-block", None, "")
    assert result.environment is None


def test_the_default_workflow_and_environment_come_from_the_provider(
    make_package, tmp_path, network
):
    settings = _settings([], tmp_path)
    result = status.check(settings, [], "plone/form-block", None, None)
    assert result.workflow == "release.yml"
    assert result.environment == "release"


@pytest.mark.parametrize("value", ["release.yml", "publish.yaml"])
def test_a_workflow_file_name_is_accepted(value):
    assert actions.validate_workflow(value) == value


@pytest.mark.parametrize("value", ["release", "folder/release.yml", "release.txt"])
def test_a_workflow_that_is_not_a_file_name_is_refused(value):
    with pytest.raises(exceptions.RepoPloneException):
        actions.validate_workflow(value)


def test_a_repository_must_be_owner_slash_repo():
    with pytest.raises(exceptions.RepoPloneException):
        actions.validate_repository("plone")
    assert actions.validate_repository("plone/form-block") == "plone/form-block"


def test_a_missing_remote_names_the_repository_option():
    with pytest.raises(exceptions.RepoPloneException) as error:
        actions.repository_from_remote("")
    assert "--repository" in error.value.message


def test_a_non_github_remote_is_refused_without_echoing_it():
    remote = "https://user:s3cret-token@gitlab.example.org/group/project.git"
    with pytest.raises(exceptions.RepoPloneException) as error:
        actions.repository_from_remote(remote)
    assert "--repository" in error.value.message
    assert "s3cret-token" not in error.value.message


def test_the_workflow_warning_names_the_folder(tmp_path):
    provider = actions.ActionsProvider()
    assert "is not in .github/workflows" in provider.workflow_warning(tmp_path, "x.yml")
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "x.yml").write_text("name: x\n")
    assert provider.workflow_warning(tmp_path, "x.yml") == ""
