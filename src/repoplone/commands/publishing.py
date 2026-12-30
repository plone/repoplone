"""Check the trusted publishers of the packages, from public registry data."""

from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.utils import display as dutils
from rich.console import Console
from typing import TYPE_CHECKING
from typing import Annotated

import json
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
