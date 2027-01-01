from collections.abc import Iterator
from contextlib import contextmanager
from rich import print  # noQA: A004
from rich import print_json
from rich.prompt import Confirm
from rich.prompt import Prompt
from rich.table import Table

import textwrap
import typer


__all__ = ["check_confirm", "print", "print_json", "table"]


#: Whether every question takes its default answer: see :func:`answering_yes`.
_answer_yes: bool = False


@contextmanager
def answering_yes(enabled: bool = True) -> Iterator[None]:
    """Answer yes to every confirmation and take the first option of every choice.

    The questions are printed with their answer, so a log shows them. The
    previous setting comes back when the block ends.

    :param enabled: Whether to answer for the user; False asks as usual.
    """
    global _answer_yes
    previous = _answer_yes
    _answer_yes = enabled
    try:
        yield
    finally:
        _answer_yes = previous


def answers_yes() -> bool:
    """Return whether the questions are answered without asking the user."""
    return _answer_yes


#: Key in the Click context ``meta`` holding the settings warnings that the
#: command line prints in a box once the command is done.
SETTINGS_WARNINGS = "repoplone.settings_warnings"


def settings_warnings(ctx: typer.Context) -> list[str]:
    """Return the settings warnings waiting to be printed after the command.

    The list is shared by every context of a command line, so a command can
    remove the warnings it reports itself.

    :param ctx: Any context of the running command line.
    :returns: The list of warnings, created empty when the key is missing.
    """
    return ctx.meta.setdefault(SETTINGS_WARNINGS, [])


def mark_reported(ctx: typer.Context, messages: list[str]) -> None:
    """Drop warnings that a command already printed from the closing box.

    :param ctx: Any context of the running command line.
    :param messages: The messages the command printed.
    """
    pending = settings_warnings(ctx)
    pending[:] = [message for message in pending if message not in messages]


def table(title: str, columns: list[dict], rows: list) -> Table:
    table = Table(title=title)
    for column in columns:
        table.add_column(**column)
    for row in rows:
        table.add_row(*row)
    return table


def indented_print(text: str, prefix: str = "   "):
    print(textwrap.indent(text, prefix))


def confirm(question: str, prefix: str = "   ") -> bool:
    question = textwrap.indent(question, prefix)
    if _answer_yes:
        print(f"{question} yes")
        return True
    return bool(Confirm.ask(question, default=True))


def choice(prompt: str, options: list[dict[str, str]], prefix: str = "") -> str:
    """Prompt the user to choose from several options.

    The first item will be returned if no input happens.

    :param prompt: The prompt message to display to the user
    :param options: Sequence of options that are available to select from
    :param prefix: Prefix to display before the prompt message
    :return: The key for the selected option
    """
    if not options:
        raise ValueError

    choices = []
    choice_map = {}
    choices_text = []
    for idx, option in enumerate(options, start=1):
        for key, value in option.items():
            choices.append(f"{idx}")
            choice_map[str(idx)] = key
            choices_text.append(f"    [bold magenta]{idx}[/] - [bold]{value}[/]")

    prompt = "\n".join((
        f"{prefix}{prompt}",
        "\n".join(choices_text),
        "    Choose from",
    ))

    default = next(iter(choices))
    if _answer_yes:
        print(f"{prompt} {default}")
        return choice_map[default]
    user_choice = Prompt.ask(prompt, choices=list(choices), default=default)
    return choice_map[user_choice]


def check_confirm(
    question: str = "[bold yellow]Continue?[/bold yellow]",
    goodbye: str = "Exiting now",
) -> bool:
    status: bool = confirm(question)
    if not (status):
        print(goodbye)
        raise typer.Exit(0)
    return status
