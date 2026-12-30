"""The interface a publishing system must offer to the status check.

The check compares what a registry says with the workflow that should
publish. Only :mod:`repoplone.publishing._actions` implements it today.
"""

from pathlib import Path
from repoplone.publishing._types import Target
from typing import Any
from typing import Protocol


class Provider(Protocol):
    """What the status check needs from the system that runs the publishing."""

    #: Workflow file checked when ``--workflow`` is not given.
    default_workflow: str
    #: Environment checked when ``--environment`` is not given.
    default_environment: str

    def workflow_warning(self, root: Path, workflow: str) -> str:
        """Return a warning when the workflow file is not where it should be.

        :param root: Root of the repository.
        :param workflow: Workflow file name.
        :returns: The warning, or an empty string.
        """
        ...

    def npm_matches(
        self, version: dict[str, Any], statement: dict[str, Any], target: Target
    ) -> bool:
        """Return whether a published npm version came from the target.

        :param version: The version document of the packument.
        :param statement: The provenance statement of that version.
        :param target: The workflow that should publish.
        :returns: ``True`` when the version was published from the target and
            the registry records a trusted publisher for it.
        """
        ...

    def npm_source(self, statement: dict[str, Any]) -> str:
        """Describe the workflow named by a provenance statement.

        :param statement: The provenance statement.
        :returns: Text such as ``owner/repo release.yml``, or an empty string.
        """
        ...

    def pypi_matches(self, publisher: dict[str, Any], target: Target) -> bool:
        """Return whether a PyPI publisher entry is the target.

        :param publisher: A publisher of the integrity API.
        :param target: The workflow that should publish.
        :returns: ``True`` for the same repository, workflow and environment.
        """
        ...

    def pypi_source(self, publisher: dict[str, Any]) -> str:
        """Describe a PyPI publisher entry.

        :param publisher: A publisher of the integrity API.
        :returns: Text such as ``owner/repo release.yml (environment release)``.
        """
        ...
