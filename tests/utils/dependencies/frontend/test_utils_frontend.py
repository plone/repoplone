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


SINGLE_DOCUMENT_LOCKFILE = """\
lockfileVersion: '9.0'

packages:

  '@plonegovbr/volto-social-media@2.0.0-alpha.5':
    resolution: {integrity: sha512-fake}
"""

TWO_DOCUMENT_LOCKFILE = """\
---
lockfileVersion: '9.0'

importers:

  .:
    configDependencies:
      '@plone/pnpm-plugin-volto':
        specifier: ^19.9.0
        version: 19.9.0

packages:

  '@plone/pnpm-plugin-volto@19.9.0':
    resolution: {integrity: sha512-fake}

---
lockfileVersion: '9.0'

packages:

  '@plonegovbr/volto-social-media@2.0.0-alpha.5':
    resolution: {integrity: sha512-fake}
"""


@pytest.mark.parametrize(
    "content,expected",
    [
        [SINGLE_DOCUMENT_LOCKFILE, 1],
        [TWO_DOCUMENT_LOCKFILE, 2],
    ],
)
def test__load_lockfile(tmp_path, content: str, expected: int):
    lock_path = tmp_path / "pnpm-lock.yaml"
    lock_path.write_text(content)
    result = frontend_utils._load_lockfile(lock_path)
    assert len(result) == expected
    assert all(isinstance(document, dict) for document in result)


@pytest.mark.parametrize(
    "package_name,expected",
    [
        ["@plonegovbr/volto-social-media", "2.0.0-alpha.5"],
        ["@plone/pnpm-plugin-volto", "19.9.0"],
    ],
)
def test_package_version_two_document_lockfile(
    tmp_path, package_name: str, expected: str
):
    (tmp_path / "pnpm-lock.yaml").write_text(TWO_DOCUMENT_LOCKFILE)
    func = frontend_utils.package_version
    result = func(tmp_path, package_name)
    assert result == expected
