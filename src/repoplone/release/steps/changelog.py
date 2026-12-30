from repoplone.release import _types as t
from repoplone.release.steps.version import draft_version
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from typing import Any


def step_prepare_changelog(
    step_id: str,
    title: str,
    settings: t.RepositorySettings,
    state: t.PipelineState,
    **kwargs: Any,
) -> bool:
    # Changelog
    ## First display the changelog, named after the version its keyword resolves to.
    ## Without a computable version the draft falls back to the current one.
    # The draft only shows the changes: the release entry is drafted once the
    # version is known, see ``repoplone.release.state``.
    new_entries, _ = chgutils.update_changelog(
        settings, draft=True, version=draft_version(state)
    )
    text = f"{'=' * 50}\n{new_entries}\n{'=' * 50}"
    dutils.indented_print(text)
    return dutils.check_confirm()
