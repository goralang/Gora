#!/usr/bin/env bash
# Check the commits introduced by a pull request, excluding GitHub's synthetic merge.
set -euo pipefail

base=${1:?expected base revision}
head=${2:?expected head revision}
commits=$(git rev-list "$base..$head")
status=0
for commit in $commits; do
    author=$(git show -s --format='%an <%ae>' "$commit")
    signoffs=$(git show -s --format='%(trailers:key=Signed-off-by,valueonly)' "$commit")
    if ! grep -Fxq -- "$author" <<< "$signoffs"; then
        echo "$commit: missing author Signed-off-by trailer. See CONTRIBUTING.md." >&2
        status=1
    fi
done
exit "$status"
