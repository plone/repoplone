from pathlib import Path
from repoplone.utils.dependencies import frontend as frontend_utils

import pytest


@pytest.fixture
def frontend_path(test_public_project) -> Path:
    return test_public_project / "frontend"


@pytest.mark.parametrize(
    "package_name,expected",
    [
        ["@plone/volto", "18.14.1"],
        ["@plonegovbr/volto-social-media", "2.0.0-alpha.5"],
    ],
)
def test_package_version(frontend_path, package_name: str, expected: str):
    func = frontend_utils.package_version
    result = func(frontend_path, package_name)
    assert result == expected


def test_update_version_mrs_developer_keeps_final_newline(tmp_path):
    """The rewritten mrs.developer.json ends with a newline, as package.json does."""
    import json

    from repoplone.utils.dependencies import frontend as frontend_utils

    path = tmp_path / "mrs.developer.json"
    path.write_text(
        json.dumps({"core": {"package": "@plone/volto", "tag": "18.14.1"}}, indent=2)
        + "\n"
    )

    changed = frontend_utils._update_version_mrs_developer(
        tmp_path, "@plone/volto", "18.14.2"
    )

    assert changed is True
    text = path.read_text()
    assert json.loads(text)["core"]["tag"] == "18.14.2"
    assert text.endswith("}\n")
    assert not text.endswith("}\n\n")
