"""Fixtures of the publishing status: packages, provenance and a mocked network."""

from base64 import b64encode
from pathlib import Path
from repoplone import _types as t

import json
import pytest
import respx


WORKFLOW_PATH = ".github/workflows/release.yml"


@pytest.fixture
def make_package():
    """Build a repoplone package of a family, trusted unless told otherwise."""

    def func(
        name: str,
        package_type: str = "node-volto",
        mode: str = t.PUBLISH_TRUSTED,
        index: str = "",
        enabled: bool = True,
    ) -> t.Package:
        return t.Package(
            enabled=enabled,
            name=name,
            path=Path("."),
            changelog=Path("CHANGELOG.md"),
            towncrier=Path("towncrier.toml"),
            base_package="",
            code_path=Path("."),
            type=package_type,
            publishing_mode=mode,
            publishing_index=index,
        )

    return func


@pytest.fixture
def statement():
    """Encode a provenance statement the way the npm attestation carries it."""

    def func(
        repository: str = "https://github.com/plone/form-block",
        path: str = WORKFLOW_PATH,
    ) -> dict:
        return {
            "_type": "https://in-toto.io/Statement/v1",
            "predicateType": "https://slsa.dev/provenance/v1",
            "predicate": {
                "buildDefinition": {
                    "externalParameters": {
                        "workflow": {
                            "ref": "refs/tags/1.0.0",
                            "repository": repository,
                            "path": path,
                        }
                    }
                }
            },
        }

    return func


@pytest.fixture
def attestations():
    """Wrap a statement in the attestations document of the npm registry."""

    def func(statement: dict, predicate: str = "https://slsa.dev/provenance/v1"):
        payload = b64encode(json.dumps(statement).encode()).decode()
        return {
            "attestations": [
                {
                    "predicateType": predicate,
                    "bundle": {"dsseEnvelope": {"payload": payload}},
                }
            ]
        }

    return func


@pytest.fixture
def network():
    """Mock every request: an unmocked request fails the test.

    Tests that expect no request to a host do not mock that host, so a request
    to it would raise and fail the test.
    """
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


SESSION_TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry


class FakeNpm:
    """A fake npm registry for one package, answered on the registry host only.

    The state changes as the calls come: a placeholder is served at once, or
    after ``reads_until_served`` reads; a publisher can be refused, and the
    listed publishers are kept.
    """

    def __init__(self, network, name: str) -> None:
        self.name = name
        self.packument: dict | None = None
        self.held_back = False
        self.reads_until_served = 0
        self.publish_status = 201
        self.publish_refusal = ""
        self.publish_calls: list[dict] = []
        self.publish_auth: list[str] = []
        self.trust: list[dict] = []
        self.create_refusals: list[str] = []
        self.create_calls = 0
        self.delete_calls: list[str] = []
        self.logouts: list[str] = []
        self.logout_status = 200
        self.logout_error: Exception | None = None
        self.login_calls = 0
        self.routes: list[str] = []
        self.requests: list[str] = []
        self._next_id = 1
        self.auth_headers: list[str] = []
        self.provenance: dict = {"attestations": []}
        self.read_status = 200
        self.serve_on_refusal = False
        self.redirect_trust = False
        self.login_url = "https://www.npmjs.com/login?next=/sessions/1"
        # Injected failures, for the transient and malformed-answer rules.
        self.whoami_status = 200
        self.whoami_body: bytes | None = None
        self.whoami_raises: BaseException | None = None
        self.login_body: bytes | None = None
        self.trust_body: bytes | None = None
        self.read_errors: list[int] = []
        self.create_status = 400
        self.create_error: BaseException | None = None
        self.hold_on_refusal = False
        self.publish_error: BaseException | None = None
        network.route(host="registry.npmjs.org").mock(side_effect=self.handle)

    def serve(self, version: str = "0.0.0", trusted: bool = False) -> None:
        """Put a served version on the registry, as npm does after a placeholder.

        :param version: The version served.
        :param trusted: Whether the version was published by a trusted publisher
            and has provenance, so the status check finds it.
        """
        document: dict = {"version": version}
        if trusted:
            document["_npmUser"] = {
                "name": "GitHub Actions",
                "trustedPublisher": {"id": "github"},
            }
            document["dist"] = {
                "attestations": {
                    "url": (
                        "https://registry.npmjs.org/-/npm/v1/attestations/"
                        f"{self.name}@{version}"
                    )
                }
            }
        self.packument = {
            "name": self.name,
            "dist-tags": {"latest": version},
            "versions": {version: document},
            "time": {
                "created": "2026-01-01T00:00:00Z",
                version: "2026-12-30T10:00:00Z",
            },
        }

    def hold(self) -> None:
        """Put npm's temporary first version on the registry, as npm does."""
        self.packument = {
            "name": self.name,
            "dist-tags": {},
            "versions": {"0.0.0-stage": {"version": "0.0.0-stage"}},
            "time": {"created": "2026-12-30T10:00:00Z"},
        }
        self.held_back = True

    def add_publisher(self, config: dict) -> dict:
        """List a trusted publisher, as the registry has it."""
        listed = {"id": str(self._next_id), **config}
        self._next_id += 1
        self.trust.append(listed)
        return listed

    def _path(self, request) -> str:
        return request.url.path

    def handle(self, request):
        import httpx

        path, method = self._path(request), request.method
        self.requests.append(f"{method} {path}")
        self.auth_headers.append(request.headers.get("authorization", ""))
        base = f"/{self.name}"
        if method == "GET" and path == base:
            return self._read()
        if method == "PUT" and path == base:
            return self._publish(request)
        if method == "GET" and path.startswith("/-/npm/v1/attestations/"):
            return httpx.Response(200, json=self.provenance)
        if path.startswith("/-/whoami") or path.startswith("/-/v1/"):
            return self._session(path, method)
        if path.startswith("/-/user/token/") and method == "DELETE":
            return self._logout(path)
        return self._trust(request, method, path)

    def _session(self, path, method):
        """Answer the user check, the web login and its approval."""
        import httpx

        if path == "/-/whoami" and method == "GET":
            if self.whoami_raises is not None:
                raise self.whoami_raises
            if self.whoami_body is not None:
                return httpx.Response(200, content=self.whoami_body)
            if self.whoami_status != 200:
                return httpx.Response(self.whoami_status, json={"error": "no"})
            return httpx.Response(200, json={"username": "maintainer"})
        if path == "/-/v1/login" and method == "POST":
            self.login_calls += 1
            if self.login_body is not None:
                return httpx.Response(200, content=self.login_body)
            return httpx.Response(
                200,
                json={
                    "loginUrl": self.login_url,
                    "doneUrl": "https://registry.npmjs.org/-/v1/done?sessionId=1",
                },
            )
        if path == "/-/v1/done" and method == "GET":
            return httpx.Response(200, json={"token": SESSION_TOKEN})
        return httpx.Response(599, json={"error": f"unexpected {method} {path}"})

    def _read(self):
        import httpx

        if self.read_errors and self.held_back:
            return httpx.Response(self.read_errors.pop(0), json={"error": "busy"})
        if self.read_status != 200:
            return httpx.Response(self.read_status, json={"error": "broken"})
        if self.packument is None:
            return httpx.Response(404, json={"error": "Not found"})
        if self.reads_until_served and self.held_back:
            self.reads_until_served -= 1
            if self.reads_until_served == 0:
                self.serve()
                self.held_back = False
        return httpx.Response(200, json=self.packument)

    def _publish(self, request):
        import httpx

        document = json_of(request)
        self.publish_calls.append(document)
        if self.publish_error is not None:
            raise self.publish_error
        self.publish_auth.append(request.headers.get("authorization", ""))
        if self.publish_refusal:
            if self.hold_on_refusal:
                self.hold()
            if self.serve_on_refusal:
                self.serve("0.0.0")
            return httpx.Response(
                self.publish_status, json={"error": self.publish_refusal}
            )
        version = next(iter(document["versions"]))
        if self.held_back_on_publish:
            self.hold()
            self.held_back = True
        else:
            self.serve(version)
        return httpx.Response(201, json={"ok": True})

    held_back_on_publish = False

    def _logout(self, path):
        import httpx

        self.logouts.append(path)
        if self.logout_error is not None:
            raise self.logout_error
        return httpx.Response(self.logout_status, json={"ok": True})

    def _trust(self, request, method, path):
        import httpx

        base = f"/-/package/{self.name}/trust"
        if self.redirect_trust and path.startswith(f"/-/package/{self.name}/"):
            return httpx.Response(
                307, headers={"location": "https://evil.example/trust"}
            )
        if path == base and method == "GET":
            if self.trust_body is not None:
                return httpx.Response(200, content=self.trust_body)
            return httpx.Response(200, json=list(self.trust))
        if path == base and method == "POST":
            self.create_calls += 1
            if self.create_error is not None:
                raise self.create_error
            if self.create_refusals:
                message = self.create_refusals.pop(0)
                return httpx.Response(self.create_status, json={"error": message})
            config = json_of(request)[0]
            self.add_publisher(config)
            return httpx.Response(200, json=self.trust[-1])
        if path.startswith(base + "/") and method == "DELETE":
            config_id = path.rsplit("/", 1)[-1]
            self.delete_calls.append(config_id)
            self.trust = [c for c in self.trust if c["id"] != config_id]
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(599, json={"error": f"unexpected {method} {path}"})


def json_of(request):
    """Return the JSON body of a request."""
    import json as jsonlib

    return jsonlib.loads(request.content.decode())


@pytest.fixture
def make_npm(network):
    """Build the fake npm registry of one package."""

    def func(name: str = "@plone/form-block") -> FakeNpm:
        return FakeNpm(network, name)

    return func


class FakeUI:
    """The user interface of a run: records what was said and asked."""

    def __init__(self, interactive: bool = True, answer: bool = True) -> None:
        self.lines: list[str] = []
        self.warnings: list[str] = []
        self.questions: list[str] = []
        self.opened: list[str] = []
        self.interactive = interactive
        self.answer = answer

    def confirm(self, message: str) -> bool:
        self.questions.append(message)
        return self.answer

    def prompt_otp(self, message: str) -> str:
        self.questions.append(message)
        return "123456"

    def open_url(self, url: str, label: str = "") -> None:
        self.opened.append(url)

    def _say(self, message: str) -> None:
        # Plain text, as the real output: brackets in it are not markup.
        self.lines.append(message)

    def interaction(self):
        from repoplone.publishing.setup import Interaction

        return Interaction(
            say=self._say,
            warn=self.warnings.append,
            confirm=self.confirm,
            prompt_otp=self.prompt_otp,
            open_url=self.open_url,
            interactive=self.interactive,
        )

    def text(self) -> str:
        return "\n".join(self.lines + self.warnings)


@pytest.fixture
def ui():
    return FakeUI()


@pytest.fixture
def fake_time(monkeypatch):
    """Replace the clock: sleeping moves the time on without waiting."""
    import time

    state = {"now": 0.0, "slept": []}

    def sleep(seconds: float) -> None:
        state["slept"].append(seconds)
        state["now"] += seconds

    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(time, "monotonic", lambda: state["now"])
    return state


@pytest.fixture
def settings(make_package):
    """Repository settings with the packages of a test, trusted by default."""
    from types import SimpleNamespace

    def func(packages, remote_origin: str = "git@github.com:plone/form-block.git"):
        return SimpleNamespace(
            packages=packages, root_path=".", remote_origin=remote_origin
        )

    return func
