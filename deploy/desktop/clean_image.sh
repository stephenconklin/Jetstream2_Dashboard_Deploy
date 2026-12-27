#!/usr/bin/env bash
# The LAST step before saving an instance as the researcher-facing image.
#
#   sudo ./deploy/desktop/clean_image.sh --check   # say what's in the way; changes nothing
#   sudo ./deploy/desktop/clean_image.sh           # check, ask, then clean
#
# An image is copied to every server made from it, so whatever is on this one
# goes to people it wasn't meant for: an HTTPS private key, an SSH key that
# would open their servers to its owner, a password, somebody's project.
#
# Two rules:
#   * Anything a person might want — projects, a published dashboard, a domain
#     name and its certificate, an attached volume — is never deleted here. The
#     script names it and refuses. Build the image from a fresh instance.
#   * What's left is regenerated on each new server, or is only useful to
#     whoever built this one, and is removed after one confirmation.
#
# The SSH host keys stay: cloud-init replaces them on the first boot of a new
# instance, but not on a reboot of this one, which would lock you out of it.
set -euo pipefail

MODE="clean"
ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --check)   MODE="check" ;;
    --yes|-y)  ASSUME_YES=1 ;;
    --help|-h) sed -n '2,5p' "$0" | sed -E 's/^# ?//'; exit 0 ;;
    *)         echo "Unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run this with sudo: sudo $0${*:+ $*}" >&2
  exit 1
fi

TARGET_USER="${SUDO_USER:-exouser}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
[[ -n "$TARGET_HOME" && -d "$TARGET_HOME" && "$TARGET_HOME" != "/" ]] \
  || { echo "Can't find a home folder for '$TARGET_USER'." >&2; exit 1; }
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# ---------------------------------------------------------------- refusals
problems=()

if command -v docker >/dev/null 2>&1; then
  # Everything Docker runs here except autoheal and Exosphere's own desktop
  # containers, stopped ones included.
  if ! containers="$(docker ps -a --format '{{.Names}}' 2>/dev/null)"; then
    problems+=("Docker isn't answering, so published dashboards can't be checked for.")
  else
    containers="$(grep -vE '^(dashboard-autoheal|guacamole-.*)$' <<<"$containers" | tr '\n' ' ' || true)"
    [[ -z "${containers// /}" ]] \
      || problems+=("A dashboard or other container is here: ${containers% }. Remove it: docker rm -f ${containers% }")
  fi
fi

while IFS= read -r name; do
  [[ -z "$name" ]] || problems+=("This server has a certificate for $name, and its private key would be copied.")
done < <(find /etc/letsencrypt/live -mindepth 1 -maxdepth 1 -type d -printf '%f\n' 2>/dev/null || true)
[[ ! -f /etc/dashboard-deploy/proxy.env ]] || {
  name="$(sed -n 's/^SERVER_NAME=//p' /etc/dashboard-deploy/proxy.env)"
  [[ -z "$name" ]] || problems+=("The web server is set up for the domain name $name.")
}

[[ ! -d /etc/dashboard-deploy/password ]] \
  || problems+=("The dashboard has a password, which every new server would share. Turn it off: sudo $REPO_DIR/deploy/password.sh --off")

if [[ -n "$(find "$TARGET_HOME/dashboard-projects" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  problems+=("There are projects in $TARGET_HOME/dashboard-projects. Move or delete them.")
fi
if [[ -n "$(find "$REPO_DIR/deploy/app" -mindepth 1 ! -name README.md ! -name .gitkeep -print -quit 2>/dev/null)" ]]; then
  problems+=("There is a project in $REPO_DIR/deploy/app. Move or delete it.")
fi
if grep -qE '^[^#]*[[:space:]]/media/volume/' /etc/fstab; then
  problems+=("/etc/fstab mounts a data volume that other servers won't have.")
fi
if findmnt -rno TARGET | grep -q '^/media/volume/'; then
  problems+=("A data volume is mounted. Detach it in Exosphere first.")
fi

if [[ "${#problems[@]}" -gt 0 ]]; then
  echo "This server isn't ready to become an image. Nothing has been changed."
  echo
  printf '  - %s\n' "${problems[@]}"
  echo
  echo "An image is best made from a fresh instance that has only run setup_image.sh."
  exit 1
fi

# --------------------------------------------------------------- what goes
# Paths that may be absent; removed as they are, never followed.
REMOVE=(
  "$REPO_DIR/deploy/deploy.env"
  "$TARGET_HOME/dashboard-deploy-logs"
  "$TARGET_HOME/.local/state/dashboard-deploy"
  /etc/letsencrypt/accounts
  /var/log/letsencrypt
)
# Every account, not just the one that ran this: cloud-init gives the login key
# to Ubuntu's own `ubuntu` account as well, and to root.
HOMES=(/root)
while IFS=: read -r _ _ uid _ _ home _; do
  [[ "$uid" -ge 1000 && "$uid" -lt 60000 && -d "$home" && "$home" != "/" ]] && HOMES+=("$home")
done < <(getent passwd)
for home in "${HOMES[@]}"; do
  REMOVE+=(
    "$home/.ssh/authorized_keys" "$home/.ssh/known_hosts" "$home/.ssh/known_hosts.old"
    "$home/.bash_history" "$home/.python_history" "$home/.Rhistory" "$home/.lesshst"
    "$home/.viminfo" "$home/.wget-hsts"
    "$home/.git-credentials" "$home/.config/gh" "$home/.docker/config.json" "$home/.netrc"
    "$home/.mozilla" "$home/.config/mozilla" "$home/snap/firefox"
    "$home/.cache" "$home/.local/share/recently-used.xbel" "$home/.local/share/keyrings"
    "$home/.ansible" "$home/.vnc/passwd" "$home/.xsession-errors"
  )
  for f in "$home"/.vnc/*.log; do REMOVE+=("$f"); done
done
# What Exosphere sent this server when it was made: the login key, with whatever
# name or email address is on it. Only these files, not the folder: its record
# of what has run stops cloud-init setting this server up again if it restarts.
for f in /var/lib/cloud/instances/*/{user-data.txt,user-data.txt.i,vendor-data*.txt,vendor-data*.txt.i,cloud-config.txt,obj.pkl}; do
  REMOVE+=("$f")
done
# The web desktop's login. Exosphere writes a new one on every server.
REMOVE+=(/opt/guacamole/config/user-mapping.xml)

found=()
for f in "${REMOVE[@]}"; do
  [[ -e "$f" || -L "$f" ]] && found+=("$f")
done

# Keys someone generated here aren't ours to guess about.
private_keys="$(find "${HOMES[@]/%//.ssh}" -maxdepth 1 -type f -name 'id_*' ! -name '*.pub' 2>/dev/null || true)"
if [[ -n "$private_keys" ]]; then
  echo "This server isn't ready to become an image. Nothing has been changed."
  echo
  echo "  - A private SSH key is here and would be copied. Move or delete it:"
  while IFS= read -r f; do echo "      $f"; done <<<"$private_keys"
  exit 1
fi

echo "Nothing here needs keeping. These will be deleted:"
printf '    %s\n' "${found[@]+"${found[@]}"}"
echo "    everything in /var/log, downloaded package files, the machine ID"
echo "    and $TARGET_USER's password is locked (Exosphere sets a new one on each server)"
echo
echo "Docker images that will be part of the image (none should be somebody's project):"
docker images --format '    {{.Repository}}:{{.Tag}}  {{.Size}}' 2>/dev/null || true

if [[ "$MODE" == "check" ]]; then
  echo
  echo "Check only: nothing has been changed."
  exit 0
fi

echo
echo "This removes every way to log in here: SSH keys, the password, the Web Shell and"
echo "the web desktop. The session you're in keeps working until you leave it."
if [[ "$ASSUME_YES" -eq 0 ]]; then
  [[ -t 0 ]] || { echo "No terminal to confirm on. Re-run with --yes." >&2; exit 1; }
  read -rp "Type 'clean' to go ahead: " reply
  [[ "$reply" == "clean" ]] || { echo "Stopped. Nothing has been changed."; exit 1; }
fi

# ------------------------------------------------------------------- clean
for f in "${found[@]+"${found[@]}"}"; do rm -rf -- "$f"; done

apt-get clean
# Exosphere's password for this server would otherwise work on a new one until
# it has set another. Logging in with a key still works while it's locked.
passwd -l "$TARGET_USER" >/dev/null

# Logs hold the addresses people connected from, and Exosphere's setup writes
# the password into them. This server runs on until the image is taken, so
# whatever would write one stops first: otherwise the end of this very session,
# with its address, is in the image. The web server too, for its visitors. The
# journal can't stop, so it moves to memory. All of it is back at the next boot.
systemctl stop nginx.service rsyslog.service syslog.socket >/dev/null 2>&1 || true
journalctl --relinquish-var >/dev/null 2>&1 || true
find /var/log/journal -type f -delete 2>/dev/null || true
find /var/log -type f \( -name '*.gz' -o -name '*.[0-9]' -o -name '*.old' \) -delete 2>/dev/null || true
find /var/log -type f -exec truncate -s 0 {} + 2>/dev/null || true
find /var/lib/docker/containers -name '*-json.log' -type f -exec truncate -s 0 {} + 2>/dev/null || true

# Empty, not missing: systemd writes a new ID at the next boot of an empty
# file. Two servers with one ID can be handed the same network address.
truncate -s 0 /etc/machine-id
[[ -L /var/lib/dbus/machine-id ]] || rm -f /var/lib/dbus/machine-id

echo
echo "Clean. Now, without opening the desktop or publishing anything:"
echo "  1. Clear this shell's own history:   unset HISTFILE; exit"
echo "  2. In Exosphere, create the image from this instance."
