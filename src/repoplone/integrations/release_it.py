from .base import ExternalCommand
from pathlib import Path

import json
import shlex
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
        if result.returncode:
            raise RuntimeError(f"NPM publish failed {result.stderr}")

    def _publish(self, folder: Path, version: str, index: str) -> None:
        """Publish the packed tarball with npm, attached to the terminal.

        :param folder: Folder that holds the tarball.
        :param version: Node version of the package, which gives the dist-tag.
        :param index: Registry URL from ``repository.toml``. An empty index or the
            default npm registry leaves npm's configuration in charge.
        :raises RuntimeError: When npm fails, with its exit code.
        """
        tarball = _single_tarball(folder)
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
        temporary folder is removed in every case.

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
        pack = publish and not dry_run
        with tempfile.TemporaryDirectory(prefix="repoplone-") as name:
            folder = Path(name)
            config = folder / "release-it.json"
            config.write_text(json.dumps(self._config(folder if pack else None)))
            self._release(config, dry_run, bump, version)
            if pack:
                self._publish(folder, version, index)
        return True
