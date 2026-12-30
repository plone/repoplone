"""Calls to the npm registry that log in, publish or change a trusted publisher.

Endpoints, as the npm CLI uses them:

- ``PUT /{name}``: publish a version (the placeholder, here).
- ``PUT /-/package/{name}/dist-tags/{tag}``: point a dist-tag at a version.
- ``GET|POST /-/package/{name}/trust``: list or add trusted publishers.
- ``DELETE /-/package/{name}/trust/{id}``: revoke one.
- ``POST /-/v1/login``: start a web login.
- ``GET /-/whoami``: the user of a token.
- ``DELETE /-/user/token/{token}``: revoke a session token.

Redirects are not followed: a redirect would send the credentials to another
host. No error message carries a token. The revocation puts the token in the
path, so its transport errors are reported by class name only.
"""

from collections.abc import Callable
from repoplone import __version__
from repoplone.exceptions import RepoPloneException
from repoplone.publishing.npm import auth
from repoplone.publishing.npm.registry import error_message
from repoplone.publishing.npm.registry import escape
from typing import Any
from urllib.parse import quote

import httpx


DEFAULT_REGISTRY = "https://registry.npmjs.org"
LOGIN_TIMEOUT = 600.0
PERMISSION_PUBLISH = "createPackage"
REDACTED = "[redacted]"


class NpmRefusal(RepoPloneException):
    """npm answered a request with an error status.

    :param message: What failed, for people.
    :param status: The HTTP status npm answered with.
    """

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def make_client(registry: str = DEFAULT_REGISTRY) -> httpx.Client:
    """Create the HTTP client that writes to the registry.

    :param registry: Registry URL.
    :returns: A client with the registry as base URL, without redirects.
    """
    return httpx.Client(
        base_url=registry.rstrip("/") + "/",
        headers={
            "user-agent": f"repoplone/{__version__}",
            "accept": "application/json",
        },
        timeout=httpx.Timeout(60.0, connect=15.0),
        follow_redirects=False,
    )


def _unexpected(what: str) -> RepoPloneException:
    """Return the error of an answer that is not the expected document.

    :param what: What the answer was for.
    :returns: The exception to raise.
    """
    return RepoPloneException(f"npm answered {what} with an unexpected document.")


def _json_object(response: httpx.Response, what: str) -> dict[str, Any]:
    """Return the body of a response, which must be a JSON object.

    :param response: A registry response.
    :param what: What the answer was for, for the message.
    :returns: The object.
    :raises RepoPloneException: When the body is not a JSON object.
    """
    try:
        body = response.json()
    except ValueError:
        raise _unexpected(what) from None
    if not isinstance(body, dict):
        raise _unexpected(what)
    return body


def _json_publishers(response: httpx.Response, what: str) -> list[dict[str, Any]]:
    """Return the trusted publishers of a list answer.

    npm answers with a list, or with one configuration object: the npm CLI
    takes both. A configuration is an object with a type and an id or claims.
    Any other answer is an error, never an empty list: an empty list would read
    as "no publisher" and add one.

    :param response: The answer of the trust endpoint.
    :param what: What the answer was for, for the message.
    :returns: The publishers.
    :raises RepoPloneException: When the body has another shape.
    """
    try:
        body = response.json()
    except ValueError:
        if not response.content.strip():
            return []
        raise _unexpected(what) from None
    if body is None:
        return []
    if isinstance(body, dict) and "type" in body and ("id" in body or "claims" in body):
        return [body]
    if not isinstance(body, list) or not all(isinstance(i, dict) for i in body):
        raise _unexpected(what)
    return body


class Writer:
    """Log in and change packages on the npm registry.

    The two-factor answers are made here, so that every one-time code is kept as
    a secret too.

    :param client: HTTP client from :func:`make_client`.
    :param open_url: Shows a URL to the user and opens it.
    :param prompt_otp: Asks the user for a code from an authenticator app.
    :param notify: Prints a message.
    """

    def __init__(
        self,
        client: httpx.Client,
        open_url: Callable[[str, str], None],
        prompt_otp: Callable[[str], str],
        notify: Callable[[str], None],
    ) -> None:
        self.client = client
        self._secrets: list[str] = []
        self.two_factor = auth.TwoFactor(
            client,
            open_url=open_url,
            prompt_otp=prompt_otp,
            notify=notify,
            remember=self.remember,
        )

    def remember(self, secret: str) -> None:
        """Keep a token or a code so that no message shows it.

        :param secret: A token or a one-time code.
        """
        if secret:
            self._secrets.append(secret)

    def scrub(self, text: str) -> str:
        """Replace every known secret in a text.

        :param text: Any text that may be shown.
        :returns: The text without the secrets.
        """
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        return text

    def _refuse(self, message: str, response: httpx.Response) -> NpmRefusal:
        """Build the error of a refused request.

        :param message: What failed, for people.
        :param response: The refused response.
        :returns: The exception to raise.
        """
        return NpmRefusal(
            self.scrub(f"{message}: {error_message(response)}"), response.status_code
        )

    def _transport(self, exc: httpx.HTTPError) -> RepoPloneException:
        """Build the error of a request that could not be sent or answered.

        :param exc: The transport error; only its class is shown.
        :returns: The exception to raise.
        """
        return RepoPloneException(f"The request to npm failed: {type(exc).__name__}.")

    def _request(
        self,
        method: str,
        path: str,
        token: str,
        command: str,
        json: Any = None,
    ) -> httpx.Response:
        """Send an authenticated call, answering a second-factor challenge.

        :param method: HTTP method.
        :param path: Path under the registry.
        :param token: Token of the call.
        :param command: The ``npm-command`` header.
        :param json: Body, when there is one.
        :returns: The final response.
        :raises RepoPloneException: On a transport failure.
        """
        headers = {"authorization": f"Bearer {token}", "npm-command": command}

        def sender(otp: str | None) -> httpx.Response:
            request_headers = dict(headers)
            if otp:
                request_headers["npm-otp"] = otp
            return self.client.request(method, path, headers=request_headers, json=json)

        try:
            return self.two_factor.send(sender)
        except httpx.HTTPError as exc:
            raise self._transport(exc) from None

    def publish(self, name: str, document: dict[str, Any], token: str) -> None:
        """Publish a version of a package.

        npm may answer 202: it accepted the version but does not serve it yet.

        :param name: Package name.
        :param document: The publish document.
        :param token: Token allowed to publish.
        :raises RepoPloneException: If npm refuses.
        """
        response = self._request("PUT", escape(name), token, "publish", json=document)
        if response.status_code not in (200, 201, 202):
            raise self._refuse(f"Publishing {name} failed", response)

    def trust_list(self, name: str, token: str) -> list[dict[str, Any]]:
        """Return the trusted publishers of a package.

        :param name: Package name.
        :param token: Session token of a maintainer.
        :returns: The configurations; empty when there is none.
        :raises RepoPloneException: If npm refuses or answers another document.
        """
        response = self._request(
            "GET", f"-/package/{escape(name)}/trust", token, "trust"
        )
        if response.status_code == 404:
            return []
        if response.status_code != 200:
            raise self._refuse(
                f"Reading the trusted publishers of {name} failed", response
            )
        return _json_publishers(response, f"the trusted publishers of {name}")

    def trust_create(self, name: str, config: dict[str, Any], token: str) -> None:
        """Add a trusted publisher to a package.

        :param name: Package name.
        :param config: Configuration from the provider.
        :param token: Session token of a maintainer.
        :raises RepoPloneException: If npm refuses.
        """
        response = self._request(
            "POST", f"-/package/{escape(name)}/trust", token, "trust", json=[config]
        )
        if response.status_code not in (200, 201):
            raise self._refuse(
                f"Adding the trusted publisher to {name} failed", response
            )

    def trust_delete(self, name: str, config_id: str, token: str) -> None:
        """Revoke a trusted publisher of a package.

        :param name: Package name.
        :param config_id: Id of the configuration; never empty.
        :param token: Session token of a maintainer.
        :raises RepoPloneException: If npm refuses.
        """
        path = f"-/package/{escape(name)}/trust/{quote(config_id, safe='')}"
        response = self._request("DELETE", path, token, "trust")
        if response.status_code not in (200, 202, 204):
            raise self._refuse(
                f"Revoking a trusted publisher of {name} failed", response
            )

    def whoami(self, token: str) -> str:
        """Return the user a token belongs to.

        :param token: A registry token.
        :returns: The username.
        :raises RepoPloneException: If the token is refused or the answer is odd.
        """
        try:
            response = self.client.get(
                "-/whoami", headers={"authorization": f"Bearer {token}"}
            )
        except httpx.HTTPError as exc:
            raise self._transport(exc) from None
        if response.status_code != 200:
            raise self._refuse("The token was refused", response)
        user = _json_object(response, "the user of the token").get("username")
        if not isinstance(user, str) or not user:
            raise _unexpected("the user of the token")
        return user

    def login_web(
        self,
        open_url: Callable[[str, str], None],
        timeout: float = LOGIN_TIMEOUT,
        sleep: Callable[[float], None] | None = None,
    ) -> str:
        """Log in through the browser, as ``npm login --auth-type=web`` does.

        The token stays in memory: nothing is written to ``~/.npmrc``.

        :param open_url: Shows the login URL and opens it.
        :param timeout: Seconds to wait for the login.
        :param sleep: Sleep function; replaced in tests.
        :returns: A session token.
        :raises RepoPloneException: If the login is not offered or fails.
        """
        try:
            response = self.client.post(
                "-/v1/login",
                json={},
                headers={"npm-auth-type": "web", "npm-command": "login"},
            )
        except httpx.HTTPError as exc:
            raise self._transport(exc) from None
        if response.status_code != 200:
            raise self._refuse("Web login is not available", response)
        body = _json_object(response, "the web login")
        login_url, done_url = body.get("loginUrl"), body.get("doneUrl")
        if not (login_url and done_url):
            raise RepoPloneException("The registry did not send a login address.")
        if not (auth.is_login_url(str(login_url)) and auth.is_done_url(str(done_url))):
            raise RepoPloneException(
                "The registry sent a login address that is not allowed."
            )
        open_url(str(login_url), "Log in to npm at")
        kwargs: dict[str, Any] = {"timeout": timeout}
        if sleep is not None:
            kwargs["sleep"] = sleep
        token = auth.poll_for_token(self.client, str(done_url), **kwargs)
        self.remember(token)
        return token

    def logout(self, token: str) -> None:
        """Revoke a session token.

        The token is in the path of this call, so no error shows the path.

        :param token: The token to revoke.
        :raises RepoPloneException: If npm refuses or cannot be reached.
        """
        path = f"-/user/token/{quote(token, safe='')}"
        try:
            response = self.client.delete(
                path,
                headers={"authorization": f"Bearer {token}", "npm-command": "logout"},
            )
        except httpx.HTTPError as exc:
            raise RepoPloneException(
                f"Revoking the session token failed: {type(exc).__name__}."
            ) from None
        if response.status_code not in (200, 204):
            raise RepoPloneException(
                f"Revoking the session token failed with status {response.status_code}."
            )

    def set_dist_tag(self, name: str, tag: str, version: str, token: str) -> None:
        """Point a dist-tag of a package at a published version.

        A refusal by npm raises :class:`RepoPloneException`. A request that got
        no answer raises ``httpx.HTTPError`` unchanged: the caller reads the tag
        back, because the write may still have landed.

        :param name: Package name.
        :param tag: The tag, such as ``latest``.
        :param version: A version that is on the registry.
        :param token: Token allowed to publish.
        :raises RepoPloneException: If npm refuses or the second factor fails.
        :raises httpx.HTTPError: If the request got no answer.
        """
        path = f"-/package/{escape(name)}/dist-tags/{quote(tag, safe='')}"
        headers = {"authorization": f"Bearer {token}", "npm-command": "dist-tag"}

        def sender(otp: str | None) -> httpx.Response:
            request_headers = dict(headers)
            if otp:
                request_headers["npm-otp"] = otp
            return self.client.request(
                "PUT", path, headers=request_headers, json=version
            )

        response = self.two_factor.send(sender)
        if response.status_code not in (200, 201, 204):
            raise self._refuse(f"Setting {tag} of {name} to {version} failed", response)
