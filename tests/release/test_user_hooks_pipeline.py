from repoplone.release import _types as t
from repoplone.release import pipeline
from repoplone.release.user_hooks import ResolvedHook
from repoplone.release.user_hooks import UserHooks

import pytest
import typer


STEP_IDS = ["changelog", "version", "repository", "git", "gh_release", "bye"]


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(pipeline.dutils, "print", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.dutils, "indented_print", lambda *a, **k: None)


@pytest.fixture
def fill(monkeypatch):
    """Fill the state without touching the changelog or the packages on disk."""

    def fake(settings, state, skipped_families):
        state.changelog = "Entry for the release"
        state.packages = [
            t.ReleasePackage(
                name="fake",
                family="python",
                version=state.next_version,
                path="",
                publishing_mode="local",
                changelog="",
                published=False,
            )
        ]

    monkeypatch.setattr(pipeline, "fill_release_state", fake)
    return fake


def _make(settings, calls, failing=None, bye=None, **kwargs):
    """Build a pipeline whose steps record their id in ``calls``."""
    p = pipeline.ReleasePipeline(settings=settings, desired_version="1.0.0", **kwargs)

    def make(step_id):
        def func(sid, title, settings_, state, **kw):
            calls.append(sid)
            if sid == failing:
                return False
            if sid == "bye" and bye is not None:
                raise bye
            return True

        return func

    p.steps = [t.PipelineReleaseStep(id=s, title=s, func=make(s)) for s in STEP_IDS]
    return p


def _hook(entry: str, calls: list[str], result=True, error=None):
    def func(step_id, title, settings, state, **kwargs):
        calls.append(entry)
        if error is not None:
            raise error
        return result

    return ResolvedHook(entry, func)


def test_before_runs_first_and_after_runs_last(settings, fill):
    calls: list[str] = []
    hooks = UserHooks(
        before=[_hook("a:before", calls)], after=[_hook("a:after", calls)]
    )
    p = _make(settings, calls, user_hooks=hooks)
    assert p() is True
    assert calls == ["a:before", *STEP_IDS, "a:after"]


def test_before_failure_stops_before_the_first_step(settings, fill):
    calls: list[str] = []
    hooks = UserHooks(
        before=[_hook("a:before", calls, result=False)],
        after=[_hook("a:after", calls)],
    )
    p = _make(settings, calls, user_hooks=hooks)
    with pytest.raises(RuntimeError, match="a:before"):
        p()
    assert calls == ["a:before"]


def test_after_sees_the_filled_state(settings, fill):
    seen: list[tuple[str, int]] = []

    def record(step_id, title, settings_, state, **kwargs):
        seen.append((state.changelog, len(state.packages)))
        return True

    hooks = UserHooks(after=[ResolvedHook("a:record", record)])
    p = _make(settings, [], user_hooks=hooks)
    p()
    assert seen == [("Entry for the release", 1)]


def test_after_does_not_run_when_a_step_fails(settings, fill):
    calls: list[str] = []
    hooks = UserHooks(after=[_hook("a:after", calls)])
    p = _make(settings, calls, failing="git", user_hooks=hooks)
    with pytest.raises(RuntimeError, match="git"):
        p()
    assert "a:after" not in calls


def test_after_runs_when_the_goodbye_is_declined(settings, fill):
    """Declining the last prompt still runs the after hooks, and the exit goes on."""
    calls: list[str] = []
    hooks = UserHooks(after=[_hook("a:after", calls)])
    exit_ = typer.Exit(0)
    p = _make(settings, calls, bye=exit_, user_hooks=hooks)
    with pytest.raises(typer.Exit) as raised:
        p()
    assert raised.value.exit_code == 0
    assert calls[-1] == "a:after"
    assert calls.count("a:after") == 1


def test_after_failure_does_not_stop_the_run(settings, fill):
    calls: list[str] = []
    hooks = UserHooks(
        after=[
            _hook("a:boom", calls, error=ValueError("kaput")),
            _hook("b:ok", calls),
        ]
    )
    p = _make(settings, calls, user_hooks=hooks)
    assert p() is True
    assert calls[-2:] == ["a:boom", "b:ok"]


def test_dry_run_and_restart_set_the_state_the_hooks_see(settings, fill):
    seen: list[tuple[bool, str]] = []

    def record(step_id, title, settings_, state, **kwargs):
        seen.append((state.dry_run, state.resumed_step))
        return True

    hooks = UserHooks(
        before=[ResolvedHook("a:record", record)],
        after=[ResolvedHook("a:record", record)],
    )
    p = _make(settings, [], dry_run=True, start_step="version", user_hooks=hooks)
    p()
    assert seen == [(True, "version"), (True, "version")]


def test_pipeline_without_hooks_runs_the_steps_as_before(settings, fill):
    calls: list[str] = []
    p = _make(settings, calls)
    assert p() is True
    assert calls == STEP_IDS
