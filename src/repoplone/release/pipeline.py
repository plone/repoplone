from repoplone._types import FAMILY_NODE
from repoplone._types import FAMILY_PYTHON
from repoplone._types import RepositorySettings
from repoplone.release import _types as t
from repoplone.release.state import fill_release_state
from repoplone.release.steps import canonical_step_id
from repoplone.release.steps.version import resolve_skipped_version
from repoplone.release.user_hooks import UserHooks
from repoplone.release.user_hooks import run_after
from repoplone.release.user_hooks import run_before
from repoplone.utils import display as dutils
from repoplone.utils import release as release_utils

import typer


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
        user_hooks: UserHooks | None = None,
    ) -> None:
        # Hooks of the user configuration file, run before and after the steps
        self.user_hooks = user_hooks or UserHooks()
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
        self._after_hooks_done = False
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

    def _run_after_hooks(self) -> None:
        """Run the after hooks once. The state is filled first, so they see it."""
        if self._after_hooks_done:
            return
        self._after_hooks_done = True
        self._fill_state()
        run_after(self.user_hooks, self.settings, self.state)

    def _call_step(self, step: t.PipelineReleaseStep) -> bool:
        """Run one step.

        Declining the goodbye ends the run, so the after hooks run before the
        exit propagates.

        :raises typer.Exit: when the goodbye is declined.
        """
        args = (step.id, step.title, self.settings, self.state)
        if step.id != "bye":
            return step.func(*args, **step.kwargs)
        try:
            return step.func(*args, **step.kwargs)
        except typer.Exit as exc:
            if exc.exit_code == 0:
                self._run_after_hooks()
            raise

    def _run_steps(self) -> None:
        """Run the release steps, from the start step on."""
        for step_index, step in enumerate(self.steps, start=1):
            self.state.steps_current = step_index
            if step_index <= self.start_index:
                # Step precedes the requested start step: treat it as already
                # completed in a previous run and skip its execution.
                dutils.print(
                    f"\n[dim]{step_index:02d}/{self.state.steps_total:02d} "
                    f"{step.title} (skipped)[/dim]"
                )
                continue
            dutils.print(
                f"\n[bold green]{step_index:02d}/"
                f"{self.state.steps_total:02d}[/bold green] "
                f"[bold]{step.title}[/bold]"
            )
            self._fill_state()
            if not self._call_step(step):
                raise RuntimeError(f"Release step {step.id} failed.")
            if step.id == "version":
                self._version_pending = False

    def __call__(self) -> bool:
        """Run the release pipeline, with the user hooks before and after the steps."""
        run_before(self.user_hooks, self.settings, self.state)
        self._run_steps()
        self._run_after_hooks()
        return True
