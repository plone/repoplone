"""The rules of ``publishing latest``: the table rows and the semver edges."""

from repoplone.exceptions import RepoPloneException
from repoplone.publishing import latest
from repoplone.publishing.npm import placeholder

import pytest


NAME = "@plone/form-block"
PLACEHOLDER_DOC = {
    "description": placeholder.manifest(NAME, placeholder.PLACEHOLDER_VERSION, "")[
        "description"
    ]
}
# A real 0.0.0 release, not the placeholder of publishing setup.
REAL_ZERO_DOC = {"description": "A release that is 0.0.0."}


@pytest.mark.parametrize(
    ("version", "current", "versions", "named", "state"),
    [
        # Row: latest is already this version.
        ("1.0.0", "1.0.0", {}, False, latest.State.UNCHANGED),
        # Row: latest is missing, or on the placeholder.
        ("1.0.0", "", {}, False, latest.State.MOVE),
        ("1.0.0", "0.0.0-stage", {}, False, latest.State.MOVE),
        ("1.0.0", "0.0.0", {"0.0.0": PLACEHOLDER_DOC}, False, latest.State.MOVE),
        # The placeholder moves even for a prerelease: it is not a release.
        (
            "1.0.0-beta.1",
            "0.0.0",
            {"0.0.0": PLACEHOLDER_DOC},
            False,
            latest.State.MOVE,
        ),
        # A real 0.0.0 release is an ordinary version, not a placeholder.
        ("1.0.0-beta.1", "0.0.0", {"0.0.0": REAL_ZERO_DOC}, False, latest.State.HELD),
        # Row: latest is an older version.
        ("1.0.1", "1.0.0", {}, False, latest.State.MOVE),
        ("1.0.0", "1.0.0-beta.1", {}, False, latest.State.MOVE),
        ("1.0.0-beta.2", "1.0.0-beta.1", {}, False, latest.State.MOVE),
        ("1.10.0", "1.9.0", {}, False, latest.State.MOVE),
        # Row: latest is a stable release and this version is a prerelease.
        ("1.0.0-beta.1", "0.9.0", {}, False, latest.State.HELD),
        ("2.0.0-alpha.1", "1.0.0", {}, False, latest.State.HELD),
        ("2.0.0-alpha.1", "1.0.0", {}, True, latest.State.MOVE),
        # Row: latest is a newer version.
        ("1.0.0", "2.0.0", {}, False, latest.State.HELD),
        ("1.0.0", "2.0.0", {}, True, latest.State.MOVE),
        ("1.0.0-beta.1", "1.0.0-beta.2", {}, False, latest.State.HELD),
        ("1.0.0-beta.1", "1.0.0-beta.2", {}, True, latest.State.MOVE),
        # Semver precedence: numbers before words, a prerelease before its release.
        ("1.0.0-1", "1.0.0-alpha", {}, False, latest.State.HELD),
        ("1.0.0-alpha", "1.0.0-alpha.1", {}, False, latest.State.HELD),
        ("1.0.0-alpha.10", "1.0.0-alpha.9", {}, False, latest.State.MOVE),
        # Build metadata does not count: same precedence is already latest.
        ("1.0.0+build.5", "1.0.0", {}, False, latest.State.UNCHANGED),
        ("1.0.0", "1.0.0+build.5", {}, False, latest.State.UNCHANGED),
        ("1.0.0+build.5", "1.0.1", {}, False, latest.State.HELD),
        # Not valid semver: never moves without --package.
        ("20261230.1", "1.0.0", {}, False, latest.State.HELD),
        ("20261230.1", "1.0.0", {}, True, latest.State.MOVE),
        ("1.0.0", "weird", {}, False, latest.State.HELD),
        ("1.0.0", "weird", {}, True, latest.State.MOVE),
    ],
)
def test_decide_follows_the_table(version, current, versions, named, state):
    decided, detail = latest.decide(NAME, version, current, versions, named)
    assert decided == state, detail


def test_a_held_back_package_says_which_package_to_name():
    decided, detail = latest.decide(NAME, "1.0.0", "2.0.0", {}, False)
    assert decided == latest.State.HELD
    assert f"--package {NAME}" in detail


@pytest.mark.parametrize(
    ("current", "versions", "expected"),
    [
        ("0.0.0-stage", {}, True),
        ("0.0.0", {"0.0.0": PLACEHOLDER_DOC}, True),
        ("0.0.0", {"0.0.0": REAL_ZERO_DOC}, False),
        ("0.0.0", {}, False),
        ("0.0.1", {"0.0.1": PLACEHOLDER_DOC}, False),
        ("1.0.0", {"1.0.0": PLACEHOLDER_DOC}, False),
    ],
)
def test_is_placeholder_needs_the_setup_placeholder(current, versions, expected):
    assert latest.is_placeholder(NAME, current, versions) is expected


def test_select_by_default_takes_enabled_npm_packages_only(make_package):
    packages = [
        make_package("@plone/trusted"),
        make_package("@plone/local", mode="local"),
        make_package("@plone/none", mode="none"),
        make_package("@plone/off", enabled=False),
        make_package("acme-python", package_type="python-plone"),
    ]
    chosen = latest.select(packages, [])
    assert [p.name for p in chosen] == ["@plone/trusted", "@plone/local"]


def test_select_names_must_be_known_npm_and_not_none(make_package):
    packages = [
        make_package("@plone/trusted"),
        make_package("@plone/none", mode="none"),
        make_package("acme-python", package_type="python-plone"),
        make_package("@plone/off", enabled=False),
    ]
    cases = {
        "@plone/unknown": "Unknown package",
        "acme-python": "is a Python package",
        "@plone/none": "mode 'none'",
        "@plone/off": "disabled",
    }
    for name, text in cases.items():
        with pytest.raises(RepoPloneException, match=text):
            latest.select(packages, [name])
    assert [p.name for p in latest.select(packages, ["@plone/trusted"])] == [
        "@plone/trusted"
    ]


@pytest.mark.parametrize(
    ("version", "current", "effect"),
    [
        ("2.0.0-alpha.1", "1.0.0", "replaces a stable release with a prerelease"),
        ("1.0.0", "2.0.0", "goes back to an older version"),
        (
            "1.0.0-beta.1",
            "2.0.0",
            "replaces a stable release with a prerelease; "
            "goes back to an older version",
        ),
    ],
)
def test_a_forced_move_says_what_it_does(version, current, effect):
    state, detail = latest.decide(NAME, version, current, {}, True)
    assert state == latest.State.MOVE
    assert detail == f"{current} -> {version} ({effect})"


def test_a_held_back_move_says_what_it_would_do():
    state, detail = latest.decide(NAME, "1.0.0", "2.0.0", {}, False)
    assert state == latest.State.HELD
    assert "goes back to an older version" in detail
    assert f"--package {NAME}" in detail
