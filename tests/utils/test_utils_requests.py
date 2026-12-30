"""Reads of remote data: redirects, timeouts and connection errors.

The network is replaced by an ``httpx.MockTransport``: a URL the test does not
list fails the test, so no test reaches the network.
"""

from repoplone import exceptions
from repoplone.utils import _requests as remote

import httpx
import pytest


URL = "https://dist.plone.org/release/"
OTHER = "https://dist.plone.org/elsewhere/"


@pytest.fixture
def routes(monkeypatch) -> dict:
    """Canned answers by URL: an httpx response, or an exception to raise."""
    answers: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        answer = answers[str(request.url)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    transport = httpx.MockTransport(handler)

    def get(url, **kwargs):
        with httpx.Client(transport=transport) as client:
            return client.get(url, **kwargs)

    monkeypatch.setattr(httpx, "get", get)
    return answers


def test_a_redirect_is_followed(routes):
    routes[URL] = httpx.Response(302, headers={"Location": OTHER})
    routes[OTHER] = httpx.Response(200, text="listing")

    assert remote.get_remote_data(URL).text == "listing"


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("connection refused"),
        httpx.ConnectTimeout("connect timed out"),
        httpx.ReadTimeout("read timed out"),
        httpx.ReadError("connection reset"),
    ],
    ids=["connect-error", "connect-timeout", "read-timeout", "read-error"],
)
def test_a_transport_error_is_an_external_exception(routes, error):
    routes[URL] = error

    with pytest.raises(exceptions.RepoPloneExternalException):
        remote.get_remote_data(URL)


def test_a_redirect_loop_is_an_external_exception(routes):
    routes[URL] = httpx.Response(302, headers={"Location": URL})

    with pytest.raises(exceptions.RepoPloneExternalException, match="Failed to fetch"):
        remote.get_remote_data(URL)


def test_an_invalid_url_is_an_external_exception(routes):
    bad = "https://dist.plone.org:notaport/"

    with pytest.raises(exceptions.RepoPloneExternalException, match="Failed to fetch"):
        remote.get_remote_data(bad)


def test_a_connect_timeout_message_names_the_url(routes):
    routes[URL] = httpx.ConnectTimeout("connect timed out")

    with pytest.raises(exceptions.RepoPloneExternalException, match="connect to"):
        remote.get_remote_data(URL)


def test_a_status_other_than_200_is_an_external_exception(routes):
    routes[URL] = httpx.Response(503)

    with pytest.raises(exceptions.RepoPloneExternalException, match="HTTP 503"):
        remote.get_remote_data(URL)
