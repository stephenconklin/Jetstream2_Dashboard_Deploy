#!/usr/bin/env bash
# Put one shared password in front of the dashboard, or take it away.
#
#   sudo ./deploy/password.sh --set     # reads the password from its input
#   sudo ./deploy/password.sh --off
#   ./deploy/password.sh --status       # password=on or password=off
#
# nginx asks for it, so it works the same for every framework and the app's
# code doesn't change. The browser's own sign-in box appears; the username is
# always "guest". It takes effect at once and outlasts republishing, restarts
# and a change of domain name.
#
# After signing in, a cookie lets the visitor in. Without it, a dashboard's
# live connection (a WebSocket) would depend on the browser repeating the
# password there, which Safari doesn't reliably do. The cookie is a random
# value replaced with each new password, so changing it signs everyone out.
#
# This keeps a dashboard from the public. It isn't a login per person, and over
# http:// the password can be read on the way.
#
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/proxy.sh"

NGINX_SITE="${NGINX_SITE:-/etc/nginx/sites-available/dashboard}"
USERNAME="guest"

die() { printf 'FAILED %s\n' "$*" >&2; exit 1; }

case "${1:-}" in
  --set|--off) MODE="$1" ;;
  --status)    echo "password=$(password_state)"; exit 0 ;;
  --help|-h)   sed -n '2,6p' "$0" | sed -E 's/^# ?//'; exit 0 ;;
  *)           echo "Use --set, --off or --status (try --help)." >&2; exit 2 ;;
esac

[[ "$EUID" -eq 0 ]] || die "Must run as root:  sudo $0 $MODE"

NEW_PASSWORD=""
if [[ "$MODE" == "--set" ]]; then
  # From standard input, never an argument: arguments show in the process list
  # and in the shell's history.
  if [[ -t 0 ]]; then
    read -rsp "New password for the dashboard: " NEW_PASSWORD; echo
  else
    IFS= read -r NEW_PASSWORD || true
  fi
  [[ "${#NEW_PASSWORD}" -ge 8 ]] \
    || die "The password needs at least 8 characters. Nothing has been changed."
  [[ "${#NEW_PASSWORD}" -le 128 ]] \
    || die "The password can't be longer than 128 characters. Nothing has been changed."
  # Printable ASCII only: browsers disagree about how to send anything else.
  # LC_ALL=C makes the range mean bytes.
  if ! (LC_ALL=C; [[ "$NEW_PASSWORD" =~ ^[\ -~]+$ ]]); then
    die "The password can only use plain letters, digits and symbols, without accents.
Nothing has been changed."
  fi
  [[ "$NEW_PASSWORD" != " "* && "$NEW_PASSWORD" != *" " ]] \
    || die "The password can't start or end with a space. Nothing has been changed."
fi

resolve_app_bind
if [[ "$PROXY_ENABLED" -ne 1 ]] || ! command -v nginx >/dev/null 2>&1; then
  die "This server has no nginx in front of the dashboard to ask for a password.
Run once:  sudo $SCRIPT_DIR/bootstrap.sh"
fi
if [[ "$MODE" == "--set" ]] && ! grep -qF "$PASSWORD_DIR/" "$NGINX_SITE" 2>/dev/null; then
  die "This server was set up before dashboards could have a password.
Run this once, then try again:  sudo $SCRIPT_DIR/bootstrap.sh
Nothing has been changed."
fi

# What's there now, put back if anything below goes wrong, Ctrl-C included.
BACKUP="$(mktemp -d)"
[[ ! -d "$PASSWORD_DIR" ]] || cp -a "$PASSWORD_DIR" "$BACKUP/was"
DONE=0
on_exit() {
  if [[ "$DONE" -eq 0 ]]; then
    rm -rf "$PASSWORD_DIR"
    [[ ! -d "$BACKUP/was" ]] || cp -a "$BACKUP/was" "$PASSWORD_DIR"
    if nginx -t >/dev/null 2>&1; then systemctl restart nginx >/dev/null 2>&1 || true; fi
  fi
  rm -rf "$BACKUP"
}
trap on_exit EXIT
trap 'exit 130' INT TERM

if [[ "$MODE" == "--off" ]]; then
  rm -rf "$PASSWORD_DIR"
else
  HASH="$(printf '%s\n' "$NEW_PASSWORD" | openssl passwd -6 -stdin)"
  # 32 characters: 64 don't fit nginx's default map_hash_bucket_size.
  TOKEN="$(openssl rand -hex 16)"
  [[ "$HASH" == \$6\$* && "${#TOKEN}" -eq 32 ]] || die "Couldn't prepare the password (openssl)."
  # The folder can be listed by anyone, which is how --status works without
  # root. What's in the files can't be read: the token is as good as the
  # password.
  install -d -m 0755 "$PASSWORD_DIR"
  install -m 0640 -g www-data /dev/null "$PASSWORD_DIR/users"
  install -m 0600 /dev/null "$PASSWORD_DIR/http.conf"
  install -m 0600 /dev/null "$PASSWORD_DIR/location.conf"
  printf '%s:%s\n' "$USERNAME" "$HASH" > "$PASSWORD_DIR/users"

  cat > "$PASSWORD_DIR/http.conf" <<EOF
# Written by deploy/password.sh. Don't edit: set the password again instead.
# This machine's own checks (manage.sh health) aren't asked. They connect from
# 127.0.0.1, which nobody outside can.
map \$remote_addr \$dashboard_ask {
    default   "Dashboard";
    127.0.0.1 off;
}
map \$cookie_dashboard_access \$dashboard_realm {
    default  \$dashboard_ask;
    "$TOKEN" off;
}
map \$scheme \$dashboard_cookie_secure {
    default "";
    https   "; Secure";
}
# Empty, so no header at all, for a browser that already has it.
map \$cookie_dashboard_access \$dashboard_set_cookie {
    default  "dashboard_access=$TOKEN; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax\$dashboard_cookie_secure";
    "$TOKEN" "";
}
EOF
  cat > "$PASSWORD_DIR/location.conf" <<EOF
# Written by deploy/password.sh. Don't edit: set the password again instead.
auth_basic \$dashboard_realm;
auth_basic_user_file $PASSWORD_DIR/users;
# Without "always", which is what keeps it off the 401 a stranger gets.
add_header Set-Cookie \$dashboard_set_cookie;
# An add_header here replaces the site's own, so they're repeated.
add_header X-Content-Type-Options nosniff always;
add_header Referrer-Policy strict-origin-when-cross-origin always;
# The app has no use for the shared password.
proxy_set_header Authorization "";
EOF
fi

nginx -t >"$BACKUP/test" 2>&1 \
  || die "nginx refused the new settings, so nothing has been changed:
$(cat "$BACKUP/test")"
# Restarted, not reloaded: a reload leaves live dashboards on the old settings
# for as long as their pages stay open.
systemctl restart nginx || die "nginx didn't restart, so nothing has been changed."

# Ask as a visitor would, by this machine's own address, since 127.0.0.1 is let
# in. 401 is nginx asking. An app that isn't running doesn't matter: nginx asks
# before it tries the app.
address="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -m1 -E '^[0-9]+(\.[0-9]+){3}$' || true)"
if [[ "$MODE" == "--set" && -n "$address" ]]; then
  if public_is_https; then
    visit=(--resolve "${PROXY_SERVER_NAME}:443:$address" "https://${PROXY_SERVER_NAME}/")
  else
    visit=("http://$address/")
  fi
  code=000
  for _ in 1 2 3 4 5; do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${visit[@]}" || true)"
    [[ "$code" != "401" ]] || break
    sleep 1
  done
  [[ "$code" == "401" ]] \
    || die "The dashboard didn't ask for the password (HTTP $code), so it has been put back as it was."
fi

DONE=1
if [[ "$MODE" == "--off" ]]; then
  echo "The dashboard no longer asks for a password."
else
  echo "The dashboard now asks for a password. The username is $USERNAME."
  public_is_https || echo "Its address is http://, so the password can be read on the way. HTTPS prevents that:
  sudo $SCRIPT_DIR/bootstrap.sh --set-domain <name>"
fi
