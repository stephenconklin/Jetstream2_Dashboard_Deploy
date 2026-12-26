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

failed=0
for test in test_*.sh; do
  echo "== $test"
  # /bin/bash on purpose: on a Mac that's bash 3.2, which the scripts support.
  /bin/bash "$test" || failed=1
done
echo "== python"
# The app deliberately doesn't wait for a command it had to give up on.
python3 -W ignore::ResourceWarning -m unittest discover -s . -p 'test_*.py' || failed=1

echo
if [[ "$failed" -eq 0 ]]; then echo "tests: all passed"; else echo "tests: FAILED" >&2; fi
exit "$failed"
