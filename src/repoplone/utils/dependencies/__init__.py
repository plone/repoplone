from .constraints import fetch_package_constraints
from .constraints import get_package_constraints
from .constraints import plone_version_from_constraints
from .distribution import stamp_volto_version
from .distribution import sync_distribution
from .frontend import update_base_package as update_frontend_base_package
from .pyproject import current_base_package
from .pyproject import get_all_pinned_dependencies
from .pyproject import parse_pyproject
from .pyproject import update_pyproject
from .versions import check_backend_base_package
from .versions import check_frontend_base_package
from .versions import node_latest_package_version
from .versions import python_latest_package_version
from pathlib import Path
from repoplone import _types as t


def update_backend_constraints(
    settings: t.RepositorySettings,
    pyproject_path: Path,
    package_name: str,
    version: str,
) -> bool:
    """Update constraints for a base package in pyproject.toml.

    The classifiers follow the Plone version the upstream constraints pin, and
    the requires-python floor. ``settings`` is kept for the callers' signature.
    """
    if pyproject := parse_pyproject(pyproject_path):
        existing_pins = get_all_pinned_dependencies(pyproject)
        constraints, upstream = fetch_package_constraints(
            package_name, version, existing_pins
        )
        update_pyproject(
            pyproject_path,
            package_name,
            version,
            constraints,
            plone_version_from_constraints(upstream),
        )
        return True
    return False


__all__ = [
    "check_backend_base_package",
    "check_frontend_base_package",
    "current_base_package",
    "fetch_package_constraints",
    "get_all_pinned_dependencies",
    "get_package_constraints",
    "node_latest_package_version",
    "parse_pyproject",
    "plone_version_from_constraints",
    "python_latest_package_version",
    "stamp_volto_version",
    "sync_distribution",
    "update_backend_constraints",
    "update_frontend_base_package",
    "update_pyproject",
]
