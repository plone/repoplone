"""Progress and warnings, on standard error, so standard output stays parseable."""

from collections.abc import Iterator
from rich.console import Console

import contextlib
import typer


errors = Console(stderr=True, highlight=False)


def warn(message: str) -> None:
    """Print a warning on standard error.

    :param message: The text to show.
    """
    typer.echo(message, err=True)


@contextlib.contextmanager
def working(message: str) -> Iterator[None]:
    """Show a spinner while the block runs; nothing when not on a terminal.

    :param message: What is being done.
    """
    if not errors.is_terminal:
        yield
        return
    with errors.status(message):
        yield
