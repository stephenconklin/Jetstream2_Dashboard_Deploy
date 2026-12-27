#!/usr/bin/env bash
# Run the tests: about ten seconds, no Docker, no network, nothing published.
#
#   ./tests/run.sh
#
# They cover the parts that decide things: which file is the dashboard, which
# base image, what the code check says, how the build's copy of a project is
# prepared, and the desktop app's logic. They can't tell whether an image
# builds or an app starts; for that, publish something from examples/.
#
# Skipped unless asked for:
#   TEST_WINDOW=1  also open the desktop app's real window (needs a display;
#                  use xvfb-run on a server)
# and test_dash_server.py skips itself where the dash package isn't installed.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

# Side by side, since each has its own temporary folder; shown one at a time.
output="$(mktemp -d)"
trap 'rm -rf "$output"' EXIT
names=() pids=()
for test in test_*.sh; do
  # /bin/bash on purpose: on a Mac that's bash 3.2, which the scripts support.
  /bin/bash "$test" > "$output/$test" 2>&1 &
  names+=("$test") pids+=("$!")
done
# The app deliberately doesn't wait for a command it had to give up on.
python3 -W ignore::ResourceWarning -m unittest discover -s . -p 'test_*.py' > "$output/python" 2>&1 &
names+=(python) pids+=("$!")

failed=0
for i in "${!names[@]}"; do
  wait "${pids[$i]}" || failed=1
  echo "== ${names[$i]}"
  cat "$output/${names[$i]}"
done

echo
if [[ "$failed" -eq 0 ]]; then echo "tests: all passed"; else echo "tests: FAILED" >&2; fi
exit "$failed"
