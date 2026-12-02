from repoplone import _types as t
from repoplone import logger
from repoplone import utils
from repoplone.app import RepoPlone
from repoplone.integrations.make import Make
from repoplone.utils import dependencies
from repoplone.utils import display as dutils
from repoplone.utils import versions as v_utils
from repoplone.utils.versions import semver as semver_utils
from typing import Annotated

import typer


app = RepoPlone()


def _require_base_package(package: t.Package, component: str) -> None:
    """Fail cleanly when a component has no base package to track.

    A generic ``python`` or ``node`` package builds on no ecosystem, so there
    is no upstream version for these commands to report or upgrade.

    :param package: The family's primary package.
    :param component: Component name, as the user typed it.
    :raises typer.Exit: If the package declares no base package.
    """
    if not package.base_package:
        typer.echo(
            f"The {component} package {package.name} declares no base_package, "
            "so there is no Plone or Volto version to track."
        )
        raise typer.Exit(1)


def _require_valid_version(component: str, version: str) -> None:
    """Fail cleanly when a frontend version is not a semantic version.

    npm packages use semantic versioning, so a PyPI-style version such as
    ``2.0.0b3`` cannot be written to ``package.json`` or ``mrs.developer.json``.
    When the value is a valid PyPI version, suggest its semver spelling.

    :param component: Component name, ``backend`` or ``frontend``.
    :param version: Version the user asked for.
    :raises typer.Exit: If a frontend version is not a semantic version.
    """
    if component != "frontend" or version == "latest":
        return
    if semver_utils.is_semver(version):
        return
    message = f"Error: {version} is not a valid semantic version."
    try:
        suggestion = v_utils.convert_python_node_version(version)
    except ValueError:
        suggestion = ""
    if suggestion:
        message += f" Did you mean {suggestion}?"
    typer.echo(message)
    raise typer.Exit(1)


@app.command()
def info(ctx: typer.Context):
    """Report the base packages in use."""
    settings: t.RepositorySettings = ctx.obj.settings
    title = "Base packages"
    cols = [
        {"header": "Component"},
        {"header": "Package Name"},
    ]
    rows = []
    if settings.backend.enabled:
        rows.append(["Backend", settings.backend.base_package])
    if settings.frontend.enabled:
        rows.append(["Frontend", settings.frontend.base_package])
    table = dutils.table(title, cols, rows)
    dutils.print(table)


@app.command()
def check(ctx: typer.Context):
    """Check latest version of base package and compare it to our current pinning."""
    settings: t.RepositorySettings = ctx.obj.settings
    title = "Base packages versions"
    cols = [
        {"header": "Component"},
        {"header": "Package Name"},
        {"header": "Current Version"},
        {"header": "Latest Version"},
    ]
    rows = []
    for name, (check_func, _) in UPGRADE_FUNC.items():
        if getattr(settings, name).enabled:
            versions = check_func(settings)
            rows.append([name.title(), *versions])
    table = dutils.table(title, cols, rows)
    dutils.print(table)


def _upgrade_backend(settings: t.RepositorySettings, version: str) -> bool:
    """Upgrade a base dependency to a newer version."""
    package_name: str = settings.backend.base_package
    install_type = "branch" if version.startswith("@") else "version"
    logger.info(f"Getting {package_name} constraints for {install_type} {version}")
    if pyproject_path := utils.get_pyproject(settings):
        status = dependencies.update_backend_constraints(
            settings, pyproject_path, package_name, version
        )
        # Update versions.txt if it exists
        backend_path = settings.backend.path
        version_file = (backend_path / "version.txt").resolve()
        if status and version_file.exists():
            version_file.write_text(f"{version}\n")
        return status
    else:
        return False


def _upgrade_frontend(settings: t.RepositorySettings, version: str) -> bool:
    """Upgrade a base dependency to a newer version."""
    package_name: str = settings.frontend.base_package
    status = dependencies.update_frontend_base_package(settings, package_name, version)
    if status and dependencies.sync_distribution(settings, version):
        # The base package is a Volto distribution: distribution.json and the
        # Volto core tag were refreshed before 'make frontend-install' syncs the
        # lockfile.
        logger.info(f"Refreshed distribution enforcement for {package_name}@{version}")
    return status


def _sync_dependencies(settings: t.RepositorySettings, component: str):
    """Sync the lockfile for a specific component."""
    path = settings.backend.path if component == "backend" else settings.frontend.path
    towncrier_path = path / "news"
    make = Make(settings.root_path)
    try:
        target = f"{component}-install"
        typer.echo(f" - Will update lockfile by running 'make {target}'")
        make.run(target)
    except RuntimeError as e:
        typer.echo(f" - Error running 'make {target}: {e}")
        raise typer.Exit(1) from e
    typer.echo("\n")
    typer.echo(f"Now, please, add a news entry in {towncrier_path}.")


@app.command()
def constraints(
    ctx: typer.Context,
    component: Annotated[
        str,
        typer.Argument(
            help="Which component to update constraints? "
            "Acts on the component's primary package."
        ),
    ] = "backend",
):
    """Update constraints for a specific component."""
    settings: t.RepositorySettings = ctx.obj.settings
    component = component.lower()
    if component != "backend":
        typer.echo("Component must be 'backend'.")
        raise typer.Exit(1)
    _require_base_package(settings.backend, component)
    managed_by_uv = settings.backend.managed_by_uv
    pyproject_path = utils.get_pyproject(settings)
    if managed_by_uv and pyproject_path:
        info = dependencies.check_backend_base_package(settings)
        package_name, version = info[0:2]
        dependencies.update_backend_constraints(
            settings, pyproject_path, package_name, version
        )
        typer.echo("Updated constraints in pyproject.toml.")
    else:
        typer.echo("Only available in projects managed by uv (pyproject.toml).")


@app.command()
def sync(
    ctx: typer.Context,
    component: Annotated[
        str,
        typer.Argument(
            help="Which component to sync the lockfile? backend or frontend. "
            "Acts on the component's primary package."
        ),
    ] = "both",
):
    """Sync the lockfile for a specific component."""
    settings: t.RepositorySettings = ctx.obj.settings
    component = component.lower()
    if component not in ("backend", "frontend", "both"):
        typer.echo("Component must be either 'backend' or 'frontend'.")
        raise typer.Exit(1)

    components = []
    if component == "both":
        if settings.backend.enabled:
            components.append("backend")
        if settings.frontend.enabled:
            components.append("frontend")
    else:
        # Check if component is enabled
        section = getattr(settings, component)
        if not section.enabled:
            typer.echo(
                f"Error: {component.title()} component is not enabled "
                "in repository.toml"
            )
            raise typer.Exit(1)
        components = [component]

    for component_ in components:
        _sync_dependencies(settings, component_)
        typer.echo("\n")


@app.command(name="stamp-volto-version")
def stamp_volto_version(
    ctx: typer.Context,
    package_name: Annotated[
        str,
        typer.Option(
            "--package",
            help="Frontend package to stamp. Defaults to the primary one.",
        ),
    ] = "",
):
    """Stamp the Volto core version into the frontend package.json.

    Reads the ``@plone/volto`` tag from ``mrs.developer.json`` and records it as
    the ``volto_version`` field of the frontend package. Meant to be run when
    releasing a Volto distribution (e.g. from a release-it hook), so the published
    package advertises the Volto core version it targets.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    if not settings.frontend.enabled:
        typer.echo("Error: Frontend component is not enabled in repository.toml")
        raise typer.Exit(1)
    package: t.Package = settings.frontend
    if package_name:
        packages = {p.name: p for p in settings.packages_for(t.FAMILY_NODE)}
        if package_name not in packages:
            known = ", ".join(sorted(packages)) or "none"
            typer.echo(
                f"Error: no frontend package named {package_name!r}. Known: {known}"
            )
            raise typer.Exit(1)
        package = packages[package_name]
    try:
        version = dependencies.stamp_volto_version(settings, package)
    except ValueError as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    typer.echo(f"Stamped volto_version {version} into {package.name} package.json.")


UPGRADE_FUNC: dict[str, tuple[t.VersionChecker, t.VersionUpgrader]] = {
    "backend": (dependencies.check_backend_base_package, _upgrade_backend),
    "frontend": (dependencies.check_frontend_base_package, _upgrade_frontend),
}


@app.command()
def upgrade(
    ctx: typer.Context,
    component: Annotated[
        str, typer.Argument(help="Which component to upgrade? backend or frontend?")
    ],
    version: Annotated[
        str, typer.Argument(help="New version the base package")
    ] = "latest",
):
    """Upgrade a base dependency to a newer version."""
    settings: t.RepositorySettings = ctx.obj.settings
    # Accept both lowercase and uppercase component names
    component = component.lower()
    if component not in ("backend", "frontend"):
        typer.echo("Component must be either 'backend' or 'frontend'.")
        raise typer.Exit(1)

    # Check if component is enabled
    section = getattr(settings, component)
    if not section.enabled:
        typer.echo(
            f"Error: {component.title()} component is not enabled in repository.toml"
        )
        raise typer.Exit(1)
    _require_base_package(section, component)
    _require_valid_version(component, version)

    info_func, upgrade_func = UPGRADE_FUNC[component]

    try:
        info = info_func(settings)
    except RuntimeError as e:
        typer.echo(f" - Error checking {component} base package: {e}")
        raise typer.Exit(1) from e
    package_name, current_version = info[0:2]
    if version == "latest":
        version = info[2]  # Latest version
    package_title = f"{package_name} ({component.title()})"
    if version != current_version:
        typer.echo(f"Upgrade {package_title} from {current_version} to {version}")
        try:
            upgraded = upgrade_func(settings, version)
        except ValueError as e:
            typer.echo(f"- Failed to upgrade {package_title} to version {version}: {e}")
            raise typer.Exit(1) from e
        if upgraded:
            typer.echo(f"- {package_title} at version {version}.")
            _sync_dependencies(settings, component)
        else:
            typer.echo(f"- Failed to upgrade {package_title} to version {version}.")
            raise typer.Exit(1)
    else:
        typer.echo(f"{package_title} already at version {version}.")
