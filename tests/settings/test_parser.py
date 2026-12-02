from pathlib import Path
from repoplone.settings import parser

import pytest


@pytest.fixture
def project(repository_toml_factory) -> Path:
    root = repository_toml_factory("repository_toml/updated.toml")
    (root / "backend" / "src").mkdir(parents=True)
    return root


@pytest.mark.parametrize("subpath", [".", "backend", "backend/src"])
def test_find_settings_file(project: Path, subpath: str):
    result = parser.find_settings_file(project / subpath)
    assert result == (project / "repository.toml").resolve()


def test_find_settings_file_missing(tmp_path: Path):
    assert parser.find_settings_file(tmp_path) is None


def test_parse_config_root(project: Path):
    result = parser.parse_config(project / "backend")
    assert result.repository.__root__ == project.resolve()


def test_parse_config_missing(test_dir: Path):
    with pytest.raises(RuntimeError, match=r"No repository\.toml found"):
        parser.parse_config(test_dir)
