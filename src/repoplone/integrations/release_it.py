from .base import ExternalCommand
from git import InvalidGitRepositoryError
from git import NoSuchPathError
from git import Repo
from pathlib import Path
from repoplone.utils import display as dutils

import json
import shlex
import shutil
import tempfile


# The extensions release-it accepts for its configuration file, in the order it
# tries them. ``release-it`` also reads a ``release-it`` key of ``package.json``,
# which it merges by itself and which needs no ``extends``.
CONFIG_EXTENSIONS: tuple[str, ...] = (
    ".js",
    ".ts",
    ".mjs",
    ".cjs",
    ".mts",
    ".cts",
    ".json",
    ".jsonc",
    ".json5",
    ".yaml",
    ".yml",
    ".toml",
)


NPM_DEFAULT_REGISTRY = "https://registry.npmjs.org"

# What a restart that found no kept tarball says when release-it fails.
RESTART_BY_HAND = (
    " No packed tarball was kept, so the package was not published."
    " Check that the files the release hooks add are in the package folder,"
    " such as README.md, which the template's after:bump hook copies in."
    " Then publish the package by hand from its folder with npm publish,"
    " and restart the release from the git step."
)


# Folder of the git directory that keeps the tarball of a failed npm publish.
KEPT_FOLDER = "repoplone"


def explicit_registry(index: str) -> str:
    """Return the registry to pass to npm, or an empty string to leave it to npm.

    An empty index, or the default npm registry, is not an explicit choice: npm's
    own configuration then decides, so the ``publishConfig`` registry of a package,
    a registry set for its scope and the user's registry keep working.

    :param index: Index from ``repository.toml``, or the default for npm.
    :returns: The index, or an empty string.
    """
    if not index or index.rstrip("/") == NPM_DEFAULT_REGISTRY:
        return ""
    return index


def dist_tag(version: str) -> str:
    """Return the npm dist-tag of a version.

    A prerelease uses its prerelease id, so ``1.0.0-alpha.1`` gives ``alpha``.
    Any other version gives ``latest``.

    :param version: Node version of the package.
    :returns: The dist-tag to publish under.
    """
    core = version.split("+", 1)[0]
    if "-" not in core:
        return "latest"
    return core.split("-", 1)[1].split(".", 1)[0]


def release_it_config_file(folder: Path) -> Path | None:
    """Find the configuration file release-it loads for a package.

    release-it reads the first ``.release-it`` file that exists, in ``folder``
    or in its ``.config`` folder, with any of :data:`CONFIG_EXTENSIONS`.

    :param folder: Package folder.
    :returns: The file, or ``None`` when the package has none.
    """
    names = [".release-it", *(f".release-it{ext}" for ext in CONFIG_EXTENSIONS)]
    for directory in (folder, folder / ".config"):
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def _overrides(extends: Path | None, pack_folder: Path | None) -> dict:
    """Build the configuration that overrides the package's own release-it setup.

    :param extends: The package's configuration file, or ``None`` when its
        settings are in ``package.json``.
    :param pack_folder: Folder for the tarball, when the package is published.
    :returns: The configuration, as release-it reads it from a JSON file.
    """
    config: dict = {}
    if extends is not None:
        config["extends"] = str(extends)
    config["npm"] = {"publish": False}
    config["plonePrePublish"] = {"publish": False}
    if pack_folder is not None:
        pack = f"pnpm pack --pack-destination {shlex.quote(str(pack_folder))}"
        config["hooks"] = {"before:version:release": pack}
    return config


def _single_tarball(folder: Path) -> Path:
    """Return the one tarball packed into ``folder``.

    :param folder: Folder that ``pnpm pack`` wrote into.
    :raises RuntimeError: When there is not exactly one tarball.
    :returns: The tarball.
    """
    tarballs = sorted(folder.glob("*.tgz"))
    if len(tarballs) != 1:
        raise RuntimeError(
            f"Expected one tarball from pnpm pack, found {len(tarballs)}"
        )
    return tarballs[0]


def _scope(package_name: str) -> str:
    """Return the scope of a package name, or an empty string when unscoped.

    :param package_name: Name from ``package.json``, such as ``@scope/name``.
    :returns: The scope, such as ``@scope``.
    """
    if package_name.startswith("@") and "/" in package_name:
        return package_name.split("/", 1)[0]
    return ""


def kept_tarball_name(package_name: str, version: str) -> str:
    """Return the file name of the kept tarball of a package version.

    The slash of a scoped name is escaped as npm escapes it in URLs, so that
    ``@scope/name`` and ``@scope%2Fname`` cannot collide. No npm name has an
    ``@`` after its first character and no version has one, so the last ``@``
    separates the name from the version.

    :param package_name: Name from ``package.json``, such as ``@scope/name``.
    :param version: Node version of the package.
    :returns: The file name, such as ``@scope%2Fname@1.0.0.tgz``.
    """
    return f"{package_name.replace('/', '%2F')}@{version}.tgz"


class ReleaseIt(ExternalCommand):
    command: str = "npx release-it"

    base_args: tuple[str, ...] = ("--ci", "--no-git", "--no-github.release")

    dry_run: tuple[str, ...] = (
        "--dry-run",
        "--npm.skipChecks",
        "--release-version",
    )

    def _sanity_authenticated(self, index: str = "") -> str:
        """Check if we have an authentication on the npm registry.

        :param index: Registry URL to check. Empty checks the npm default.
        :returns: An error message, or an empty string.
        """
        error = ""
        args = ["whoami"]
        registry = explicit_registry(index)
        if registry:
            args.extend(["--registry", registry])
        result = self._run("npm", args)
        if result.returncode > 0:
            error = f"You are not authenticated to npm. {result.stderr}"
        return error

    def check_authentication(self, index: str = "") -> bool:
        """Check if we are authenticated on the npm registry.

        :param index: Registry URL to check. Empty checks the npm default.
        :returns: Whether npm has credentials for the registry.
        """
        error = self._sanity_authenticated(index)
        return not bool(error)

    def _package_name(self) -> str:
        """Return the name of the package in this folder."""
        data = json.loads((self.cwd / "package.json").read_text())
        return data.get("name", "")

    def _config(self, pack_folder: Path | None) -> dict:
        """Return the override configuration for this package.

        :param pack_folder: Folder for the tarball, when the package is published.
        :returns: The configuration, extending the package's own file if it has one.
        """
        return _overrides(release_it_config_file(self.cwd), pack_folder)

    def _release(self, config: Path, dry_run: bool, bump: bool, version: str) -> None:
        """Run release-it with the override configuration. It never publishes.

        :param config: Override configuration file.
        :param dry_run: Whether to run release-it without writing anything.
        :param bump: Whether release-it sets ``version``.
        :param version: Version to set, when ``bump`` is true.
        :raises RuntimeError: When release-it fails.
        """
        args = list(self.base_args)
        if dry_run:
            args.extend(list(self.dry_run))
        args.extend(["--config", shlex.quote(str(config))])
        if bump:
            args.extend([f"-i {version}"])
        else:
            args.extend(["--no-increment"])
        result = self._run(self.command, args)
        if result.returncode and bump:
            raise RuntimeError(f"NPM publish failed {result.stderr}")
        if result.returncode:
            raise RuntimeError(f"NPM publish failed {result.stderr}{RESTART_BY_HAND}")

    def _kept_folder(self) -> Path | None:
        """Return the ``repoplone`` folder inside the git directory of the package.

        Git gives the directory: in a worktree or a submodule ``.git`` is a file,
        not a folder. The folder lies in the git directory, outside the working
        tree, so it cannot be committed and does not make the tree dirty.

        :returns: The folder, or ``None`` when the package is not in a repository.
        """
        try:
            repo = Repo(self.cwd, search_parent_directories=True)
        except (InvalidGitRepositoryError, NoSuchPathError):
            return None
        return Path(repo.git.rev_parse("--absolute-git-dir")) / KEPT_FOLDER

    def _kept_tarball(self, version: str) -> Path | None:
        """Return the kept tarball of this package and version, when one exists.

        :param version: Node version of the package.
        :returns: The tarball, or ``None``.
        """
        folder = self._kept_folder()
        if folder is None:
            return None
        path = folder / kept_tarball_name(self._package_name(), version)
        return path if path.is_file() else None

    def _keep(self, tarball: Path, version: str) -> bool:
        """Move a packed tarball that npm did not publish into the kept folder.

        A failure for the same package and version replaces the file kept before.

        :param tarball: The packed tarball, in the temporary folder of the run.
        :param version: Node version of the package.
        :returns: Whether the tarball was kept.
        """
        folder = self._kept_folder()
        if folder is None:
            dutils.print(
                "The packed tarball is not kept: the package is not in a git"
                " repository. Publish the package by hand from its folder."
            )
            return False
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / kept_tarball_name(self._package_name(), version)
        if target.exists():
            target.unlink()
        shutil.move(str(tarball), str(target))
        dutils.print(
            f"The packed tarball is kept as {target.name} in the git directory of"
            " the repository. Restart the release from release_node to publish it."
        )
        return True

    def _npm_publish(self, tarball: Path, version: str, index: str) -> None:
        """Publish one tarball with npm, attached to the terminal.

        :param tarball: Tarball to publish.
        :param version: Node version of the package, which gives the dist-tag.
        :param index: Registry URL from ``repository.toml``. An empty index or the
            default npm registry leaves npm's configuration in charge.
        :raises RuntimeError: When npm fails, with its exit code.
        """
        args = ["publish", shlex.quote(str(tarball)), "--tag", dist_tag(version)]
        registry = explicit_registry(index)
        if registry:
            args.extend(["--registry", shlex.quote(registry)])
            scope = _scope(self._package_name())
            if scope:
                args.append(f"--{scope}:registry={shlex.quote(registry)}")
        code = self._run_attached("npm", args)
        if code:
            raise RuntimeError(f"npm publish failed with exit code {code}")

    def _publish_packed(self, tarball: Path, version: str, index: str) -> None:
        """Publish a tarball packed by this run, and keep it when npm does not.

        A failure, or an interruption at npm's login or one-time code prompt
        (Ctrl+C), keeps the tarball, so a restart publishes the same files.

        :param tarball: Tarball packed by this run.
        :param version: Node version of the package.
        :param index: Registry URL from ``repository.toml``.
        :raises RuntimeError: When npm fails.
        """
        try:
            self._npm_publish(tarball, version, index)
        except (RuntimeError, KeyboardInterrupt):
            self._keep(tarball, version)
            raise

    def _publish_kept(self, version: str, index: str) -> bool:
        """Publish the tarball kept by an earlier run, without release-it.

        Only a restart from ``release_node`` of a package already at the version
        reads it. The tarball is removed once npm published it; a failure keeps
        it for another restart.

        :param version: Node version of the package.
        :param index: Registry URL from ``repository.toml``.
        :returns: Whether a kept tarball was published.
        :raises RuntimeError: When npm fails.
        """
        tarball = self._kept_tarball(version)
        if tarball is None:
            return False
        self._npm_publish(tarball, version, index)
        tarball.unlink()
        dutils.print(f"The kept tarball {tarball.name} is published.")
        return True

    def run(
        self,
        dry_run: bool,
        publish: bool,
        version: str,
        bump: bool = True,
        index: str = "",
    ) -> bool:
        """Build the package, and publish it when asked.

        release-it sets the version, builds the changelog and runs the hooks; it
        never publishes. A published package is packed in a ``before:version:release``
        hook, and its tarball is then published with ``npm publish``. The
        temporary folder is removed in every case. A tarball that npm does not
        publish is kept in the git directory, for a restart from ``release_node``:
        a restart of a package already at the version publishes that tarball
        instead of running release-it.

        :param dry_run: Whether to run release-it without writing anything.
        :param publish: Whether to publish the package to ``index``.
        :param version: Version to set, when ``bump`` is true.
        :param bump: Whether release-it sets ``version``. A restart resumes a
            package already at that version, so it passes ``False``.
        :param index: Registry URL from ``repository.toml``. An explicit index is
            passed to npm as ``--registry``, and for a scoped package also as
            ``--@scope:registry``. It wins over the ``publishConfig`` registry of
            the package and over the registry that the npm configuration sets for
            its scope. An empty index, or the default npm registry, passes no
            registry: npm's own configuration decides.
        :returns: Whether the release succeeded.
        """
        if publish and not dry_run and not bump and self._publish_kept(version, index):
            return True
        pack = publish and not dry_run
        with tempfile.TemporaryDirectory(prefix="repoplone-") as name:
            folder = Path(name)
            config = folder / "release-it.json"
            config.write_text(json.dumps(self._config(folder if pack else None)))
            self._release(config, dry_run, bump, version)
            if pack:
                self._publish_packed(_single_tarball(folder), version, index)
        return True
