#!/usr/bin/env bash
# When persist_mount.sh adds a line to /etc/fstab and when it must not, on a
# made-up fstab with stand-ins for the commands that ask about real disks.
# shellcheck source-path=SCRIPTDIR
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
PROJECT="$WORK/persist"
mkdir -p "$WORK/bin"
export PERSIST_MOUNT_FSTAB="$WORK/fstab" FAKE_EXOSPHERE FAKE_WHERE
UUID="11111111-2222-3333-4444-555555555555"

fake() { printf '#!/bin/sh\n%s\n' "$2" > "$WORK/bin/$1"; chmod +x "$WORK/bin/$1"; }
fake id 'echo 0'
fake blkid 'echo /dev/sdz'
# shellcheck disable=SC2016  # for the stand-in to expand
fake systemctl '[ "$1" != is-active ] || [ "$3" = "automount-volume@$FAKE_EXOSPHERE.service" ]'
fake findmnt "case \"\$*\" in
  *TARGET*) echo \"\$FAKE_WHERE\" ;; *SOURCE*) echo /dev/sdz ;; *UUID*) echo $UUID ;; esac"
export PATH="$WORK/bin:$PATH"

# attempt FOLDER EXIT LINES REGEX : lines about the volume in fstab afterwards
attempt() {
  local out code=0 lines
  out="$("$REPO/deploy/lib/persist_mount.sh" "$UUID" "$1" ext4 2>&1)" || code=$?
  lines="$(grep -c "^UUID=$UUID" "$WORK/fstab" || true)"
  CHECKS=$((CHECKS + 3))
  [[ "$code" -eq "$2" ]] || fail "$1: exit $code, not $2: $out"
  [[ "$lines" -eq "$3" ]] || fail "$1: $lines lines, not $3: $out"
  grep -Eq "$4" <<< "$out" || fail "$1: no $4 in: $out"
}

echo "/dev/root / ext4 defaults 0 1" > "$WORK/fstab"
FAKE_WHERE="$WORK/vol"

FAKE_EXOSPHERE=sdz
attempt "$WORK/vol"   0 0 'Exosphere already mounts'
attempt "$WORK/other" 1 0 "at $WORK/vol\$"

# Another volume being Exosphere's says nothing about this one.
FAKE_EXOSPHERE=sdy
attempt "$WORK/vol"   0 1 'Done\.'
attempt "$WORK/vol"   0 1 'Already set up'
CHECKS=$((CHECKS + 1))
grep -q '^/dev/root / ext4' "$WORK/fstab" || fail "the existing line was lost"
finish
