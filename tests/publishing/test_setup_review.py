"""Review rules of ``publishing setup``: each test fails on the commit before them."""

from repoplone.publishing import _console
from repoplone.publishing import setup
from repoplone.publishing.npm import registry as npm_registry

import httpx
import pytest


# The same values as the fake registry of conftest.py.
SESSION_TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry
NAME = "@plone/form-block"
REPO = "plone/form-block"
OTHER = "acme/other"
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
    return {"type": "github", "claims": claims, **extra}


def _item(result) -> setup.Item:
    return next(i for i in result.items if i.package.name == NAME)


@pytest.fixture
def one(settings, make_package):
    return settings([make_package(NAME)])


@pytest.fixture
def trusted_npm(make_npm, statement, attestations):
    """A package that status reports as ok: its release is from this workflow."""
    npm = make_npm()
    npm.serve("1.0.0", trusted=True)
    npm.provenance = attestations(statement(repository=f"https://github.com/{REPO}"))
    return npm


# 1. The session token is revoked even when the user check fails.


def test_a_failing_user_check_after_the_login_still_revokes_the_token(
    one, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.whoami_status = 500
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    assert npm.logouts == [LOGOUT]
    assert any("could not read the user" in w for w in ui.warnings)
    assert not _item(result).failed
    assert SESSION_TOKEN not in ui.text()


def test_an_interrupt_during_the_user_check_still_revokes_the_token(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.whoami_raises = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        _run(one, ui)
    assert npm.logouts == [LOGOUT]


# 2. --replace on an ok package keeps the validated publisher.


def test_replace_on_an_ok_package_keeps_the_validated_publisher(one, trusted_npm, ui):
    keep = trusted_npm.add_publisher(_config())
    other = trusted_npm.add_publisher(_config(repository=OTHER))
    result = _run(one, ui, replace=True)
    assert trusted_npm.create_calls == 0
    assert trusted_npm.delete_calls == [other["id"]]
    assert [c["id"] for c in trusted_npm.trust] == [keep["id"]]
    assert _item(result).outcome == "publishers replaced"
    assert OTHER in _item(result).detail
    assert not result.failed


def test_replace_on_an_ok_package_without_our_publisher_adds_ours_first(
    one, trusted_npm, ui
):
    other = trusted_npm.add_publisher(_config(repository=OTHER))
    result = _run(one, ui, replace=True)
    assert trusted_npm.create_calls == 1
    assert trusted_npm.delete_calls == [other["id"]]
    assert [c["claims"]["repository"] for c in trusted_npm.trust] == [REPO]
    assert not result.failed


def test_replace_on_an_unconfirmed_package_recreates_our_publisher(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    mine = npm.add_publisher(_config())
    npm.add_publisher(_config(repository=OTHER))
    _run(one, ui, replace=True)
    assert mine["id"] in npm.delete_calls
    assert npm.create_calls == 1
    assert [c["claims"]["repository"] for c in npm.trust] == [REPO]


# 3. Removal before the add only for a refusal that can be the limit.


def test_a_network_error_on_the_add_removes_nothing(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    other = npm.add_publisher(_config(repository=OTHER))
    npm.create_error = httpx.ConnectError("no route to the registry")
    result = _run(one, ui, replace=True)
    assert _item(result).failed
    assert npm.delete_calls == []
    assert [c["id"] for c in npm.trust] == [other["id"]]


@pytest.mark.parametrize("status", [403, 503])
def test_a_refusal_that_is_not_the_limit_removes_nothing(one, make_npm, ui, status):
    npm = make_npm()
    npm.serve("1.0.0")
    other = npm.add_publisher(_config(repository=OTHER))
    npm.create_refusals = ["refused"]
    npm.create_status = status
    result = _run(one, ui, replace=True)
    assert _item(result).failed
    assert npm.delete_calls == []
    assert [c["id"] for c in npm.trust] == [other["id"]]


# 4. --replace is suggested only for a refusal that can be the limit.


def test_a_transient_refusal_does_not_suggest_replace(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.add_publisher(_config(repository=OTHER))
    npm.create_refusals = ["busy"]
    npm.create_status = 503
    result = _run(one, ui)
    item = _item(result)
    assert item.failed
    assert "--replace" not in item.detail


# 5. A listed publisher without an id is never revoked.


def test_a_publisher_without_an_id_fails_the_package_before_any_write(
    one, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.trust = [{"claims": {"repository": OTHER}}]
    result = _run(one, ui, replace=True)
    item = _item(result)
    assert item.failed
    assert "without an id" in item.detail
    assert npm.create_calls == 0
    assert npm.delete_calls == []


# 6. A transient error during the wait keeps the package waiting.


def test_transient_errors_during_the_wait_do_not_fail_the_package(
    one, make_npm, ui, fake_time
):
    npm = make_npm()
    npm.held_back_on_publish = True
    npm.reads_until_served = 3
    npm.read_errors = [503, 503]
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    assert not _item(result).failed
    assert npm.trust[0]["claims"]["repository"] == REPO


def test_the_wait_ends_with_the_last_error_when_npm_never_serves(
    one, make_npm, ui, fake_time
):
    npm = make_npm()
    npm.held_back_on_publish = True
    npm.reads_until_served = 10**9
    npm.read_errors = [503] * 10_000
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "Last error" in item.detail
    assert "503" in item.detail


# 7. Text from the registry is not read as rich markup.


def test_the_console_prints_brackets_of_registry_text_as_they_are(capsys):
    _console.say("status 400 bad value [/claims] [redacted]")
    assert "bad value [/claims] [redacted]" in capsys.readouterr().out


# 8. An answer that is not the expected document is an error.


def test_a_login_answer_that_is_not_an_object_fails_the_package(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.login_body = b"[1, 2]"
    result = _run(one, ui)
    item = _item(result)
    assert item.failed
    assert "unexpected document" in item.detail


def test_a_user_answer_that_is_not_an_object_is_only_a_warning(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.whoami_body = b"[]"
    result = _run(one, ui)
    assert not _item(result).failed
    assert any("could not read the user" in w for w in ui.warnings)


def test_a_publisher_list_that_is_not_a_list_is_not_read_as_empty(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.trust_body = b'{"claims": {}}'
    result = _run(one, ui)
    item = _item(result)
    assert item.failed
    assert "unexpected document" in item.detail
    assert npm.create_calls == 0


# 9. A refused placeholder of a package npm holds back is waited for.


def test_a_refused_placeholder_of_a_held_back_package_waits(
    one, make_npm, ui, fake_time
):
    npm = make_npm()
    npm.publish_status = 403
    npm.publish_refusal = "You cannot publish over the previously published versions."
    npm.hold_on_refusal = True
    npm.reads_until_served = 2
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    assert not _item(result).failed
    assert npm.trust[0]["claims"]["repository"] == REPO


# 10. NPM_TOKEN is a secret, named when refused, and nothing is changed.


def test_a_refused_npm_token_is_named_and_nothing_is_changed(one, make_npm, ui):
    npm = make_npm()
    npm.publish_status = 403
    npm.publish_refusal = f"forbidden for {PUBLISH_TOKEN}"
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "NPM_TOKEN" in item.detail
    assert "Nothing was changed" in item.detail
    assert PUBLISH_TOKEN not in item.detail
    assert PUBLISH_TOKEN not in ui.text()
    assert npm.login_calls == 0


# 12. A failed second read shows its error.


def test_a_failed_second_read_shows_the_error(one, monkeypatch, ui):
    calls = []

    def packument(client, name):
        calls.append(name)
        if len(calls) == 1:
            return None
        raise httpx.ConnectError("boom")

    monkeypatch.setattr(npm_registry, "packument", packument)
    result = _run(one, ui)
    item = _item(result)
    assert item.state == "error"
    assert item.failed
    assert "boom" in item.detail
    assert "not on npm yet" not in item.detail
