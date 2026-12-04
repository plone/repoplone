"""Cover what the command line prints about ignored and deprecated keys.

Python hides ``DeprecationWarning`` unless the warning comes from ``__main__``,
so these tests run the command in a subprocess and read its standard error,
the way a user sees it. Python's own warnings are recorded by pytest instead
of printed, so the in-process tests cannot see them.

The spec 2 projects are copies of a real fixture project with one line added
inside a table, so the packages' paths exist and the file still loads.
"""

from pathlib import Path

import os
import pytest
import shutil
import subprocess
import sys


RESOURCES = Path(__file__).parent.parent.parent / "_resources"
SPEC2_PROJECT = RESOURCES / "fake-multi-package"
SPEC1_FIXTURES = RESOURCES / "repository_toml"

RUN = (
    "import sys; from repoplone.cli import app; "
    "sys.argv = ['repoplone', *sys.argv[1:]]; app()"
)


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    # The arguments are fixed by the tests: only the folder varies.
    return subprocess.run(  # noQA: S603
        [sys.executable, "-c", RUN, *args],
        cwd=root,
        capture_output=True,
        text=True,
        env={**os.environ, "COLUMNS": "200"},
        check=False,
    )


@pytest.fixture
def spec2_project(tmp_path):
    """Return a callable copying the spec 2 project, with a line added under a name.

    The line goes right after the first line that matches ``after_line``, so it
    lands inside that table.
    """

    def func(after_line: str = "", new_line: str = "") -> Path:
        root = tmp_path / "project"
        shutil.copytree(SPEC2_PROJECT, root)
        if after_line:
            path = root / "repository.toml"
            text = path.read_text()
            assert text.count(after_line) == 1, after_line
            path.write_text(text.replace(after_line, f"{after_line}\n{new_line}"))
        return root

    return func


@pytest.fixture
def spec1_project(repository_toml_factory, tmp_path) -> Path:
    """Return a spec 1 file written to a folder of its own."""

    def func(filename: str) -> Path:
        root = repository_toml_factory(f"repository_toml/{filename}")
        (root / "version.txt").write_text("1.0.0a0\n")
        (root / "CHANGELOG.md").write_text(
            "# Changelog\n\n<!-- towncrier release notes start -->\n"
        )
        return root

    return func


def test_spec1_managed_by_uv_is_printed_with_the_migrate_hint(spec1_project):
    root = spec1_project("deprecated_100.toml")
    result = _run(root, "settings", "dump")
    assert "Setting repository.managed_by_uv" in result.stderr
    assert "repoplone settings migrate" in result.stderr
    assert "DeprecationWarning" not in result.stderr


def test_spec1_string_compose_is_printed(spec1_project):
    root = spec1_project("old-compose.toml")
    result = _run(root, "settings", "dump")
    assert "Setting repository.compose as `str`" in result.stderr


def test_unknown_package_key_is_printed_as_a_warning(spec2_project):
    root = spec2_project('name = "acme.core"', "publsh = true")
    result = _run(root, "settings", "dump")
    assert result.returncode == 0
    assert "[[package]] #1 (acme.core): unknown key 'publsh'" in result.stderr


def test_plone_versions_on_a_node_package_is_printed(spec2_project):
    root = spec2_project('name = "@acme/volto-core"', 'plone_versions = ["6.1"]')
    result = _run(root, "settings", "dump")
    assert result.returncode == 0
    assert (
        "[[package]] #3 (@acme/volto-core): 'plone_versions' does not apply "
        "to a node-volto package."
    ) in result.stderr


def test_clean_spec2_file_prints_no_warning(spec2_project):
    """The only warning a clean file may print is the ``publish`` deprecation.

    The fixture sets ``publish`` on its packages, which still works and warns.
    """
    result = _run(spec2_project(), "settings", "dump")
    assert result.returncode == 0
    warnings = [line for line in result.stderr.splitlines() if "│ - " in line]
    assert warnings, "population guard: the fixture sets publish"
    assert all("publish is deprecated" in line for line in warnings)


def test_warnings_print_in_a_box_after_the_output(spec2_project):
    """Warnings go in one box after the output, without Python's source context."""
    result = _run(spec2_project(), "settings", "dump")
    assert result.returncode == 0
    lines = result.stderr.splitlines()
    assert lines, "population guard: the fixture sets publish"
    assert lines[0].startswith("╭─ Warnings ")
    assert lines[-1].startswith("╰")
    assert "UserWarning" not in result.stderr
    assert "warnings.warn(" not in result.stderr
    bullets = [line for line in lines if "│ - " in line]
    assert len(bullets) == len(set(bullets))
    # The JSON on standard output stays parseable.
    assert result.stdout.lstrip().startswith("{")


def test_warnings_box_follows_the_help_of_a_group(spec2_project):
    # Both streams go to one pipe, so the output keeps the order of the writes.
    result = subprocess.run(  # noQA: S603
        [sys.executable, "-c", RUN, "settings"],
        cwd=spec2_project(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={**os.environ, "COLUMNS": "200", "PYTHONUNBUFFERED": "1"},
        check=False,
    )
    output = result.stdout
    assert "Usage: " in output
    assert "╭─ Warnings " in output
    assert output.index("Usage: ") < output.index("╭─ Warnings ")


def test_sanity_check_reports_the_schema_problem_and_exits_one(spec2_project):
    root = spec2_project('name = "@acme/volto-core"', 'plone_versions = ["6.1"]')
    result = _run(root, "settings", "sanity-check")
    assert result.returncode == 1
    # Rich would read [[package]] as markup unless the brackets are escaped.
    assert "[[package]] #3 (@acme/volto-core)" in result.stdout
    assert "plone_versions" in result.stdout


def test_sanity_check_does_not_repeat_its_problems_in_a_box(spec2_project):
    """sanity-check lists the problems and deprecations itself, so no box follows."""
    root = spec2_project('name = "acme.core"', "publsh = true")
    result = _run(root, "settings", "sanity-check")
    assert result.returncode == 1
    assert "unknown key 'publsh'" in result.stdout
    assert "publish is deprecated" in result.stdout
    assert "Warnings" not in result.stderr
    assert "unknown key 'publsh'" not in result.stderr


def test_clean_spec2_sanity_check_passes(spec2_project):
    result = _run(spec2_project(), "settings", "sanity-check")
    assert result.returncode == 0
    assert "Settings OK" in result.stdout
