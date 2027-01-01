from repoplone.release import _types as t
from repoplone.utils import _git as gitutils
from repoplone.utils import display as dutils
from typing import Any


def step_update_git(
    step_id: str,
    title: str,
    settings: t.RepositorySettings,
    state: t.PipelineState,
    **kwargs: Any,
) -> bool:
    """Commit the release, tag it, and push the tag and the branch.

    :param kwargs: ``push_branch``, default true. False leaves the branch to a
        later step, such as ``dev_version``: the tag is pushed all the same.
    """
    push_branch: bool = kwargs.get("push_branch", True)
    if not state.dry_run:
        repo = gitutils.repo_for_project(settings.root_path)
        gitutils.finish_release(repo, state.next_version, push_branch=push_branch)
        dutils.indented_print(f"- Created tag {state.next_version}")
    else:
        dutils.indented_print(f"- Skipped creating tag {state.next_version}")
    if not push_branch:
        dutils.indented_print("- Left the push of the branch to a later step")
    return True
