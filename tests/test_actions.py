"""Cover the composite actions in ``actions/``.

The workflow ``actions.yml`` runs them on GitHub. These tests check what can
fail before that: the metadata of each action and the script that chooses
which repoplone they run.
"""

from pathlib import Path

import pytest
import re
import shutil
import subprocess
import yaml


ROOT = Path(__file__).parent.parent
ACTIONS = ROOT / "actions"
SCRIPT = ACTIONS / "scripts" / "repoplone-from.sh"
ACTION_FILES = sorted(ACTIONS.glob("*/action.yml"))
PINNED = re.compile(r"^[^@\s]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")


def _from(**env: str) -> subprocess.CompletedProcess:
    """Run the script with only the given environment variables.

    :param env: ``REPOPLONE_VERSION``, ``ACTION_REF`` or ``ACTION_PATH``.
    :returns: The finished process.
    """
    bash = shutil.which("bash")
    assert bash, "bash is needed to run the script"
    return subprocess.run(  # noQA: S603
        [bash, str(SCRIPT)],
        env={"PATH": "/usr/bin:/bin", **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_both_actions_are_found():
    """Population guard: the metadata tests below run on two files."""
    assert [path.parent.name for path in ACTION_FILES] == ["packages", "settings"]


@pytest.mark.parametrize(
    "env,expected",
    [
        ({"REPOPLONE_VERSION": "2.0.0a5"}, "repoplone==2.0.0a5"),
        ({"REPOPLONE_VERSION": "v2.1.0"}, "repoplone==2.1.0"),
        ({"REPOPLONE_VERSION": "2.0.0rc1.post1"}, "repoplone==2.0.0rc1.post1"),
        ({"REPOPLONE_VERSION": "/home/runner/work/x/x"}, "/home/runner/work/x/x"),
        ({"REPOPLONE_VERSION": "repoplone>=2.0.0a4"}, "repoplone>=2.0.0a4"),
        (
            {
                "ACTION_PATH": (
                    "/home/runner/work/_actions/plone/repoplone/2.0.0a5/actions/settings"
                ),
                "ACTION_REF": "main",
            },
            "repoplone==2.0.0a5",
        ),
        ({"ACTION_REF": "2.0.0a5"}, "repoplone==2.0.0a5"),
        (
            {
                "REPOPLONE_VERSION": "2.0.0",
                "ACTION_PATH": "/x/_actions/plone/repoplone/2.0.0a5/actions/packages",
            },
            "repoplone==2.0.0",
        ),
    ],
)
def test_the_repoplone_to_run(env: dict, expected: str):
    result = _from(**env)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{expected}\n"


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"ACTION_REF": "main"},
        {"ACTION_PATH": "/x/_actions/plone/repoplone/main/actions/settings"},
        {
            "ACTION_PATH": (
                "/x/_actions/plone/repoplone/"
                "0123456789abcdef0123456789abcdef01234567/actions/settings"
            )
        },
        # A local `uses: ./actions/settings` has no `_actions` folder.
        {"ACTION_PATH": "/home/runner/work/repoplone/repoplone/actions/settings"},
    ],
)
def test_a_ref_that_is_not_a_version_is_an_error(env: dict):
    result = _from(**env)
    assert result.returncode == 1
    assert result.stdout == ""
    assert "::error::Cannot tell which repoplone to run" in result.stderr
    assert "Set the repoplone-version input." in result.stderr


@pytest.mark.parametrize("path", ACTION_FILES, ids=lambda path: path.parent.name)
def test_the_description_fits_the_marketplace(path: Path):
    """GitHub refuses a listing whose description reaches 125 characters."""
    assert len(yaml.safe_load(path.read_text())["description"]) < 125


@pytest.mark.parametrize("path", ACTION_FILES, ids=lambda path: path.parent.name)
def test_every_action_used_is_pinned_by_sha(path: Path):
    lines = [
        line.strip().removeprefix("- ").removeprefix("uses:").strip()
        for line in path.read_text().splitlines()
        if line.strip().removeprefix("- ").startswith("uses:")
    ]
    assert lines, "population guard"
    assert [line for line in lines if not PINNED.match(line)] == []


@pytest.mark.parametrize("path", ACTION_FILES, ids=lambda path: path.parent.name)
def test_outputs_read_steps_that_exist(path: Path):
    action = yaml.safe_load(path.read_text())
    ids = {step["id"] for step in action["runs"]["steps"] if "id" in step}
    for name, output in action["outputs"].items():
        match = re.fullmatch(
            r"\$\{\{ steps\.([\w-]+)\.outputs\.([\w-]+) \}\}", output["value"]
        )
        assert match, name
        assert match.group(1) in ids, name


@pytest.mark.parametrize("path", ACTION_FILES, ids=lambda path: path.parent.name)
def test_run_steps_read_inputs_through_env(path: Path):
    """An input expanded inside a script could run as shell code."""
    action = yaml.safe_load(path.read_text())
    scripts = [step["run"] for step in action["runs"]["steps"] if "run" in step]
    assert scripts, "population guard"
    assert [script for script in scripts if "${{" in script] == []
