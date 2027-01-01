from repoplone.release import _types as t
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from repoplone.utils import release as release_utils
from repoplone.utils import versions as vutils
from typing import Any

import re


def _update_changelog(settings: t.RepositorySettings, state: t.PipelineState) -> None:
    """Update the root project changelog (skipped on dry-run).

    The entry written to the changelog is also the entry of the release in
    ``state.changelog``, which the GitHub release body uses. A package that
    owns the repository changelog writes its entry later, in its own release
    step: the entry in the state then stays the one drafted for the release.
    """
    dry_run = state.dry_run
    if not dry_run:
        new_entry, _ = chgutils.update_changelog(
            settings, draft=False, version=state.next_version
        )
        if not chgutils.sections_owning_root(settings):
            state.changelog = new_entry
    verb = "Would update" if dry_run else "Updated"
    dutils.indented_print(f"- {verb} {settings.changelogs.root} file")


def _update_version_file(
    settings: t.RepositorySettings, state: t.PipelineState
) -> None:
    """Write ``next_version`` to ``settings.version_path`` (skipped on dry-run)."""
    dry_run = state.dry_run
    version_file = settings.version_path
    if not dry_run:
        version_file.write_text(f"{state.next_version}\n")
    verb = "Would update" if dry_run else "Updated"
    dutils.indented_print(f"- {verb} {version_file} file")


IMAGE_LINE = re.compile(r"^\s*(-\s*)?image\s*:")


def bump_image_tags(text: str, prefix: str, original: str, new: str) -> str:
    """Replace the ``original`` version with ``new`` in image tags.

    Only ``image:`` lines change, and only those that mention ``prefix`` when
    one is set: other services, and versions written elsewhere in the file,
    keep their values. The version must be the whole tag, written after a
    ``:`` (``app-backend:1.0.0``) or as a variable default
    (``app-backend:${VERSION:-1.0.0}``).

    :param text: Contents of a compose file.
    :param prefix: The ``container_images_prefix`` of the repository.
    :param original: Version to replace.
    :param new: Version to write.
    :returns: The updated contents.
    """
    tag = re.compile(rf"(?<=[:-]){re.escape(original)}(?=[}}\"'\s]|$)")
    lines = text.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        if not IMAGE_LINE.match(line):
            continue
        if prefix and prefix not in line:
            continue
        lines[idx] = tag.sub(new, line)
    return "".join(lines)


def _compose_version(settings: t.RepositorySettings, state: t.PipelineState) -> str:
    """Return the version the image tags of the compose files carry.

    That is ``original_version``, unless it is a development version: no image
    has that tag, so the compose files still carry the previous release, which
    the latest version tag names.
    """
    original = state.original_version
    if vutils.is_dev_release(original):
        return release_utils.version_before_release(settings, state.next_version)
    return original


def _update_compose_files(
    settings: t.RepositorySettings, state: t.PipelineState
) -> None:
    """Replace the previous version with ``next_version`` in compose image tags.

    The previous version is ``original_version``, or the previous release when
    that is a development version. Each compose file in
    ``settings.compose_path`` is processed independently; missing files are
    reported but never created. Writes are skipped on dry-run.
    """
    dry_run = state.dry_run
    verb = "Would update" if dry_run else "Updated"
    for compose_file in settings.compose_path:
        if not (compose_file.exists() and compose_file.is_file()):
            dutils.indented_print(f"- No {compose_file} file to update")
            continue
        if not dry_run:
            contents = bump_image_tags(
                compose_file.read_text(),
                settings.container_images_prefix,
                _compose_version(settings, state),
                state.next_version,
            )
            compose_file.write_text(contents)
        dutils.indented_print(f"- {verb} {compose_file} file")


def step_update_repository(
    step_id: str,
    title: str,
    settings: t.RepositorySettings,
    state: t.PipelineState,
    **kwargs: Any,
) -> bool:
    """Update repository files for the new version.

    * Project Changelog
    * version.txt
    * docker-compose.yml (if exists)

    On dry-run the files are left untouched; only the planned actions are
    reported.
    """
    _update_changelog(settings, state)
    _update_version_file(settings, state)
    _update_compose_files(settings, state)
    return True
