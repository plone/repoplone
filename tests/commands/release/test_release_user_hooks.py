from repoplone.cli import app
from typer.testing import CliRunner

import pytest


runner = CliRunner()


@pytest.fixture
def release_env(
    bust_path_cache,
    test_internal_project,
    initialize_repo,
    set_environment_variables,
):
    set_environment_variables({})
    initialize_repo(test_internal_project)
    return test_internal_project


def test_broken_hook_stops_the_release_in_preflight(release_env, user_config):
    user_config(
        """
        [release.hooks]
        before = ["missing_module:check"]
        """
    )
    result = runner.invoke(app, ["release"], input="y\ny\n1\ny\n")
    assert result.exit_code == 1
    assert "User hook 'missing_module:check'" in result.output
    assert "Errors:" in result.output
    # Nothing has run: the first step is not printed.
    assert "01/08" not in result.output


def test_no_user_hooks_skips_the_import(release_env, user_config, tmp_path):
    marker = tmp_path / "imported.txt"
    user_config(
        """
        [release.hooks]
        before = ["marker:check"]
        """,
        {
            "marker": (
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('yes')\n"
                "def check(*a, **k):\n    return True\n"
            )
        },
    )
    result = runner.invoke(app, ["release", "--no-user-hooks"], input="")
    assert "User hook" not in result.output
    assert not marker.exists()


def test_user_hooks_are_imported_by_default(release_env, user_config, tmp_path):
    marker = tmp_path / "imported.txt"
    user_config(
        """
        [release.hooks]
        before = ["marker:check"]
        """,
        {
            "marker": (
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('yes')\n"
                "def check(*a, **k):\n    return True\n"
            )
        },
    )
    runner.invoke(app, ["release"], input="")
    assert marker.read_text() == "yes"


def test_dry_run_runs_both_hooks_with_the_state(release_env, user_config, tmp_path):
    before = tmp_path / "before.txt"
    after = tmp_path / "after.txt"
    user_config(
        """
        [release.hooks]
        before = ["hooks:before"]
        after = ["hooks:after"]
        """,
        {
            "hooks": (
                "from pathlib import Path\n"
                "def before(step_id, title, settings, state, **kwargs):\n"
                f"    Path({str(before)!r}).write_text(\n"
                "        f'{step_id}|{state.dry_run}|{state.next_version}')\n"
                "    return True\n"
                "def after(step_id, title, settings, state, **kwargs):\n"
                f"    Path({str(after)!r}).write_text(\n"
                "        f'{step_id}|{state.dry_run}|{len(state.packages)}|'\n"
                "        f'{bool(state.changelog)}')\n"
                "    return True\n"
            ),
        },
    )
    result = runner.invoke(app, ["release", "--dry-run"], input="y\ny\n1\ny\n")
    assert result.exit_code == 0, result.output
    # Before the version step, the next version is empty unless it was given.
    assert before.read_text() == "user_before|True|"
    assert after.read_text().startswith("user_after|True|")
    assert after.read_text().endswith("|True")
