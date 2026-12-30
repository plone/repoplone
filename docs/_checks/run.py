"""Run the commands of the documentation pages, and compare their output.

A page opts in with a ``<!-- check: start -->`` comment. The blocks after it
run in order, in one temporary directory, until ``<!-- check: stop -->``.

* A ``shell`` block runs in ``bash``. ``uvx repoplone@{{ repoplone_version }}``
  runs the repoplone of this checkout, so the pages check the code next to them.
* A ``console``, ``text``, ``json`` or ``markdown`` block right after a ``shell``
  block is the output it must print. Dates, commit hashes and temporary paths
  are normalized first.

A comment right before a block changes what happens to it:

* ``<!-- check: skip -->`` ignores the block, and an output block after it.
* ``<!-- check: file NAME -->`` saves the block as a file, whatever its language.
  With a ``run`` mark too, the command runs after the file is saved, and must
  exit with 0, such as a validation of the file.
* ``<!-- check: exit N -->`` expects exit code ``N`` rather than 0.
* ``<!-- check: stdin A B C -->`` answers the prompts, one word per line.
* ``<!-- check: contains -->`` lets the output hold more than the next block:
  each line of the block must appear, in order.
* ``<!-- check: after PAGE -->`` on the first block runs the blocks of PAGE, a
  path relative to ``docs``, before this page, in the same directory. A
  tutorial that goes on from another one starts where that one ended.
* ``<!-- check: run COMMAND -->`` runs a hidden command first, such as a setup
  step the page describes in prose. Before an output block, the block is the
  message that command must print: each line must appear, in order.
  ``$REPOSITORY`` is the root of this checkout, for its test fixtures.

``--update`` rewrites the output blocks with what the commands printed, which
is how transcripts get into a page. It leaves ``contains`` blocks alone.
"""

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

import argparse
import os
import re
import shlex
import subprocess
import sys
import tempfile


ROOT = Path(__file__).parents[2]
DOCS = ROOT / "docs"
FENCE = re.compile(r"^(\s*)(`{3,})([\w-]+)\s*$")
COMMENT = re.compile(r"^\s*<!-- check: (.+?) -->\s*$")
RUNNERS = ("shell",)
OUTPUTS = ("console", "text", "json", "markdown", "toml")
PLACEHOLDER = "{{ repoplone_version }}"
NORMALIZE = [
    (re.compile(r"\x1b\[[0-9;]*m"), ""),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), "<DATE>"),
    (re.compile(r"(?m)^[0-9a-f]{7,40}(?= )"), "<SHA>"),
    (re.compile(r"\b[0-9a-f]{7,40}\.\.[0-9a-f]{7,40}\b"), "<SHA>..<SHA>"),
    (re.compile(r"/(private/)?(var|tmp)/[^\s\"']*/check-[^\s\"'/]*"), "<TMP>"),
]
#: Variables that would reach a real registry or a real GitHub account, and
#: those of a ``make`` that runs the checks, which change what make prints.
SECRETS = (
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "UV_PUBLISH_TOKEN",
    "NPM_TOKEN",
    "MAKELEVEL",
    "MAKEFLAGS",
    "MFLAGS",
)


@dataclass
class Block:
    """One fenced block of a page."""

    start: int
    end: int
    indent: str
    language: str
    text: str
    marks: list[str] = field(default_factory=list)
    output: "Block | None" = None


def normalize(text: str) -> str:
    """Remove what changes from one run to the next.

    :param text: Output or an expected block.
    :returns: The text with placeholders, and no trailing spaces.
    """
    text = text.replace(PLACEHOLDER, version())
    for pattern, replacement in NORMALIZE:
        text = pattern.sub(replacement, text)
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def version() -> str:
    """Return the version of repoplone that the documentation pins.

    :returns: The version of the checkout.
    """
    sys.path.insert(0, str(ROOT / "src"))
    from repoplone import __version__

    return __version__


def to_run(text: str) -> str:
    """Point a block at the repoplone of this checkout.

    :param text: Text as written in a page.
    :returns: The text to run.
    """
    text = re.sub(
        r"uvx (--[\w-]+ \S+ )*repoplone@" + re.escape(PLACEHOLDER), "repoplone", text
    )
    return text.replace(PLACEHOLDER, version())


def parse(path: Path) -> list[Block]:
    """Find the blocks to check in a page.

    :param path: The page.
    :returns: The blocks between the start and stop comments, with their marks.
    """
    lines = path.read_text().splitlines()
    blocks: list[Block] = []
    marks: list[str] = []
    active = False
    last: Block | None = None
    index = 0
    while index < len(lines):
        comment = COMMENT.match(lines[index])
        if comment:
            mark = comment.group(1).strip()
            if mark == "start":
                active = True
            elif mark == "stop":
                active = False
            else:
                marks.append(mark)
            index += 1
            continue
        fence = FENCE.match(lines[index])
        if not fence:
            index += 1
            continue
        indent, ticks, language = fence.groups()
        end = index + 1
        closing = re.compile(rf"^\s*`{{{len(ticks)},}}\s*$")
        while end < len(lines) and not closing.match(lines[end]):
            end += 1
        body = [line.removeprefix(indent) for line in lines[index + 1 : end]]
        if active:
            block = Block(index + 1, end, indent, language, "\n".join(body), marks)
            marks = []
            is_output = language in OUTPUTS and not _has(block, "file", "skip", "run")
            if is_output and last is not None:
                last.output = block
                last = None
            else:
                blocks.append(block)
                last = block if language in RUNNERS else None
        else:
            marks = []
        index = end + 1
    return blocks


def _has(block: Block, *names: str) -> bool:
    """Tell whether a block carries one of the marks.

    :param block: The block.
    :param names: Names of marks.
    :returns: Whether one of them is present.
    """
    return any(mark_value(block, name) is not None for name in names)


def mark_value(block: Block, name: str) -> str | None:
    """Return the value of a mark.

    :param block: The block.
    :param name: Name of the mark.
    :returns: Its value, an empty string if it has none, or ``None``.
    """
    for mark in block.marks:
        key, _, value = mark.partition(" ")
        if key == name:
            return value
    return None


def environment(workdir: Path) -> dict[str, str]:
    """Return the environment of the commands, isolated in the temporary directory.

    :param workdir: The temporary directory.
    :returns: The environment.
    """
    cache = subprocess.run(
        ["uv", "cache", "dir"],  # noQA: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    env = {key: value for key, value in os.environ.items() if key not in SECRETS}
    # The developer's own user configuration never reaches a page: HOME and
    # XDG_CONFIG_HOME point into the temporary directory, and a named file is
    # dropped. A page writes its configuration there with ``check: file``.
    env.pop("REPOPLONE_CONFIG", None)
    gitconfig = workdir / ".gitconfig"
    gitconfig.write_text(
        "[user]\n\tname = Docs Check\n\temail = docs-check@example.com\n"
        "[init]\n\tdefaultBranch = main\n"
    )
    env.update(
        HOME=str(workdir),
        XDG_CONFIG_HOME=str(workdir / ".config"),
        PATH=f"{ROOT / '.venv' / 'bin'}:{env['PATH']}",
        GIT_CONFIG_GLOBAL=str(gitconfig),
        GIT_CONFIG_NOSYSTEM="1",
        GH_CONFIG_DIR=str(workdir / ".gh"),
        REPOSITORY=str(ROOT),
        UV_CACHE_DIR=cache,
        COLUMNS="200",
        TERM="dumb",
        NO_COLOR="1",
        PYTHONWARNINGS="ignore::SyntaxWarning",
    )
    return env


def execute(block: Block, workdir: Path, env: dict[str, str]) -> tuple[int, str]:
    """Run a block. The shell's directory and variables carry over to the next one.

    :param block: The block.
    :param workdir: Directory of the run.
    :param env: Environment.
    :returns: Exit code and combined output.
    """
    state = workdir / ".shell-state"
    if not state.exists():
        state.write_text(f"cd {shlex.quote(str(workdir))}\n")
    hidden = mark_value(block, "run") or ""
    code = to_run(block.text) if block.language in RUNNERS else ""
    body = f"source {shlex.quote(str(state))}\n{hidden}\n{code}\n__code=$?\n"
    body += (
        f'{{ export -p; echo cd $(printf %q "$PWD"); }} > {shlex.quote(str(state))}\n'
    )
    body += "exit $__code\n"
    answers = mark_value(block, "stdin")
    stdin = "".join(f"{word}\n" for word in answers.split()) if answers else ""
    done = subprocess.run(  # noQA: S603
        ["bash", "-c", body],  # noQA: S607
        cwd=workdir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        input=stdin,
        text=True,
        timeout=600,
    )
    # The pages show the run directory as the home folder of the reader.
    return done.returncode, done.stdout.replace(str(workdir), "~")


def contains(want: str, have: str) -> bool:
    """Tell whether each line of ``want`` appears in ``have``, in order.

    A line of the page matches an output line that contains it, so a warning
    shown without the file and line that Python prints before it still matches.

    :param want: The lines of the page.
    :param have: The output of the command.
    :returns: Whether every line was found after the previous one.
    """
    lines = have.splitlines()
    position = 0
    for line in want.splitlines():
        found = next((i for i in range(position, len(lines)) if line in lines[i]), None)
        if found is None:
            return False
        position = found + 1
    return True


def compare(block: Block, output: str, update: bool) -> tuple[str | None, str | None]:
    """Compare what a block printed with the page.

    :param block: The block that ran.
    :param output: What it printed.
    :param update: Whether the page gets the output instead.
    :returns: The text to write into the page, and a failure, either one or none.
    """
    if block.language in OUTPUTS:
        # A shown message with a hidden command: each line must appear.
        want, have = normalize(block.text), normalize(output)
        if contains(want, have):
            return None, None
        return None, f"message not found\n--- page\n{want}\n--- run\n{have}"
    shown = block.output
    if shown is None:
        return None, None
    partial = _has(shown, "contains") or _has(block, "contains")
    if update and not partial:
        return output, None
    want, have = normalize(shown.text), normalize(output)
    if contains(want, have) if partial else want == have:
        return None, None
    return None, f"output differs\n--- page\n{want}\n--- run\n{have}"


def write_file(block: Block, workdir: Path, target: str) -> None:
    """Save a block as a file, in the directory the shell blocks moved to.

    :param block: The block.
    :param workdir: Directory of the run.
    :param target: Path of the file, relative to that directory.
    """
    file = _current_directory(workdir) / target
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(block.text + "\n")


def replay(path: Path, workdir: Path, env: dict[str, str]) -> list[str]:
    """Run the blocks of another page, without comparing their output.

    :param path: The page to replay.
    :param workdir: Directory of the run.
    :param env: Environment.
    :returns: A failure for each block that did not exit as expected.
    """
    failures = []
    for block in parse(path):
        result = run_block(block, workdir, env, update=True)
        if result.failure and result.failure.startswith("exit "):
            failures.append(f"{path.relative_to(ROOT)}:{block.start}: {result.failure}")
    return failures


@dataclass
class Result:
    """What one block did."""

    ran: bool = False
    compared: bool = False
    failure: str | None = None
    text: str | None = None


def run_block(block: Block, workdir: Path, env: dict[str, str], update: bool) -> Result:
    """Save, run, and compare one block.

    :param block: The block.
    :param workdir: Directory of the run.
    :param env: Environment.
    :param update: Whether the page gets the output instead.
    :returns: What the block did.
    """
    target = mark_value(block, "file")
    if target:
        write_file(block, workdir, target)
    runs = block.language in RUNNERS or _has(block, "run")
    if _has(block, "skip") or not runs:
        return Result()
    code, output = execute(block, workdir, env)
    expected = int(mark_value(block, "exit") or 0)
    if code != expected:
        return Result(ran=True, failure=f"exit {code}, expected {expected}\n{output}")
    if target or (block.language in RUNNERS and block.output is None):
        return Result(ran=True)
    text, failure = compare(block, output, update)
    return Result(ran=True, compared=True, failure=failure, text=text)


def check_page(path: Path, update: bool) -> tuple[int, int, list[str]]:
    """Run one page.

    :param path: The page.
    :param update: Write the output into the page.
    :returns: Commands run, outputs compared, and the failures.
    """
    name = path.relative_to(ROOT)
    commands, outputs = 0, 0
    failures: list[str] = []
    updates: list[tuple[Block, str]] = []
    with tempfile.TemporaryDirectory(prefix="check-") as directory:
        workdir = Path(directory).resolve()
        env = environment(workdir)
        blocks = parse(path)
        before = mark_value(blocks[0], "after") if blocks else None
        if before:
            failures.extend(replay(DOCS / before, workdir, env))
        for block in blocks:
            result = run_block(block, workdir, env, update)
            commands += result.ran
            outputs += result.compared
            if result.failure:
                failures.append(f"{name}:{block.start}: {result.failure}")
            if result.text is not None and block.output is not None:
                updates.append((block.output, result.text))
    if updates:
        write_updates(path, updates)
    return commands, outputs, failures


def _current_directory(workdir: Path) -> Path:
    """Return the directory the shell blocks moved to.

    :param workdir: Directory of the run.
    :returns: The current directory of the last shell block.
    """
    state = workdir / ".shell-state"
    if state.exists():
        for line in reversed(state.read_text().splitlines()):
            if line.startswith("cd "):
                return Path(shlex.split(line)[1])
    return workdir


def write_updates(path: Path, updates: list[tuple[Block, str]]) -> None:
    """Replace output blocks, from the end of the page backwards.

    :param path: The page.
    :param updates: Blocks and their new text.
    """
    lines = path.read_text().splitlines()
    for block, text in sorted(updates, key=lambda pair: -pair[0].start):
        body = [
            block.indent + line.rstrip() if line.strip() else ""
            for line in text.strip("\n").splitlines()
        ]
        lines[block.start : block.end] = body
    path.write_text("\n".join(lines) + "\n")


def pages(selected: list[str]) -> list[Path]:
    """Return the pages to run.

    :param selected: Paths relative to ``docs``; every page with checks if empty.
    :returns: The pages.
    """
    if selected:
        return [DOCS / page for page in selected]
    return [
        page
        for page in sorted(DOCS.rglob("*.md"))
        if "_build" not in page.parts and "<!-- check: start -->" in page.read_text()
    ]


def main() -> int:
    """Run the checks.

    :returns: The exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pages", nargs="*", help="pages, relative to docs/")
    parser.add_argument("--update", action="store_true", help="write the output")
    options = parser.parse_args()
    selected = pages(options.pages)
    if not selected:
        print("No page has checks")
        return 1
    failed = False
    for page in selected:
        commands, outputs, failures = check_page(page, options.update)
        relative = page.relative_to(DOCS)
        print(
            f"{relative}: {commands} commands, {outputs} outputs, "
            f"{len(failures)} failed"
        )
        for failure in failures:
            print(failure)
        failed = failed or bool(failures) or not commands
    print("FAILED" if failed else f"OK: {len(selected)} pages")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
