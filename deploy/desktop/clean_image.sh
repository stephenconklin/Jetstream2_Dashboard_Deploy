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
for home in "$TARGET_HOME" /root; do
  REMOVE+=(
    "$home/.ssh/authorized_keys" "$home/.ssh/known_hosts" "$home/.ssh/known_hosts.old"
    "$home/.bash_history" "$home/.python_history" "$home/.Rhistory" "$home/.lesshst"
    "$home/.viminfo" "$home/.wget-hsts"
    "$home/.git-credentials" "$home/.config/gh" "$home/.docker/config.json" "$home/.netrc"
    "$home/.mozilla" "$home/.config/mozilla" "$home/snap/firefox"
    "$home/.cache" "$home/.local/share/recently-used.xbel" "$home/.local/share/keyrings"
  )
done
for f in "$TARGET_HOME"/.vnc/passwd "$TARGET_HOME"/.vnc/*.log; do REMOVE+=("$f"); done

found=()
for f in "${REMOVE[@]}"; do
  [[ -e "$f" || -L "$f" ]] && found+=("$f")
done

# Keys someone generated here aren't ours to guess about.
private_keys="$(find "$TARGET_HOME/.ssh" /root/.ssh -maxdepth 1 -type f -name 'id_*' ! -name '*.pub' 2>/dev/null || true)"
if [[ -n "$private_keys" ]]; then
  echo "This server isn't ready to become an image. Nothing has been changed."
  echo
  echo "  - A private SSH key is here and would be copied. Move or delete it:"
  while IFS= read -r f; do echo "      $f"; done <<<"$private_keys"
  exit 1
fi

echo "Nothing here needs keeping. These will be deleted:"
printf '    %s\n' "${found[@]+"${found[@]}"}"
echo "    system and nginx logs, downloaded package files, the machine ID"
echo
echo "Docker images that will be part of the image (none should be somebody's project):"
docker images --format '    {{.Repository}}:{{.Tag}}  {{.Size}}' 2>/dev/null || true

if [[ "$MODE" == "check" ]]; then
  echo
  echo "Check only: nothing has been changed."
  exit 0
fi

echo
echo "This removes the SSH keys that let you log in here. The session you're in keeps"
echo "working; after it, use Exosphere's Web Shell."
if [[ "$ASSUME_YES" -eq 0 ]]; then
  [[ -t 0 ]] || { echo "No terminal to confirm on. Re-run with --yes." >&2; exit 1; }
  read -rp "Type 'clean' to go ahead: " reply
  [[ "$reply" == "clean" ]] || { echo "Stopped. Nothing has been changed."; exit 1; }
fi

# ------------------------------------------------------------------- clean
for f in "${found[@]+"${found[@]}"}"; do rm -rf -- "$f"; done

apt-get clean
journalctl --rotate >/dev/null 2>&1 || true
journalctl --vacuum-time=1s >/dev/null 2>&1 || true
find /var/log/nginx -type f -name '*.log' -exec truncate -s 0 {} + 2>/dev/null || true
find /var/log/nginx -type f -name '*.gz' -delete 2>/dev/null || true

# Empty, not missing: systemd writes a new ID at the next boot of an empty
# file. Two servers with one ID can be handed the same network address.
truncate -s 0 /etc/machine-id
[[ -L /var/lib/dbus/machine-id ]] || rm -f /var/lib/dbus/machine-id

echo
echo "Clean. Now, without opening the desktop or publishing anything:"
echo "  1. Clear this shell's own history:   unset HISTFILE; exit"
echo "  2. In Exosphere, create the image from this instance."
