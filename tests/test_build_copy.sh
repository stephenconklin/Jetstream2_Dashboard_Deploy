#!/usr/bin/env bash
# How the build's copy of an R project is prepared: what is added, left out or
# changed so that Shiny Server runs the right file. The copy is only made and
# looked at here, not built.
# shellcheck source-path=SCRIPTDIR
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

SHINY='library(shiny)\nshinyApp(ui, server)\n'

# Prepares a copy of the current project and prints what's in it.
prepare() {
  COPY="$WORK/copy"
  rm -rf "$COPY"
  mkdir -p "$COPY"
  cp -R "$PROJECT" "$COPY/app"
  cp "$REPO/deploy/docker/shiny-server.conf" "$COPY/"
  # shellcheck disable=SC2034,SC1090  # read by the functions called below
  RESULT="$(
    set -euo pipefail
    TOOLING_DIR="$REPO/deploy"
    for lib in common detect_framework check_code deps base_image; do source "$TOOLING_DIR/lib/$lib.sh"; done
    PROJECT_DIR="$PROJECT" FRAMEWORK="" ENTRY_FILE="${1:-}" DATA_SUBDIR=data DATA_DIR=""
    detect_framework
    find_renv_lock
    prepare_r_build_copy "$COPY/app" 2>/dev/null
    cd "$COPY"
    find app -type f | sort
    grep app_dir shiny-server.conf
    for f in app/app.R app/.Rprofile app/index.Rmd; do [[ -f "$f" ]] && sed "s|^|$f: |" "$f"; done
    true
  )"
}

project plain; file app.R "$SHINY"
prepare
check_output "$RESULT" 'app_dir /srv/shiny-server;' 'app/app.R: shinyApp' '!dashboard-start'

project other-name; file water.R "$SHINY"
prepare
check_output "$RESULT" 'app/app.R: shiny::shinyAppFile\("water.R"\)' '^app/water.R$'

project no-shinyapp-call; file water.R 'ui <- 1\nserver <- 2\n'
prepare water.R
check_output "$RESULT" 'app/app.R: source\("water.R"' 'app/app.R: shiny::shinyApp\(ui'

project subfolder; file app/app.R "$SHINY"; file app/renv.lock '{}\n'
prepare
check_output "$RESULT" 'app/app.R: shiny::shinyAppFile\("app/app.R"\)' '^app/renv.lock$'

project pair-in-subfolder; file app/ui.R 'x\n'; file app/server.R 'x\n'
prepare
check_output "$RESULT" 'app/app.R: shiny::shinyAppDir\("app"\)' '^app/app/server.R$'

project leftover-server; file app.R "$SHINY"; file server.R 'x\n'
prepare
check_output "$RESULT" '!^app/server.R$' '!dashboard-start'

project server-is-used; file app.R 'source("server.R", local = TRUE)\nshinyApp(ui, server)\n'
file server.R 'x\n'; file .Rprofile 'options(x = 1)\n'; file .Renviron 'A=1\n'
prepare
check_output "$RESULT" '^app/server.R$' '^app/dashboard-start/app.R$' '^app/dashboard-start/.Rprofile$' \
                       '^app/dashboard-start/.Renviron$' 'app_dir /srv/shiny-server/dashboard-start;'

project renv-profile; file app.R "$SHINY"; file .Rprofile 'source("renv/activate.R")\noptions(x = 1)\n'
prepare
check_output "$RESULT" 'Rprofile: # Disabled' 'Rprofile: options'

project chosen-rmd
for name in a b index; do file "$name.Rmd" "---\ntitle: $name\nruntime: shiny\n---\n"; done
prepare b.Rmd
check_output "$RESULT" 'index.Rmd: title: b' '^app/_index.Rmd$' '^app/b.Rmd$'

# The researcher's own folder is never changed.
CHECKS=$((CHECKS + 1))
[[ "$(find "$PROJECT" -type f | wc -l | tr -d ' ')" == 3 ]] || fail "the project folder was changed"

finish
