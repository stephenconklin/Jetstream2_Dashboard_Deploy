#!/usr/bin/env bash
# Where the app container binds, and how to health-check it — the two facts
# that change when an nginx reverse proxy is in front of the deployment.
#
# Sourced by build_and_run.sh (via common.sh), manage.sh and bootstrap.sh.
# Not meant to be run directly.
#
# ---------------------------------------------------------------------------
# The proxy state file is the single source of truth
# ---------------------------------------------------------------------------
# bootstrap.sh writes /etc/dashboard-deploy/proxy.env when it installs nginx.
# Its presence is what tells build_and_run.sh to publish the container on
# loopback instead of on 0.0.0.0:80, and tells manage.sh which URL to probe.
#
# Deliberately a file rather than a heuristic. The alternatives are all worse:
# sniffing for an nginx process says nothing about whether *this* deployment
# is the one behind it; probing port 80 races with a container that is mid
# restart; and an environment variable is lost the moment a researcher opens a
# different terminal or the GUI relaunches. A file written once by the
# provisioning step is unambiguous, survives reboots, and is trivially
# inspectable when something looks wrong.
#
# Absence of the file means "no proxy" and reproduces the original behaviour
# exactly — direct 0.0.0.0:80 publication. Every deployment made before nginx
# existed therefore keeps working untouched, and so does a local test on a
# laptop, where bootstrap.sh is never run.

# Overridable so the whole proxy path can be exercised without root and
# without touching /etc — set DASHBOARD_PROXY_ENV to a scratch file.
# Several constants and the variables resolve_app_bind() sets are consumed by
# the scripts that source this file, not by this file itself, so the linter
# cannot see their use when checking it on its own terms.
# shellcheck disable=SC2034
PROXY_ENV_FILE="${DASHBOARD_PROXY_ENV:-/etc/dashboard-deploy/proxy.env}"

# The sidecar that restarts a container Docker has marked unhealthy. Named
# here because bootstrap.sh creates it, manage.sh reports on it, and
# common.sh must never mistake it for a stale app container.
AUTOHEAL_CONTAINER="dashboard-autoheal"

# Grace period before a container's health check starts counting failures,
# and the matching window during which the autoheal sidecar ignores everything
# after its own start.
#
# Pinned to `app_init_timeout` in deploy/docker/shiny-server.conf, which is the
# longest startup allowance any of the four frameworks grants itself. A
# geospatial R Shiny worker attaching sf/terra/GDAL/PROJ really does take
# minutes to report "Listening on", and a start period shorter than that
# allowance marks a perfectly healthy app unhealthy while it is still booting —
# which autoheal then "fixes" by restarting it, forever. Raise both together or
# neither.
HEALTH_START_PERIOD="300s"

# Every path under this prefix belongs to the deployment tooling (nginx's own
# health endpoint, the maintenance page) and is not proxied to the app.
# Documented in docs/user-guide/reference/deployment.md so a project knows not to claim it.
DEPLOY_RESERVED_PREFIX="/_deploy/"

# Read one key out of the proxy state file. Parsed rather than sourced: this
# file is read by unprivileged code paths, and `source` on a root-owned file
# is a habit worth not forming. Values are plain and unquoted by construction
# (bootstrap.sh writes them), but strip quotes anyway in case one is edited in
# by hand.
_proxy_env_get() {
  local key="$1"
  [[ -r "$PROXY_ENV_FILE" ]] || return 0
  sed -n "s/^[[:space:]]*${key}=//p" "$PROXY_ENV_FILE" | tail -1 | tr -d '"'"'"
}

# Sets PROXY_ENABLED, APP_BIND_ADDR, APP_HOST_PORT and PROXY_SERVER_NAME from
# the state file, falling back to the pre-nginx defaults when it is absent.
#
# APP_HOST_PORT is the port on the *host*; the port inside the container is
# still container_port_for_framework()'s answer and is unaffected by any of
# this. Keeping the two separate is what lets nginx sit in between without
# every framework's Dockerfile needing to know about it.
resolve_app_bind() {
  PROXY_ENABLED=0
  APP_BIND_ADDR="0.0.0.0"
  APP_HOST_PORT="80"
  PROXY_SERVER_NAME=""

  [[ -r "$PROXY_ENV_FILE" ]] || return 0

  local addr port name
  addr="$(_proxy_env_get APP_BIND_ADDR)"
  port="$(_proxy_env_get APP_HOST_PORT)"
  name="$(_proxy_env_get SERVER_NAME)"

  # A state file that exists but is malformed is a real possibility (a
  # half-finished hand edit), and silently falling back to 0.0.0.0:80 would
  # publish the app straight to the internet — the exact thing the proxy is
  # there to prevent. Refuse instead.
  if [[ ! "$port" =~ ^[0-9]+$ ]] || [[ -z "$addr" ]]; then
    echo "$PROXY_ENV_FILE exists but does not define a usable APP_BIND_ADDR and" >&2
    echo "APP_HOST_PORT. Fix it, or delete it to go back to publishing the app" >&2
    echo "directly on port 80. Re-running 'sudo ./deploy/bootstrap.sh' rewrites it." >&2
    exit 1
  fi

  PROXY_ENABLED=1
  APP_BIND_ADDR="$addr"
  APP_HOST_PORT="$port"
  PROXY_SERVER_NAME="$name"
}

# The URL the app itself answers on, bypassing nginx. Used by the smoke test
# and by manage.sh to tell an app failure apart from a proxy failure.
app_direct_url() {
  echo "http://127.0.0.1:${APP_HOST_PORT}/"
}

# Whether nginx is serving HTTPS under a domain name, per the state file
# bootstrap.sh writes (PUBLIC_SCHEME=https only once a certificate is in use).
public_is_https() {
  [[ "${PROXY_ENABLED:-0}" -eq 1 && -n "${PROXY_SERVER_NAME:-}" \
     && "$(_proxy_env_get PUBLIC_SCHEME)" == "https" ]]
}

# Where password.sh keeps the shared password's nginx settings. bootstrap.sh
# writes this path into the site, so all of them agree on it.
PASSWORD_DIR="${DASHBOARD_PASSWORD_DIR:-/etc/dashboard-deploy/password}"

# Whether visitors are asked for the shared password: on or off.
password_state() {
  if [[ -f "$PASSWORD_DIR/location.conf" ]]; then echo on; else echo off; fi
}

# Where nginx answers, for messages.
public_port_label() {
  if public_is_https; then echo "port 443 (HTTPS; port 80 redirects)"; else echo "port 80"; fi
}

# What the public actually reaches: nginx when it is in front, otherwise the
# container's own published port. Under HTTPS, port 80 only redirects, so the
# real public path is https://<name>/ — probed on this machine with the curl
# options public_curl_args() gives, which also checks the certificate itself,
# so an expired or wrong one shows up as the failure it is.
public_local_url() {
  if public_is_https; then
    echo "https://${PROXY_SERVER_NAME}/"
  elif [[ "${PROXY_ENABLED:-0}" -eq 1 ]]; then
    echo "http://127.0.0.1/"
  else
    echo "http://127.0.0.1:${APP_HOST_PORT}/"
  fi
}

# Extra curl arguments for probing public_local_url(), one per line: under
# HTTPS, resolve the name to this machine, so the probe tests this server
# rather than wherever DNS points from here (and works before DNS has
# propagated). Nothing otherwise.
public_curl_args() {
  if public_is_https; then
    printf '%s\n' --resolve "${PROXY_SERVER_NAME}:443:127.0.0.1"
  fi
}

# HTTP status for a URL, or 000 if nothing answered at all. Never fails: the
# whole point is to report unreachability, not to exit on it.
#
# The `|| echo` fallback that would be the obvious way to write this is a
# trap: on a refused connection curl prints "000" via -w AND exits non-zero,
# so the fallback appends a second one and the result reads "000000".
# http_code URL [TIMEOUT [extra curl args...]]
http_code() {
  command -v curl >/dev/null 2>&1 || { echo "000"; return 0; }
  local url="$1" timeout="${2:-8}" code
  shift; [[ $# -gt 0 ]] && shift
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$timeout" "$@" "$url" 2>/dev/null)" || true
  echo "${code:-000}"
}

# Whether a status means the app is up. Any answer below 500 does, by the same
# reasoning as app_health_cmd() below: a login page is a 401.
http_code_is_alive() {
  [[ "$1" =~ ^[1-4][0-9][0-9]$ ]]
}

# IDs of containers publishing a given HOST port, one per line.
#
# Deliberately NOT `docker ps --filter publish=<port>`. What that filter
# matches is not reliably the host port across Docker versions, and both ways
# of getting it wrong are serious: too narrow and a stale container keeps the
# port, so nginx can never bind it and the provision fails half-done; too
# broad and `docker rm -f` destroys an unrelated container — which on a
# Jetstream2 desktop instance can be the Guacamole server the researcher is
# connected through, killing the session that is running the deploy.
#
# Reading .HostConfig.PortBindings makes the question unambiguous: it is the
# host side by definition, it is what the container was created with, and
# unlike .NetworkSettings.Ports it is still populated for a stopped container
# — which is exactly one of the cases this has to catch.
containers_publishing_host_port() {
  local want="$1" cid
  for cid in $(docker ps -aq 2>/dev/null); do
    if docker inspect -f \
         '{{range $p, $b := .HostConfig.PortBindings}}{{range $b}}{{.HostPort}}{{"\n"}}{{end}}{{end}}' \
         "$cid" 2>/dev/null | grep -qx -- "$want"; then
      echo "$cid"
    fi
  done
}

# Container names for the IDs above, space-separated, for messages. Names
# rather than 64-char IDs: the point of the message is to say which app is
# being replaced.
container_names_for_ids() {
  local cid names=""
  for cid in "$@"; do
    names+="$(docker inspect -f '{{.Name}}' "$cid" 2>/dev/null | sed 's|^/||') "
  done
  echo "${names% }"
}

# Docker health-check command for a framework, run *inside* the container.
#
# Not a HEALTHCHECK line in each Dockerfile, which is the more obvious place
# for it, for two reasons. The port is only known at deploy time (CONTAINER_PORT
# can override the framework default), and python:3.11-slim ships neither curl
# nor wget — so three of the four images would have to grow a package purely
# to be checkable. Passing it to `docker run --health-cmd` instead keeps the
# images unchanged and the port correct.
#
# Checks `/` rather than a `/health` route: the app is an arbitrary project
# dropped in by a researcher and is guaranteed to expose no such route. That
# makes this a LIVENESS check only — same limitation run_smoke_test() carries.
# A framework that catches an exception and renders it as a page still answers
# 200 and still reads as healthy.
#
# Any status below 500 counts as alive, including a 404: an app that serves its
# real UI from a sub-path is unusual but legitimate, and restarting it forever
# over a 404 at `/` would be worse than not checking at all.
app_health_cmd() {
  local fw="$1" port="$2"
  case "$fw" in
    r-shiny)
      # Dockerfile.r-shiny installs curl for the Shiny Server .deb download,
      # so it is always present in this image.
      #
      # 503 is Shiny Server at its visitor limit (simple_scheduler in
      # shiny-server.conf). Counting that as a failure would have autoheal
      # restart a dashboard, and disconnect everyone, for being popular.
      echo "code=\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 http://127.0.0.1:${port}/); [ \"\$code\" -ge 100 ] && { [ \"\$code\" -lt 500 ] || [ \"\$code\" -eq 503 ]; }"
      ;;
    dash|python-shiny|streamlit)
      # Python is guaranteed by the base image these three build on.
      cat <<PYCHECK
python -c "
import sys, urllib.error, urllib.request
try:
    code = urllib.request.urlopen('http://127.0.0.1:${port}/', timeout=20).status
except urllib.error.HTTPError as exc:
    code = exc.code
except Exception:
    sys.exit(1)
sys.exit(0 if code < 500 else 1)
"
PYCHECK
      ;;
    *)
      echo "app_health_cmd: unknown framework '$fw'" >&2
      return 1
      ;;
  esac
}
