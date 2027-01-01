from . import changelog as chgutils
from ._git import ahead_behind
from ._git import branch_upstream
from ._git import fetch_remote
from ._git import latest_version_tag
from ._git import repo_for_project
from ._git import repo_has_version
from ._github import check_token as gh_check_token
from ._path import change_cwd
from .changelog import update_backend_changelog
from .changelog import update_frontend_changelog
from .python_release import list_release_files
from .python_release import remove_release_files
from .versions import convert_python_node_version
from .versions import get_backend_version
from .versions import get_frontend_version
from .versions import suggested_next_versions
from .versions import update_backend_version
from .versions import update_frontend_version
from collections.abc import Iterable
from dataclasses import dataclass
from git import GitCommandError
from git import InvalidGitRepositoryError
from git import NoSuchPathError
from pathlib import Path
from repoplone import _types as t
from repoplone import logger
from repoplone.exceptions import RepoPloneExternalException
from repoplone.integrations.pocompile import PoCompile
from repoplone.integrations.release_it import ReleaseIt
from repoplone.integrations.uv import UV
from repoplone.utils.dependencies import versions as dep_versions


@dataclass
class ReleaseSanityCheckResult:
    errors: list[str]
    warnings: list[str]


def _publishing_packages(settings: t.RepositorySettings, family: str) -> list:
    """Return the enabled packages of a family that repoplone uploads itself.

    :param settings: Repository settings.
    :param family: Family, :data:`FAMILY_PYTHON` or :data:`FAMILY_NODE`.
    :returns: The packages with mode ``local``, in document order.
    """
    return [
        package
        for package in settings.packages_for(family)
        if package.enabled and package.publish
    ]


def _python_registry_errors(settings: t.RepositorySettings) -> list[str]:
    """Check uv's credentials for each index of the Python packages uploaded here.

    Authentication is per registry, not per package: each index is checked once.

    :param settings: Repository settings.
    :returns: The errors found.
    """
    packages = _publishing_packages(settings, t.FAMILY_PYTHON)
    if not packages:
        return []
    errors: list[str] = []
    uv = UV(packages[0].path)
    for index in dict.fromkeys(package.publishing_index for package in packages):
        if not uv.check_authentication(index):
            errors.append(f"You are not authenticated to PyPi using UV for {index}.")
    if not uv.check_version():
        errors.append(
            f"UV {uv.min_version} or higher is required to build Python packages."
        )
    return errors


def _node_registry_errors(settings: t.RepositorySettings) -> list[str]:
    """Check npm's credentials for each registry of the Node packages uploaded here.

    :param settings: Repository settings.
    :returns: The errors found.
    """
    packages = _publishing_packages(settings, t.FAMILY_NODE)
    if not packages:
        return []
    release_it = ReleaseIt(packages[0].path)
    return [
        f"You are not authenticated to NPM for {index}."
        for index in dict.fromkeys(package.publishing_index for package in packages)
        if not release_it.check_authentication(index)
    ]


def sanity_check(
    settings: t.RepositorySettings, step_ids: Iterable[str] | None = None
) -> ReleaseSanityCheckResult:
    """Check if apps needed for release are propertly configured.

    The GitHub token and origin are only checked when the ``gh_release`` step
    will run.

    :param settings: Repository settings.
    :param step_ids: Ids of the steps that will run. ``None`` checks every
        requirement, as when no restart or step list is known.
    :returns: The errors and warnings found.
    """
    errors: list[str] = []
    warnings: list[str] = []
    github_runs = step_ids is None or "gh_release" in step_ids
    errors.extend(_python_registry_errors(settings))
    errors.extend(_node_registry_errors(settings))
    if github_runs:
        try:
            gh_token = gh_check_token(settings)
        except ValueError:
            warnings.append(
                "Could not find a valid origin pointing to a GitHub repository."
                " GitHub release will be skipped."
            )
        else:
            if not gh_token:
                warnings.append(
                    "GITHUB_TOKEN is not present or does not have correct permissions."
                    " GitHub release will be skipped."
                    " Set the environment variable or authenticate with the `gh` CLI."
                )
    return ReleaseSanityCheckResult(errors=errors, warnings=warnings)


def _changelog_marker_error(settings: t.RepositorySettings) -> str:
    """Report a repository changelog that the release cannot write to.

    The ``repository`` step inserts the new entry after the towncrier start
    marker, then deletes the news fragments it came from. Without the marker
    nothing is inserted, and the fragments would still be deleted, losing the
    entry. Only a changelog that repoplone writes itself needs the marker: a
    package at the repository root writes it with its own towncrier build.

    :param settings: Repository settings.
    :returns: An error message, or an empty string.
    """
    owned = chgutils.sections_owning_root(settings)
    if all(section.section_id in owned for section in settings.towncrier.sections):
        return ""
    root = settings.changelogs.root
    if not root.is_file():
        return f"The repository changelog {root.name} does not exist."
    if chgutils.CHANGELOG_PLACEHOLDER not in root.read_text():
        return (
            f"The repository changelog {root.name} has no "
            f"'{chgutils.CHANGELOG_PLACEHOLDER}' line. Add it where new "
            "releases go."
        )
    return ""


def _uncommitted_files(settings: t.RepositorySettings) -> list[str]:
    """List the tracked files with uncommitted changes.

    The ``git`` step commits every tracked change, so these files would end up
    in the release commit. A folder that is not a git repository answers an
    empty list: the ``git`` step reports that on its own.

    :param settings: Repository settings.
    :returns: Paths, relative to the repository root, of the changed files.
    """
    try:
        repo = repo_for_project(settings.root_path)
    except (InvalidGitRepositoryError, NoSuchPathError):
        return []
    status = repo.git.status("--porcelain", "--untracked-files=no")
    return [line[3:] for line in status.splitlines() if line.strip()]


def _upstream_findings(
    settings: t.RepositorySettings, dry_run: bool = False, restart: bool = False
) -> tuple[list[str], list[str]]:
    """Compare the current branch with its upstream, after fetching it.

    A branch behind or diverged from its upstream would tag an old commit, or
    fail at push time after the release wrote its files: that is an error. A
    branch ahead of its upstream would push commits nobody reviewed, and a
    branch without an upstream has nothing to compare with: both are warnings,
    and the confirmation prompt decides. A dry run and a restart only warn,
    as for uncommitted files. A folder that is not a git repository answers
    nothing: the ``git`` step reports that on its own.

    :param settings: Repository settings.
    :param dry_run: Whether the release is a dry run.
    :param restart: Whether the release restarts with ``--start-step``.
    :returns: The errors and the warnings found.
    """
    try:
        repo = repo_for_project(settings.root_path)
    except (InvalidGitRepositoryError, NoSuchPathError):
        return [], []
    if repo.head.is_detached:
        return [], [
            "HEAD is detached: there is no upstream branch to compare with the remote."
        ]
    upstream = branch_upstream(repo)
    if upstream is None:
        branch = repo.active_branch.name
        return [], [
            f"Branch {branch} has no upstream branch: there is nothing to compare"
            " with the remote."
        ]
    try:
        fetch_remote(repo, upstream.remote_name)
    except GitCommandError:
        return [], [
            f"Could not fetch {upstream.remote_name}, so the branch was not compared"
            f" with {upstream.name}. Check the network and your credentials."
        ]
    try:
        ahead, behind = ahead_behind(repo, upstream.name)
    except GitCommandError:
        return [], [
            f"Could not compare the branch with {upstream.name}: the comparison was"
            " skipped."
        ]
    if behind:
        diverged = f" and {ahead} ahead" if ahead else ""
        message = (
            f"The branch is {behind} commit(s) behind {upstream.name}{diverged}."
            " Pull or rebase it before releasing."
        )
        return ([], [message]) if dry_run or restart else ([message], [])
    if ahead:
        return [], [
            f"The branch is {ahead} commit(s) ahead of {upstream.name}: the release"
            " would push them along."
        ]
    return [], []


def readiness_check(
    settings: t.RepositorySettings, dry_run: bool = False, restart: bool = False
) -> ReleaseSanityCheckResult:
    """Check that the repository can take a release without losing work.

    :param settings: Repository settings.
    :param dry_run: Whether the release is a dry run, which writes nothing.
    :param restart: Whether the release restarts with ``--start-step``, after
        earlier steps already changed files on purpose.
    :returns: The errors and warnings found.
    """
    errors: list[str] = []
    warnings: list[str] = []
    if error := _changelog_marker_error(settings):
        errors.append(error)
    upstream_errors, upstream_warnings = _upstream_findings(
        settings, dry_run=dry_run, restart=restart
    )
    errors.extend(upstream_errors)
    warnings.extend(upstream_warnings)
    if changed := _uncommitted_files(settings):
        files = ", ".join(changed)
        if dry_run:
            warnings.append(
                f"These files have uncommitted changes: {files}."
                " A release will refuse to start until they are committed."
            )
        elif restart:
            warnings.append(
                f"These files have uncommitted changes: {files}."
                " The release commit will include them."
            )
        else:
            errors.append(
                f"These files have uncommitted changes: {files}."
                " Commit or stash them before releasing:"
                " the release commit includes every tracked change."
            )
    return ReleaseSanityCheckResult(errors=errors, warnings=warnings)


def already_published(package: t.Package, version: str) -> bool:
    """Report whether a registry already carries a version of a package.

    Restarting a release with ``--start-step`` re-runs a whole step, and a
    step now covers every package of its family. Without this check the
    packages that reached their registry before the failure would be uploaded
    again, and fail -- turning a restart into a second failure rather than a
    resumption.

    The check reads the package's publishing index. For PyPI and TestPyPI it
    reads their JSON API. For npm it reads the package document of the
    registry. Any other PyPI-style index has no reliable lookup, so it is not
    checked: a restart re-uploads there, and the registry rejects a duplicate.

    A registry that cannot be reached answers ``False``: publishing and
    letting the registry reject a duplicate is a better failure than skipping
    a package that was never published.

    :param package: Package about to be published.
    :param version: Version about to be published.
    :returns: Whether that version is already on the registry.
    """
    try:
        if package.family == t.FAMILY_PYTHON:
            api = dep_versions.pypi_json_api(package.publishing_index)
            if api is None:
                logger.info(
                    f"Not checking {package.publishing_index} for {package.name}: "
                    "repoplone cannot read its versions"
                )
                return False
            published = dep_versions.pypi_package_versions(package.name, api)
        else:
            published = dep_versions.npm_package_versions(
                package.name, package.publishing_index
            )
    except RepoPloneExternalException:
        return False
    return version in published


def version_before_release(settings: t.RepositorySettings, release_version: str) -> str:
    """Return the version the repository had before the release.

    A release that already wrote the version file holds the new version in it.
    The latest version tag reachable from HEAD is the old one, so it wins. The
    tag of ``release_version`` is skipped: a release that was tagged already
    must not count as its own predecessor. Without such a tag, the version
    file is the only source.

    :param settings: Repository settings.
    :param release_version: The version being released.
    :returns: The version before the release.
    """
    try:
        repo = repo_for_project(settings.root_path)
    except (InvalidGitRepositoryError, NoSuchPathError):
        return settings.version
    return latest_version_tag(repo, exclude=release_version) or settings.version


def _backend_is_at_version(package_path: Path, version: str) -> bool:
    """Return whether a backend package already declares ``version``."""
    return get_backend_version(package_path) == version


def release_backend(
    settings: t.RepositorySettings,
    package: t.Package,
    version: str,
    dry_run: bool,
    resume: bool = False,
):
    """Release one backend package.

    A restart from this step (``resume``) finds the package already at
    ``version`` when an earlier run set the version and built the changelog
    before it failed. Such a package is built and uploaded without setting the
    version or building the changelog again, which would fail.

    :param settings: Repository settings.
    :param package: Backend package to release.
    :param version: Version to release.
    :param dry_run: Whether to skip every write and upload.
    :param resume: Whether the run restarts from the release step.
    """
    package_name = package.name
    package_path = package.path
    if package.publish and not dry_run and already_published(package, version):
        logger.info(f"Skip {package_name} {version}: already published to PyPI")
        return
    if not dry_run:
        # Compile .po files to .mo files, which a dry run must not write
        pocompile = PoCompile(package_path)
        pocompile.run()
    # Update backend version
    uv = UV(package_path)
    if not dry_run:
        if resume and _backend_is_at_version(package_path, version):
            logger.info(f"Resume {package_name} {version}: version and changelog set")
        else:
            update_backend_version(package_path, version)
            update_backend_changelog(settings, package, dry_run, version)
    if not package.publish:
        return
    with change_cwd(package_path):
        logger.info(f"Build backend package {package_name}")
        if not dry_run:
            # Clean up dist folder
            existing_files = list_release_files()
            logger.debug(f"Found {len(existing_files)} files from previous builds")
            remove_release_files()

        # Build package using UV
        uv.build()
        if not dry_run:
            existing_files = list_release_files(version=version)
            logger.info(f"Publish backend package {package_name}")
            debug_msg = ", ".join([file.name for file in existing_files])
            logger.debug(f" - Files to be uploaded {debug_msg}")
            uv.publish(package.publishing_index)


def _frontend_is_at_version(package_path: Path, version: str) -> bool:
    """Return whether a frontend package already declares ``version``."""
    return get_frontend_version(package_path) == version


def release_frontend(
    settings: t.RepositorySettings,
    package: t.Package,
    project_version: str,
    dry_run: bool,
    resume: bool = False,
):
    """Release one frontend package.

    A restart from this step (``resume``) finds the package already at
    ``version`` when an earlier run set the version and built the changelog
    before it failed. Such a package is published without setting the version
    or building the changelog again: release-it runs with ``--no-increment``,
    and the changelog is left as it is.

    :param settings: Repository settings.
    :param package: Frontend package to release.
    :param project_version: Repository version, converted to a node version.
    :param dry_run: Whether to skip every write and upload.
    :param resume: Whether the run restarts from the release step.
    """
    version = convert_python_node_version(project_version)
    should_publish = package.publish
    volto_addon_name = package.name
    package_path = package.path
    action = "dry-release" if dry_run else "release"
    logger.debug(f"Frontend: {action} for package {volto_addon_name} ({version})")
    if should_publish and not dry_run and already_published(package, version):
        # Skip the package whole: release-it would re-tag it, and rebuilding
        # the changelog with its news fragments already consumed would add a
        # second, empty entry.
        logger.info(f"Skip {volto_addon_name} {version}: already published to npm")
        return
    resume_at_version = (
        resume and not dry_run and _frontend_is_at_version(package_path, version)
    )
    if not should_publish and not dry_run:
        if resume_at_version:
            logger.info(
                f"Resume {volto_addon_name} {version}: version and changelog set"
            )
            return
        # Just update version and changelog
        update_frontend_version(package_path, version)
        update_frontend_changelog(settings, package, dry_run, version)
    else:
        # Use release-it to release and publish
        release_it = ReleaseIt(package_path)
        release_it.run(
            dry_run=dry_run,
            publish=should_publish,
            version=version,
            bump=not resume_at_version,
            index=package.publishing_index,
        )


def valid_next_version(settings: t.RepositorySettings, next_version: str) -> bool:
    """Check if next version is valid."""
    is_valid = True
    repo = repo_for_project(settings.root_path)
    if repo:
        is_valid = not (repo_has_version(repo, next_version))
    return is_valid


def options_next_version(original_version: str) -> list[dict[str, str]]:
    """Return the list of options for the next version.

    An option is labelled with its version and its bump keyword, such as
    ``1.0.1 (micro)``. The release of a development version is a version of
    its own, labelled with the version only.
    """
    raw_options = suggested_next_versions(original_version)
    options = []
    for option in raw_options:
        key, value = next(iter(option.items()))
        options.append({key: value if key == value else f"{value} ({key})"})
    return options
