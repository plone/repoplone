"""Cover the listing metadata: what ``repoplone metadata`` resolves and prints.

A package's value comes from its ``[[package]]`` table, else from its manifest,
else from ``[repository]``. ``media`` has no fallback.
"""

from pathlib import Path
from repoplone import settings as settings_utils
from repoplone.cli import app
from repoplone.settings import schema_check
from repoplone.utils import _listing as listing_utils
from typer.testing import CliRunner

import json
import pytest
import warnings


runner = CliRunner()


def _insert_after(path: Path, anchor: str, text: str) -> None:
    """Insert lines right after an anchor found once in a file."""
    content = path.read_text()
    assert content.count(anchor) == 1, anchor
    path.write_text(content.replace(anchor, anchor + text))


def _settings(root: Path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return settings_utils._get_settings(root)


def _by_name(data: dict) -> dict:
    return {entry["name"]: entry for entry in data["packages"]}


@pytest.fixture
def project(test_apps_project, bust_path_cache) -> Path:
    """The apps project, with listing metadata in ``[repository]``."""
    _insert_after(
        test_apps_project / "repository.toml",
        'version = "version.txt"\n',
        'description = "Videos for Plone."\n'
        'documentation_url = "https://docs.example.com/"\n'
        'keywords = ["plone", "videos"]\n',
    )
    return test_apps_project


# --------------------------------------------------------------- manifests


@pytest.mark.parametrize(
    "label,key",
    [
        ["Documentation", "documentation_url"],
        ["docs", "documentation_url"],
        ["Issues", "issues_url"],
        ["Bug Tracker", "issues_url"],
        ["bug-tracker", "issues_url"],
    ],
)
def test_python_manifest_reads_project_urls(tmp_path: Path, label: str, key: str):
    path = tmp_path / "pyproject.toml"
    path.write_text(
        f'[project]\nname = "x"\n[project.urls]\n"{label}" = "https://x/"\n'
    )
    assert listing_utils.python_manifest(path)[key] == "https://x/"


def test_python_manifest_ignores_other_urls(tmp_path: Path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[project]\nname = "x"\n[project.urls]\nSource = "https://x/"\n')
    data = listing_utils.python_manifest(path)
    assert data["documentation_url"] == ""
    assert data["issues_url"] == ""


def test_python_manifest_reads_description_and_keywords(tmp_path: Path):
    path = tmp_path / "pyproject.toml"
    path.write_text(
        '[project]\nname = "x"\ndescription = "An add-on."\nkeywords = ["plone"]\n'
    )
    data = listing_utils.python_manifest(path)
    assert data["description"] == "An add-on."
    assert data["keywords"] == ["plone"]


@pytest.mark.parametrize(
    "bugs",
    ['"https://x/issues"', '{"url": "https://x/issues", "email": "a@b.c"}'],
)
def test_node_manifest_reads_bugs_as_string_or_object(tmp_path: Path, bugs: str):
    path = tmp_path / "package.json"
    path.write_text(
        '{"name": "x", "description": "A block.", "homepage": "https://x/",'
        f' "bugs": {bugs}, "keywords": ["volto"]}}'
    )
    assert listing_utils.node_manifest(path) == {
        "description": "A block.",
        "documentation_url": "https://x/",
        "issues_url": "https://x/issues",
        "keywords": ["volto"],
    }


def test_a_missing_manifest_gives_nothing(tmp_path: Path):
    assert listing_utils.python_manifest(tmp_path / "pyproject.toml") == {}
    assert listing_utils.node_manifest(tmp_path / "package.json") == {}


# --------------------------------------------------------------- fallbacks


def test_repository_metadata(project):
    data = listing_utils.listing(_settings(project))
    repository = data["repository"]
    assert repository["name"] == "fake-components"
    assert repository["description"] == "Videos for Plone."
    assert repository["documentation_url"] == "https://docs.example.com/"
    assert repository["keywords"] == ["plone", "videos"]


def test_the_manifest_comes_before_the_repository(project):
    packages = _by_name(listing_utils.listing(_settings(project)))
    core = packages["@acme/videos-core"]
    assert core["description"] == "Fake package @acme/videos-core"
    # Not in the manifest: the repository value.
    assert core["documentation_url"] == "https://docs.example.com/"
    assert core["keywords"] == ["plone", "videos"]


def test_the_package_table_comes_before_the_manifest(project):
    _insert_after(
        project / "repository.toml",
        'name = "@acme/videos-core"\n',
        'description = "The shared video components."\n'
        'documentation_url = "https://docs.example.com/core/"\n'
        'issues_url = "https://example.com/issues"\n'
        'keywords = ["core"]\n',
    )
    core = _by_name(listing_utils.listing(_settings(project)))["@acme/videos-core"]
    assert core["description"] == "The shared video components."
    assert core["documentation_url"] == "https://docs.example.com/core/"
    assert core["issues_url"] == "https://example.com/issues"
    # Keywords replace the repository ones, they are not merged.
    assert core["keywords"] == ["core"]


def test_media_has_no_fallback(project):
    path = project / "repository.toml"
    path.write_text(
        path.read_text()
        + '\n[[package.media]]\nurl = "https://example.com/a.png"\n'
        + '\n[[package.media]]\nurl = "https://example.com/v"\ntype = "video"\n'
        + 'caption = "A tour"\n'
    )
    packages = _by_name(listing_utils.listing(_settings(project)))
    # The media tables follow the last [[package]], @acme/videos-core.
    assert packages["@acme/videos-core"]["media"] == [
        {"url": "https://example.com/a.png", "type": "image", "caption": ""},
        {"url": "https://example.com/v", "type": "video", "caption": "A tour"},
    ]
    assert packages["acme.videos"]["media"] == []


def test_each_package_lists_its_apps(project):
    packages = _by_name(listing_utils.listing(_settings(project)))
    assert len(packages) == 4, "population guard"
    assert packages["@acme/videos-core"]["apps"] == ["volto", "aurora"]


# --------------------------------------------------------------- schema


@pytest.mark.parametrize(
    "media,message",
    [
        [
            'url = "https://example.com/a.mp3"\ntype = "audio"\n',
            "'audio' is not one of",
        ],
        ['caption = "No URL"\n', "'url' is a required property"],
        ['url = "https://example.com/a.png"\nwidth = 1200\n', "unknown key 'width'"],
    ],
)
def test_a_malformed_media_item_is_reported(project, media: str, message: str):
    path = project / "repository.toml"
    path.write_text(path.read_text() + "\n[[package.media]]\n" + media)
    problems = schema_check.problems(path)
    assert any(message in problem for problem in problems), problems


# --------------------------------------------------------------- command


def test_metadata_prints_json(project):
    result = runner.invoke(app, ["metadata"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["repository"]["name"] == "fake-components"
    assert len(data["packages"]) == 4


def test_metadata_keeps_the_packages_asked_for(project):
    result = runner.invoke(app, ["metadata", "--compact", "--package", "acme.videos"])
    assert result.exit_code == 0, result.output
    assert len(result.stdout.strip().splitlines()) == 1
    data = json.loads(result.stdout)
    assert [entry["name"] for entry in data["packages"]] == ["acme.videos"]


def test_metadata_refuses_an_unknown_package(project):
    result = runner.invoke(app, ["metadata", "--package", "acme.nope"])
    assert result.exit_code == 1
    assert "no package named 'acme.nope'" in result.stdout
