# Changes

<!-- towncrier release notes start -->

## 2.0.0b1 (2026-12-30)


### Breaking changes:

- A `local_step` that imports `requests` fails with `ModuleNotFoundError` under `uvx`, because repoplone no longer installs `requests`. Pass it with `uvx --with requests repoplone release`, or run repoplone in the project's environment with `uv run repoplone release`. The variables `REQUESTS_CA_BUNDLE` and `CURL_CA_BUNDLE` no longer set the certificate authorities: use `SSL_CERT_FILE` or `SSL_CERT_DIR` instead. @ericof [#200](https://github.com/plone/repoplone/issues/200)


### Feature

- A release step can read the changelog entry of the release and the released packages from `state`: `state.changelog` and `state.packages`, with the version, the changelog entry and whether each package was published. A local step that runs after `gh_release` can keep the release note this way. @ericof [#196](https://github.com/plone/repoplone/issues/196)
- A user configuration file can name hooks that run before and after a release, in every repository you release: `before` hooks stop the release when they fail, and `after` hooks run once the steps have finished, with the release entry and the released packages in `state`. Use `--no-user-hooks` to skip them. @ericof [#197](https://github.com/plone/repoplone/issues/197)
- `repoplone publishing setup` registers the release workflow as the trusted publisher of each package with `mode = "trusted"`: on npm, after a placeholder release for a new package; on PyPI, it prints the values to enter. It shows the plan first and asks before it changes anything. @ericof [#201](https://github.com/plone/repoplone/issues/201)
- `repoplone publishing status` shows which trusted packages have a release from the workflow you trust, read from the public data of npm and PyPI, without a login. @ericof [#201](https://github.com/plone/repoplone/issues/201)
- `repoplone publishing latest` points the `latest` tag of each npm package at its version in the repository, after a prerelease has left `latest` on the placeholder. It shows the plan first, asks before it changes anything, and logs in through the browser only when a tag has to move. @ericof [#201](https://github.com/plone/repoplone/issues/201)


### Bugfix

- The release of a Node package with `mode = "local"` no longer publishes it through release-it. repoplone packs the tarball and publishes it with `npm publish`, attached to the terminal, so npm can ask for a one-time code or open a browser for a web login, as it does when run by hand. @ericof [#59](https://github.com/plone/repoplone/issues/59)
- The GitHub release of a repository whose changelog is owned by a package at the root has the changelog entry as its notes, not only the version heading. @ericof [#187](https://github.com/plone/repoplone/issues/187)
- With `version_format = "calver"`, a current version that is not `YYYYMMDD.N` now stops `versions next` and `release` with an error that names the version file, instead of a traceback or a generic step failure, and `1.0` no longer becomes today's date. @ericof [#188](https://github.com/plone/repoplone/issues/188)
- The GitHub release of a repository whose changelog is owned by a package at the root gets the changelog entry as its notes whatever heading the package's towncrier configuration writes, not only `## {version}`. @ericof [#193](https://github.com/plone/repoplone/issues/193)
- The `index` of a Node package set in `repository.toml` reaches npm on the command line as `--registry`, so the release uploads to that index instead of the npm registry. Without an index, npm's own configuration decides the registry, as before. @ericof [#198](https://github.com/plone/repoplone/issues/198)
- The release of a Node package with `mode = "local"` works with release-it 21: its settings go in a temporary configuration file that extends the package's own, instead of a command line option that release-it 21 rejects. @ericof [#199](https://github.com/plone/repoplone/issues/199)
- Declining a question of the release, after the changelog, at the version or at the final question, exits with code 0 and no longer prints `Release failed: 0`. @ericof [#206](https://github.com/plone/repoplone/issues/206)
- A restart from `release_node` publishes the tarball that the failed run packed, instead of running release-it again, which failed on the changelog of the version. When `npm publish` fails, the tarball is kept in the git directory of the repository until npm publishes it. @ericof [#207](https://github.com/plone/repoplone/issues/207)


### Internal

- The CI lint job now fails on every ruff violation, including the ones ruff cannot fix, by running `ruff check --no-fix` instead of `ruff check --diff`. @ericof [#184](https://github.com/plone/repoplone/issues/184)
- repoplone uses `httpx` instead of `requests` for every HTTP call, and `requests` and its type stubs are no longer dependencies. Redirects are followed in every call, and the GitHub API calls of `release` wait up to 60 seconds per request. @ericof [#200](https://github.com/plone/repoplone/issues/200)
- The documentation link check runs once a week, and by hand, instead of on every pull request. @ericof [#210](https://github.com/plone/repoplone/issues/210)


### Documentation

- Documents trusted publishing for a repository with several packages: one publish job, one approval of the release environment, and the workflow of plone/form-block. @ericof [#189](https://github.com/plone/repoplone/issues/189)

## 2.0.0a5 (2026-12-16)


### Feature

- Two composite GitHub Actions replace the steps that workflows copied to read repoplone's settings: `plone/repoplone/actions/settings` gives the apps, packages and image name prefix as step outputs and can run `dorny/paths-filter` with one filter per app, and `plone/repoplone/actions/packages` lists the packages to publish as JSON lists, all of them, the Python ones and the Node ones. Each runs the repoplone version of the tag it is called at, such as `@2.0.0a5`. `repoplone packages --order dependencies` lists each package after the packages of the repository it depends on: the dependencies of a `pyproject.toml`, and the `dependencies` and `peerDependencies` of a `package.json`. That is the order to publish them in. Packages with no dependency between them keep their document order, and a dependency cycle is an error that names the packages in it. The default, `--order document`, keeps the order of `repository.toml`. `repoplone settings github-outputs` adds `apps-by-name`, the apps keyed by name, so a workflow reads one app's versions without knowing its position. @ericof [#173](https://github.com/plone/repoplone/issues/173)
- `repoplone release` fetches the upstream of the current branch and compares it with the branch before it starts. A branch behind or diverged from its upstream stops the release, and a branch ahead of it, or without an upstream, gives a warning that the confirmation prompt follows. @ericof [#178](https://github.com/plone/repoplone/issues/178)


### Internal

- Enforce import order in lint and CI, and sort the imports of three test files. @ericof [#179](https://github.com/plone/repoplone/issues/179)

## 2.0.0a4 (2026-12-13)


### Feature

- Components are now called apps. A `repository.toml` declares them with `[[app]]` tables, and each package lists its apps with `apps`. `repoplone components` becomes `repoplone apps`, `--component` becomes `--app`, and `settings migrate --components` becomes `--apps`. The old names keep working until repoplone 2.0 is released: `[[component]]` and `components` load with a deprecation warning, the old command and options stay as aliases, and every output that says `apps` also says `components`, with the same value: the `components` output of `settings github-outputs`, and the `components` key of `settings dump` and of each package in `repoplone packages --json`, `settings dump` and the `packages` output. `repoplone settings migrate` renames the old keys in place and keeps their comments. A file that uses both an old and a new name does not load. @ericof [#174](https://github.com/plone/repoplone/issues/174)
- `repository.toml` takes listing metadata for a service that builds add-on listings: `description`, `documentation_url` and `keywords` in `[repository]`, and `description`, `documentation_url`, `issues_url`, `keywords` and `[[package.media]]` images and videos in each `[[package]]`. All keys are optional. The new `repoplone metadata` command prints the metadata of the repository and of each package as JSON, with the fallbacks resolved: a key the package leaves out comes from its `pyproject.toml` or `package.json`, then from `[repository]`. @ericof [#175](https://github.com/plone/repoplone/issues/175)


### Internal

- Added the listing metadata to repoplone's own `repository.toml`: `description`, `documentation_url` and `keywords` in the `[repository]` table. @ericof 


### Tests

- Require `pytest-jsonschema` 1.4.0, whose specification 2 schema describes `[[app]]` tables and the listing metadata, and ship the same schema with repoplone. @ericof 

## 2.0.0a3 (2026-12-04)


### Feature

- RepoPlone supports Python 3.15. The package classifiers and the CI test matrix include it, and the older versions stay supported. @ericof [#99](https://github.com/plone/repoplone/issues/99)
- A `[package.publishing]` table with `index` names the registry a package is published to, such as TestPyPI. With `local`, repoplone uploads to that index, checks the authentication against it, and checks the existing versions where it can read them: PyPI and TestPyPI. @ericof [#145](https://github.com/plone/repoplone/issues/145)
- Add `repoplone settings init`, which writes a first specification 2 `repository.toml` from the Python and Node packages found in the repository. @ericof [#147](https://github.com/plone/repoplone/issues/147)
- A `[package.publishing]` table with a `mode` replaces `publish` on a package: `local` uploads the package, `trusted` leaves the upload to a CI workflow, and `none` never publishes it. `publish` still works, with a deprecation warning. `repoplone settings migrate` rewrites it, `settings init` writes `mode = "none"` for each package, and `settings dump` and `settings github-outputs` show the mode and index of each package. @ericof [#164](https://github.com/plone/repoplone/issues/164)
- `repoplone packages` and `repoplone components` list the packages and components, filtered by type, family, component or publishing mode. They print a table, or a compact JSON list with `--json` for a workflow. Each package carries its workspace component and a slug usable as an artifact name. @ericof [#165](https://github.com/plone/repoplone/issues/165)


### Bugfix

- `repoplone deps constraints`, and `repoplone deps upgrade` for a Python component, keep the comments in `pyproject.toml` on the dependencies, constraints and classifiers they update instead of dropping them. @ericof [#91](https://github.com/plone/repoplone/issues/91)
- `deps check` and `deps upgrade` find the latest Plone release on `dist.plone.org` instead of PyPI, so a release that only updates other packages, such as 6.2.2.1, is no longer missed. PyPI is the fallback when `dist.plone.org` cannot be read or lists no final release. @ericof [#94](https://github.com/plone/repoplone/issues/94)
- A `repository.toml` that cannot be loaded no longer prints `Did not find a repository.toml file.` with exit code 0. A missing file keeps that message. Any other load error prints `Error: <reason>` and exits with code 1, and names the package when a package's version cannot be read. `repoplone <command> --help` works in a folder without a file. @ericof [#123](https://github.com/plone/repoplone/issues/123)
- A `[repository]` table without `changelog` or `version` no longer fails with a traceback. Both fall back to `CHANGELOG.md` and `version.txt`, as the documentation describes. A `[[package]]` without a `changelog` is reported as an error that names the package. @ericof [#124](https://github.com/plone/repoplone/issues/124)
- An invalid `[repository.release]` table in `repository.toml` prints `Error: <message>` and exits with code 1, instead of a traceback. The same applies when the error is found while the settings load. @ericof [#125](https://github.com/plone/repoplone/issues/125)
- A spec 2 `repository.toml` is checked against the specification 2 JSON Schema when it loads. A `[[package]]` or `[[component]]` key that repoplone does not know, or that does not apply to the type of the package, such as `plone_versions` on a `node-volto` package, prints a warning that names the table and the key. Loading still succeeds. `repoplone settings sanity-check` reports the same problems as errors and exits with code 1. @ericof [#126](https://github.com/plone/repoplone/issues/126)
- A specification 1 `repository.toml` that sets `repository.managed_by_uv`, `backend.path`, `frontend.path` or a string `repository.compose` now prints a warning that points to `repoplone settings migrate`. Before, Python hid these deprecation warnings, so the file loaded without a word about the keys it no longer supports. @ericof [#127](https://github.com/plone/repoplone/issues/127)
- `repoplone release` no longer fails at the GitHub release step when `origin` is not a GitHub repository, after the release was already tagged and pushed. The step now skips with a message, as the preflight warning announced. @ericof [#128](https://github.com/plone/repoplone/issues/128)
- `repoplone release` now refuses to start when the repository changelog is missing or has no `<!-- towncrier release notes start -->` line. Before, the release reported the changelog as updated, left it unchanged, and deleted the news fragments of the lost entry. @ericof [#129](https://github.com/plone/repoplone/issues/129)
- The `changelog` step of `repoplone release` names the draft after the version its bump keyword resolves to, such as `1.1.0` for `minor`, instead of printing the keyword as the version. When no version can be computed yet, the draft names the current version. @ericof [#130](https://github.com/plone/repoplone/issues/130)
- `repoplone release` refuses a post release, such as `1.0.0.post1`, when the repository has an enabled Node package. The check runs before anything is written, because a Node package cannot take a post release and would otherwise publish a version it already has. `repoplone versions next` shows the frontend version of a post release as not available. @ericof [#131](https://github.com/plone/repoplone/issues/131)
- A dry run of `repoplone release` no longer compiles the `.po` files of each Python package into `.mo` files. @ericof [#132](https://github.com/plone/repoplone/issues/132)
- `repoplone release` now refuses to start while a tracked file has uncommitted changes, because the release commit includes every tracked change. A dry run and a restart with `--start-step` only warn and list the files. @ericof [#133](https://github.com/plone/repoplone/issues/133)
- A release now updates the version in compose files only in the tags of the repository's own images, the `image:` lines that contain `container_images_prefix`, either as a plain tag or as a variable default such as `${VERSION:-1.0.0}`. Other images and other mentions of the version keep their values. @ericof [#134](https://github.com/plone/repoplone/issues/134)
- Fix two messages printed by `repoplone`: the notice about a missing `GITHUB_TOKEN` in the release was missing a space, and the `make` error in `repoplone deps` was missing its closing quote. @ericof [#135](https://github.com/plone/repoplone/issues/135)
- `repoplone release` checks that uv is at least version 0.8.15 before it builds or publishes a Python package, and reports an older uv during the preflight check. The check existed but only an unused code path ran it, so an older uv failed later with a less helpful error. @ericof [#136](https://github.com/plone/repoplone/issues/136)
- `repoplone deps upgrade backend @<branch>` refuses a branch for Plone, with an error and exit code 1, because Plone publishes its constraints for release versions only. Base packages with uv constraints keep their branch support. @ericof [#137](https://github.com/plone/repoplone/issues/137)
- The help of `repoplone`, `release`, and `deps` describes each argument and option instead of asking a question, and no longer cuts the description of the `deps upgrade` version short. @ericof [#143](https://github.com/plone/repoplone/issues/143)
- `repoplone release` checks `GITHUB_TOKEN` and the GitHub origin only when the `gh_release` step runs. A repository whose steps leave that step out no longer gets the warning and its confirmation prompt. @ericof [#144](https://github.com/plone/repoplone/issues/144)
- A restart from `release_python` resumes a package that already has the new version. It builds and uploads the package without setting its version or building its changelog again. @ericof [#149](https://github.com/plone/repoplone/issues/149)
- A push that `origin` rejects fails the `git` step, and a GitHub release that GitHub refuses fails the `gh_release` step. Both end with `Release failed:` and exit code 1. @ericof [#150](https://github.com/plone/repoplone/issues/150)
- A restart takes the version before the release from the latest version tag, so the compose files and the closing message get the right versions. A rerun of the `repository` step does not write the changelog entry a second time. @ericof [#151](https://github.com/plone/repoplone/issues/151)
- The `release_python` step fails when `uv publish` skips a file, and shows the warning of uv, instead of reporting the package as released. @ericof [#154](https://github.com/plone/repoplone/issues/154)
- Package sections in a changelog entry are separated by one blank line, not four. @ericof [#155](https://github.com/plone/repoplone/issues/155)
- `repoplone deps upgrade backend <version>` no longer adds trove classifiers that do not match the project. It drops the Python classifiers below the `requires-python` floor, sets `Framework :: Plone` to the `major.minor` of the Plone version the upgrade pins, and adds no classifier to a project that has none. @ericof [#156](https://github.com/plone/repoplone/issues/156)
- `repoplone deps upgrade frontend` keeps the final newline of `mrs.developer.json` when it rewrites the file, as it does for `package.json`. @ericof [#157](https://github.com/plone/repoplone/issues/157)
- A restart from the `gh_release` step creates the GitHub release with the changelog entry of the version as its body, instead of an empty one. The release targets the branch the release runs on, instead of `main`. @ericof [#166](https://github.com/plone/repoplone/issues/166)
- A restart from the `release_node` step publishes a Node package whose version and changelog are already set, as `release_python` does for Python packages. It no longer sets the version and builds the changelog a second time. @ericof [#167](https://github.com/plone/repoplone/issues/167)
- The packages that `repoplone settings github-outputs` prints no longer carry `publish`, which read `false` next to `mode = "trusted"`. Read `mode` instead. @ericof 
- Warnings about `repository.toml` print in one box after the output of the command, help included, instead of as Python warnings with a source line. @ericof 
- `repoplone settings migrate` moves the comments above `publish` into the `[package.publishing]` table that replaces it, and keeps a blank line before the next `[[package]]`. @ericof 


### Documentation

- Add a documentation site at https://plone.github.io/repoplone/, built with Sphinx and organized by Diátaxis: why RepoPlone exists, a first-release tutorial, how-to guides, and a reference for every command, `repository.toml` key, and release step. The command line reference is generated from the code and checked in CI. The README is now a short front page that links to it. @ericof [#64](https://github.com/plone/repoplone/issues/64)
- Rewrite the documentation for RepoPlone 2: a get-started section with a path per kind of repository, three new tutorials for a project with a backend and a frontend, a troubleshooting guide, recovery steps for each way a release can fail, a guide to choosing a `repository.toml`, a requirements page, and a migration guide that lists every change since RepoPlone 1. Commands on the site pin the documented version, and `make docs-check` runs the commands of the pages and compares their output in CI. @ericof [#143](https://github.com/plone/repoplone/issues/143)
- The `local_step` reference and the release customization guide say that a hook runs in the environment of repoplone, and what that means for a hook that imports the project's packages. They show how to give the hook those packages, with `uvx --with` or `uv run repoplone`. @ericof [#146](https://github.com/plone/repoplone/issues/146)


### Tests

- The schema tests use `pytest-jsonschema` 1.3.0, which ships the same `repository-v1` and `repository-v2` schemas as repoplone. The strict `xfail` markers that waited for this release are removed, together with the helpers that only served them. @ericof [#152](https://github.com/plone/repoplone/issues/152)
- The `test_release_sanity` test no longer depends on the npm login of the machine that runs it. It mocks the npm authentication check instead of running `npm whoami`. @ericof [#158](https://github.com/plone/repoplone/issues/158)
- Require `pytest-jsonschema` 1.3.1, which ships the specification 2 schema with the `publishing` table, and drop the expected failure that waited for it. @ericof 

## 2.0.0a2 (2026-12-03)


### Breaking changes:

- In a specification 2 `repository.toml`, a package's Towncrier options move into a `towncrier` table, the same one `[repository.towncrier]` uses: write `towncrier.settings` and `towncrier.section` instead of `towncrier_settings` and `section`. Both are optional in a package: the settings file defaults to the `towncrier.toml` or `pyproject.toml` found in the package path, and the heading to the package name. A `[repository.towncrier]` table now turns the repository-level news fragments on by being present, with `towncrier.toml` and `Project` as defaults, and no longer accepts `enabled`. `repoplone settings migrate` writes the new form. @ericof [#112](https://github.com/plone/repoplone/issues/112)
- `repoplone changelog` is now a command group: the changelog draft moves to `repoplone changelog preview`, and `repoplone changelog` without a subcommand shows its help. @ericof [#116](https://github.com/plone/repoplone/issues/116)


### Feature

- A specification 2 `repository.toml` can declare the apps its packages are developed in with a `[[component]]` array, such as a Volto site and an Aurora site sharing packages. Each package lists its components with `components`. `deps info`, `check`, `upgrade`, `sync` and `constraints`, `versions dependencies` and the frontend changelog copy work per component; an Aurora component reads and pins `@plone/aurora` as a pnpm config dependency. The new `settings github-outputs` command prints the components, packages, versions and a `dorny/paths-filter` filter as GitHub Actions step outputs, and `settings migrate --components` writes a file's derived `backend` and `frontend` components out as tables. Files without components keep working as before. @ericof [#113](https://github.com/plone/repoplone/issues/113)
- Add `repoplone changelog check`, which reports for each area of a repository (each package, and the repository itself) whether the current branch changed it and whether it added a news fragment for it, and exits with 1 when one is missing. `--json` prints the report as JSON, and `--github` prints it as GitHub Actions step outputs, with a Markdown summary. @ericof [#116](https://github.com/plone/repoplone/issues/116)


### Bugfix

- Read every document of a pnpm 9 `pnpm-lock.yaml`, which pnpm writes as two YAML documents when a workspace has config dependencies, instead of failing to parse it. A frontend-only repository whose Node package sits at the repository root (`path = "."`) now uses the root as its workspace, and a frontend without `mrs.developer.json` reports no Volto version instead of failing. @ericof [#113](https://github.com/plone/repoplone/issues/113)
- `repoplone deps check` no longer stops at a python component that uv does not manage: its row shows the version in use, says "not managed by uv" instead of the latest version, and the other components are still compared. @ericof [#117](https://github.com/plone/repoplone/issues/117)
- In a repository with `[[component]]` tables, `repoplone settings dump` lists each package's `components` and no longer shows the `primary` and `base_package` keys of its packages, which have no effect there. @ericof [#118](https://github.com/plone/repoplone/issues/118)
- Copying a package changelog over a component whose `CHANGELOG.md` does not exist now logs a warning naming the package and the missing file, instead of skipping silently, and `repoplone changelog preview` gives the same warning before the release. The file is still not created. @ericof [#119](https://github.com/plone/repoplone/issues/119)
- `repoplone changelog check` folds long area names, such as scoped npm packages, instead of cutting them, keeps paths whole, and names the news folder of each area missing a fragment. Its `--github` `areas` output no longer lists every changed file, which `--json` still does. @ericof 


### Internal

- Run the coverage job alongside the tests, and add a "Final result" job that reports the lint, test and coverage results of a CI run. @ericof 

## 2.0.0a1 (2026-12-03)


### Breaking changes:

- Drop support for Python 3.10, which reached its end of life in October 2026. RepoPlone now requires Python 3.11 or later. @ericof [#100](https://github.com/plone/repoplone/issues/100)


### Feature

- RepoPlone can release itself: the repository now ships a specification 2 `repository.toml` that declares it as a single Python package at the repository root. @ericof [#87](https://github.com/plone/repoplone/issues/87)
- Added specification 2 of `repository.toml`, selected by a top-level `spec_version = "2"`. It replaces the `[backend]` and `[frontend]` component tables with a flat `[[package]]` array, where each entry declares a `type` (`python-plone`, `python`, `node-volto`, `node-aurora` or `node`) and optionally `primary = true`. A repository can now release several backend or frontend packages, and a single Python or Node package living at the repository root. Files without `spec_version` keep the specification 1 behavior. Both specifications are described by JSON Schemas shipped with repoplone, and `repoplone settings migrate` converts an existing file. @ericof [#88](https://github.com/plone/repoplone/issues/88)
- When `GITHUB_TOKEN` is not set, repoplone now offers to reuse the authentication session from the GitHub CLI (`gh`), after asking for confirmation in the terminal. @fredvd 


### Bugfix

- `repoplone deps upgrade frontend` now rejects a version that is not a semantic version with a short message instead of a traceback, and suggests the semantic version for a PyPI-style one, such as `2.0.0-beta.3` for `2.0.0b3`. @ericof [#84](https://github.com/plone/repoplone/issues/84)
- RepoPlone now looks for `repository.toml` only in the current directory and its parents. Before, a `repository.toml` next to the RepoPlone installation could be read instead of the managed project's, for example when running RepoPlone from its own checkout with `uv run --project`. @ericof 
- The deprecation warnings for `repository.managed_by_uv`, `backend.path`, `frontend.path` and a string `repository.compose` no longer promise removal in version 1.0.0; they now say the setting is not supported in spec 2 and point to `repoplone settings migrate`. @ericof 


### Internal

- Remove zest.releaser: `make release` now releases RepoPlone with RepoPlone. @ericof [#87](https://github.com/plone/repoplone/issues/87)
- Configure Dependabot to keep GitHub Actions and Python dependencies up to date, and use `astral-sh/setup-uv@v7` in every workflow job. @ericof [#98](https://github.com/plone/repoplone/issues/98)
- Upgrade dependencies: dynaconf 3.3.5, GitPython 3.2.1, hatch 1.18.2, hatchling 1.33.0, mxdev 5.4.1, packaging 26.4, PyYAML 6.0.4, requests 2.34.2, semver 3.2.0, tomlkit 0.15.3, towncrier 26.9.0 and typer 0.29.3. @ericof [#101](https://github.com/plone/repoplone/issues/101)
- RepoPlone 1.x is now maintained on the `1.x` branch, while `main` develops the next major release. The changelog check runs on pull requests to both, and the README documents the branch policy. @ericof [#102](https://github.com/plone/repoplone/issues/102)
- Publish RepoPlone to PyPI from GitHub Actions with trusted publishing. @ericof [#110](https://github.com/plone/repoplone/issues/110)
- Replace the deprecated `DataDict.to_dict()` call from dynaconf with `dict()`. @ericof 


### Documentation

- Added an "Upgrading from RepoPlone 1.x" section to the README, covering the upgrade itself and the move from specification 1 to specification 2 of `repository.toml`. @ericof 

## 1.1.4 (2026-10-08)


### Bugfix

- Fix the GitHub release body using the previous version in its changelog header: the `repository` step now replaces the draft generated before the next version was known. @sneridagh 

## 1.1.3 (2026-09-15)


### Feature

- New ``deps stamp-volto-version`` command. It reads the ``@plone/volto`` tag from ``mrs.developer.json`` and records it in the frontend package's ``package.json`` ``volto_version`` field. Meant to be run when releasing a Volto distribution (e.g. from a release-it ``after:bump`` hook), so the published package advertises the Volto core version it targets. 
- ``deps upgrade frontend`` now manages Volto distributions automatically. When the frontend base package is a distribution (recognized by the custom ``volto_version`` field it publishes), upgrading it also fetches the distribution's enforced dependencies and ``volto_version`` from npm, writes them to ``frontend/distribution.json`` (consumed by ``.pnpmfile.cjs``), and aligns the ``@plone/volto`` tag in ``mrs.developer.json``. Plain Volto and non-distribution base packages are unaffected. 

## 1.1.2 (2026-07-07)


### Bugfix

- Fix handling of `desired_version` when `start_step` is provided. @ericof [#81](https://github.com/plone/repoplone/issues/81)

## 1.1.1 (2026-07-01)

No significant changes.


## 1.1.0 (2026-06-24)


### Feature

- Added support for installing the backend base package from a Git branch with `repoplone deps upgrade backend @branch-name`. @ericof [#76](https://github.com/plone/repoplone/issues/76)
- Add a `--start-step` option to `repoplone release` to restart a release from a given step, skipping the earlier (already completed) ones. @ericof [#79](https://github.com/plone/repoplone/issues/79)


### Bugfix

- Accept component names case-insensitively in `deps upgrade`, `deps sync` and `deps constraints`. @ericof [#78](https://github.com/plone/repoplone/issues/78)

## 1.0.3 (2026-06-05)


### Internal

- Pinned Typer to 0.26.5. @ericof [#71](https://github.com/plone/repoplone/issues/71)
- Replaced the deprecated ``semver.parse`` with ``semver.Version.parse``. @ericof [#73](https://github.com/plone/repoplone/issues/73)
- Updated hatch to 1.17.0 and hatchling to 1.30.1, removing the ``Version._version is private`` deprecation warning. @ericof [#74](https://github.com/plone/repoplone/issues/74)
- Add a .github/CODEOWNERS file. @ericof 
- Fixed the wheel build target so the ``repoplone`` package is correctly included after the hatchling 1.30 upgrade. @ericof 
- Updated dynaconf to 3.2.13. @ericof 
- Updated gitpython to 3.1.50. @ericof 
- Updated mxdev to 5.4.0 and enabled its ``uv`` extra. @ericof 
- Updated mypy to 2.1.0. @ericof 
- Updated packaging to 26.2. @ericof 
- Updated pytest to 9.0.2. @ericof 
- Updated pytest-cov to 7.1.0. @ericof 
- Updated pytest-recording to 0.13.4. @ericof 
- Updated ruff to 0.15.16. @ericof 
- Updated tomlkit to 0.15.0. @ericof 
- Updated towncrier to 25.8.0. @ericof 
- Updated types-requests to 2.33.0.20260518. @ericof 
- Updated zest.releaser to 9.9.1. @ericof 
- Upgrade actions/checkout and astral-sh/setup-uv. @ericof 

## 1.0.2 (2026-05-21)


### Bugfix

- Fixed `release --dry-run` so it no longer mutates `version.txt` or `docker-compose.yml`. The repository step now respects the dry-run flag for all on-disk writes and reports the planned actions as "Would update …". @ericof [#29](https://github.com/plone/repoplone/issues/29)

## 1.0.1 (2026-05-21)


### Bugfix

- Fixed `tool.uv.constraint-dependencies` regeneration so packages already pinned in `project.dependencies`, `project.optional-dependencies`, `dependency-groups`, or `tool.uv.override-dependencies` are no longer duplicated in the constraints list — each package now appears in a single location. @ericof [#68](https://github.com/plone/repoplone/issues/68)

## 1.0.0 (2026-05-19)


### Feature

- Added support for an optional `issues_url` key under `[repository]` in `repository.toml`. When omitted, the value is derived from the git `origin` for GitHub remotes; otherwise it remains empty. @ericof [#65](https://github.com/plone/repoplone/issues/65)
- Implement support for single-stack projects (backend-only or frontend-only) by making CLI commands and release pipelines architecture-aware. [#67](https://github.com/plone/repoplone/issues/67)


### Bugfix

- Fixed the bump confirmation in the `next_version` release step to display the resolved target version instead of the raw user input — previously a segment like `a` or an empty string (for calver) would leak into the confirmation prompt. @ericof [#62](https://github.com/plone/repoplone/issues/62)

## 1.0.0b11 (2026-05-08)


### Feature

- Made the release pipeline configurable through the new `[repository.release]` section of `repository.toml`. Projects can now omit, add, or reorder built-in steps via `steps = [...]` and declare custom step aliases under `[repository.release.registry.<id>]`. The `local_step` built-in lets a project run its own callable (referenced as `entrypoint = "module:callable"`) under the standard step contract `(step_id, title, settings, state, **kwargs) -> bool`. Two new commands help inspect and validate the configuration: `uvx repoplone settings sanity-check` and `uvx repoplone settings release-steps` (with `--json` for scripting). @ericof [#60](https://github.com/plone/repoplone/issues/60)

## 1.0.0b10 (2026-03-11)


### Bugfix

- Fixed ordering of `constraint-dependencies` in `pyproject.toml` to be consistent (sorted) when updated. @ericof [#55](https://github.com/plone/repoplone/issues/55)

## 1.0.0b9 (2026-03-10)


### Feature

- Remove license from trove classifiers if it license is present at project table. @ericof [#52](https://github.com/plone/repoplone/issues/52)


### Bugfix

- Fix the publish command to only upload to PyPI the release that was just created by repoplone. @ericof [#51](https://github.com/plone/repoplone/issues/51)
- Fix trove-classifier list not having the linebreaks. @ericof [#52](https://github.com/plone/repoplone/issues/52)

## 1.0.0b8 (2026-03-06)


### Feature

- Change release order. Now we first present the changelog, then ask for the version. @ericof [#49](https://github.com/plone/repoplone/issues/49)


### Internal

- Implement a ReleasePipeline to control how the release is run. @ericof 
- Move release logic from `repoplone.commands.release` to `repoplone.release`. @ericof 
- Reorganize typing information. @ericof 

## 1.0.0b7 (2026-03-05)


### Bugfix

- Avoid duplicating trove classifiers. @ericof [#47](https://github.com/plone/repoplone/issues/47)

## 1.0.0b6 (2026-02-13)


### Feature

- Running `repoplone release` without a providing a desired version, will now prompt the user to select a possible version. @ericof [#33](https://github.com/plone/repoplone/issues/33)
- Add python_version and python_versions to the backend.package information. @ericof [#40](https://github.com/plone/repoplone/issues/40)
- Add plone_versions to the backend.package information. @ericof 


### Bugfix

- Fix running repoplone --version outside a repository. @ericof 


### Internal

- Implemented `repoplone.utils.versions.suggested_next_versions` returning a list of reasonable next versions. @ericof 


### Documentation

- Document all options available for repository.toml. @ericof [#44](https://github.com/plone/repoplone/issues/44)

## 1.0.0b5 (2026-01-29)


### Feature

- Handle case where frontend base package version is set on mrs.developer instead of package.json. @ericof [#37](https://github.com/plone/repoplone/issues/37)
- Support Plone 6.2. @ericof 
- Support Python 3.10. @ericof 
- Support Python 3.11. @ericof 
- Support Python 3.14. @ericof 


### Bugfix

- Fix dry-release of frontend packages. @ericof 


### Internal

- GHA: Upgrade actions/checkout to v5. @ericof 

## 1.0.0b4 (2025-11-27)


### Bugfix

- Rewrite `repoplone.utils.versions.get_backend_version` to use `hatch project metadata` instead of `hatch version`. @ericof [#35](https://github.com/plone/repoplone/issues/35)


### Documentation

- Improve readme advice on authenticating. @davisagli 

## 1.0.0b3 (2025-10-10)


### Feature

- Add code_path to backend and frontend package settings. @ericof 
- Add the command `deps constraints` to update pyproject.toml (if project is managed by uv) with constraints information for the base package. @ericof 

## 1.0.0b2 (2025-10-10)


### Internal

- Reduce verbosity about Git remote not being set. @ericof 

## 1.0.0b1 (2025-10-09)


### Feature

- Update frontend package using deps upgrade command. @ericof [#4](https://github.com/plone/repoplone/issues/4)
- Update backend uv lock, and frontend lock file when running upgrade deps command. @ericof [#27](https://github.com/plone/repoplone/issues/27)
- Use uv instead of hatch to build and publish backend packages. @ericof [#28](https://github.com/plone/repoplone/issues/28)
- Add zest.pocompile as a dependency (and generate .mo files when releasing the backend). @ericof [#30](https://github.com/plone/repoplone/issues/30)
- Add support to versioning with [Calendar versioning](https://calver.org/). @ericof 
- Improve repoplone settings dump to return the backend base package version even if the package is not managed by UV. @ericof 
- Support container_images_prefix in repository.toml. @ericof 


### Internal

- Remove License classifier -- as we explicitly set it with the license setting. @ericof 
- Update typer to version 0.19.2. @ericof 

## 1.0.0a7 (2025-09-09)


### Bugfix

- Fix release command issue due to settings guessing the wrong path to the top-level towncrier.toml file when run from a subdirectory. @ericof [#24](https://github.com/plone/repoplone/issues/24)

## 1.0.0a6 (2025-09-04)


### Feature

- Add support to devsite distribution (https://github.com/portal-br/devsite). @ericof [#21](https://github.com/plone/repoplone/issues/21)
- Rename kitconcept-site distribution to kitconcept-website (https://github.com/kitconcept-website). @ericof [#22](https://github.com/plone/repoplone/issues/22)

## 1.0.0a5 (2025-06-05)


### Feature

- Support more than one compose entry. @ericof [#5](https://github.com/plone/repoplone/issues/5)
- Support passing no-plonePrePublish.publish to frontend package release. @ericof [#13](https://github.com/plone/repoplone/issues/13)
- Support new distributions `kitconcept.site`, `portalbrasil.intranet` and `portalbrasil.legislativo`. @ericof 


### Bugfix

- Handle connection issues when resolving constraints files. @ericof [#12](https://github.com/plone/repoplone/issues/12)
- Handle error when running repoplone in a subfolder of a repository. @ericof [#15](https://github.com/plone/repoplone/issues/15)

## 1.0.0a4 (2025-05-09)


### Bugfix

- Fix path to constraints for `kitconcept.core` @ericof 

## 1.0.0a3 (2025-05-09)


### Feature

- Add kitconcept.core to list of PACKAGE_CONSTRAINTS. @ericof [#2](https://github.com/plone/repoplone/issues/2)
- Split release sub-commands into top-level commands changelog and release. @ericof [#3](https://github.com/plone/repoplone/issues/3)
- Deprecate `managed_by_uv` setting @ericof [#6](https://github.com/plone/repoplone/issues/6)
- Implement settings command and dump sub-command. @ericof [#9](https://github.com/plone/repoplone/issues/9)
- Report version information for base_packages @ericof [#10](https://github.com/plone/repoplone/issues/10)


### Bugfix

- pyproject.toml: Keep explicit dependency version when they are declared under [dependencies] @ericof [#8](https://github.com/plone/repoplone/issues/8)


### Internal

- repository.toml: Deprecate `backend.path` and `frontend.path` settings. @ericof [#7](https://github.com/plone/repoplone/issues/7)

## 1.0.0a2 (2025-04-08)


### Bugfix

- Fix packaging issue during wheel creation. @ericof 

## 1.0.0a1 (2025-04-08)


### Feature

- Initial release @ericof
