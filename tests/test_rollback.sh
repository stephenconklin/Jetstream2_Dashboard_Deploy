#!/usr/bin/env bash
# Putting the previous dashboard back when the new one doesn't start, with a
# stand-in for Docker that keeps each container as a file. Real containers are
# still the proof; this catches the order of steps going wrong.
# shellcheck source-path=SCRIPTDIR
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
# shellcheck disable=SC2034  # read by the functions under test
TOOLING_DIR="$REPO/deploy"
PROJECT="$WORK/rollback"
BOX="$WORK/containers"

# One file per container, named by its ID: "name state answers".
docker() {
  local id
  case "$1" in
    inspect)
      id="$(find_container "$4")" || return 1
      read -r name state answers < "$BOX/$id"
      case "$3" in
        *.Id*) echo "$id" ;; *.Name*) echo "/$name" ;; *State.Status*) echo "$state" ;;
        *PortBindings*) echo 8080 ;; *) echo "" ;;
      esac ;;
    ps) ls "$BOX" ;;
    port) echo "127.0.0.1:$2" ;;
    stop) id="${*: -1}"; read -r name state answers < "$BOX/$id"; echo "$name exited $answers" > "$BOX/$id" ;;
    start) read -r name state answers < "$BOX/$2"
           [[ "$answers" == "broken" ]] && return 1
           echo "$name running $answers" > "$BOX/$2" ;;
    rename) read -r name state answers < "$BOX/$2"; echo "$3 $state $answers" > "$BOX/$2" ;;
    rm) id="$(find_container "$3")" || return 1; rm "$BOX/$id" ;;
    *) return 0 ;;
  esac
}
find_container() {
  [[ -f "$BOX/$1" ]] && { echo "$1"; return 0; }
  local match
  match="$(grep -l "^$1 " "$BOX"/* 2>/dev/null)" || return 1
  basename "$match"
}
sleep() { :; }

# replace OLD-CONTAINERS... : clears the way as run_container does, starts one
# called "new", then ends the way $END says. Prints what's left.
replace() {
  rm -rf "$BOX"; mkdir -p "$BOX"
  local line
  for line in "$@"; do echo "${line#* }" > "$BOX/${line%% *}"; done
  (
    source "$REPO/deploy/lib/common.sh"
    # common.sh has its own, which asks a real port.
    container_answers() { grep -q " yes$" "$BOX/$1"; }
    CONTAINER_NAME=dash; APP_HOST_PORT=8080
    set -e
    serving="$(docker inspect -f '{{.Id}}' dash || true)"
    [[ -n "$serving" ]] || serving="$(containers_in_the_way | head -n 1)"
    set_aside_previous "$serving"
    docker rm -f dash || true
    containers_in_the_way > "$WORK/in-the-way"
    echo "dash running no" > "$BOX/new"
    case "$END" in
      works) discard_previous ;;
      crashes) startup_failed ;;
      stopped) exit 143 ;;
    esac
  ) > /dev/null 2>&1
  echo "exit $?"
  grep -H . "$BOX"/* | sed "s|$BOX/||"
}

END=works
check_output "$(replace 'old dash running yes')" '^exit 0$' '^new:dash running' '!^old:'
END=crashes
check_output "$(replace 'old dash running yes')" '^exit 3$' '^old:dash running yes$' '!^new:'
check_output "$(replace 'old dash exited yes')" '^exit 3$' '^old:dash exited yes$' '!^new:'
# Nothing to go back to: none, or one that wasn't working either.
check_output "$(replace)" '^exit 1$' '^new:dash running'
check_output "$(replace 'old dash running no')" '^exit 1$' '^new:dash running' '!^old:'
check_output "$(replace 'old dash restarting no')" '^exit 1$' '^new:dash running' '!^old:'
# Its folder has gone, say: kept, and not called a success.
check_output "$(replace 'old dash exited broken')" '^exit 3$' '^old:dash exited broken$'
# One published under another name keeps that name.
check_output "$(replace 'old other running yes')" '^exit 3$' '^old:other running yes$' '!^new:'
# Set aside by a deploy that was killed; its replacement never worked.
check_output "$(replace 'good dash-previous exited yes' 'bad dash running no')" \
             '^exit 3$' '^good:dash running yes$' '!^bad:' '!^new:'
check_output "$(replace 'good dash-previous exited yes')" '^exit 3$' '^good:dash running yes$'
# ... or did work, and then the older one isn't needed.
check_output "$(replace 'older dash-previous exited yes' 'good dash running yes')" \
             '^exit 3$' '^good:dash running yes$' '!^older:'
END=stopped
check_output "$(replace 'old dash running yes')" '^exit 143$' '^old:dash running yes$' '!^new:'
# The one set aside must not count as being in the way: that would delete it.
check_output "x$(cat "$WORK/in-the-way")" '^x$'

finish
