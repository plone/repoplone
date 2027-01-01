"""Cover the push and the version tag lookup against real git repositories.

The remote is a bare repository on disk. A ``pre-receive`` hook that exits 1
makes it refuse every push, as a branch protection rule or a missing
permission does.
"""

from git import Repo
from pathlib import Path
from repoplone.utils import _git as gitutils

import pytest


def _commit(repo: Repo, name: str) -> None:
    path = Path(repo.working_tree_dir) / name
    path.write_text(name + "\n")
    repo.index.add([name])
    repo.index.commit(f"Add {name}")


@pytest.fixture
def remote_and_clone(tmp_path):
    """A bare remote, and a clone with one commit pushed to it."""
    bare = tmp_path / "remote.git"
    Repo.init(bare, bare=True)
    work = tmp_path / "work"
    repo = Repo.init(work, initial_branch="main")
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test")
        config.set_value("user", "email", "test@example.com")
    _commit(repo, "first.txt")
    repo.create_remote("origin", str(bare))
    # Track the remote as a release clone does: a plain push needs an upstream.
    repo.git.push("-q", "-u", "origin", "main")
    return bare, repo


def _reject_pushes(bare: Path) -> None:
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)


def test_push_changes_pushes_the_branch(remote_and_clone):
    _, repo = remote_and_clone
    _commit(repo, "second.txt")
    gitutils.push_changes(repo)
    assert repo.git.rev_parse("origin/main") == repo.head.commit.hexsha


def test_a_rejected_push_raises(remote_and_clone):
    """The remote refuses the branch: the push must not pass for a success."""
    bare, repo = remote_and_clone
    _commit(repo, "second.txt")
    _reject_pushes(bare)
    with pytest.raises(RuntimeError, match="Push to origin failed"):
        gitutils.push_changes(repo)


def test_a_rejected_tag_push_raises(remote_and_clone):
    bare, repo = remote_and_clone
    _reject_pushes(bare)
    tag = repo.create_tag("1.1.0", message="Release 1.1.0")
    with pytest.raises(RuntimeError, match="Push to origin failed"):
        gitutils.push_changes(repo, tag)


def test_finish_release_fails_when_the_push_is_rejected(remote_and_clone):
    bare, repo = remote_and_clone
    repo.git.config("user.name", "Test")
    repo.git.config("user.email", "test@example.com")
    (Path(repo.working_tree_dir) / "first.txt").write_text("changed\n")
    _reject_pushes(bare)
    with pytest.raises(RuntimeError, match="Push to origin failed"):
        gitutils.finish_release(repo, "1.1.0")


def test_finish_release_can_leave_the_branch_unpushed(remote_and_clone):
    """The tag is pushed, the branch is left to a later step."""
    _, repo = remote_and_clone
    pushed = repo.git.rev_parse("origin/main")
    (Path(repo.working_tree_dir) / "first.txt").write_text("changed\n")
    gitutils.finish_release(repo, "1.1.0", push_branch=False)
    assert repo.git.ls_remote("--tags", "origin", "1.1.0")
    repo.git.fetch("origin")
    assert repo.git.rev_parse("origin/main") == pushed != repo.head.commit.hexsha


def test_commit_and_push_commits_and_pushes(remote_and_clone):
    _, repo = remote_and_clone
    (Path(repo.working_tree_dir) / "first.txt").write_text("changed\n")
    gitutils.commit_and_push(repo, "Back to development: 1.1.1.dev0")
    assert repo.head.commit.message.strip() == "Back to development: 1.1.1.dev0"
    assert repo.git.rev_parse("origin/main") == repo.head.commit.hexsha


def test_commit_and_push_only_pushes_a_clean_tree(remote_and_clone):
    """A restart after a failed push finds the commit made already."""
    _, repo = remote_and_clone
    _commit(repo, "second.txt")
    gitutils.commit_and_push(repo, "Back to development: 1.1.1.dev0")
    assert repo.head.commit.message.strip() == "Add second.txt"
    assert repo.git.rev_parse("origin/main") == repo.head.commit.hexsha


def _tag_at(repo: Repo, name: str, date: str) -> None:
    """Create an annotated tag with a fixed date, so the order is certain."""
    with repo.git.custom_environment(GIT_COMMITTER_DATE=date):
        repo.create_tag(name, message=f"Release {name}")


def test_latest_version_tag_is_the_newest_created_version(remote_and_clone):
    """The tag created last wins, even when its name sorts lower."""
    _, repo = remote_and_clone
    _tag_at(repo, "1.1.0", "2020-01-01T00:00:00+0000")
    _commit(repo, "second.txt")
    _tag_at(repo, "1.0.5", "2021-01-01T00:00:00+0000")
    _commit(repo, "third.txt")
    assert gitutils.latest_version_tag(repo) == "1.0.5"


def test_latest_version_tag_skips_the_excluded_tag(remote_and_clone):
    """A release that is tagged already does not count as its own predecessor."""
    _, repo = remote_and_clone
    _tag_at(repo, "1.0.0", "2020-01-01T00:00:00+0000")
    _commit(repo, "second.txt")
    _tag_at(repo, "1.1.0", "2021-01-01T00:00:00+0000")
    assert gitutils.latest_version_tag(repo) == "1.1.0"
    assert gitutils.latest_version_tag(repo, exclude="1.1.0") == "1.0.0"


def test_latest_version_tag_skips_names_that_are_not_versions(remote_and_clone):
    _, repo = remote_and_clone
    repo.create_tag("1.0.0", message="Release 1.0.0")
    _commit(repo, "second.txt")
    repo.create_tag("v2", message="Not a version")
    assert gitutils.latest_version_tag(repo) == "1.0.0"


def test_latest_version_tag_ignores_tags_not_reachable_from_head(remote_and_clone):
    _, repo = remote_and_clone
    repo.create_tag("1.0.0", message="Release 1.0.0")
    _commit(repo, "second.txt")
    repo.create_tag("2.0.0", message="Release 2.0.0")
    repo.git.checkout("-q", "HEAD~1")
    assert gitutils.latest_version_tag(repo) == "1.0.0"


def test_latest_version_tag_is_empty_without_tags(remote_and_clone):
    _, repo = remote_and_clone
    assert gitutils.latest_version_tag(repo) == ""
