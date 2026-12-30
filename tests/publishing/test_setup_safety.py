"""Safety rules of ``publishing setup``: revocation, confirmation and secrets."""

from repoplone.exceptions import RepoPloneException
from repoplone.publishing import setup

import httpx
import pytest


SESSION_TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry
NAME = "@plone/form-block"
REPO = "plone/form-block"
LOGOUT = f"/-/user/token/{SESSION_TOKEN}"


def _options(**kwargs) -> setup.Options:
    values = {"repository": REPO, "yes": True}
    values.update(kwargs)
    return setup.Options(**values)


@pytest.fixture
def one_package(settings, make_package):
    return settings([make_package(NAME)])


def _config(repository: str = REPO, **extra) -> dict:
    claims = {
        "repository": repository,
        "workflow_ref": {"file": "release.yml"},
        "environment": "release",
    }
    return {"type": "github", "claims": claims, **extra}


def test_ctrl_c_during_the_wait_revokes_the_session_token(
    one_package, make_npm, ui, monkeypatch
):
    npm = make_npm()
    npm.held_back_on_publish = True
    import time

    def interrupt(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(time, "sleep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        setup.run(one_package, _options(), ui.interaction())
    assert npm.logouts == [LOGOUT]


def test_ctrl_c_during_the_trust_writes_revokes_the_session_token(
    one_package, make_npm, ui, monkeypatch
):
    npm = make_npm()
    expired = {"id": "7", **_config(expired=True)}
    npm.serve("1.0.0")
    npm.trust.append(expired)
    import time

    def interrupt(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(time, "sleep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        setup.run(one_package, _options(), ui.interaction())
    # The expired publisher was removed before the interruption.
    assert npm.delete_calls == ["7"]
    assert npm.logouts == [LOGOUT]


def test_a_failed_revocation_warns_without_the_token(one_package, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.logout_status = 500
    result = setup.run(
        one_package, _options(publish_token=PUBLISH_TOKEN), ui.interaction()
    )
    assert not result.failed
    assert ui.warnings
    assert "Access Tokens" in ui.warnings[0]
    assert SESSION_TOKEN not in ui.text()


def test_a_transport_error_while_revoking_names_only_the_error_class(
    one_package, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.logout_error = httpx.ConnectError(f"cannot reach {LOGOUT}")
    setup.run(one_package, _options(publish_token=PUBLISH_TOKEN), ui.interaction())
    assert ui.warnings
    assert "ConnectError" in ui.warnings[0]
    assert SESSION_TOKEN not in ui.text()


def test_without_a_terminal_and_without_yes_nothing_changes(one_package, make_npm, ui):
    npm = make_npm()
    ui.interactive = False
    with pytest.raises(RepoPloneException) as error:
        setup.run(one_package, _options(yes=False), ui.interaction())
    assert "--yes" in error.value.message
    assert npm.login_calls == 0
    assert npm.publish_calls == []
    assert npm.create_calls == 0


def test_answering_no_changes_nothing_and_is_not_a_failure(one_package, make_npm, ui):
    npm = make_npm()
    ui.answer = False
    result = setup.run(one_package, _options(yes=False), ui.interaction())
    assert result.declined
    assert not result.failed
    assert npm.login_calls == 0
    assert npm.publish_calls == []
    assert ui.questions == ["Go ahead?"]


def test_a_dry_run_shows_the_plan_and_changes_nothing(one_package, make_npm, ui):
    npm = make_npm()
    result = setup.run(one_package, _options(dry_run=True, yes=False), ui.interaction())
    assert "Dry run: nothing was changed." in ui.lines
    assert not result.failed
    assert npm.login_calls == 0
    assert npm.publish_calls == []
    assert npm.create_calls == 0
    assert set(npm.requests) == {f"GET /{NAME}"}


def test_the_secrets_of_an_environment_never_reach_the_output(
    one_package, make_npm, ui
):
    make_npm()
    result = setup.run(
        one_package, _options(publish_token=PUBLISH_TOKEN), ui.interaction()
    )
    assert not result.failed
    assert PUBLISH_TOKEN not in ui.text()
    assert SESSION_TOKEN not in ui.text()
