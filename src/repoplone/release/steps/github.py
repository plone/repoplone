from repoplone.release import _types as t
from repoplone.utils import _github as ghutils
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from typing import Any


def _release_body(settings: t.RepositorySettings, version: str) -> str:
    """Return the body of the GitHub release of ``version``.

    When a section owns the repository changelog, the package's towncrier build
    has written its entry into the changelog file before this step runs, while
    the stored entry is only the heading. Otherwise the stored entry is the
    body, and a restart from this step, which skipped the steps that write it,
    reads it back from the changelog.

    :param settings: Repository settings.
    :param version: Version of the release.
    :returns: The Markdown body of the release.
    """
    if chgutils.sections_owning_root(settings) or not settings._tmp_changelog:
        return chgutils.repository_entry(settings, version) or settings._tmp_changelog
    return settings._tmp_changelog


def step_gh_release(
    step_id: str,
    title: str,
    settings: t.RepositorySettings,
    state: t.PipelineState,
    **kwargs: Any,
) -> bool:
    if state.dry_run:
        dutils.indented_print("- Skipping GitHub release creation")
        return True
    try:
        check_token = ghutils.check_token(settings)
    except ValueError:
        # The preflight check already warned about it. By now the release is
        # tagged and pushed: failing here would report a release that
        # happened as a failure.
        dutils.indented_print(
            "- Skipping GitHub release creation: origin is not a GitHub repository."
        )
        return True
    if check_token:
        settings._tmp_changelog = _release_body(settings, state.next_version)
        msg = ghutils.create_release(
            settings, state.original_version, state.next_version
        )
        dutils.indented_print(msg)
    else:
        dutils.indented_print(
            "- Skipping GitHub release creation as you do not have a GITHUB_TOKEN "
            "environment variable set or an authenticated `gh` CLI session"
        )
    return True
