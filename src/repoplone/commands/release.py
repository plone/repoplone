from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.release.pipeline import ReleasePipeline
from repoplone.utils import display as dutils
from repoplone.utils import release as utils
from typing import Annotated

import typer


app = RepoPlone()


NO_VERSION: str = "next"


def _preflight_check(
    settings: t.RepositorySettings, dry_run: bool = False, restart: bool = False
) -> bool:
    """Check if the repository is ready for a release."""
    status: bool = True
    sanity = utils.sanity_check(settings)
    readiness = utils.readiness_check(settings, dry_run=dry_run, restart=restart)
    sanity.errors.extend(readiness.errors)
    sanity.warnings.extend(readiness.warnings)

    if sanity.warnings:
        dutils.print("\n[bold yellow]Warnings:[/bold yellow]")
        for warning in sanity.warnings:
            dutils.print(f"- [yellow]{warning}[/yellow]")

    if sanity.errors:
        dutils.print("\n[bold red]Errors:[/bold red]")
        for error in sanity.errors:
            dutils.print(f"- [red]{error}[/red]")
        raise typer.Exit(1)

    if sanity.warnings:
        status = dutils.check_confirm("Do you want to continue the release?")
    return status


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    desired_version: Annotated[
        str,
        typer.Argument(
            help=(
                "The next version: a version number, or a keyword "
                "such as a, minor, major, or rc."
            ),
        ),
    ] = NO_VERSION,
    dry_run: Annotated[
        bool,
        typer.Option(help="Run every step without committing, tagging, or publishing."),
    ] = False,
    start_step: Annotated[
        str,
        typer.Option(
            "--start-step",
            help=(
                "Restart the release from this step id, skipping earlier steps. "
                "Requires a concrete version when the version step is skipped."
            ),
        ),
    ] = "",
):
    """Release the packages in this repository."""
    settings: t.RepositorySettings = ctx.obj.settings
    dutils.print(f"\n[bold green]Release {settings.name}[/bold green]")
    if not _preflight_check(settings, dry_run=dry_run, restart=bool(start_step)):
        raise typer.Exit(0)
    try:
        pipeline = ReleasePipeline(settings, dry_run, desired_version, start_step)
    except ValueError as e:
        dutils.print(f"\n[bold red]{e}[/bold red]")
        raise typer.Exit(1) from e
    try:
        pipeline()
    except RuntimeError as e:
        dutils.print(f"\n[bold red]Release failed: {e}[/bold red]")
        raise typer.Exit(1) from e

    raise typer.Exit(0)
