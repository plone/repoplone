---
myst:
  html_meta:
    "description": "Find the cause and the fix of a repoplone message or failure: repository.toml problems, release refusals and failures, dependency upgrades, and steps of your own."
    "property=og:description": "Find the cause and the fix of a repoplone message or failure: repository.toml problems, release refusals and failures, dependency upgrades, and steps of your own."
    "property=og:title": "Troubleshoot"
    "keywords": "Plone, repoplone, troubleshoot, error, release failed, repository.toml, warning"
---

(how-to-troubleshoot)=

# Troubleshoot

This guide goes from a message or a symptom to its cause and its fix.
Find the message you see, then follow the fix.

<!-- check: start -->

(how-to-troubleshoot-settings)=

## `repository.toml`

(how-to-troubleshoot-not-found)=

### Did not find a `repository.toml` file

<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; mkdir -p empty; cd empty; repoplone versions current -->
```text
Did not find a repository.toml file.
```

repoplone looks for the file in the current folder and its parents.
The command exits with code 0.
A CI step that runs it does not fail.

Run repoplone from inside the repository.
In CI, check the working directory of the step.

(how-to-troubleshoot-error)=

### Error when the file loads

```text
Error: <reason>
```

The file is present but cannot be loaded, for instance because of a TOML syntax error or a missing required key.
The command exits with code 1.

Fix the key that the reason names.
Then run `repoplone settings sanity-check` to check the whole file.

(how-to-troubleshoot-unknown-key)=

### Unknown key warning

<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo unknown-key fake-multi-package; repoplone settings migrate > /dev/null 2>&1; python3 -c "import pathlib; p = pathlib.Path('repository.toml'); p.write_text(p.read_text().replace('towncrier.settings', 'towncrer.settings', 1))"; repoplone settings dump > /dev/null -->
```text
╭─ Warnings ──────────────────────────────────────────────────────────────────────╮
│ - [[package]] #1 (acme.core): unknown key 'towncrer'. Did you mean 'towncrier'? │
╰─────────────────────────────────────────────────────────────────────────────────╯
```

A `[[package]]` or `[[app]]` table has a key that specification 2 does not know, or that does not apply to its type.
The command goes on, and the key has no effect.

Rename or remove the key.
{ref}`reference-settings-file-checks` describes these checks.

(how-to-troubleshoot-deprecated)=

### Deprecated setting warning

<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo deprecated fake-project; repoplone versions current > /dev/null -->
```text
╭─ Warnings ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╮
│ - Setting repository.managed_by_uv is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.    │
│ - Setting backend.path is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.                │
│ - Setting frontend.path is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.               │
│ - Setting repository.compose as `str` is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file. │
╰─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
```

The file follows specification 1.
The warning names a setting that specification 2 drops.

Migrate the file with {doc}`migrate-from-1x`, or ignore the warning until you do.

(how-to-troubleshoot-no-packages)=

### Commands find no packages after a migration

The file follows specification 2, but a `Makefile` target or a workflow gets empty package names, or nothing to release.

The caller runs repoplone 1, for instance through `uvx repoplone` without a version.
repoplone 1 reads a specification 2 file without an error, but finds no packages in it.

Pin repoplone 2 in every call, as {ref}`how-to-migrate-from-1x-pin` shows.

(how-to-troubleshoot-release)=

## Release

(how-to-troubleshoot-uncommitted)=

### Uncommitted changes

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo uncommitted; printf '1.0.0\n\n' > version.txt; yes | COLUMNS=80 repoplone release minor -->
```text
Errors:
- These files have uncommitted changes: version.txt. Commit or stash them before
releasing: the release commit includes every tracked change.
```

The release commit includes every tracked file with changes.
repoplone refuses to start.

Commit or stash the changes, then run the release again.

(how-to-troubleshoot-marker)=

### No release notes line in the changelog

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo marker fake-project; printf '# Changelog\n' > CHANGELOG.md; git commit -q -am 'No marker'; yes | COLUMNS=80 repoplone release minor -->
```text
Errors:
- The repository changelog CHANGELOG.md has no '<!-- towncrier release notes
start -->' line. Add it where new releases go.
```

repoplone writes new entries of the repository changelog after that line.

Add `<!-- towncrier release notes start -->` to the changelog, above the newest entry, and commit it.

(how-to-troubleshoot-uv)=

### uv is too old

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo old-uv true; mkdir -p ~/fakebin; printf '#!/bin/sh\nif [ "$1" = --version ]; then echo "uv 0.8.0"; else exec %s "$@"; fi\n' "$(command -v uv)" > ~/fakebin/uv; chmod +x ~/fakebin/uv; yes | PATH=~/fakebin:$PATH repoplone release minor -->
```text
UV 0.8.15 or higher is required to build Python packages.
```

The release publishes a Python package, and the installed uv is older than 0.8.15.

Upgrade uv.

(how-to-troubleshoot-post)=

### Post release with Node packages

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo post fake-project; yes | COLUMNS=80 repoplone release --dry-run post -->
```text
Cannot release a post release with Node packages: a post release has no semantic
version form, and the Node packages cannot take it.
```

A version such as `1.0.0.post1` has no form that npm accepts.

Use another bump keyword, such as `patch`.

(how-to-troubleshoot-failed)=

### Release failed

```text
Release failed: <reason>
```

A step failed, and the release stopped with exit code 1.
What to do depends on the step, and on whether a package reached PyPI or npm.

Follow {ref}`how-to-release-restart`.

(how-to-troubleshoot-restart)=

### A restart fails on the changelog

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo restart true; export UV_PUBLISH_TOKEN=pypi-fake UV_PUBLISH_URL=http://127.0.0.1:9/legacy/; yes | repoplone release minor > /dev/null 2>&1; printf '__version__ = "1.0.0"\n' > src/hello_plone/__init__.py; yes | repoplone release --start-step release_python 1.1.0 -->
```text
ValueError: It seems you've already produced newsfiles for this version?
```

The release was restarted with `--start-step release_python`, and the package does not declare the new version.
The restart sets the version and builds the changelog, but the changelog already has the entry of the release.

A restart from `release_python` resumes a package that already declares the new version.
It builds and uploads that package without setting the version or building the changelog again.
Here the package declares the old version.
The restart then runs its changelog step again.
Set the version of the package to the new one, then restart from `release_python`.
The restart then uploads the package without building the changelog again.

(how-to-troubleshoot-skipped-upload)=

### A release stops because uv skipped a file

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo dotted true; python3 -c "import pathlib; p = pathlib.Path('pyproject.toml'); p.write_text(p.read_text().replace('name = \"hello-plone\"', 'name = \"hello.plone\"') + '\\n[tool.hatch.build]\\nstrict-naming = false\\n'); r = pathlib.Path('repository.toml'); r.write_text(r.read_text().replace('name = \"hello-plone\"\\npath', 'name = \"hello.plone\"\\npath'))"; git commit -q -am 'Dotted name'; yes | UV_PUBLISH_TOKEN=pypi-fake UV_PUBLISH_URL=http://127.0.0.1:9/legacy/ repoplone release minor -->
```text
Release failed: UV publish skipped 2 file(s), so they did not reach the registry: `hello.plone-1.1.0-py3-none-any.whl` has a non-normalized filename (expected `hello_plone-1.1.0-py3-none-any.whl`),
skipping; `hello.plone-1.1.0.tar.gz` has a non-normalized filename (expected `hello_plone-1.1.0.tar.gz`), skipping
```

uv skips the files whose name is not normalized, such as `hello.plone-1.1.0-py3-none-any.whl`.
It still exits with code 0.
repoplone reads its output to find the skipped file.
It only sees the files uv reports as skipped.
It does not compare the uploaded files with the files in `dist/`.
A package with a dot in its name builds such files when its `pyproject.toml` sets `strict-naming = false` under `[tool.hatch.build]`.

The release stops at the `release_python` step with exit code 1.
It stops before the `git` step.
Nothing is committed or tagged.

Set `strict-naming = true`, or remove the line, then build the package again.

<!-- check: run python3 -c "import pathlib; p = pathlib.Path('pyproject.toml'); p.write_text(p.read_text().replace('strict-naming = false', 'strict-naming = true'))"; rm -rf dist; uv build -q; ls dist -->
```text
hello_plone-1.1.0-py3-none-any.whl
hello_plone-1.1.0.tar.gz
```

Then restart the release from `release_python`.
The restart uploads the rebuilt files, and the release goes on from there.

<!-- check: skip -->
```shell
uvx repoplone@{{ repoplone_version }} release --start-step release_python 1.1.0
```

(how-to-troubleshoot-push)=

### The release stops when the remote has no tag

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo push; printf '#!/bin/sh\nexit 1\n' > ../push.git/hooks/pre-receive; chmod +x ../push.git/hooks/pre-receive; yes | repoplone release minor -->
```text
Release failed: Push to origin failed
```

The remote rejected the push.
The `git` step failed, and the release stopped with exit code 1.
The release commit and its tag exist only in your clone.

Push them yourself, as {ref}`how-to-release-restart-push` shows.

(how-to-troubleshoot-github-release)=

### No GitHub release

```text
Release failed: Release 1.1.0 failed to be created (<status> <message>)
```

GitHub refused the release.
The `gh_release` step failed, and the release exited with code 1.
The tag is already on `origin`.

Create the GitHub release yourself, as {ref}`how-to-release-restart-github` shows.

(how-to-troubleshoot-publishing)=

## Trusted publishing

(how-to-troubleshoot-expired)=

### The npm publisher expired

npm expires a trusted publisher that does not publish successfully within two days of its creation.
`repoplone publishing setup` recreates a publisher that npm marks as expired.
It leaves a publisher that does not say so, and reports `already registered`.

Run `repoplone publishing setup --replace` when that publisher is older than two days.
Then release soon after the command, as {ref}`how-to-authenticate-setup` shows.

(how-to-troubleshoot-npm-refused)=

### npm refuses to add the publisher

```text
@acme/volto-theme (npm): failed. Adding the trusted publisher to @acme/volto-theme failed: status 400 ... Run the command with --replace to replace the publishers that are listed.
```

npm answers with its own message.
The npm documentation gives two different limits on the number of publishers per package, so the refusal depends on the limit that applies.
Run the command with `--replace`.
It adds the publisher first where npm accepts it, and otherwise removes the listed publishers before it adds the new one.
When the new publisher is still refused, the message names the publisher that was removed.

(how-to-troubleshoot-placeholder)=

### A placeholder does not appear on npm

```text
@acme/volto-theme (npm): failed. npm did not serve the first version in time. Nothing is lost: run the command again later. If npm asks you to approve the package first, approve it on npmjs.com.
```

npm scans a new package before it serves it, which takes about five minutes and sometimes more.
npm may also wait for an approval on npmjs.com before it processes the first version.
The command then lists the package as `0.0.0-stage` and does not publish the placeholder again.
Approve the package on npmjs.com if npm asks for it, and run the command again.

(how-to-troubleshoot-latest)=

### npm install gives the placeholder

Running `npm install @acme/volto-theme` works, but it installs a package at version `0.0.0` with an empty README.
The `latest` tag still points at the placeholder that `repoplone publishing setup` published.
The first release was a prerelease, such as `1.0.0-beta.1`, and npm published it under its own tag.

To check the tags of the package, run `npm view @acme/volto-theme dist-tags`.

Run `repoplone publishing latest` to point `latest` at the version in the repository.
If the command holds the package back, read the reason in its plan, and name the package with `--package` only when you want that version to be `latest`.
See {ref}`how-to-publish-several-packages-latest`.

(how-to-troubleshoot-deps)=

## Dependencies

(how-to-troubleshoot-semver)=

### A Python-style version for a Node app

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo semver fake-project; repoplone deps upgrade frontend 19.0.0a7 -->
```text
Error: 19.0.0a7 is not a valid semantic version. Did you mean 19.0.0-alpha.7?
```

Volto and Aurora versions follow semantic versioning.

Give the version the message suggests.

(how-to-troubleshoot-make)=

### No rule to make the install target

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo make fake-project; repoplone deps sync frontend -->
```text
 - Error running 'make frontend-install': There was an error while running make: make: *** No rule to make target 'frontend-install'.  Stop.
```

`deps upgrade` and `deps sync` run `make <app>-install` at the root of the repository.
The `Makefile` has no such target, or there is no `Makefile`.
`deps upgrade` has already changed the pin.

Add the target, as {ref}`reference-requirements-makefile` describes, then run `repoplone deps sync <app>`.

(how-to-troubleshoot-local-step)=

## Steps of your own

(how-to-troubleshoot-module)=

### A step cannot import a module

<!-- check: exit 1 -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo module; mkdir -p scripts; touch scripts/__init__.py; printf 'import my_project\n' > scripts/release.py; python3 -c "import pathlib; p = pathlib.Path('repository.toml'); p.write_text(p.read_text().replace('\"git\", \"bye\"]', '\"git\", \"notify\", \"bye\"]\\n\\n[repository.release.registry.notify]\\nfunction = \"local_step\"\\nargs = { entrypoint = \"scripts.release:notify\" }'))"; repoplone settings sanity-check -->
```text
Settings sanity check failed:
  - step 'notify': ModuleNotFoundError: No module named 'my_project'
```

repoplone imports the step in its own environment.
Under `uvx`, that environment does not hold the project's packages.

Install the package next to repoplone with `--with-editable`, as {doc}`customize-the-release` shows.

<!-- check: stop -->

```{seealso}
- {doc}`/reference/exit-codes`, for what each exit code means.
- {doc}`/reference/requirements`, for the tools each command needs.
```
