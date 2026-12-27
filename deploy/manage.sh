#!/usr/bin/env bash
# Look after an already-deployed dashboard: status, logs, restart, stop.
#
#   ./deploy/manage.sh status [--porcelain]
#   ./deploy/manage.sh health [--porcelain]
#   ./deploy/manage.sh url
#   ./deploy/manage.sh logs [N]
#   ./deploy/manage.sh restart
#   ./deploy/manage.sh stop
#   ./deploy/manage.sh disk [--porcelain]
#   ./deploy/manage.sh cleanup [--porcelain]
#   ./deploy/manage.sh report [path]
#
# These are thin wrappers over plain `docker` commands, which still work
# directly and are documented in docs/user-guide/reference/deployment.md — nothing here is
# required to operate a deployment by hand.
#
# It exists because the GUI needs them, and the alternative was Python
# hardcoding the container name, host port 80, and its own copy of
# public_ip(). Deployment knowledge belongs in the shell; this keeps it
# there.
set -euo pipefail

TOOLING_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source-path=SCRIPTDIR
source "$TOOLING_DIR/lib/common.sh"
# Free space, and reclaiming it. Shared with bootstrap.sh so the threshold it
# warns at and the one reported here cannot drift apart.
# shellcheck source-path=SCRIPTDIR
source "$TOOLING_DIR/lib/disk.sh"

CONTAINER_NAME="${CONTAINER_NAME:-dashboard-app}"

# Sets PROXY_ENABLED / APP_BIND_ADDR / APP_HOST_PORT / PROXY_SERVER_NAME, so
# every probe below aims at the port this deployment actually uses instead of
# assuming 80.
resolve_app_bind

usage() {
  echo "usage: manage.sh {status [--porcelain]|health [--porcelain]|url|logs [N]|" >&2
  echo "                  restart|stop|disk [--porcelain]|cleanup [--porcelain]|report [path]}" >&2
  exit 2
}

# Present but not necessarily running; "" when no such container exists (and
# also when the Docker daemon isn't reachable — see docker_field below, which
# is what keeps those two from returning subtly different empty values).
container_state() {
  docker_field "" -f '{{.State.Status}}' "$CONTAINER_NAME"
}

# Whether the app answers HTTP, as opposed to merely having a running
# container. Same distinction run_smoke_test() draws: this is liveness, not
# correctness — a framework that renders its own error page still answers.
#
# Probes the app directly rather than through nginx, deliberately: this
# question is about the app, and routing it through the proxy would report a
# healthy app as broken whenever nginx is the thing that's down. The proxy
# gets its own probe in cmd_health().
container_responding() {
  command -v curl >/dev/null 2>&1 || return 1
  local code
  code="$(http_code "$(app_direct_url)" 5)"
  # 503 is R's Shiny Server turning a visitor away because it's full.
  http_code_is_alive "$code" || [[ "$code" == "503" && "$(container_label framework)" == "r-shiny" ]]
}

# One `dashboard.*` provenance label off the container, or "" when the label
# isn't there — which is the case for anything deployed before run_container()
# started writing them. An absent label is a fact to report, not an error: the
# GUI simply doesn't restore what it can't learn.
container_label() {
  docker_field "" -f "{{index .Config.Labels \"dashboard.$1\"}}" "$CONTAINER_NAME"
}

# The folder of data the dashboard was published with, if it isn't there now:
# its volume was detached, usually. Asked of the container itself, so one from
# before the labels existed is covered. Nothing is printed when it can't be
# told, which includes a folder this account isn't allowed to look inside.
missing_data_dir() {
  local folder parent
  while IFS= read -r folder; do
    [[ -n "$folder" && ! -e "$folder" ]] || continue
    parent="$(dirname "$folder")"
    while [[ ! -e "$parent" && "$parent" != "/" ]]; do parent="$(dirname "$parent")"; done
    if [[ -x "$parent" ]]; then
      echo "$folder"
      return 0
    fi
  done < <(docker inspect -f \
    '{{range .Mounts}}{{if eq .Type "bind"}}{{println .Source}}{{end}}{{end}}' \
    "$CONTAINER_NAME" 2>/dev/null || true)
}

# What to do about it, in one line. $1: the folder.
missing_data_advice() {
  echo "The folder with the dashboard's data isn't there: $1. Its volume was probably detached. Attach it again in Exosphere, then start the dashboard again (./deploy/manage.sh restart). If the volume is already attached, reboot the instance."
}

cmd_status() {
  local porcelain=0
  [[ "${1:-}" == "--porcelain" ]] && porcelain=1

  local state health url created
  state="$(container_state)"
  if [[ -z "$state" ]]; then
    # With no Docker to ask, an empty answer means nobody answered, not that
    # nothing is published.
    state="absent"
    docker info >/dev/null 2>&1 || state="docker-down"
    if [[ "$porcelain" -eq 1 ]]; then
      echo "container=$CONTAINER_NAME"
      echo "state=$state"
      echo "health=unknown"
      echo "url="
      echo "password=$(password_state)"
      echo "created="
      echo "project_dir="
      echo "project_dir_exists=0"
      echo "data_dir="
      echo "data_subdir="
      echo "data_missing="
      echo "framework="
      echo "entry_file="
      echo "deployed_at="
    elif [[ "$state" == "docker-down" ]]; then
      echo "Docker isn't running, or this account can't use it, so there's no telling"
      echo "what's deployed. Try: sudo systemctl restart docker"
    else
      echo "No dashboard is deployed yet (no container named '$CONTAINER_NAME')."
    fi
    return 0
  fi

  if [[ "$state" == "running" ]] && container_responding; then
    health="responding"
  elif [[ "$state" == "running" ]]; then
    health="not-responding"
  else
    health="stopped"
  fi

  created="$(docker inspect -f '{{.Created}}' "$CONTAINER_NAME" 2>/dev/null || true)"
  url=""
  [[ "$health" == "responding" ]] && url="$(public_url)"

  # Where this deployment came from. Written as labels by run_container(); see
  # the comment there for why the container rather than a state file.
  local project_dir data_dir data_subdir framework entry_file deployed_at project_exists
  project_dir="$(container_label project_dir)"
  data_dir="$(container_label data_dir)"
  data_subdir="$(container_label data_subdir)"
  framework="$(container_label framework)"
  entry_file="$(container_label entry_file)"
  deployed_at="$(container_label deployed_at)"
  # Reported separately because the folder can be renamed, moved or deleted
  # after a deploy while the container carries on serving perfectly well from
  # the image. A caller offering to re-publish from that path needs to know.
  local data_missing
  data_missing="$(missing_data_dir)"
  project_exists=0
  [[ -n "$project_dir" && -d "$project_dir" ]] && project_exists=1

  if [[ "$porcelain" -eq 1 ]]; then
    echo "container=$CONTAINER_NAME"
    echo "state=$state"
    echo "health=$health"
    echo "url=$url"
    echo "password=$(password_state)"
    echo "created=$created"
    echo "project_dir=$project_dir"
    echo "project_dir_exists=$project_exists"
    echo "data_dir=$data_dir"
    echo "data_subdir=$data_subdir"
    echo "data_missing=$data_missing"
    echo "framework=$framework"
    echo "entry_file=$entry_file"
    echo "deployed_at=$deployed_at"
  else
    echo "Container: $CONTAINER_NAME"
    echo "State:     $state"
    echo "Health:    $health"
    # `if`, not `[[ … ]] && echo`: under `set -e` a failed test as the last
    # command of a function makes the whole script exit non-zero, and one in
    # the middle of a block stops the rest of the output entirely.
    if [[ -n "$url" ]]; then
      echo "URL:       $url"
    fi
    if [[ -n "$data_missing" ]]; then
      missing_data_advice "$data_missing"
    fi
    if [[ -n "$project_dir" ]]; then
      local missing=""
      if [[ "$project_exists" -ne 1 ]]; then
        missing="  (no longer there)"
      fi
      echo "Published from:"
      echo "  project   ${project_dir}${missing}"
      if [[ -n "$data_dir" ]];    then echo "  data      $data_dir"; fi
      if [[ -n "$framework" ]];   then echo "  framework $framework"; fi
      if [[ -n "$entry_file" ]];  then echo "  main file $entry_file"; fi
      if [[ -n "$deployed_at" ]]; then echo "  published $deployed_at"; fi
    fi
  fi
}

# ---------------------------------------------------------------------------
# health
#
# `status` answers "is it up?". This answers "which layer is broken?", which
# is a different question the moment nginx sits in front: a browser showing
# nothing looks identical whether the proxy is down, the container is down, or
# the app inside it is wedged, and each needs a different fix.
#
# Everything is probed live rather than read from a log. There is no sampler
# daemon in this design, so a stale reading is impossible — the cost is that
# this cannot tell you about a problem that has already passed, only the one
# happening now. `docker logs` remains the record of what happened earlier.
# ---------------------------------------------------------------------------

# First non-empty line of a `docker inspect` field, or a caller-supplied
# default. The plain `cmd || echo default` form is not enough: when the Docker
# daemon isn't reachable, the client writes an empty line to stdout *and*
# exits non-zero, so the result comes back as a blank line followed by the
# default rather than the default alone.
docker_field() {
  local default="$1"; shift
  local out
  out="$(docker inspect "$@" 2>/dev/null | grep -m1 -v '^[[:space:]]*$')" || true
  echo "${out:-$default}"
}

# Docker's own health verdict for the container. "none" when the container
# was started without a health check — which is the case for anything
# deployed before this existed, and is a fact worth reporting rather than
# quietly rendering as unhealthy.
container_health_status() {
  docker_field unknown \
    -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$CONTAINER_NAME"
}

cmd_health() {
  local porcelain=0
  [[ "${1:-}" == "--porcelain" ]] && porcelain=1

  local state health_status restarts started
  state="$(container_state)"
  state="${state:-absent}"
  health_status="none"
  restarts="0"
  started=""
  if [[ "$state" != "absent" ]]; then
    health_status="$(container_health_status)"
    restarts="$(docker_field 0 -f '{{.RestartCount}}' "$CONTAINER_NAME")"
    started="$(docker_field "" -f '{{.State.StartedAt}}' "$CONTAINER_NAME")"
  fi

  # Probe the app directly, and — separately — whatever the public actually
  # reaches. When there's no proxy these are the same URL and the same answer;
  # when there is one, the difference between them is the whole diagnosis.
  local app_code public_code nginx_code="skipped"
  app_code="$(http_code "$(app_direct_url)")"
  # Under HTTPS this is https://<name>/ pinned to this machine (see
  # public_curl_args), so a broken certificate counts as a broken public path.
  local -a public_args=()
  # A read loop, not mapfile: macOS's bash 3.2 has no mapfile.
  local public_arg
  while IFS= read -r public_arg; do public_args+=("$public_arg"); done < <(public_curl_args)
  public_code="$(http_code "$(public_local_url)" 8 "${public_args[@]+"${public_args[@]}"}")"
  if [[ "$PROXY_ENABLED" -eq 1 ]]; then
    nginx_code="$(http_code "http://127.0.0.1${DEPLOY_RESERVED_PREFIX}health" 5)"
  fi

  local nginx_service="not-installed"
  if command -v nginx >/dev/null 2>&1; then
    if command -v systemctl >/dev/null 2>&1; then
      nginx_service="$(systemctl is-active nginx 2>/dev/null || echo inactive)"
    else
      nginx_service="installed"
    fi
  fi

  local autoheal_state
  autoheal_state="$(docker_field absent -f '{{.State.Status}}' "$AUTOHEAL_CONTAINER")"

  # Resource lines, best-effort. `docker stats --no-stream` costs a second or
  # two, which is acceptable for a command a human runs on purpose.
  local mem_usage="unknown" cpu_pct="unknown"
  if [[ "$state" == "running" ]]; then
    local stats
    stats="$(docker stats --no-stream --format '{{.MemUsage}}|{{.CPUPerc}}' "$CONTAINER_NAME" 2>/dev/null || true)"
    if [[ -n "$stats" ]]; then
      mem_usage="${stats%%|*}"
      cpu_pct="${stats##*|}"
    fi
  fi
  local root_disk
  root_disk="$(df -h / 2>/dev/null | awk 'NR==2{print $5" used, "$4" free"}')"

  # One verdict, in the order a person would actually diagnose it: is there a
  # container, is it running, does the app answer, does the proxy answer, does
  # the proxy reach the app.
  local verdict detail data_missing=""
  if [[ "$state" != "absent" ]]; then data_missing="$(missing_data_dir)"; fi
  if ! docker info >/dev/null 2>&1; then
    # Before anything else: with no Docker to ask, "absent" only means
    # nobody answered.
    verdict="docker-down"
    detail="Docker isn't running, or this account can't use it, so the dashboard can't be checked. Try: sudo systemctl restart docker"
    state="unknown"
  elif [[ "$state" == "absent" ]]; then
    verdict="not-deployed"
    detail="No dashboard has been published on this instance yet."
  elif [[ -n "$data_missing" ]]; then
    # Before the rest: whatever else is wrong, this is the likely reason, and
    # starting it again can't work until it's put right.
    verdict="data-missing"
    detail="$(missing_data_advice "$data_missing")"
  elif [[ "$state" == "restarting" || ( "$app_code" == "000" && "$restarts" =~ ^[0-9]+$ && "$restarts" -ge 3 ) ]]; then
    verdict="crash-looping"
    detail="The app starts, stops with an error, and is started again ($restarts times so far). The reason is in 'manage.sh logs'."
  elif [[ "$state" != "running" ]]; then
    verdict="stopped"
    detail="The container exists but is $state. Start it with: docker start $CONTAINER_NAME"
  elif [[ "$app_code" == "000" ]]; then
    verdict="app-not-responding"
    detail="The container is running but the app inside it isn't answering. Check 'manage.sh logs'."
  elif [[ "$app_code" == "503" && "$(container_label framework)" == "r-shiny" ]]; then
    verdict="too-busy"
    detail="The dashboard has as many visitors as it accepts at once, so new ones are turned away until some leave. Restarting it disconnects everyone."
  elif [[ "$app_code" -ge 500 ]]; then
    verdict="app-error"
    detail="The app answers every visit with an error (HTTP $app_code). The reason is in 'manage.sh logs'."
  elif [[ "$PROXY_ENABLED" -eq 1 && "$nginx_code" != "200" ]]; then
    verdict="proxy-down"
    detail="The app is fine, but nginx isn't serving. Try: sudo nginx -t && sudo systemctl restart nginx"
  elif [[ "$public_code" == "000" || "$public_code" -ge 500 ]]; then
    verdict="proxy-cannot-reach-app"
    detail="nginx is up and the app is up, but the proxy can't reach it (HTTP $public_code). Check /var/log/nginx/dashboard.error.log."
  elif [[ "$health_status" == "unhealthy" ]]; then
    verdict="unhealthy"
    detail="The app answers, but Docker's health check is failing. It may be partly wedged."
  else
    verdict="ok"
    detail="The dashboard is up and reachable."
  fi

  if [[ "$porcelain" -eq 1 ]]; then
    echo "verdict=$verdict"
    echo "container=$CONTAINER_NAME"
    echo "state=$state"
    echo "docker_health=$health_status"
    echo "restarts=$restarts"
    echo "started=$started"
    echo "app_http=$app_code"
    echo "public_http=$public_code"
    echo "nginx_http=$nginx_code"
    echo "nginx_service=$nginx_service"
    echo "proxy_enabled=$PROXY_ENABLED"
    echo "app_bind=$APP_BIND_ADDR:$APP_HOST_PORT"
    echo "autoheal=$autoheal_state"
    echo "mem_usage=$mem_usage"
    echo "cpu_pct=$cpu_pct"
    echo "root_disk=$root_disk"
    echo "url=$(public_url)"
    echo "password=$(password_state)"
    echo "data_missing=$data_missing"
    echo "detail=$detail"
    return 0
  fi

  echo "Dashboard health"
  echo "================"
  echo "Verdict:        $verdict — $detail"
  echo
  echo "Container:      $CONTAINER_NAME ($state)"
  echo "  Docker health $health_status"
  echo "  Restarts      $restarts"
  [[ -n "$started" ]] && echo "  Started       $started"
  echo "  Memory        $mem_usage"
  echo "  CPU           $cpu_pct"
  echo
  if [[ "$PROXY_ENABLED" -eq 1 ]]; then
    echo "Serving:        nginx on $(public_port_label)  ->  app on $APP_BIND_ADDR:$APP_HOST_PORT"
    echo "  nginx service $nginx_service"
    echo "  nginx itself  HTTP $nginx_code  (${DEPLOY_RESERVED_PREFIX}health)"
  else
    echo "Serving:        app published directly on $APP_BIND_ADDR:$APP_HOST_PORT (no proxy)"
    echo "                run 'sudo ./deploy/bootstrap.sh' to put nginx in front"
  fi
  echo "  app direct    HTTP $app_code  ($(app_direct_url))"
  echo "  public path   HTTP $public_code  ($(public_local_url))"
  echo "  autoheal      $autoheal_state"
  echo
  echo "Host:"
  echo "  root disk     ${root_disk:-unknown}"
  echo
  echo "URL:            $(public_url)"
  echo "Password:       $(password_state)"
  echo
  # Said explicitly because it is the single most common misreading of a
  # green result, and the same caveat run_smoke_test() carries.
  echo "Note: 'ok' means the dashboard is reachable and answering — not that it is"
  echo "showing the right thing. Shiny and Streamlit render their own errors as a"
  echo "page and still answer 200. Open it in a browser to check that."
}

cmd_url() {
  [[ "$(container_state)" == "running" ]] || {
    echo "The dashboard isn't running." >&2
    exit 1
  }
  public_url
}

cmd_logs() {
  local n="${1:-200}"
  # 2>&1 because `docker logs` forwards the container's stdout and stderr to
  # its own, and most app servers (gunicorn, Shiny Server, Streamlit) log to
  # stderr. Without this, anything capturing only stdout — including the
  # GUI — gets an empty log and looks broken.
  docker logs --tail "$n" "$CONTAINER_NAME" 2>&1

  # R Shiny: the container's own output above is only Shiny Server's. The
  # app's output — including the real error behind the browser's generic
  # "An error has occurred" — goes to one log file per R worker inside the
  # container (kept by `preserve_logs`). Detected by the log folder rather
  # than the framework label, so containers deployed before labels existed
  # are covered too. `|| true` throughout: a stopped container can't be
  # exec'd into, and that mustn't turn a log request into a failure.
  #
  # The newest file alone is not enough. Shiny Server ends a worker once its
  # last browser closes and starts a fresh one on the next visit, as it does
  # after a crash — so by the time someone reloads to look, the newest file
  # holds only the new worker's startup and the output they wanted is in the
  # one before. Show the last few, oldest first, so the newest stays at the
  # bottom where people look.
  local recent f label lines total i=0
  recent="$(docker exec "$CONTAINER_NAME" sh -c \
    'ls -tr /var/log/shiny-server/*.log 2>/dev/null | tail -n 3' 2>/dev/null || true)"
  total="$(printf '%s\n' "$recent" | grep -c . || true)"
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    i=$((i + 1))
    # Earlier sessions only need their ending, which is where an error is.
    if [[ "$i" -eq "$total" ]]; then
      label="latest session"; lines="$n"
    else
      label="an earlier session"; lines=50
    fi
    echo
    echo "----- Your app's own output, $label (${f##*/}) -----"
    docker exec "$CONTAINER_NAME" sh -c \
      "grep -v '^su: ' '$f' | tail -n $lines" 2>&1 || true
  done <<< "$recent"
}

cmd_restart() {
  # Docker's own error for this names neither the volume nor what to do. And
  # if the dashboard is still up on what it had already read, restarting
  # would only take it down.
  local data_missing
  data_missing="$(missing_data_dir)"
  if [[ -n "$data_missing" ]]; then
    missing_data_advice "$data_missing" >&2
    exit 1
  fi
  docker restart "$CONTAINER_NAME" >/dev/null
  echo "Restarted '$CONTAINER_NAME'."
  echo "Give it a few seconds, then reload the page in your browser."
}

cmd_stop() {
  docker stop "$CONTAINER_NAME" >/dev/null
  # Deliberately explicit: --restart unless-stopped means a manual stop
  # persists across reboots, which surprises people who expect the app to
  # come back on its own.
  echo "Stopped '$CONTAINER_NAME'. It will stay stopped, including after a"
  echo "reboot, until you start it again with:  docker start $CONTAINER_NAME"
}

# ---------------------------------------------------------------------------
# disk / cleanup
#
# Running out of disk is the failure researchers are least equipped to
# recognise: it surfaces as a compile or extraction error hundreds of lines
# into a build log, naming a file rather than the disk. bootstrap.sh warns
# about it at provision time; these two verbs are how it stays visible (and
# fixable) afterwards, without anyone needing to know what a dangling image
# is.
# ---------------------------------------------------------------------------

cmd_disk() {
  if [[ "${1:-}" == "--porcelain" ]]; then
    print_disk_porcelain "$CONTAINER_NAME"
  else
    print_disk_human "$CONTAINER_NAME"
  fi
}

cmd_cleanup() {
  local porcelain=0
  [[ "${1:-}" == "--porcelain" ]] && porcelain=1

  local result before after freed
  result="$(reclaim_disk_space)"
  before="${result%%|*}"
  after="$(echo "$result" | cut -d'|' -f2)"
  freed="${result##*|}"

  if [[ "$porcelain" -eq 1 ]]; then
    echo "before_free_gb=$before"
    echo "after_free_gb=$after"
    echo "freed_gb=$freed"
    echo "root_summary=$(disk_root_summary)"
    echo "low_disk=$(disk_is_low)"
    return 0
  fi

  if [[ -n "$freed" ]]; then
    echo "Reclaimed about ${freed}GB — now $(disk_root_summary)."
  else
    echo "Cleanup finished. Now $(disk_root_summary)."
  fi
  echo
  # `builder prune -f` without --all removes only cache nothing refers to any
  # more (cancelled and superseded builds), so the steps a republish of the
  # current dashboard reuses survive it — with BuildKit, the difference
  # between a 10-second republish and a full rebuild.
  echo "Removed leftover build layers and unused build cache. Your dashboard's own"
  echo "image was not touched, so it is still running and can still be restarted,"
  echo "and the cache that makes publishing it again quick was kept."
}

# ---------------------------------------------------------------------------
# report
#
# One file to attach when asking for help. It exists because the alternative
# is asking a researcher to run six commands over a remote desktop and paste
# the output back, which in practice yields a screenshot of part of one of
# them.
#
# Deliberately assembled from the verbs above rather than collecting anything
# new: whatever this reports is something they could have read themselves in
# the GUI, which keeps it honest and keeps it from drifting.
# ---------------------------------------------------------------------------
cmd_report() {
  local out="${1:-}"
  [[ -n "$out" ]] || out="$HOME/dashboard-deploy-logs/report-$(date +%Y%m%d-%H%M%S).txt"
  mkdir -p "$(dirname "$out")"

  {
    echo "Dashboard deploy report"
    echo "Generated: $(date)"
    echo "Host:      $(uname -srm)"
    echo "User:      ${USER:-unknown}"
    echo
    echo "=== health ==="
    cmd_health || true
    echo
    echo "=== disk ==="
    print_disk_human "$CONTAINER_NAME" || true
    echo
    echo "=== containers ==="
    docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}' 2>/dev/null || true
    echo
    echo "=== proxy state ==="
    if [[ -r "$PROXY_ENV_FILE" ]]; then
      cat "$PROXY_ENV_FILE"
    else
      echo "(none — the app publishes directly on port 80)"
    fi
    echo
    echo "=== nginx ==="
    if command -v nginx >/dev/null 2>&1; then
      nginx -v 2>&1 || true
      # Root-owned on a provisioned host. Absent output here is itself a fact
      # worth having, so failure is not an error.
      tail -n 40 /var/log/nginx/dashboard.error.log 2>/dev/null \
        || echo "(could not read /var/log/nginx/dashboard.error.log)"
    else
      echo "(nginx is not installed)"
    fi
    echo
    # The one place that says why a publish failed, once the dashboard from
    # before has been put back.
    local last_publish f
    # Named by date and time, so the last one is the newest.
    last_publish=""
    for f in "$HOME"/dashboard-deploy-logs/deploy-*.log; do
      [[ -f "$f" ]] && last_publish="$f"
    done
    if [[ -n "$last_publish" ]]; then
      echo "=== last publish from the app (end of $last_publish) ==="
      tail -n 100 "$last_publish" 2>/dev/null || true
      echo
    fi
    echo "=== app log (last 200 lines) ==="
    cmd_logs 200 2>&1 || true
  } > "$out" 2>&1

  echo "$out"
}

[[ $# -ge 1 ]] || usage
action="$1"; shift
case "$action" in
  status)  cmd_status "${1:-}" ;;
  health)  cmd_health "${1:-}" ;;
  url)     cmd_url ;;
  logs)    cmd_logs "${1:-}" ;;
  restart) cmd_restart ;;
  stop)    cmd_stop ;;
  disk)    cmd_disk "${1:-}" ;;
  cleanup) cmd_cleanup "${1:-}" ;;
  report)  cmd_report "${1:-}" ;;
  *)       usage ;;
esac
