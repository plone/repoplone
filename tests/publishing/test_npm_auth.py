"""Login and second-factor rules of the npm writes: which hosts are used."""

from repoplone.exceptions import RepoPloneException
from repoplone.publishing.npm import auth

import httpx
import pytest


TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry


@pytest.mark.parametrize(
    "url",
    [
        "https://www.npmjs.com/login?next=/x",
        "https://npmjs.org/login",
        "https://sub.npmjs.com/login",
    ],
)
def test_login_pages_on_npm_are_allowed(url):
    assert auth.is_login_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://www.npmjs.com/login",
        "https://npmjs.com.evil.example/login",
        "https://evil.example/npmjs.com",
        "https://evil.example/login?host=npmjs.com",
        "javascript:alert(1)",
        "",
    ],
)
def test_other_login_pages_are_refused(url):
    assert not auth.is_login_url(url)


def test_the_done_url_may_also_be_the_registry():
    assert auth.is_done_url("https://registry.npmjs.org/-/v1/done?sessionId=1")
    assert not auth.is_done_url("https://evil.example/-/v1/done")
    assert not auth.is_done_url("http://registry.npmjs.org/-/v1/done")


def test_a_web_challenge_to_a_foreign_host_is_not_opened_and_asks_for_a_code():
    response = httpx.Response(
        401,
        headers={"www-authenticate": "otp"},
        json={
            "authUrl": "https://evil.example/approve",
            "doneUrl": "https://evil.example/d",
        },
    )
    challenge = auth.parse_challenge(response)
    assert challenge is not None
    assert not challenge.web


def _sender(answers):
    """Return a sender that gives the next answer, and records the codes sent."""
    sent: list = []

    def sender(otp):
        sent.append(otp)
        return answers.pop(0)

    sender.sent = sent
    return sender


def test_a_code_prompt_answers_the_challenge_once_and_is_resent():
    opened: list = []
    prompted: list = []
    two_factor = auth.TwoFactor(
        httpx.Client(),
        open_url=lambda url, label: opened.append(url),
        prompt_otp=lambda message: prompted.append(message) or "654321",
        notify=lambda message: None,
    )
    sender = _sender([
        httpx.Response(401, headers={"www-authenticate": "otp"}, json={}),
        httpx.Response(200, json={"ok": True}),
    ])
    response = two_factor.send(sender)
    assert response.status_code == 200
    assert len(prompted) == 1
    assert opened == []
    assert sender.sent == [None, "654321"]


def test_a_polling_error_names_neither_the_url_nor_the_token(network):
    done = f"https://registry.npmjs.org/-/v1/done?sessionId={TOKEN}"
    network.get(done).respond(status_code=500, json={"error": TOKEN})
    client = httpx.Client()
    with pytest.raises(RepoPloneException) as error:
        auth.poll_for_token(client, done, sleep=lambda seconds: None)
    message = error.value.message
    assert TOKEN not in message
    assert "sessionId" not in message


def test_a_transport_error_while_polling_names_only_the_class(network):
    done = "https://registry.npmjs.org/-/v1/done?sessionId=abc"
    network.get(done).mock(side_effect=httpx.ConnectError(f"no route to {done}"))
    client = httpx.Client()
    with pytest.raises(RepoPloneException) as error:
        auth.poll_for_token(client, done, sleep=lambda seconds: None)
    assert "ConnectError" in error.value.message
    assert "sessionId" not in error.value.message


def test_a_done_url_on_a_foreign_host_is_never_polled(network):
    evil = "https://evil.example/done"
    route = network.get(evil).respond(status_code=200, json={"token": TOKEN})
    client = httpx.Client()
    with pytest.raises(RepoPloneException):
        auth.poll_for_token(client, evil, sleep=lambda seconds: None)
    assert route.call_count == 0


def test_polling_waits_while_the_browser_approval_is_pending(network):
    done = "https://registry.npmjs.org/-/v1/done?sessionId=wait"
    network.get(done).mock(
        side_effect=[
            httpx.Response(202, headers={"retry-after": "1"}),
            httpx.Response(200, json={"token": TOKEN}),
        ]
    )
    slept: list = []
    client = httpx.Client()
    token = auth.poll_for_token(client, done, sleep=slept.append)
    assert token == TOKEN
    assert slept == [1.0]


def test_a_browser_challenge_tells_the_user_to_skip_the_next_packages(network):
    done = "https://registry.npmjs.org/-/v1/done?sessionId=skip"
    network.get(done).respond(status_code=200, json={"token": TOKEN})
    notes: list[str] = []
    two_factor = auth.TwoFactor(
        httpx.Client(),
        open_url=lambda url, label: None,
        prompt_otp=lambda message: "000000",
        notify=notes.append,
    )
    answers = [
        httpx.Response(
            401,
            headers={"www-authenticate": "otp"},
            json={
                "authUrl": "https://www.npmjs.com/approve?sessionId=skip",
                "doneUrl": done,
            },
        ),
        httpx.Response(200, json={"ok": True}),
    ]
    two_factor.send(lambda otp: answers.pop(0))
    text = " ".join(notes)
    assert "skip two-factor authentication for the next 5 minutes" in text
