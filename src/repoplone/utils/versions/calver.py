from datetime import date
from repoplone.exceptions import RepoPloneException

import re


CALVER_BUMPS = [
    "calver",
]

#: A calver version: eight digits, a dot and a positive integer.
CALVER_PATTERN = re.compile(r"[0-9]{8}\.[1-9][0-9]*")


class InvalidCalverVersion(RepoPloneException, ValueError):
    """Raised when a current version is not in ``YYYYMMDD.N`` form.

    It is a :class:`RepoPloneException`, so the command line prints it as an
    error. It stays a :class:`ValueError` for callers that catch that.
    """


def bumps() -> list[str]:
    """Return the list of supported version bumps."""
    return CALVER_BUMPS


def check_version(version: str) -> None:
    """Refuse a version that is not calver ``YYYYMMDD.N``.

    :param version: the current version, without surrounding whitespace
    :raises InvalidCalverVersion: if the version is not ``YYYYMMDD.N``
    """
    if not CALVER_PATTERN.fullmatch(version):
        raise InvalidCalverVersion(f"{version} is not a calver version (YYYYMMDD.N)")


def next_version(desired_version: str, original_version: str) -> str:
    """Return the next calver version for this project.

    desired_version could be "calver" to get today's date

    :raises InvalidCalverVersion: if original_version is not ``YYYYMMDD.N``
    """
    if desired_version not in CALVER_BUMPS:
        raise ValueError(f"Unsupported calver bump: {desired_version}")

    check_version(original_version)
    base_version, minor = original_version.split(".")
    today = date.today().strftime("%Y%m%d")
    if today == base_version:
        next_minor = int(minor) + 1
        nv = f"{today}.{next_minor}"
    else:
        nv = f"{today}.1"
    return nv
