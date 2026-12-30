"""Progress, prompts and warnings. Standard output keeps the results only."""

from collections.abc import Iterator
from rich.console import Console
from urllib.parse import urlsplit

import contextlib
import typer
import webbrowser


errors = Console(stderr=True, highlight=False)
console = Console(highlight=False)


def say(message: str) -> None:
    """Print a line of the run as plain text, on standard output.

    Registry text and URLs may hold brackets that rich would read as markup,
    so markup is off.

    :param message: The text.
    """
    console.print(message, soft_wrap=True, markup=False, highlight=False)


def warn(message: str) -> None:
    """Print a warning on standard error.

    :param message: The text to show.
    """
    typer.echo(message, err=True)


def confirm(message: str) -> bool:
    """Ask a yes or no question, with yes as the default.

    :param message: The question.
    :returns: ``True`` when the answer is yes.
    """
    return bool(typer.confirm(message, default=True, err=True))


def prompt_otp(message: str) -> str:
    """Ask for a one-time password from an authenticator app.

    :param message: The question.
    :returns: The code, stripped.
    """
    return str(typer.prompt(message, hide_input=True, err=True)).strip()


def open_url(url: str, label: str = "Open this URL") -> None:
    """Show a URL and open it in the browser, only when it is https.

    :param url: The URL.
    :param label: Text shown before the URL.
    """
    errors.print(f"{label}:", markup=False)
    errors.print(f"  {url}", soft_wrap=True, markup=False, highlight=False)
    if urlsplit(url).scheme != "https":
        return
    with contextlib.suppress(webbrowser.Error):
        webbrowser.open(url)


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
