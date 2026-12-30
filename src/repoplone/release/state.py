"""Fill the release state that the release steps and local steps read.

The entries and the packages of :class:`repoplone._types.PipelineState` are
known once the next version is. :func:`fill_release_state` runs then, before
any step that deletes news fragments, so an entry drafted from the fragments
is never lost. An entry already in a changelog file is read back instead,
which is what a restart needs.
"""

from repoplone import _types as rt
from repoplone.release import _types as t
from repoplone.utils import changelog as chgutils
from repoplone.utils import versions as vutils


def package_version(family: str, release_version: str) -> str:
    """Return ``release_version`` in the format of the package's family.

    :param family: Family of the package, :data:`FAMILY_PYTHON` or
        :data:`FAMILY_NODE`.
    :param release_version: Version of the release, in the Python format.
    :returns: The version a Node package takes, or the version itself.
    """
    if family == rt.FAMILY_NODE:
        return vutils.convert_python_node_version(release_version)
    return release_version


def _package_entry(
    settings: rt.RepositorySettings, package: rt.Package, version: str
) -> str:
    """Return the changelog entry of ``version`` of one package.

    The entry comes from the package changelog when it is there already, and
    is drafted from the fragments of the package otherwise.

    :param settings: Repository settings.
    :param package: Package whose entry to return.
    :param version: Version of the package, in its own format.
    :returns: The entry, in Markdown.
    """
    if entry := chgutils.file_entry(package.changelog, version):
        return entry
    if package.family == rt.FAMILY_NODE:
        return chgutils.update_frontend_changelog(
            settings, package, draft=True, version=version
        )
    return chgutils.update_backend_changelog(
        settings, package, draft=True, version=version
    )


def _release_package(
    settings: rt.RepositorySettings,
    state: t.PipelineState,
    package: rt.Package,
    skipped_families: set[str],
) -> t.ReleasePackage:
    """Return the state item of one enabled package.

    The package counts as published when its family's release step is skipped
    by a restart, since an earlier run released it. A dry run publishes
    nothing, and neither does a package whose mode leaves the upload to
    someone else.

    :param settings: Repository settings.
    :param state: Pipeline state of the run.
    :param package: Enabled package of the release.
    :param skipped_families: Families whose release step a restart skips.
    :returns: The item for the package.
    """
    version = package_version(package.family, state.next_version)
    published = (
        package.publish and not state.dry_run and package.family in skipped_families
    )
    return t.ReleasePackage(
        name=package.name,
        family=package.family,
        version=version,
        path=package.path,
        publishing_mode=package.publishing_mode,
        changelog=_package_entry(settings, package, version),
        published=published,
    )


def fill_release_state(
    settings: rt.RepositorySettings,
    state: t.PipelineState,
    skipped_families: set[str],
) -> None:
    """Fill ``state.changelog`` and ``state.packages`` for the next version.

    Called once the next version is known, before the first step that runs
    after it. A release step that uploads a package marks it as published with
    :func:`mark_published`.

    :param settings: Repository settings.
    :param state: Pipeline state, whose ``next_version`` must be set.
    :param skipped_families: Families whose release step a restart skips.
    """
    version = state.next_version
    state.changelog = chgutils.repository_entry(settings, version)
    if not state.changelog:
        state.changelog, _ = chgutils.update_changelog(
            settings, draft=True, version=version
        )
    state.packages = [
        _release_package(settings, state, package, skipped_families)
        for package in settings.packages
        if package.enabled and package.family
    ]


def mark_published(state: t.PipelineState, package: rt.Package) -> None:
    """Record whether a release step uploaded ``package``.

    Called once the release step has released the package. The package counts
    as published when its mode is ``local`` and the run is not a dry run:
    either it was uploaded now, or the registry already had the version.

    :param state: Pipeline state of the run.
    :param package: Package the release step has released.
    """
    published = package.publish and not state.dry_run
    for item in state.packages:
        if item.name == package.name and item.family == package.family:
            item.published = published
