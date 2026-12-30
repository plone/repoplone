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
from urllib.parse import quote
from urllib.parse import urlencode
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

    def repository_url(self, target: Target) -> str:
        """Return the web address of the repository.

        :param target: The workflow that should publish.
        :returns: ``https://github.com/owner/repo``.
        """
        return f"https://{GITHUB_HOST}/{target.repository}"

    def npm_trust_config(self, target: Target, permissions: list[str]) -> dict:
        """Return the trusted publisher configuration of npm for the workflow.

        :param target: The workflow that should publish.
        :param permissions: Registry permissions, such as ``createPackage``.
        :returns: The configuration, as the npm trust endpoint expects it.
        """
        claims: dict[str, Any] = {
            "repository": target.repository,
            "workflow_ref": {"file": target.workflow},
        }
        if target.environment:
            claims["environment"] = target.environment
        return {"type": "github", "claims": claims, "permissions": permissions}

    def npm_config_matches(self, config: dict[str, Any], target: Target) -> bool:
        """Return whether an npm configuration trusts the same workflow.

        :param config: A configuration listed by the registry.
        :param target: The workflow that should publish.
        :returns: ``True`` for the same provider, repository, file and environment.
        """
        claims = _dict_or_empty(config.get("claims"))
        workflow_ref = _dict_or_empty(claims.get("workflow_ref"))
        return (
            config.get("type") == "github"
            and claims.get("repository") == target.repository
            and workflow_ref.get("file") == target.workflow
            and (claims.get("environment") or "") == target.environment
        )

    def npm_config_expired(self, config: dict[str, Any]) -> bool:
        """Return whether a listed npm configuration says that it expired.

        npm documents the two-day expiry but not the field that reports it in
        the list, so only an explicit mark counts: a boolean ``expired`` key, or
        a ``status`` or ``state`` of ``expired``. Anything else is not expired.

        :param config: A configuration listed by the registry.
        :returns: ``True`` only when the configuration says so.
        """
        if config.get("expired") is True:
            return True
        return any(
            str(config.get(key, "")).lower() == "expired" for key in ("status", "state")
        )

    def npm_describe_config(self, config: dict[str, Any]) -> str:
        """Describe an npm configuration for messages.

        :param config: A configuration listed by the registry.
        :returns: Text such as ``github owner/repo release.yml (env release)``.
        """
        claims = _dict_or_empty(config.get("claims"))
        workflow_ref = _dict_or_empty(claims.get("workflow_ref"))
        text = (
            f"{config.get('type', '?')} {claims.get('repository', '?')} "
            f"{workflow_ref.get('file', '?')}"
        )
        if claims.get("environment"):
            text += f" (env {claims['environment']})"
        return text

    def pypi_form(self, target: Target) -> list[tuple[str, str]]:
        """Return the fields of the PyPI trusted publisher form for GitHub.

        :param target: The workflow that should publish.
        :returns: The label and value of each field.
        """
        owner, repo = target.repository.split("/", 1)
        return [
            ("Owner", owner),
            ("Repository name", repo),
            ("Workflow name", target.workflow),
            ("Environment name", target.environment or "(leave empty)"),
        ]

    def pypi_project_page(self, index: str, name: str, target: Target) -> str:
        """Return the PyPI page of a project, with the GitHub fields filled in.

        :param index: PyPI URL.
        :param name: Project name.
        :param target: The workflow that should publish.
        :returns: The URL.
        """
        owner, repo = target.repository.split("/", 1)
        params = {
            "provider": "github",
            "owner": owner,
            "repository": repo,
            "workflow_filename": target.workflow,
        }
        if target.environment:
            params["environment"] = target.environment
        return (
            f"{index.rstrip('/')}/manage/project/{quote(name, safe='')}"
            f"/settings/publishing/?{urlencode(params)}"
        )


def _dict_or_empty(value: Any) -> dict[str, Any]:
    """Return the value when it is a JSON object, else an empty object.

    :param value: A part of a configuration listed by the registry.
    :returns: The value, or ``{}``.
    """
    return value if isinstance(value, dict) else {}
