from repoplone import _types as t
from repoplone.utils import display as dutils
from repoplone.utils._git import repo_for_project

import httpx
import os
import re
import shutil
import subprocess
import sys


# A GitHub remote: scp-like (git@github.com:owner/repo), HTTPS or ssh://, with
# an optional user, an optional .git suffix and an optional trailing slash.
REMOTE_PATTERN = (
    r"^(?:(?:https?|ssh)://)?(?:[^@/]+@)?github\.com[:/]"
    r"(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$"
)

# Cache of the token obtained from the gh CLI (and whether the user was asked).
_gh_cli_token_cache: dict = {"asked": False, "token": None}


def _reset_gh_cli_token_cache() -> None:
    """Reset the cached gh CLI token, mostly useful for tests."""
    _gh_cli_token_cache["asked"] = False
    _gh_cli_token_cache["token"] = None


def _token_from_gh_cli() -> str | None:
    """Return a GitHub token from an authenticated ``gh`` CLI session.

    The user is asked, once per session, if repoplone may reuse the token from
    the GitHub CLI. Returns ``None`` if the CLI is missing, there is no
    authenticated session, the user declines, or the run is not interactive
    (we do not want to prompt, or silently reuse credentials, in scripts).
    A run that answers yes for the user, ``release --yes``, counts as not
    interactive.
    """
    if _gh_cli_token_cache["asked"]:
        return _gh_cli_token_cache["token"]
    _gh_cli_token_cache["asked"] = True
    if not sys.stdin.isatty() or dutils.answers_yes():
        # Answering yes for the user is no consent to reuse their credentials.
        return None
    gh_path = shutil.which("gh")
    if not gh_path:
        return None
    try:
        process = subprocess.run(  # noQA: S603
            [gh_path, "auth", "token"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    token = process.stdout.strip()
    if process.returncode != 0 or not token:
        return None
    question = (
        "[bold yellow]GITHUB_TOKEN is not set.[/bold yellow] Use the token from "
        "your authenticated `gh` CLI session instead?"
    )
    if not dutils.confirm(question):
        dutils.indented_print("- Not using the `gh` CLI token")
        return None
    _gh_cli_token_cache["token"] = token
    dutils.indented_print("- Using the token from the `gh` CLI session")
    return token


def get_token() -> str | None:
    """Return the GitHub token, either from GITHUB_TOKEN or the ``gh`` CLI."""
    return os.getenv("GITHUB_TOKEN") or _token_from_gh_cli()


def gh_session() -> httpx.Client | None:
    """Return a client with correct headers for a GitHub REST API call.

    The client follows redirects and waits up to 60 seconds for each request,
    so a slow answer does not fail a release that is already published. httpx
    drops the ``Authorization`` header when a redirect leaves the origin, so the
    token is not sent to another host. The caller closes the client.

    :returns: The client, or ``None`` when there is no GitHub token.
    """
    session = None
    if token := get_token():
        session = httpx.Client(
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            follow_redirects=True,
            timeout=httpx.Timeout(60.0),
        )
    return session


def _get_owner_repo(remote_origin: str) -> str:
    """Return OWNER/REPO from a remote_origin."""
    match = re.match(REMOTE_PATTERN, remote_origin.strip())
    if not match:
        raise ValueError(f"Not a valid GitHub repository {remote_origin}")
    return f"{match['owner']}/{match['repo']}"


def derive_issues_url(remote_origin: str) -> str:
    """Return the GitHub issues URL for ``remote_origin``, or an empty string.

    :param remote_origin: Git remote URL (HTTPS or SSH).
    :returns: ``https://github.com/<owner>/<repo>/issues`` when ``remote_origin``
        points at GitHub, otherwise an empty string.
    """
    try:
        owner_repo = _get_owner_repo(remote_origin)
    except ValueError:
        return ""
    return f"https://github.com/{owner_repo}/issues"


def check_token(settings: t.RepositorySettings) -> bool:
    """Check if this environment has the GITHUB_TOKEN set."""
    token = get_token()
    status = False
    if token and (session := gh_session()):
        remote_path = _get_owner_repo(settings.remote_origin)
        try:
            response = session.get(
                f"https://api.github.com/repos/{remote_path}/releases"
            )
        finally:
            session.close()
        status = response.status_code == 200
    return status


def release_target(settings: t.RepositorySettings) -> str:
    """Return the commit a GitHub release points at: the branch it runs on.

    A release made from a maintenance branch must not point at ``main``. With
    a detached HEAD there is no branch, so the commit itself is the target.

    :param settings: Repository settings.
    :returns: The active branch name, or the commit SHA of a detached HEAD.
    """
    repo = repo_for_project(settings.root_path)
    if repo.head.is_detached:
        return repo.head.commit.hexsha
    return repo.active_branch.name


def create_release(
    settings: t.RepositorySettings,
    original_version: str,
    next_version: str,
    changelog: str,
) -> str:
    """Create the GitHub release of ``next_version``.

    :param settings: Repository settings.
    :param original_version: Version before the release.
    :param next_version: Version released, also the tag name.
    :param changelog: Markdown body of the release.
    :returns: A message with the URL of the release, or why it was not created.
    :raises RuntimeError: if GitHub refuses the release.
    """
    if not check_token(settings):
        return (
            f"Release {next_version} not created because GITHUB_TOKEN "
            "is not present or does not have correct permissions"
        )
    remote_path = _get_owner_repo(settings.remote_origin)
    if session := gh_session():
        payload = {
            "tag_name": next_version,
            "target_commitish": release_target(settings),
            "name": next_version,
            "body": changelog,
            "draft": False,
            "prerelease": False,
            "generate_release_notes": False,
        }
        try:
            response = session.post(
                f"https://api.github.com/repos/{remote_path}/releases", json=payload
            )
        except httpx.HTTPError as exc:
            # Same outcome as a refused release: the tag is already pushed.
            raise RuntimeError(
                f"Release {next_version} failed to be created ({exc})"
            ) from exc
        finally:
            session.close()
        if response.status_code != 201:
            # The tag is already pushed: the release fails, and says why.
            data = response.json()
            raise RuntimeError(
                f"Release {next_version} failed to be created "
                f"({response.status_code} {data['message']})"
            )
        data = response.json()
        url = data.get("html_url")
        msg = f"Release {next_version} created at {url}"
    else:
        raise RuntimeError(f"Release {next_version} failed to be created.")
    return msg
