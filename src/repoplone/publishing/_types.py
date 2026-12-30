"""States and reports of the publishing status."""

from dataclasses import dataclass
from enum import StrEnum
from repoplone import _types as t


class State(StrEnum):
    """What the registry says about the trusted publisher of a package.

    ``ok``: a release came from the repository and workflow.
    ``unconfirmed``: the package exists, but no release found came from them.
    ``missing``: the package is not on its registry yet.
    ``processing``: npm holds back the first version (``0.0.0-stage``); only
    ``setup`` reports it.
    ``unsupported``: its ``publishing.index`` is neither npmjs.org nor PyPI.
    ``error``: the registry could not be read.
    """

    OK = "ok"
    UNCONFIRMED = "unconfirmed"
    MISSING = "missing"
    PROCESSING = "processing"
    UNSUPPORTED = "unsupported"
    ERROR = "error"


@dataclass(frozen=True)
class Target:
    """The workflow that should publish a package.

    :param repository: Repository, ``owner/repo``.
    :param workflow: Workflow file name, such as ``release.yml``.
    :param environment: Environment of the publish job, or an empty string.
    """

    repository: str
    workflow: str
    environment: str = ""


@dataclass
class Report:
    """The status of one package.

    :param package: The package, from ``repository.toml``.
    :param index: The registry the package is published to.
    :param state: What the registry says.
    :param detail: A short explanation for people.
    """

    package: t.Package
    index: str
    state: State
    detail: str = ""

    def as_dict(self) -> dict[str, str | None]:
        """Return the report as the JSON object of the command.

        :returns: The name, family, index, state and detail of the package.
        """
        return {
            "name": self.package.name,
            "family": self.package.family,
            "index": self.index,
            "state": str(self.state),
            "detail": self.detail,
        }
