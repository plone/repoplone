"""Check the trusted publishers of the packages of a repository."""

from dataclasses import dataclass
from dataclasses import field
from repoplone import _types as t
from repoplone import exceptions
from repoplone.publishing import _actions as actions
from repoplone.publishing import pypi
from repoplone.publishing._console import warn
from repoplone.publishing._console import working
from repoplone.publishing._provider import Provider
from repoplone.publishing._types import Report
from repoplone.publishing._types import State
from repoplone.publishing._types import Target
from repoplone.publishing.npm import registry as npm
from urllib.parse import urlsplit

import httpx


NPM_HOSTS = ("registry.npmjs.org",)
PYPI_HOSTS = ("pypi.org", "upload.pypi.org")


@dataclass
class Status:
    """The result of one run of the check.

    :param repository: ``owner/repo``, or ``None`` when it is not known.
    :param workflow: Workflow file name.
    :param environment: Environment name, or ``None`` for none.
    :param reports: One report per checked package.
    """

    repository: str | None
    workflow: str
    environment: str | None
    reports: list[Report] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        """Return whether a registry could not be read.

        :returns: ``True`` when any report is in the ``error`` state.
        """
        return any(report.state == State.ERROR for report in self.reports)


def trusted(packages: list[t.Package]) -> list[t.Package]:
    """Return the enabled packages with ``mode = "trusted"``.

    :param packages: Packages of the repository.
    :returns: The packages to check, in document order.
    """
    return [
        package
        for package in packages
        if package.enabled and package.publishing_mode == t.PUBLISH_TRUSTED
    ]


def select(packages: list[t.Package], names: list[str]) -> list[t.Package]:
    """Return the packages named on the command line, or every trusted one.

    :param packages: Packages of the repository.
    :param names: Package names given with ``--package``.
    :returns: The packages to check.
    :raises RepoPloneException: When a name is unknown, disabled or not trusted.
    """
    if not names:
        return trusted(packages)
    known = {package.name: package for package in packages}
    chosen: list[t.Package] = []
    for name in names:
        if name not in known:
            raise exceptions.RepoPloneException(
                f"Unknown package {name}. Known packages: {', '.join(sorted(known))}."
            )
        package = known[name]
        if not package.enabled:
            raise exceptions.RepoPloneException(
                f"{name} is disabled in repository.toml."
            )
        if package.publishing_mode != t.PUBLISH_TRUSTED:
            raise exceptions.RepoPloneException(
                f"{name} has mode {package.publishing_mode!r} in repository.toml. "
                'Set mode = "trusted" to check its trusted publisher.'
            )
        if package not in chosen:
            chosen.append(package)
    return chosen


def index_of(package: t.Package) -> str:
    """Return the registry index a package is published to.

    :param package: The package.
    :returns: Its ``publishing.index``, or the default one of its family.
    """
    return package.publishing_index or t.DEFAULT_PUBLISH_INDEXES.get(package.family, "")


def is_supported(package: t.Package, index: str) -> bool:
    """Return whether the index is the registry of the package's family.

    The host is compared: npmjs.org for npm, and PyPI for Python. The upload
    address of PyPI is PyPI too.

    :param package: The package.
    :param index: Its index.
    :returns: ``True`` for npmjs.org and PyPI; ``False`` for anything else.
    """
    host = urlsplit(index).hostname or ""
    if package.family == t.FAMILY_NODE:
        return host in NPM_HOSTS
    if package.family == t.FAMILY_PYTHON:
        return host in PYPI_HOSTS
    return False


def _check_one(
    package: t.Package,
    target: Target,
    provider: Provider,
    npm_client: httpx.Client,
    pypi_client: httpx.Client,
) -> Report:
    """Check one package, or report that its index is not supported.

    A package on an unsupported index sends no request at all.

    :param package: The package.
    :param target: The workflow that should publish.
    :param provider: The publishing provider.
    :param npm_client: npm client.
    :param pypi_client: PyPI client.
    :returns: The report of the package.
    """
    index = index_of(package)
    if not is_supported(package, index):
        return Report(
            package,
            index,
            State.UNSUPPORTED,
            "publishing.index is not npmjs.org or PyPI: not checked",
        )
    if package.family == t.FAMILY_NODE:
        state, detail = npm.check(npm_client, package, target, provider)
    else:
        state, detail = pypi.check(pypi_client, package, target, provider)
    return Report(package, index, state, detail)


def _repository(repository: str | None, remote_origin: str) -> str:
    """Return the repository to check, from the option or the origin remote.

    :param repository: The ``--repository`` value, or ``None``.
    :param remote_origin: The origin remote URL of the repository.
    :returns: ``owner/repo``.
    :raises RepoPloneException: When the value or the remote is not usable.
    """
    if repository:
        return actions.validate_repository(repository)
    return actions.repository_from_remote(remote_origin)


def check(
    settings: t.RepositorySettings,
    names: list[str],
    repository: str | None,
    workflow: str | None,
    environment: str | None,
) -> Status:
    """Check the trusted publishers of the selected packages.

    Progress goes to standard error. A missing repository only matters when a
    package is checked: with no trusted package, the status says so, and the
    repository is shown when it is known.

    :param settings: Repository settings.
    :param names: Package names; empty for every trusted package.
    :param repository: ``owner/repo``, or ``None`` for the origin remote.
    :param workflow: Workflow file name, or ``None`` for the default.
    :param environment: Environment name; ``None`` for the default, an empty
        string for none.
    :returns: The status, with one report per package.
    :raises RepoPloneException: When the input cannot be checked.
    """
    provider = actions.ActionsProvider()
    chosen = select(settings.packages, names)
    workflow_name = actions.validate_workflow(workflow or provider.default_workflow)
    env = provider.default_environment if environment is None else environment
    if not chosen:
        known = _known_repository(repository, settings.remote_origin)
        return Status(known, workflow_name, env or None)
    target = Target(
        repository=_repository(repository, settings.remote_origin),
        workflow=workflow_name,
        environment=env,
    )
    warning = provider.workflow_warning(settings.root_path, workflow_name)
    if warning:
        warn(warning)
    status = Status(target.repository, workflow_name, env or None)
    npm_client = npm.make_client()
    pypi_client = pypi.make_client()
    try:
        with working("Checking the trusted publishers on npm and PyPI..."):
            for package in chosen:
                status.reports.append(
                    _check_one(package, target, provider, npm_client, pypi_client)
                )
    finally:
        npm_client.close()
        pypi_client.close()
    return status


def _known_repository(repository: str | None, remote_origin: str) -> str | None:
    """Return the repository when it is known, without failing.

    :param repository: The ``--repository`` value, or ``None``.
    :param remote_origin: The origin remote URL of the repository.
    :returns: ``owner/repo``, or ``None`` when no valid one is known.
    """
    try:
        return _repository(repository, remote_origin)
    except exceptions.RepoPloneException:
        return None
