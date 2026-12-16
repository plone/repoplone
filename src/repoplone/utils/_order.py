"""Order a repository's packages so that each comes after those it uses.

A release publishes a repository's packages one by one. A package that
depends on another package of the same repository must reach its registry
after that package, or its installation fails until the other one appears.
Document order cannot carry that constraint: it also picks each family's
primary package.
"""

from packaging.requirements import InvalidRequirement
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException

import heapq
import json
import tomllib


#: Keep the packages in the order ``repository.toml`` lists them.
ORDER_DOCUMENT: str = "document"
#: Put each package after the repository packages it depends on.
ORDER_DEPENDENCIES: str = "dependencies"
ORDERS: tuple[str, ...] = (ORDER_DOCUMENT, ORDER_DEPENDENCIES)

#: ``package.json`` keys whose packages must be published first.
NODE_DEPENDENCY_KEYS: tuple[str, ...] = ("dependencies", "peerDependencies")


class DependencyCycleError(RepoPloneException):
    """Packages of the repository depend on each other in a cycle."""

    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(
            f"These packages depend on each other in a cycle: {' -> '.join(names)}."
        )


def _python_dependencies(package: t.Package) -> set[str]:
    """Return the names a Python package requires, normalized.

    :param package: A Python package.
    :returns: The ``project.dependencies`` names; empty without a
        ``pyproject.toml``.
    """
    path = package.path / "pyproject.toml"
    if not path.is_file():
        return set()
    project = tomllib.loads(path.read_text()).get("project", {}) or {}
    names: set[str] = set()
    for spec in project.get("dependencies", []) or []:
        try:
            names.add(canonicalize_name(Requirement(spec).name))
        except InvalidRequirement:
            continue
    return names


def _node_dependencies(package: t.Package) -> set[str]:
    """Return the names a Node package depends on.

    :param package: A Node package.
    :returns: The ``dependencies`` and ``peerDependencies`` names; empty
        without a ``package.json``.
    """
    path = package.path / "package.json"
    if not path.is_file():
        return set()
    data = json.loads(path.read_text())
    names: set[str] = set()
    for key in NODE_DEPENDENCY_KEYS:
        names.update(data.get(key) or {})
    return names


def _key(package: t.Package) -> tuple[str, str]:
    """Return the name a package is required by, within its family.

    :param package: A package.
    :returns: The family and the name as other manifests spell it.
    """
    if package.family == t.FAMILY_PYTHON:
        return package.family, canonicalize_name(package.name)
    return package.family, package.name


def _dependencies(package: t.Package) -> set[tuple[str, str]]:
    """Return what a package depends on, as keys within its family.

    :param package: A package.
    :returns: The ``_key`` of every name its manifest requires.
    """
    if package.family == t.FAMILY_PYTHON:
        names = _python_dependencies(package)
    elif package.family == t.FAMILY_NODE:
        names = _node_dependencies(package)
    else:
        names = set()
    return {(package.family, name) for name in names}


def _graph(packages: list[t.Package]) -> list[set[int]]:
    """Return, for each package, the positions of the packages it uses.

    Only packages of the list count: a dependency outside the repository
    does not constrain the order.

    :param packages: The packages, in document order.
    :returns: One set of positions per package.
    """
    position = {_key(package): index for index, package in enumerate(packages)}
    graph: list[set[int]] = []
    for index, package in enumerate(packages):
        used = {position[key] for key in _dependencies(package) if key in position}
        used.discard(index)
        graph.append(used)
    return graph


def _cycle(graph: list[set[int]], left: set[int]) -> list[int]:
    """Return one cycle among the packages a sort could not place.

    Every package left over waits on another left-over package, so following
    the lowest such dependency from any of them must come back to a package
    already seen.

    :param graph: Positions each package uses.
    :param left: Positions not placed.
    :returns: The positions of the cycle, with the first repeated at the end.
    """
    path: list[int] = []
    current = min(left)
    while current not in path:
        path.append(current)
        current = min(graph[current] & left)
    return [*path[path.index(current) :], current]


def dependency_order(packages: list[t.Package]) -> list[t.Package]:
    """Sort packages so that each comes after the packages it depends on.

    Packages with no dependency between them keep their document order: at
    each step the first package in document order whose dependencies are all
    placed comes next.

    :param packages: The packages, in document order.
    :returns: The same packages, in dependency order.
    :raises DependencyCycleError: If packages depend on each other in a cycle.
    """
    graph = _graph(packages)
    waiting = [len(used) for used in graph]
    users: list[list[int]] = [[] for _ in packages]
    for index, used in enumerate(graph):
        for other in used:
            users[other].append(index)
    ready = [index for index, count in enumerate(waiting) if not count]
    heapq.heapify(ready)
    placed: list[int] = []
    while ready:
        index = heapq.heappop(ready)
        placed.append(index)
        for user in users[index]:
            waiting[user] -= 1
            if not waiting[user]:
                heapq.heappush(ready, user)
    if len(placed) < len(packages):
        left = set(range(len(packages))) - set(placed)
        raise DependencyCycleError([
            packages[index].name for index in _cycle(graph, left)
        ])
    return [packages[index] for index in placed]
