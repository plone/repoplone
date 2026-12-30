"""Move the ``latest`` dist-tag of npm packages to the version in the repository.

npm moves ``latest`` only when a version is published without another tag, so
a prerelease published as ``alpha`` or ``beta`` leaves it where it was, and a
new package can keep the ``0.0.0`` placeholder of ``publishing setup`` as its
``latest``. This follows ``npm dist-tag add``.

Reads are public GET requests to the registry. A login happens only when a tag
has to move, once per run, and the session token is revoked at the end, also
after a failure or Ctrl+C. Writes are sequential and spaced, so the first one
answers any two-factor challenge for the others.
"""

from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from enum import StrEnum
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException
from repoplone.publishing import setup
from repoplone.publishing import status
from repoplone.publishing.npm import auth
from repoplone.publishing.npm import placeholder
from repoplone.publishing.npm import registry as npm
from repoplone.publishing.npm import writer as npm_writer
from rich.markup import escape
from semver import Version

import httpx
import time


LATEST = "latest"
PLACEHOLDER_VERSION = placeholder.PLACEHOLDER_VERSION
STAGE_VERSION = npm.STAGE_VERSION
READ_ATTEMPTS = 2
READ_RETRY_SECONDS = 1.0
ACCEPTED_NOT_VISIBLE = "accepted, not visible yet"
_UNEXPECTED = "The registry answered the login with an unexpected document."


class State(StrEnum):
    """What the run does with a package, as the plan says it."""

    UNCHANGED = "unchanged"
    MOVE = "move latest"
    HELD = "held back"
    UNSUPPORTED = "unsupported"
    ERROR = "error"


@dataclass
class Report:
    """The plan and the outcome of one package.

    :param package: The package.
    :param index: Registry index of the package.
    :param state: What the plan says.
    :param detail: A short explanation for people.
    :param outcome: What happened, once the run ran.
    :param failed: Whether the package counts as failed (exit code 1).
    """

    package: t.Package
    index: str
    state: State
    detail: str = ""
    outcome: str = ""
    failed: bool = False

    def fail(self, message: str) -> None:
        """Mark the package as failed, with the message.

        :param message: The explanation.
        """
        self.failed = True
        self.outcome = "failed"
        self.detail = message


@dataclass
class Options:
    """The options of the command.

    :param names: Packages to move; empty for every enabled npm package.
    :param dry_run: Stop after the plan.
    :param yes: Do not ask before changing anything.
    """

    names: list[str] = field(default_factory=list)
    dry_run: bool = False
    yes: bool = False


@dataclass
class Result:
    """What a run returns.

    :param reports: One report per package.
    :param declined: The user answered no; nothing was changed.
    """

    reports: list[Report]
    declined: bool = False

    @property
    def failed(self) -> bool:
        """Return whether a package failed.

        :returns: ``True`` when any report failed.
        """
        return any(report.failed for report in self.reports)


def select(packages: list[t.Package], names: list[str]) -> list[t.Package]:
    """Return the packages to move: the named ones, or every enabled npm one.

    Python packages have no ``latest`` tag to move here, so they are left out
    of the default selection, and naming one is an error.

    :param packages: Packages of the repository.
    :param names: Package names given with ``--package``.
    :returns: The packages, in document order.
    :raises RepoPloneException: When a name is unknown, a Python package,
        disabled or without a publishing mode.
    """
    if not names:
        return [
            package
            for package in packages
            if package.enabled
            and package.family == t.FAMILY_NODE
            and package.publishing_mode in (t.PUBLISH_TRUSTED, t.PUBLISH_LOCAL)
        ]
    known = {package.name: package for package in packages}
    chosen: list[t.Package] = []
    for name in names:
        if name not in known:
            raise RepoPloneException(
                f"Unknown package {name}. Known packages: {', '.join(sorted(known))}."
            )
        package = known[name]
        if package.family != t.FAMILY_NODE:
            raise RepoPloneException(
                f"{name} is a Python package. PyPI has no latest tag to move: "
                "this command only handles npm packages."
            )
        if not package.enabled:
            raise RepoPloneException(f"{name} is disabled in repository.toml.")
        if package.publishing_mode == t.PUBLISH_NONE:
            raise RepoPloneException(
                f"{name} has mode 'none' in repository.toml. Set mode = \"trusted\" "
                'or mode = "local" to move its latest tag.'
            )
        if package not in chosen:
            chosen.append(package)
    return chosen


def _parse(version: str) -> Version | None:
    """Return a version as semver, or ``None`` when it is not valid semver.

    :param version: The version text.
    :returns: The parsed version.
    """
    try:
        return Version.parse(version)
    except (TypeError, ValueError):
        return None


def is_placeholder(name: str, current: str, versions: dict) -> bool:
    """Return whether the ``latest`` tag points at a placeholder.

    npm's own ``0.0.0-stage`` always counts. ``0.0.0`` counts only when it is
    the placeholder that ``publishing setup`` publishes: its description says so.

    :param name: Package name.
    :param current: The version ``latest`` points at.
    :param versions: The versions of the packument.
    :returns: ``True`` for a placeholder.
    """
    if current == STAGE_VERSION:
        return True
    if current != PLACEHOLDER_VERSION:
        return False
    document = versions.get(current)
    if not isinstance(document, dict):
        return False
    description = placeholder.manifest(name, PLACEHOLDER_VERSION, "")["description"]
    return document.get("description") == description


def _held(name: str, message: str) -> tuple[State, str]:
    """Return the held-back state with the reason and the option to use.

    :param name: Package name.
    :param message: The reason, for people.
    :returns: The state and the detail.
    """
    return State.HELD, f"{message} Move it anyway with --package {name}."


def decide(
    name: str, version: str, current: str, versions: dict, named: bool
) -> tuple[State, str]:
    """Decide whether ``latest`` must move to the version.

    The table of the pull request is the specification. Versions are compared
    by semver precedence, where build metadata does not count. A version or a
    tag that is not valid semver never moves without ``--package``.

    :param name: Package name.
    :param version: The version of the repository, which is on npm.
    :param current: The version ``latest`` points at; empty when missing.
    :param versions: The versions of the packument.
    :param named: Whether the package was named with ``--package``.
    :returns: The state and a detail for people.
    """
    if current == version:
        return State.UNCHANGED, f"latest is {version}"
    wanted = _parse(version)
    if wanted is None and not named:
        return _held(name, f"{version} is not a valid semver version.")
    if not current or is_placeholder(name, current, versions):
        return State.MOVE, f"{current or '(none)'} -> {version}"
    existing = _parse(current)
    if existing is None:
        if named:
            return State.MOVE, f"{current} -> {version}"
        return _held(name, f"latest is {current}, which is not a valid semver version.")
    if wanted is None:
        return State.MOVE, f"{current} -> {version}"
    if wanted.compare(existing) == 0:
        return State.UNCHANGED, f"latest is {current}, the same version"
    reason = None if named else _hold_reason(version, current, wanted, existing)
    if reason:
        return _held(name, reason)
    return State.MOVE, f"{current} -> {version}"


def _hold_reason(
    version: str, current: str, wanted: Version, existing: Version
) -> str | None:
    """Return why a version must not move ``latest``, or ``None`` when it may.

    :param version: The version of the repository.
    :param current: The version ``latest`` points at.
    :param wanted: ``version`` as semver.
    :param existing: ``current`` as semver.
    :returns: The reason, for people.
    """
    if wanted.prerelease and not existing.prerelease:
        return f"latest is {current}, a stable release; {version} is a prerelease."
    if wanted.compare(existing) < 0:
        return f"latest is {current}, newer than {version}."
    return None


def inspect_package(client: httpx.Client, package: t.Package, named: bool) -> Report:
    """Find out whether ``latest`` of a package must move.

    :param client: npm read client; public GET requests only.
    :param package: The package, with its version from the repository.
    :param named: Whether the package was named with ``--package``.
    :returns: The report of the package.
    """
    index = status.index_of(package)
    if not status.is_supported(package, index):
        return Report(
            package,
            index,
            State.UNSUPPORTED,
            "publishing.index is not npmjs.org: skipped.",
            outcome="skipped",
        )
    version = package.version
    if not version:
        return _failed(package, index, "repoplone gives no version for it")
    try:
        data = npm.packument(client, package.name)
    except httpx.HTTPError as exc:
        return _failed(
            package, index, f"The registry could not be read: {type(exc).__name__}."
        )
    except ValueError as exc:
        return _failed(package, index, str(exc))
    if data is None:
        return _failed(package, index, "not on npm yet")
    versions = data.get("versions") or {}
    tags = data.get("dist-tags") or {}
    current = str(tags.get(LATEST) or "") if isinstance(tags, dict) else ""
    if not isinstance(versions, dict) or version not in versions:
        return _failed(
            package,
            index,
            f"{version} is not on npm; latest is {current or '(none)'}",
        )
    state, detail = decide(package.name, version, current, versions, named)
    outcome = {State.UNCHANGED: "unchanged", State.HELD: "held back"}.get(state, "")
    return Report(package, index, state, detail, outcome=outcome)


def _failed(package: t.Package, index: str, message: str) -> Report:
    """Return the report of a package that could not be checked.

    :param package: The package.
    :param index: Registry index of the package.
    :param message: The reason, for people.
    :returns: A failed report.
    """
    report = Report(package, index, State.ERROR)
    report.fail(message)
    return report


def inspect(
    packages: list[t.Package], names: list[str], client: httpx.Client | None = None
) -> list[Report]:
    """Check the packages on npm, with public reads only.

    :param packages: The packages from :func:`select`.
    :param names: Package names given with ``--package``.
    :param client: npm read client; a new one when ``None``.
    :returns: One report per package, in the order given.
    """
    own = client is None
    reader = client or npm.make_client()
    try:
        return [
            inspect_package(reader, package, package.name in names)
            for package in packages
        ]
    finally:
        if own:
            reader.close()


class _Session:
    """The npm login session: opened on first use, revoked at the end.

    The token is kept as soon as the login returns, before any other call, so
    that a failing ``whoami`` cannot skip its revocation.

    :param writer: npm writer.
    :param ui: The interaction.
    """

    def __init__(self, writer: npm_writer.Writer, ui: setup.Interaction) -> None:
        self._writer = writer
        self._ui = ui
        self._token: str | None = None

    def open(self) -> str:
        """Log in on the first call, and return the token.

        :returns: The session token.
        :raises RepoPloneException: If the login fails.
        """
        if self._token is None:
            self._ui.say(
                "Logging in to npm. The token is kept in memory and revoked at the "
                "end; ~/.npmrc is not touched."
            )
            try:
                self._token = self._writer.login_web(self._ui.open_url)
            except ValueError:
                raise RepoPloneException(_UNEXPECTED) from None
            try:
                user = self._writer.whoami(self._token)
            except ValueError:
                raise RepoPloneException(_UNEXPECTED) from None
            self._ui.say(f"Logged in as {escape(user)}.")
        return self._token

    def close(self) -> None:
        """Revoke the token, and warn when that fails."""
        if self._token is None:
            return
        token, self._token = self._token, None
        try:
            self._writer.logout(token)
        except RepoPloneException as exc:
            self._ui.warn(
                f"Warning: {exc.message} Remove the token in {setup.ACCESS_PAGE_HINT}."
            )


def _read_tag(
    reader: httpx.Client, name: str, sleep: Callable[[float], None]
) -> str | None:
    """Read the ``latest`` tag back, tolerating one transient error.

    :param reader: npm read client.
    :param name: Package name.
    :param sleep: Sleep function; replaced in tests.
    :returns: The version the tag points at, ``""`` when missing, or ``None``
        when the registry could not be read.
    """
    for attempt in range(READ_ATTEMPTS):
        try:
            data = npm.packument(reader, name)
        except httpx.HTTPError:
            if attempt + 1 < READ_ATTEMPTS:
                sleep(READ_RETRY_SECONDS)
            continue
        except ValueError:
            return None
        if data is None:
            return None
        tags = data.get("dist-tags") or {}
        return str(tags.get(LATEST) or "") if isinstance(tags, dict) else ""
    return None


def _move_one(
    report: Report,
    writer: npm_writer.Writer,
    reader: httpx.Client,
    token: str,
    ui: setup.Interaction,
    sleep: Callable[[float], None],
) -> None:
    """Point ``latest`` of one package at its version.

    A refusal by npm fails the package at once. A request that got no answer
    fails it only when the tag did not move: the write may have landed. After
    an accepted write, a tag that is not visible yet is not a failure.

    :param report: The report of the package.
    :param writer: npm writer.
    :param reader: npm read client.
    :param token: Session token allowed to publish.
    :param ui: The interaction.
    :param sleep: Sleep function; replaced in tests.
    """
    name, version = report.package.name, report.package.version
    try:
        writer.set_dist_tag(name, LATEST, version, token)
    except httpx.HTTPError:
        if _read_tag(reader, name, sleep) == version:
            report.outcome = "latest moved"
        else:
            report.fail("No answer from npm, and latest did not move. Run it again.")
    except RepoPloneException as exc:
        report.fail(exc.message)
    else:
        visible = _read_tag(reader, name, sleep)
        if visible == version:
            report.outcome = "latest moved"
        elif visible is None:
            report.outcome = "accepted; could not read it back yet"
        else:
            report.outcome = ACCEPTED_NOT_VISIBLE
    ui.say(f"  {escape(name)}: {report.outcome}")


def _write_all(
    todo: list[Report],
    writer: npm_writer.Writer,
    session: _Session,
    reader: httpx.Client,
    ui: setup.Interaction,
    interval: float,
    sleep: Callable[[float], None],
) -> None:
    """Move the tags, one package after the other, spaced by ``interval``.

    :param todo: The reports whose tag moves.
    :param writer: npm writer.
    :param session: The login session.
    :param reader: npm read client.
    :param ui: The interaction.
    :param interval: Seconds between two writes.
    :param sleep: Sleep function; replaced in tests.
    """
    if not todo:
        return
    try:
        token = session.open()
    except RepoPloneException as exc:
        for report in todo:
            report.fail(exc.message)
        return
    spacing = setup.Interval(interval)
    ui.say(f"Moving {LATEST} for {len(todo)} package(s).")
    for report in todo:
        spacing.wait()
        _move_one(report, writer, reader, token, ui, sleep)


def _move_phase(
    todo: list[Report],
    ui: setup.Interaction,
    interval: float,
    sleep: Callable[[float], None],
) -> None:
    """Move the tags, and revoke the session token in every case.

    :param todo: The reports whose tag moves.
    :param ui: The interaction.
    :param interval: Seconds between two writes.
    :param sleep: Sleep function; replaced in tests.
    """
    client = npm_writer.make_client()
    reader = npm.make_client()
    try:
        two_factor = auth.TwoFactor(
            client,
            open_url=ui.open_url,
            prompt_otp=ui.prompt_otp,
            notify=ui.say,
        )
        writer = npm_writer.Writer(client, two_factor)
        session = _Session(writer, ui)
        try:
            _write_all(todo, writer, session, reader, ui, interval, sleep)
        finally:
            session.close()
    finally:
        reader.close()
        client.close()


def _show_plan(ui: setup.Interaction, reports: list[Report]) -> None:
    """Print the plan.

    :param ui: The interaction.
    :param reports: One report per package.
    """
    ui.say("[bold]Plan[/bold]")
    for report in reports:
        ui.say(
            f"  {escape(report.package.name)} (npm): {report.state.value}. "
            f"{escape(report.detail)}".rstrip()
        )


def _show_results(ui: setup.Interaction, reports: list[Report]) -> None:
    """Print the result of each package.

    :param ui: The interaction.
    :param reports: One report per package.
    """
    ui.say("\n[bold]Result[/bold]")
    for report in reports:
        ui.say(
            f"  {escape(report.package.name)} (npm): {report.outcome or '-'}. "
            f"{escape(report.detail)}".rstrip()
        )


def run(
    settings: t.RepositorySettings,
    options: Options,
    ui: setup.Interaction,
    interval: float = setup.WRITE_INTERVAL,
    sleep: Callable[[float], None] = time.sleep,
) -> Result:
    """Move ``latest`` of the npm packages to their version, where needed.

    Nothing is changed before the plan is confirmed, and nothing is logged in
    to when no tag has to move.

    :param settings: Repository settings.
    :param options: The options of the command.
    :param ui: The interaction.
    :param interval: Seconds between two writes.
    :param sleep: Sleep function; replaced in tests.
    :returns: The reports, and whether the user declined.
    :raises RepoPloneException: When a package is named wrongly, or the answer
        is needed and there is no terminal to give it.
    """
    chosen = select(settings.packages, options.names)
    reports = inspect(chosen, options.names)
    _show_plan(ui, reports)
    if options.dry_run:
        ui.say("Dry run: nothing was changed.")
        return Result(reports)
    todo = [report for report in reports if report.state == State.MOVE]
    if not todo:
        ui.say("Nothing to move.")
        return Result(reports)
    if not options.yes:
        if not ui.interactive:
            raise RepoPloneException(
                "There is no terminal to ask for confirmation. Pass --yes to run "
                "without asking, or --dry-run to see the plan. Nothing was changed."
            )
        if not ui.confirm("Go ahead?"):
            ui.say("Nothing was changed.")
            return Result(reports, declined=True)
    _move_phase(todo, ui, interval, sleep)
    _show_results(ui, reports)
    return Result(reports)
