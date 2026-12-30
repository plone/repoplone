from repoplone._types import FAMILY_NODE
from repoplone._types import FAMILY_PYTHON
from repoplone._types import RepositorySettings
from repoplone.release import _types as t
from repoplone.release.state import fill_release_state
from repoplone.release.steps import canonical_step_id
from repoplone.release.steps.version import resolve_skipped_version
from repoplone.utils import display as dutils
from repoplone.utils import release as release_utils


NO_VERSION: str = "next"


def resolve_start(steps: list[t.PipelineReleaseStep], start_step: str) -> int:
    """Return the 0-based index of ``start_step`` within ``steps``.

    :param steps: resolved release steps for the repository.
    :param start_step: id of the step to restart from; empty means start from
        the beginning.
    :returns: index into ``steps`` of the first step to execute.
    :raises ValueError: if ``start_step`` is not a known step id.
    """
    if not start_step:
        return 0
    ids = [step.id for step in steps]
    if start_step not in ids:
        # Typing the spec 1 name is muscle memory, not a configuration error,
        # so the CLI accepts it whatever spec the file uses.
        start_step = canonical_step_id(start_step)
    if start_step not in ids:
        valid = ", ".join(ids)
        raise ValueError(f"Unknown start step {start_step!r}. Valid steps: {valid}.")
    return ids.index(start_step)


#: Release steps that only run when their family declares a package.
FAMILY_STEPS: dict[str, str] = {
    "release_python": FAMILY_PYTHON,
    "release_node": FAMILY_NODE,
}


def process_steps(settings: RepositorySettings) -> list[t.PipelineReleaseStep]:
    """Return the list of release steps to execute for the repository."""
    steps = []
    for step in settings.release_steps:
        family = FAMILY_STEPS.get(step.id)
        if family is not None and not [
            package for package in settings.packages_for(family) if package.enabled
        ]:
            continue
        steps.append(step)
    return steps


def process_desired_version(
    settings: RepositorySettings, desired_version: str, skipped_ids: set[str]
) -> str:
    """Process desired_version and return the version to use for the release."""
    original_version = settings.version
    desired_version = desired_version if desired_version != NO_VERSION else ""
    if "version" in skipped_ids and (desired_version != original_version):
        # The version step is skipped, so resolve and validate the version
        # supplied on the command line in its place.
        desired_version = resolve_skipped_version(
            settings, original_version, desired_version
        )
    return desired_version


class ReleasePipeline:
    """Pipeline to release a project."""

    steps: list[t.PipelineReleaseStep]
    state: t.PipelineState

    def __init__(
        self,
        settings: RepositorySettings,
        dry_run: bool = False,
        desired_version: str = "",
        start_step: str = "",
    ) -> None:
        # Populate steps from settings (parsed from [repository.release])
        self.steps = process_steps(settings)

        # Repository settings
        self.settings = settings
        # Restart support: skip every step before ``start_step``
        self.start_index = resolve_start(self.steps, start_step)
        skipped_ids = {step.id for step in self.steps[: self.start_index]}
        # Version information. Once the version step is skipped, the version
        # file may already hold the new version, so the old one comes from git.
        version_format = settings.version_format
        original_version = settings.version
        if "version" in skipped_ids:
            original_version = release_utils.version_before_release(
                settings, desired_version
            )
        desired_version = process_desired_version(
            settings, desired_version, skipped_ids
        )
        # State
        self.state = t.PipelineState(
            dry_run=dry_run,
            version_format=version_format,
            original_version=original_version,
            next_version=desired_version,
            steps_total=len(self.steps),
            resumed_step=self.steps[self.start_index].id if start_step else "",
        )
        # Families whose release step a restart skips: an earlier run released them.
        self.skipped_families = {
            FAMILY_STEPS[step.id]
            for step in self.steps[: self.start_index]
            if step.id in FAMILY_STEPS
        }
        self._state_filled = False
        # Until the ``version`` step runs, ``next_version`` may still be a keyword.
        self._version_pending = any(
            step.id == "version" for step in self.steps[self.start_index :]
        )

    def _fill_state(self) -> None:
        """Fill the changelog and the packages of the state, once the version is known.

        A step that runs before the version is known, such as the ``changelog``
        display, sees them empty.
        """
        if self._state_filled or self._version_pending or not self.state.next_version:
            return
        fill_release_state(self.settings, self.state, self.skipped_families)
        self._state_filled = True

    def __call__(self) -> bool:
        """Run the release pipeline."""
        settings = self.settings
        state = self.state
        # Run release steps
        for step_index, step in enumerate(self.steps, start=1):
            state.steps_current = step_index
            if step_index <= self.start_index:
                # Step precedes the requested start step: treat it as already
                # completed in a previous run and skip its execution.
                dutils.print(
                    f"\n[dim]{step_index:02d}/{state.steps_total:02d} "
                    f"{step.title} (skipped)[/dim]"
                )
                continue
            dutils.print(
                f"\n[bold green]{step_index:02d}/{state.steps_total:02d}[/bold green] "
                f"[bold]{step.title}[/bold]"
            )
            self._fill_state()
            if not step.func(step.id, step.title, settings, state, **step.kwargs):
                raise RuntimeError(f"Release step {step.id} failed.")
            if step.id == "version":
                self._version_pending = False

        return True
