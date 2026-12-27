#!/usr/bin/env bash
# deploy/lib/domain.sh: whether a name points here, and the name Jetstream2
# gives a server. DNS is faked, so nothing here touches the network.
# shellcheck source-path=SCRIPTDIR
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

mkdir -p "$WORK/bin"
export NAMES="$WORK/names"
# names: "<question> <answer>" per line; an address's answer is its name.
cat > "$WORK/bin/getent" <<'FAKE'
#!/bin/bash
awk -v how="$1" -v q="$2" '$1 == q && (how == "hosts" || how == "ahostsv4") {
  print (how == "hosts") ? q "  " $2 : $2 " STREAM"; found = 1 }
  END { exit !found }' "$NAMES"
FAKE
printf '#!/bin/bash\necho 10.0.0.5\n' > "$WORK/bin/hostname"
chmod +x "$WORK/bin/getent" "$WORK/bin/hostname"

# ask <expected line>... -- <arguments>
ask() {
  local -a want=()
  while [[ "$1" != "--" ]]; do want+=("$1"); shift; done
  shift
  PATH="$WORK/bin:$PATH" DASHBOARD_PUBLIC_IP="$IP" \
    bash "$REPO/deploy/lib/domain.sh" --porcelain "$@" > "$WORK/said" 2>&1 || true
  local line
  for line in "${want[@]}"; do
    CHECKS=$((CHECKS + 1))
    grep -qxF -- "$line" "$WORK/said" || fail "domain.sh $*: no \"$line\" in: $(tr '\n' ' ' < "$WORK/said")"
  done
}

IP=192.0.2.10
OWN=my-server.abc123.projects.jetstream-cloud.org
printf '%s\n' "$IP My-Server.abc123.projects.jetstream-cloud.org" "$OWN $IP" \
  "mine.example.org $IP" "other.example.org 192.0.2.99" > "$NAMES"
ask "domain=$OWN" "domain_ok=1" "reason=ok" -- --own
ask "domain_ok=1" -- mine.example.org
ask "domain_ok=0" "reason=points_elsewhere" -- other.example.org
ask "reason=not_resolving" -- nowhere.example.org
ask "reason=is_ip" -- 192.0.2.10

# A name that no longer points here isn't offered as ready.
printf '%s\n' "$IP $OWN" "$OWN 192.0.2.99" > "$NAMES"
ask "domain_ok=0" "reason=points_elsewhere" -- --own
# Another provider's name for the address, and no name at all.
printf '%s\n' "$IP ec2-192-0-2-10.compute.amazonaws.com" > "$NAMES"
ask "domain=" "domain_ok=0" "reason=empty" -- --own
: > "$NAMES"
ask "domain=" "reason=empty" -- --own

finish
