from pathlib import Path
from repoplone.exceptions import RepoPloneException
from repoplone.release import _types as t
from repoplone.release.steps.local_step import local_step
from repoplone.release.user_hooks import ResolvedHook
from repoplone.release.user_hooks import UserHookError
from repoplone.release.user_hooks import UserHooks
from repoplone.release.user_hooks import config_path
from repoplone.release.user_hooks import load_user_hooks
from repoplone.release.user_hooks import parse_hooks
from repoplone.release.user_hooks import resolve_hook
from repoplone.release.user_hooks import run_after
from repoplone.release.user_hooks import run_before
from types import SimpleNamespace

import pytest
import sys


@pytest.fixture(autouse=True)
def _restore_import_state():
    """Hooks put their folder on sys.path and register modules: undo both."""
    path = list(sys.path)
    modules = set(sys.modules)
    yield
    sys.path[:] = path
    for name in set(sys.modules) - modules:
        if name.startswith(("repoplone_user_hook_", "repoplone_test_hook_")):
            del sys.modules[name]


@pytest.fixture
def settings():
    return SimpleNamespace(root_path=Path("/unused"))


@pytest.fixture
def state():
    return t.PipelineState(next_version="1.2.3", original_version="1.2.2")


# Configuration file: where it is, and what it may hold.


def test_config_path_uses_the_named_file(monkeypatch, tmp_path):
    named = tmp_path / "other.toml"
    monkeypatch.setenv("REPOPLONE_CONFIG", str(named))
    assert config_path() == (named, True)


def test_config_path_respects_xdg_config_home(monkeypatch, tmp_path):
    monkeypatch.delenv("REPOPLONE_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert config_path() == (tmp_path / "xdg" / "repoplone" / "config.toml", False)


def test_config_path_defaults_to_dot_config_in_home(monkeypatch, tmp_path):
    monkeypatch.delenv("REPOPLONE_CONFIG", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert config_path() == (
        tmp_path / "home" / ".config" / "repoplone" / "config.toml",
        False,
    )


def test_missing_default_file_means_no_hooks(monkeypatch, tmp_path):
    monkeypatch.delenv("REPOPLONE_CONFIG", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert errors == []


def test_missing_named_file_is_an_error(monkeypatch, tmp_path, user_config):
    missing = tmp_path / "nope.toml"
    monkeypatch.setenv("REPOPLONE_CONFIG", str(missing))
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert len(errors) == 1
    assert str(missing) in errors[0]


def test_invalid_toml_names_the_file(user_config):
    folder = user_config("[release.hooks\nbefore = [")
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert len(errors) == 1
    assert str(folder / "config.toml") in errors[0]
    assert "TOML" in errors[0]


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("[other]\nx = 1\n", "unknown key 'other' in the top level"),
        ("[release]\nfoo = 1\n", "unknown key 'foo' in [release]"),
        ("[release.hooks]\nduring = []\n", "unknown key 'during' in [release.hooks]"),
        ('release = "x"\n', "[release] must be a table"),
        ('[release.hooks]\nbefore = "hooks:a"\n', "[release.hooks].before must be"),
        ("[release.hooks]\nafter = [1]\n", "[release.hooks].after must be"),
    ],
)
def test_wrong_keys_and_types_are_errors(user_config, text, fragment):
    user_config(text)
    _, errors = load_user_hooks()
    assert len(errors) == 1
    assert fragment in errors[0]


def test_parse_hooks_returns_entries_by_stage(tmp_path):
    data = {"release": {"hooks": {"before": ["a:b"], "after": ["c:d", "e:f"]}}}
    assert parse_hooks(data, tmp_path / "config.toml") == {
        "before": ["a:b"],
        "after": ["c:d", "e:f"],
    }


# Resolving one entry.


@pytest.mark.parametrize(
    "entry",
    ["hooks", "hooks:", ":check", "hooks:check:extra", "1bad:check", "ho-ks:check"],
)
def test_malformed_entry_is_an_error(tmp_path, entry):
    with pytest.raises(UserHookError, match="must be of the form 'module:callable'"):
        resolve_hook(entry, tmp_path)


def test_missing_module_is_an_error(tmp_path):
    with pytest.raises(UserHookError, match="no module 'absent'"):
        resolve_hook("absent:check", tmp_path)


def test_dotted_module_is_a_file_path(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "hooks.py").write_text("def check(*a, **k):\n    return True\n")
    assert callable(resolve_hook("pkg.hooks:check", tmp_path))


def test_import_error_is_an_error(tmp_path):
    (tmp_path / "broken.py").write_text("raise ValueError('boom')\n")
    with pytest.raises(UserHookError, match="importing broken failed"):
        resolve_hook("broken:check", tmp_path)


def test_missing_attribute_is_an_error(tmp_path):
    (tmp_path / "hooks.py").write_text("def other():\n    return True\n")
    with pytest.raises(UserHookError, match="no 'check'"):
        resolve_hook("hooks:check", tmp_path)


def test_non_callable_attribute_is_an_error(tmp_path):
    (tmp_path / "hooks.py").write_text("check = 3\n")
    with pytest.raises(UserHookError, match="not callable"):
        resolve_hook("hooks:check", tmp_path)


# Loading the configuration: broken entries are errors, valid ones resolve.


def test_load_reports_every_broken_entry(user_config):
    user_config(
        """
        [release.hooks]
        before = ["missing:check"]
        after = ["also_missing:check"]
        """
    )
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert len(errors) == 2
    assert "missing" in errors[0]
    assert "also_missing" in errors[1]


def test_load_resolves_valid_hooks(user_config):
    user_config(
        """
        [release.hooks]
        before = ["hooks:check"]
        after = ["hooks:note"]
        """,
        {
            "hooks": "def check(*a, **k):\n    return True\n"
            "def note(*a, **k):\n    return True\n"
        },
    )
    hooks, errors = load_user_hooks()
    assert errors == []
    assert [h.entry for h in hooks.before] == ["hooks:check"]
    assert [h.entry for h in hooks.after] == ["hooks:note"]


def test_sibling_import_and_same_named_modules_do_not_shadow(
    user_config, tmp_path, monkeypatch
):
    """The hook and its sibling win over same-named modules in the repository.

    The repository and the current folder hold a ``helpers`` and a ``hooks``
    module of their own. The hook loads its own ``hooks``, and that imports its
    own ``helpers``. A ``local_step`` that names ``hooks`` still loads its file.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "helpers.py").write_text("WHO = 'repo'\n")
    (repo / "hooks.py").write_text("def repo_step(*a, **k):\n    return True\n")
    monkeypatch.chdir(repo)
    monkeypatch.syspath_prepend(str(repo))
    folder = user_config(
        """
        [release.hooks]
        before = ["hooks:check"]
        """,
        {
            "helpers": "WHO = 'config'\n",
            "hooks": "import helpers\n"
            "def check(*a, **k):\n"
            "    return helpers.WHO == 'config'\n",
        },
    )
    hooks, errors = load_user_hooks()
    assert errors == []
    assert hooks.before[0].func("user_before", "t", None, None) is True
    # The loading leaves no sibling behind, and the folder is off sys.path.
    assert "helpers" not in sys.modules
    assert str(folder) not in sys.path
    # The repository's own hooks module still loads from the repository.
    settings = SimpleNamespace(root_path=repo)
    state = t.PipelineState(next_version="1.2.3", original_version="1.2.2")
    assert local_step(
        step_id="s",
        title="t",
        settings=settings,
        state=state,
        entrypoint="hooks:repo_step",
    )


# Running the hooks.


def _hook(entry: str, func) -> ResolvedHook:
    return ResolvedHook(entry, func)


def test_before_stops_at_the_first_false_value(settings, state):
    calls: list[str] = []

    def first(*args, **kwargs):
        calls.append("first")
        return False

    def second(*args, **kwargs):
        calls.append("second")
        return True

    hooks = UserHooks(before=[_hook("a:first", first), _hook("b:second", second)])
    with pytest.raises(RuntimeError, match="a:first") as exc:
        run_before(hooks, settings, state)
    assert "returned a false value" in str(exc.value)
    assert calls == ["first"]


def test_before_names_a_raising_hook(settings, state):
    def boom(*args, **kwargs):
        raise ValueError("kaput")

    hooks = UserHooks(before=[_hook("a:boom", boom)])
    with pytest.raises(RuntimeError, match="a:boom") as exc:
        run_before(hooks, settings, state)
    assert "kaput" in str(exc.value)


def test_before_hook_receives_its_step_id_and_state(settings, state):
    seen: list[tuple] = []

    def record(step_id, title, settings_, state_, **kwargs):
        seen.append((step_id, title, state_ is state, kwargs))
        return True

    run_before(UserHooks(before=[_hook("a:record", record)]), settings, state)
    assert seen == [("user_before", "User hook before the release", True, {})]


def test_after_runs_every_hook_and_only_warns(settings, state, capsys):
    calls: list[str] = []

    def raising(*args, **kwargs):
        calls.append("raising")
        raise ValueError("kaput")

    def falsy(*args, **kwargs):
        calls.append("falsy")
        return False

    def ok(*args, **kwargs):
        calls.append("ok")
        return True

    hooks = UserHooks(
        after=[_hook("a:raising", raising), _hook("b:falsy", falsy), _hook("c:ok", ok)]
    )
    run_after(hooks, settings, state)
    assert calls == ["raising", "falsy", "ok"]
    output = capsys.readouterr().out
    assert "a:raising" in output
    assert "b:falsy" in output


def test_after_does_not_swallow_keyboard_interrupt(settings, state):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_after(UserHooks(after=[_hook("a:x", interrupted)]), settings, state)


def test_repository_module_error_is_repoplone_exception():
    assert issubclass(UserHookError, RepoPloneException)


def test_a_module_runs_once_and_its_hooks_share_state(user_config, tmp_path):
    """Before and after hooks of one module see the same module object."""
    counter = tmp_path / "runs.txt"
    user_config(
        """
        [release.hooks]
        before = ["hooks:remember"]
        after = ["hooks:recall"]
        """,
        {
            "hooks": (
                "from pathlib import Path\n"
                f"counter = Path({str(counter)!r})\n"
                "runs = counter.read_text() if counter.exists() else ''\n"
                "counter.write_text(runs + 'x')\n"
                "stored = {}\n"
                "def remember(*a, **k):\n"
                "    stored['value'] = 'set before'\n"
                "    return True\n"
                "def recall(*a, **k):\n"
                "    return stored.get('value') == 'set before'\n"
            )
        },
    )
    hooks, errors = load_user_hooks()
    assert errors == []
    assert counter.read_text() == "x"
    assert hooks.before[0].func("user_before", "t", None, None) is True
    assert hooks.after[0].func("user_after", "t", None, None) is True


def test_a_failing_module_is_executed_once_for_each_entry(user_config, tmp_path):
    counter = tmp_path / "runs.txt"
    user_config(
        """
        [release.hooks]
        before = ["broken:first"]
        after = ["broken:second"]
        """,
        {
            "broken": (
                "from pathlib import Path\n"
                f"Path({str(counter)!r}).write_text('ran')\n"
                "raise ValueError('kaput')\n"
            )
        },
    )
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert counter.read_text() == "ran"
    assert len(errors) == 2
    assert "User hook 'broken:first'" in errors[0]
    assert "User hook 'broken:second'" in errors[1]
    assert all("kaput" in error for error in errors)


def test_a_module_that_exits_is_a_preflight_error(user_config):
    user_config(
        """
        [release.hooks]
        before = ["quitter:check"]
        """,
        {"quitter": "import sys\nsys.exit(3)\n"},
    )
    hooks, errors = load_user_hooks()
    assert hooks == UserHooks()
    assert len(errors) == 1
    assert "quitter:check" in errors[0]
    assert "SystemExit" in errors[0]


def test_before_hook_that_exits_stops_the_release(settings, state):
    def quits(*args, **kwargs):
        raise SystemExit(2)

    hooks = UserHooks(before=[_hook("a:quits", quits)])
    with pytest.raises(RuntimeError, match="a:quits"):
        run_before(hooks, settings, state)


def test_after_hook_that_exits_is_a_warning(settings, state, capsys):
    calls: list[str] = []

    def quits(*args, **kwargs):
        calls.append("quits")
        raise SystemExit(2)

    def ok(*args, **kwargs):
        calls.append("ok")
        return True

    run_after(
        UserHooks(after=[_hook("a:quits", quits), _hook("b:ok", ok)]), settings, state
    )
    assert calls == ["quits", "ok"]
    assert "a:quits" in capsys.readouterr().out
