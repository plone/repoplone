from .repository import Component
from .repository import RepositorySettings
from packaging.requirements import Requirement
from typing import NotRequired
from typing import Protocol
from typing import TypedDict


Requirements = dict[str, Requirement]


class RepositoryInfo(TypedDict):
    """Definition of a repository information."""

    url: str
    subdirectory: NotRequired[str]


class PackageConstraintInfo(TypedDict):
    """Definition on a Package constraint information."""

    type: str
    url: str
    repository: NotRequired[RepositoryInfo]
    warning: NotRequired[str]


class VersionChecker(Protocol):
    """Protocol for version checkers."""

    def __call__(
        self, settings: RepositorySettings, component: Component | None = None
    ) -> tuple[str, str, str]: ...


class VersionUpgrader(Protocol):
    """Protocol for version upgraders."""

    def __call__(
        self, settings: RepositorySettings, component: Component, version: str
    ) -> bool: ...


class MrsDeveloperEntry(TypedDict):
    """Definition of a mrs.developer.json entry."""

    package: str
    url: str
    https: str
    tag: str
    output: NotRequired[str]
    filterBlobs: bool
    develop: bool
