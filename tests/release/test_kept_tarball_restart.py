"""End to end: a failed npm publish keeps the tarball, and a restart publishes it.

The first run packs the Node package and fails in ``npm publish``. The restart
from ``release_node`` must publish the tarball of that first run, which holds
``README.md``, and must not run release-it again: its ``after:bump`` hook, as
the repository template defines it, copies ``README.md`` into the package and
refuses a version that the changelog already has.

``npx``, ``npm`` and ``pnpm`` are stub programs on ``PATH``. The stub release-it
runs the hooks of the package configuration, as the template does: ``after:bump``
copies the README and writes the changelog entry, ``before:version:release``
packs the package, and ``after:release`` removes the README. Nothing reaches the
network.
"""

from pathlib import Path
from repoplone.integrations.release_it import ReleaseIt

import json
import os
import pytest
import sys
import tarfile


NPX_STUB = """\
import json, os, pathlib, subprocess, sys

LOG = os.environ["STUB_LOG"]


def log(line):
    with open(LOG, "a") as handle:
        handle.write(line + "\\n")


args = sys.argv[1:]
log("npx " + " ".join(args))
config = json.load(open(args[args.index("--config") + 1]))
hooks = {}
if config.get("extends"):
    hooks.update(json.load(open(config["extends"])).get("hooks", {}))
hooks.update(config.get("hooks", {}))
if "--no-increment" not in args:
    data = json.load(open("package.json"))
    data["version"] = args[args.index("-i") + 1]
    open("package.json", "w").write(json.dumps(data, indent=2))
for name in ("after:bump", "before:version:release", "after:release"):
    command = hooks.get(name)
    if command and subprocess.run(command, shell=True).returncode:
        print(f"hook {name} failed", file=sys.stderr)
        sys.exit(1)
"""

PNPM_STUB = """\
import json, os, pathlib, sys, tarfile

args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as handle:
    handle.write("pnpm " + " ".join(args) + "\\n")
destination = pathlib.Path(args[args.index("--pack-destination") + 1])
data = json.load(open("package.json"))
name = data["name"].replace("@", "").replace("/", "-")
with tarfile.open(destination / f"{name}-{data['version']}.tgz", "w:gz") as tar:
    for file in ("package.json", "README.md"):
        if pathlib.Path(file).exists():
            tar.add(file, arcname=f"package/{file}")
"""

NPM_STUB = """\
import os, pathlib, sys, tarfile

args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as handle:
    handle.write("npm " + " ".join(args) + "\\n")
if args[0] == "publish":
    with tarfile.open(args[1]) as tar:
        members = ",".join(tar.getnames())
    with open(os.environ["STUB_LOG"], "a") as handle:
        handle.write(f"npm published members={members}\\n")
    if pathlib.Path(os.environ["STUB_DIR"], "npm_fail").exists():
        print("npm stub: publish refused", file=sys.stderr)
        sys.exit(1)
sys.exit(0)
"""

# The template's hooks: the README is copied in after the version is bumped,
# the changelog refuses a version it already has, and the README is removed
# after the release.
AFTER_BUMP = """\
import json, pathlib, shutil, sys

version = json.load(open("package.json"))["version"]
changelog = pathlib.Path("CHANGELOG.md")
text = changelog.read_text() if changelog.exists() else ""
if f"## {version}" in text:
    print(f"towncrier: {version} already has an entry", file=sys.stderr)
    sys.exit(1)
changelog.write_text(f"## {version}\\n\\n" + text)
shutil.copy("../README.md", "README.md")
"""

AFTER_RELEASE = """\
import pathlib

pathlib.Path("README.md").unlink(missing_ok=True)
"""


def _write_stub(folder: Path, name: str, code: str) -> None:
    path = folder / name
    path.write_text(f"#!{sys.executable}\n{code}")
    path.chmod(0o755)


@pytest.fixture
def stubs(tmp_path, monkeypatch) -> Path:
    """Put the stub programs first on PATH, and return the folder of the log."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    for name, code in (("npx", NPX_STUB), ("pnpm", PNPM_STUB), ("npm", NPM_STUB)):
        _write_stub(bin_folder, name, code)
    log = tmp_path / "stub.log"
    monkeypatch.setenv("STUB_LOG", str(log))
    monkeypatch.setenv("STUB_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{bin_folder}{os.pathsep}{os.environ['PATH']}")
    return tmp_path


@pytest.fixture
def repository(stubs) -> Path:
    """A git repository with the README at its root and one Node package."""
    import git

    root = stubs / "repo"
    root.mkdir()
    git.Repo.init(root)
    (root / "README.md").write_text("# Project\n")
    package = root / "addon"
    package.mkdir()
    (package / "package.json").write_text(
        json.dumps({"name": "@acme/addon", "version": "0.9.0"})
    )
    hooks = {
        "after:bump": f"{sys.executable} {stubs / 'after_bump.py'}",
        "after:release": f"{sys.executable} {stubs / 'after_release.py'}",
    }
    (stubs / "after_bump.py").write_text(AFTER_BUMP)
    (stubs / "after_release.py").write_text(AFTER_RELEASE)
    (package / ".release-it.json").write_text(json.dumps({"hooks": hooks}))
    return package


def _log(stubs: Path) -> list[str]:
    log = stubs / "stub.log"
    return log.read_text().splitlines() if log.exists() else []


def _kept(package: Path) -> Path:
    return package.parent / ".git" / "repoplone" / "@acme%2Faddon@1.0.0.tgz"


def _members(tarball: Path) -> list[str]:
    with tarfile.open(tarball) as tar:
        return tar.getnames()


def test_a_restart_publishes_the_kept_tarball_with_the_readme(repository, stubs):
    (stubs / "npm_fail").write_text("")
    with pytest.raises(RuntimeError, match="exit code 1"):
        ReleaseIt(repository).run(dry_run=False, publish=True, version="1.0.0")
    kept = _kept(repository)
    assert kept.is_file()
    assert "package/README.md" in _members(kept)

    (stubs / "npm_fail").unlink()
    log_before = len(_log(stubs))
    ReleaseIt(repository).run(dry_run=False, publish=True, version="1.0.0", bump=False)
    restart = _log(stubs)[log_before:]
    # The restart runs no release-it: it publishes the kept file only.
    assert not any(line.startswith("npx ") for line in restart)
    publish = [line for line in restart if line.startswith("npm publish ")]
    assert len(publish) == 1
    assert "/@acme%2Faddon@1.0.0.tgz --tag latest" in publish[0]
    assert any(
        line.startswith("npm published members=") and "package/README.md" in line
        for line in restart
    )
    assert not kept.exists()


def test_a_failed_restart_keeps_the_tarball_for_another_restart(repository, stubs):
    (stubs / "npm_fail").write_text("")
    with pytest.raises(RuntimeError):
        ReleaseIt(repository).run(dry_run=False, publish=True, version="1.0.0")
    kept = _kept(repository)
    with pytest.raises(RuntimeError, match="exit code 1"):
        ReleaseIt(repository).run(
            dry_run=False, publish=True, version="1.0.0", bump=False
        )
    assert kept.is_file()
    assert "package/README.md" in _members(kept)
