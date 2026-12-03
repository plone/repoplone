"""Find which areas of a repository need a news fragment.

An *area* is a place with its own towncrier configuration: the repository
itself, through ``[repository.towncrier]``, and each package. A change to a
file belongs to the most specific area whose path holds it, so the repository
area only gets the files no package claims. An area *requires* a fragment
when one of its files changed, and *has* one when the change adds a news
fragment to its news folder.

The changes are those of the current branch since it left the base branch
(the merge base), plus uncommitted and untracked files: the same answer in
CI and while still working on a branch.
"""

from dataclasses import dataclass
from dataclasses import field
from git import GitCommandError
from git import Repo
from pathlib import Path
from repoplone import _types as t
from towncrier._builder import parse_newfragment_basename
from towncrier._settings import load_config_from_options


#: Name of the area of the repository-wide news fragments.
REPOSITORY_AREA = "repository"


@dataclass
class NewsArea:
    """A place with its own news fragments."""

    name: str
    #: Directory whose changes the area owns.
    path: Path
    #: The towncrier configuration file.
    config: Path
    #: Folder holding the area's news fragments.
    news_folder: Path
    #: Fragment types the configuration accepts.
    fragment_types: list[str]
    #: Changed files the area owns, relative to the repository root.
    changes: list[str] = field(default_factory=list)
    #: News fragments the change adds, relative to the repository root.
    fragments: list[str] = field(default_factory=list)

    @property
    def requires(self) -> bool:
        """Whether a file of the area changed."""
        return bool(self.changes)

    @property
    def has(self) -> bool:
        """Whether the change adds a news fragment to the area."""
        return bool(self.fragments)

    @property
    def missing(self) -> bool:
        """Whether the area requires a fragment and has none."""
        return self.requires and not self.has


@dataclass
class NewsReport:
    """Which areas of a repository need a news fragment."""

    base: str
    areas: list[NewsArea]
    #: Changed files no area owns, relative to the repository root.
    unmatched: list[str] = field(default_factory=list)

    @property
    def missing(self) -> list[NewsArea]:
        """The areas that require a fragment and have none."""
        return [area for area in self.areas if area.missing]


class NewsCheckError(Exception):
    """The changes of the branch could not be listed."""


def _news_folder(config: Path) -> tuple[Path, list[str]]:
    """Return where a towncrier configuration keeps its fragments.

    :param config: The towncrier configuration file.
    :returns: The news folder and the fragment types it accepts.
    """
    base_directory, towncrier_config = load_config_from_options(
        str(config.parent), str(config)
    )
    base = Path(base_directory)
    if towncrier_config.directory:
        folder = base / towncrier_config.directory
    else:
        # towncrier's default: a newsfragments folder inside the package.
        folder = (
            base
            / towncrier_config.package_dir
            / towncrier_config.package
            / "newsfragments"
        )
    return folder.resolve(), list(towncrier_config.types)


def _area(name: str, path: Path, config: Path) -> NewsArea:
    news_folder, fragment_types = _news_folder(config)
    return NewsArea(
        name=name,
        path=path.resolve(),
        config=config.resolve(),
        news_folder=news_folder,
        fragment_types=fragment_types,
    )


def news_areas(settings: t.RepositorySettings) -> list[NewsArea]:
    """Return the areas of a repository, packages first, in document order.

    :param settings: Repository settings.
    :returns: One area per enabled package, then the repository area when
        ``[repository.towncrier]`` is configured.
    """
    areas = [
        _area(package.name, package.path, package.towncrier)
        for package in settings.packages
        if package.enabled and package.towncrier
    ]
    repository = settings.towncrier.get("repository")
    if repository is not None:
        areas.append(_area(REPOSITORY_AREA, settings.root_path, repository.path))
    return areas


def _split(output: str) -> list[str]:
    return [path for path in output.split("\0") if path]


def changed_files(root_path: Path, base: str) -> list[Path]:
    """Return the files the current branch changed since it left ``base``.

    Committed changes since the merge base, uncommitted ones and untracked
    files all count. A renamed file counts at both its old and new path, as
    it leaves one area and joins another.

    :param root_path: A path inside the git repository.
    :param base: The branch to compare with, such as ``origin/main``.
    :returns: Absolute paths, without duplicates, in git's order.
    :raises NewsCheckError: If ``base`` is not known to git.
    """
    repo = Repo(root_path, search_parent_directories=True)
    toplevel = Path(repo.working_tree_dir or root_path)
    try:
        merge_base = repo.git.merge_base(base, "HEAD")
    except GitCommandError as exc:
        raise NewsCheckError(
            f"Cannot compare with {base!r}: git does not know it, or it shares "
            "no history with the current branch. In CI, fetch it first, for "
            "example with 'git fetch origin main'."
        ) from exc
    # -z keeps paths unquoted: git C-quotes non-ASCII names otherwise.
    diffed = repo.git.diff("--name-only", "--no-renames", "-z", merge_base)
    untracked = repo.git.ls_files("--others", "--exclude-standard", "-z")
    files: list[Path] = []
    for relative in [*_split(diffed), *_split(untracked)]:
        path = toplevel / relative
        if path not in files:
            files.append(path)
    return files


def _owner(areas: list[NewsArea], path: Path) -> NewsArea | None:
    """Return the most specific area holding a path.

    :param areas: The areas, in document order; the first one wins a tie.
    :param path: Absolute path of a changed file.
    :returns: The area, or ``None`` when no area holds the path.
    """
    owner = None
    for area in areas:
        if not path.is_relative_to(area.path):
            continue
        if owner is None or len(area.path.parts) > len(owner.path.parts):
            owner = area
    return owner


def _is_fragment(area: NewsArea, path: Path) -> bool:
    """Return whether a changed file is a news fragment the area adds.

    It must sit in the area's news folder, still exist (a deleted fragment is
    not an added one), and be named the way towncrier reads fragments.

    :param area: The area.
    :param path: Absolute path of a changed file.
    :returns: Whether it is a fragment of the area.
    """
    if not path.is_relative_to(area.news_folder) or not path.is_file():
        return False
    _, fragment_type, _ = parse_newfragment_basename(path.name, area.fragment_types)
    return fragment_type is not None


def check(
    settings: t.RepositorySettings, base: str, files: list[Path] | None = None
) -> NewsReport:
    """Report which areas of a repository need a news fragment.

    :param settings: Repository settings.
    :param base: The branch to compare with, such as ``origin/main``.
    :param files: The changed files; listed with git when unset.
    :returns: The report.
    :raises NewsCheckError: If the changes cannot be listed.
    """
    root_path = settings.root_path.resolve()
    if files is None:
        files = changed_files(root_path, base)
    areas = news_areas(settings)
    news_folders = [area.news_folder for area in areas]
    unmatched: list[str] = []
    for path in files:
        path = path.resolve()
        if not path.is_relative_to(root_path):
            continue
        relative = path.relative_to(root_path).as_posix()
        if any(path.is_relative_to(folder) for folder in news_folders):
            # A file in a news folder is news, not a change needing news.
            for area in areas:
                if _is_fragment(area, path) and relative not in area.fragments:
                    area.fragments.append(relative)
            continue
        owner = _owner(areas, path)
        if owner is None:
            unmatched.append(relative)
        else:
            owner.changes.append(relative)
    return NewsReport(base=base, areas=areas, unmatched=unmatched)


def _relative(root_path: Path, path: Path) -> str:
    try:
        return path.relative_to(root_path.resolve()).as_posix() or "."
    except ValueError:
        return path.as_posix()


def report_to_dict(settings: t.RepositorySettings, report: NewsReport) -> dict:
    """Return a report as plain data, with paths relative to the root.

    :param settings: Repository settings.
    :param report: The report.
    :returns: The ``base``, the ``areas``, the names of the ``missing`` ones
        and the ``unmatched`` files.
    """
    root_path = settings.root_path
    return {
        "base": report.base,
        "areas": [
            {
                "name": area.name,
                "path": _relative(root_path, area.path),
                "news_folder": _relative(root_path, area.news_folder),
                "requires": area.requires,
                "has": area.has,
                "missing": area.missing,
                "changes": list(area.changes),
                "fragments": list(area.fragments),
            }
            for area in report.areas
        ],
        "missing": [area.name for area in report.missing],
        "unmatched": list(report.unmatched),
    }
