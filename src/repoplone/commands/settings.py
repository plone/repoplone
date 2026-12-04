from pathlib import Path
from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.release.steps import BUILTIN_STEPS
from repoplone.release.steps.local_step import _resolve_entrypoint
from repoplone.settings import migrate as migrate_utils
from repoplone.settings import scaffold as scaffold_utils
from repoplone.settings import schema_check
from repoplone.settings.parser import SETTINGS_FILE
from repoplone.utils import display as dutils
from repoplone.utils import settings as utils
from rich.markup import escape
from typing import Annotated

import json
import typer


app = RepoPlone()


def _function_id_for(step: t.PipelineReleaseStep) -> str:
    for func_id, builtin in BUILTIN_STEPS.items():
        if builtin.func is step.func:
            return func_id
    return "unknown"


def _source_label(step: t.PipelineReleaseStep, function_id: str) -> str:
    return "built-in" if step.id == function_id else "registered"


@app.command()
def dump(ctx: typer.Context):
    """Dumps the current repository settings as JSON."""
    settings: t.RepositorySettings = ctx.obj.settings
    data = utils.settings_to_dict(settings)
    result = json.dumps(data, indent=2)
    dutils.print_json(result)


@app.command(name="github-outputs")
def github_outputs(ctx: typer.Context):
    """Print the repository settings as GitHub Actions step outputs.

    Append the result to `$GITHUB_OUTPUT`:

        uvx repoplone settings github-outputs >> "$GITHUB_OUTPUT"

    Outputs: `components` and `packages` as compact JSON (for `fromJSON()`
    matrices), `image-name-prefix`, one `<component>-version` per component,
    `<component>-volto-version` for Volto components, and `paths-filter`, a
    filter `dorny/paths-filter` accepts, with one entry per component.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    # Raw echo, not the rich console: it would wrap long lines and read the
    # JSON brackets as markup.
    typer.echo("\n".join(utils.github_outputs(settings)))


@app.command(name="sanity-check")
def sanity_check(ctx: typer.Context):
    """Validate `repository.toml` and resolve every release step.

    Loading the settings already validates `[repository.release]`. This command
    additionally resolves every `local_step` registered alias against the
    project root, so import errors surface here rather than mid-release.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    failures: list[str] = []
    warnings: list[str] = []
    if settings.spec_version == 2:
        failures.extend(schema_check.problems(settings.root_path / SETTINGS_FILE))
        warnings.extend(schema_check.deprecations(settings.root_path / SETTINGS_FILE))
    # This command reports these itself: the box after it would repeat them.
    dutils.mark_reported(ctx, failures + warnings)
    for warning in warnings:
        # Deprecations do not fail the check: the key keeps working.
        dutils.print(f"[bold yellow]Warning:[/bold yellow] {escape(warning)}")
    for step in settings.release_steps:
        function_id = _function_id_for(step)
        if function_id != "local_step":
            continue
        entrypoint = step.kwargs.get("entrypoint", "")
        try:
            _resolve_entrypoint(entrypoint, settings.root_path)
        except (
            ValueError,
            ImportError,
            AttributeError,
            TypeError,
        ) as exc:
            failures.append(f"step {step.id!r}: {type(exc).__name__}: {exc}")
    if failures:
        dutils.print("[bold red]Settings sanity check failed:[/bold red]")
        for failure in failures:
            # Escaped: rich would read [[package]] in a message as markup.
            dutils.print(f"  - {escape(failure)}")
        raise typer.Exit(code=1)
    dutils.print(
        f"[bold green]Settings OK[/bold green] — {len(settings.release_steps)} "
        "release steps resolved."
    )


@app.command(name="release-steps")
def release_steps(
    ctx: typer.Context,
    output_json: bool = typer.Option(
        False, "--json", help="Emit the pipeline as JSON instead of a table."
    ),
):
    """Show the ordered list of release pipeline steps."""
    settings: t.RepositorySettings = ctx.obj.settings
    rows = []
    for step in settings.release_steps:
        function_id = _function_id_for(step)
        rows.append({
            "id": step.id,
            "title": step.title,
            "function": function_id,
            "source": _source_label(step, function_id),
        })
    if output_json:
        dutils.print_json(json.dumps(rows, indent=2))
        return
    cols = [
        {"header": "Id"},
        {"header": "Title"},
        {"header": "Function"},
        {"header": "Source"},
    ]
    table = dutils.table(
        "Release pipeline steps",
        cols,
        [(r["id"], r["title"], r["function"], r["source"]) for r in rows],
    )
    dutils.print(table)


@app.command()
def migrate(
    ctx: typer.Context,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Print the migrated file instead of writing it.",
        ),
    ] = False,
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="repository.toml to migrate. Defaults to the detected one.",
        ),
    ] = None,
    components: Annotated[
        bool,
        typer.Option(
            "--components",
            help=(
                "Also write the implicit backend and frontend components out "
                "as \\[\\[component]] tables. Works on a specification 2 file too."
            ),
        ),
    ] = False,
) -> None:
    """Rewrite `repository.toml` from specification 1 to specification 2.

    Comments and formatting are preserved. The result is validated against the
    specification 2 JSON Schema before anything is written.

    With `--components`, the components repoplone derives for the file are
    written out as `\\[\\[component]]` tables, and each package lists the
    components it belongs to.
    """
    settings: t.RepositorySettings = ctx.obj.settings
    default_target = settings.root_path / migrate_utils.SETTINGS_FILE
    target = path or default_target
    specs = None
    if components:
        if target.resolve() != default_target.resolve():
            dutils.print(
                "[bold red]--components only works on the detected "
                "repository.toml[/bold red]: it writes out the components "
                "repoplone derives for that file."
            )
            raise typer.Exit(code=1)
        if settings.explicit_components:
            # Raw echo: rich would read [[component]] as markup.
            typer.echo("repository.toml already declares [[component]] tables.")
            raise typer.Exit(code=1)
        specs = migrate_utils.component_specs(settings.components, settings.root_path)
    try:
        text, notes = migrate_utils.migrate_file(target, specs)
    except migrate_utils.MigrationError as exc:
        typer.echo(f"Error: {exc}")
        raise typer.Exit(code=1) from exc
    migrate_utils.validate_migrated(text)
    for note in notes:
        dutils.indented_print(f"- {note}")
    if dry_run:
        # Raw echo, not the rich console: it would read [repository] and
        # [[package]] as markup tags and print the file without its headers.
        typer.echo(text)
        typer.echo(f"\nDry run: {target} was not modified.")
        return
    target.write_text(text)
    if components:
        typer.echo(f"\nDeclared the components of {target}.")
    else:
        typer.echo(f"\nMigrated {target} to specification 2.")


@app.command()
def init(
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Print the file instead of writing it.",
        ),
    ] = False,
) -> None:
    """Write a first specification 2 `repository.toml` for this repository.

    The command looks for a `pyproject.toml` and a `package.json` in the folders
    of the repository. It writes a `\\[\\[package]]` table for each Python package
    and each Node package it finds, and a `\\[repository.towncrier]` table when a
    `towncrier.toml` sits at the root. It writes no other file, and it never
    overwrites an existing `repository.toml`.
    """
    root = Path.cwd().resolve()
    target = root / SETTINGS_FILE
    if target.exists():
        # Raw echo: the message has no markup, and the paths read as text.
        typer.echo(
            f"Error: {target} already exists. Edit it, or remove it to write a "
            "new one.",
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        scaffold = scaffold_utils.build(root)
    except scaffold_utils.ScaffoldError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if dry_run:
        typer.echo(scaffold.text, nl=False)
        typer.echo(f"\nDry run: {target} was not written.")
    else:
        target.write_text(scaffold.text)
        typer.echo(f"Wrote {target}.")
    for note in scaffold.notes:
        typer.echo(f"Note: {note}")
