from dynaconf import Dynaconf
from dynaconf.base import LazySettings
from pathlib import Path


SETTINGS_FILE = "repository.toml"


def _default_toml_path() -> Path:
    """Return the default path for the default.toml file."""
    return Path(__file__).parent / "default.toml"


def find_settings_file(cwd_path: Path) -> Path | None:
    """Return the closest ``repository.toml`` at or above a directory.

    Dynaconf's own lookup also walks up from the directory of the script that
    started Python. With an editable install, that is RepoPlone's checkout,
    which has a ``repository.toml`` of its own, and it would win over the
    project the command runs in. Only the working directory and its parents
    are searched here.

    :param cwd_path: Directory the command runs in.
    :returns: Absolute path of the settings file, or ``None`` if there is none.
    """
    for directory in (cwd_path, *cwd_path.parents):
        candidate = directory / SETTINGS_FILE
        if candidate.is_file():
            return candidate.resolve()
    return None


def parse_config(cwd_path: Path) -> LazySettings:
    """Parse repo settings.

    :param cwd_path: Directory the command runs in.
    :returns: The parsed settings.
    :raises RuntimeError: If no ``repository.toml`` is found.
    """
    settings_path = find_settings_file(cwd_path)
    if settings_path is None:
        raise RuntimeError(f"No {SETTINGS_FILE} found at or above {cwd_path}")
    settings = Dynaconf(
        root_path=settings_path.parent,
        preload=[_default_toml_path()],
        settings_files=[settings_path],
        merge_enabled=False,
    )
    settings.repository.__root__ = settings_path.parent
    return settings
