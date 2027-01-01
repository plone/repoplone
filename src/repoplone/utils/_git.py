from git import InvalidGitRepositoryError
from git import PushInfo
from git import Remote
from git import RemoteReference
from git import Repo
from git import Tag
from packaging.version import InvalidVersion
from packaging.version import Version as PyPIVersion
from pathlib import Path
from repoplone import logger


def _initialize_repo_for_project(path: Path) -> Repo:
    """Return the repository for a project."""
    repo = Repo.init(path)
    return repo


def repo_for_project(path: Path) -> Repo:
    """Return the repository for a project."""
    repo = Repo(path)
    return repo


def _get_remote(repo: Repo) -> Remote | None:
    try:
        origin = repo.remote("origin")
    except ValueError:
        logger.debug("No origin for this repo")
        origin = None
    return origin


def remote_origin(path: Path) -> str:
    """Return the url for the remote origin."""
    try:
        repo = repo_for_project(path)
        origin = _get_remote(repo)
    except InvalidGitRepositoryError:
        origin = None
    return origin.url if origin else ""


def _push_errors(infos: list[PushInfo]) -> list[str]:
    """Return the summaries of the pushes that the remote refused or failed.

    :param infos: The results of ``Remote.push``.
    :returns: One summary per failed push, empty when every push went through.
    """
    failed = PushInfo.REJECTED | PushInfo.REMOTE_REJECTED
    failed |= PushInfo.REMOTE_FAILURE | PushInfo.ERROR
    return [
        info.summary.strip() or "the remote refused the push"
        for info in infos
        if info.flags & failed
    ]


def push_changes(repo: Repo, ref: Tag | None = None):
    """Push the branch, or a tag, to ``origin``.

    :param repo: Repository to push from.
    :param ref: Tag to push. When empty, the current branch is pushed.
    :raises RuntimeError: if the remote refuses the push.
    """
    if not (origin := _get_remote(repo)):
        return
    infos = origin.push(ref) if ref else origin.push()
    if errors := _push_errors(infos):
        raise RuntimeError(f"Push to origin failed: {'; '.join(errors)}")


def latest_version_tag(repo: Repo, exclude: str = "") -> str:
    """Return the latest tag reachable from HEAD that is a version.

    A tag counts when it is written exactly as its version, such as ``1.0.0``
    or ``2.0.0a2``: a tag such as ``v1.0.0`` is not a version for this purpose.
    The most recently created tag comes first.

    :param repo: Repository to read the tags of.
    :param exclude: A tag to skip, such as the version being released.
    :returns: The tag name, or an empty string when there is none.
    """
    names = repo.git.tag("--merged", "HEAD", "--sort=-creatordate").splitlines()
    for name in names:
        if name == exclude:
            continue
        try:
            canonical = str(PyPIVersion(name))
        except InvalidVersion:
            continue
        if canonical == name:
            return name
    return ""


def branch_upstream(repo: Repo) -> RemoteReference | None:
    """Return the upstream branch of the current branch.

    :param repo: Repository to read the branch of.
    :returns: The remote branch the current branch tracks, or None when HEAD is
        detached or the branch has no upstream.
    """
    if repo.head.is_detached:
        return None
    return repo.active_branch.tracking_branch()


def fetch_remote(repo: Repo, remote_name: str):
    """Fetch a remote, which updates its remote-tracking branches.

    :param repo: Repository to fetch into.
    :param remote_name: Name of the remote, such as ``origin``.
    :raises GitCommandError: if the fetch fails, for example offline.
    """
    repo.git.fetch(remote_name)


def ahead_behind(repo: Repo, upstream: str) -> tuple[int, int]:
    """Count the commits HEAD has and lacks compared with another ref.

    :param repo: Repository to compare in.
    :param upstream: The ref to compare with, such as ``origin/main``.
    :returns: The number of commits HEAD has that the ref lacks (ahead), and
        the number the ref has that HEAD lacks (behind).
    """
    counts = repo.git.rev_list("--left-right", "--count", f"HEAD...{upstream}")
    ahead, behind = counts.split()
    return int(ahead), int(behind)


def commit_pending_changes(repo: Repo, message: str):
    git_cmd = repo.git
    git_cmd.commit("-am", message)


def repo_has_version(repo: Repo, version: str) -> bool:
    # Fetch existing tags
    origin = _get_remote(repo)
    if origin:
        origin.fetch()
    # List tags
    tags: list[Tag] = repo.tags
    names = [tag.name for tag in tags]
    return bool(version in names)


def create_version_tag(repo: Repo, version: str, message: str) -> Tag:
    # Create tag
    tag = repo.create_tag(version, message=message)
    # Push tag
    push_changes(repo, tag)
    return tag


def finish_release(repo: Repo, version: str, push_branch: bool = True) -> Tag:
    """Commit the release, create its tag and push them.

    :param repo: Repository of the project.
    :param version: Version released, also the tag name.
    :param push_branch: Whether to push the branch after the tag. A later step,
        such as ``dev_version``, pushes it otherwise.
    :returns: The tag.
    """
    message = f"Release {version}"
    commit_pending_changes(repo, message)
    tag = create_version_tag(repo, version, message)
    if push_branch:
        push_changes(repo)
    return tag


def commit_and_push(repo: Repo, message: str):
    """Commit every tracked change, when there is one, and push the branch.

    A restart after a failed push finds the commit made already: only the push
    runs then.

    :param repo: Repository of the project.
    :param message: Message of the commit.
    :raises RuntimeError: if the remote refuses the push.
    """
    if repo.is_dirty(untracked_files=False):
        commit_pending_changes(repo, message)
    push_changes(repo)
