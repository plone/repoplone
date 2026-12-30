from repoplone.utils import _github as ghutils
from types import SimpleNamespace

import httpx
import pytest
import subprocess
import sys


@pytest.fixture(autouse=True)
def reset_gh_cli_token_cache():
    ghutils._reset_gh_cli_token_cache()
    yield
    ghutils._reset_gh_cli_token_cache()


def _fake_run_factory(returncode: int, stdout: str = "", stderr: str = ""):
    def fake_run(command, *args, **kwargs):
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    return fake_run


@pytest.mark.parametrize(
    "env_token, which_result, returncode, stdout, confirmed, expected",
    [
        # GITHUB_TOKEN wins, even with an authenticated gh CLI session
        ["env_token", "gh", 0, "gh_token", True, "env_token"],
        # gh CLI fallback, when the user confirms
        [None, "gh", 0, "gh_token", True, "gh_token"],
        # ...and the user declines
        [None, "gh", 0, "gh_token", False, None],
        # gh is not installed
        [None, None, 0, "gh_token", True, None],
        # gh is installed but not authenticated
        [None, "gh", 1, "", True, None],
        # gh is authenticated but returns no token
        [None, "gh", 0, "", True, None],
    ],
)
def test_get_token_from_gh_cli(
    monkeypatch,
    env_token: str | None,
    which_result: str | None,
    returncode: int,
    stdout: str,
    confirmed: bool,
    expected: str | None,
):
    if env_token:
        monkeypatch.setenv("GITHUB_TOKEN", env_token)
    else:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    # Pretend we are in an interactive terminal
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(ghutils.shutil, "which", lambda name: which_result)
    monkeypatch.setattr(
        ghutils.subprocess, "run", _fake_run_factory(returncode, stdout)
    )
    monkeypatch.setattr(ghutils.dutils, "confirm", lambda *args, **kwargs: confirmed)
    assert ghutils.get_token() == expected


def test_get_token_gh_cli_prompt_happens_once(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(ghutils.shutil, "which", lambda name: "gh")
    monkeypatch.setattr(ghutils.subprocess, "run", _fake_run_factory(0, "gh_token"))
    asked = []

    def fake_confirm(*args, **kwargs):
        asked.append(True)
        return True

    monkeypatch.setattr(ghutils.dutils, "confirm", fake_confirm)
    assert ghutils.get_token() == "gh_token"
    assert ghutils.get_token() == "gh_token"
    assert len(asked) == 1


def test_get_token_gh_cli_skipped_when_not_interactive(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(ghutils.shutil, "which", lambda name: "gh")
    monkeypatch.setattr(ghutils.subprocess, "run", _fake_run_factory(0, "gh_token"))

    def fail_confirm(*args, **kwargs):
        raise AssertionError("should not prompt when not interactive")

    monkeypatch.setattr(ghutils.dutils, "confirm", fail_confirm)
    assert ghutils.get_token() is None


@pytest.mark.parametrize(
    "remote_origin,expected",
    [
        ["git@github.com:owner/repo.git", "owner/repo"],
        ["https://github.com/owner/repo.git", "owner/repo"],
        ["https://github.com/owner/repo", "owner/repo"],
        ["https://github.com/owner/repo/", "owner/repo"],
        ["https://github.com/owner/repo.git/", "owner/repo"],
        ["https://user@github.com/owner/repo.git", "owner/repo"],
        ["ssh://git@github.com/owner/repo.git", "owner/repo"],
        ["ssh://git@github.com/owner/repo", "owner/repo"],
        ["git@github.com:owner/repo", "owner/repo"],
        ["  git@github.com:owner/repo.git\n", "owner/repo"],
    ],
)
def test__get_owner_repo(remote_origin: str, expected: str):
    func = ghutils._get_owner_repo
    result = func(remote_origin)
    assert result == expected


@pytest.mark.parametrize(
    "remote_origin,expected",
    [
        [
            "git@github.com:owner/repo.git",
            "https://github.com/owner/repo/issues",
        ],
        [
            "https://github.com/owner/repo.git",
            "https://github.com/owner/repo/issues",
        ],
        [
            "https://github.com/owner/repo",
            "https://github.com/owner/repo/issues",
        ],
        ["https://gitlab.com/owner/repo.git", ""],
        ["git@gitlab.com:owner/repo.git", ""],
        ["", ""],
    ],
)
def test_derive_issues_url(remote_origin: str, expected: str):
    assert ghutils.derive_issues_url(remote_origin) == expected


GITHUB_RELEASES = "https://api.github.com/repos/plone/x/releases"


@pytest.fixture
def github(monkeypatch):
    """Route the GitHub client to a mock transport; ``answers`` holds the replies.

    Each request is recorded in ``seen``.
    """
    answers: dict = {}
    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = answers[str(request.url)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    real_client = httpx.Client
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs)
    )
    monkeypatch.setattr(ghutils, "get_token", lambda: "secret-token")
    return answers, seen


def test_gh_session_has_the_github_headers(github):
    session = ghutils.gh_session()
    assert session.headers["Authorization"] == "Bearer secret-token"
    assert session.headers["Accept"] == "application/vnd.github+json"
    session.close()


def test_gh_session_waits_60_seconds(github):
    session = ghutils.gh_session()
    assert session.timeout.connect == 60
    assert session.timeout.read == 60
    session.close()


def test_gh_session_follows_a_redirect(github):
    answers, seen = github
    answers[GITHUB_RELEASES] = _redirect(
        "https://api.github.com/repos/plone/y/releases"
    )
    answers["https://api.github.com/repos/plone/y/releases"] = _ok()

    session = ghutils.gh_session()
    response = session.get(GITHUB_RELEASES)
    session.close()

    assert response.status_code == 200
    assert len(seen) == 2


def test_gh_session_does_not_send_the_token_to_another_host(github):
    answers, seen = github
    answers[GITHUB_RELEASES] = _redirect("https://objects.example.org/file")
    answers["https://objects.example.org/file"] = _ok()

    session = ghutils.gh_session()
    session.get(GITHUB_RELEASES)
    session.close()

    assert seen[0].headers["Authorization"] == "Bearer secret-token"
    assert "authorization" not in seen[1].headers


def test_a_transport_error_on_the_release_post_is_a_runtime_error(github, monkeypatch):
    answers, _ = github
    answers[GITHUB_RELEASES] = httpx.ConnectTimeout("timed out")
    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "main")
    settings = SimpleNamespace(remote_origin="git@github.com:plone/x.git")

    with pytest.raises(RuntimeError, match="failed to be created"):
        ghutils.create_release(settings, "1.0.0", "1.1.0", "- Notes")


def _redirect(location: str) -> httpx.Response:
    return httpx.Response(301, headers={"Location": location})


def _ok() -> httpx.Response:
    return httpx.Response(200, json={})
