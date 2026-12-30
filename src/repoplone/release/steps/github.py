from repoplone.release import _types as t
from repoplone.utils import _github as ghutils
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from typing import Any


def _release_body(settings: t.RepositorySettings, state: t.PipelineState) -> str:
    """Return the body of the GitHub release of the next version.

    When a section owns the repository changelog, the package's towncrier build
    has written its entry into the changelog file before this step runs, so the
    entry is read back from the file. When the file has no entry, the body is
    the heading alone, as the ``repository`` step has always left it. Otherwise
    the entry in ``state`` is the body: the one the ``repository`` step wrote,
    or, after a restart that skipped that step, the entry read back from the
    changelog.

    :param settings: Repository settings.
    :param state: Pipeline state, holding the entry drafted for the release.
    :returns: The Markdown body of the release.
    """
    owned = chgutils.sections_owning_root(settings)
    if not owned and state.changelog:
        return state.changelog
    if entry := chgutils.repository_entry(settings, state.next_version):
        return entry
    if owned and state.changelog:
        return state.changelog.splitlines()[0]
    return ""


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
        # The body read back from the file replaces the drafted entry, so a step
        # that runs after this one reads the text that was sent.
        state.changelog = _release_body(settings, state)
        msg = ghutils.create_release(
            settings,
            state.original_version,
            state.next_version,
            state.changelog,
        )
        dutils.indented_print(msg)
    else:
        dutils.indented_print(
            "- Skipping GitHub release creation as you do not have a GITHUB_TOKEN "
            "environment variable set or an authenticated `gh` CLI session"
        )
    return True
