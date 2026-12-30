"""Register the release workflow as the trusted publisher of the packages.

The plan is the status check of :mod:`repoplone.publishing.status`, and
nothing changes until the plan is confirmed. npm has an API for trusted
publishers: a package that is not on npm yet gets a placeholder release first,
because npm only accepts a publisher for a package that exists. PyPI has no
such API, so its values and pages are printed.

Credentials go to the npm registry only. The session token is kept in memory
and revoked at the end of the run, also after Ctrl+C.

The output is plain text: names, URLs, and registry messages are never read as
rich markup.
"""

from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from enum import StrEnum
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException
from repoplone.publishing import _actions as actions
from repoplone.publishing import pypi
from repoplone.publishing import status
from repoplone.publishing._provider import Provider
from repoplone.publishing._types import State
from repoplone.publishing._types import Target
from repoplone.publishing.npm import placeholder
from repoplone.publishing.npm import registry as npm
from repoplone.publishing.npm import writer as npm_writer
from typing import Any
from urllib.parse import quote
from urllib.parse import urlsplit

import httpx
import time


PLACEHOLDER_VERSION = placeholder.PLACEHOLDER_VERSION
# npm scans a new package before serving it: about 5 minutes, 15 or more at peak.
WAIT_TIMEOUT = 1200.0
WAIT_EVERY = 5.0
# npm's advice: space the trust writes by a couple of seconds.
WRITE_INTERVAL = 2.0
PERMISSIONS = ["createPackage"]
ACCESS_PAGE_HINT = "your npm account settings, under Access Tokens"
# Statuses of a refusal that cannot be the limit on publishers.
NOT_A_LIMIT = (401, 403, 404, 408, 429)


class Action(StrEnum):
    """What the run does with a package."""

    NOTHING = "nothing"
    PUBLISH = "publish placeholder, add publisher"
    WAIT = "wait for npm, add publisher"
    ADD = "add publisher"
    REPLACE = "replace publishers"
    GUIDE = "enter values on PyPI"
    SKIP = "skipped"


TRUST_ACTIONS = (Action.PUBLISH, Action.WAIT, Action.ADD, Action.REPLACE)


@dataclass
class Interaction:
    """How the run talks to the user. Tests pass fakes.

    :param say: Prints a line of progress or a result, as plain text.
    :param warn: Prints a warning.
    :param confirm: Asks a yes or no question.
    :param prompt_otp: Asks for a one-time password.
    :param open_url: Shows a URL and opens it when it is https.
    :param interactive: Whether a person can answer the questions.
    """

    say: Callable[[str], None]
    warn: Callable[[str], None]
    confirm: Callable[[str], bool]
    prompt_otp: Callable[[str], str]
    open_url: Callable[[str, str], None]
    interactive: bool


@dataclass
class Options:
    """The options of the command.

    :param names: Packages to set up; empty for every trusted package.
    :param families: ``node``, ``python``; empty for both.
    :param repository: ``owner/repo``, or ``None`` for the origin remote.
    :param workflow: Workflow file name, or ``None`` for the default.
    :param environment: Environment name; ``None`` for the default.
    :param replace: Replace the publishers that are listed already.
    :param organization: PyPI organization that owns pending publishers.
    :param open_pages: Open the PyPI pages in the browser.
    :param dry_run: Stop after the plan.
    :param yes: Do not ask before changing anything.
    :param publish_token: Token that only publishes placeholders.
    """

    names: list[str] = field(default_factory=list)
    families: list[str] = field(default_factory=list)
    repository: str | None = None
    workflow: str | None = None
    environment: str | None = None
    replace: bool = False
    organization: str = ""
    open_pages: bool = False
    dry_run: bool = False
    yes: bool = False
    publish_token: str | None = None


@dataclass
class Item:
    """The plan and the outcome of one package.

    :param package: The package.
    :param index: Registry index of the package.
    :param state: What the registry said, or ``processing``.
    :param action: What the run does with it.
    :param detail: A short explanation for people.
    :param outcome: What happened, once the run ran.
    :param failed: Whether the package counts as failed (exit code 1).
    :param added: Whether a trusted publisher was added or replaced.
    :param ready: Whether npm serves the package, so a publisher can be added.
    :param last_error: The last error of the wait, shown when the wait ends.
    """

    package: t.Package
    index: str
    state: State
    action: Action = Action.NOTHING
    detail: str = ""
    outcome: str = ""
    failed: bool = False
    added: bool = False
    ready: bool = True
    last_error: str = ""

    @property
    def registry(self) -> str:
        """Return the registry name for tables.

        :returns: ``npm`` or ``PyPI``.
        """
        return "npm" if self.package.family == t.FAMILY_NODE else "PyPI"

    def fail(self, message: str) -> None:
        """Mark the package as failed, with the message.

        :param message: The explanation.
        """
        self.failed = True
        self.outcome = "failed"
        self.detail = message


@dataclass
class Result:
    """What a run returns.

    :param items: One item per package.
    :param declined: The user answered no; nothing was changed.
    """

    items: list[Item]
    declined: bool = False

    @property
    def failed(self) -> bool:
        """Return whether a package failed.

        :returns: ``True`` when any item failed.
        """
        return any(item.failed for item in self.items)


class Interval:
    """Space the trust writes by a fixed number of seconds.

    :param seconds: Seconds between two writes.
    """

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self._written = False

    def wait(self) -> None:
        """Sleep before a write, except the first one."""
        if self._written:
            time.sleep(self.seconds)
        self._written = True


class Session:
    """The npm login session: opened on first use, revoked at the end.

    The token is stored as soon as the login gives it, so that the revocation
    also happens when a later step fails or the run is interrupted.

    :param login: Logs in; it calls the function it is given with the token.
    :param logout: Revokes a token.
    """

    def __init__(
        self,
        login: Callable[[Callable[[str], None]], None],
        logout: Callable[[str], None],
    ) -> None:
        self._login = login
        self._logout = logout
        self._token: str | None = None

    def keep(self, token: str) -> None:
        """Keep the token, so that the run revokes it at the end.

        :param token: The session token.
        """
        self._token = token

    def token(self) -> str:
        """Return the session token, logging in on the first call.

        :returns: The token.
        :raises RepoPloneException: When the login gave no token.
        """
        if self._token is None:
            self._login(self.keep)
        if self._token is None:
            raise RepoPloneException("The login gave no token.")
        return self._token

    def close(self) -> None:
        """Revoke the token, also when the revocation fails."""
        if self._token is None:
            return
        token, self._token = self._token, None
        self._logout(token)


def _has_version(packument: dict[str, Any], version: str) -> bool:
    """Return whether the packument lists the version.

    :param packument: The packument.
    :param version: The version.
    :returns: ``True`` when it is listed.
    """
    return version in (packument.get("versions") or {})


def _served(packument: dict[str, Any] | None) -> bool:
    """Return whether npm serves a version of the package, other than its stage.

    :param packument: The packument, or ``None`` when the package is not on npm.
    :returns: ``True`` when any version other than ``0.0.0-stage`` is listed.
    """
    if packument is None:
        return False
    versions = packument.get("versions") or {}
    return any(version != npm.STAGE_VERSION for version in versions)


def _held_back(packument: dict[str, Any] | None) -> bool:
    """Return whether npm holds back the first version of the package.

    npm lists ``0.0.0-stage`` while it processes a first release, and nothing
    else. Such a package is being processed: it must not be published again.

    :param packument: The packument, or ``None``.
    :returns: ``True`` when ``0.0.0-stage`` is the only version listed.
    """
    return (
        packument is not None
        and _has_version(packument, npm.STAGE_VERSION)
        and (not _served(packument))
    )


def _web_index(index: str) -> str:
    """Return the PyPI web address that serves the pages of a project.

    The upload address has no project pages: the web site is used instead.

    :param index: The index of the package.
    :returns: The https address of the web site.
    """
    host = (urlsplit(index).hostname or "").lower()
    return "https://pypi.org" if host == "upload.pypi.org" else index.rstrip("/")


def _action(family: str, state: State, replace: bool) -> Action:
    """Return what the run does with a package in a state.

    :param family: ``node`` or ``python``.
    :param state: The state of the package.
    :param replace: Whether ``--replace`` was given.
    :returns: The action.
    """
    if state in (State.ERROR, State.UNSUPPORTED):
        return Action.SKIP
    if family == t.FAMILY_PYTHON:
        if state == State.OK:
            return Action.NOTHING
        return Action.GUIDE
    if state == State.OK:
        return Action.REPLACE if replace else Action.NOTHING
    if state == State.MISSING:
        return Action.PUBLISH
    if state == State.PROCESSING:
        return Action.WAIT
    return Action.REPLACE if replace else Action.ADD


def _npm_state(report: status.Report, client: Any) -> tuple[State, str]:
    """Return the state of an npm package, noticing a held-back first version.

    :param report: The status report of the package.
    :param client: npm client.
    :returns: The state and its detail. ``processing`` for a package npm holds
        back; ``error`` with the error when the second read fails.
    """
    if report.state != State.MISSING:
        return report.state, report.detail
    try:
        packument = npm.packument(client, report.package.name)
    except (httpx.HTTPError, ValueError) as exc:
        return State.ERROR, f"Could not read the package again: {exc}"
    if _held_back(packument):
        return State.PROCESSING, "npm holds back its first version"
    return State.MISSING, report.detail


def _target(
    settings: t.RepositorySettings, options: Options, provider: Provider
) -> Target:
    """Return the workflow that will publish, from the options and the remote.

    :param settings: Repository settings.
    :param options: The options of the command.
    :param provider: The publishing provider.
    :returns: The target.
    """
    environment = (
        provider.default_environment
        if options.environment is None
        else options.environment
    )
    return Target(
        repository=status._repository(options.repository, settings.remote_origin),
        workflow=actions.validate_workflow(
            options.workflow or provider.default_workflow
        ),
        environment=environment,
    )


def _select(settings: t.RepositorySettings, options: Options) -> list[t.Package]:
    """Return the packages to set up, as the status check selects them.

    :param settings: Repository settings.
    :param options: The options of the command.
    :returns: The packages.
    :raises RepoPloneException: When nothing is selected.
    """
    chosen = [
        package
        for package in status.select(settings.packages, options.names)
        if not options.families or package.family in options.families
    ]
    if not chosen:
        raise RepoPloneException(
            'No package with mode = "trusted" in repository.toml matches the options.'
        )
    return chosen


def inspect(
    settings: t.RepositorySettings,
    options: Options,
    provider: Provider,
    npm_client: Any,
    pypi_client: Any,
) -> tuple[list[Item], Target]:
    """Find out what each package needs.

    :param settings: Repository settings.
    :param options: The options of the command.
    :param provider: The publishing provider.
    :param npm_client: npm read client.
    :param pypi_client: PyPI client.
    :returns: One item per package, and the target.
    """
    target = _target(settings, options, provider)
    items: list[Item] = []
    for package in _select(settings, options):
        report = status._check_one(package, target, provider, npm_client, pypi_client)
        state, detail = report.state, report.detail
        if package.family == t.FAMILY_NODE:
            state, detail = _npm_state(report, npm_client)
        item = Item(package, report.index, state, detail=detail)
        item.action = _action(package.family, state, options.replace)
        item.failed = state == State.ERROR
        item.ready = state not in (State.MISSING, State.PROCESSING)
        items.append(item)
    return items, target


def _pypi_guide(
    item: Item, target: Target, provider: Provider, organization: str
) -> tuple[str, list[tuple[str, str]]]:
    """Return the page and the form values of a PyPI package.

    :param item: The item, from :func:`inspect`.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param organization: PyPI organization that owns pending publishers.
    :returns: The URL and the label and value of each field.
    """
    index = _web_index(item.index)
    fields = provider.pypi_form(target)
    name = item.package.name
    if item.state != State.MISSING:
        return provider.pypi_project_page(index, name, target), fields
    if organization:
        page = f"{index}/manage/organization/{quote(organization, safe='')}/publishing/"
    else:
        page = f"{index}/manage/account/publishing/"
    return page, [("PyPI Project Name", name), *fields]


def _show_plan(ui: Interaction, items: list[Item]) -> None:
    """Print the plan.

    :param ui: The interaction.
    :param items: One item per package.
    """
    ui.say("Plan")
    for item in items:
        ui.say(
            f"  {item.package.name} ({item.registry}): {item.state}, "
            f"{item.action}. {item.detail}".rstrip()
        )


def _publish_one(
    item: Item,
    writer: npm_writer.Writer,
    target: Target,
    provider: Provider,
    token: str,
    label: str,
    ui: Interaction,
) -> None:
    """Publish the placeholder of a package that npm does not know yet.

    A version that npm refuses because it exists already counts as published,
    and so does a package whose stage is the only version listed. The package
    then waits. Any other refusal fails the package, and says that nothing
    was changed.

    :param item: The item.
    :param writer: npm writer.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param token: Token allowed to publish.
    :param label: What the token is, for the message: ``NPM_TOKEN`` or the login.
    :param ui: The interaction.
    """
    name = item.package.name
    ui.say(f"Publishing the placeholder {name}@{PLACEHOLDER_VERSION}...")
    document = placeholder.publish_document(
        name, target, provider, npm_writer.DEFAULT_REGISTRY
    )
    try:
        writer.publish(name, document, token)
    except RepoPloneException as exc:
        listed = npm.packument(writer.client, name) or {}
        published = _has_version(listed, PLACEHOLDER_VERSION) or _has_version(
            listed, npm.STAGE_VERSION
        )
        if not published:
            if isinstance(exc, npm_writer.NpmRefusal):
                item.fail(
                    f"npm refused the placeholder with {label}: {exc.message} "
                    "Nothing was changed for this package."
                )
            else:
                item.fail(
                    "It is not known whether npm accepted the placeholder with "
                    f"{label}: {exc.message} Running the command again is safe: "
                    "it waits when npm already has the placeholder."
                )
            return
    item.ready = False


def _publish_phase(
    items: list[Item],
    writer: npm_writer.Writer,
    session: Session,
    target: Target,
    provider: Provider,
    options: Options,
    ui: Interaction,
) -> None:
    """Publish the placeholders, one package after the other.

    :param items: One item per package.
    :param writer: npm writer.
    :param session: The login session.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param options: The options of the command.
    :param ui: The interaction.
    """
    todo = [i for i in items if i.action == Action.PUBLISH]
    for item in todo:
        try:
            if options.publish_token:
                _publish_one(
                    item,
                    writer,
                    target,
                    provider,
                    options.publish_token,
                    "NPM_TOKEN",
                    ui,
                )
            else:
                _publish_one(
                    item,
                    writer,
                    target,
                    provider,
                    session.token(),
                    "your npm login",
                    ui,
                )
        except (RepoPloneException, httpx.HTTPError, ValueError) as exc:
            item.fail(str(exc))


def _wait_phase(items: list[Item], writer: npm_writer.Writer, ui: Interaction) -> None:
    """Wait until npm serves the packages that are published or held back.

    Nothing is published again while the wait runs. A transient error does not
    end the wait: it is kept as the last error, and shown when the wait ends
    without a version.

    :param items: One item per package.
    :param writer: npm writer.
    :param ui: The interaction.
    """
    pending = [
        i
        for i in items
        if i.action in (Action.PUBLISH, Action.WAIT) and not i.failed and not i.ready
    ]
    if not pending:
        return
    ui.say(
        "npm scans new packages before serving them: this usually takes about 5 "
        "minutes, sometimes 15 or more."
    )
    deadline = time.monotonic() + WAIT_TIMEOUT
    while pending:
        for item in list(pending):
            _poll_item(item, writer, ui, pending)
        if not pending:
            return
        if time.monotonic() >= deadline:
            for item in pending:
                item.fail(
                    "npm did not serve the first version in time. Nothing is lost: "
                    "run the command again later. If npm asks you to approve the "
                    "package first, approve it on npmjs.com. Last error: "
                    f"{item.last_error or 'none'}."
                )
            return
        time.sleep(WAIT_EVERY)


def _poll_item(
    item: Item, writer: npm_writer.Writer, ui: Interaction, pending: list[Item]
) -> None:
    """Check once whether npm serves an item, and move it out of the wait when so.

    An error keeps the item waiting: it is recorded as the last error.

    :param item: The item.
    :param writer: npm writer.
    :param ui: The interaction.
    :param pending: The items still waited for; the item is removed when done.
    """
    try:
        ready = _served(npm.packument(writer.client, item.package.name))
    except (RepoPloneException, httpx.HTTPError, ValueError) as exc:
        item.last_error = str(exc)
        return
    if ready:
        item.ready = True
        pending.remove(item)
        ui.say(f"  {item.package.name}: served by npm")


def _label(item: Item, text: str) -> str:
    """Return the outcome text, with the placeholder when one was published.

    :param item: The item.
    :param text: The outcome without the placeholder.
    :returns: The outcome.
    """
    if item.action == Action.PUBLISH:
        return f"placeholder published, {text}"
    return text


def _check_ids(name: str, existing: list[dict[str, Any]]) -> None:
    """Refuse a listing with a publisher that has no id, before any write.

    A revocation of an empty id would address the wrong path.

    :param name: Package name.
    :param existing: The publishers listed for the package.
    :raises RepoPloneException: When a publisher has no id.
    """
    for config in existing:
        if not str(config.get("id") or "").strip():
            raise RepoPloneException(
                f"npm listed a trusted publisher of {name} without an id, so it "
                "cannot be removed safely. Nothing was changed for this package."
            )


def _delete(
    writer: npm_writer.Writer,
    name: str,
    config: dict[str, Any],
    token: str,
    interval: Interval,
    describe: Callable[[dict[str, Any]], str],
) -> str:
    """Revoke one trusted publisher.

    :param writer: npm writer.
    :param name: Package name.
    :param config: The publisher, as listed; it has an id.
    :param token: Session token.
    :param interval: Spaces the writes.
    :param describe: Describes the publisher, for messages.
    :returns: The description of the removed publisher.
    """
    interval.wait()
    writer.trust_delete(name, str(config["id"]), token)
    return describe(config)


def _remove_all(
    writer: npm_writer.Writer,
    name: str,
    configs: list[dict[str, Any]],
    token: str,
    interval: Interval,
    describe: Callable[[dict[str, Any]], str],
) -> list[str]:
    """Revoke each publisher of a list.

    :param writer: npm writer.
    :param name: Package name.
    :param configs: The publishers to revoke.
    :param token: Session token.
    :param interval: Spaces the writes.
    :param describe: Describes the publisher, for messages.
    :returns: The descriptions of the removed publishers.
    """
    return [_delete(writer, name, c, token, interval, describe) for c in configs]


def is_limit_refusal(exc: RepoPloneException) -> bool:
    """Return whether npm refused a request in a way that can be the limit.

    A 4xx answer other than an authentication, a missing package, a timeout or
    a rate limit can be the limit on publishers. A transport error, a 5xx answer
    or a redirect cannot, and nothing is removed because of them.

    :param exc: The error of the request.
    :returns: ``True`` for such a refusal.
    """
    status_code = getattr(exc, "status", None)
    if not isinstance(status_code, int):
        return False
    return 400 <= status_code < 500 and status_code not in NOT_A_LIMIT


def _add(
    item: Item,
    writer: npm_writer.Writer,
    provider: Provider,
    target: Target,
    token: str,
    interval: Interval,
    replace: bool,
) -> None:
    """Add the publisher of the workflow to a package.

    The refusal names ``--replace`` only when it can be the limit, and the
    command is not already replacing.

    :param item: The item.
    :param writer: npm writer.
    :param provider: The publishing provider.
    :param target: The workflow that will publish.
    :param token: Session token.
    :param interval: Spaces the writes.
    :param replace: Whether ``--replace`` was given.
    :raises RepoPloneException: When npm refuses.
    """
    interval.wait()
    config = provider.npm_trust_config(target, PERMISSIONS)
    try:
        writer.trust_create(item.package.name, config, token)
    except RepoPloneException as exc:
        if replace or not is_limit_refusal(exc):
            raise
        raise RepoPloneException(
            f"{exc.message} Run the command with --replace to replace the "
            "publishers that are listed."
        ) from exc
    item.added = True
    item.detail = f"trusts {target.repository} {target.workflow}" + (
        f" (env {target.environment})" if target.environment else ""
    )


def _replace(
    item: Item,
    writer: npm_writer.Writer,
    provider: Provider,
    target: Target,
    token: str,
    interval: Interval,
    existing: list[dict[str, Any]],
) -> str:
    """Replace the publishers of a package with the one of the workflow.

    A package that status reports as ``ok`` keeps its validated publisher of the
    workflow: only the others are removed. Any other package has its matching
    publisher recreated, since it may have expired.

    Ours is added first where npm accepts it, and the others are removed after.
    Others are removed before the add only for a refusal that can be the limit;
    any other failure stops, and removes nothing more.

    :param item: The item.
    :param writer: npm writer.
    :param provider: The publishing provider.
    :param target: The workflow that will publish.
    :param token: Session token.
    :param interval: Spaces the writes.
    :param existing: The publishers listed for the package.
    :returns: The descriptions of the removed publishers, separated by ``; ``.
    :raises RepoPloneException: When the publisher cannot be added.
    """
    name = item.package.name

    def describe(config: dict[str, Any]) -> str:
        return provider.npm_describe_config(config)

    matching = [c for c in existing if provider.npm_config_matches(c, target)]
    others = [c for c in existing if c not in matching]
    if matching and item.state == State.OK:
        return "; ".join(_remove_all(writer, name, others, token, interval, describe))
    removed = _remove_all(writer, name, matching, token, interval, describe)
    try:
        _add(item, writer, provider, target, token, interval, replace=True)
    except RepoPloneException as exc:
        if not (others and is_limit_refusal(exc)):
            if not removed:
                raise
            raise RepoPloneException(
                f"Removed {'; '.join(removed)}. The new publisher was not added: "
                f"{exc.message}"
            ) from exc
        removed += _remove_all(writer, name, others, token, interval, describe)
        others = []
        try:
            _add(item, writer, provider, target, token, interval, replace=True)
        except RepoPloneException as again:
            raise RepoPloneException(
                f"Removed {'; '.join(removed)} before npm refused the new publisher, "
                f"and npm refused it again: {again.message}"
            ) from again
    removed += _remove_all(writer, name, others, token, interval, describe)
    return "; ".join(removed)


def _trust_one(
    item: Item,
    writer: npm_writer.Writer,
    provider: Provider,
    target: Target,
    token: str,
    interval: Interval,
    replace: bool,
) -> None:
    """Configure the trusted publisher of one package.

    Without ``--replace`` the others are kept. A listed publisher of the
    workflow is left alone, unless npm says it expired: then it is created
    again. ``--replace`` follows :func:`_replace`.

    :param item: The item.
    :param writer: npm writer.
    :param provider: The publishing provider.
    :param target: The workflow that will publish.
    :param token: Session token.
    :param interval: Spaces the writes.
    :param replace: Whether ``--replace`` was given.
    """
    name = item.package.name
    existing = writer.trust_list(name, token)
    _check_ids(name, existing)
    if replace:
        removed = _replace(item, writer, provider, target, token, interval, existing)
        if item.added or removed:
            item.outcome = _label(item, "publishers replaced")
            item.detail = f"removed {removed}" if removed else item.detail
        else:
            item.outcome = _label(item, "already registered")
            item.detail = "kept the publisher of this workflow; removed nothing"
        return
    matching = [c for c in existing if provider.npm_config_matches(c, target)]
    if not matching:
        _add(item, writer, provider, target, token, interval, replace=False)
        item.outcome = _label(item, "publisher added")
        return
    listed = provider.npm_describe_config(matching[0])
    if not provider.npm_config_expired(matching[0]):
        item.outcome = _label(item, "already registered")
        item.detail = f"{listed}. Run with --replace if it is older than 2 days."
        return
    _delete(writer, name, matching[0], token, interval, provider.npm_describe_config)
    _add(item, writer, provider, target, token, interval, replace=False)
    item.outcome = _label(item, "expired publisher recreated")
    item.detail = f"was {listed}"
    item.added = True


def _trust_phase(
    items: list[Item],
    writer: npm_writer.Writer,
    session: Session,
    target: Target,
    provider: Provider,
    options: Options,
    ui: Interaction,
) -> None:
    """Add or replace the trusted publishers, one package at a time.

    :param items: One item per package.
    :param writer: npm writer.
    :param session: The login session.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param options: The options of the command.
    :param ui: The interaction.
    """
    todo = [i for i in items if i.action in TRUST_ACTIONS and i.ready and not i.failed]
    if not todo:
        return
    try:
        token = session.token()
    except RepoPloneException as exc:
        for item in todo:
            item.fail(exc.message)
        return
    interval = Interval(WRITE_INTERVAL)
    ui.say(f"Configuring trusted publishing for {len(todo)} package(s).")
    for item in todo:
        try:
            _trust_one(item, writer, provider, target, token, interval, options.replace)
        except (RepoPloneException, httpx.HTTPError, ValueError) as exc:
            item.fail(str(exc))
        ui.say(f"  {item.package.name}: {item.outcome}")


def close_session(session: Session, ui: Interaction) -> None:
    """Revoke the session token, and warn when that fails.

    :param session: The login session.
    :param ui: The interaction.
    """
    try:
        session.close()
    except RepoPloneException as exc:
        ui.warn(f"Warning: {exc.message} Remove the token in {ACCESS_PAGE_HINT}.")


def login(
    writer: npm_writer.Writer, ui: Interaction, keep: Callable[[str], None]
) -> None:
    """Log in to npm in the browser, keep the token, and name the user.

    The token is kept before the user is read: a failing read does not leave
    the token unrevoked.

    :param writer: npm writer.
    :param ui: The interaction.
    :param keep: Keeps the token of the session.
    """
    ui.say(
        "Logging in to npm. The token is kept in memory and revoked at the end; "
        "~/.npmrc is not touched."
    )
    token = writer.login_web(ui.open_url)
    keep(token)
    try:
        user = writer.whoami(token)
    except RepoPloneException as exc:
        ui.warn(f"Warning: could not read the user of the login: {exc.message}")
        return
    ui.say(f"Logged in as {user}.")


def _run_npm(
    items: list[Item],
    target: Target,
    provider: Provider,
    options: Options,
    ui: Interaction,
) -> None:
    """Run the npm part: placeholders, the wait, then the publishers.

    The session token is revoked in every case, also after Ctrl+C.

    :param items: One item per package.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param options: The options of the command.
    :param ui: The interaction.
    """
    client = npm_writer.make_client()
    writer = npm_writer.Writer(
        client,
        open_url=ui.open_url,
        prompt_otp=ui.prompt_otp,
        notify=ui.say,
    )
    writer.remember(options.publish_token or "")
    session = Session(
        login=lambda keep: login(writer, ui, keep),
        logout=writer.logout,
    )
    try:
        _publish_phase(items, writer, session, target, provider, options, ui)
        _wait_phase(items, writer, ui)
        _trust_phase(items, writer, session, target, provider, options, ui)
    finally:
        close_session(session, ui)
        client.close()


def _guide_pypi(
    items: list[Item],
    target: Target,
    provider: Provider,
    options: Options,
    ui: Interaction,
) -> None:
    """Print the values and the page of each PyPI package to set up by hand.

    :param items: One item per package.
    :param target: The workflow that will publish.
    :param provider: The publishing provider.
    :param options: The options of the command.
    :param ui: The interaction.
    """
    todo = [i for i in items if i.action == Action.GUIDE]
    if not todo:
        return
    ui.say(
        "\nPyPI has no API for trusted publishers. Add them in the browser with "
        "these values:"
    )
    for item in todo:
        url, fields = _pypi_guide(item, target, provider, options.organization)
        kind = "pending publisher" if item.state == State.MISSING else "publisher"
        ui.say(f"\n{item.package.name} ({kind})")
        for label, value in fields:
            ui.say(f"  {label}: {value}")
        ui.say(f"  Page: {url}")
        if options.open_pages:
            ui.open_url(url, "  Page")
        item.outcome = "values printed"
        item.detail = (
            "add a pending publisher with the values above"
            if item.state == State.MISSING
            else "form pre-filled; check the values and press Add"
        )


def _show_results(ui: Interaction, items: list[Item]) -> None:
    """Print the result of each package.

    :param ui: The interaction.
    :param items: One item per package.
    """
    ui.say("\nResult")
    for item in items:
        ui.say(
            f"  {item.package.name} ({item.registry}): {item.outcome or '-'}. "
            f"{item.detail}".rstrip()
        )


def run(
    settings: t.RepositorySettings,
    options: Options,
    ui: Interaction,
    provider: Provider | None = None,
) -> Result:
    """Set up the trusted publishers of the selected packages.

    :param settings: Repository settings.
    :param options: The options of the command.
    :param ui: The interaction.
    :param provider: The publishing provider; GitHub Actions by default.
    :returns: One item per package, and whether the user declined.
    :raises RepoPloneException: When the input cannot be used, or the answer
        is needed and there is no terminal to give it.
    """
    provider = provider or actions.ActionsProvider()
    npm_client = npm.make_client()
    pypi_client = pypi.make_client()
    try:
        items, target = inspect(settings, options, provider, npm_client, pypi_client)
    finally:
        npm_client.close()
        pypi_client.close()
    _show_plan(ui, items)
    for item in items:
        if item.action == Action.NOTHING:
            item.outcome = "left alone"
    if options.dry_run:
        ui.say("Dry run: nothing was changed.")
        return Result(items)
    actionable = [i for i in items if i.action not in (Action.NOTHING, Action.SKIP)]
    if actionable and not options.yes:
        if not ui.interactive:
            raise RepoPloneException(
                "There is no terminal to ask for confirmation. Pass --yes to run "
                "without asking, or --dry-run to see the plan. Nothing was changed."
            )
        if not ui.confirm("Go ahead?"):
            ui.say("Nothing was changed.")
            return Result(items, declined=True)
    if any(i.package.family == t.FAMILY_NODE for i in actionable):
        _run_npm(items, target, provider, options, ui)
    _guide_pypi(items, target, provider, options, ui)
    _show_results(ui, items)
    if any(i.added for i in items):
        ui.say(
            "\nnpm expires a new trusted publisher that does not publish within 2 "
            "days. Run the release shortly after this command."
        )
    return Result(items)
