#!/usr/bin/env bash
# Shared by the test_*.sh files. Not meant to be run directly.
#
#   project NAME        start a new, empty project folder and work on it
#   file PATH TEXT      add a file to it (TEXT may use \n)
#   check [VAR=x...] -- REGEX...
#                       dry-run it, and require a line matching each REGEX;
#                       with !REGEX, require that no line does
#   finish              print the totals and exit

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
CHECKS=0
FAILURES=0
PROJECT=""

# Whatever is set in the shell or on this server must not change the answers.
unset FRAMEWORK ENTRY_FILE BASE_IMAGE DATA_DIR DATA_SUBDIR BUNDLE_DATA CONTAINER_PORT
# UTF-8, as in a real terminal: a Mac's tools reject other encodings there, and
# an empty setting, as an editor or a hook may have, hides that.
export LC_ALL=C.UTF-8
export DASHBOARD_PROXY_ENV="$WORK/no-proxy.env"

project() {
  PROJECT="$WORK/projects/$1"
  rm -rf "$PROJECT"
  mkdir -p "$PROJECT"
}

file() {
  mkdir -p "$(dirname "$PROJECT/$1")"
  printf '%b' "$2" > "$PROJECT/$1"
}

fail() {
  FAILURES=$((FAILURES + 1))
  echo "FAIL ${PROJECT##*/}: $1"
}

check_output() {
  local output="$1" want
  shift
  for want in "$@"; do
    CHECKS=$((CHECKS + 1))
    if [[ "$want" == "!"* ]]; then
      grep -qE -- "${want#!}" <<< "$output" && fail "didn't expect: ${want#!}"
    elif ! grep -qE -- "$want" <<< "$output"; then
      fail "expected: $want"
      grep -E '^(framework|entry_file|entry_state|entry_candidate_[0-9]+|base_image|code_note_[0-9]+)=|^[^=]*$' \
        <<< "$output" | cut -c1-200 | head -12 | sed 's/^/       /'
    fi
  done
  return 0
}

check() {
  local settings=()
  while [[ "$1" != "--" ]]; do settings+=("$1"); shift; done
  shift
  # Through a file: on a busy Mac, bash 3.2 can lose a line written to a pipe
  # ("echo: write error: Interrupted system call").
  env "${settings[@]+"${settings[@]}"}" /bin/bash "$REPO/deploy/build_and_run.sh" \
    --dry-run --porcelain "$PROJECT" > "$WORK/dry-run" 2>&1
  check_output "$(cat "$WORK/dry-run")" "$@"
}

finish() {
  echo "$CHECKS checks, $FAILURES failed"
  [[ "$FAILURES" -eq 0 ]]
  exit
}
