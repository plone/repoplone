---
myst:
  html_meta:
    "description": "The exit codes of repoplone commands, and the situations that produce each one."
    "property=og:description": "The exit codes of repoplone commands, and the situations that produce each one."
    "property=og:title": "Exit codes"
    "keywords": "Plone, repoplone, exit codes, errors, CI"
---

(reference-exit-codes)=

# Exit codes

This page lists the exit codes of repoplone commands.
repoplone exits with code 0 on success and 1 on failure.
A known error prints `Error: <message>` to the standard error.

(reference-exit-codes-zero)=

## Exit code 0

<!-- source: src/repoplone/cli.py, src/repoplone/utils/display.py, src/repoplone/commands/ -->

| Command | Situation |
|---|---|
| any | Success. |
| any | No `repository.toml` was found. The command prints `Did not find a repository.toml file.` |
| any | You answered no to a confirmation. |
| `release` | You answered no after a warning in the checks before the release. |
| `deps upgrade` | The app already uses the requested version. |
| `deps constraints` | The backend is not managed by uv. The command prints a message and changes nothing. |
| `publishing status` | Every package was checked, whatever its state, or no package has `mode = "trusted"`. |
| `publishing setup` | Every package is set up, or was already set up, or you answered no to the plan. Nothing is changed when you answer no. |
| `publishing latest` | Every package is already at its version, or a package is held back (the command prints the `--package` to use), or a moved tag is not visible on npm yet, or `--dry-run` was given, or you answered no. Nothing is changed when you answer no. |

```{important}
A missing `repository.toml` is not a failure.
In CI, check that the file exists before you rely on the exit code.
```

(reference-exit-codes-one)=

## Exit code 1

<!-- source: src/repoplone/commands/release.py, src/repoplone/commands/settings.py, src/repoplone/commands/changelog.py, src/repoplone/commands/listing.py, src/repoplone/commands/dependencies/__init__.py, src/repoplone/commands/publishing.py -->

| Command | Situation |
|---|---|
| any | `repository.toml` is not valid TOML, or its `[repository]` table has no `name`. |
| any | A `[[package]]` has no `changelog`, or `[repository.release]` is invalid. |
| any | The version file of `[repository]` does not exist. |
| any | The version of a package cannot be read, for example a Python package without a version. The message names the package. |
| `release` | PyPI or npm authentication is missing for a package with `mode = "local"`. |
| `release` | The repository changelog is missing, or has no `<!-- towncrier release notes start -->` line. |
| `release` | A tracked file has uncommitted changes, outside a dry run and a restart. |
| `release` | The current branch is behind or diverged from its upstream branch, outside a dry run and a restart. |
| `release` | `--start-step` names an unknown step. |
| `release` | The version is not valid, is not higher than the current one, or already exists as a tag. |
| `release` | `--start-step` skips `version`, and no version was given. |
| `release` | A step failed. The command prints `Release failed:` and the reason. |
| `release` | A user hook cannot be read or imported, or a `before` hook raises or returns a false value. The message names the file or the hook. See {ref}`reference-user-config-errors`. |
| `settings sanity-check` | A `local_step` entrypoint cannot be imported. |
| `settings sanity-check` | A `[[package]]` or `[[app]]` table has an unknown key, or a key that does not apply to its type. |
| `settings migrate` | The file cannot be migrated, already follows specification 2, or sets both a name and its deprecated name, such as `apps` and `components`. |
| `settings migrate --apps` | The file already declares apps, or `--path` was given too. |
| `settings init` | A `repository.toml` already exists in the folder. |
| `settings init` | One folder holds both a `pyproject.toml` and a `package.json`. |
| `changelog check` | An area has changes and no news fragment. |
| `changelog check` | The branch cannot be compared with the base, or both `--json` and `--github` were given. |
| `packages` | A filter or `--order` has a value it does not accept. |
| `packages --order dependencies` | Packages of the repository depend on each other in a cycle. The message names them. |
| `deps` | The app is unknown, has no base package, or the version is not valid for it. |
| `deps upgrade` | The base package is Plone and the version is a branch (`@<branch>`). Plone publishes no constraints for a branch. |
| `deps upgrade`, `deps sync` | The upgrade or `make <app>-install` failed. |
| `deps stamp-volto-version` | `mrs.developer.json` has no `@plone/volto` tag, or the package has no `package.json`. |
| `publishing status` | A `--package` name is unknown, disabled, or not `mode = "trusted"`. The message lists the known packages or names the mode to set. |
| `publishing status` | `--repository`, `--workflow` or the origin remote is not usable. The message names `--repository` when that helps. |
| `publishing status` | A registry could not be read, so a package is in the `error` state. The output still lists every package. |
| `publishing setup` | A `--package` name, a `--family` value, a `--workflow`, or the origin remote is not usable. The message says what to change. |
| `publishing setup` | There is no terminal to ask the confirmation, and `--yes` was not given. Nothing is changed. |
| `publishing setup` | A package failed: npm refused the placeholder or the publisher, npm did not serve the first version in time, or a registry could not be read. The output still lists every package. |
| `publishing latest` | A `--package` name is unknown, disabled, a Python package, or has `mode = "none"`. The message says why. |
| `publishing latest` | There is no terminal to ask the confirmation, and `--yes` was not given. Nothing is changed. |
| `publishing latest` | A package failed: its version is not on npm, npm refused the write, npm gave no answer and the tag did not move, or a registry could not be read. The output still lists every package. |

```{seealso}
- {doc}`cli`, for every command and option.
- {doc}`/how-to/check-news-in-ci`, which relies on the exit code of `changelog check`.
```
