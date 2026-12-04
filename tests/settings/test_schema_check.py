"""Warn about spec 2 keys that the specification 2 JSON Schema does not accept.

Loading a file keeps working: the problems are printed as warnings, and
``settings sanity-check`` reports them as errors. Spec 1 files are not
validated against the spec 2 schema at all.
"""

from pathlib import Path
from repoplone.settings import schema_check

import pytest
import warnings


RESOURCES = Path(__file__).parent.parent / "_resources" / "repository_toml"


def _valid_spec2_fixtures() -> list[Path]:
    return sorted(
        path for path in RESOURCES.glob("spec2_*.toml") if "invalid" not in path.name
    )


def _fixture(name: str) -> Path:
    return RESOURCES / name


def test_there_are_valid_spec2_fixtures_to_check():
    """Population guard: the clean-file test below must not pass on nothing."""
    assert len(_valid_spec2_fixtures()) >= 10


@pytest.mark.parametrize(
    "path",
    _valid_spec2_fixtures(),
    ids=[path.name for path in _valid_spec2_fixtures()],
)
def test_valid_spec2_file_has_no_problems(path: Path):
    assert schema_check.problems(path) == []


def test_unknown_package_key_is_named_with_its_table():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_unknown_package_key.toml")
    )
    assert message.startswith("[[package]] #1 (acme.core)")
    assert "unknown key 'publsh'" in message
    assert "Did you mean 'publish'" in message


def test_plone_versions_on_a_node_package_is_reported():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_plone_versions_on_node.toml")
    )
    assert message.startswith("[[package]] #1 (@acme/volto-core)")
    assert "plone_versions" in message
    assert "node-volto" in message
    assert "does not apply" in message


def test_python_versions_on_a_node_package_is_reported():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_python_versions_on_node.toml")
    )
    assert "python_version" in message
    assert "does not apply" in message


def test_base_package_on_a_generic_package_is_reported():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_base_package_on_generic.toml")
    )
    assert "base_package" in message
    assert "does not apply" in message


def test_unknown_component_key_is_named_with_its_table():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_component_unknown_key.toml")
    )
    assert message.startswith("[[component]] #1 (volto)")
    assert "unknown key 'base_pakage'" in message
    assert "Did you mean 'base_package'" in message


def test_unknown_towncrier_key_is_named_with_its_table():
    [message] = schema_check.problems(
        _fixture("spec2_invalid_towncrier_package_unknown_key.toml")
    )
    assert "[towncrier]" in message
    assert "unknown key 'setings'" in message


def test_release_table_problems_are_left_to_the_release_checks():
    """The release table has its own errors, naming the step at fault."""
    assert schema_check.problems(_fixture("spec2_invalid_old_step_id.toml")) == []


def test_loading_a_spec2_file_warns_once_per_problem(repository_toml_factory):
    from repoplone.settings import _get_raw_settings

    root = repository_toml_factory(
        "repository_toml/spec2_invalid_plone_versions_on_node.toml"
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _get_raw_settings(root)
    messages = [str(item.message) for item in caught]
    assert len([m for m in messages if "plone_versions" in m]) == 1
    assert len([m for m in messages if "does not apply" in m]) == 1
    assert all(item.category is UserWarning for item in caught)


def test_spec1_file_is_not_validated_against_the_spec2_schema(
    repository_toml_factory,
):
    """A spec 1 file keeps its own rules: only the deprecations are reported."""
    from repoplone.settings import _get_raw_settings

    root = repository_toml_factory("repository_toml/deprecated_100.toml")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _get_raw_settings(root)
    messages = [str(item.message) for item in caught]
    assert messages
    assert all("is deprecated and not supported in spec 2" in m for m in messages)
