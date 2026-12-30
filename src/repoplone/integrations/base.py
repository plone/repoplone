from pathlib import Path

import os
import subprocess


class ExternalCommand:
    command: str
    cwd: Path

    def __init__(self, cwd: Path | None = None):
        if cwd is None:
            cwd = Path.cwd()
        self.cwd = cwd

    def _run(self, command: str, args: list[str], env: dict[str, str] | None = None):
        """Run a command in the working folder, with extra environment variables.

        :param command: Executable to run.
        :param args: Its arguments.
        :param env: Variables added to the environment of the command.
        :returns: The completed process.
        """
        cmd = [command, *args]
        process_env = {**os.environ, **env} if env else None
        result = subprocess.run(  # noQA: S602
            " ".join(cmd),
            capture_output=True,
            text=True,
            shell=True,
            cwd=self.cwd,
            env=process_env,
        )
        return result

    def _run_attached(self, command: str, args: list[str]) -> int:
        """Run a command attached to the terminal, so it can prompt or open a browser.

        Standard input, output and error are inherited, not captured, so the
        output is not returned: only the exit code.

        :param command: Executable to run.
        :param args: Its arguments.
        :returns: The exit code of the command.
        """
        cmd = [command, *args]
        result = subprocess.run(  # noQA: S602
            " ".join(cmd),
            shell=True,
            cwd=self.cwd,
        )
        return result.returncode

    def _check_exists(self) -> str:
        """Check if command exists."""
        result = self._run(self.command, ["--version"])
        error = f"Command {self.command} not found" if result.returncode else ""
        return error

    def sanity(self) -> bool:
        """Run sanity checks."""
        errors: list[str] = []
        if self._check_exists():
            raise RuntimeError(f"Command not found: {self.command}")
        # Run all _sanity_ methods
        methods = [m for m in self.__dir__() if m.startswith("_sanity_")]
        for name in methods:
            method = getattr(self, name)
            error = method()
            if error:
                errors.append(error)
        if errors:
            raise RuntimeError(f"Sanity checks failed: {errors}")
        return True
