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


HEADING_PATTERN = re.compile(r"^(#{1,6}) (.+)$", flags=re.MULTILINE)


def _first_heading_after_marker(changelog_text: str) -> re.Match | None:
    """Return the first heading below the towncrier start marker.

    The repository step writes each new entry right below the marker, so this
    heading is the newest entry when the changelog has one.

    :param changelog_text: Contents of the repository changelog.
    :returns: The match of that heading, or ``None``.
    """
    marker = changelog_text.find(CHANGELOG_PLACEHOLDER)
    start = marker + len(CHANGELOG_PLACEHOLDER) if marker != -1 else 0
    return HEADING_PATTERN.search(changelog_text, start)


def _entry_heading(changelog_text: str, version: str) -> re.Match | None:
    """Return the first heading, at any level, that carries ``version``.

    The version must be one whole token of the heading text, so ``1.0`` does
    not match ``1.0.1`` and ``1.1.0`` does not match ``1.1.0.post1``.

    :param changelog_text: Contents of the repository changelog.
    :param version: Version whose entry heading to look for.
    :returns: The match of the heading, or ``None``.
    """
    for match in HEADING_PATTERN.finditer(changelog_text):
        if version in match.group(2).split():
            return match
    return None


def _entry_end(changelog_text: str, heading: re.Match) -> int:
    """Return the position where the entry of ``heading`` ends.

    An entry ends before the next heading of the same or a higher level, so
    the deeper sub-headings of the entry stay in it.

    :param changelog_text: Contents of the repository changelog.
    :param heading: Match of the heading that starts the entry.
    :returns: The index where the entry ends.
    """
    level = len(heading.group(1))
    following = re.search(
        rf"^#{{1,{level}}} ", changelog_text[heading.end() :], flags=re.MULTILINE
    )
    return heading.end() + following.start() if following else len(changelog_text)


def _existing_entry(
    changelog_text: str, version: str, newest_only: bool = False
) -> str:
    """Return the entry of ``version`` already in the changelog.

    The entry starts with the first heading, at any level, that carries the
    version as a whole token, and ends before the next heading of the same or
    a higher level.

    With ``newest_only``, the heading must also be the first heading below the
    towncrier start marker. A restart checks for an entry it may have written
    itself, which is always the newest one. A heading that merely mentions the
    version, such as one in an older entry, is then not taken for an entry.

    :param changelog_text: Contents of the repository changelog.
    :param version: Version whose entry to look for.
    :param newest_only: Accept only the newest entry, below the marker.
    :returns: The entry, without its trailing blank lines, or an empty string.
    """
    heading = _entry_heading(changelog_text, version)
    if heading is None:
        return ""
    if newest_only:
        newest = _first_heading_after_marker(changelog_text)
        if newest is None or newest.start() != heading.start():
            return ""
    end = _entry_end(changelog_text, heading)
    return changelog_text[heading.start() : end].rstrip()


def file_entry(path: Path, version: str) -> str:
    """Return the entry of ``version`` already in a changelog file.

    :param path: Changelog file, such as the repository changelog or a package's.
    :param version: Version whose entry to return.
    :returns: The entry, or an empty string if the file is missing or has none.
    """
    if not path.is_file():
        return ""
    return _existing_entry(path.read_text(), version)


def repository_entry(settings: t.RepositorySettings, version: str) -> str:
    """Return the entry of ``version`` already in the repository changelog.

    A restart from the ``gh_release`` step skips the steps that write the
    entry, so the GitHub release body is read back from the changelog.

    :param settings: Repository settings.
    :param version: Version whose entry to return.
    :returns: The entry, or an empty string if the changelog has none.
    """
    return file_entry(settings.changelogs.root, version)


# Update Changelog at root
def _update_project_changelog(
    settings: t.RepositorySettings,
    sections: dict[str, dict],
    draft: bool = True,
    version: str = "",
) -> tuple[str, str]:
    root_changelog = settings.changelogs.root
    changelog_text = root_changelog.read_text()
    if (
        not draft
        and version
        and (entry := _existing_entry(changelog_text, version, newest_only=True))
    ):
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
        _copy_to_apps(settings, package)
    return result


def _missing_copy_message(package_name: str, path: Path) -> str:
    return (
        f"Not copying the changelog of {package_name} to {path}: "
        "the file does not exist."
    )


def warn_missing_app_changelogs(settings: t.RepositorySettings) -> list[Path]:
    """Warn about the app changelogs a release would not write.

    A release copies an app's ``changelog_package`` changelog over
    ``<app path>/CHANGELOG.md`` only when that file exists, so a missing
    one is reported before the release, with the warning the release gives.

    :param settings: Repository settings.
    :returns: The missing files, one per app that names a package.
    """
    missing = []
    for app in settings.apps:
        if not app.changelog_package:
            continue
        path = Path(app.path) / "CHANGELOG.md"
        if not path.exists():
            logger.warning(_missing_copy_message(app.changelog_package, path))
            missing.append(path)
    return missing


def _copy_to_apps(settings: t.RepositorySettings, package: t.Package) -> None:
    """Copy a package changelog over the changelog of the apps it feeds.

    An app names the package that feeds its ``CHANGELOG.md`` with
    ``changelog_package``. The implicit frontend is fed by the primary node
    package, as the frontend-wide changelog always was; an app without
    one gets no copy, and neither does an app without a changelog file.

    :param settings: Repository settings.
    :param package: The package whose changelog was just written.
    """
    package_changelog = Path(package.path) / "CHANGELOG.md"
    for app in settings.apps:
        if app.changelog_package != package.name:
            continue
        app_changelog = Path(app.path) / "CHANGELOG.md"
        if app_changelog.exists():
            app_changelog.write_text(package_changelog.read_text())
        else:
            logger.warning(_missing_copy_message(package.name, app_changelog))


def update_frontend_changelog(
    settings: t.RepositorySettings,
    package: t.Package,
    draft: bool = True,
    version: str = "",
) -> str:
    """Build the changelog of one frontend package.

    Outside of a draft, the package changelog is also copied over the
    changelog of every app whose ``changelog_package`` it is.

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
        _copy_to_apps(settings, package)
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
