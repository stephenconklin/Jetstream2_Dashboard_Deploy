#!/usr/bin/env bash
# Lint every shell script in this repo with shellcheck.
#
#   ./deploy/lint.sh
#
# This checks how the scripts are written; tests/run.sh checks what they do.
# GitHub runs both on every push (.github/workflows/tests.yml). Run them
# before committing, or install the pre-commit hook to have it done for you:
#
#   git config core.hooksPath .githooks
#
# -x follows `source` directives, so issues inside lib/*.sh are reported in
# the context of the caller that sets their variables. The libs are also
# listed explicitly so they're checked on their own terms too.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if ! command -v shellcheck >/dev/null 2>&1; then
  echo "shellcheck not found. Install it with:" >&2
  echo "  macOS:  brew install shellcheck" >&2
  echo "  Ubuntu: sudo apt-get install shellcheck" >&2
  exit 1
fi

# Every tracked shell script, from git itself rather than a hand-kept list:
# a list drifts the moment someone adds a script, and the new one is then
# silently never checked on its own (deploy/lib/check_code.sh was, until this
# changed). apt_retry.sh is POSIX sh (it runs inside the images, where bash
# isn't guaranteed); its own shebang tells shellcheck which dialect to check.
# A while-read loop rather than mapfile, which macOS's bash 3.2 lacks.
FILES=()
while IFS= read -r f; do
  FILES+=("$f")
done < <(git ls-files '*.sh')

echo "shellcheck: ${#FILES[@]} files"
# Versions before 0.10, which is what Ubuntu 24.04 has, report these four on
# correct code: functions reached only through a trap or with optional
# arguments, and `a && b || true`.
ignore=()
case "$(shellcheck --version | sed -n 's/^version: //p')" in
  0.[0-9].*) ignore=(-e "SC2015,SC2119,SC2120,SC2317") ;;
esac
shellcheck -x ${ignore[@]+"${ignore[@]}"} "${FILES[@]}"
echo "shellcheck: clean"

# A syntax check is the closest equivalent to what shellcheck gives the
# shell, and catches the typo class of error before it reaches an instance
# where there's no terminal to show a traceback.
if command -v python3 >/dev/null 2>&1; then
  echo "python: compiling deploy/gui, deploy/docker, tests"
  python3 -m compileall -q deploy/gui deploy/docker tests
  echo "python: clean"
fi
