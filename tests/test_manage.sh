#!/usr/bin/env bash
# What manage.sh says when the folder a dashboard's data is in has gone, with
# stand-ins for docker and curl.
# shellcheck source-path=SCRIPTDIR
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
PROJECT="$WORK/manage"
mkdir -p "$WORK/bin" "$WORK/here"

cat > "$WORK/bin/docker" <<'SH'
#!/usr/bin/env bash
case "$*" in
  *autoheal*) ;;
  inspect*State.Status*) echo "$FAKE_STATE" ;;
  inspect*Mounts*) [ -z "$FAKE_DATA" ] || echo "$FAKE_DATA" ;;
  inspect*RestartCount*) echo 0 ;;
  restart*) echo restarted >> "$FAKE_LOG" ;;
esac
SH
printf '#!/bin/sh\necho 200\n' > "$WORK/bin/curl"
chmod +x "$WORK/bin/docker" "$WORK/bin/curl"
export PATH="$WORK/bin:$PATH" FAKE_STATE FAKE_DATA FAKE_LOG="$WORK/log"

# says STATE DATA COMMAND REGEX...
says() {
  FAKE_STATE="$1" FAKE_DATA="$2"
  local command="$3" out regex; shift 3
  # shellcheck disable=SC2086  # a command and its option
  out="$("$REPO/deploy/manage.sh" $command 2>&1)"; out="$out
exit=$?"
  for regex in "$@"; do
    CHECKS=$((CHECKS + 1))
    if [[ "$regex" == !* ]]; then
      ! grep -Eq "${regex#!}" <<< "$out" || fail "$command, $FAKE_STATE, $FAKE_DATA: has ${regex#!}"
    else
      grep -Eq "$regex" <<< "$out" || fail "$command, $FAKE_STATE, $FAKE_DATA: no $regex in: $out"
    fi
  done
}

gone="$WORK/volume/my data"
says exited  "$gone"      "health --porcelain" '^verdict=data-missing$' "^data_missing=$gone\$" '^detail=.*Exosphere'
says running "$gone"      "health --porcelain" '^verdict=data-missing$'
says exited  "$WORK/here" "health --porcelain" '^verdict=stopped$' '^data_missing=$'
says exited  ""           "health --porcelain" '^verdict=stopped$'
says running "$WORK/here" "health --porcelain" '^verdict=ok$'
says absent  ""           "status --porcelain" '^data_missing=$'
says exited  "$gone"      "status --porcelain" "^data_missing=$gone\$"
says exited  "$gone"      status  "isn't there: $gone"
says exited  "$WORK/here" status  "!isn't there"

# Whether there's a password shows without root, published or not.
export DASHBOARD_PASSWORD_DIR="$WORK/password"
says running "" "health --porcelain" '^password=off$'
mkdir "$WORK/password"; : > "$WORK/password/location.conf"
says running "" "health --porcelain" '^password=on$'
says running "" "status --porcelain" '^password=on$'
says absent  "" "status --porcelain" '^password=on$'
unset DASHBOARD_PASSWORD_DIR

# Not allowed to look is not the same as gone. (Root is always allowed.)
if [[ "$(id -u)" -ne 0 ]]; then
  mkdir "$WORK/private"; chmod 000 "$WORK/private"
  says exited "$WORK/private/data" "health --porcelain" '^verdict=stopped$'
  chmod 700 "$WORK/private"
fi

says exited "$gone" restart "isn't there: $gone" '^exit=1$' '!Restarted'
[[ ! -e "$FAKE_LOG" ]] || fail "restarted with its data missing"
says exited "$WORK/here" restart '^Restarted' '^exit=0$'

# A report has the end of the newest publish, and says nothing without one.
export HOME="$WORK/home"; mkdir -p "$HOME/dashboard-deploy-logs"
says running "" "report $WORK/report.txt" '^exit=0$'
check_output "$(cat "$WORK/report.txt")" 'app log' '!last publish'
echo "an old failure" > "$HOME/dashboard-deploy-logs/deploy-20260101-090000.log"
echo "why it failed" > "$HOME/dashboard-deploy-logs/deploy-20260102-080000.log"
says running "" "report $WORK/report.txt" '^exit=0$'
check_output "$(cat "$WORK/report.txt")" 'last publish .*deploy-20260102-080000' '^why it failed$' '!an old failure'
finish
