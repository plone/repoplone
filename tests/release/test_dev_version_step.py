"""Cover the ``dev_version`` step through ``repoplone release`` (#217).

The project releases to a bare repository on disk. Its ``post-receive`` hook
logs each ref it receives, in order, so the tests see what was pushed when.
"""

from git import Repo
from pathlib import Path
from repoplone.cli import app
from repoplone.utils import versions as vutils
from typer.testing import CliRunner

import json
import pytest


runner = CliRunner()

RELEASE_TABLE = """
[repository.release]
steps = [
    "changelog", "version", "repository", "release_python", "release_node", "git",
    "dev_version", "bye",
]

[repository.release.registry.git]
function = "git"
args = { push_branch = false }

[repository.release.registry.dev_version]
function = "dev_version"
args = { message = "Back to development: {version} [skip ci]" }
"""

#: Enough answers for the checks before the release and every question.
ANSWERS = "y\ny\ny\ny\n"

PACKAGE_JSON = Path("frontend/packages/fake-project/package.json")


@pytest.fixture
def released_project(
    bust_path_cache,
    test_internal_project,
    initialize_repo,
    set_environment_variables,
    tmp_path,
):
    """The fake project with the step, a bare origin and a log of its pushes."""
    set_environment_variables({})
    toml = test_internal_project / "repository.toml"
    toml.write_text(toml.read_text() + RELEASE_TABLE)
    repo = initialize_repo(test_internal_project)
    bare = tmp_path / "remote.git"
    Repo.init(bare, bare=True)
    repo.create_remote("origin", str(bare))
    branch = repo.active_branch.name
    repo.git.push("-q", "-u", "origin", branch)
    log = tmp_path / "pushes.log"
    hook = bare / "hooks" / "post-receive"
    hook.write_text(
        f'#!/bin/sh\nwhile read old new ref; do echo "$ref" >> {log}; done\n'
    )
    hook.chmod(0o755)
    return repo, branch, log


def test_release_pushes_the_dev_version_commit_last(released_project):
    repo, branch, log = released_project
    result = runner.invoke(app, ["release", "1.0.0a1"], input=ANSWERS)
    assert result.exit_code == 0, result.output
    assert "- Left the push of the branch to a later step" in result.output
    assert "- Set version.txt to 1.0.0a2.dev0" in result.output
    # Rich wraps the rest of the line at the width of the test terminal.
    assert "- Committed 'Back to development: 1.0.0a2.dev0 [skip ci]'" in (
        result.output
    )
    # The tag first, then the branch once, with the development version on top.
    assert log.read_text().splitlines() == [
        "refs/tags/1.0.0a1",
        f"refs/heads/{branch}",
    ]
    tip = repo.commit(f"origin/{branch}")
    assert tip.message.strip() == "Back to development: 1.0.0a2.dev0 [skip ci]"
    assert tip.parents[0].message.strip() == "Release 1.0.0a1"
    assert repo.commit("1.0.0a1") == tip.parents[0]
    assert not repo.is_dirty(untracked_files=False)


def test_release_sets_the_dev_version_in_each_family_format(released_project):
    repo, _, _ = released_project
    result = runner.invoke(app, ["release", "1.0.0a1"], input=ANSWERS)
    assert result.exit_code == 0, result.output
    root = Path(repo.working_tree_dir)
    assert (root / "version.txt").read_text() == "1.0.0a2.dev0\n"
    assert vutils.get_backend_version(root / "backend") == "1.0.0a2.dev0"
    package = json.loads((root / PACKAGE_JSON).read_text())
    assert package["version"] == "1.0.0-alpha.2.dev.0"


def test_dry_run_sets_and_commits_nothing(released_project):
    repo, _, log = released_project
    head = repo.head.commit
    result = runner.invoke(app, ["release", "--dry-run", "1.0.0a1"], input=ANSWERS)
    assert result.exit_code == 0, result.output
    assert "- Would set version.txt to 1.0.0a2.dev0" in result.output
    assert "- Would set fake-project to 1.0.0-alpha.2.dev.0" in result.output
    assert "Skipped committing 'Back to development: 1.0.0a2.dev0 [skip ci]'" in (
        result.output
    )
    root = Path(repo.working_tree_dir)
    assert (root / "version.txt").read_text().strip() == "1.0.0a0"
    assert repo.head.commit == head
    assert not log.exists()
