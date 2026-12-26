#!/usr/bin/env bash
# Framework auto-detection for build_and_run.sh. Content-based, never
# filename-only (an app.py alone is ambiguous across Dash/Python
# Shiny/Streamlit/Flask) — see detect_framework() for the ambiguity/override
# story. Sourced by build_and_run.sh — not meant to be run directly. Uses
# strip_code_comments() from check_code.sh.
#
# Reads PROJECT_DIR, plus two optional overrides from the caller:
#   FRAMEWORK  - force the framework
#   ENTRY_FILE - force the main file: a file directly inside PROJECT_DIR,
#                or for R Shiny a path within it such as app/app.R
#
# Sets on success:
#   FRAMEWORK, ENTRY_POINT_DESC
#   ENTRY_FILE       - the main file, relative to PROJECT_DIR; empty only
#                      while ambiguous. A ui.R/server.R pair is named by its
#                      server.R. For R Shiny it may be in a subfolder, e.g.
#                      app/app.R.
#   R_ENTRY_KIND     - R Shiny only: file | pair | rmd
#   ENTRY_STATE      - conventional | detected | chosen | ambiguous, where
#                      `detected` means an R main file Shiny Server wouldn't
#                      find by itself (the build adds an app.R that runs it),
#                      and `ambiguous` means several files could be the app
#                      and a deploy will refuse to guess until ENTRY_FILE
#                      picks one. FRAMEWORK is then the first candidate's.
#   ENTRY_CANDIDATES - every file that could be the main file, one per line.
#                      Not "/"-separated as it once was: a subfolder path
#                      contains one.

# --- Per-file signals ----------------------------------------------------
# One predicate per framework, each answering "does THIS file look like an
# app?" — shared by auto-detection (which runs them over every file) and by
# an explicit ENTRY_FILE (which runs them over just the chosen one). All of
# them read the code with its comments removed, so a framework that's only
# mentioned in one doesn't count.

# Loads a file's code into CODE_TEXT, once however many predicates ask.
CODE_TEXT=""
CODE_TEXT_FILE=""
load_code() {
  [[ "$CODE_TEXT_FILE" == "$1" ]] && return 0
  CODE_TEXT_FILE="$1"
  CODE_TEXT="$(strip_code_comments "$1" | sed 's/^[0-9]*://' | tr -d '\000\r')"
}

code_has() {
  load_code "$1"
  grep -qaE -- "$2" <<< "$CODE_TEXT"
}

# A shinyApp(...) call. Matches `shiny::shinyApp(` too, since `::` is a word
# boundary.
file_calls_shiny_app() {
  code_has "$1" '\bshinyApp[[:space:]]*\('
}

# A script that builds `ui` and `server` but never hands them to shinyApp()
# — the shape of an app written to be run with "Run App" in RStudio after
# sourcing. Only consulted for a file the user chose explicitly; too weak a
# signal to auto-detect on.
file_defines_ui_and_server() {
  code_has "$1" '^[[:space:]]*ui[[:space:]]*(<-|=)' \
    && code_has "$1" '^[[:space:]]*server[[:space:]]*(<-|=)'
}

# An R Markdown document Shiny runs: `runtime: shiny` (or shinyrmd,
# shiny_prerendered) or `server: shiny` in its front matter.
file_is_shiny_rmd() {
  awk '!open && /^[[:space:]]*$/ { next }
       !open { if ($0 !~ /^[^A-Za-z]*---[[:space:]]*$/) exit 1; open = 1; next }
       /^(---|\.\.\.)[[:space:]]*$/ { exit 1 }
       /^(runtime|server):[[:space:]]*["'"'"']?shiny/ { found = 1; exit 0 }
       /^[^[:space:]]/ { in_server = /^server:/ }
       in_server && /^[[:space:]]+type:[[:space:]]*["'"'"']?shiny/ { found = 1; exit 0 }
       END { exit !found }' < <(tr -d '\r' < "$1")
}

# Creating the app, or handing over its Flask server: only a file that does
# one of these can be a Dash app's main file, while any helper may import
# dash. `import dash_bootstrap_components` alone is neither.
file_builds_dash() {
  code_has "$1" '^[[:space:]]*server[[:space:]]*=[[:space:]]*[A-Za-z_][A-Za-z0-9_]*\.server\b' && return 0
  code_has "$1" '^[[:space:]]*(import|from)[[:space:]].*dash' \
    && code_has "$1" '(^|[^A-Za-z0-9_])(Jupyter)?Dash(Proxy)?[[:space:]]*\('
}

file_is_dash() {
  code_has "$1" '^[[:space:]]*(import[[:space:]]+([A-Za-z0-9_., ]*,[[:space:]]*)?dash([[:space:],.;]|$)|from[[:space:]]+dash[[:space:].])' \
    || file_builds_dash "$1"
}

# Two styles. Core: a top-level `app = App(...)` or `shiny.App(...)`; other
# files may import shiny without being the app. Express: the import is the
# signal, and `shiny run` works out the rest.
file_is_python_shiny() {
  code_has "$1" '^[[:space:]]*(from[[:space:]]+shiny\.express([[:space:].])|import[[:space:]]+shiny\.express|from[[:space:]]+shiny[[:space:]]+import[[:space:]]+.*\bexpress\b)' && return 0
  code_has "$1" '^[[:space:]]*(from[[:space:]]+shiny[[:space:].]|import[[:space:]]+([A-Za-z0-9_., ]*,[[:space:]]*)?shiny([[:space:],.;]|$))' \
    && code_has "$1" '^app[[:space:]]*(:[^=]*)?=[[:space:]]*([A-Za-z_][A-Za-z0-9_]*\.)?App[[:space:]]*\('
}

file_is_streamlit() {
  code_has "$1" '^[[:space:]]*(import[[:space:]]+([A-Za-z0-9_., ]*,[[:space:]]*)?streamlit([[:space:],.;]|$)|from[[:space:]]+streamlit[[:space:].])'
}

# Whether a file name is in a newline-separated list.
listed_in() {
  grep -qxF -- "$1" <<< "$2"
}

# --- R Shiny ------------------------------------------------------------

# The file in a folder with this name in any capitalisation, spelled as it is
# on disk (which matters even where the filesystem ignores it), or nothing.
find_file_ci() {
  find -H "$1" -mindepth 1 -maxdepth 1 -type f -iname "$2" 2>/dev/null | sort | head -n 1 || true
}

# .R files in a folder that call shinyApp() — every file that could plausibly
# be an R Shiny app's main file. ui.R/server.R/global.R are parts of an app
# rather than a whole one, so they're never offered on their own.
list_r_files_with_app() {
  local f
  for f in "$1"/*.R "$1"/*.r; do
    [[ -f "$f" ]] || continue
    case "${f##*/}" in
      [Uu][Ii].[Rr]|[Ss]erver.[Rr]|[Gg]lobal.[Rr]) continue ;;
    esac
    file_calls_shiny_app "$f" && printf '%s\n' "${f##*/}"
  done
  return 0
}

# Top-level Shiny .Rmd files. R Markdown ignores names starting with _.
list_shiny_rmds() {
  local f
  for f in "$PROJECT_DIR"/*.[Rr]md; do
    [[ -f "$f" ]] || continue
    [[ "${f##*/}" == _* ]] && continue
    file_is_shiny_rmd "$f" && printf '%s\n' "${f##*/}"
  done
  return 0
}

# Folders one level down that hold part of an app, or something that isn't
# an app, rather than an app of their own. R/ is the module folder Shiny
# sources automatically, and a golem package's R/run_app.R calls shinyApp()
# inside a function; inst/ has its own golem message in detect_framework().
R_SUBFOLDERS_NOT_APPS=(R renv inst tests testthat www rsconnect packrat)

# The same search one folder down, as "<folder>/<file>" — only consulted when
# the top level has no app at all. Researchers commonly keep the app in its
# own folder beside data/ and config files (app/app.R, run with
# shiny::runApp("app")), and Shiny runs a file from its own folder, so code
# written that way resolves its paths exactly as it did on their machine.
# One level only: deeper, and the odds of picking up a stray example or test
# app outrun the odds of finding the real one.
list_r_subfolder_entry_candidates() {
  local dir name skip server_file
  for dir in "$PROJECT_DIR"/*/; do
    [[ -d "$dir" ]] || continue
    dir="${dir%/}"
    name="${dir##*/}"
    [[ "$name" == "${DATA_SUBDIR:-data}" ]] && continue
    for skip in "${R_SUBFOLDERS_NOT_APPS[@]}"; do
      [[ "$name" == "$skip" ]] && continue 2
    done
    list_r_files_with_app "$dir" | sed "s|^|$(sed_text "$name")/|"
    # A ui.R/server.R pair, named by its server.R.
    server_file="$(find_file_ci "$dir" server.R)"
    if [[ -n "$server_file" && -z "$(find_file_ci "$dir" app.R)" ]] \
       && [[ -n "$(find_file_ci "$dir" ui.R)" || -f "$dir/www/index.html" ]]; then
      printf '%s/%s\n' "$name" "${server_file##*/}"
    fi
  done
  return 0
}

# Text made safe for the replacement half of a sed s||| command.
sed_text() {
  printf '%s' "$1" | sed -e 's/[\\|&]/\\&/g'
}

# app.R, a ui.R/server.R pair, or an R Markdown Shiny document (runtime:
# shiny in its YAML front matter, e.g. a flexdashboard) are the conventions
# Shiny Server understands natively. Beyond those, any top-level .R file that
# calls shinyApp() is accepted under whatever name it has — researchers name
# their app after their project (cc_wq.R, not app.R), and refusing that
# outright was the single most common reason a working app couldn't deploy.
# build_image() supplies the app.R Shiny Server needs in that case.
#
# Sets R_ENTRY (empty when ambiguous), R_KIND, R_STATE, R_CANDIDATES, and
# R_LEVEL (top | subfolder). Returns 1 when there's no R Shiny app.
detect_r_shiny() {
  local rmds server_file
  R_ENTRY=""; R_KIND="file"; R_STATE="conventional"; R_LEVEL="top"
  R_CANDIDATES="$(list_r_files_with_app "$PROJECT_DIR")"
  rmds="$(list_shiny_rmds)"
  server_file="$(find_file_ci "$PROJECT_DIR" server.R)"
  server_file="${server_file##*/}"

  if [[ -f "$PROJECT_DIR/app.R" ]]; then
    R_ENTRY="app.R"
  elif [[ -n "$server_file" ]]; then
    R_ENTRY="$server_file"; R_KIND="pair"
  elif [[ -n "$rmds" ]]; then
    R_KIND="rmd"
    # What R Markdown opens by itself: the only one, or the one named index.
    if [[ "$rmds" != *$'\n'* ]]; then
      R_ENTRY="$rmds"
    else
      R_ENTRY="$(grep -iE '^index\.rmd$' <<< "$rmds" | head -n 1 || true)"
      [[ -n "$R_ENTRY" ]] || R_STATE="ambiguous"
    fi
  elif [[ -n "$R_CANDIDATES" ]]; then
    R_STATE="detected"
  else
    R_CANDIDATES="$(list_r_subfolder_entry_candidates)"
    [[ -n "$R_CANDIDATES" ]] || return 1
    R_STATE="detected"; R_LEVEL="subfolder"
  fi

  if [[ "$R_STATE" == "detected" ]]; then
    if [[ "$R_CANDIDATES" == *$'\n'* ]]; then
      R_STATE="ambiguous"
    else
      R_ENTRY="$R_CANDIDATES"
      case "$R_ENTRY" in */[Ss][Ee][Rr][Vv][Ee][Rr].[Rr]) R_KIND="pair" ;; esac
    fi
  fi

  # The .Rmd files and the pair are choices too, and app.R is one even if its
  # shinyApp() call is shaped oddly enough for the search above to miss it,
  # since Shiny Server will run it anyway.
  [[ -n "$rmds" ]] && R_CANDIDATES="$rmds${R_CANDIDATES:+$'\n'$R_CANDIDATES}"
  if [[ -n "$R_ENTRY" ]] && ! listed_in "$R_ENTRY" "$R_CANDIDATES"; then
    R_CANDIDATES="$R_ENTRY${R_CANDIDATES:+$'\n'$R_CANDIDATES}"
  fi
  return 0
}

describe_r_entry() {
  case "$R_ENTRY_KIND" in
    pair) ENTRY_POINT_DESC="ui.R/server.R"
          [[ "$ENTRY_FILE" == */* ]] && ENTRY_POINT_DESC="ui.R/server.R in ${ENTRY_FILE%/*}/" ;;
    rmd)  ENTRY_POINT_DESC="R Markdown Shiny document ($ENTRY_FILE)" ;;
    *)    ENTRY_POINT_DESC="$ENTRY_FILE" ;;
  esac
  return 0
}

# Auto-detect a geospatial base image from the project's code, unless the
# caller already set BASE_IMAGE explicitly. Best-effort heuristic (a regex
# over source files, not a real dependency graph) — no equivalent concept
# exists for the 3 Python frameworks, since they declare system deps via
# apt.txt / a heavier BASE_IMAGE override rather than a swappable "flavor"
# of a shared R ecosystem image.
#
# The first line are the packages that link to GDAL/GEOS/PROJ/NetCDF/UDUNITS
# themselves; without those libraries they install as ready-made binaries and
# then can't load. The rest are packages that need one of the first to load,
# for a project whose own code never names it.
GEOSPATIAL_PACKAGES=(sf terra raster stars rgdal rgeos lwgeom vapour gdalcubes gdalraster ncdf4 RNetCDF units s2
  tmap mapview mapedit leafem leafpop leafgl tidyterra rasterVis ggspatial mapsf cartogram exactextractr
  gstat spdep spatialreg spatstat.geom sfnetworks sftime sfdep geodata elevatr landscapemetrics tigris
  tidycensus rnaturalearth nhdplusTools FedData prism osmextract biscale tidync stplanr
  climateR AOI whitebox rayshader)

is_geospatial_list() {
  local wanted
  wanted="$(printf '%s\n' "${GEOSPATIAL_PACKAGES[@]}")"
  grep -qxF -- "$wanted" <<< "$1"
}

uses_geospatial_packages() {
  is_geospatial_list "$(scan_r_packages 12)" && return 0
  # Packages named as text and loaded in a loop:
  # lapply(c("shiny", "sf"), library, character.only = TRUE)
  local file
  while IFS= read -r file; do
    case "$file" in *.py|"") continue ;; esac
    code_has "$file" 'character\.only|\binstalled\.packages' || continue
    is_geospatial_list "$(grep -aoE "[\"'][A-Za-z][A-Za-z0-9.]+[\"']" <<< "$CODE_TEXT" | tr -d "\"'")" && return 0
  done < <(list_code_files 12)
  # A project's own code may only call library(leaflet) etc. while a
  # geospatial package rides in transitively (e.g. leaflet Imports raster) —
  # invisible to the source-file scan above. If there's a renv.lock, also
  # check its resolved package list directly, since that's the actual set of
  # things that will get installed regardless of what the app calls.
  renv_lock_is_geospatial
}

renv_lock_is_geospatial() {
  [[ -f "$RENV_LOCK_PATH" ]] || return 1
  is_geospatial_list "$(sed -nE 's/^[[:space:]]*"Package":[[:space:]]*"([^"]+)".*/\1/p' "$RENV_LOCK_PATH")"
}

# --- Python frameworks ----------------------------------------------------
# Dash, Python Shiny (Core and Express) and Streamlit, all detected by
# content, not filename. Helper files import the framework too, and a project
# often carries an old version or a scratch file, so which match is the main
# file is worked out in this order:
#
#   1. A file another match loads (`from charts import plot`, or named as a
#      page: st.Page("map.py")) is a part of that one, not the app. Two files
#      that load each other tell us nothing, so neither is dropped.
#   2. A file that only imports dash, without creating the app, can't be it
#      if some other file can.
#   3. app.py, or streamlit_app.py for Streamlit, by convention.
#   4. Otherwise it's ambiguous, and the researcher is asked.
#
# detect_python [framework] sets PY_STATE (conventional | ambiguous |
# conflict: one file that looks like two frameworks), PY_FRAMEWORK, PY_ENTRY,
# PY_CHOICES (what's left after 2), PY_CANDIDATES (every match), and PY_WEAK=1
# when nothing found creates an app. Returns 1 when nothing matched.
is_test_file() {
  case "$1" in test_*.py|*_test.py|tests.py|conftest.py|setup.py) return 0 ;; esac
  return 1
}

# Names of files in the project that a Python file loads: "module" for an
# import, and any quoted "name.py".
python_loads() {
  load_code "$1"
  awk '
    /^[ \t]*from[ \t]+[.A-Za-z_]/ {
      line = $0; sub(/^[ \t]*from[ \t]+/, "", line)
      mod = line; sub(/[ \t].*/, "", mod); sub(/^\.+/, "", mod); sub(/\..*/, "", mod)
      if (mod != "") { print mod ".py"; next }
      sub(/^\.+[ \t]+import[ \t]+/, "", line); names(line)
    }
    /^[ \t]*import[ \t]/ { line = $0; sub(/^[ \t]*import[ \t]+/, "", line); names(line) }
    {
      s = $0
      while (match(s, /["\047][^"\047]*\.py["\047]/)) {
        name = substr(s, RSTART + 1, RLENGTH - 2); sub(/^.*\//, "", name); print name
        s = substr(s, RSTART + RLENGTH)
      }
    }
    function names(list,   n, part, i, w) {
      n = split(list, part, ",")
      for (i = 1; i <= n; i++) {
        w = part[i]; gsub(/[()]/, "", w); sub(/^[ \t]+/, "", w); sub(/[ \t.;].*/, "", w)
        if (w != "") print w ".py"
      }
    }' <<< "$CODE_TEXT"
}

# Prints "framework<TAB>file" for each match left after steps 1 and 2, from
# "M<TAB>file<TAB>framework<TAB>strong(0|1)" and "L<TAB>file<TAB>loaded".
python_main_files() {
  awk -F'\t' '
    $1 == "M" { n++; file[n] = $2; fw[n] = $3; strong[n] = $4; if ($4) able[$2] = 1; next }
    $1 == "L" && $2 != $3 { loads[$2 SUBSEP $3] = 1; node[$2] = 1; node[$3] = 1 }
    END {
      for (k in node) for (i in node) if ((i SUBSEP k) in loads)
        for (j in node) if ((k SUBSEP j) in loads) loads[i SUBSEP j] = 1
      for (a = 1; a <= n; a++) for (b = 1; b <= n; b++) {
        f = file[a]; g = file[b]
        if (f == g || !((f SUBSEP g) in loads) || ((g SUBSEP f) in loads)) continue
        part[g] = 1
        if (strong[b]) strong_through[f] = 1
      }
      for (a = 1; a <= n; a++) if (!(file[a] in part) && (strong[a] || (file[a] in strong_through))) any = 1
      for (a = 1; a <= n; a++) {
        if (file[a] in part) continue
        if (any && !strong[a] && !(file[a] in strong_through)) continue
        print fw[a] "\t" file[a]
      }
    }'
}

detect_python() {
  local only="${1:-}" f name rows="" loads="" loaded left fws files strong
  PY_STATE="conventional"; PY_FRAMEWORK=""; PY_ENTRY=""; PY_CHOICES=""; PY_CANDIDATES=""; PY_WEAK=1
  for f in "$PROJECT_DIR"/*.py; do
    [[ -f "$f" ]] || continue
    name="${f##*/}"
    is_test_file "$name" && continue
    local matched=0
    if [[ -z "$only" || "$only" == "dash" ]] && file_is_dash "$f"; then
      strong=0
      file_builds_dash "$f" && strong=1 && PY_WEAK=0
      rows+="M"$'\t'"$name"$'\t'"dash"$'\t'"$strong"$'\n'; matched=1
    fi
    if [[ -z "$only" || "$only" == "python-shiny" ]] && file_is_python_shiny "$f"; then
      rows+="M"$'\t'"$name"$'\t'"python-shiny"$'\t'"1"$'\n'; matched=1; PY_WEAK=0
    fi
    if [[ -z "$only" || "$only" == "streamlit" ]] && file_is_streamlit "$f"; then
      rows+="M"$'\t'"$name"$'\t'"streamlit"$'\t'"1"$'\n'; matched=1; PY_WEAK=0
    fi
    [[ "$matched" -eq 1 ]] && PY_CANDIDATES="${PY_CANDIDATES:+$PY_CANDIDATES$'\n'}$name"
    # Every file's, not only the matches': main.py may load utils.py, and
    # utils.py load charts.py.
    while IFS= read -r loaded; do
      [[ -f "$PROJECT_DIR/$loaded" ]] && loads+="L"$'\t'"$name"$'\t'"$loaded"$'\n'
    done < <(python_loads "$f")
  done
  [[ -n "$PY_CANDIDATES" ]] || return 1

  left="$(printf '%s%s' "$rows" "$loads" | python_main_files)"
  fws="$(cut -f1 <<< "$left" | sort -u)"
  files="$(cut -f2- <<< "$left" | awk '!seen[$0]++')"
  PY_CHOICES="$files"
  PY_FRAMEWORK="${fws%%$'\n'*}"

  if [[ "$files" != *$'\n'* ]]; then
    PY_ENTRY="$files"
    [[ "$fws" == *$'\n'* ]] && PY_STATE="conflict"
    return 0
  fi
  if [[ "$fws" != *$'\n'* ]]; then
    local by_convention=(app.py)
    [[ "$fws" == "streamlit" ]] && by_convention=(streamlit_app.py app.py)
    for name in "${by_convention[@]}"; do
      if listed_in "$name" "$files"; then PY_ENTRY="$name"; return 0; fi
    done
  fi
  PY_STATE="ambiguous"
  PY_FRAMEWORK="$(head -n 1 <<< "$left" | cut -f1)"
  return 0
}

# --- Orchestrator ----------------------------------------------------------
# The 4 values FRAMEWORK may take, shared by the override validation below
# and the error messages that suggest setting it.
SUPPORTED_FRAMEWORKS=(r-shiny dash python-shiny streamlit)

entry_file_fail() {
  echo "ENTRY_FILE='$ENTRY_FILE': $1" >&2
  shift
  local line
  for line in "$@"; do echo "$line" >&2; done
  exit 1
}

# `shiny run` imports the file as a Python module, and a dot in the name reads
# as a package. Any other name works, spaces and hyphens included. Dash apps
# are loaded by dash_server.py and Streamlit runs the file, so neither cares.
check_python_file_name() {
  if [[ "$FRAMEWORK" == "python-shiny" && "${ENTRY_FILE%.py}" == *.* ]]; then
    entry_file_fail "has a dot in its name, which Python Shiny can't load." \
      "Rename it, e.g. to app.py."
  fi
}

# Every file worth offering instead of the one in use.
list_all_candidates() {
  local all=""
  detect_r_shiny && all="$R_CANDIDATES"
  detect_python "$1" && all+="${all:+$'\n'}$PY_CANDIDATES"
  printf '%s\n' "$all"
}

# An explicit ENTRY_FILE: the researcher (or the GUI on their behalf) has
# said which file is the app, so validate that choice and infer the
# framework from it — rather than second-guessing it with a project-wide
# scan that may well have been what came back ambiguous in the first place.
resolve_chosen_entry_file() {
  local path="$PROJECT_DIR/$ENTRY_FILE" base="${ENTRY_FILE##*/}" dir other
  if [[ "$ENTRY_FILE" == */* ]]; then
    case "$ENTRY_FILE" in
      /*|./*|../*|*/./*|*/../*|*/.|*/..|*//*)
        entry_file_fail "must be a path inside $PROJECT_DIR written from there, like app/app.R." ;;
    esac
    # Shiny runs an R file from its own folder (see prepare_r_build_copy),
    # but gunicorn, `shiny run` and Streamlit are started in the project's
    # top level and import the main file from there.
    case "$ENTRY_FILE" in
      *.R|*.r) ;;
      *) entry_file_fail "must be directly inside $PROJECT_DIR, not in a subfolder." \
           "Only an R Shiny main file can be in a subfolder: the Python servers run" \
           "the app from the project's top level. If ${ENTRY_FILE%/*}/ holds everything the" \
           "dashboard needs, choose that folder instead." ;;
    esac
  fi
  [[ -f "$path" ]] || entry_file_fail "no such file in $PROJECT_DIR."
  dir="${path%/*}"

  local inferred=""
  R_ENTRY_KIND="file"
  case "$ENTRY_FILE" in
    *.R|*.r)
      inferred="r-shiny"
      # Either half of a ui.R/server.R pair stands for the pair, which is
      # named by its server.R. ui.R may be a www/index.html instead.
      case "$base" in
        [Uu][Ii].[Rr]|[Ss][Ee][Rr][Vv][Ee][Rr].[Rr])
          other="$(find_file_ci "$dir" server.R)"
          if [[ -n "$other" ]] && [[ -n "$(find_file_ci "$dir" ui.R)" || -f "$dir/www/index.html" ]]; then
            R_ENTRY_KIND="pair"
            ENTRY_FILE="${other#"$PROJECT_DIR"/}"
          fi ;;
      esac
      if [[ "$R_ENTRY_KIND" == "file" ]]; then
        if ! file_calls_shiny_app "$path" && ! file_defines_ui_and_server "$path"; then
          entry_file_fail "doesn't look like a Shiny app." \
            "Expected a shinyApp(...) call, or both a 'ui <-' and a 'server <-' definition."
        fi
        # The build runs a subfolder file with shinyAppFile(), which needs the
        # file to return the app itself; the source()-then-shinyApp() wrapper
        # used for a top-level file would run its code from the wrong folder.
        if [[ "$ENTRY_FILE" == */* ]] && ! file_calls_shiny_app "$path"; then
          entry_file_fail "is in a subfolder, so it must end by calling shinyApp(ui, server) itself." \
            "Add that line at the bottom of the file, or move the file to the top of your folder."
        fi
      fi
      # Shiny Server always runs app.R when there is one, and the build adds
      # an app.R to run any other choice — the two can't both be app.R. The
      # exception is a top-level server.R, which Shiny runs first anyway.
      if [[ "$ENTRY_FILE" != "app.R" && -f "$PROJECT_DIR/app.R" ]] \
         && [[ "$R_ENTRY_KIND" != "pair" || "$ENTRY_FILE" == */* ]]; then
        entry_file_fail "can't be used while this folder also contains an app.R." \
          "Shiny Server always runs app.R. Either choose app.R, or rename app.R" \
          "(e.g. to old_app.R) so the file you chose is the one that runs."
      fi
      ;;
    *.[Rr]md)
      inferred="r-shiny"
      R_ENTRY_KIND="rmd"
      file_is_shiny_rmd "$path" || entry_file_fail "isn't an R Markdown document that Shiny runs." \
        "Expected 'runtime: shiny' in the settings between the --- lines at its top."
      for other in app.R server.R; do
        other="$(find_file_ci "$PROJECT_DIR" "$other")"
        [[ -z "$other" ]] || entry_file_fail "can't be used while this folder also contains ${other##*/}." \
          "Shiny Server runs ${other##*/} instead of any .Rmd. Rename it (e.g. to old_${other##*/})" \
          "so the document you chose is the one that runs."
      done
      ;;
    *.py)
      local matches=() fw
      file_is_dash "$path"         && matches+=(dash)
      file_is_python_shiny "$path" && matches+=(python-shiny)
      file_is_streamlit "$path"    && matches+=(streamlit)
      if [[ -n "$FRAMEWORK" ]]; then
        inferred="$FRAMEWORK"
      elif [[ "${#matches[@]}" -eq 1 ]]; then
        inferred="${matches[0]}"
      elif [[ "${#matches[@]}" -eq 0 ]]; then
        fw="$(unsupported_frameworks "$path")"
        [[ -z "$fw" ]] || entry_file_fail "is a $fw app, which this tool can't publish." \
          "It publishes R Shiny, Plotly Dash, Python Shiny and Streamlit dashboards."
        entry_file_fail "doesn't look like a Dash, Python Shiny or Streamlit app." \
          "If it is one, also set FRAMEWORK=dash|python-shiny|streamlit."
      else
        entry_file_fail "has signals for more than one framework (${matches[*]})." \
          "Set FRAMEWORK=dash|python-shiny|streamlit as well, to say which."
      fi
      ;;
    *.[Qq]md)
      entry_file_fail "is a Quarto document, which this tool can't publish." \
        "An R Markdown document (.Rmd) with 'runtime: shiny' can be." ;;
    *)
      entry_file_fail "must be an .R, .Rmd or .py file." ;;
  esac

  if [[ -n "$FRAMEWORK" && "$FRAMEWORK" != "$inferred" ]]; then
    entry_file_fail "is a $inferred file, but FRAMEWORK=$FRAMEWORK was set."
  fi
  ENTRY_CANDIDATES="$(list_all_candidates "$FRAMEWORK")"
  FRAMEWORK="$inferred"
  ENTRY_STATE="chosen"
  if [[ "$FRAMEWORK" == "r-shiny" ]]; then
    describe_r_entry
  else
    check_python_file_name
    ENTRY_POINT_DESC="$FRAMEWORK entry point ($ENTRY_FILE)"
  fi
  if ! listed_in "$ENTRY_FILE" "$ENTRY_CANDIDATES"; then
    ENTRY_CANDIDATES="${ENTRY_CANDIDATES:+$ENTRY_CANDIDATES$'\n'}$ENTRY_FILE"
  fi
  return 0
}

mark_ambiguous() {
  ENTRY_FILE=""
  ENTRY_STATE="ambiguous"
  ENTRY_CANDIDATES="$1"
  ENTRY_POINT_DESC="not yet chosen — more than one file could be the app: ${1//$'\n'/, }"
}

# Take detect_r_shiny's or detect_python's answer as the result.
use_r_result() {
  FRAMEWORK="r-shiny"
  R_ENTRY_KIND="$R_KIND"
  if [[ "$R_STATE" == "ambiguous" ]]; then
    mark_ambiguous "$R_CANDIDATES"
    return 0
  fi
  ENTRY_FILE="$R_ENTRY"
  ENTRY_STATE="$R_STATE"
  ENTRY_CANDIDATES="$R_CANDIDATES"
  describe_r_entry
}

use_python_result() {
  FRAMEWORK="$PY_FRAMEWORK"
  if [[ "$PY_STATE" == "ambiguous" ]]; then
    mark_ambiguous "$PY_CHOICES"
    return 0
  fi
  ENTRY_FILE="$PY_ENTRY"
  ENTRY_CANDIDATES="$PY_CANDIDATES"
  ENTRY_POINT_DESC="$FRAMEWORK entry point ($ENTRY_FILE)"
  check_python_file_name
}

# A forced FRAMEWORK bypasses *framework* detection, but the main file still
# has to be resolved. For the Python frameworks it becomes the ENTRY_MODULE
# build-arg, and without it the Dockerfile's ARG default silently wins — for
# Streamlit that default is `streamlit_app.py`, so forcing the framework on a
# project whose entry is `app.py` used to build successfully and then
# crash-loop with "File does not exist: streamlit_app.py". For R it decides
# whether build_image() needs to add an app.R. Try the same content-based
# detector first (it also confirms the forced choice looks right), then fall
# back to the framework's conventional filenames.
resolve_forced_entry_file() {
  local framework="$1" candidate
  if [[ "$framework" == "r-shiny" ]]; then
    if detect_r_shiny; then use_r_result; return 0; fi
    echo "FRAMEWORK=r-shiny was forced, but no R Shiny app was found in $PROJECT_DIR —" >&2
    echo "no app.R, ui.R/server.R, Shiny .Rmd, or .R file calling shinyApp()." >&2
    echo "Set ENTRY_FILE=<your main .R file> to say which file runs the app." >&2
    exit 1
  fi

  if detect_python "$framework"; then
    use_python_result
    [[ "$ENTRY_STATE" == "ambiguous" ]] \
      || ENTRY_POINT_DESC="$ENTRY_FILE (forced via FRAMEWORK=$FRAMEWORK)"
    return 0
  fi

  local candidates=(app.py)
  [[ "$framework" == "streamlit" ]] && candidates=(streamlit_app.py app.py)
  for candidate in "${candidates[@]}"; do
    if [[ -f "$PROJECT_DIR/$candidate" ]]; then
      ENTRY_FILE="$candidate"
      ENTRY_CANDIDATES="$candidate"
      # shellcheck disable=SC2034  # read by build_and_run.sh
      ENTRY_POINT_DESC="$ENTRY_FILE (forced via FRAMEWORK=$FRAMEWORK)"
      echo "FRAMEWORK=$framework was forced; no $framework signal found in the project's" >&2
      echo ".py files, so falling back to $candidate as the entry point." >&2
      return 0
    fi
  done
  echo "FRAMEWORK=$framework was forced, but no usable entry point was found in" >&2
  echo "$PROJECT_DIR — expected one of: ${candidates[*]}." >&2
  echo "Set ENTRY_FILE=<your main .py file> to name it." >&2
  exit 1
}

# Names of dashboard and web frameworks a Python file uses that this tool
# doesn't support, for saying so by name.
unsupported_frameworks() {
  local pair
  for pair in flask:Flask fastapi:FastAPI gradio:Gradio panel:Panel bokeh:Bokeh \
              django:Django nicegui:NiceGUI solara:Solara marimo:marimo voila:Voilà; do
    if code_has "$1" "^[[:space:]]*(import|from)[[:space:]]+${pair%%:*}([[:space:],.;]|\$)"; then
      printf '%s\n' "${pair#*:}"
      return 0
    fi
  done
}

# Nothing recognised. If the folder shows why, say that first: a general list
# of what's looked for doesn't help someone who has a Flask app.
explain_nothing_found() {
  local f name found="" fw
  echo "Couldn't find a dashboard's main file in $PROJECT_DIR." >&2
  echo >&2

  # A Python app further down. The Python servers start in the chosen folder.
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    is_test_file "${f##*/}" && continue
    if file_builds_dash "$f" || file_is_python_shiny "$f" || file_is_streamlit "$f"; then
      name="${f#"$PROJECT_DIR"/}"
      found="${found:+$found, }$name"
    fi
  done < <(list_code_files | grep '\.py$' | grep -v '/pages/' | head -n 40 || true)
  if [[ -n "$found" ]]; then
    echo "There's a Python dashboard in a subfolder ($found), but a Python main" >&2
    echo "file has to be at the top of the folder you publish. If its own folder holds" >&2
    echo "everything it needs (its requirements.txt, helper files and data), choose that" >&2
    echo "folder instead. Otherwise move the main file to the top." >&2
    exit 1
  fi

  for f in "$PROJECT_DIR"/*.py; do
    [[ -f "$f" ]] || continue
    fw="$(unsupported_frameworks "$f")"
    if [[ -n "$fw" ]]; then
      echo "${f##*/} is a $fw app. This tool publishes R Shiny, Plotly Dash, Python Shiny" >&2
      echo "and Streamlit dashboards, and can't publish $fw ones." >&2
      exit 1
    fi
  done

  for f in "$PROJECT_DIR"/*.R "$PROJECT_DIR"/*.r; do
    [[ -f "$f" ]] || continue
    if file_defines_ui_and_server "$f"; then
      echo "${f##*/} defines a ui and a server but never calls shinyApp(). Add this as its" >&2
      echo "last line: shinyApp(ui, server)" >&2
      exit 1
    fi
  done

  if compgen -G "$PROJECT_DIR/*.[Qq]md" >/dev/null; then
    echo "The folder has a Quarto document (.qmd), which this tool can't publish. An R" >&2
    echo "Markdown document (.Rmd) with 'runtime: shiny' in its settings can be." >&2
    echo >&2
  elif compgen -G "$PROJECT_DIR/*.ipynb" >/dev/null; then
    echo "The folder has a Jupyter notebook (.ipynb), which can't be published as it is." >&2
    echo "Move the dashboard's code into a .py file." >&2
    echo >&2
  elif compgen -G "$PROJECT_DIR/*.[Rr]md" >/dev/null; then
    echo "The folder has an R Markdown document, but without 'runtime: shiny' in the" >&2
    echo "settings at its top it's a report, not a dashboard." >&2
    echo >&2
  fi

  echo "What's looked for:" >&2
  echo "  R Shiny:       any .R file calling shinyApp() (at the top of the folder, or" >&2
  echo "                 one folder down, like app/app.R), ui.R + server.R, or an .Rmd" >&2
  echo "                 with 'runtime: shiny'" >&2
  echo "  Plotly Dash:   a .py file with 'import dash' that creates the app, Dash(...)" >&2
  echo "  Python Shiny:  a .py file with 'from shiny import App' and a top-level" >&2
  echo "                 app = App(...), or one that imports from shiny.express" >&2
  echo "  Streamlit:     a .py file with 'import streamlit'" >&2
  echo >&2
  echo "If your app is one of these, set ENTRY_FILE=<your main file> to say which" >&2
  echo "file runs it." >&2
  exit 1
}

# Sets FRAMEWORK, ENTRY_POINT_DESC, ENTRY_FILE, ENTRY_STATE and
# ENTRY_CANDIDATES (see the header).
# An explicit FRAMEWORK env var (mirroring BASE_IMAGE's override pattern)
# bypasses framework detection — the escape hatch for ambiguous projects or
# a wrong guess — but is still validated against the supported set, since a
# typo (e.g. FRAMEWORK=Dash) would otherwise surface much later as a raw
# "cp: Dockerfile.Dash: No such file" from inside build_image().
detect_framework() {
  # Read by build_and_run.sh, which the linter can't see from here.
  # shellcheck disable=SC2034
  ENTRY_STATE="conventional"
  ENTRY_CANDIDATES=""
  R_ENTRY_KIND=""

  if [[ -n "${FRAMEWORK:-}" ]]; then
    local supported valid=0
    for supported in "${SUPPORTED_FRAMEWORKS[@]}"; do
      [[ "$FRAMEWORK" == "$supported" ]] && valid=1
    done
    if [[ "$valid" -ne 1 ]]; then
      echo "Unknown FRAMEWORK='$FRAMEWORK'." >&2
      echo "Supported values: ${SUPPORTED_FRAMEWORKS[*]}" >&2
      exit 1
    fi
  fi

  if [[ -n "${ENTRY_FILE:-}" ]]; then
    resolve_chosen_entry_file
    return 0
  fi
  if [[ -n "${FRAMEWORK:-}" ]]; then
    resolve_forced_entry_file "$FRAMEWORK"
    return 0
  fi

  local has_r=0 has_py=0
  detect_r_shiny && has_r=1
  detect_python && has_py=1
  # Beside an R app, a Python file that never creates one isn't a rival.
  [[ "$has_r" -eq 1 && "$has_py" -eq 1 && "$PY_WEAK" -eq 1 ]] && has_py=0

  if [[ "$has_r" -eq 1 && "$has_py" -eq 1 ]]; then
    # Two apps in two languages. One at the top of the folder beats one in a
    # subfolder, which is usually an old version; two at the top are a
    # question for the researcher.
    if [[ "$R_LEVEL" == "subfolder" ]]; then
      has_r=0
    else
      FRAMEWORK="r-shiny"
      mark_ambiguous "$R_CANDIDATES"$'\n'"$PY_CHOICES"
      return 0
    fi
  fi

  if [[ "$has_r" -eq 1 ]]; then
    use_r_result
    return 0
  fi

  if [[ "$has_py" -eq 1 ]]; then
    if [[ "$PY_STATE" == "conflict" ]]; then
      echo "$PY_ENTRY looks like more than one kind of dashboard, so the kind can't be" >&2
      echo "worked out from the code. Set FRAMEWORK=dash|python-shiny|streamlit to say which" >&2
      echo "it is, and re-run." >&2
      exit 1
    fi
    use_python_result
    return 0
  fi

  if [[ -f "$PROJECT_DIR/DESCRIPTION" && -f "$PROJECT_DIR/inst/app.R" ]]; then
    echo "This looks like a golem-packaged app (DESCRIPTION + inst/app.R found), but" >&2
    echo "Shiny Server needs an entry point at the project root, not under inst/." >&2
    echo "Add a root-level app.R that loads and runs the package, e.g.:" >&2
    echo "  pkgload::load_all()" >&2
    echo "  <pkgname>::run_app()" >&2
    exit 1
  fi
  explain_nothing_found
}
