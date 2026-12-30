"""Check and set up the trusted publishers of the packages."""

from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.exceptions import RepoPloneException
from repoplone.utils import display as dutils
from rich.console import Console
from typing import TYPE_CHECKING
from typing import Annotated

import json
import os
import sys
import typer


if TYPE_CHECKING:  # pragma: no cover
    from repoplone.publishing.status import Status


app = RepoPlone()


def _payload(status: "Status") -> dict:
    """Return the JSON object of the command.

    :param status: The result of the check.
    :returns: The repository, workflow, environment and one entry per package.
    """
    return {
        "repository": status.repository,
        "workflow": status.workflow,
        "environment": status.environment,
        "packages": [report.as_dict() for report in status.reports],
    }


def _print_table(status: "Status") -> None:
    """Print the status as a table on standard output.

    :param status: The result of the check.
    """
    environment = status.environment or "(none)"
    typer.echo(
        f"Repository {status.repository}, workflow {status.workflow}, "
        f"environment {environment}"
    )
    table = dutils.table(
        "Trusted publishers",
        [
            {"header": "Package"},
            {"header": "Index"},
            {"header": "State"},
            {"header": "Detail", "overflow": "fold"},
        ],
        [
            [report.package.name, report.index, str(report.state), report.detail]
            for report in status.reports
        ],
    )
    Console().print(table)


@app.command("status")
def status(
    ctx: typer.Context,
    package: Annotated[
        list[str] | None,
        typer.Option(
            "--package",
            help=(
                'Check only this package, which must have mode = "trusted". '
                "Repeat to check several. Default: every trusted package."
            ),
        ),
    ] = None,
    repository: Annotated[
        str | None,
        typer.Option(
            "--repository",
            help="Repository to check, as owner/repo. Default: the origin remote.",
        ),
    ] = None,
    workflow: Annotated[
        str | None,
        typer.Option(
            "--workflow",
            help=(
                "Workflow file that publishes, ending in .yml or .yaml. "
                "Default: release.yml."
            ),
        ),
    ] = None,
    environment: Annotated[
        str | None,
        typer.Option(
            "--environment",
            help=(
                "Environment of the publish job. An empty value means none. "
                "Default: release."
            ),
        ),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Print the result as JSON on standard output, for scripts.",
        ),
    ] = False,
) -> None:
    """Show which trusted packages have a trusted publisher on their registry.

    Only public data is read from npm and PyPI: nothing is logged in and no
    token is used. A state of unconfirmed does not prove that no publisher is
    registered: the registries do not show registered publishers without a
    login, only the releases that were published.

    The command exits with 1 when a registry could not be read.
    """
    # Imported here: ``repoplone release`` and the other commands do not load
    # the publishing code.
    from repoplone.publishing import status as publishing_status

    settings: t.RepositorySettings = ctx.obj.settings
    result = publishing_status.check(
        settings, package or [], repository, workflow, environment
    )
    if not result.reports:
        message = 'No package with mode = "trusted" in repository.toml.'
        # Standard output carries only the JSON, when JSON is asked for.
        typer.echo(message, err=as_json)
    if as_json:
        typer.echo(json.dumps(_payload(result), indent=2))
    elif result.reports:
        _print_table(result)
    if result.failed:
        raise typer.Exit(code=1)


SETUP_FAMILIES = ("node", "python")


@app.command()
def setup(
    ctx: typer.Context,
    package: Annotated[
        list[str] | None,
        typer.Option(
            "--package",
            help=(
                'Set up only this package, which must have mode = "trusted". '
                "Repeat to set up several. Default: every trusted package."
            ),
        ),
    ] = None,
    family: Annotated[
        list[str] | None,
        typer.Option(
            "--family",
            help="Only packages of this family: node or python. Repeat for both.",
        ),
    ] = None,
    repository: Annotated[
        str | None,
        typer.Option(
            "--repository",
            help="Repository to trust, as owner/repo. Default: the origin remote.",
        ),
    ] = None,
    workflow: Annotated[
        str | None,
        typer.Option(
            "--workflow",
            help=(
                "Workflow file that publishes, ending in .yml or .yaml. "
                "Default: release.yml."
            ),
        ),
    ] = None,
    environment: Annotated[
        str | None,
        typer.Option(
            "--environment",
            help=(
                "Environment of the publish job. An empty value means none. "
                "Default: release."
            ),
        ),
    ] = None,
    replace: Annotated[
        bool,
        typer.Option(
            "--replace",
            help=(
                "Replace the trusted publishers that are listed already, and "
                "recreate a matching one that may have expired."
            ),
        ),
    ] = False,
    organization: Annotated[
        str,
        typer.Option(
            "--organization",
            help="PyPI organization that owns the pending publishers.",
        ),
    ] = "",
    open_pages: Annotated[
        bool,
        typer.Option("--open", help="Open the PyPI pages in the browser."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show the plan and stop."),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Run without asking to confirm the plan."),
    ] = False,
) -> None:
    """Register the release workflow as the trusted publisher of each package.

    Packages with mode = "trusted" are set up. The plan is shown first and the
    command asks before it changes anything. npm needs a login in the browser;
    the session token is revoked at the end. PyPI has no API for this, so the
    command prints the values and the page of each project.

    The command exits with 1 when a package failed.
    """
    # Imported here: the other commands do not load the publishing code.
    from repoplone.publishing import _console
    from repoplone.publishing import setup as publishing_setup

    settings: t.RepositorySettings = ctx.obj.settings
    interaction = publishing_setup.Interaction(
        say=_console.say,
        warn=_console.warn,
        confirm=_console.confirm,
        prompt_otp=_console.prompt_otp,
        open_url=_console.open_url,
        interactive=sys.stdin.isatty(),
    )
    options = publishing_setup.Options(
        names=package or [],
        families=_families(family or []),
        repository=repository,
        workflow=workflow,
        environment=environment,
        replace=replace,
        organization=organization,
        open_pages=open_pages,
        dry_run=dry_run,
        yes=yes,
        publish_token=os.environ.get("NPM_TOKEN") or None,
    )
    result = publishing_setup.run(settings, options, interaction)
    if result.failed:
        raise typer.Exit(code=1)


def _families(values: list[str]) -> list[str]:
    """Check the ``--family`` values.

    :param values: The values given on the command line.
    :returns: The same values, when every one is a known family.
    :raises RepoPloneException: When a value is not a known family.
    """
    for value in values:
        if value not in SETUP_FAMILIES:
            raise RepoPloneException(
                f"--family must be one of: {', '.join(SETUP_FAMILIES)}."
            )
    return list(values)


@app.command()
def latest(
    ctx: typer.Context,
    package: Annotated[
        list[str] | None,
        typer.Option(
            "--package",
            help=(
                "Move the latest tag of only this npm package, also when a stable "
                "release would go back to a prerelease or a newer version. "
                "Repeat to move several. Default: every enabled npm package."
            ),
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show the plan and stop."),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Run without asking to confirm the plan."),
    ] = False,
) -> None:
    """Point the latest tag of each npm package at its released version.

    A prerelease published as alpha or beta leaves latest where it was, and a
    new package can stay on the 0.0.0 placeholder. The plan is shown first and
    the command asks before it changes anything. npm needs a login in the
    browser only when a tag must move; the session token is revoked at the end.

    The command exits with 1 when a package failed.
    """
    # Imported here: the other commands do not load the publishing code.
    from repoplone.publishing import _console
    from repoplone.publishing import latest as publishing_latest
    from repoplone.publishing import setup as publishing_setup

    settings: t.RepositorySettings = ctx.obj.settings
    interaction = publishing_setup.Interaction(
        say=_console.say,
        warn=_console.warn,
        confirm=_console.confirm,
        prompt_otp=_console.prompt_otp,
        open_url=_console.open_url,
        interactive=sys.stdin.isatty(),
    )
    options = publishing_latest.Options(names=package or [], dry_run=dry_run, yes=yes)
    result = publishing_latest.run(settings, options, interaction)
    if result.failed:
        raise typer.Exit(code=1)
