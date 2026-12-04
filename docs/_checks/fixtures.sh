# Fixtures for the hidden commands of the documentation pages.
# Source this file, then call a function. Each one creates a folder and moves
# into it. ``docs/_checks/run.py`` sets ``$REPOSITORY`` to the checkout.

# A repository with one Python package at its root, and a bare origin.
# Usage: package_repo NAME [publish]
package_repo() {
    local name="$1" publish="${2:-false}"
    rm -rf "${name:?}" "${name}.git"
    git init -q --bare "${name}.git"
    mkdir -p "$name/src/hello_plone" "$name/news"
    cd "$name" || return 1
    git init -q
    git remote add origin "../${name}.git"
    cat > pyproject.toml <<'EOF'
[project]
name = "hello-plone"
dynamic = ["version"]
description = "A package to try repoplone."
requires-python = ">=3.12"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.version]
path = "src/hello_plone/__init__.py"

[tool.towncrier]
directory = "news/"
filename = "CHANGELOG.md"
start_string = "<!-- towncrier release notes start -->\n"
title_format = "## {version} ({project_date})"
underlines = ["", "", ""]
EOF
    cat > repository.toml <<EOF
spec_version = "2"

[repository]
name = "hello-plone"
changelog = "CHANGELOG.md"
version = "version.txt"

[repository.release]
steps = ["changelog", "version", "repository", "release_python", "git", "bye"]

[[package]]
type = "python"
name = "hello-plone"
path = "."
changelog = "CHANGELOG.md"
towncrier.settings = "pyproject.toml"

[package.publishing]
mode = "$( [ "$publish" = true ] && echo local || echo none )"
EOF
    printf '# Changelog\n\n<!-- towncrier release notes start -->\n' > CHANGELOG.md
    printf '__version__ = "1.0.0"\n' > src/hello_plone/__init__.py
    printf '1.0.0\n' > version.txt
    printf 'Say hello to Plone.\n' > news/1.feature
    git add .
    git commit -q -m "Start hello-plone"
    git push -q -u origin main
}

# A copy of a test fixture of repoplone, committed.
# Usage: test_repo NAME FIXTURE
test_repo() {
    local name="$1" fixture="$2"
    rm -rf "${name:?}"
    cp -R "$REPOSITORY/tests/_resources/$fixture" "$name"
    cd "$name" || return 1
    git init -q
    git add .
    git commit -q -m "Start"
}
