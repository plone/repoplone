from repoplone import _types as rt
from repoplone.release import _types as t
from repoplone.release.state import package_version
from repoplone.utils import _git as gitutils
from repoplone.utils import display as dutils
from repoplone.utils import versions as vutils
from rich.markup import escape
from typing import Any


#: Commit message of the development version. ``{version}`` is replaced.
DEFAULT_MESSAGE = "Back to development: {version}"


def _set_package_version(package: rt.Package, version: str) -> None:
    """Write ``version`` to one package, in the format of its family."""
    if package.family == rt.FAMILY_NODE:
        vutils.update_frontend_version(package.path, version)
    else:
        vutils.update_backend_version(package.path, version)


def step_dev_version(
    step_id: str,
    title: str,
    settings: t.RepositorySettings,
    state: t.PipelineState,
    **kwargs: Any,
) -> bool:
    """Set the next development version, commit it and push the branch.

    The version follows the released one: ``1.4.11`` gives ``1.4.12.dev0``, and
    ``2.0.0b1`` gives ``2.0.0b2.dev0``. It goes to the ``version`` file and to
    every enabled package, in the format of its family. On a dry run nothing is
    written, committed or pushed.

    :param kwargs: ``message``, the commit message, where ``{version}`` stands
        for the development version. Default: :data:`DEFAULT_MESSAGE`.
    """
    dry_run = state.dry_run
    version = vutils.development_version(state.next_version)
    template: str = kwargs.get("message") or DEFAULT_MESSAGE
    message = template.replace("{version}", version)
    verb = "Would set" if dry_run else "Set"
    if not dry_run:
        settings.version_path.write_text(f"{version}\n")
    dutils.indented_print(f"- {verb} {settings.version_path.name} to {version}")
    for package in settings.packages:
        if not (package.enabled and package.family):
            continue
        family_version = package_version(package.family, version)
        if not dry_run:
            _set_package_version(package, family_version)
        dutils.indented_print(f"- {verb} {package.name} to {family_version}")
    # A message such as "... [skip ci]" is not Rich markup.
    shown = escape(repr(message))
    if dry_run:
        dutils.indented_print(f"- Skipped committing {shown}")
        return True
    repo = gitutils.repo_for_project(settings.root_path)
    gitutils.commit_and_push(repo, message)
    dutils.indented_print(f"- Committed {shown} and pushed the branch")
    return True
