#!/usr/bin/env bash
# Make a mounted storage volume come back automatically after a reboot, by
# adding it to /etc/fstab.
#
#   sudo persist_mount.sh <uuid> <mountpoint> <fstype>
#   persist_mount.sh --check <uuid> <mountpoint>    (no root needed)
#
# Run as root, normally via pkexec from the GUI.
#
# This is a script rather than a few calls from the GUI for one reason:
# a bad /etc/fstab can leave an instance unbootable, dropped to an emergency
# console that a remote-desktop-only researcher has no way to reach. That
# makes atomic rollback mandatory, and rollback is trivial to express here
# and easy to get wrong spread across GUI callbacks.
#
# Two safety properties are non-negotiable:
#   * `nofail` — so a detached or renamed volume never blocks boot.
#   * validate, then swap in, then test — the new line is checked with
#     `findmnt --verify` before /etc/fstab is touched, the finished file is
#     moved into place in one step, and the original is put back if the mount
#     fails or this script is interrupted before it has finished.
set -euo pipefail

usage() {
  echo "usage: persist_mount.sh <uuid> <mountpoint> <fstype>" >&2
  echo "       persist_mount.sh --check <uuid> <mountpoint>" >&2
  exit 2
}

# Overridable only so the idempotency and validation logic can be exercised
# against a fixture file during development. Nothing sets it in normal use,
# and overriding it doesn't grant anything: the write path already requires
# root, and anyone who is root can edit /etc/fstab directly anyway.
FSTAB="${PERSIST_MOUNT_FSTAB:-/etc/fstab}"

# Mount options, in full:
#   defaults                     - rw, suid, dev, exec, auto, nouser, async
#   nofail                       - boot even if the volume is missing
#   x-systemd.device-timeout=10s - and don't spend 90s waiting for it first;
#                                  nofail alone still lets systemd block on
#                                  the default device timeout at boot
MOUNT_OPTS="defaults,nofail,x-systemd.device-timeout=10s"

# How fstab already treats this volume. Both the volume and the folder have to
# match for it to be set up: a line for the same folder naming another volume
# (one since deleted and replaced, typically) mounts nothing after a reboot,
# silently, because of nofail. Prints one of:
#   persisted        this volume, at this folder
#   elsewhere <dir>  this volume, at another folder
#   stale            this folder, for a volume that isn't attached any more
#   taken            this folder, for something else that IS here
#   not-persisted    neither
fstab_state() {
  local uuid="$1" mountpoint="$2" other
  [[ -r "$FSTAB" ]] || { echo "not-persisted"; return 0; }
  if awk -v u="UUID=$uuid" -v m="$mountpoint" \
       '$1 == u && $2 == m { f = 1 } END { exit !f }' "$FSTAB"; then
    echo "persisted"; return 0
  fi
  other="$(awk -v u="UUID=$uuid" '$1 == u { print $2; exit }' "$FSTAB")"
  [[ -z "$other" ]] || { echo "elsewhere $other"; return 0; }
  other="$(awk -v m="$mountpoint" '!/^[[:space:]]*#/ && $2 == m { print $1; exit }' "$FSTAB")"
  if [[ -z "$other" ]]; then
    echo "not-persisted"
  # by-uuid links rather than blkid, which needs root to see every device.
  elif [[ "$other" == UUID=* && ! -e "/dev/disk/by-uuid/${other#UUID=}" ]]; then
    echo "stale"
  else
    echo "taken"
  fi
}

# Whether Exosphere mounted this volume, in which case it does so again at every
# boot and needs no fstab line. Its automount-volume@<device> service stays
# active for a volume it mounted, so that's what is asked, not merely whether
# Exosphere's files are installed: a volume attached another way isn't covered.
exosphere_remounts() {
  local mountpoint="$1" source
  command -v systemctl >/dev/null 2>&1 || return 1
  source="$(findmnt -nro SOURCE --mountpoint "$mountpoint" 2>/dev/null | head -n 1)" || return 1
  exosphere_mounted "$source"
}

# The same for a device, wherever it's mounted.
exosphere_mounted() {
  [[ "$1" == /dev/* ]] || return 1
  systemctl is-active --quiet "automount-volume@${1#/dev/}.service" 2>/dev/null
}

# --check runs unprivileged so the GUI can report the current state without
# provoking a password prompt for a question. A stale line reads as "not
# persisted", since pressing the button is what puts it right.
if [[ "${1:-}" == "--check" ]]; then
  [[ $# -eq 3 ]] || usage
  state="$(fstab_state "$2" "$3")"
  case "$state" in
    persisted)   echo "status=persisted" ;;
    elsewhere*)  echo "status=elsewhere"; echo "where=${state#elsewhere }" ;;
    *)           if exosphere_remounts "$3"; then echo "status=exosphere"
                 else echo "status=not-persisted"; fi ;;
  esac
  exit 0
fi

[[ $# -eq 3 ]] || usage
UUID="$1"
MOUNTPOINT="$2"
FSTYPE="$3"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "This must run as root. The GUI normally does that for you; to do it" >&2
  echo "by hand:  sudo $0 $UUID $MOUNTPOINT $FSTYPE" >&2
  exit 1
fi

# Validate before touching anything. A mountpoint containing whitespace
# cannot be expressed in fstab's field format, and a UUID that doesn't
# resolve would produce an entry for a device that never appears.
[[ "$MOUNTPOINT" == /* ]] || { echo "Mount point must be an absolute path." >&2; exit 1; }
if [[ "$MOUNTPOINT" =~ [[:space:]] ]]; then
  echo "Mount point contains whitespace, which /etc/fstab cannot represent." >&2
  exit 1
fi
if [[ ! "$UUID" =~ ^[A-Za-z0-9-]+$ ]]; then
  echo "'$UUID' doesn't look like a filesystem UUID." >&2
  exit 1
fi
if ! blkid -U "$UUID" >/dev/null 2>&1; then
  echo "No filesystem with UUID $UUID is attached to this machine." >&2
  echo "Attach the volume in Exosphere first, then try again." >&2
  exit 1
fi
[[ -n "$FSTYPE" ]] || { echo "Filesystem type is required." >&2; exit 1; }

state="$(fstab_state "$UUID" "$MOUNTPOINT")"
case "$state" in
  persisted)
    # A researcher who isn't sure whether it worked will press the button
    # again; that must not append a second line.
    echo "Already set up to mount automatically — nothing to change."
    exit 0 ;;
  elsewhere*)
    echo "This volume is already set to mount automatically, at ${state#elsewhere }" >&2
    echo "rather than $MOUNTPOINT. Use that folder for your data. Nothing was changed." >&2
    exit 1 ;;
  taken)
    echo "$FSTAB already mounts something else at $MOUNTPOINT:" >&2
    awk -v m="$MOUNTPOINT" '!/^[[:space:]]*#/ && $2 == m { print "  " $0 }' "$FSTAB" >&2
    echo "Nothing was changed." >&2
    exit 1 ;;
esac

# With a line of ours as well, the volume is mounted twice at boot, and when it
# is detached and attached again Exosphere can't mount it at all: systemd
# already has a unit for that folder, made from the line.
device="$(blkid -U "$UUID")"
if exosphere_mounted "$device"; then
  where="$(findmnt -nro TARGET --source "$device" 2>/dev/null | head -n 1 || true)"
  if [[ "$where" == "$MOUNTPOINT" ]]; then
    echo "Exosphere already mounts this volume at every boot, so it needs no line in"
    echo "$FSTAB. Nothing was changed."
    exit 0
  fi
  echo "Exosphere already mounts this volume at every boot, at ${where:-another folder}" >&2
  echo "rather than $MOUNTPOINT. Use that folder for your data. Nothing was changed." >&2
  exit 1
fi

mounted_uuid="$(findmnt -nro UUID --mountpoint "$MOUNTPOINT" 2>/dev/null | head -1 || true)"
if [[ -n "$mounted_uuid" && "$mounted_uuid" != "$UUID" ]]; then
  echo "A different volume is mounted at $MOUNTPOINT right now. Nothing was changed." >&2
  exit 1
fi

LINE="$(printf 'UUID=%s\t%s\t%s\t%s\t0\t2' "$UUID" "$MOUNTPOINT" "$FSTYPE" "$MOUNT_OPTS")"
BACKUP="${FSTAB}.bak.$(date +%Y%m%d-%H%M%S)"
# In fstab's own folder, so the final mv is a rename: at every moment
# /etc/fstab is either the whole old file or the whole new one.
NEW="$(mktemp "${FSTAB}.new.XXXXXX")"
ONLY="$(mktemp)"
SWAPPED=0
finish() {
  local rc=$?
  trap - EXIT
  rm -f "$NEW" "$ONLY"
  if [[ "$SWAPPED" -eq 1 ]]; then
    echo "Putting the previous $FSTAB back (from $BACKUP)." >&2
    cp -a "$BACKUP" "$NEW" && mv -f "$NEW" "$FSTAB"
    systemctl daemon-reload 2>/dev/null || true
  fi
  exit "$rc"
}
trap finish EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$MOUNTPOINT"

# Check the new line by itself. Checking the whole file would blame it for any
# old problem already in there, and refuse a good volume because of it.
printf '%s\n' "$LINE" > "$ONLY"
if ! findmnt --verify --verbose --tab-file "$ONLY"; then
  echo "The new line didn't pass validation, so nothing was changed." >&2
  exit 1
fi
if ! findmnt --verify --tab-file "$FSTAB" >/dev/null 2>&1; then
  echo "Note: $FSTAB already has another line with a problem. It isn't about this"
  echo "volume and has been left alone. To see it: findmnt --verify"
fi

cp -a "$FSTAB" "$BACKUP"
echo "Backed up $FSTAB to $BACKUP"
cp -a "$FSTAB" "$NEW"
if [[ "$state" == "stale" ]]; then
  echo "Replacing the line for a volume that is no longer attached:"
  awk -v m="$MOUNTPOINT" '!/^[[:space:]]*#/ && $2 == m { print "  " $0 }' "$FSTAB"
  awk -v m="$MOUNTPOINT" '/^[[:space:]]*#/ || $2 != m' "$FSTAB" > "$NEW"
fi
{
  echo ""
  echo "# Added by Jetstream2_Dashboard_Deploy on $(date -Is)"
  printf '%s\n' "$LINE"
} >> "$NEW"

SWAPPED=1
mv -f "$NEW" "$FSTAB"
echo "Added:"
echo "  $LINE"

# systemd generates mount units from fstab at boot and caches them. Without
# a reload, mounting can succeed here while the entry still does nothing at
# the next boot — the classic "it worked when I tested it" failure.
systemctl daemon-reload 2>/dev/null || true

# This entry only, not `mount -a`, which would fail on someone else's line.
# Usually the volume is already mounted and there's nothing to try.
if [[ -z "$mounted_uuid" ]] && ! mount "$MOUNTPOINT"; then
  echo "Mounting with the new entry failed, so it was removed." >&2
  exit 1
fi
SWAPPED=0

echo
echo "Done. $MOUNTPOINT will be mounted automatically after a reboot."
echo "Because 'nofail' is set, the instance will still boot normally even if"
echo "this volume is ever detached."
