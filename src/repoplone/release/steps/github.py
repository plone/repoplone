from repoplone.release import _types as t
from repoplone.utils import _github as ghutils
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from typing import Any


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
        if not settings._tmp_changelog:
            # A restart from this step skipped the steps that write the entry.
            settings._tmp_changelog = chgutils.repository_entry(
                settings, state.next_version
            )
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
