from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from repoplone._types.repository import RepositorySettings
from typing import Any
from typing import Protocol


@dataclass
class ReleasePackage:
    """A package of the release, as the release steps see it."""

    name: str
    family: str
    #: Version in the package's own format, such as ``2.0.0-alpha.1`` for Node.
    version: str
    path: Path
    publishing_mode: str
    #: Changelog entry of the version. Empty until the version is known.
    changelog: str = ""
    #: Whether repoplone uploaded this version, now or in an earlier run.
    published: bool = False


@dataclass
class PipelineState:
    """A run of the pipeline.

    ``changelog`` and ``packages`` are filled once the next version is known,
    before the first step that runs after it. A step that runs before the
    version is known sees them empty.
    """

    dry_run: bool = False
    version_format: str = "semver"
    original_version: str = ""
    next_version: str = ""
    steps_current: int = 0
    steps_total: int = 0
    #: Id of the step the run restarts from with ``--start-step``, or empty.
    resumed_step: str = ""
    #: Complete changelog entry of the release: the text the GitHub release gets.
    changelog: str = ""
    #: One item per enabled package, in document order.
    packages: list[ReleasePackage] = field(default_factory=list)


class PipelineReleaseStepFunction(Protocol):
    def __call__(
        self,
        step_id: str,
        title: str,
        settings: RepositorySettings,
        state: PipelineState,
        **kwargs: Any,
    ) -> bool: ...


@dataclass
class PipelineReleaseStep:
    """Definition of a release step."""

    id: str
    title: str
    func: PipelineReleaseStepFunction
    kwargs: dict[str, Any] = field(default_factory=dict)
