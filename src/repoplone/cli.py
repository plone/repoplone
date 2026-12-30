from repoplone import __version__
from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.commands import listing as listing_commands
from repoplone.commands.changelog import app as app_changelog
from repoplone.commands.dependencies import app as app_deps
from repoplone.commands.publishing import app as app_publishing
from repoplone.commands.release import app as app_release
from repoplone.commands.settings import app as app_settings
from repoplone.commands.versions import app as app_versions
from repoplone.settings import get_settings
from repoplone.settings.parser import RepositoryNotFound
from repoplone.utils import display as dutils
from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from typer import _click
from typer.core import TyperGroup
from typing import Annotated

import typer
import warnings


HELP_REQUESTED = "repoplone.help_requested"
INIT_REQUESTED = "repoplone.init_requested"


class _RootGroup(TyperGroup):
    """Record whether the command line asks for help, before the callback runs.

    Click runs the root callback before a subcommand parses its own ``--help``,
    so the callback cannot see the flag. The group sees every argument while it
    parses them, and leaves a note for the callback in the context. The same
    holds for ``settings init``, which writes the file the settings are read from.
    """

    def parse_args(self, ctx: _click.Context, args: list[str]) -> list[str]:
        ctx.meta[HELP_REQUESTED] = "--help" in args
        ctx.meta[INIT_REQUESTED] = args[:2] == ["settings", "init"]
        return super().parse_args(ctx, args)


app = RepoPlone(no_args_is_help=True, cls=_RootGroup)


def _help_requested(ctx: typer.Context) -> bool:
    """Return whether the settings are not needed to answer this command line.

    :param ctx: Context of the root command.
    :returns: ``True`` for ``--help`` on any command, for shell completion, and
        for ``settings init``, which runs before a ``repository.toml`` exists.
    """
    return (
        ctx.resilient_parsing
        or bool(ctx.meta.get(HELP_REQUESTED, False))
        or bool(ctx.meta.get(INIT_REQUESTED, False))
    )


def _print_warnings(messages: list[str]) -> None:
    """Print the settings warnings in a box on standard error.

    :param messages: The warnings, in the order they were raised.
    """
    if not messages:
        return
    body = Text("\n").join(Text(f"- {message}") for message in messages)
    console = Console(stderr=True)
    console.print(
        Panel(
            body,
            title="Warnings",
            title_align="left",
            border_style="yellow",
            expand=False,
        )
    )


def _load_settings(messages: list[str]) -> t.RepositorySettings:
    """Load the settings, and collect their warnings.

    Python prints a warning with the file and the source line that raised it,
    which tells a user nothing about their ``repository.toml``. The warnings
    are still raised, so code that loads the settings can catch them.

    :param messages: List that receives each warning once, even when loading
        fails: a warning often explains the error that follows.
    :returns: The repository settings.
    :raises RepositoryNotFound: When no ``repository.toml`` is found.
    """
    caught: list[warnings.WarningMessage] = []
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            return get_settings()
    finally:
        for item in caught:
            message = str(item.message)
            if message not in messages:
                messages.append(message)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: Annotated[
        bool, typer.Option(help="Report the version of this app.")
    ] = False,
):
    """Release and maintain the repository of a Plone project."""
    if version:
        typer.echo(f"repoplone {__version__}")
        return
    if _help_requested(ctx):
        # Help prints the commands and their options, which do not need the
        # settings. Loading them here would fail outside a repository.
        return
    messages = dutils.settings_warnings(ctx)
    # The box goes after everything the command prints, help included.
    ctx.call_on_close(lambda: _print_warnings(messages))
    try:
        settings = _load_settings(messages)
    except RepositoryNotFound:
        typer.echo("Did not find a repository.toml file.")
        raise typer.Exit() from None
    ctx_obj = t.CTLContextObject(settings=settings)
    ctx.obj = ctx_obj
    ctx.ensure_object(t.CTLContextObject)


app.add_typer(
    app_changelog,
    name="changelog",
    no_args_is_help=True,
    help="Preview and check the changelog of a repository",
)
app.add_typer(
    app_release,
    name="release",
    no_args_is_help=False,
    help="Release packages in this repository",
)
app.add_typer(
    app_deps,
    name="deps",
    no_args_is_help=True,
    help="Check and manage dependencies",
)
app.add_typer(
    app_publishing,
    name="publishing",
    no_args_is_help=True,
    help="Check the trusted publishers of the packages on their registries",
)
app.add_typer(
    app_settings,
    name="settings",
    no_args_is_help=True,
    help="Manage settings for a repository",
)
app.add_typer(
    app_versions,
    name="versions",
    no_args_is_help=True,
    help="Display version information about this repository",
)
app.command(name="packages")(listing_commands.packages)
app.command(name="apps")(listing_commands.apps)
app.command(name="metadata")(listing_commands.metadata)
# Deprecated name of ``apps``, kept until repoplone 2.x is released.
app.command(name="components", hidden=True, deprecated=True)(listing_commands.apps)


def cli():
    app()


__all__ = ["cli"]
