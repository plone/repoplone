from .base import ExternalCommand


class ReleaseIt(ExternalCommand):
    command: str = "npx release-it"

    base_args: tuple[str, ...] = ("--ci", "--no-git", "--no-github.release")

    dry_run: tuple[str, ...] = (
        "--dry-run",
        "--npm.skipChecks",
        "--release-version",
    )
    publish_args: tuple[str, ...] = ("--plonePrePublish.publish",)

    def _sanity_authenticated(self, index: str = "") -> str:
        """Check if we have an authentication on the npm registry.

        :param index: Registry URL to check. Empty checks the npm default.
        :returns: An error message, or an empty string.
        """
        error = ""
        args = ["whoami"]
        if index:
            args.extend(["--registry", index])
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

    def run(
        self,
        dry_run: bool,
        publish: bool,
        version: str,
        bump: bool = True,
        index: str = "",
    ) -> bool:
        """Build the package.

        :param dry_run: Whether to run release-it without writing anything.
        :param publish: Whether release-it publishes the package.
        :param version: Version to set, when ``bump`` is true.
        :param bump: Whether release-it sets ``version``. A restart resumes a
            package already at that version, so it passes ``False``.
        :param index: Registry URL to publish to. It reaches npm through
            ``npm_config_registry``, which the package's own ``publishConfig``
            registry, when it sets one, still overrides.
        :returns: Whether release-it succeeded.
        """
        args = list(self.base_args)
        if dry_run:
            args.extend(list(self.dry_run))
        if publish:
            args.extend(list(self.publish_args))

        if bump:
            args.extend([f"-i {version}"])
        else:
            args.extend(["--no-increment"])

        env = {"npm_config_registry": index} if index else None
        result = self._run(self.command, args, env=env)
        if result.returncode:
            raise RuntimeError(f"NPM publish failed {result.stderr}")
        return True
