"""The GitHub Actions implementation of the publishing provider.

This module is the only place of the publishing status that knows the GitHub
remote syntax, the workflow folder, the URL of the repository in the npm
provenance and the publisher fields of PyPI. A GitLab implementation would
sit beside it and be chosen by the remote in the same way.
"""

from pathlib import Path
from repoplone import exceptions
from repoplone.publishing._types import Target
from repoplone.utils._github import _get_owner_repo
from typing import Any
from urllib.parse import urlsplit

import re


DEFAULT_WORKFLOW = "release.yml"
DEFAULT_ENVIRONMENT = "release"
WORKFLOWS_FOLDER = ".github/workflows"
REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GITHUB_HOST = "github.com"


def validate_repository(value: str) -> str:
    """Return the repository, when it has the form owner/repo.

    :param value: The repository, as the user gave it.
    :returns: The same value.
    :raises RepoPloneException: When the value is not owner/repo.
    """
    if not REPOSITORY_PATTERN.match(value):
        raise exceptions.RepoPloneException(
            f"{value!r} is not a repository. Use the form owner/repo."
        )
    return value


def repository_from_remote(remote_origin: str) -> str:
    """Return the repository of the origin remote.

    The remote URL is not echoed in the message: it may carry a credential.

    :param remote_origin: The origin remote URL, or an empty string.
    :returns: ``owner/repo``.
    :raises RepoPloneException: When there is no remote, or it is not on GitHub.
    """
    if not remote_origin:
        raise exceptions.RepoPloneException(
            "The repository has no origin remote. Pass --repository owner/repo."
        )
    try:
        return _get_owner_repo(remote_origin)
    except ValueError as exc:
        raise exceptions.RepoPloneException(
            "The origin remote is not on GitHub, so its publishers cannot be "
            "checked. Pass --repository owner/repo to check a GitHub repository."
        ) from exc


def validate_workflow(value: str) -> str:
    """Return the workflow file name, when it is a .yml or .yaml file name.

    :param value: The file name, as the user gave it.
    :returns: The same value.
    :raises RepoPloneException: When the value is not a file name of a workflow.
    """
    if "/" in value or not value.endswith((".yml", ".yaml")):
        raise exceptions.RepoPloneException(
            f"{value!r} is not a workflow file name. Use a name ending in .yml "
            "or .yaml, without a folder."
        )
    return value


def _slug(url: str) -> str:
    """Return ``owner/repo`` from the repository URL of a provenance statement.

    A URL on another host names no GitHub repository, so it gives an empty string.

    :param url: The repository URL, such as ``https://github.com/owner/repo``.
    :returns: The owner and repository, or an empty string.
    """
    parts = urlsplit(url)
    if (parts.hostname or "").lower() != GITHUB_HOST:
        return ""
    path = parts.path.strip("/")
    return path[:-4] if path.endswith(".git") else path


def _dict(value: Any) -> dict[str, Any]:
    """Return the value when it is a JSON object.

    :param value: A part of a provenance statement.
    :returns: The value.
    :raises ValueError: When it is not an object.
    """
    if not isinstance(value, dict):
        raise ValueError("The provenance statement has an unexpected shape.")
    return value


def _workflow_of(statement: dict[str, Any]) -> dict[str, Any]:
    """Return the workflow entry of a provenance statement.

    Each level of the statement must be an object when it is present; a
    missing level is an empty object.

    :param statement: The decoded provenance statement.
    :returns: The ``externalParameters.workflow`` object.
    :raises ValueError: When a level of the statement is not an object.
    """
    predicate = _dict(statement.get("predicate") or {})
    build = _dict(predicate.get("buildDefinition") or {})
    parameters = _dict(build.get("externalParameters") or {})
    return _dict(parameters.get("workflow") or {})


class ActionsProvider:
    """The publishing provider of GitHub Actions."""

    default_workflow = DEFAULT_WORKFLOW
    default_environment = DEFAULT_ENVIRONMENT

    def workflow_warning(self, root: Path, workflow: str) -> str:
        """Warn when the workflow file is not in the workflows folder.

        :param root: Root of the repository.
        :param workflow: Workflow file name.
        :returns: The warning, or an empty string when the file is there.
        """
        if (root / WORKFLOWS_FOLDER / workflow).is_file():
            return ""
        return (
            f"Warning: {workflow} is not in {WORKFLOWS_FOLDER}. Publishing only "
            "works from the workflow you trust (see --workflow)."
        )

    def npm_matches(
        self, version: dict[str, Any], statement: dict[str, Any], target: Target
    ) -> bool:
        """Return whether an npm version was published from the target workflow.

        Provenance alone is also possible with a token, so the registry must
        record a trusted publisher for the version as well. npm does not name
        the environment in its provenance, so only the repository and the
        workflow file are compared.

        :param version: The version document of the packument.
        :param statement: The provenance statement of that version.
        :param target: The workflow that should publish.
        :returns: ``True`` when both match.
        """
        user = version.get("_npmUser") or {}
        if not isinstance(user, dict) or not user.get("trustedPublisher"):
            return False
        workflow = _workflow_of(statement)
        return (
            _slug(str(workflow.get("repository", ""))).lower()
            == (target.repository.lower())
            and workflow.get("path") == f"{WORKFLOWS_FOLDER}/{target.workflow}"
        )

    def npm_source(self, statement: dict[str, Any]) -> str:
        """Describe the workflow named by a provenance statement.

        :param statement: The provenance statement.
        :returns: Text such as ``owner/repo release.yml``, or an empty string.
        """
        workflow = _workflow_of(statement)
        slug = _slug(str(workflow.get("repository", "")))
        path = str(workflow.get("path", ""))
        return " ".join(part for part in (slug, path.rsplit("/", 1)[-1]) if part)

    def pypi_matches(self, publisher: dict[str, Any], target: Target) -> bool:
        """Return whether a PyPI publisher entry is the target.

        :param publisher: A publisher of the integrity API.
        :param target: The workflow that should publish.
        :returns: ``True`` for the same repository, workflow and environment.
        """
        return (
            str(publisher.get("kind", "")).lower() == "github"
            and str(publisher.get("repository", "")).lower()
            == target.repository.lower()
            and publisher.get("workflow") == target.workflow
            and (publisher.get("environment") or "") == target.environment
        )

    def pypi_source(self, publisher: dict[str, Any]) -> str:
        """Describe a PyPI publisher entry.

        :param publisher: A publisher of the integrity API.
        :returns: Text such as ``owner/repo release.yml (environment release)``.
        """
        text = f"{publisher.get('repository', '?')} {publisher.get('workflow', '?')}"
        if publisher.get("environment"):
            text += f" (environment {publisher['environment']})"
        return text
