"""Login and two-factor answers for the npm calls that change a package.

The registry answers a call that needs a second factor with ``401`` and a
``www-authenticate`` header naming ``otp``. When the body carries ``authUrl``
and ``doneUrl``, the second factor is given in the browser: the client opens
``authUrl`` and polls ``doneUrl`` until it returns a token, which it sends as
the ``npm-otp`` header of the retried call. Otherwise the client asks for a
code from an authenticator app.

:class:`TwoFactor` lets many calls share one challenge: when several calls are
challenged at once, one answers it and the others retry with the new value.

Credentials go to the registry only. A URL taken from an answer is opened or
polled only when it is https on npmjs.com, npmjs.org or the registry host.
"""

from collections.abc import Callable
from dataclasses import dataclass
from repoplone.exceptions import RepoPloneException
from urllib.parse import urlsplit

import httpx
import threading
import time


MAX_CHALLENGES = 2
DEFAULT_POLL_TIMEOUT = 600.0
NPM_SITE_DOMAINS = ("npmjs.com", "npmjs.org")
REGISTRY_HOST = "registry.npmjs.org"

Sender = Callable[[str | None], httpx.Response]


def _host_in(url: str, domains: tuple[str, ...]) -> bool:
    """Return whether the URL is https and its host is one of the domains.

    :param url: The URL, from an answer of the registry.
    :param domains: Domains, each matched as itself or as a parent.
    :returns: ``True`` when the URL may be opened or polled.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


def is_login_url(url: str) -> bool:
    """Return whether a URL is a page where the user approves on npm.

    :param url: The URL.
    :returns: ``True`` for https on npmjs.com or npmjs.org.
    """
    return _host_in(url, NPM_SITE_DOMAINS)


def is_done_url(url: str) -> bool:
    """Return whether a URL is one the login may poll for its token.

    :param url: The URL.
    :returns: ``True`` for https on npmjs.com, npmjs.org or the registry host.
    """
    return _host_in(url, (*NPM_SITE_DOMAINS, REGISTRY_HOST))


@dataclass(frozen=True)
class Challenge:
    """A request for a second factor.

    :param auth_url: Page where the user approves in the browser, if any.
    :param done_url: URL to poll for the token, if any.
    """

    auth_url: str = ""
    done_url: str = ""

    @property
    def web(self) -> bool:
        """Return whether the challenge is answered in the browser.

        :returns: ``True`` when both URLs are present and allowed.
        """
        return (
            bool(self.auth_url and self.done_url)
            and is_login_url(self.auth_url)
            and is_done_url(self.done_url)
        )


def parse_challenge(response: httpx.Response) -> Challenge | None:
    """Return the second-factor challenge carried by a response, if any.

    :param response: A registry response.
    :returns: The challenge, or ``None`` when the response is not one.
    """
    if response.status_code != 401:
        return None
    header = response.headers.get("www-authenticate", "")
    schemes = [part.strip().lower() for part in header.split(",")]
    if "otp" not in schemes and "one-time pass" not in response.text:
        return None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if isinstance(body, dict):
        auth_url, done_url = body.get("authUrl"), body.get("doneUrl")
        if isinstance(auth_url, str) and isinstance(done_url, str):
            return Challenge(auth_url=auth_url, done_url=done_url)
    return Challenge()


def _token_of(response: httpx.Response) -> str:
    """Return the token of a finished browser approval.

    :param response: The 200 answer of the done URL.
    :returns: The token.
    :raises RepoPloneException: When the answer carries no token.
    """
    try:
        token = response.json().get("token")
    except (ValueError, AttributeError) as exc:
        raise RepoPloneException(
            "The registry answered the browser approval with an unexpected document."
        ) from exc
    if not token:
        raise RepoPloneException("The registry approved the login but sent no token.")
    return str(token)


def poll_for_token(
    client: httpx.Client,
    done_url: str,
    timeout: float = DEFAULT_POLL_TIMEOUT,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> str:
    """Poll a done URL until the registry hands over a token.

    The URL is checked first, and the request carries no credentials. Errors
    never include the URL: it may carry a session identifier.

    :param client: HTTP client that does not follow redirects.
    :param done_url: The URL from the login or challenge answer.
    :param timeout: Seconds to wait before giving up.
    :param sleep: Sleep function; replaced in tests.
    :param clock: Monotonic clock; replaced in tests.
    :returns: The token.
    :raises RepoPloneException: On timeout, a URL not allowed, or a failure.
    """
    if not is_done_url(done_url):
        raise RepoPloneException(
            "The registry sent a login address that is not allowed."
        )
    clock = clock or time.monotonic
    deadline = clock() + timeout
    while True:
        try:
            response = client.get(done_url, headers={"cache-control": "no-cache"})
        except httpx.HTTPError as exc:
            raise RepoPloneException(
                f"Waiting for the browser approval failed: {type(exc).__name__}."
            ) from None
        if response.status_code == 200:
            return _token_of(response)
        if response.status_code != 202:
            raise RepoPloneException(
                "Unexpected answer while waiting for the browser approval: "
                f"{response.status_code}."
            )
        if clock() >= deadline:
            raise RepoPloneException("Timed out waiting for the browser approval.")
        try:
            retry = float(response.headers.get("retry-after", "1"))
        except ValueError:
            retry = 1.0
        (sleep or time.sleep)(max(retry, 1.0))


class TwoFactor:
    """Answer second-factor challenges once for all calls.

    :param client: HTTP client used to poll the done URL.
    :param open_url: Shows a URL to the user and opens it.
    :param prompt_otp: Asks the user for a code.
    :param notify: Prints a message.
    :param otp: A code to send before any challenge, if the user gave one.
    :param poll_timeout: Seconds to wait for a browser approval.
    :param sleep: Sleep function; the clock of the module when not given.
    :param remember: Keeps each code as a secret, so that no message shows it.
    """

    def __init__(
        self,
        client: httpx.Client,
        open_url: Callable[[str, str], None],
        prompt_otp: Callable[[str], str],
        notify: Callable[[str], None],
        otp: str | None = None,
        poll_timeout: float = DEFAULT_POLL_TIMEOUT,
        sleep: Callable[[float], None] | None = None,
        remember: Callable[[str], None] | None = None,
    ) -> None:
        self._client = client
        self._open_url = open_url
        self._prompt_otp = prompt_otp
        self._notify = notify
        self._otp = otp
        self._generation = 0
        self._lock = threading.Lock()
        self._poll_timeout = poll_timeout
        self._sleep = sleep
        self._remember = remember or (lambda secret: None)

    def send(self, sender: Sender) -> httpx.Response:
        """Send a request, answering second-factor challenges.

        :param sender: Sends the request with the given ``npm-otp`` value.
        :returns: The first response that is not a challenge.
        :raises RepoPloneException: If the registry keeps asking after
            :data:`MAX_CHALLENGES` answers.
        """
        for attempt in range(MAX_CHALLENGES + 1):
            with self._lock:
                otp, generation = self._otp, self._generation
            response = sender(otp)
            challenge = parse_challenge(response)
            if challenge is None:
                return response
            if attempt == MAX_CHALLENGES:
                break
            self._resolve(challenge, generation)
        raise RepoPloneException(
            "The registry did not accept the second factor. Check the code or the "
            "browser approval, and run the command again."
        )

    def _resolve(self, challenge: Challenge, generation: int) -> None:
        with self._lock:
            if self._generation != generation:
                # Another call answered while this one was in flight.
                return
            if challenge.web:
                self._notify(
                    "npm asks for two-factor authentication. Approve it in the "
                    "browser. Tick skip two-factor authentication for the next 5 "
                    "minutes so the other packages go through without asking again."
                )
                self._open_url(challenge.auth_url, "Approve at")
                otp = poll_for_token(
                    self._client,
                    challenge.done_url,
                    timeout=self._poll_timeout,
                    sleep=self._sleep,
                )
            else:
                otp = self._prompt_otp("npm one-time password (from your app)")
                if not otp:
                    raise RepoPloneException("No one-time password given.")
            self._remember(otp)
            self._otp = otp
            self._generation += 1
