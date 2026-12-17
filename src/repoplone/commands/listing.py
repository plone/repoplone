"""List the packages and apps of a repository, filtered, for people and CI."""

from repoplone import _types as t
from repoplone.utils import _listing as listing_utils
from repoplone.utils import _order as order_utils
from repoplone.utils import display as dutils
from repoplone.utils import settings as utils
from typing import Annotated

import json
import typer


FAMILIES = (t.FAMILY_PYTHON, t.FAMILY_NODE)


def _checked(values: list[str] | None, allowed: tuple[str, ...], option: str) -> list:
    """Return the filter values, or exit when one is not an allowed value.

    :param values: Values given on the command line.
    :param allowed: The values the option accepts.
    :param option: Option name, for the message.
    :returns: The values, in the order given.
    :raises typer.Exit: If a value is not allowed.
    """
    for value in values or []:
        if value not in allowed:
            # Raw echo: rich would read the brackets of the choices as markup.
            typer.echo(
                f"Error: {option} {value!r} is not one of: {', '.join(allowed)}."
            )
            raise typer.Exit(code=1)
    return list(values or [])


def _print_json(rows: list) -> None:
    """Print the rows as compact JSON, for ``fromJSON()`` in a workflow.

    :param rows: The rows to print.
    """
    # Raw echo: rich would wrap the line and read the brackets as markup.
    typer.echo(json.dumps(rows, separators=(",", ":")))


def _canonical_types(values: list[str]) -> list[str]:
    """Map deprecated type aliases, such as ``backend``, to canonical types.

    :param values: Types given on the command line.
    :returns: The canonical type names.
    """
    return [t.PACKAGE_TYPE_ALIASES.get(value, value) for value in values]


def _workspace_cell(row: dict) -> str:
    """Return the workspace of a package as text for the table.

    :param row: A package entry.
    :returns: The workspace name, or a dash when there is none.
    """
    workspace = row["workspace"]
    return workspace["name"] if workspace else "-"


def packages(
    ctx: typer.Context,
    package_type: Annotated[
        list[str] | None,
        typer.Option(
            "--type",
            help=(
                "Keep packages of this type, such as python-plone or node-volto. "
                "Repeat the option to keep several types."
            ),
        ),
    ] = None,
    family: Annotated[
        list[str] | None,
        typer.Option(
            "--family",
            help=(
                "Keep packages of this family: python or node. Repeat to keep several."
            ),
        ),
    ] = None,
    app: Annotated[
        list[str] | None,
        typer.Option(
            "--app",
            "--component",
            help=(
                "Keep packages installed in this app. Repeat to keep several. "
                "--component is a deprecated alias."
            ),
        ),
    ] = None,
    publishing: Annotated[
        list[str] | None,
        typer.Option(
            "--publishing",
            help=(
                "Keep packages with this publishing mode: local, trusted or none. "
                "Repeat to keep several."
            ),
        ),
    ] = None,
    order: Annotated[
        str,
        typer.Option(
            "--order",
            help=(
                "document keeps the order of repository.toml; dependencies puts "
                "each package after the repository packages it depends on, "
                "the order to publish them in."
            ),
        ),
    ] = order_utils.ORDER_DOCUMENT,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Print a compact JSON list, for a workflow, instead of a table.",
        ),
    ] = False,
) -> None:
    """List the packages of the repository, in document or dependency order.

    A package must match every filter given. Repeating a filter keeps any of
    its values. Each entry carries the publishing mode and index, the workspace
    app (name, path and type, or null) and a slug usable as an artifact
    name.

    With --order dependencies, each package comes after the packages of the
    repository it depends on (Python dependencies; Node dependencies and
    peerDependencies), and packages with no dependency between them keep their
    document order. A cycle is an error.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    _checked([order], order_utils.ORDERS, "--order")
    try:
        rows = utils.package_listing(
            settings,
            types=_canonical_types(
                _checked(
                    package_type,
                    tuple(t.PACKAGE_FAMILIES) + tuple(t.PACKAGE_TYPE_ALIASES),
                    "--type",
                )
            ),
            families=_checked(family, FAMILIES, "--family"),
            apps=list(app or []),
            publishing=_checked(publishing, t.PUBLISH_MODES, "--publishing"),
            order=order,
        )
    except order_utils.DependencyCycleError as exc:
        typer.echo(f"Error: {exc.message}")
        raise typer.Exit(code=1) from exc
    if as_json:
        _print_json(rows)
        return
    table = dutils.table(
        "Packages",
        [
            {"header": "Name"},
            {"header": "Type"},
            {"header": "Publishing"},
            {"header": "Workspace"},
            {"header": "Slug"},
        ],
        [
            [
                row["name"],
                row["type"],
                row["mode"],
                _workspace_cell(row),
                row["slug"],
            ]
            for row in rows
        ],
    )
    dutils.print(table)


def apps(
    ctx: typer.Context,
    app_type: Annotated[
        list[str] | None,
        typer.Option(
            "--type",
            help=(
                "Keep apps of this type, such as python-plone or node-volto. "
                "Repeat the option to keep several types."
            ),
        ),
    ] = None,
    family: Annotated[
        list[str] | None,
        typer.Option(
            "--family",
            help=("Keep apps of this family: python or node. Repeat to keep several."),
        ),
    ] = None,
    name: Annotated[
        list[str] | None,
        typer.Option(
            "--app",
            "--component",
            help=(
                "Keep the app with this name. Repeat to keep several. "
                "--component is a deprecated alias."
            ),
        ),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Print a compact JSON list, for a workflow, instead of a table.",
        ),
    ] = False,
) -> None:
    """List the apps of the repository, in document order.

    An app must match every filter given. Repeating a filter keeps any of
    its values.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    rows = utils.app_listing(
        settings,
        types=_canonical_types(
            _checked(
                app_type,
                tuple(t.PACKAGE_FAMILIES) + tuple(t.PACKAGE_TYPE_ALIASES),
                "--type",
            )
        ),
        families=_checked(family, FAMILIES, "--family"),
        apps=list(name or []),
    )
    if as_json:
        _print_json(rows)
        return
    table = dutils.table(
        "Apps",
        [
            {"header": "Name"},
            {"header": "Type"},
            {"header": "Path"},
            {"header": "Packages"},
        ],
        [
            [row["name"], row["type"], row["path"], ", ".join(row["packages"])]
            for row in rows
        ],
    )
    dutils.print(table)


def metadata(
    ctx: typer.Context,
    package: Annotated[
        list[str] | None,
        typer.Option(
            "--package",
            help="Keep the package with this name. Repeat to keep several.",
        ),
    ] = None,
    compact: Annotated[
        bool,
        typer.Option(
            "--compact",
            help="Print the JSON on one line, for a workflow.",
        ),
    ] = False,
) -> None:
    """Print the listing metadata of the repository and its packages as JSON.

    Each package gets its description, documentation URL, issue tracker URL,
    keywords and media, for a service that builds add-on listings. A value
    missing from its `\\[\\[package]]` table comes from the package's
    `pyproject.toml` or `package.json`, then from `\\[repository]`.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    names = list(package or [])
    known = [item.name for item in settings.packages if item.enabled]
    for name in names:
        if name not in known:
            # Raw echo: rich would read the brackets of the list as markup.
            typer.echo(f"Error: no package named {name!r}. Packages: {known}.")
            raise typer.Exit(code=1)
    data = listing_utils.listing(settings, names)
    indent = None if compact else 2
    separators = (",", ":") if compact else None
    # Raw echo: rich would wrap the lines and read the brackets as markup.
    typer.echo(json.dumps(data, indent=indent, separators=separators))
