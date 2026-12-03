from repoplone import _types as t
from repoplone.app import RepoPlone
from repoplone.utils import changelog as chgutils
from repoplone.utils import display as dutils
from repoplone.utils import news as news_utils
from typing import Annotated

import json
import typer


app = RepoPlone()

#: Delimiter of the multi-line ``summary`` output, in GitHub's
#: ``name<<DELIMITER`` syntax for ``$GITHUB_OUTPUT``.
GITHUB_SUMMARY_DELIMITER = "REPOPLONE_NEWS_SUMMARY"


@app.command()
def preview(ctx: typer.Context):
    """Generate a draft of the final changelog."""
    settings: t.RepositorySettings = ctx.obj.settings
    original_version = settings.version
    # Changelog
    new_entries, _ = chgutils.update_changelog(
        settings, draft=True, version=original_version
    )
    dutils.print(f"{'=' * 50}\n{new_entries}\n{'=' * 50}")
    # A release would skip these copies: say so now.
    chgutils.warn_missing_component_changelogs(settings)


#: How the tables show an area: a fragment is required or added (yes), not
#: required or not added (no), or required and missing.
YES = "✅"
NO = "➖"  # noqa: RUF001 - the emoji, on purpose
MISSING = "❌"


def _requires(area: dict) -> str:
    return YES if area["requires"] else NO


def _has(area: dict) -> str:
    if area["missing"]:
        return MISSING
    return YES if area["has"] else NO


def _summary(report: news_utils.NewsReport, data: dict) -> list[str]:
    """Return the report as a Markdown table, for a GitHub step summary."""
    lines = [
        "# Change log entries",
        "",
        f"Compared with `{report.base}`.",
        "",
        "| Area | Path | Requires a fragment | Has a fragment |",
        "| --- | --- | :---: | :---: |",
    ]
    for area in data["areas"]:
        lines.append(
            f"| {area['name']} | `{area['path']}` | {_requires(area)} | {_has(area)} |"
        )
    return lines


#: Keys of an area that list files: left out of the GitHub outputs, which
#: have size limits, and kept in --json.
FILE_LISTS = ("changes", "fragments")


def _github_outputs(report: news_utils.NewsReport, data: dict) -> list[str]:
    compact = (",", ":")
    areas = [
        {key: value for key, value in area.items() if key not in FILE_LISTS}
        for area in data["areas"]
    ]
    return [
        f"missing={json.dumps(data['missing'], separators=compact)}",
        f"areas={json.dumps(areas, separators=compact)}",
        f"summary<<{GITHUB_SUMMARY_DELIMITER}",
        *_summary(report, data),
        GITHUB_SUMMARY_DELIMITER,
    ]


def _print_table(report: news_utils.NewsReport, data: dict) -> None:
    rows = [
        [area["name"], area["path"], _requires(area), _has(area)]
        for area in data["areas"]
    ]
    cols: list[dict] = [
        # Fold long names, such as scoped npm packages, instead of cutting
        # them; paths keep their width, as a path broken mid-word misleads.
        {"header": "Area", "overflow": "fold"},
        {"header": "Path", "no_wrap": True},
        {"header": "Requires a fragment", "justify": "center"},
        {"header": "Has a fragment", "justify": "center"},
    ]
    dutils.print(
        dutils.table(f"News fragments (compared with {report.base})", cols, rows)
    )
    if report.missing:
        dutils.print("[bold red]Missing a news fragment:[/bold red]")
        for area in data["areas"]:
            if area["missing"]:
                dutils.print(f"- {area['name']}: add one to {area['news_folder']}/")
    else:
        dutils.print("Every area that changed has a news fragment.")


@app.command()
def check(
    ctx: typer.Context,
    compare_with: Annotated[
        str,
        typer.Option(
            "--compare-with",
            help="Branch to compare with. Changes since the current branch left it "
            "count, as do uncommitted and untracked files.",
        ),
    ] = "origin/main",
    as_json: Annotated[
        bool, typer.Option("--json", help="Print the report as JSON.")
    ] = False,
    github: Annotated[
        bool,
        typer.Option(
            "--github",
            help="Print GitHub Actions step outputs: missing, areas and summary.",
        ),
    ] = False,
):
    """Report which areas of the repository need a news fragment.

    An area is the repository itself, through [repository.towncrier], or a
    package. Each changed file belongs to the most specific area holding it.
    Exits with 1 when an area that changed has no news fragment.

    In a GitHub workflow:

        uvx repoplone changelog check --github >> "$GITHUB_OUTPUT"
    """
    if as_json and github:
        typer.echo("Error: use either --json or --github.")
        raise typer.Exit(1)
    settings: t.RepositorySettings = ctx.obj.settings
    try:
        report = news_utils.check(settings, compare_with)
    except news_utils.NewsCheckError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc
    data = news_utils.report_to_dict(settings, report)
    # Raw echo for machine output: rich would wrap lines and read brackets
    # as markup.
    if as_json:
        typer.echo(json.dumps(data, indent=2))
    elif github:
        typer.echo("\n".join(_github_outputs(report, data)))
    else:
        _print_table(report, data)
    if report.missing:
        raise typer.Exit(1)
