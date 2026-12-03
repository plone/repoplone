"""Cover how repoplone reads and pins a node component's base package.

Aurora pins ``@plone/aurora`` as a pnpm config dependency in
``pnpm-workspace.yaml``; pnpm 9+ writes ``pnpm-lock.yaml`` as two YAML
documents, the first of which records it once installed.
"""

from pathlib import Path
from repoplone.utils.dependencies import frontend

import json
import pytest


WORKSPACE = """packages:
  - '../packages/videos-core'

# Plone Aurora and its catalog. To upgrade:
#
#   pnpm add --config @plone/aurora@<version>
configDependencies:
  '@plone/aurora': 1.0.0-alpha.30  # keep in step with the backend

overrides:
  react: ^19.2.7
"""

LOCKFILE = """---
lockfileVersion: '9.0'

importers:
  .:
    configDependencies:
      '@plone/aurora':
        specifier: 1.0.0-alpha.30
        version: 1.0.0-alpha.30+sha512-abcdef==

---
lockfileVersion: '9.0'

importers:
  .:
    dependencies:
      react:
        specifier: ^19.2.7
        version: 19.2.7

packages:
  react@19.2.7:
    resolution: {integrity: sha512-xyz==}
"""


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "pnpm-workspace.yaml").write_text(WORKSPACE)
    (tmp_path / "pnpm-lock.yaml").write_text(LOCKFILE)
    return tmp_path


def test_version_from_the_workspace_file(workspace: Path):
    version = frontend.config_dependency_version(workspace, "@plone/aurora")
    assert version == "1.0.0-alpha.30"


def test_the_workspace_file_wins(workspace: Path):
    path = workspace / "pnpm-workspace.yaml"
    path.write_text(path.read_text().replace("alpha.30 ", "alpha.31 "))
    version = frontend.config_dependency_version(workspace, "@plone/aurora")
    assert version == "1.0.0-alpha.31"


def test_version_falls_back_to_the_lockfile(workspace: Path):
    """The lockfile records an integrity suffix: it is not part of the version."""
    (workspace / "pnpm-workspace.yaml").unlink()
    version = frontend.config_dependency_version(workspace, "@plone/aurora")
    assert version == "1.0.0-alpha.30"


def test_no_config_dependency(workspace: Path):
    assert frontend.config_dependency_version(workspace, "@plone/volto") is None
    assert frontend.config_dependency_version(workspace.parent, "@plone/x") is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ["1.0.0", "1.0.0"],
        ["1.0.0-alpha.30+sha512-AbC/12+==", "1.0.0-alpha.30"],
        [None, ""],
    ],
)
def test_strip_integrity(value, expected: str):
    assert frontend._strip_integrity(value) == expected


def test_update_keeps_comments_and_quotes(workspace: Path):
    changed = frontend.update_config_dependency(
        workspace, "@plone/aurora", "1.0.0-alpha.31"
    )
    assert changed is True
    expected = WORKSPACE.replace(
        "'@plone/aurora': 1.0.0-alpha.30  # keep in step with the backend",
        "'@plone/aurora': 1.0.0-alpha.31  # keep in step with the backend",
    )
    assert (workspace / "pnpm-workspace.yaml").read_text() == expected
    assert frontend.config_dependency_version(workspace, "@plone/aurora") == (
        "1.0.0-alpha.31"
    )


def test_update_keeps_a_quoted_value(workspace: Path):
    path = workspace / "pnpm-workspace.yaml"
    path.write_text("configDependencies:\n  \"@plone/aurora\": '1.0.0+sha512-x=='\n")
    frontend.update_config_dependency(workspace, "@plone/aurora", "1.1.0")
    assert path.read_text() == "configDependencies:\n  \"@plone/aurora\": '1.1.0'\n"


def test_update_to_the_same_version_is_a_no_op(workspace: Path):
    before = (workspace / "pnpm-workspace.yaml").read_text()
    changed = frontend.update_config_dependency(
        workspace, "@plone/aurora", "1.0.0-alpha.30"
    )
    assert changed is False
    assert (workspace / "pnpm-workspace.yaml").read_text() == before


def test_update_ignores_the_key_in_another_section(workspace: Path):
    """``overrides`` may name the package too; only configDependencies counts."""
    path = workspace / "pnpm-workspace.yaml"
    path.write_text("overrides:\n  '@plone/aurora': 1.0.0\n")
    with pytest.raises(ValueError, match="No configDependencies entry"):
        frontend.update_config_dependency(workspace, "@plone/aurora", "1.1.0")


def test_update_without_a_workspace_file(tmp_path: Path):
    with pytest.raises(ValueError, match=r"No pnpm-workspace\.yaml"):
        frontend.update_config_dependency(tmp_path, "@plone/aurora", "1.1.0")


# --------------------------------------------------------------- lockfile


def test_two_document_lockfile_packages_are_merged(workspace: Path):
    documents = frontend._load_lockfile(workspace / "pnpm-lock.yaml")
    assert len(documents) == 2
    dependencies = frontend.__dict__["__get_project_dependencies"](
        workspace / "pnpm-lock.yaml"
    )
    assert dependencies["react"] == "19.2.7"


def test_package_version_without_mrs_developer(workspace: Path):
    assert frontend.package_version(workspace, "@plone/volto") is None


# ----------------------------------------------------- update_base_package


def test_update_base_package_of_a_volto_component(
    test_components_project, bust_path_cache
):
    from repoplone import settings

    result = settings.get_settings()
    volto = result.component("volto")
    assert frontend.update_base_package(
        result, "@plone/volto", "19.0.0-alpha.7", component=volto
    )
    data = json.loads(
        (test_components_project / "volto" / "mrs.developer.json").read_text()
    )
    assert data["core"]["tag"] == "19.0.0-alpha.7"


def test_update_base_package_of_an_aurora_component(
    test_components_project, bust_path_cache
):
    from repoplone import settings

    result = settings.get_settings()
    aurora = result.component("aurora")
    assert frontend.update_base_package(
        result, "@plone/aurora", "1.0.0-alpha.31", component=aurora
    )
    text = (test_components_project / "aurora" / "pnpm-workspace.yaml").read_text()
    assert "'@plone/aurora': 1.0.0-alpha.31\n" in text
    assert "pnpm add --config" in text


def test_update_base_package_in_member_package_json(
    test_components_project, bust_path_cache
):
    """A generic base package listed by a member package is pinned there."""
    from repoplone import settings

    core = test_components_project / "packages" / "videos-core" / "package.json"
    data = json.loads(core.read_text())
    data["dependencies"]["@acme/base"] = "1.0.0"
    core.write_text(json.dumps(data))
    result = settings.get_settings()
    volto = result.component("volto")
    assert frontend.update_base_package(result, "@acme/base", "2.0.0", component=volto)
    assert json.loads(core.read_text())["dependencies"]["@acme/base"] == "2.0.0"


def test_update_base_package_nowhere_to_pin(test_components_project, bust_path_cache):
    from repoplone import settings

    result = settings.get_settings()
    with pytest.raises(ValueError, match="No '@acme/base' entry"):
        frontend.update_base_package(
            result, "@acme/base", "2.0.0", component=result.component("volto")
        )
