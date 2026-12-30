"""The npm part of ``publishing setup``: each state, the placeholder and the wait."""

from repoplone.publishing import setup
from repoplone.publishing._actions import ActionsProvider
from repoplone.publishing._types import Target
from repoplone.publishing.npm import placeholder
from repoplone.publishing.npm import registry as npm_registry

import pytest


# The same values as the fake registry of conftest.py.
SESSION_TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry
NAME = "@plone/form-block"
REPO = "plone/form-block"
LOGOUT = f"/-/user/token/{SESSION_TOKEN}"


def _options(**kwargs) -> setup.Options:
    values = {"repository": REPO, "yes": True}
    values.update(kwargs)
    return setup.Options(**values)


def _run(settings_obj, ui, **kwargs):
    return setup.run(settings_obj, _options(**kwargs), ui.interaction())


def _config(repository: str = REPO, environment: str = "release", **extra) -> dict:
    claims = {"repository": repository, "workflow_ref": {"file": "release.yml"}}
    if environment:
        claims["environment"] = environment
    return {
        "type": "github",
        "claims": claims,
        "permissions": ["createPackage"],
        **extra,
    }


def _item(result, name: str = NAME) -> setup.Item:
    return next(i for i in result.items if i.package.name == name)


@pytest.fixture
def npm_settings(settings, make_package):
    return settings([make_package(NAME)])


def test_an_ok_package_is_left_alone_and_needs_no_login(
    npm_settings, make_npm, ui, statement, attestations
):
    npm = make_npm()
    npm.serve("1.0.0", trusted=True)
    npm.provenance = attestations(statement(repository=f"https://github.com/{REPO}"))
    npm.add_publisher(_config())
    result = _run(npm_settings, ui, publish_token=None)
    item = _item(result)
    assert item.state == "ok"
    assert item.action == setup.Action.NOTHING
    assert npm.login_calls == 0
    assert npm.create_calls == 0
    assert not result.failed


def test_a_missing_package_gets_a_placeholder_then_the_publisher(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert len(npm.publish_calls) == 1
    document = npm.publish_calls[0]
    assert list(document["versions"]) == [placeholder.PLACEHOLDER_VERSION]
    # The placeholder is published with NPM_TOKEN; the trust writes use the login.
    assert npm.publish_auth == [f"Bearer {PUBLISH_TOKEN}"]
    assert npm.login_calls == 1
    assert npm.trust[0]["claims"]["repository"] == REPO
    assert npm.trust[0]["claims"]["workflow_ref"] == {"file": "release.yml"}
    assert npm.trust[0]["claims"]["environment"] == "release"
    assert item.outcome == "placeholder published, publisher added"
    assert LOGOUT in npm.requests[-1]
    assert not result.failed


def test_the_placeholder_is_published_with_the_login_without_npm_token(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    _run(npm_settings, ui, publish_token=None)
    assert npm.login_calls == 1
    assert npm.publish_auth == [f"Bearer {SESSION_TOKEN}"]


def test_a_refused_publish_of_an_existing_version_counts_as_published(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.publish_status = 403
    npm.publish_refusal = "You cannot publish over the previously published versions."
    npm.serve_on_refusal = True
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    assert not _item(result).failed
    assert len(npm.publish_calls) == 1
    assert npm.trust[0]["claims"]["repository"] == REPO


def test_a_refused_publish_that_did_not_happen_fails_the_package(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.publish_status = 403
    npm.publish_refusal = "Forbidden: the token cannot publish."
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "Forbidden" in item.detail
    assert npm.create_calls == 0
    assert result.failed


def test_a_package_npm_holds_back_is_waited_for_and_not_published_again(
    npm_settings, make_npm, ui, fake_time
):
    npm = make_npm()
    npm.hold()
    npm.held_back = True
    npm.reads_until_served = 6
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert npm.publish_calls == []
    assert sum(fake_time["slept"]) > 0
    assert not item.failed
    assert npm.trust[0]["claims"]["repository"] == REPO


def test_a_package_that_npm_never_serves_fails_without_losing_anything(
    npm_settings, make_npm, ui, fake_time
):
    npm = make_npm()
    npm.hold()
    npm.held_back = True
    npm.reads_until_served = 10**9
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "Nothing is lost" in item.detail
    assert "approve" in item.detail
    assert npm.publish_calls == []
    assert npm.create_calls == 0
    assert result.failed
    assert sum(fake_time["slept"]) >= setup.WAIT_TIMEOUT


def test_an_unconfirmed_package_gets_our_publisher_and_keeps_the_others(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    other = npm.add_publisher(_config(repository="acme/other"))
    result = _run(npm_settings, ui)
    item = _item(result)
    assert item.outcome == "publisher added"
    assert npm.delete_calls == []
    assert {c["claims"]["repository"] for c in npm.trust} == {REPO, "acme/other"}
    assert other["id"] in [c["id"] for c in npm.trust]
    assert not result.failed


def test_a_listed_publisher_of_the_workflow_is_left_alone_unless_it_expired(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config())
    result = _run(npm_settings, ui)
    item = _item(result)
    assert item.outcome == "already registered"
    assert "--replace" in item.detail
    assert npm.create_calls == 0
    assert npm.delete_calls == []
    assert not result.failed


def test_a_publisher_that_npm_says_expired_is_created_again(npm_settings, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    expired = npm.add_publisher(_config(expired=True))
    result = _run(npm_settings, ui)
    assert npm.delete_calls == [expired["id"]]
    assert npm.create_calls == 1
    assert len(npm.trust) == 1
    assert _item(result).outcome == "expired publisher recreated"
    assert any("2 days" in line for line in ui.lines)


def test_a_publisher_without_an_expiry_mark_is_not_expired(npm_settings, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config(status="published", created="2026-12-01"))
    _run(npm_settings, ui)
    assert npm.create_calls == 0
    assert npm.delete_calls == []


def test_replace_adds_ours_first_and_then_removes_the_others(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    other = npm.add_publisher(_config(repository="acme/other"))
    result = _run(npm_settings, ui, replace=True)
    assert npm.create_calls == 1
    assert npm.delete_calls == [other["id"]]
    assert [c["claims"]["repository"] for c in npm.trust] == [REPO]
    assert _item(result).outcome == "publishers replaced"
    assert "acme/other" in _item(result).detail


def test_replace_removes_the_others_first_when_npm_refuses_a_second_publisher(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    other = npm.add_publisher(_config(repository="acme/other"))
    npm.create_refusals = ["Only one trusted publisher is allowed."]
    result = _run(npm_settings, ui, replace=True)
    assert npm.delete_calls == [other["id"]]
    assert npm.create_calls == 2
    assert [c["claims"]["repository"] for c in npm.trust] == [REPO]
    assert not result.failed


def test_replace_names_the_removed_publisher_when_adding_fails_after_it(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config(repository="acme/other"))
    npm.create_refusals = ["limit", "still refused"]
    result = _run(npm_settings, ui, replace=True)
    item = _item(result)
    assert item.failed
    assert "Removed" in item.detail
    assert "acme/other" in item.detail
    assert "still refused" in item.detail
    assert npm.trust == []


def test_a_refused_add_without_replace_suggests_replace(npm_settings, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config(repository="acme/other"))
    npm.create_refusals = ["You can only have one trusted publisher."]
    result = _run(npm_settings, ui)
    item = _item(result)
    assert item.failed
    assert "--replace" in item.detail
    assert result.failed


def test_an_error_while_reading_the_registry_fails_only_that_package(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.read_status = 500
    result = _run(npm_settings, ui)
    item = _item(result)
    assert item.state == "error"
    assert item.failed
    assert npm.publish_calls == []
    assert result.failed


def test_a_package_on_another_index_is_skipped_and_sends_nothing(
    settings, make_package, ui
):
    package = make_package(NAME, index="https://registry.example.com")
    result = _run(settings([package]), ui)
    item = _item(result)
    assert item.state == "unsupported"
    assert item.action == setup.Action.SKIP
    assert not item.failed
    assert not result.failed


def test_a_secret_echoed_by_npm_is_not_shown(npm_settings, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config(repository="acme/other"))
    npm.create_refusals = [f"refused with {SESSION_TOKEN}"]
    result = _run(npm_settings, ui)
    item = _item(result)
    assert item.failed
    assert SESSION_TOKEN not in item.detail
    assert SESSION_TOKEN not in ui.text()


def test_the_placeholder_is_a_valid_scoped_package():
    target = Target(repository=REPO, workflow="release.yml", environment="release")
    document = placeholder.publish_document(
        NAME, target, ActionsProvider(), "https://registry.npmjs.org"
    )
    version = document["versions"]["0.0.0"]
    assert version["name"] == NAME
    assert document["dist-tags"] == {"latest": "0.0.0"}
    assert version["dist"]["tarball"] == (
        "https://registry.npmjs.org/@plone/form-block/-/form-block-0.0.0.tgz"
    )
    assert version["repository"]["url"] == f"git+https://github.com/{REPO}.git"
    assert "0.0.0-stage" not in document["versions"]


def test_the_read_of_npm_treats_a_held_back_version_as_not_published(make_npm):
    fake = make_npm()
    fake.hold()
    client = npm_registry.make_client()
    try:
        packument = npm_registry.packument(client, NAME)
    finally:
        client.close()
    assert npm_registry.newest_version(packument) is None
    assert setup._held_back(packument)


def test_a_failed_login_is_refused_before_anything_is_changed(
    npm_settings, make_npm, ui
):
    npm = make_npm()
    npm.login_url = "https://evil.example/login"
    result = _run(npm_settings, ui, publish_token=PUBLISH_TOKEN)
    assert result.failed
    assert "not allowed" in _item(result).detail
    assert not any("evil" in url for url in ui.opened)


def test_a_redirect_of_the_registry_is_not_followed(npm_settings, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.redirect_trust = True
    result = _run(npm_settings, ui)
    assert _item(result).failed
    assert "307" in _item(result).detail
