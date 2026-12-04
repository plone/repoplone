from .base import ExternalCommand
from packaging.version import InvalidVersion
from packaging.version import Version as PyPIVersion

import os


class UV(ExternalCommand):
    command: str = "uv"
    default_index: str = "https://upload.pypi.org/legacy/"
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

    def _sanity_authenticated(self, index: str = "") -> str:
        """Try to validate if we are authenticated on the publishing index.

        ``UV_PUBLISH_TOKEN`` answers for every index, so it skips the lookup.

        :param index: Registry URL to look the credentials up for. Defaults to
            the PyPI upload URL.
        :returns: An error message, or an empty string.
        """
        error = ""
        token = os.getenv("UV_PUBLISH_TOKEN")
        if not token:
            index = index or self.default_index
            result = self._run("uv", ["auth", "token", index])
            if result.returncode:
                error = (
                    f"You are not authenticated to {index} using UV. {result.stderr}"
                )
        return error

    def check_authentication(self, index: str = "") -> bool:
        """Check if we are authenticated on the publishing index.

        :param index: Registry URL to check. Defaults to the PyPI upload URL.
        :returns: Whether uv has credentials for the index.
        """
        error = self._sanity_authenticated(index)
        return not bool(error)

    def build(self) -> bool:
        """Build the package."""
        result = self._run(self.command, ["build"])
        if result.returncode:
            raise RuntimeError(f"UV build failed {result.stderr}")
        return True

    def publish(self, index: str = "") -> bool:
        """Upload the built files in ``dist/``.

        uv exits with code 0 when it skips a file, such as one whose name is
        not normalized, and it only says so in a warning. That is a failed
        upload here: the package would not reach its registry.

        :param index: Upload URL of the registry, given to uv as
            ``--publish-url``. Empty leaves uv on its default.
        :returns: Whether every file was uploaded.
        :raises RuntimeError: if uv fails, or skips a file.
        """
        args = ["publish"]
        if index:
            args.extend(["--publish-url", index])
        result = self._run(self.command, args)
        if result.returncode:
            raise RuntimeError(f"UV publish failed {result.stderr}")
        skipped = skipped_upload_warnings(result.stdout + result.stderr)
        if skipped:
            warnings = "; ".join(skipped)
            raise RuntimeError(
                f"UV publish skipped {len(skipped)} file(s), so they did not "
                f"reach the registry: {warnings}"
            )
        return True


def skipped_upload_warnings(output: str) -> list[str]:
    """Return the warnings in uv's output about files it skipped.

    A skipped file gets a line such as
    ``warning: `hello.plone-1.1.0-py3-none-any.whl` has a non-normalized
    filename (expected `hello_plone-1.1.0-py3-none-any.whl`), skipping``.

    :param output: Standard output and error of ``uv publish``.
    :returns: The warnings, without the ``warning:`` prefix.
    """
    skipped: list[str] = []
    for line in output.splitlines():
        text = line.strip()
        if text.startswith("warning:") and text.endswith(", skipping"):
            skipped.append(text.removeprefix("warning:").strip())
    return skipped
