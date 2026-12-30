"""The run of ``publishing latest`` on a fake registry: writes, login, revocation."""

from copy import deepcopy
from repoplone.exceptions import RepoPloneException
from repoplone.publishing import latest
from repoplone.publishing.npm import placeholder
from urllib.parse import unquote

import httpx
import json
import pytest


NAME = "@plone/form-block"
OTHER = "@plone/aurora-form-block"
TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
LOGOUT = f"/-/user/token/{TOKEN}"
PLACEHOLDER_DOC = {
    "description": placeholder.manifest(NAME, placeholder.PLACEHOLDER_VERSION, "")[
        "description"
    ]
}


class FakeRegistry:
    """A fake npm registry: packuments, dist-tag writes and the session calls.

    Every request is recorded. A tag write changes the packument at once, unless
    the package is in ``lag``: then the write is accepted but not visible.
    """

    def __init__(self, network) -> None:
        self.packuments: dict[str, dict] = {}
        self.put_status: dict[str, int] = {}
        self.put_errors: dict[str, Exception] = {}
        # Packages whose write lands before the error of ``put_errors`` is raised.
        self.lands: set[str] = set()
        self.lag: set[str] = set()
        self.read_failures: dict[str, list] = {}
        self.puts: list[tuple[str, object, str]] = []
        self.methods: list[str] = []
        self.logouts: list[str] = []
        self.login_calls = 0
        self.whoami_status = 200
        network.route(host="registry.npmjs.org").mock(side_effect=self.handle)

    def add(self, name: str, latest: str, versions: dict | None = None) -> None:
        """Put a package on the registry.

        :param name: Package name.
        :param latest: The version ``latest`` points at; empty for none.
        :param versions: Version documents; by default 1.0.0 and ``latest`` are
            listed, the version the packages of these tests have.
        """
        if versions is None:
            versions = {"1.0.0": {}, **({latest: {}} if latest else {})}
        tags = {"latest": latest} if latest else {}
        self.packuments[name] = {
            "name": name,
            "dist-tags": tags,
            "versions": versions,
        }

    def handle(self, request):
        path = unquote(request.url.path)
        method = request.method
        self.methods.append(f"{method} {path}")
        if path == "/-/whoami":
            if self.whoami_status != 200:
                return httpx.Response(self.whoami_status, json={"error": "refused"})
            return httpx.Response(200, json={"username": "maintainer"})
        if path == "/-/v1/login":
            self.login_calls += 1
            return httpx.Response(
                200,
                json={
                    "loginUrl": "https://www.npmjs.com/login?next=/sessions/1",
                    "doneUrl": "https://registry.npmjs.org/-/v1/done?sessionId=1",
                },
            )
        if path == "/-/v1/done":
            return httpx.Response(200, json={"token": TOKEN})
        if path.startswith("/-/user/token/") and method == "DELETE":
            self.logouts.append(path)
            return httpx.Response(200, json={"ok": True})
        if path.startswith("/-/package/") and "/dist-tags/latest" in path:
            name = path[len("/-/package/") :].split("/dist-tags/")[0]
            return self._put_tag(name, request)
        if method == "GET":
            return self._packument(path.lstrip("/"))
        return httpx.Response(599, json={"error": f"unexpected {method} {path}"})

    def _put_tag(self, name, request):
        body = json.loads(request.content.decode())
        self.puts.append((name, body, request.headers.get("authorization", "")))
        if name in self.put_errors and name not in self.lands:
            raise self.put_errors[name]
        status = self.put_status.get(name, 200)
        if status != 200:
            return httpx.Response(status, json={"error": "refused by the test"})
        if name not in self.lag:
            self.packuments[name]["dist-tags"]["latest"] = body
        if name in self.put_errors:
            raise self.put_errors[name]
        return httpx.Response(200, json={"ok": True})

    def _packument(self, name):
        pending = self.read_failures.get(name, [])
        if pending:
            status = pending.pop(0)
            if status != 200:
                return httpx.Response(status, json={"error": "transient"})
        data = self.packuments.get(name)
        if data is None:
            return httpx.Response(404, json={"error": "Not found"})
        return httpx.Response(200, json=deepcopy(data))


@pytest.fixture
def registry(network):
    return FakeRegistry(network)


def _package(make_package, name=NAME, version="1.0.0", **kwargs):
    package = make_package(name, **kwargs)
    package.version = version
    return package


def _run(settings_obj, ui, names=(), yes=True, dry_run=False, **kwargs):
    options = latest.Options(names=list(names), dry_run=dry_run, yes=yes)
    return latest.run(
        settings_obj,
        options,
        ui.interaction(),
        interval=kwargs.pop("interval", 0.0),
        sleep=kwargs.pop("sleep", lambda seconds: None),
    )


def _report(result, name=NAME) -> latest.Report:
    return next(r for r in result.reports if r.package.name == name)


def test_nothing_to_move_means_no_login_and_no_write(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="1.0.0")
    result = _run(settings([_package(make_package)]), ui)
    assert _report(result).state == latest.State.UNCHANGED
    assert registry.login_calls == 0
    assert registry.puts == []
    assert not result.failed
    assert "Nothing to move." in ui.text()


def test_a_missing_tag_moves_after_one_login_and_is_revoked(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    result = _run(settings([_package(make_package)]), ui)
    assert registry.login_calls == 1
    assert registry.puts == [(NAME, "1.0.0", f"Bearer {TOKEN}")]
    assert _report(result).outcome == "latest moved"
    assert registry.logouts == [LOGOUT]
    assert not result.failed


def test_the_placeholder_moves_to_the_repository_version(
    settings, make_package, registry, ui
):
    versions = {"0.0.0": PLACEHOLDER_DOC, "1.0.0-beta.1": {}}
    registry.add(NAME, latest="0.0.0", versions=versions)
    result = _run(settings([_package(make_package, version="1.0.0-beta.1")]), ui)
    assert _report(result).state == latest.State.MOVE
    assert registry.puts[0][1] == "1.0.0-beta.1"
    assert not result.failed


def test_dry_run_only_reads_and_never_logs_in(settings, make_package, registry, ui):
    registry.add(NAME, latest="")
    result = _run(settings([_package(make_package)]), ui, dry_run=True)
    assert _report(result).state == latest.State.MOVE
    assert registry.login_calls == 0
    assert registry.puts == []
    assert all(method.startswith("GET ") for method in registry.methods)
    assert "Dry run: nothing was changed." in ui.text()


def test_a_declined_question_changes_nothing(settings, make_package, registry, ui):
    registry.add(NAME, latest="")
    ui.answer = False
    result = _run(settings([_package(make_package)]), ui, yes=False)
    assert result.declined
    assert not result.failed
    assert registry.login_calls == 0
    assert registry.puts == []


def test_no_terminal_without_yes_refuses_and_changes_nothing(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    ui.interactive = False
    with pytest.raises(RepoPloneException, match="no terminal"):
        _run(settings([_package(make_package)]), ui, yes=False)
    assert registry.login_calls == 0
    assert registry.puts == []


def test_a_held_back_package_is_not_a_failure(settings, make_package, registry, ui):
    registry.add(NAME, latest="2.0.0")
    result = _run(settings([_package(make_package)]), ui)
    report = _report(result)
    assert report.state == latest.State.HELD
    assert f"--package {NAME}" in report.detail
    assert not result.failed
    assert registry.login_calls == 0


def test_the_named_package_moves_even_when_held_back(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="2.0.0")
    result = _run(settings([_package(make_package)]), ui, names=[NAME])
    assert _report(result).outcome == "latest moved"
    assert registry.puts == [(NAME, "1.0.0", f"Bearer {TOKEN}")]


def test_a_version_not_on_npm_is_an_error_without_login(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="", versions={"0.9.0": {}})
    result = _run(settings([_package(make_package, version="1.0.0")]), ui)
    report = _report(result)
    assert report.failed
    assert "1.0.0 is not on npm" in report.detail
    assert result.failed
    assert registry.login_calls == 0


def test_an_index_other_than_npm_is_skipped_without_a_request(
    settings, make_package, registry, ui
):
    package = _package(make_package, index="https://packages.example.org/")
    result = _run(settings([package]), ui)
    assert _report(result).state == latest.State.UNSUPPORTED
    assert not result.failed
    assert registry.methods == []


def test_the_first_package_goes_alone_and_writes_are_spaced(
    settings, make_package, registry, ui, fake_time
):
    registry.add(NAME, latest="")
    registry.add(OTHER, latest="")
    packages = [_package(make_package), _package(make_package, name=OTHER)]
    result = _run(settings(packages), ui, interval=2.0)
    assert [put[0] for put in registry.puts] == [NAME, OTHER]
    assert fake_time["slept"] == [2.0]
    assert not result.failed


def test_one_refused_write_does_not_stop_the_others(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.add(OTHER, latest="")
    registry.put_status[NAME] = 403
    packages = [_package(make_package), _package(make_package, name=OTHER)]
    result = _run(settings(packages), ui)
    assert _report(result).failed
    assert "refused by the test" in _report(result).detail
    assert _report(result, OTHER).outcome == "latest moved"
    assert result.failed
    assert registry.logouts == [LOGOUT]


def test_a_failed_run_still_revokes_the_token(settings, make_package, registry, ui):
    registry.add(NAME, latest="")
    registry.put_status[NAME] = 500
    result = _run(settings([_package(make_package)]), ui)
    assert result.failed
    assert registry.logouts == [LOGOUT]


def test_ctrl_c_during_a_write_still_revokes_the_token(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.put_errors[NAME] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        _run(settings([_package(make_package)]), ui)
    assert registry.logouts == [LOGOUT]


def test_a_failed_whoami_only_warns_and_the_token_is_still_revoked(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.whoami_status = 500
    result = _run(settings([_package(make_package)]), ui)
    assert "could not read the user of the login" in "\n".join(ui.warnings)
    assert _report(result).outcome == "latest moved"
    assert not result.failed
    assert registry.puts == [(NAME, "1.0.0", f"Bearer {TOKEN}")]
    assert registry.logouts == [LOGOUT]


def test_a_tag_that_is_not_visible_yet_is_not_a_failure(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.lag.add(NAME)
    result = _run(settings([_package(make_package)]), ui)
    report = _report(result)
    assert report.outcome == latest.ACCEPTED_NOT_VISIBLE
    assert not result.failed


def test_a_write_without_answer_that_landed_counts_as_moved(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.put_errors[NAME] = httpx.ConnectError("no answer")
    registry.lands.add(NAME)  # the write is stored, then the answer is lost
    result = _run(settings([_package(make_package)]), ui)
    assert _report(result).outcome == "latest moved"
    assert not result.failed


def test_a_write_without_answer_that_did_not_land_fails(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    registry.put_errors[NAME] = httpx.ConnectError("no answer")
    result = _run(settings([_package(make_package)]), ui)
    assert _report(result).failed
    assert "did not move" in _report(result).detail
    assert result.failed


def test_one_transient_read_error_is_tolerated_on_the_read_back(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="")
    # The first read is the packument before the write; the second read fails
    # once with a server error, and the retry sees the new tag.
    registry.read_failures[NAME] = [200, 500]
    result = _run(settings([_package(make_package)]), ui)
    assert _report(result).outcome == "latest moved"
    assert not result.failed


def test_a_malformed_packument_is_an_error_not_a_crash(
    settings, make_package, registry, ui
):
    registry.packuments[NAME] = {"dist-tags": [], "versions": ["1.0.0"]}
    result = _run(settings([_package(make_package)]), ui)
    assert _report(result).failed
    assert result.failed
    assert registry.login_calls == 0


def test_markup_in_registry_text_prints_as_typed(
    settings, make_package, registry, ui, capsys
):
    """Brackets in registry text reach stdout unchanged, through the real say."""
    from repoplone.publishing import _console

    registry.add(NAME, latest="[red]x")
    interaction = ui.interaction()
    interaction.say = _console.say
    options = latest.Options(names=[NAME], dry_run=True)
    latest.run(
        settings([_package(make_package)]),
        options,
        interaction,
        interval=0.0,
        sleep=lambda seconds: None,
    )
    assert "[red]x -> 1.0.0" in capsys.readouterr().out


def test_a_forced_older_move_says_what_it_does_in_plan_and_result(
    settings, make_package, registry, ui
):
    registry.add(NAME, latest="2.0.0")
    result = _run(settings([_package(make_package)]), ui, names=[NAME])
    assert _report(result).outcome == "latest moved"
    assert ui.text().count("goes back to an older version") == 2


def test_a_forced_prerelease_move_says_what_it_does_in_plan_and_result(
    settings, make_package, registry, ui
):
    versions = {"1.0.0": {}, "1.0.0-beta.1": {}}
    registry.add(NAME, latest="1.0.0", versions=versions)
    package = _package(make_package, version="1.0.0-beta.1")
    result = _run(settings([package]), ui, names=[NAME])
    assert _report(result).outcome == "latest moved"
    assert ui.text().count("replaces a stable release with a prerelease") == 2
