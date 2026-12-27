#!/usr/bin/env bash
# Advisory checks over a project's code for habits that work on a
# researcher's own computer and break on the server: paths to their own
# disk, setwd(), file names whose capitalisation only matches on a
# case-insensitive Mac/Windows filesystem, and so on. Sourced by
# build_and_run.sh — not meant to be run directly.
#
# Strictly advisory. Every check here is a regex over source text, not an
# understanding of the program, so it can be wrong in both directions — a
# note is a "worth a look", never a reason to refuse a deploy. Read-only and
# safe above the --dry-run gate. Never fails its caller: everything that can
# fail is guarded, since build_and_run.sh runs under `set -euo pipefail`.
#
# Reads PROJECT_DIR and DATA_SUBDIR. Sets:
#   CODE_NOTES       - newline-separated "file:line: message" notes
#   CODE_NOTE_COUNT  - how many there are (capped at CODE_NOTE_MAX)
#   DATA_DIR_REFS    - how many quoted file names start with DATA_SUBDIR/
#                      while the project has no such folder: data the code
#                      expects to be attached from somewhere else. Nonzero
#                      means publishing without DATA_DIR will start an app
#                      that can't find its files.

CODE_NOTE_MAX=25

add_code_note() {
  [[ "$CODE_NOTE_COUNT" -ge "$CODE_NOTE_MAX" ]] && return 0
  # Same file:line can trip the same check twice (two strings on one line).
  case $'\n'"$CODE_NOTES" in
    *$'\n'"$1"$'\n'*) return 0 ;;
  esac
  CODE_NOTES+="$1"$'\n'
  CODE_NOTE_COUNT=$((CODE_NOTE_COUNT + 1))
}

# Code files worth reading: R, R Markdown and Python, a few levels deep (R
# apps commonly keep modules in R/), skipping folders that hold no code of
# the project's own and can be huge — a data/ folder especially — and what a
# zip made on a Mac leaves behind (__MACOSX, ._app.R: not text, despite the name).
# -mindepth 1, or a project folder itself called data would be skipped whole;
# -H, or one reached through a link would be. $1 is how deep to go.
list_code_files() {
  find -H "$PROJECT_DIR" -mindepth 1 -maxdepth "${1:-3}" \
    \( -name .git -o -name renv -o -name data -o -name node_modules \
       -o -name .venv -o -name venv -o -name __pycache__ -o -name .Rproj.user \
       -o -name rsconnect -o -name __MACOSX -o -name '._*' \) -prune \
    -o -type f \( -name '*.R' -o -name '*.r' -o -name '*.Rmd' -o -name '*.rmd' -o -name '*.py' \) \
    -print 2>/dev/null | sort || true
}

# Prints "line:text" for every line of a file with its # comment removed (R,
# Python and the code chunks of an .Rmd). Only a # outside quotes starts a
# comment, so colours like "#2a78d6" survive; a trailing comment goes, so
# "x <- 1  # runApp() sets the folder" no longer reads as a runApp() call.
# One line at a time, so a string spanning lines can confuse it — advisory.
strip_code_comments() {
  awk '{
    out = ""; q = ""; n = length($0)
    for (i = 1; i <= n; i++) {
      c = substr($0, i, 1)
      if (q != "") {
        out = out c
        if (c == "\\") { i++; out = out substr($0, i, 1) }
        else if (c == q) q = ""
        continue
      }
      if (c == "#") break
      if (c == "\"" || c == "'"'"'") q = c
      out = out c
    }
    print NR ":" out
  }' "$1" 2>/dev/null || true
}

# Prints "line:text" for lines whose code (comments removed) matches an ERE.
grep_code_lines() {
  strip_code_comments "$2" | grep -aE "^[0-9]+:.*($1)" || true
}

# Whether R code looks like it saves files. Only decides whether a note about
# folder permissions is worth printing.
code_writes_files() {
  local file
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    [[ -n "$(grep_code_lines '(write[._][A-Za-z0-9_.]+|fwrite|saveRDS|save|sink|ggsave|st_write|writeRaster|writeLines|dbConnect|file\.create|dir\.create|download\.file)[[:space:]]*\(' "$file")" ]] && return 0
  done < <(list_code_files)
  return 1
}

# A path on someone's own computer, or anywhere the container can't see: a
# Windows drive letter, a UNC share, a Mac home or volume, a Linux home, a
# mount point, or ~. Inside the container the app sees only its own folder
# and the data folder chosen in step 2. Something has to follow the folder,
# since "/home/" by itself is as likely a link in a web page.
ABS_PATH_RE='["'"'"']([A-Za-z]:[/\\]|\\\\\\\\|/(Users|home)/[^/"'"'"']+/[^"'"'"']|/(Volumes|media|mnt)/[^"'"'"']|~/[^"'"'"'])'

# A quoted relative file name with a data-ish extension — the files an app
# reads, as opposed to every string in the program.
DATA_FILE_RE='["'"'"'][^"'"'"'<>|*?]+\.(csv|tsv|txt|xlsx|xlsm|xls|shp|gpkg|geojson|json|rds|RDS|rda|RData|Rdata|parquet|feather|tif|tiff|nc|sqlite|db|dbf|kml|kmz|zip)["'"'"']'

# Every path in the project, relative to it, data folder included, listed
# once per check rather than once per name. Code commonly builds a path in
# pieces — file.path(DATA, "area", "area.geojson") — so a quoted name can
# live in any subfolder, not only where it's written.
#
# A data folder mounted from DATA_DIR is listed too, under the name the app
# sees it by (DATA_SUBDIR): it isn't in the project, but at run time it's
# exactly where the code will find it.
list_project_paths() {
  find -H "$PROJECT_DIR" -mindepth 1 \
    \( -name .git -o -name renv -o -name node_modules -o -name .venv -o -name venv \
       -o -name __pycache__ -o -name .Rproj.user -o -name rsconnect \) -prune \
    -o -print 2>/dev/null | head -n 200000 \
    | awk -v p="$PROJECT_DIR/" 'index($0, p) == 1 { print substr($0, length(p) + 1) }' || true
  if [[ -n "${DATA_DIR:-}" && -d "$DATA_DIR" ]]; then
    local mounted="${DATA_DIR%/}"
    find -H "$mounted" -print 2>/dev/null | head -n 200000 \
      | awk -v p="$mounted" -v as="${DATA_SUBDIR:-data}" \
          'index($0, p) == 1 { print as substr($0, length(p) + 1) }' || true
  fi
}

# Where a quoted file name will be looked for, and whether it's there.
#
# A name is either a WHOLE path, read as written from the folder the app runs
# in — read.csv("counts.csv") — or one PIECE of a path built at run time —
# file.path(DATA, "area", "area.geojson") — whose leading folders the text
# doesn't say. quoted_data_files() tells them apart by what's in front of the
# quote: a whole path opens a call or follows = or <-, a piece follows a
# comma (or a + or a paste). So a whole path is checked where it will
# actually be read from, and a piece anywhere in the project, which is the
# most that can honestly be said of it.
#
# Compares strings rather than testing -e, which on a case-insensitive Mac
# would say yes to the wrong spelling — the very bug this exists to catch,
# since the server's Linux filesystem won't.
#
# All the names are looked up in one pass over the project's paths, since a
# data folder can hold tens of thousands of files and an app can name
# hundreds. Reads, on stdin, one "<expected path>US<name>" per line (US is the
# \037 separator; no expected path for a piece), a line holding only US, and
# then the paths. Prints a line for each name: ok | missing |
# case:<real spelling> | elsewhere:<path in the project>.
resolve_project_files() {
  awk -F'\037' '
    !paths && $0 == "\037" { paths = 1; next }
    !paths {
      n++; want[n] = $1; name[n] = $2
      by_name[tolower($2)] = by_name[tolower($2)] " " n
      if ($1 != "") by_path[tolower($1)] = by_path[tolower($1)] " " n
      base = tolower($2); sub(/^.*\//, "", base); bases[base] = 1
      next
    }
    {
      lower = tolower($0); base = lower; sub(/^.*\//, "", base)
      if (!(base in bases)) next
      if (lower in by_path) {
        count = split(by_path[lower], id, " ")
        for (i = 1; i <= count; i++) {
          k = id[i]
          if ($0 == want[k]) ok[k] = 1
          else if (!(k in spelling)) spelling[k] = $0
        }
      }
      tail = $0
      while (1) {
        lower = tolower(tail)
        if (lower in by_name) {
          count = split(by_name[lower], id, " ")
          for (i = 1; i <= count; i++) {
            k = id[i]
            if (tail == name[k]) {
              if (want[k] == "") ok[k] = 1
              else if (!(k in elsewhere)) elsewhere[k] = $0
            } else if (want[k] == "" && !(k in spelling)) spelling[k] = tail
          }
        }
        slash = index(tail, "/")
        if (!slash) break
        tail = substr(tail, slash + 1)
      }
    }
    END {
      for (k = 1; k <= n; k++)
        if (k in ok) print "ok"
        else if (k in spelling) print "case:" spelling[k]
        else if (k in elsewhere) print "elsewhere:" elsewhere[k]
        else print "missing"
    }'
}

# The project-relative path a whole name is read from: the app's folder
# joined to the name, with ./ and ../ resolved. Prints nothing when ../
# climbs out of the project, which leaves the name to be treated as a piece.
expected_project_path() {
  local IFS=/ part
  local -a out=()
  # shellcheck disable=SC2086  # splitting on / is the point
  for part in $1 $2; do
    case "$part" in
      ""|.) ;;
      ..) [[ "${#out[@]}" -gt 0 ]] || return 0
          unset "out[$(( ${#out[@]} - 1 ))]" ;;
      *) out+=("$part") ;;
    esac
  done
  printf '%s\n' "${out[*]}"
}

# A project-relative path as the app's own code would write it, from the
# folder it runs in: as is at the top level, with ../ in front for an app in
# a subfolder unless the file is inside that subfolder.
path_from_app_base() {
  local base="$1" path="$2" ups=""
  [[ -z "$base" ]] && { printf '%s\n' "$path"; return 0; }
  if [[ "$path" == "$base"/* ]]; then
    printf '%s\n' "${path#"$base"/}"
    return 0
  fi
  local IFS=/ part
  # shellcheck disable=SC2086  # splitting on / is the point
  for part in $base; do [[ -n "$part" ]] && ups+="../"; done
  printf '%s\n' "$ups$path"
}

# Reads "line:text" lines of code and prints "line<US>kind<US>name" for each
# quoted data file name in them. The kind is whole or piece (see above), or
# output for a file the app writes: saveRDS(x, "cache.rds"), a download's
# filename, open("log.txt", "w"). The call a name is in decides that, looking
# past the ones that only build a path. ENVIRON rather than -v for the
# pattern, since -v would eat its backslashes.
quoted_data_files() {
  RE="$DATA_FILE_RE" awk '
    BEGIN {
      re = ENVIRON["RE"]; q = "[\"\047]"
      builds = "^(file\\.path|paste0?|here|normalizePath|path_join|join|str|Path|c|function|glue|sprintf|fs_path|path)$"
      writes = "^(write[._].*|fwrite|save|saveRDS|save[._].*|save[A-Z].*|ggsave|sink|st_write|writeRaster|writeVector|writeLines|writeCDF|downloadHandler|download_button|send_.*|to_(csv|excel|json|parquet|feather|pickle|file|netcdf|html|markdown|stata|hdf)|savefig|savetxt|ExcelWriter|file\\.(create|exists|remove)|unlink|exists|isfile|is_file|remove|download\\.file|urlretrieve|pdf|png|dir\\.create)$"
    }
    {
      line = $0; sub(/:.*/, "", line)
      s = $0; sub(/^[0-9]*:/, "", s); before = ""
      while (match(s, re)) {
        start = RSTART; len = RLENGTH
        pre = before substr(s, 1, start - 1); sub(/[ \t]+$/, "", pre)
        post = substr(s, start + len)
        last = substr(pre, length(pre), 1)
        kind = (pre == "" || last == "(" || last == "=" || substr(pre, length(pre) - 1) == "<-") ? "whole" : "piece"

        # The calls still open at this point, innermost first.
        bare = pre; gsub(/"[^"]*"/, "", bare); gsub(/\047[^\047]*\047/, "", bare)
        call = ""; depth = 0; inside = 0
        for (i = length(bare); i > 0; i--) {
          ch = substr(bare, i, 1)
          if (ch == ")") depth++
          else if (ch == "(") {
            if (depth > 0) { depth--; continue }
            inside = 1; fn = substr(bare, 1, i - 1); sub(/[ \t]+$/, "", fn)
            if (match(fn, /[A-Za-z0-9_.:]+$/)) fn = substr(fn, RSTART); else fn = ""
            sub(/^.*::/, "", fn)
            if (fn !~ /^(write|read|save|file|download|dir|Sys)\./) sub(/^.*\./, "", fn)
            if (fn == "" || fn ~ builds) continue
            call = fn; break
          }
        }
        if (call ~ writes) kind = "output"
        else if (call == "open" && post ~ ("^[ \t]*,[ \t]*(mode[ \t]*=[ \t]*)?" q "[wax]")) kind = "output"
        else if (call !~ /^(read|fread|load|open|source|scan|st_read|vect|rast)/ && \
                 pre ~ /(filename|file_name|download_name)[ \t]*=([ \t]*function\([^()]*\)[ \t{]*)?$/ && \
                 (inside || pre ~ /^[ \t]*filename[ \t]*=/ && ENVIRON["IS_R"] == 1)) kind = "output"

        print line "\037" kind "\037" substr(s, start + 1, len - 2)
        before = pre substr(s, start, len)
        s = post
      }
    }' 2>/dev/null || true
}

# Whether the main R file only ever calls shinyApp() inside
# if (interactive()): prints the line number if so. R on the server isn't
# interactive, so such an app never appears.
interactive_only_line() {
  strip_code_comments "$1" | awk '
    function opens(t,  n) { n = gsub(/\{/, "", t); return n }
    function closes(t,  n) { n = gsub(/\}/, "", t); return n }
    {
      line = $0; sub(/:.*/, "", line); t = $0; sub(/^[0-9]*:/, "", t)
      if (t ~ /^[ \t\r]*$/) next
      guarded = (depth > 0 || waiting); waiting = 0
      if (depth > 0) { depth += opens(t) - closes(t); if (t ~ /\}.*else/) { depth = 0; guarded = 0 } }
      else if (match(t, /if[ \t]*\([ \t]*interactive\(\)[ \t]*\)/)) {
        rest = substr(t, RSTART + RLENGTH); guarded = 1
        if (rest ~ /^[ \t\r]*$/) waiting = 1
        else depth = opens(rest) - closes(rest)
        if (rest ~ /else/) guarded = 0
        if (!where) where = line
      }
      if (t ~ /shinyApp[ \t]*\(/) { if (guarded) inside = 1; else outside = 1 }
    }
    END { if (inside && !outside) print where }' 2>/dev/null || true
}

# Things about the project as a whole that build but can't start, or can't
# build, and that show in its files.
check_project_setup() {
  local line word file all="" found
  if [[ "$FRAMEWORK" == "r-shiny" ]]; then
    [[ "$R_ENTRY_KIND" == "file" && -n "$ENTRY_FILE" ]] || return 0
    line="$(interactive_only_line "$PROJECT_DIR/$ENTRY_FILE")"
    [[ -z "$line" ]] || add_code_note "$ENTRY_FILE:$line: only calls shinyApp() inside if (interactive()), which is never true on the server, so your dashboard wouldn't appear. Remove the if (interactive()) and keep the shinyApp(...) line."
    return 0
  fi

  [[ -f "$PROJECT_DIR/requirements.txt" ]] || return 0
  # PowerShell's `pip freeze > requirements.txt` writes UTF-16, hence the tr.
  while IFS= read -r file; do
    [[ -f "$PROJECT_DIR/$file" ]] && all+="$(tr -d '\000\r' < "$PROJECT_DIR/$file" | sed 's/^[[:space:]]*#.*//')"$'\n'
  done < <(requirement_files | grep -vx '\.')

  word="$FRAMEWORK"
  [[ "$word" == "python-shiny" ]] && word="shiny"
  # Any mention will do: dash-bootstrap-components brings dash with it. A
  # list that installs the project itself, or another list by address, may
  # get it from there.
  if ! grep -qi -- "$word" <<< "$all" \
     && ! grep -qE '^[[:space:]]*(-e|--editable|\.|(-r|-c|--requirement|--constraint)[ =]*https?:)' <<< "$all"; then
    add_code_note "requirements.txt: doesn't list $word, which your dashboard is built with, so it won't start. Add a line that says $word."
  fi
  found="$(grep -cE '@[[:space:]]*file:/' <<< "$all" || true)"
  if [[ "$found" -gt 0 ]]; then
    word="$(grep -E '@[[:space:]]*file:/' <<< "$all" | head -n 1 | sed 's/[[:space:]]*@.*//')"
    add_code_note "requirements.txt: $found package(s), starting with $word, point at a file on the computer the list was made on, so they can't be installed. Make the list again with: pip list --format=freeze > requirements.txt"
  fi
  found="$(grep -iE '^[[:space:]]*(pywin32|pypiwin32|pywinpty|win32-setctime|wincertstore|pywin32-ctypes)([^a-z0-9;-][^;]*)?$' <<< "$all" | sed -E 's/^[[:space:]]*([A-Za-z0-9-]+).*/\1/' | tr '\n' ' ' || true)"
  if [[ -n "$found" ]]; then
    add_code_note "requirements.txt: lists ${found% }, which only exists for Windows, so installing the packages will fail. Remove it from the list."
  fi
  return 0
}

check_project_code() {
  CODE_NOTES=""
  CODE_NOTE_COUNT=0
  DATA_DIR_REFS=0
  local subdir="${DATA_SUBDIR:-data}"
  local has_data_dir=0
  [[ -d "$PROJECT_DIR/$subdir" ]] && has_data_dir=1
  # Everything found, in order: "N<US>note", or a file name to look up as
  # "F<US>place<US>kind<US>name<US>expected path".
  local US=$'\037' found="" lookups="" written=$'\n'
  # The folder a whole path is read from: the main file's own folder for an R
  # app in a subfolder (Shiny runs it from there), the top level otherwise —
  # the Python servers start there too.
  local app_base="" where_app="your app folder"
  if [[ "${FRAMEWORK:-}" == "r-shiny" && "${ENTRY_FILE:-}" == */* ]]; then
    app_base="${ENTRY_FILE%/*}"
    where_app="$app_base/, where your app runs from"
  fi

  local f rel hit line is_r kind name state expected place
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    rel="${f#"$PROJECT_DIR"/}"
    is_r=0
    case "$f" in *.py) ;; *) is_r=1 ;; esac

    while IFS= read -r hit; do
      [[ -n "$hit" ]] || continue
      line="${hit%%:*}"
      local where
      where="$(printf '%s\n' "${hit#*:}" | grep -oE "${ABS_PATH_RE}[^\"']*" | head -n 1 || true)"
      found+="N$US""$rel:$line: uses \"${where:1}\" — a location on your own computer (or outside the app) that the server can't see. Put the file in your app folder and use just its name, or use your data folder (step 2)."$'\n'
    done < <(grep_code_lines "$ABS_PATH_RE" "$f")

    if [[ "$is_r" -eq 1 ]]; then
      while IFS= read -r hit; do
        [[ -n "$hit" ]] || continue
        found+="N$US""${rel}:${hit%%:*}: calls setwd(). On the server the app already runs from its own folder, and that folder won't exist there — remove this line."$'\n'
      done < <(grep_code_lines '\bsetwd[[:space:]]*\(' "$f")

      while IFS= read -r hit; do
        [[ -n "$hit" ]] || continue
        found+="N$US""${rel}:${hit%%:*}: calls install.packages(). Publishing installs your packages for you; installing again every time the app starts is slow and can fail. Remove this line."$'\n'
      done < <(grep_code_lines '\binstall\.packages[[:space:]]*\(' "$f")

      while IFS= read -r hit; do
        [[ -n "$hit" ]] || continue
        found+="N$US""${rel}:${hit%%:*}: calls runApp(). The server starts your app itself, and a second runApp() keeps it from ever finishing starting up. Remove this line (keep the shinyApp(...) call)."$'\n'
      done < <(grep_code_lines '\brunApp[[:space:]]*\(' "$f")
    fi

    # Quoted data file names, checked against what's in the folder below.
    while IFS="$US" read -r line kind name; do
      [[ -n "$name" ]] || continue
      name="${name#./}"
      case "$name" in
        *://*|/*|~*|[A-Za-z]:*|*\\*|*%*|*\{*|*\$*) continue ;;
        # A path up out of the app's folder is a real path, checked below.
        ../*) ;;
        # One piece of a name built at run time, paste0(sp, "_meta.json"):
        # no file is called that, so there's nothing to look for.
        [_.-]*) continue ;;
      esac
      if [[ "$kind" == "output" ]]; then
        written+="${name##*/}"$'\n'
        continue
      fi
      # Read from the data folder, which is mounted from elsewhere at run
      # time when the project doesn't ship one. Until it's been chosen
      # (DATA_DIR) there's nothing to check the name against.
      if [[ "$has_data_dir" -eq 0 && "$name" == "$subdir"/* ]]; then
        DATA_DIR_REFS=$((DATA_DIR_REFS + 1))
        [[ -n "${DATA_DIR:-}" && -d "$DATA_DIR" ]] || continue
      fi
      expected=""
      [[ "$kind" == "whole" ]] && expected="$(expected_project_path "$app_base" "$name")"
      found+="F$US$rel:$line$US$kind$US$name$US$expected"$'\n'
      lookups+="$expected$US$name"$'\n'
    done < <(grep_code_lines "$DATA_FILE_RE" "$f" | IS_R="$is_r" quoted_data_files)
  done < <(list_code_files)

  # Each F line's answer is the next line of the lookup.
  while IFS="$US" read -r state place kind name expected; do
    case "$state" in
      N) add_code_note "$place"; continue ;;
      F) IFS= read -r state <&3 || state="ok" ;;
      *) continue ;;
    esac
    case "$state" in
      ok) ;;
      missing)
        # The app makes this file itself.
        [[ "$written" == *$'\n'"${name##*/}"$'\n'* ]] && continue
        # A piece of a path, in a project whose data isn't attached yet (no
        # data folder of its own, no DATA_DIR): it's most likely in the data
        # still to come, so there's nothing to check it against.
        [[ "$kind" == "piece" && "$has_data_dir" -eq 0 && -z "${DATA_DIR:-}" ]] && continue
        if [[ "$has_data_dir" -eq 0 && "$name" == "$subdir"/* && -z "$app_base" ]]; then
          add_code_note "$place: reads \"$name\", and there's no \"${name#"$subdir"/}\" in the data folder you chose. Check the name, or add the file to that folder."
          continue
        fi
        add_code_note "$place: reads \"$name\", which isn't in ${where_app}. If it's a data file, add it to the folder (or your data folder in step 2)." ;;
      elsewhere:*)
        add_code_note "$place: reads \"$name\", which isn't in ${where_app}, but there's one at \"${state#elsewhere:}\" in your project. If that's the one, write \"$(path_from_app_base "$app_base" "${state#elsewhere:}")\" instead." ;;
      case:*)
        # A whole path's spelling is reported as its code would write it.
        local real="${state#case:}"
        [[ "$kind" == "whole" ]] && real="$(path_from_app_base "$app_base" "$real")"
        add_code_note "$place: reads \"$name\", but the file is called \"$real\". Your computer ignores the difference in capital letters; the server doesn't. Make them match exactly." ;;
    esac
  done <<< "$found" 3< <([[ -z "$lookups" ]] || { printf '%s%s\n' "$lookups" "$US"; list_project_paths; } | resolve_project_files)

  check_project_setup
  return 0
}
