"""Cover the layout of a changelog entry, and writing it twice.

Package sections are separated by one blank line, and the entry ends with its
last line, so the preview has no blank line before its closing rule. A
repository step that runs again must not write the entry a second time.
"""

from repoplone.utils import changelog
from types import SimpleNamespace

import pytest


SECTIONS = {
    "backend": {
        "name": "Backend",
        "changes": "#### Features\n\n- Add one. (#1)\n\n\n\n",
    },
    "frontend": {
        "name": "Frontend",
        "changes": "#### Bugfixes\n\n- Fix two. (#2)\n\n\n\n",
    },
}


def test_package_sections_are_separated_by_one_blank_line(settings):
    new_entry, _ = changelog._update_project_changelog(
        settings, SECTIONS, draft=True, version="1.1.0"
    )
    assert "- Add one. (#1)\n\n### Frontend\n" in new_entry
    assert "\n\n\n" not in new_entry


def test_the_entry_ends_with_its_last_line(settings):
    """No blank line before the closing rule of the preview."""
    new_entry, _ = changelog._update_project_changelog(
        settings, SECTIONS, draft=True, version="1.1.0"
    )
    assert new_entry.endswith("- Fix two. (#2)")


def test_the_entry_starts_with_its_version_header(settings):
    new_entry, _ = changelog._update_project_changelog(
        settings, SECTIONS, draft=True, version="1.1.0"
    )
    assert new_entry.startswith("## 1.1.0 (")
    assert new_entry.count("\n### ") == 2


@pytest.fixture
def repository_changelog(tmp_path):
    """A repository changelog holding the entry of 1.1.0 already."""
    root = tmp_path / "CHANGELOG.md"
    root.write_text(
        "# Changelog\n\n"
        "<!-- towncrier release notes start -->\n"
        "\n"
        "## 1.1.0 (2026-12-04)\n"
        "\n"
        "### Backend\n"
        "\n"
        "#### Features\n"
        "\n"
        "- Add one. (#1)\n"
        "\n"
        "## 1.0.0 (2026-11-01)\n"
        "\n"
        "- Older entry.\n"
    )
    return SimpleNamespace(
        changelogs=SimpleNamespace(root=root),
        root_path=tmp_path,
    )


def test_a_rerun_does_not_write_the_entry_twice(repository_changelog):
    root = repository_changelog.changelogs.root
    before = root.read_text()
    _, text = changelog._update_project_changelog(
        repository_changelog, SECTIONS, draft=False, version="1.1.0"
    )
    assert text == before
    assert root.read_text() == before
    assert before.count("## 1.1.0 (") == 1


def test_a_rerun_returns_the_entry_it_found(repository_changelog):
    """The GitHub release body is the entry, so a rerun still has one."""
    new_entry, _ = changelog._update_project_changelog(
        repository_changelog, SECTIONS, draft=False, version="1.1.0"
    )
    assert new_entry.startswith("## 1.1.0 (2026-12-04)")
    assert "- Add one. (#1)" in new_entry
    assert "1.0.0" not in new_entry


@pytest.mark.parametrize(
    "version, expected",
    [
        ("1.1.0", True),
        ("1.1.0.post1", False),
        ("1.1", False),
        ("1.0.0", True),
        ("2.0.0", False),
    ],
)
def test_existing_entry_matches_the_whole_version(version, expected):
    text = "## 1.1.0 (2026-12-04)\n\n- Entry.\n\n## 1.0.0 (2026-11-01)\n"
    assert bool(changelog._existing_entry(text, version)) is expected


@pytest.mark.parametrize("heading", ["#", "##", "###"])
def test_existing_entry_finds_a_heading_at_any_level(heading):
    text = f"{heading} acme-tool 1.0.0 (2026-11-01)\n\n- Entry.\n"
    assert changelog._existing_entry(text, "1.0.0") == text.rstrip()


@pytest.mark.parametrize(
    "version, expected",
    [
        ("1.0", False),
        ("1.0.1", True),
        ("1.1.0", False),
        ("1.1.0.post1", True),
    ],
)
def test_existing_entry_needs_the_version_as_a_whole_token(version, expected):
    text = "# acme-tool 1.0.1 (2026-11-01)\n\n- Entry.\n\n# acme-tool 1.1.0.post1\n"
    assert bool(changelog._existing_entry(text, version)) is expected


def test_existing_entry_ends_before_the_next_heading_of_the_same_level():
    text = (
        "## 1.1.0 (2026-12-04)\n\n### Backend\n\n#### Features\n\n- Add one.\n\n"
        "## 1.0.0 (2026-11-01)\n\n- Older entry.\n"
    )
    entry = changelog._existing_entry(text, "1.1.0")
    assert entry.endswith("- Add one.")
    assert "#### Features" in entry
    assert "Older entry" not in entry


def test_existing_entry_ends_before_a_higher_level_heading():
    text = "### 1.0.0\n\n#### Features\n\n- Entry.\n\n## Other\n\n- Not in it.\n"
    entry = changelog._existing_entry(text, "1.0.0")
    assert "#### Features" in entry
    assert "Not in it" not in entry


def test_newest_only_rejects_a_heading_that_mentions_the_version_below_the_marker():
    """A restart must not take an older entry's heading for its own entry."""
    text = (
        f"# Changelog\n\n{changelog.CHANGELOG_PLACEHOLDER}\n\n"
        "## 1.0.0 (2026-11-01)\n\n- Older entry.\n\n"
        "### Upgrading to 1.1.0\n\n- Read this first.\n"
    )
    assert changelog._existing_entry(text, "1.1.0") != ""
    assert changelog._existing_entry(text, "1.1.0", newest_only=True) == ""
    assert changelog._existing_entry(text, "1.0.0", newest_only=True) != ""
