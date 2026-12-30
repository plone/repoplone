"""Cover how a Node package is released: release-it builds it and never publishes.

release-it runs with a temporary configuration file that extends the package's
own file and turns publishing off. A published package is packed in a
``before:version:release`` hook, and repoplone publishes the tarball with
``npm publish``, attached to the terminal. Nothing here runs npm or the network:
the commands are faked.
"""

from pathlib import Path
from repoplone.integrations import base
from repoplone.integrations.release_it import ReleaseIt
from repoplone.integrations.release_it import dist_tag
from repoplone.integrations.release_it import release_it_config_file

import json
import pytest
import shlex


INDEX = "https://npm.example.com/"


class _Result:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture
def package(tmp_path) -> Path:
    folder = tmp_path / "addon"
    folder.mkdir()
    (folder / "package.json").write_text(
        json.dumps({"name": "@acme/addon", "version": "0.9.0"})
    )
    return folder


class Fake:
    """Stand in for release-it and npm, and record what repoplone asks of them.

    A fake release-it writes ``tarballs`` into the folder of its
    ``before:version:release`` hook, as ``pnpm pack`` would.
    """

    def __init__(self, tarballs: list[str] | None = None, npm_code: int = 0):
        self.tarballs = ["addon-1.0.0-alpha.1.tgz"] if tarballs is None else tarballs
        self.npm_code = npm_code
        self.release_args: list[list[str]] = []
        self.config: dict = {}
        self.npm_calls: list[list[str]] = []
        self.pack_folder: Path | None = None
        self.tarball_paths: list[Path] = []

    def release_it(self, runner, command, args, env=None):
        self.release_args.append(list(args))
        config_path = Path(args[args.index("--config") + 1])
        self.config = json.loads(config_path.read_text())
        hook = self.config.get("hooks", {}).get("before:version:release", "")
        if hook:
            self.pack_folder = Path(shlex.split(hook)[-1])
            for name in self.tarballs:
                (self.pack_folder / name).write_text("tarball")
                self.tarball_paths.append(self.pack_folder / name)
        return _Result(0)

    def npm(self, runner, command, args):
        self.npm_calls.append([command, *args])
        return self.npm_code


@pytest.fixture
def fake(monkeypatch) -> Fake:
    recorder = Fake()
    monkeypatch.setattr(
        ReleaseIt,
        "_run",
        lambda self, c, a, env=None: recorder.release_it(self, c, a, env),
    )
    monkeypatch.setattr(
        ReleaseIt, "_run_attached", lambda self, c, a: recorder.npm(self, c, a)
    )
    return recorder


def test_release_it_never_publishes(package, fake):
    (package / ".release-it.json").write_text("{}")
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0-alpha.1")
    assert fake.config["npm"] == {"publish": False}
    assert fake.config["plonePrePublish"] == {"publish": False}
    assert "--plonePrePublish.publish" not in fake.release_args[0]


def test_release_it_extends_the_package_configuration_file(package, fake):
    (package / ".release-it.json").write_text("{}")
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0-alpha.1")
    assert fake.config["extends"] == str(package / ".release-it.json")


def test_package_json_key_needs_no_extends(package, fake):
    """release-it merges a package.json key itself; extending would run hooks twice."""
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0-alpha.1")
    assert "extends" not in fake.config


def test_the_pack_hook_packs_into_a_folder_that_is_removed(package, fake):
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0-alpha.1")
    assert fake.config["hooks"]["before:version:release"].startswith(
        "pnpm pack --pack-destination "
    )
    assert fake.pack_folder is not None
    assert not fake.pack_folder.exists()


def test_the_tarball_is_published_once_with_the_index(package, fake):
    ReleaseIt(package).run(
        dry_run=False, publish=True, version="1.0.0-alpha.1", index=INDEX
    )
    assert fake.npm_calls == [
        [
            "npm",
            "publish",
            str(fake.tarball_paths[0]),
            "--tag",
            "alpha",
            "--registry",
            INDEX,
            f"--@acme:registry={INDEX}",
        ]
    ]


def test_without_an_index_npm_gets_no_registry(package, fake):
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert fake.npm_calls == [
        ["npm", "publish", str(fake.tarball_paths[0]), "--tag", "latest"]
    ]


@pytest.mark.parametrize(
    "index",
    ["", "https://registry.npmjs.org", "https://registry.npmjs.org/"],
)
def test_an_empty_or_default_index_leaves_the_registry_to_npm(package, fake, index):
    """npm's own configuration decides: publishConfig and scope registries apply."""
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0", index=index)
    assert "--registry" not in fake.npm_calls[0]
    assert not any(arg.startswith("--@") for arg in fake.npm_calls[0])


def test_an_explicit_index_wins_over_the_package_registry(package, fake):
    ReleaseIt(package).run(
        dry_run=False, publish=True, version="1.0.0", index="https://npm.example.com/"
    )
    assert "--registry" in fake.npm_calls[0]
    assert "--@acme:registry=https://npm.example.com/" in fake.npm_calls[0]


def test_an_unscoped_package_gets_no_scope_flag(package, fake):
    (package / "package.json").write_text(json.dumps({"name": "addon"}))
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0", index=INDEX)
    assert fake.npm_calls[0][-2:] == ["--registry", INDEX]


@pytest.mark.parametrize(
    ("version", "tag"),
    [
        ("1.0.0-alpha.1", "alpha"),
        ("1.0.0-rc.2", "rc"),
        ("1.0.0", "latest"),
        ("1.0.0+build.3", "latest"),
    ],
)
def test_dist_tag_is_the_prerelease_id(version, tag):
    assert dist_tag(version) == tag


def test_no_tarball_is_an_error_and_the_folder_is_removed(package, fake):
    fake.tarballs = []
    with pytest.raises(RuntimeError, match="found 0"):
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert fake.npm_calls == []
    assert fake.pack_folder is not None
    assert not fake.pack_folder.exists()


def test_two_tarballs_are_an_error(package, fake):
    fake.tarballs = ["a-1.tgz", "b-1.tgz"]
    with pytest.raises(RuntimeError, match="found 2"):
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert fake.npm_calls == []


def test_a_failed_npm_publish_names_its_exit_code(package, fake):
    fake.npm_code = 1
    with pytest.raises(RuntimeError) as error:
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert str(error.value) == "npm publish failed with exit code 1"
    assert fake.pack_folder is not None
    assert not fake.pack_folder.exists()


def test_a_dry_run_neither_packs_nor_publishes(package, fake):
    ReleaseIt(package).run(dry_run=True, publish=True, version="1.0.0")
    assert "hooks" not in fake.config
    assert fake.npm_calls == []
    assert "--dry-run" in fake.release_args[0]


def test_a_restart_does_not_bump_and_still_publishes(package, fake):
    ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0", bump=False)
    assert "--no-increment" in fake.release_args[0]
    assert len(fake.npm_calls) == 1


def test_an_unpublished_package_is_not_packed(package, fake):
    ReleaseIt(package).run(dry_run=False, publish=False, version="1.0.0")
    assert "hooks" not in fake.config
    assert fake.npm_calls == []


def test_the_configuration_file_of_the_working_folder_wins_over_config(package):
    (package / ".config").mkdir()
    (package / ".config" / ".release-it.yaml").write_text("{}")
    (package / ".release-it.toml").write_text("")
    assert release_it_config_file(package) == package / ".release-it.toml"


def test_a_configuration_in_config_folder_is_found(package):
    (package / ".config").mkdir()
    (package / ".config" / ".release-it.yml").write_text("{}")
    assert release_it_config_file(package) == package / ".config" / ".release-it.yml"


def test_no_configuration_file_is_none(package):
    assert release_it_config_file(package) is None


def test_run_attached_leaves_the_streams_to_the_terminal(package, monkeypatch):
    seen: list[dict] = []

    def fake_run(cmd, **kwargs):
        seen.append({"cmd": cmd, **kwargs})
        return _Result(3)

    monkeypatch.setattr(base.subprocess, "run", fake_run)
    code = base.ExternalCommand(package)._run_attached("npm", ["whoami"])
    assert code == 3
    assert seen[0]["cmd"] == "npm whoami"
    for key in ("capture_output", "stdout", "stderr", "stdin"):
        assert key not in seen[0]


@pytest.fixture
def git_package(package, monkeypatch) -> Path:
    """A package in a git repository, as a release of a monorepo has it."""
    import git

    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "tester")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "tester@example.com")
    git.Repo.init(package)
    return package


def _kept(folder: Path) -> Path:
    return folder / ".git" / "repoplone" / "@acme%2Faddon@1.0.0.tgz"


def test_a_failed_npm_publish_keeps_the_tarball_in_the_git_directory(git_package, fake):
    fake.npm_code = 1
    with pytest.raises(RuntimeError, match="exit code 1"):
        ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.0")
    assert _kept(git_package).read_text() == "tarball"
    assert fake.pack_folder is not None
    assert not fake.pack_folder.exists()


def test_an_interrupted_npm_publish_keeps_the_tarball(git_package, fake, monkeypatch):
    """Ctrl+C at npm's login or one-time code prompt keeps the tarball too."""

    def interrupted(self, command, args):
        raise KeyboardInterrupt

    monkeypatch.setattr(ReleaseIt, "_run_attached", interrupted)
    with pytest.raises(KeyboardInterrupt):
        ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.0")
    assert _kept(git_package).is_file()


def test_a_new_failure_replaces_the_kept_tarball(git_package, fake):
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    fake.npm_code = 1
    with pytest.raises(RuntimeError):
        ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.0")
    assert kept.read_text() == "tarball"


def test_a_successful_normal_run_ignores_a_kept_tarball(git_package, fake):
    """Only a restart reads the kept tarball: the new pack is what gets published."""
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.0")
    assert fake.npm_calls[0][2] == str(fake.tarball_paths[0])
    assert len(fake.npm_calls) == 1
    assert "--no-increment" not in fake.release_args[0]


def test_a_restart_publishes_the_kept_tarball_without_release_it(git_package, fake):
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    ReleaseIt(git_package).run(
        dry_run=False, publish=True, version="1.0.0", bump=False, index=INDEX
    )
    assert fake.release_args == []
    assert fake.npm_calls == [
        [
            "npm",
            "publish",
            str(kept),
            "--tag",
            "latest",
            "--registry",
            INDEX,
            f"--@acme:registry={INDEX}",
        ]
    ]
    assert not kept.exists()


def test_a_restart_keeps_the_tarball_when_npm_fails_again(git_package, fake):
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    fake.npm_code = 1
    with pytest.raises(RuntimeError, match="exit code 1"):
        ReleaseIt(git_package).run(
            dry_run=False, publish=True, version="1.0.0", bump=False
        )
    assert kept.read_text() == "older"


def test_a_failed_release_it_restart_says_what_to_do(package, monkeypatch):
    """Without a kept tarball, a restart whose release-it fails names the fix."""
    monkeypatch.setattr(
        ReleaseIt, "_run", lambda self, c, a, env=None: _Result(1, stderr="boom")
    )
    with pytest.raises(RuntimeError) as error:
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0", bump=False)
    message = str(error.value)
    assert message.startswith("NPM publish failed boom")
    assert "publish the package by hand" in message
    assert "restart the release from the git step" in message


def test_a_failed_release_it_normal_run_message_is_unchanged(package, monkeypatch):
    monkeypatch.setattr(
        ReleaseIt, "_run", lambda self, c, a, env=None: _Result(1, stderr="boom")
    )
    with pytest.raises(RuntimeError) as error:
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert str(error.value) == "NPM publish failed boom"


def test_a_restart_for_another_version_does_not_use_the_kept_tarball(git_package, fake):
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.1", bump=False)
    assert fake.release_args != []
    assert fake.npm_calls[0][2] != str(kept)
    assert kept.read_text() == "older"


def test_a_dry_run_neither_keeps_nor_uses_a_tarball(git_package, fake):
    kept = _kept(git_package)
    kept.parent.mkdir(parents=True)
    kept.write_text("older")
    ReleaseIt(git_package).run(dry_run=True, publish=True, version="1.0.0", bump=False)
    assert fake.npm_calls == []
    assert kept.read_text() == "older"


def test_the_kept_folder_is_in_the_git_directory_of_a_worktree(git_package):
    import git

    repo = git.Repo(git_package)
    repo.git.add(".")
    repo.git.commit("-m", "init")
    repo.git.worktree("add", "-b", "wt", str(git_package.parent / "wt"))
    worktree = git_package.parent / "wt" / "addon"
    worktree.mkdir(parents=True, exist_ok=True)
    folder = ReleaseIt(worktree)._kept_folder()
    assert folder is not None
    assert folder.parts[-3:] == ("worktrees", "wt", "repoplone")


def test_a_kept_tarball_does_not_dirty_the_tree(git_package, fake):
    import git

    fake.npm_code = 1
    with pytest.raises(RuntimeError):
        ReleaseIt(git_package).run(dry_run=False, publish=True, version="1.0.0")
    repo = git.Repo(git_package)
    repo.git.add(".")
    repo.git.commit("-m", "init")
    assert repo.git.status("--porcelain", "--untracked-files=all") == ""


def test_without_a_repository_the_tarball_is_not_kept(package, fake, capsys):
    fake.npm_code = 1
    with pytest.raises(RuntimeError):
        ReleaseIt(package).run(dry_run=False, publish=True, version="1.0.0")
    assert "not kept" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("first", "second"),
    [("@acme/addon", "@acme-addon"), ("@acme/addon", "@acme-addon/addon")],
)
def test_kept_names_of_different_packages_do_not_collide(first, second):
    from repoplone.integrations.release_it import kept_tarball_name

    assert kept_tarball_name(first, "1.0.0") != kept_tarball_name(second, "1.0.0")


def test_kept_name_identifies_package_and_version():
    from repoplone.integrations.release_it import kept_tarball_name

    assert kept_tarball_name("@acme/addon", "1.0.0-rc.1") == (
        "@acme%2Faddon@1.0.0-rc.1.tgz"
    )
    assert kept_tarball_name("addon", "1.0.0") == "addon@1.0.0.tgz"
