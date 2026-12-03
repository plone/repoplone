from .base import ExternalCommand
from packaging.version import InvalidVersion
from packaging.version import Version as PyPIVersion

import os


class UV(ExternalCommand):
    command: str = "uv"
    default_index: str = "pypi.org"
    min_version: str = "0.8.15"

    def check_version(self) -> bool:
        """Check if the installed version of UV is at least the minimum version.

        A uv that is missing, fails, or prints an unknown version does not pass.

        :returns: Whether uv is at least ``min_version``.
        """
        result = self._run(self.command, ["--version"])
        if result.returncode:
            return False
        # Parse a version number like `uv 0.8.15 (8473ecba1 2025-09-03)`
        parts = result.stdout.strip().split(" ")
        try:
            version = PyPIVersion(parts[1])
        except (IndexError, InvalidVersion):
            return False
        return version >= PyPIVersion(self.min_version)

    def _sanity_authenticated(self) -> str:
        """Try to validate if we are authenticated on pypi."""
        error = ""
        token = os.getenv("UV_PUBLISH_TOKEN")
        if not token:
            result = self._run("uv", ["auth", "token", self.default_index])
            if result.returncode:
                error = f"You are not authenticated to pypi using UV. {result.stderr}"
        return error

    def check_authentication(self) -> bool:
        """Check if we are authenticated on pypi."""
        error = self._sanity_authenticated()
        return not bool(error)

    def build(self) -> bool:
        """Build the package."""
        result = self._run(self.command, ["build"])
        if result.returncode:
            raise RuntimeError(f"UV build failed {result.stderr}")
        return True

    def publish(self) -> bool:
        """Build the package."""
        result = self._run(self.command, ["publish"])
        if result.returncode:
            raise RuntimeError(f"UV publish failed {result.stderr}")
        return True
