#!/usr/bin/env bash
# Keeps the dependency files this tool generated in step with the project.
# Sourced by build_and_run.sh (after check_code.sh, whose file listing and
# comment stripping it uses) — not meant to be run directly.
#
# A project with no renv.lock, or with a uv.lock and no requirements.txt,
# gets one generated on its first publish. From then on the file exists, so
# without this a package added to the code later would never be installed.
#
# Only files this tool wrote, and nobody has edited since, are ever
# regenerated. Each carries a stamp with a checksum of the rest of the file:
# a project's own lockfile has no stamp, and an edited one no longer matches.
# Everything here is read-only except the stamp_* functions, so the checks can
# run above the --dry-run gate.
#
# The results are globals build_and_run.sh reads, which the linter can't see.
# shellcheck disable=SC2034

# sha256 of stdin. macOS has shasum, not sha256sum.
sha256_stdin() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum | cut -d' ' -f1
  else
    shasum -a 256 | cut -d' ' -f1
  fi
}

# Shipped with every R image, so never expected in a lockfile: the base
# packages, and the recommended ones Rocker's images include.
R_BUNDLED_PACKAGES=" base compiler datasets graphics grDevices grid methods parallel splines stats stats4 tcltk tools utils boot class cluster codetools foreign KernSmooth lattice MASS Matrix mgcv nlme nnet rpart spatial survival renv "

# R packages the code names, one per line: library(x), require(x),
# requireNamespace("x"), loadNamespace("x"), x::y, and every name in a
# pacman::p_load(...), which may run over several lines. A regex, not R's
# parser, so it only decides whether to look again; renv does the real scan.
# A line with character.only names a variable, not a package. $1 is how many
# folders deep to look (default: as list_code_files).
scan_r_packages() {
  local file code
  while IFS= read -r file; do
    case "$file" in *.py|"") continue ;; esac
    code="$(strip_code_comments "$file" | sed 's/^[0-9]*://' | grep -av 'character\.only' || true)"
    awk '{ all = all " " $0 }
      END {
        while (match(all, /p_load(_gh)?[ \t]*\([^()]*/)) {
          list = substr(all, RSTART, RLENGTH); all = substr(all, RSTART + RLENGTH)
          sub(/^[^(]*\(/, "", list); n = split(list, name, ",")
          for (i = 1; i <= n; i++) {
            gsub(/["\047 \t\r]/, "", name[i]); sub(/^.*\//, "", name[i])
            if (name[i] ~ /^[A-Za-z][A-Za-z0-9.]*$/) print name[i]
          }
        }
      }' <<< "$code"
    printf '%s\n' "$code" \
      | { grep -aoE '(library|require|requireNamespace|loadNamespace)\([[:space:]]*["'"'"']?[A-Za-z][A-Za-z0-9.]*["'"'"']?[[:space:]]*[,)]|[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]:::?[A-Za-z._]' || true; } \
      | sed -E -e 's/^[A-Za-z]+\([[:space:]]*["'"'"']?//' -e 's/["'"'"']?[[:space:]]*[,)]$//' -e 's/:::?.$//'
  done < <(list_code_files "${1:-}") | sort -u
}

# Sets RENV_LOCK_MISSING (space-separated packages the code names and
# renv.lock doesn't list) and RENV_LOCK_REFRESH=1 when the lockfile is this
# tool's own, unedited, and the code has changed since it was made. The code's
# package list is part of the stamp, so a name that renv itself wouldn't
# record can't make every publish regenerate the file.
check_renv_lock_current() {
  local lock="$RENV_LOCK_PATH" listed pkg packages stamp body_sum scan_sum
  RENV_LOCK_MISSING=""
  RENV_LOCK_REFRESH=0
  [[ -f "$lock" ]] || return 0

  packages="$(scan_r_packages)" || packages=""
  listed=" $(sed -nE 's/^[[:space:]]*"Package":[[:space:]]*"([^"]+)".*/\1/p' "$lock" | tr '\n' ' ')"
  for pkg in $packages; do
    case "$R_BUNDLED_PACKAGES$listed" in *" $pkg "*) continue ;; esac
    RENV_LOCK_MISSING+="$pkg "
  done
  RENV_LOCK_MISSING="${RENV_LOCK_MISSING% }"
  [[ -n "$RENV_LOCK_MISSING" ]] || return 0

  stamp="$(sed -nE 's/^  "DashboardDeploy": "([0-9a-f]+) ([0-9a-f]+)",$/\1 \2/p' "$lock" | head -1)"
  if [[ -n "$stamp" ]]; then
    body_sum="$(grep -v '^  "DashboardDeploy": ' "$lock" | sha256_stdin)"
    scan_sum="$(printf '%s\n' "$packages" | sha256_stdin)"
    [[ "$body_sum" == "${stamp%% *}" && "$scan_sum" != "${stamp##* }" ]] && RENV_LOCK_REFRESH=1
  fi
  return 0
}

# The renv.lock in use: the project's own, or the one beside an R app kept in
# a subfolder (app/renv.lock) when the top of the project has none. Where a
# new one would be written if there's neither.
find_renv_lock() {
  RENV_LOCK_PATH="$PROJECT_DIR/renv.lock"
  [[ ! -f "$RENV_LOCK_PATH" && "$FRAMEWORK" == "r-shiny" && "$ENTRY_FILE" == */* ]] || return 0
  local dir="${ENTRY_FILE%/*}"
  while :; do
    if [[ -f "$PROJECT_DIR/$dir/renv.lock" ]]; then
      RENV_LOCK_PATH="$PROJECT_DIR/$dir/renv.lock"
      return 0
    fi
    [[ "$dir" == */* ]] || return 0
    dir="${dir%/*}"
  done
}

# Copies a freshly generated lockfile into the project, stamped. renv ignores
# top-level fields it doesn't know.
stamp_renv_lock() {
  local generated="$1" lock="$RENV_LOCK_PATH" body_sum scan_sum
  body_sum="$(sha256_stdin < "$generated")"
  scan_sum="$(scan_r_packages | sha256_stdin)"
  write_project_file "$lock" < <(awk -v stamp="$body_sum $scan_sum" '
    { print }
    NR == 1 && $0 == "{" { printf "  \"DashboardDeploy\": \"%s\",\n", stamp }' "$generated")
}

# Sets REQS_REFRESH=1 when requirements.txt is this tool's own, unedited, and
# uv.lock has changed since.
check_uv_requirements_current() {
  local reqs="$PROJECT_DIR/requirements.txt" stamp
  REQS_REFRESH=0
  [[ -f "$reqs" && -f "$PROJECT_DIR/uv.lock" ]] || return 0
  stamp="$(sed -nE '1s/^# Generated from uv\.lock by Jetstream2 Dashboard Deploy \(([0-9a-f]+) ([0-9a-f]+)\).*/\1 \2/p' "$reqs")"
  [[ -n "$stamp" ]] || return 0
  [[ "$(sha256_stdin < "$PROJECT_DIR/uv.lock")" != "${stamp%% *}" ]] || return 0
  [[ "$(tail -n +2 "$reqs" | sha256_stdin)" == "${stamp##* }" ]] && REQS_REFRESH=1
  return 0
}

stamp_uv_requirements() {
  local generated="$1"
  write_project_file "$PROJECT_DIR/requirements.txt" < <(
    printf '# Generated from uv.lock by Jetstream2 Dashboard Deploy (%s %s). Regenerated when uv.lock changes, unless you edit it.\n' \
      "$(sha256_stdin < "$PROJECT_DIR/uv.lock")" "$(sha256_stdin < "$generated")"
    cat "$generated")
}

# Writes stdin to a file in the project folder, owned by whoever owns the
# folder: a deploy run through sudo would otherwise leave a root-owned file
# the researcher can't edit or delete.
write_project_file() {
  local dest="$1" tmp="$1.new.$$" owner
  if ! cat > "$tmp"; then
    rm -f "$tmp"
    echo "Couldn't write $dest — check that you own the project folder and the disk isn't full." >&2
    exit 1
  fi
  if [[ "$(id -u)" -eq 0 ]]; then
    owner="$(stat -c '%u:%g' "$PROJECT_DIR" 2>/dev/null || stat -f '%u:%g' "$PROJECT_DIR" 2>/dev/null || true)"
    [[ -n "$owner" ]] && { chown "$owner" "$tmp" 2>/dev/null || true; }
  fi
  mv -f "$tmp" "$dest"
}

# Files the requirements list pulls in with -r / -c, relative to the project,
# one per line and including requirements.txt itself. Prints "." on its own
# when a line installs something from the project folder (-e ., ./package,
# a wheel): then pip needs the project, not just its lists.
requirement_files() {
  local queue="requirements.txt" seen=" " file line ref dir
  while [[ -n "$queue" ]]; do
    file="${queue%%$'\n'*}"
    if [[ "$queue" == *$'\n'* ]]; then queue="${queue#*$'\n'}"; else queue=""; fi
    case "$seen" in *" $file "*) continue ;; esac
    seen+="$file "
    [[ -f "$PROJECT_DIR/$file" ]] || continue
    echo "$file"
    dir="$(dirname "$file")/"
    [[ "$dir" == "./" ]] && dir=""
    while IFS= read -r line; do
      line="${line%$'\r'}"
      line="${line#"${line%%[![:space:]]*}"}"
      line="${line%% \#*}"
      line="${line%"${line##*[![:space:]]}"}"
      ref=""
      case "$line" in
        ""|"#"*) continue ;;
        --requirement[\ =]*|--constraint[\ =]*) ref="${line#--*[ =]}" ;;
        -r*|-c*) ref="${line#-?}" ;;
        -e*git+*|--editable*git+*|-e*://*|--editable*://*) continue ;;
        -e*|--editable*|.|./*|../*|.\[*|*.whl|*.tar.gz|*"@ file:"*|--find-links*|-f\ *)
          case "$line" in *http://*|*https://*) continue ;; esac
          echo "."
          continue
          ;;
      esac
      ref="${ref#"${ref%%[![:space:]]*}"}"
      [[ -z "$ref" || "$ref" == *://* || "$ref" == /* ]] && continue
      # Climbs out of its folder: let pip work it out in the full project.
      [[ "$ref" == *..* ]] && { echo "."; continue; }
      ref="$dir${ref#./}"
      queue+="${queue:+$'\n'}$ref"
    done < <(cat "$PROJECT_DIR/$file"; echo)
  done
}
