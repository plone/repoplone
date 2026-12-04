from datetime import datetime
from pathlib import Path
from repoplone import _types as t
from repoplone import logger
from repoplone import utils
from repoplone.integrations.towncrier import Towncrier
from towncrier._builder import find_fragments
from towncrier._settings import load_config_from_options

import re


CHANGELOG_PLACEHOLDER = "<!-- towncrier release notes start -->"


def _cleanup_draft(text: str, include_version: bool = False) -> str:
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        if line.startswith("## "):
            idx += 0 if include_version else 1
            break
    text = "\n".join(lines[idx:])
    return text


def _prepare_section_changelog(text: str) -> str:
    """Prepare section changelog to be added to the project changelog."""
    text = _cleanup_draft(text)
    # Increase header levels
    text = text.replace("###", "####")
    if not text.strip():
        text = "\nNo significant changes.\n\n"
    return text


def _run_towncrier(config: Path, name: str, version: str, draft: bool = True) -> str:
    cwd = config.parent
    runner = Towncrier(cwd)
    result = runner.run(config=config, name=name, version=version, draft=draft)
    return result


def generate_section_changelogs(
    settings: t.RepositorySettings, version: str = ""
) -> dict[str, dict]:
    sections = {}
    config: t.TowncrierSettings = settings.towncrier
    for section in config.sections:
        config_path = section.path
        result = _run_towncrier(
            config_path, name=settings.name, version=version, draft=True
        )
        sections[section.section_id] = {
            "name": section.name,
            "changes": _prepare_section_changelog(result),
        }
    return sections


def _find_fragments(path: Path, towncrier_settings: Path) -> list[tuple[str, str]]:
    base_directory, config = load_config_from_options(path, towncrier_settings)
    _, fragments = find_fragments(base_directory, config, False)
    return fragments


def _cleanup_news(path: Path, towncrier_settings: Path):
    all_fragments = _find_fragments(path, towncrier_settings)
    for raw_fragment_path, _ in all_fragments:
        fragment_path = Path(raw_fragment_path).resolve()
        # Remove
        fragment_path.unlink()


def sections_owning_root(settings: t.RepositorySettings) -> set[str]:
    """Return the ids of sections whose package owns the repository changelog.

    A package declared at the repository root points its ``changelog`` at the
    repository changelog, so its own towncrier build writes that file. The
    aggregated entry must then leave it alone.

    :param settings: Repository settings.
    :returns: Section ids to skip when writing the repository changelog.
    """
    root = settings.changelogs.root
    return {
        section.section_id
        for section in settings.towncrier.sections
        if section.section_id != "repository" and section.changelog == root
    }


def _existing_entry(changelog_text: str, version: str) -> str:
    """Return the entry of ``version`` already in the changelog.

    The entry starts with a line ``## <version> (<date>)`` and ends before the
    next ``## `` heading. The space or the end of the line after the version
    keeps ``1.1.0`` from matching ``1.1.0.post1``.

    :param changelog_text: Contents of the repository changelog.
    :param version: Version whose entry to look for.
    :returns: The entry, without its trailing blank lines, or an empty string.
    """
    pattern = rf"^## {re.escape(version)}(\s|$)"
    start = re.search(pattern, changelog_text, flags=re.MULTILINE)
    if not start:
        return ""
    following = re.search(r"^## ", changelog_text[start.end() :], flags=re.MULTILINE)
    end = start.end() + following.start() if following else len(changelog_text)
    return changelog_text[start.start() : end].rstrip()


def repository_entry(settings: t.RepositorySettings, version: str) -> str:
    """Return the entry of ``version`` already in the repository changelog.

    A restart from the ``gh_release`` step skips the steps that write the
    entry, so the GitHub release body is read back from the changelog.

    :param settings: Repository settings.
    :param version: Version whose entry to return.
    :returns: The entry, or an empty string if the changelog has none.
    """
    root = settings.changelogs.root
    if not root.is_file():
        return ""
    return _existing_entry(root.read_text(), version)


# Update Changelog at root
def _update_project_changelog(
    settings: t.RepositorySettings,
    sections: dict[str, dict],
    draft: bool = True,
    version: str = "",
) -> tuple[str, str]:
    root_changelog = settings.changelogs.root
    changelog_text = root_changelog.read_text()
    if not draft and version and (entry := _existing_entry(changelog_text, version)):
        # The entry was written by an earlier run, such as the one this
        # repository step restarts. Writing it again would duplicate it, and
        # the news fragments it came from are gone already.
        logger.info(f"{root_changelog.name} already has the entry of {version}")
        return entry, changelog_text
    header = f"## {version} ({datetime.now():%Y-%m-%d})"
    new_entry = f"{header}\n"
    has_root = False
    owns_root = sections_owning_root(settings)
    written_sections = 0
    for section_id, section_data in sections.items():
        if section_id == "repository":
            has_root = True
        if not draft and section_id in owns_root:
            # This package's changelog *is* the repository changelog, and its
            # own towncrier build writes it. Adding a section here too would
            # report every change twice, under two different headings.
            continue
        written_sections += 1
        section_name = section_data["name"]
        # One blank line before each package section, and none after the
        # last one: the entry ends with its final line.
        text = section_data["changes"].rstrip()
        new_entry = f"{new_entry}\n### {section_name}\n{text}\n"
    new_entry = new_entry.rstrip("\n")

    text = f"{changelog_text}".replace(
        CHANGELOG_PLACEHOLDER, f"{CHANGELOG_PLACEHOLDER}\n{new_entry}"
    )
    if not draft and written_sections:
        if CHANGELOG_PLACEHOLDER not in changelog_text:
            # Writing would leave the file unchanged, and the cleanup below
            # would then delete the fragments the entry was built from.
            raise RuntimeError(
                f"{root_changelog.name} has no '{CHANGELOG_PLACEHOLDER}' line."
            )
        root_changelog.write_text(text)
        if has_root:
            # Cleanup top-level news folder
            _cleanup_news(settings.root_path, settings.towncrier.repository.path)

    return new_entry, text


def update_backend_changelog(
    settings: t.RepositorySettings,
    package: t.Package,
    draft: bool = True,
    version: str = "",
) -> str:
    """Build the changelog of one backend package.

    :param settings: Repository settings.
    :param package: Backend package to build the changelog for.
    :param draft: Whether to render a draft instead of writing the changelog.
    :param version: Version to render the changelog for.
    :returns: The rendered changelog, or an empty string for a disabled package.
    """
    if not package.enabled:
        return ""
    result = _run_towncrier(
        package.towncrier, name=package.name, version=version, draft=draft
    )
    if draft:
        result = _cleanup_draft(result, True)
    else:
        _copy_to_components(settings, package)
    return result


def _missing_copy_message(package_name: str, path: Path) -> str:
    return (
        f"Not copying the changelog of {package_name} to {path}: "
        "the file does not exist."
    )


def warn_missing_component_changelogs(settings: t.RepositorySettings) -> list[Path]:
    """Warn about the component changelogs a release would not write.

    A release copies a component's ``changelog_package`` changelog over
    ``<component path>/CHANGELOG.md`` only when that file exists, so a missing
    one is reported before the release, with the warning the release gives.

    :param settings: Repository settings.
    :returns: The missing files, one per component that names a package.
    """
    missing = []
    for component in settings.components:
        if not component.changelog_package:
            continue
        path = Path(component.path) / "CHANGELOG.md"
        if not path.exists():
            logger.warning(_missing_copy_message(component.changelog_package, path))
            missing.append(path)
    return missing


def _copy_to_components(settings: t.RepositorySettings, package: t.Package) -> None:
    """Copy a package changelog over the changelog of the components it feeds.

    A component names the package that feeds its ``CHANGELOG.md`` with
    ``changelog_package``. The implicit frontend is fed by the primary node
    package, as the frontend-wide changelog always was; a component without
    one gets no copy, and neither does a component without a changelog file.

    :param settings: Repository settings.
    :param package: The package whose changelog was just written.
    """
    package_changelog = Path(package.path) / "CHANGELOG.md"
    for component in settings.components:
        if component.changelog_package != package.name:
            continue
        component_changelog = Path(component.path) / "CHANGELOG.md"
        if component_changelog.exists():
            component_changelog.write_text(package_changelog.read_text())
        else:
            logger.warning(_missing_copy_message(package.name, component_changelog))


def update_frontend_changelog(
    settings: t.RepositorySettings,
    package: t.Package,
    draft: bool = True,
    version: str = "",
) -> str:
    """Build the changelog of one frontend package.

    Outside of a draft, the package changelog is also copied over the
    changelog of every component whose ``changelog_package`` it is.

    :param settings: Repository settings.
    :param package: Frontend package to build the changelog for.
    :param draft: Whether to render a draft instead of writing the changelog.
    :param version: Version to render the changelog for.
    :returns: The rendered changelog, or an empty string for a disabled package.
    """
    if not package.enabled:
        return ""
    result = _run_towncrier(
        package.towncrier, name=package.name, version=version, draft=draft
    )
    if draft:
        result = _cleanup_draft(result, True)
    else:
        _copy_to_components(settings, package)
    return result


def update_changelog(
    settings: t.RepositorySettings, draft: bool = True, version: str = ""
) -> tuple[str, str]:
    if draft and not version:
        version = utils.get_next_version(settings)
    sections = generate_section_changelogs(settings=settings, version=version)
    return _update_project_changelog(
        settings=settings, sections=sections, version=version, draft=draft
    )
