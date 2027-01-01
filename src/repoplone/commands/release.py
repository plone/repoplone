from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.release.pipeline import ReleasePipeline
from repoplone.release.user_hooks import UserHooks
from repoplone.release.user_hooks import load_user_hooks
from repoplone.utils import display as dutils
from repoplone.utils import release as utils
from typing import Annotated

import typer


app = RepoPlone()


NO_VERSION: str = "next"


def _preflight_check(
    settings: t.RepositorySettings,
    dry_run: bool = False,
    restart: bool = False,
    step_ids: list[str] | None = None,
    extra_errors: list[str] | None = None,
) -> bool:
    """Check if the repository is ready for a release.

    :param settings: Repository settings.
    :param dry_run: Whether the release is a dry run.
    :param restart: Whether the release restarts with ``--start-step``.
    :param step_ids: Ids of the steps that will run, when known.
    :param extra_errors: Errors found before the check, such as in the user hooks.
    :returns: Whether the release may go on.
    """
    status: bool = True
    sanity = utils.sanity_check(settings, step_ids=step_ids)
    readiness = utils.readiness_check(settings, dry_run=dry_run, restart=restart)
    sanity.errors.extend(readiness.errors)
    sanity.errors.extend(extra_errors or [])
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
    no_user_hooks: Annotated[
        bool,
        typer.Option(
            help=(
                "Skip the user hooks of the configuration file, before and after "
                "the release."
            ),
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help=(
                "Answer yes to every question, and take the first version of the "
                "menu when no desired_version is given."
            ),
        ),
    ] = False,
):
    """Release the packages in this repository."""
    with dutils.answering_yes(yes):
        _release(ctx, desired_version, dry_run, start_step, no_user_hooks)


def _release(
    ctx: typer.Context,
    desired_version: str,
    dry_run: bool,
    start_step: str,
    no_user_hooks: bool,
):
    """Run the checks and the steps of the release: the body of :func:`main`."""
    settings: t.RepositorySettings = ctx.obj.settings
    dutils.print(f"\n[bold green]Release {settings.name}[/bold green]")
    hooks, hook_errors = (UserHooks(), []) if no_user_hooks else load_user_hooks()
    try:
        pipeline = ReleasePipeline(
            settings, dry_run, desired_version, start_step, user_hooks=hooks
        )
    except ValueError as e:
        dutils.print(f"\n[bold red]{e}[/bold red]")
        raise typer.Exit(1) from e
    # Only the steps that will run need their requirements checked.
    step_ids = [step.id for step in pipeline.steps[pipeline.start_index :]]
    if not _preflight_check(
        settings,
        dry_run=dry_run,
        restart=bool(start_step),
        step_ids=step_ids,
        extra_errors=hook_errors,
    ):
        raise typer.Exit(0)
    try:
        pipeline()
    except typer.Exit:
        # A declined question exits with its code: typer.Exit is a RuntimeError.
        raise
    except RuntimeError as e:
        dutils.print(f"\n[bold red]Release failed: {e}[/bold red]")
        raise typer.Exit(1) from e

    raise typer.Exit(0)
