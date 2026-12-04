from pathlib import Path
from repoplone import _types as t
from repoplone import logger
from repoplone.app import RepoPlone
from repoplone.integrations.make import Make
from repoplone.utils import dependencies
from repoplone.utils import display as dutils
from repoplone.utils import versions as v_utils
from repoplone.utils.versions import semver as semver_utils
from typing import Annotated

import typer


app = RepoPlone()


def _require_base_package(package: t.Package | t.Component, component: str) -> None:
    """Fail cleanly when a component has no base package to track.

    A generic ``python`` or ``node`` component builds on no ecosystem, so
    there is no upstream version for these commands to report or upgrade.

    :param package: The component, or the family's primary package.
    :param component: Component name, as the user typed it.
    :raises typer.Exit: If the component declares no base package.
    """
    if not package.base_package:
        kind = "component" if isinstance(package, t.Component) else "package"
        typer.echo(
            f"The {component} {kind} {package.name} declares no base_package, "
            "so there is no Plone or Volto version to track."
        )
        raise typer.Exit(1)


def _require_valid_version(component: t.Component, version: str) -> None:
    """Fail cleanly when a node version is not a semantic version.

    npm packages use semantic versioning, so a PyPI-style version such as
    ``2.0.0b3`` cannot be written to ``package.json`` or ``mrs.developer.json``.
    When the value is a valid PyPI version, suggest its semver spelling.

    :param component: The component being upgraded.
    :param version: Version the user asked for.
    :raises typer.Exit: If a node version is not a semantic version.
    """
    if component.family != t.FAMILY_NODE or version == "latest":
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


def _known_components(settings: t.RepositorySettings) -> str:
    return ", ".join(repr(c.name) for c in settings.components) or "none"


def _get_component(settings: t.RepositorySettings, name: str) -> t.Component:
    """Return a component by name, failing cleanly when there is none.

    :param settings: Repository settings.
    :param name: Component name, as the user typed it.
    :returns: The component.
    :raises typer.Exit: If no component has that name.
    """
    component = settings.component(name)
    if component is not None:
        return component
    if not settings.explicit_components and name.lower() in ("backend", "frontend"):
        typer.echo(f"Error: {name.title()} component is not enabled in repository.toml")
    else:
        typer.echo(
            f"Error: no component named {name!r}. "
            f"Components: {_known_components(settings)}."
        )
    raise typer.Exit(1)


def _title(component: t.Component) -> str:
    return component.name.title()


#: Latest-version cell for a python component that uv does not manage: its
#: base package is not looked up on the registry.
NOT_MANAGED_BY_UV = "not managed by uv"


@app.command()
def info(ctx: typer.Context):
    """Report the base packages in use."""
    settings: t.RepositorySettings = ctx.obj.settings
    title = "Base packages"
    cols = [
        {"header": "Component"},
        {"header": "Package Name"},
    ]
    rows = [
        [_title(component), component.base_package]
        for component in settings.components
        if component.base_package
    ]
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
    for component in settings.components:
        if not component.base_package:
            continue
        check_func, _ = UPGRADE_FUNC[component.family]
        try:
            versions = check_func(settings, component)
        except RuntimeError:
            # Not managed by uv: report the version in use and keep going.
            rows.append([
                _title(component),
                component.base_package,
                component.base_package_version or "-",
                NOT_MANAGED_BY_UV,
            ])
            continue
        rows.append([_title(component), *versions])
    table = dutils.table(title, cols, rows)
    dutils.print(table)


def _upgrade_backend(
    settings: t.RepositorySettings, component: t.Component, version: str
) -> bool:
    """Upgrade a python component's base package to a newer version."""
    package_name: str = component.base_package
    install_type = "branch" if version.startswith("@") else "version"
    logger.info(f"Getting {package_name} constraints for {install_type} {version}")
    if pyproject_path := component.pyproject:
        status = dependencies.update_backend_constraints(
            settings, pyproject_path, package_name, version
        )
        # Update the file holding the base package version, if it exists
        version_file = component.base_package_version_file
        if status and version_file and version_file.exists():
            version_file.write_text(f"{version}\n")
        return status
    else:
        return False


def _upgrade_frontend(
    settings: t.RepositorySettings, component: t.Component, version: str
) -> bool:
    """Upgrade a node component's base package to a newer version."""
    package_name: str = component.base_package
    status = dependencies.update_frontend_base_package(
        settings, package_name, version, component=component
    )
    if status and dependencies.sync_distribution(
        settings, version, component=component
    ):
        # The base package is a Volto distribution: distribution.json and the
        # Volto core tag were refreshed before 'make <component>-install' syncs
        # the lockfile.
        logger.info(f"Refreshed distribution enforcement for {package_name}@{version}")
    return status


def _news_path(settings: t.RepositorySettings, component: t.Component) -> Path:
    """Return where a news entry about a component upgrade belongs.

    That is the ``news`` folder of the component's first package, which for an
    implicit component is its primary package, as it always was.

    :param settings: Repository settings.
    :param component: The component.
    :returns: The folder.
    """
    for name in component.packages:
        package = settings.package(name)
        if package is not None:
            return package.path / "news"
    return component.path / "news"


def _sync_dependencies(settings: t.RepositorySettings, component: t.Component):
    """Sync the lockfile of a component."""
    towncrier_path = _news_path(settings, component)
    make = Make(settings.root_path)
    try:
        target = f"{component.name}-install"
        typer.echo(f" - Will update lockfile by running 'make {target}'")
        make.run(target)
    except RuntimeError as e:
        typer.echo(f" - Error running 'make {target}': {e}")
        raise typer.Exit(1) from e
    typer.echo("\n")
    typer.echo(f"Now, please, add a news entry in {towncrier_path}.")


@app.command()
def constraints(
    ctx: typer.Context,
    component: Annotated[
        str,
        typer.Argument(help="The Python component whose constraints to update."),
    ] = "backend",
):
    """Update constraints for a python component."""
    settings: t.RepositorySettings = ctx.obj.settings
    if not settings.explicit_components and component.lower() != "backend":
        typer.echo("Component must be 'backend'.")
        raise typer.Exit(1)
    selected = settings.component(component)
    if selected is None and not settings.explicit_components:
        # A frontend-only repository: nothing to constrain.
        typer.echo("Only available in projects managed by uv (pyproject.toml).")
        return
    if selected is None or selected.family != t.FAMILY_PYTHON:
        python = [c.name for c in settings.components_for(t.FAMILY_PYTHON)]
        known = ", ".join(repr(name) for name in python) or "none"
        typer.echo(f"Component must be a python component: {known}.")
        raise typer.Exit(1)
    _require_base_package(selected, selected.name)
    pyproject_path = selected.pyproject
    if selected.managed_by_uv and pyproject_path:
        info = dependencies.check_backend_base_package(settings, selected)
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
            help="The component whose lockfile to sync: a component name, "
            "or 'all' for every component."
        ),
    ] = "all",
):
    """Sync the lockfile of a component, with `make <component>-install`."""
    settings: t.RepositorySettings = ctx.obj.settings
    if component.lower() in ("all", "both"):
        selected = list(settings.components)
    else:
        selected = [_get_component(settings, component)]
    for component_ in selected:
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


#: Base package checker and upgrader, by component family.
UPGRADE_FUNC: dict[str, tuple[t.VersionChecker, t.VersionUpgrader]] = {
    t.FAMILY_PYTHON: (dependencies.check_backend_base_package, _upgrade_backend),
    t.FAMILY_NODE: (dependencies.check_frontend_base_package, _upgrade_frontend),
}


@app.command()
def upgrade(
    ctx: typer.Context,
    component: Annotated[
        str,
        typer.Argument(
            help="The component to upgrade: backend, frontend, or the name "
            "of a \\[\\[component]]."
        ),
    ],
    version: Annotated[
        str, typer.Argument(help="The new version of the base package, or 'latest'.")
    ] = "latest",
):
    """Upgrade a component's base package to a newer version."""
    settings: t.RepositorySettings = ctx.obj.settings
    selected = _get_component(settings, component)
    title = _title(selected)
    _require_base_package(selected, selected.name)
    _require_valid_version(selected, version)

    info_func, upgrade_func = UPGRADE_FUNC[selected.family]

    try:
        info = info_func(settings, selected)
    except RuntimeError as e:
        typer.echo(f" - Error checking {selected.name} base package: {e}")
        raise typer.Exit(1) from e
    package_name, current_version = info[0:2]
    if version == "latest":
        version = info[2]  # Latest version
    package_title = f"{package_name} ({title})"
    if version != current_version:
        typer.echo(f"Upgrade {package_title} from {current_version} to {version}")
        try:
            upgraded = upgrade_func(settings, selected, version)
        except ValueError as e:
            typer.echo(f"- Failed to upgrade {package_title} to version {version}: {e}")
            raise typer.Exit(1) from e
        if upgraded:
            typer.echo(f"- {package_title} at version {version}.")
            _sync_dependencies(settings, selected)
        else:
            typer.echo(f"- Failed to upgrade {package_title} to version {version}.")
            raise typer.Exit(1)
    else:
        typer.echo(f"{package_title} already at version {version}.")
