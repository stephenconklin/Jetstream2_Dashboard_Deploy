#!/usr/bin/env bash
# Tells whatever started a deploy how it's going, without it having to read
# prose. Sourced by common.sh.
#
# DASHBOARD_PROGRESS_FILE names a file to append key=value lines to; unset (a
# deploy from a terminal) means none of this does anything:
#
#   plan=base,lockfile,packages,code,start   the steps this deploy has, in order
#   lang=R 4.4.1                             what "base" prepares, when known
#   step=packages 1798329505                 a step began, and when
#   problem=crash                            why it stopped, one word...
#   problem_line=FileNotFoundError: ...      ...and the lines that say so
#
# A step can be written twice (a retried build) or late (track_build_steps runs
# beside the build), so a reader goes by the first time each appears and never
# moves backwards. The messages in the log stay the full account; nothing here
# may fail a deploy.

progress_note() {
  [[ -n "${DASHBOARD_PROGRESS_FILE:-}" ]] || return 0
  printf '%s\n' "$1" 2>/dev/null >> "$DASHBOARD_PROGRESS_FILE" || true
}

progress_step() {
  progress_note "step=$1 $(date +%s)"
}

# Which steps this deploy will have. The order is the order they run in: R
# needs its base image before it can work out the packages, uv doesn't.
progress_plan() {
  local plan="base,packages,code,start"
  if [[ "$FRAMEWORK" == "r-shiny" ]]; then
    [[ "$HAS_RENV_LOCK" -eq 0 || "$RENV_LOCK_REFRESH" -eq 1 ]] && plan="base,lockfile,packages,code,start"
  elif [[ "$NEEDS_REQS_FROM_UV" -eq 1 ]]; then
    plan="lockfile,$plan"
  fi
  progress_note "plan=$plan"
  # rocker/geospatial:4.4.1 -> R 4.4.1. An image of the project's own choosing
  # may be tagged with anything, so only these are named.
  case "$BASE_IMAGE" in
    rocker/r-ver:[0-9]*|rocker/geospatial:[0-9]*) progress_note "lang=R ${BASE_IMAGE##*:}" ;;
    python:[0-9]*) local tag="${BASE_IMAGE##*:}"; progress_note "lang=Python ${tag%%-*}" ;;
  esac
}

# Reads a build's output and notes the steps inside it. Anchored to how
# BuildKit and the older builder announce a step: when one fails, BuildKit
# prints the Dockerfile lines around it, and those must not count.
track_build_steps() {
  local line
  grep --line-buffered -E \
    '^(#[0-9]+ \[|Step [0-9]+/[0-9]+ : ).*(install_deps\.R /|/pip_install\.sh|COPY app/ )' \
    | while IFS= read -r line; do
        case "$line" in
          *"COPY app/ "*) progress_step code ;;
          *RUN*) progress_step packages ;;
        esac
      done || true
}

# progress_problem KIND < lines that say why. KIND: build, packages, crash,
# r-error, no-answer or docker.
progress_problem() {
  [[ -n "${DASHBOARD_PROGRESS_FILE:-}" ]] || { cat >/dev/null; return 0; }
  local line
  progress_note "problem=$1"
  while IFS= read -r line || [[ -n "$line" ]]; do
    progress_note "problem_line=$line"
  done
}

# The part of an app's output that says why it stopped: the error at the end of
# the last Python traceback, with the lines of the researcher's own code (/app)
# that led to it and not the server's. The last lines when there's no traceback.
crash_reason() {
  awk '
    { sub(/\r$/, "") }
    /^Traceback \(most recent call last\)/ { n = 0; reading = 1; own = 0; next }
    reading && /^  File "/ { own = ($0 ~ /^  File "\/app\//) }
    reading && /^[[:space:]]/ { if (own && $0 !~ /^[[:space:]~^]*$/) block[++n] = $0; next }
    reading && /^[^[:space:]]/ {
      reading = 0; block[++n] = $0; found = n
      for (i = 1; i <= n; i++) kept[i] = block[i]
    }
    /[^[:space:]]/ { tail[++t] = $0 }
    END {
      if (found) for (i = (found > 7 ? found - 6 : 1); i <= found; i++) print kept[i]
      else for (i = (t > 8 ? t - 7 : 1); i <= t; i++) print tail[i]
    }'
}

# The same for R: from its last "Error" on, without the call stack, which names
# Shiny's functions rather than the researcher's. For a missing file the error
# itself is only "cannot open the connection"; which file is in a warning just
# above it, so a warning about a file is kept with the error after it.
r_error_reason() {
  awk '
    /^Warning/ { w = 0; about_file = 0; warning = 1 }
    /^Error/ {
      n = 0; found = 1
      if (warning && about_file) for (i = 1; i <= w; i++) line[++n] = held[i]
      warning = 0
    }
    /^Calls:/ || /^Execution halted/ { next }
    /[^[:space:]]/ { line[++n] = $0 }
    warning && /^[^[:space:]]/ && !/^Warning/ { warning = 0 }
    warning && /[^[:space:]]/ {
      held[++w] = $0
      if ($0 ~ /cannot open|No such file|does not exist/) about_file = 1
    }
    END { for (i = (!found && n > 8 ? n - 7 : 1); i <= n && i <= (found ? 10 : n); i++) print line[i] }'
}
