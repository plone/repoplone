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

    def repository_url(self, target: Target) -> str:
        """Return the web address of the repository.

        :param target: The workflow that should publish.
        :returns: The address, without a trailing slash.
        """
        ...

    def npm_trust_config(
        self, target: Target, permissions: list[str]
    ) -> dict[str, Any]:
        """Return the npm trusted publisher configuration for the workflow.

        :param target: The workflow that should publish.
        :param permissions: Registry permissions, such as ``createPackage``.
        :returns: The configuration, as the npm trust endpoint expects it.
        """
        ...

    def npm_config_matches(self, config: dict[str, Any], target: Target) -> bool:
        """Return whether an npm configuration trusts the same workflow.

        :param config: A configuration listed by the registry.
        :param target: The workflow that should publish.
        :returns: ``True`` for the same provider, repository, file and environment.
        """
        ...

    def npm_config_expired(self, config: dict[str, Any]) -> bool:
        """Return whether a listed npm configuration says that it expired.

        :param config: A configuration listed by the registry.
        :returns: ``True`` only when the configuration says so.
        """
        ...

    def npm_describe_config(self, config: dict[str, Any]) -> str:
        """Describe an npm configuration for messages.

        :param config: A configuration listed by the registry.
        :returns: Short text for people.
        """
        ...

    def pypi_form(self, target: Target) -> list[tuple[str, str]]:
        """Return the fields of the PyPI trusted publisher form.

        :param target: The workflow that should publish.
        :returns: The label and value of each field.
        """
        ...

    def pypi_project_page(self, index: str, name: str, target: Target) -> str:
        """Return the PyPI page of a project, with the fields filled in.

        :param index: PyPI URL.
        :param name: Project name.
        :param target: The workflow that should publish.
        :returns: The URL.
        """
        ...
