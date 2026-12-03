"""Cover ``repoplone changelog check``.

``fake-components`` has five areas: the four packages, each with its own news
folder, and the repository itself, through ``[repository.towncrier]``.
Each test commits the project, tags it ``1.0.0a0`` and compares with the tag.
"""

from pathlib import Path
from repoplone import settings as settings_utils
from repoplone.cli import app
from repoplone.utils import news
from typer.testing import CliRunner

import json
import pytest


runner = CliRunner()

BASE = "1.0.0a0"
AREAS = [
    "acme.videos",
    "@acme/volto-videos",
    "@acme/aurora-videos",
    "@acme/videos-core",
    "repository",
]


@pytest.fixture
def project(test_components_project, bust_path_cache, initialize_repo) -> Path:
    initialize_repo(test_components_project)
    return test_components_project


@pytest.fixture
def repo(project):
    from git import Repo

    return Repo(project)


def _write(project: Path, relative: str, text: str = "change\n") -> None:
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _report() -> dict:
    settings = settings_utils.get_settings()
    report = news.check(settings, BASE)
    return {
        area["name"]: area for area in news.report_to_dict(settings, report)["areas"]
    }


def _status(areas: dict) -> dict[str, tuple[bool, bool]]:
    return {name: (area["requires"], area["has"]) for name, area in areas.items()}


# --------------------------------------------------------------- areas


def test_areas_in_document_order(project):
    settings = settings_utils.get_settings()
    areas = news.news_areas(settings)
    assert [area.name for area in areas] == AREAS
    assert areas[2].news_folder == (project / "packages/aurora-videos/news").resolve()
    assert areas[-1].news_folder == (project / "news").resolve()
    assert "feature" in areas[-1].fragment_types


def test_no_change_requires_nothing(project):
    assert set(_status(_report()).values()) == {(False, False)}


# ------------------------------------------------------------ matching


def test_a_package_change_requires_its_fragment(project):
    _write(project, "packages/aurora-videos/src/index.js")
    status = _status(_report())
    assert status["@acme/aurora-videos"] == (True, False)
    assert status["repository"] == (False, False)
    assert status["@acme/videos-core"] == (False, False)


def test_a_change_outside_packages_belongs_to_the_repository(project):
    """aurora/ is a component, not a package: the repository owns it."""
    _write(project, "aurora/src/App.tsx")
    areas = _report()
    assert areas["repository"]["changes"] == ["aurora/src/App.tsx"]
    assert all(
        not area["requires"] for name, area in areas.items() if name != "repository"
    )


def test_a_fragment_satisfies_its_area_only(project):
    _write(project, "packages/videos-core/index.js")
    _write(project, "packages/videos-core/news/12.feature")
    _write(project, "packages/aurora-videos/index.js")
    status = _status(_report())
    assert status["@acme/videos-core"] == (True, True)
    assert status["@acme/aurora-videos"] == (True, False)


def test_a_fragment_alone_requires_nothing(project):
    _write(project, "news/+cleanup.misc")
    areas = _report()
    assert _status(areas)["repository"] == (False, True)
    assert areas["repository"]["fragments"] == ["news/+cleanup.misc"]


@pytest.mark.parametrize("name", [".gitkeep", "notes.txt", "12.unknown"])
def test_a_file_that_is_not_a_fragment_does_not_count(project, name: str):
    _write(project, "packages/acme-videos/setup.cfg")
    _write(project, f"packages/acme-videos/news/{name}")
    areas = _report()
    assert _status(areas)["acme.videos"] == (True, False)
    # A file in a news folder is never a change needing news.
    assert areas["acme.videos"]["changes"] == ["packages/acme-videos/setup.cfg"]


def test_a_deleted_fragment_is_not_added(project, repo):
    _write(project, "news/1.feature")
    repo.git.add(".")
    repo.git.commit("-m", "Add a fragment")
    repo.git.tag("with-fragment")
    (project / "news/1.feature").unlink()
    _write(project, "README.md")
    settings = settings_utils.get_settings()
    report = news.check(settings, "with-fragment")
    (repository,) = [area for area in report.areas if area.name == "repository"]
    assert repository.missing is True


def test_committed_uncommitted_and_untracked_changes_count(project, repo):
    _write(project, "packages/acme-videos/committed.py")
    repo.git.add(".")
    repo.git.commit("-m", "Commit a change")
    (project / "packages/volto-videos/CHANGELOG.md").write_text("# Changed\n")
    _write(project, "packages/aurora-videos/untracked.js")
    status = _status(_report())
    assert status["acme.videos"][0] is True
    assert status["@acme/volto-videos"][0] is True
    assert status["@acme/aurora-videos"][0] is True


def test_changes_on_the_base_branch_do_not_count(project, repo):
    """Only what the branch changed since it left the base counts."""
    start = repo.head.commit
    _write(project, "packages/acme-videos/on_main.py")
    repo.git.add(".")
    repo.git.commit("-m", "A change on the base branch")
    repo.git.branch("base")
    repo.git.checkout(start.hexsha)
    repo.git.checkout("-b", "feature")
    _write(project, "packages/videos-core/index.js")
    repo.git.add(".")
    repo.git.commit("-m", "A change on the branch")
    settings = settings_utils.get_settings()
    report = news.check(settings, "base")
    requiring = [area.name for area in report.areas if area.requires]
    assert requiring == ["@acme/videos-core"]


def test_a_move_counts_in_both_areas(project, repo):
    _write(project, "packages/aurora-videos/shared.js")
    repo.git.add(".")
    repo.git.commit("-m", "Add a file")
    repo.git.tag("with-file")
    repo.git.mv("packages/aurora-videos/shared.js", "packages/videos-core/shared.js")
    settings = settings_utils.get_settings()
    report = news.check(settings, "with-file")
    status = {a.name: (a.requires, a.has) for a in report.areas}
    assert status["@acme/aurora-videos"][0] is True
    assert status["@acme/videos-core"][0] is True


def test_the_most_specific_area_wins(project):
    """A package at the root would hold everything; a deeper one is preferred."""
    settings = settings_utils.get_settings()
    areas = news.news_areas(settings)
    path = (project / "packages/acme-videos/src/x.py").resolve()
    assert news._owner(areas, path).name == "acme.videos"
    assert news._owner(list(reversed(areas)), path).name == "acme.videos"


def test_an_unknown_base(project):
    settings = settings_utils.get_settings()
    with pytest.raises(news.NewsCheckError, match="Cannot compare with 'nope'"):
        news.check(settings, "nope")


# ------------------------------------------------------------- command


def test_check_passes(project):
    _write(project, "packages/videos-core/index.js")
    _write(project, "packages/videos-core/news/+core.feature")
    result = runner.invoke(
        app, ["changelog", "check", "--compare-with", BASE], env={"COLUMNS": "200"}
    )
    assert result.exit_code == 0, result.stdout
    assert "Every area that changed has a news fragment." in result.stdout
    assert "Requires a fragment" in result.stdout
    assert "Has a fragment" in result.stdout


def test_check_fails_and_names_the_missing_areas(project):
    _write(project, "packages/videos-core/index.js")
    _write(project, "README.md")
    result = runner.invoke(app, ["changelog", "check", "--compare-with", BASE])
    assert result.exit_code == 1
    assert "Missing a news fragment:" in result.stdout
    assert "- @acme/videos-core: add one to packages/videos-core/news/" in result.stdout
    assert "- repository: add one to news/" in result.stdout
    rows = [line for line in result.stdout.splitlines() if "videos-core" in line]
    assert "✅" in rows[0]
    assert "❌" in rows[0]
    assert "yes" not in result.stdout


def test_check_json(project):
    _write(project, "packages/aurora-videos/index.js")
    result = runner.invoke(
        app, ["changelog", "check", "--compare-with", BASE, "--json"]
    )
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert data["base"] == BASE
    assert data["missing"] == ["@acme/aurora-videos"]
    assert [area["name"] for area in data["areas"]] == AREAS
    aurora = data["areas"][2]
    assert aurora["path"] == "packages/aurora-videos"
    assert aurora["news_folder"] == "packages/aurora-videos/news"
    assert aurora["changes"] == ["packages/aurora-videos/index.js"]


def test_check_github(project):
    _write(project, "packages/aurora-videos/index.js")
    result = runner.invoke(
        app, ["changelog", "check", "--compare-with", BASE, "--github"]
    )
    assert result.exit_code == 1
    lines = result.stdout.splitlines()
    assert lines[0] == 'missing=["@acme/aurora-videos"]'
    assert lines[1].startswith("areas=[")
    areas = json.loads(lines[1].removeprefix("areas="))
    assert areas[2]["missing"] is True
    # File lists stay in --json: step outputs have size limits.
    assert set(areas[2]) == {
        "name",
        "path",
        "news_folder",
        "requires",
        "has",
        "missing",
    }
    start = lines.index("summary<<REPOPLONE_NEWS_SUMMARY")
    assert lines[-1] == "REPOPLONE_NEWS_SUMMARY"
    summary = lines[start + 1 : -1]
    assert "| @acme/aurora-videos | `packages/aurora-videos` | ✅ | ❌ |" in summary


def test_check_rejects_both_formats(project):
    result = runner.invoke(app, ["changelog", "check", "--json", "--github"])
    assert result.exit_code == 1
    assert "use either --json or --github" in result.stdout


def test_check_unknown_base(project):
    result = runner.invoke(app, ["changelog", "check", "--compare-with", "nope"])
    assert result.exit_code == 1
    assert "Cannot compare with 'nope'" in result.output


def test_check_table_folds_long_names(project):
    """Scoped package names are folded, not cut, in a narrow terminal."""
    _write(project, "packages/aurora-videos/index.js")
    result = runner.invoke(
        app, ["changelog", "check", "--compare-with", BASE], env={"COLUMNS": "60"}
    )
    assert result.exit_code == 1
    assert "…" not in result.stdout
    text = "".join(
        line.split("│")[1].strip() for line in result.stdout.splitlines() if "│" in line
    )
    for name in AREAS:
        assert name in text
    # Paths are never broken mid-word.
    assert "packages/aurora-videos" in result.stdout
