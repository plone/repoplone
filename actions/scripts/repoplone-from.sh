#!/usr/bin/env bash
# Print the requirement `uvx --from` installs repoplone from, for the actions
# of this repository.
#
# REPOPLONE_VERSION is the `repoplone-version` input of the action:
#   - a version, such as 2.0.0a5, becomes `repoplone==2.0.0a5`;
#   - anything else (a path, a URL, a requirement) is used as it is, so a
#     workflow can install repoplone from its own checkout;
#   - empty, the version is the ref the action was called at: `@2.0.0a5`
#     runs repoplone 2.0.0a5.
#
# The ref comes from ACTION_PATH (github.action_path): the runner downloads an
# action to `_actions/<owner>/<repo>/<ref>/`. That path is documented for
# composite actions; ACTION_REF (github.action_ref) is the fallback. A ref that is not a version (a branch, a
# commit SHA, a local `./` path) is an error: the latest release of repoplone
# on PyPI need not read the repository's settings.
set -euo pipefail

VERSION_PATTERN='^v?[0-9]+(\.[0-9]+)*((a|b|rc)[0-9]+)?(\.post[0-9]+)?(\.dev[0-9]+)?$'

version="${REPOPLONE_VERSION:-}"
if [ -n "${version}" ]; then
  if [[ "${version}" =~ ${VERSION_PATTERN} ]]; then
    echo "repoplone==${version#v}"
  else
    echo "${version}"
  fi
  exit 0
fi

ref=""
if [[ "${ACTION_PATH:-}" =~ /_actions/[^/]+/[^/]+/([^/]+)/ ]]; then
  ref="${BASH_REMATCH[1]}"
else
  ref="${ACTION_REF:-}"
fi

if [[ "${ref}" =~ ${VERSION_PATTERN} ]]; then
  echo "repoplone==${ref#v}"
  exit 0
fi

echo "::error::Cannot tell which repoplone to run: the action was not called at a version tag (ref: '${ref:-none}'). Set the repoplone-version input." >&2
exit 1
