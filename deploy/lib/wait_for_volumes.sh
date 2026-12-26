#!/usr/bin/env bash
# Holds Docker back at boot until the storage volumes its containers use are
# mounted. bootstrap.sh installs this as an ExecStartPre of docker.service.
#
# Exosphere mounts volumes from a udev event, and a volume in /etc/fstab with
# `nofail` isn't waited for either, so at boot the mount races Docker. On the
# test instance Docker began starting two seconds before the volume appeared.
# A container started first sees the empty folder underneath and serves a
# dashboard with no data until someone restarts it.
#
# Never fails and never waits long: a volume that was detached must not keep
# Docker, and with it the web desktop, from starting. Containers someone
# stopped on purpose won't be started at boot, so they aren't waited for.
set -u

ROOT="${1:-/var/lib/docker/containers}"
LIMIT="${2:-45}"

# The mount point each running container's folders need: a volume under
# /media/volume (Exosphere's fixed location), or anything listed in fstab.
needed_mounts() {
  local config source mount
  for config in "$ROOT"/*/config.v2.json; do
    [[ -r "$config" ]] || continue
    grep -q '"HasBeenManuallyStopped":true' "$config" && continue
    grep -o '"Source":"[^"]*"' "$config" | sed -e 's/^"Source":"//' -e 's/"$//' \
      | while IFS= read -r source; do
          case "$source" in
            /media/volume/?*)
              mount="${source#/media/volume/}"
              echo "/media/volume/${mount%%/*}"
              ;;
            /?*)
              awk '$1 !~ /^#/ && $2 ~ /^\/./ && $2 != "none" { print $2 }' "${FSTAB:-/etc/fstab}" 2>/dev/null \
                | while IFS= read -r mount; do
                    case "$source/" in "$mount"/*) echo "$mount" ;; esac
                  done
              ;;
          esac
        done
  done | sort -u
}

waiting="$(needed_mounts)"
[[ -n "$waiting" ]] || exit 0

deadline=$((SECONDS + LIMIT))
while :; do
  missing=""
  while IFS= read -r mount; do
    mountpoint -q "$mount" || missing+="$mount "
  done <<< "$waiting"
  [[ -z "$missing" ]] && exit 0
  if [[ "$SECONDS" -ge "$deadline" ]]; then
    echo "Still not mounted after ${LIMIT}s: ${missing}— starting Docker anyway. If that volume was attached, restart the dashboard once it is mounted."
    exit 0
  fi
  sleep 1
done
