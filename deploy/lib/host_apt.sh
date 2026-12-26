#!/usr/bin/env bash
# apt on the HOST, for bootstrap.sh and desktop/setup_image.sh. Sourced.
#
# The image builds have docker/apt_retry.sh; the host needs something
# different, because on a host apt has company. A newly launched instance
# starts installing its own updates within minutes of booting, which is
# exactly when someone runs bootstrap, and a plain apt-get then fails at once
# with "Could not get lock". That process can also hang: on the first test
# instance `apt-get update` from apt-daily.service sat on the lock for 43 days.
# So: wait for the lock, say who has it, and give up with a usable message.

APT_WAIT_SECONDS="${APT_WAIT_SECONDS:-900}"

# "PID, ELAPSED-SECONDS, COMMAND" of the longest-running package process.
# unattended-upgrade-shutdown is excluded: it's a daemon that is always there
# and holds nothing.
_apt_lock_holder() {
  # shellcheck disable=SC2009  # pgrep can't print elapsed time
  ps -eo pid=,etimes=,args= 2>/dev/null \
    | grep -E '(^|[ /])(apt|apt-get|dpkg|unattended-upgrade)( |$)' \
    | grep -v -e 'unattended-upgrade-shutdown' -e "^ *$$ " -e 'grep ' \
    | sort -k2,2nr | head -1 || true
}

# host_apt <apt-get arguments>. Quiet on success apart from apt's own W:/E:
# lines; prints apt's output when it fails. Waits up to APT_WAIT_SECONDS for
# another package process. DPkg::Lock::Timeout alone isn't enough: it doesn't
# cover the package-lists lock that `apt-get update` takes.
host_apt() {
  local log rc deadline told=0 holder pid secs cmd
  log="$(mktemp)"
  deadline=$((SECONDS + APT_WAIT_SECONDS))
  while :; do
    rc=0
    LC_ALL=C apt-get -o DPkg::Lock::Timeout=10 "$@" >"$log" 2>&1 || rc=$?
    if [[ "$rc" -eq 0 ]]; then
      grep -E '^[WE]:' "$log" >&2 || true
      rm -f "$log"
      return 0
    fi
    if ! grep -qE 'Could not get lock|Unable to (acquire|lock)' "$log"; then
      cat "$log" >&2
      rm -f "$log"
      return "$rc"
    fi
    holder="$(_apt_lock_holder)"
    if [[ "$SECONDS" -ge "$deadline" ]]; then
      rm -f "$log"
      echo "Another program has been installing packages for the whole time this waited" >&2
      echo "($((APT_WAIT_SECONDS / 60)) minutes), so nothing could be installed." >&2
      if [[ -n "$holder" ]]; then
        read -r pid secs cmd <<<"$holder"
        echo "  process $pid, running for $((secs / 60)) minutes: $cmd" >&2
      fi
      echo "If it's Ubuntu's own update and it has run for hours, it is stuck. Check with" >&2
      echo "  systemctl status apt-daily.service apt-daily-upgrade.service" >&2
      echo "and, only if apt-daily.service is the stuck one, release it with" >&2
      echo "  sudo systemctl stop apt-daily.service" >&2
      echo "Then run this again." >&2
      return "$rc"
    fi
    if [[ "$told" -eq 0 ]]; then
      echo "    ...  Ubuntu is installing its own updates; waiting up to $((APT_WAIT_SECONDS / 60)) minutes for it" >&2
      told=1
    fi
    sleep 5
  done
}

_tcp_open() { timeout 5 bash -c ": </dev/tcp/$1/$2" 2>/dev/null; }

# Some Jetstream2 instances block outbound port 80 but not 443, and Ubuntu's
# default sources are http://. Switch a mirror to https:// only when its port
# 80 can't be reached and its 443 can, so an ordinary host's sources are left
# alone. An apt proxy makes direct probes meaningless, so leave those alone too.
host_apt_use_https_if_needed() {
  local -a files=()
  local f host
  for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do
    [[ -f "$f" ]] && files+=("$f")
  done
  [[ "${#files[@]}" -gt 0 ]] || return 0
  if apt-config dump 2>/dev/null | grep -qiE '^Acquire::http::Proxy "[^"]'; then
    return 0
  fi
  while IFS= read -r host; do
    [[ -n "$host" ]] || continue
    _tcp_open "$host" 80 && continue
    if _tcp_open "$host" 443; then
      sed -i "s#http://${host//./\\.}/#https://$host/#g" "${files[@]}"
      echo "    ...  port 80 to $host is blocked; using https for its packages" >&2
    fi
  done < <(grep -hvE '^[[:space:]]*#' "${files[@]}" | grep -oE 'http://[A-Za-z0-9.-]+/' \
             | sed -E 's#^http://##; s#/$##' | sort -u)
}
