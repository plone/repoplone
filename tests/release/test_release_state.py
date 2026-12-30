"""Cover the release state that the release steps and local steps read.

The changelog entry and the packages of ``PipelineState`` are filled once the
next version is known. A step that runs after the version sees them; a step
before it sees them empty. A package counts as published when repoplone
uploaded its version, in this run or in an earlier one that a restart resumes.
"""

from dataclasses import replace
from repoplone import _types as rt
from repoplone import settings as settings_utils
from repoplone.release import _types as t
from repoplone.release import pipeline
from repoplone.release.steps import github as github_step
from repoplone.release.steps import node as node_step
from repoplone.release.steps import python as python_step
from repoplone.release.steps import repository as repository_step
from repoplone.release.steps.local_step import local_step
from repoplone.utils import _github as ghutils
from repoplone.utils import versions as vutils

import pytest
import sys
import textwrap


RELEASE_VERSION = "1.1.0"
ALL_PACKAGES = ["acme.core", "acme.theme", "@acme/volto-core", "@acme/volto-theme"]
CHANGELOG_WITH_ENTRY = """# Changelog

<!-- towncrier release notes start -->

## 1.1.0 (2026-02-01)

- Read back from the file.
"""


@pytest.fixture
def multi_settings(test_multi_package_project, bust_path_cache, initialize_repo):
    """The multi-package project, in a git repository with the 1.0.0a0 tag."""
    initialize_repo(test_multi_package_project)
    return settings_utils.get_settings()


@pytest.fixture
def root_settings(test_root_package_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture(autouse=True)
def _restore_sys_path():
    original = list(sys.path)
    yield
    sys.path[:] = original
    for mod_name in list(sys.modules):
        if mod_name.startswith("repoplone_test_release_state_"):
            del sys.modules[mod_name]


@pytest.fixture
def stub_uploads(monkeypatch):
    """Upload nothing: the package steps only record what they released."""
    monkeypatch.setattr(python_step.utils, "release_backend", lambda *a, **k: None)
    monkeypatch.setattr(node_step.utils, "release_frontend", lambda *a, **k: None)


@pytest.fixture
def github(monkeypatch):
    """Answer the GitHub release with 201, and return the payloads posted."""
    payloads: list[dict] = []

    class _Response:
        status_code = 201

        def json(self):
            return {"html_url": "https://github.com/plone/x/1.1.0"}

    class _Session:
        def post(self, url, json=None):
            payloads.append(json)
            return _Response()

        def close(self):
            pass

    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    monkeypatch.setattr(ghutils, "gh_session", lambda: _Session())
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "main")
    monkeypatch.setattr(ghutils, "_get_owner_repo", lambda origin: "plone/x")
    return payloads


def _resolve(version: str):
    """Return a stand-in for the ``version`` step that resolves ``version``."""

    def func(step_id, title, settings, state, **kwargs):
        state.next_version = version
        return True

    return func


def _snapshot(state: t.PipelineState) -> dict:
    return {
        "changelog": state.changelog,
        "packages": [replace(package) for package in state.packages],
    }


def _record(seen: dict, name: str):
    """Return a step that records the release state under ``name``."""

    def func(step_id, title, settings, state, **kwargs):
        seen[name] = _snapshot(state)
        return True

    return func


def _published(snapshot: dict) -> dict[str, bool]:
    return {package.name: package.published for package in snapshot["packages"]}


def _run(settings, steps, *, dry_run=False, desired="", start_step=""):
    """Run the pipeline with ``steps``: ``(id, func)`` or ``(id, func, kwargs)``."""
    built = []
    for step in steps:
        step_id, func = step[0], step[1]
        kwargs = step[2] if len(step) > 2 else {}
        built.append(
            t.PipelineReleaseStep(id=step_id, title=step_id, func=func, kwargs=kwargs)
        )
    settings.release_steps = built
    pipeline.ReleasePipeline(
        settings=settings,
        dry_run=dry_run,
        desired_version=desired,
        start_step=start_step,
    )()


PYTHON = ("release_python", python_step.step_release_python)
NODE = ("release_node", node_step.step_release_node)


# --- When the state is filled --------------------------------------------


def test_the_state_is_empty_before_the_version_is_known(multi_settings, capsys):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("changelog", _record(seen, "changelog")),
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
    )
    assert seen["changelog"] == {"changelog": "", "packages": []}
    assert seen["repository"]["changelog"].startswith(f"## {RELEASE_VERSION} (")
    names = [package.name for package in seen["repository"]["packages"]]
    assert names == ALL_PACKAGES


def test_a_keyword_is_not_drafted_before_the_version_step(multi_settings, capsys):
    """Before ``version`` resolves it, the keyword is not a version to draft for."""
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("changelog", _record(seen, "changelog")),
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
        desired="minor",
    )
    assert seen["changelog"] == {"changelog": "", "packages": []}
    assert seen["repository"]["changelog"].startswith(f"## {RELEASE_VERSION} (")


def test_each_package_entry_is_drafted_from_its_fragments(multi_settings, capsys):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
    )
    entries = {p.name: p.changelog for p in seen["repository"]["packages"]}
    assert "Added the first thing." in entries["acme.core"]
    assert "Added the theme thing." in entries["acme.theme"]
    assert "Added the core block." in entries["@acme/volto-core"]
    # The draft is the package's own towncrier output: its heading depends on
    # the package configuration, so only the fragments are asserted here.
    for name, entry in entries.items():
        assert entry.strip(), name
        assert "No significant changes" not in entry, name


def test_node_packages_take_the_node_version(multi_settings, capsys):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve("2.0.0a1")),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
    )
    versions = {p.name: p.version for p in seen["repository"]["packages"]}
    assert versions["acme.core"] == "2.0.0a1"
    assert versions["@acme/volto-core"] == "2.0.0-alpha.1"
    assert vutils.convert_python_node_version("2.0.0a1") == "2.0.0-alpha.1"


def test_an_entry_already_in_the_changelog_is_read_back(multi_settings, capsys):
    """A restart finds the entries that its earlier run wrote, and reads them back."""
    multi_settings.changelogs.root.write_text(CHANGELOG_WITH_ENTRY)
    core = multi_settings.packages_for(rt.FAMILY_PYTHON)[0]
    core.changelog.write_text(
        "# Changelog\n\n## 1.1.0 (2026-02-01)\n\n- Read back for the package.\n"
    )
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
    )
    assert seen["repository"]["changelog"] == (
        "## 1.1.0 (2026-02-01)\n\n- Read back from the file."
    )
    assert seen["repository"]["packages"][0].changelog == (
        "## 1.1.0 (2026-02-01)\n\n- Read back for the package."
    )


def test_a_restart_past_the_version_step_still_fills_the_state(multi_settings, capsys):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
        ],
        dry_run=True,
        desired=RELEASE_VERSION,
        start_step="repository",
    )
    assert seen["repository"]["changelog"].startswith(f"## {RELEASE_VERSION} (")
    assert seen["repository"]["packages"][0].version == RELEASE_VERSION


# --- Published -------------------------------------------------------------


def test_a_package_is_published_once_its_release_step_has_uploaded_it(
    multi_settings, stub_uploads, capsys
):
    before: dict = {}
    between: dict = {}
    after: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(before, "repository")),
            PYTHON,
            ("bye", _record(between, "bye")),
            NODE,
            ("git", _record(after, "git")),
        ],
    )
    assert set(_published(before["repository"]).values()) == {False}
    assert _published(between["bye"]) == {
        "acme.core": True,
        "acme.theme": True,
        "@acme/volto-core": False,
        "@acme/volto-theme": False,
    }
    assert set(_published(after["git"]).values()) == {True}


def test_a_restart_from_release_node_sees_python_published_and_node_not(
    multi_settings, stub_uploads, capsys
):
    """The Python step belongs to the run that failed, so it counts as published."""
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            ("release_node", _record(seen, "release_node")),
        ],
        desired=RELEASE_VERSION,
        start_step="release_node",
    )
    assert _published(seen["release_node"]) == {
        "acme.core": True,
        "acme.theme": True,
        "@acme/volto-core": False,
        "@acme/volto-theme": False,
    }


def test_a_restart_from_git_sees_every_package_published(
    multi_settings, stub_uploads, capsys
):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            NODE,
            ("git", _record(seen, "git")),
        ],
        desired=RELEASE_VERSION,
        start_step="git",
    )
    assert set(_published(seen["git"]).values()) == {True}


def test_a_restart_from_gh_release_sees_every_package_published(
    multi_settings, stub_uploads, capsys
):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            NODE,
            ("git", lambda *a, **k: True),
            ("gh_release", _record(seen, "gh_release")),
        ],
        desired=RELEASE_VERSION,
        start_step="gh_release",
    )
    assert set(_published(seen["gh_release"]).values()) == {True}


def test_a_step_before_the_package_steps_sees_nothing_published(
    multi_settings, stub_uploads, capsys
):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", _record(seen, "repository")),
            PYTHON,
            NODE,
        ],
    )
    assert set(_published(seen["repository"]).values()) == {False}


def test_a_dry_run_restart_publishes_nothing(multi_settings, stub_uploads, capsys):
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            NODE,
            ("git", _record(seen, "git")),
        ],
        dry_run=True,
        desired=RELEASE_VERSION,
        start_step="git",
    )
    assert set(_published(seen["git"]).values()) == {False}


def test_trusted_and_none_packages_are_never_published_here(
    multi_settings, stub_uploads, capsys
):
    """Trusted publishing and unpublished packages are uploaded elsewhere."""
    packages = {p.name: p for p in multi_settings.packages}
    packages["acme.theme"].publishing_mode = rt.PUBLISH_TRUSTED
    packages["@acme/volto-theme"].publishing_mode = rt.PUBLISH_NONE
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            NODE,
            ("git", _record(seen, "git")),
        ],
        desired=RELEASE_VERSION,
        start_step="git",
    )
    assert _published(seen["git"]) == {
        "acme.core": True,
        "acme.theme": False,
        "@acme/volto-core": True,
        "@acme/volto-theme": False,
    }


def test_a_trusted_package_released_in_this_run_stays_unpublished(
    multi_settings, stub_uploads, capsys
):
    packages = {p.name: p for p in multi_settings.packages}
    packages["acme.core"].publishing_mode = rt.PUBLISH_TRUSTED
    seen: dict = {}
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            PYTHON,
            ("bye", _record(seen, "bye")),
        ],
    )
    assert _published(seen["bye"]) == {
        "acme.core": False,
        "acme.theme": True,
        "@acme/volto-core": False,
        "@acme/volto-theme": False,
    }


# --- A complete run, with a local step last ----------------------------------


HOOK_MODULE = """
def hook(step_id, title, settings, state, **kwargs):
    kwargs["sink"].append({
        "changelog": state.changelog,
        "published": {p.name: p.published for p in state.packages},
    })
    return True
"""


@pytest.mark.parametrize("dry_run", [False, True], ids=["real", "dry_run"])
def test_a_local_step_last_reads_the_entry_that_was_sent(
    multi_settings, stub_uploads, github, capsys, dry_run
):
    """The repository step writes the entry, and gh_release sends it.

    The local step placed last sees that entry, and the published packages.
    A dry run sends nothing, and publishes nothing.
    """
    hook_name = "repoplone_test_release_state_hook"
    (multi_settings.root_path / f"{hook_name}.py").write_text(
        textwrap.dedent(HOOK_MODULE)
    )
    seen: list[dict] = []
    _run(
        multi_settings,
        [
            ("version", _resolve(RELEASE_VERSION)),
            ("repository", repository_step.step_update_repository),
            PYTHON,
            NODE,
            ("git", lambda *a, **k: True),
            ("gh_release", github_step.step_gh_release),
            (
                "notify",
                local_step,
                {"entrypoint": f"{hook_name}:hook", "sink": seen},
            ),
        ],
        dry_run=dry_run,
        desired=RELEASE_VERSION,
    )
    (entry,) = seen
    assert entry["changelog"].startswith(f"## {RELEASE_VERSION} (")
    assert "Added the first thing." in entry["changelog"]
    if dry_run:
        assert github == []
        assert set(entry["published"].values()) == {False}
    else:
        assert len(github) == 1
        assert entry["changelog"] == github[0]["body"]
        assert entry["published"] == dict.fromkeys(ALL_PACKAGES, True)


# --- A root changelog owned by a package ------------------------------------


def test_a_restart_gets_the_same_entries_as_a_complete_run(
    multi_settings, stub_uploads, capsys
):
    """A restart reads the entries back from the files that the first run wrote."""
    steps = [
        ("version", _resolve(RELEASE_VERSION)),
        ("repository", repository_step.step_update_repository),
        PYTHON,
        NODE,
    ]
    complete: dict = {}
    _run(
        multi_settings,
        [*steps, ("bye", _record(complete, "bye"))],
        desired=RELEASE_VERSION,
    )
    restarted: dict = {}
    _run(
        multi_settings,
        [*steps, ("bye", _record(restarted, "bye"))],
        desired=RELEASE_VERSION,
        start_step="bye",
    )
    assert restarted["bye"]["changelog"] == complete["bye"]["changelog"]
    assert restarted["bye"]["changelog"].startswith(f"## {RELEASE_VERSION} (")
    assert [p.changelog for p in restarted["bye"]["packages"]] == [
        p.changelog for p in complete["bye"]["packages"]
    ]
    assert _published(restarted["bye"]) == _published(complete["bye"])


def test_a_root_changelog_owned_by_a_package_keeps_the_drafted_entry(
    root_settings, capsys
):
    """The package writes the root changelog later, so the state keeps the draft."""
    seen: dict = {}
    _run(
        root_settings,
        [
            ("version", _resolve("1.0.0")),
            ("repository", repository_step.step_update_repository),
            ("bye", _record(seen, "bye")),
        ],
        desired="1.0.0",
    )
    assert seen["bye"]["changelog"].startswith("## 1.0.0 (")
    assert "Added the root thing." in seen["bye"]["changelog"]
    assert "## 1.0.0 (" not in root_settings.changelogs.root.read_text()
