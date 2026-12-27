#!/usr/bin/env bash
# What a deploy writes to DASHBOARD_PROGRESS_FILE, which the desktop app's list
# of steps and its reasons for a failure come from. The real script runs, with
# stand-ins for docker and curl.
# shellcheck source-path=SCRIPTDIR
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
STUBS="$WORK/bin"
mkdir -p "$STUBS"

cat > "$STUBS/docker" <<'STUB'
#!/bin/bash
case "$1" in
  build)
    [[ "$*" == *"--target deps-base"* ]] || cat "$BUILD_OUTPUT"
    [[ -n "$BUILD_FAILS" && "$*" != *"--target"* ]] && exit 1
    exit 0 ;;
  run)
    case "$*" in
      *generate_lock.R*)
        [[ -n "$LOCK_FAILS" ]] && { echo "Failed to install required package(s) while generating renv.lock: sf"; exit 1; }
        out="$(printf '%s\n' "$@" | sed -n 's|:/generated$||p')"
        echo '{ "R": { "Version": "4.4.1" }, "Packages": {} }' > "$out/renv.lock" ;;
      *uv*) echo "dash==2.0" ;;
      *) [[ -n "$RUN_FAILS" ]] && { echo "docker: bind source path does not exist" >&2; exit 125; } ;;
    esac
    exit 0 ;;
  inspect) [[ "$*" == *RestartCount* ]] && { echo "$RESTARTS"; exit 0; }; exit 1 ;;
  exec) case "$*" in *"wc -l"*) echo 2 ;; *"tail -n 30"*) cat "$APP_OUTPUT" ;; esac ;;
  logs) cat "$APP_OUTPUT" ;;
esac
exit 0
STUB
cat > "$STUBS/curl" <<'STUB'
#!/bin/bash
printf "%s" "$ANSWER"
STUB
cat > "$STUBS/sleep" <<'STUB'
#!/bin/bash
[[ "$1" == 2 ]] && exec /bin/sleep 1
exit 0
STUB
chmod +x "$STUBS"/*

export BUILD_OUTPUT="$WORK/build.txt" APP_OUTPUT="$WORK/app.txt"
# deploy [VAR=x...] -- REGEX... : publish the project, check the progress file.
deploy() {
  local settings=()
  while [[ "$1" != "--" ]]; do settings+=("$1"); shift; done
  shift
  rm -f "$WORK/progress"
  env RESTARTS=0 ANSWER=200 BUILD_FAILS="" LOCK_FAILS="" RUN_FAILS="" \
    DASHBOARD_PROGRESS_FILE="$WORK/progress" PATH="$STUBS:$PATH" \
    "${settings[@]+"${settings[@]}"}" \
    /bin/bash "$REPO/deploy/build_and_run.sh" "$PROJECT" > "$WORK/output" 2>&1
  echo "exit=$?" >> "$WORK/progress"
  check_output "$(cat "$WORK/progress")" "$@"
}
steps() { sed -n 's/^step=\([a-z]*\) [0-9]*$/\1/p' "$WORK/progress" | awk '!seen[$0]++' | tr '\n' ' '; }
steps_are() { check_output "$(steps)" "^$1 \$"; }

cat > "$BUILD_OUTPUT" <<'OUT'
#6 [2/9] COPY apt_retry.sh /usr/local/bin/apt_retry.sh
#12 [7/9] RUN sh /usr/local/bin/pip_install.sh
#12 1.234 Collecting dash
#14 [9/9] COPY app/ .
OUT
project python
file app.py 'import dash\napp = dash.Dash(__name__)\n'
file requirements.txt 'dash\n'
deploy -- '^plan=base,packages,code,start$' '^lang=Python 3.11$' '^step=base [0-9]+$' '!^problem' '^exit=0$'
steps_are 'base packages code start'
# The log still has all of the build's output.
check_output "$(cat "$WORK/output")" 'Collecting dash' 'Deployed'

# The older builder words its steps differently.
printf 'Step 7/9 : RUN sh /usr/local/bin/pip_install.sh\nStep 9/9 : COPY app/ .\n' > "$BUILD_OUTPUT"
deploy -- '^exit=0$'
steps_are 'base packages code start'

# It stops while installing. BuildKit then prints the Dockerfile around the
# failure, which mentions the step that never ran.
cat > "$BUILD_OUTPUT" <<'OUT'
#12 [7/9] RUN sh /usr/local/bin/pip_install.sh
#12 6.622 ERROR: No matching distribution found for dahs==1
#12 6.622 ERROR: No matching distribution found for dahs==1
  44 |     COPY app/ .
OUT
deploy BUILD_FAILS=1 -- '^problem=build$' '^problem_line=ERROR: No matching distribution found for dahs==1$' '^exit=1$'
steps_are 'base packages'
check_output "$(grep -c '^problem_line=' "$WORK/progress")" '^1$'
# Nothing recognisable: no made-up reason.
printf '#12 [7/9] RUN sh /usr/local/bin/pip_install.sh\nsomething odd\n' > "$BUILD_OUTPUT"
deploy BUILD_FAILS=1 -- '^problem=build$' '!^problem_line='

# It builds and then crashes: the researcher's own line and the error, without
# the server's.
cat > "$APP_OUTPUT" <<'OUT'
[2026-01-01 10:00:00 +0000] [7] [ERROR] Exception in worker process
Traceback (most recent call last):
  File "/usr/local/lib/python3.11/site-packages/gunicorn/arbiter.py", line 609, in spawn
    worker.init_process()
  File "/app/app.py", line 3, in <module>
    sites = open("sites.csv")
            ^^^^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] No such file or directory: 'sites.csv'
[2026-01-01 10:00:00 +0000] [7] [INFO] Worker exiting (pid: 7)
OUT
deploy ANSWER=000 RESTARTS=1 -- '^problem=crash$' '^problem_line=  File "/app/app.py", line 3' \
  '^problem_line=FileNotFoundError: ' '!gunicorn' '!Worker exiting' '!\^\^\^' '^exit=1$'
printf 'Killed\n' > "$APP_OUTPUT"
deploy ANSWER=000 RESTARTS=1 -- '^problem_line=Killed$'
deploy RUN_FAILS=1 -- '^problem=docker$' '^problem_line=docker: bind source path' '^exit=1$'

# uv's lock is read before anything else; the image isn't needed for it.
project from-uv
file app.py 'import dash\napp = dash.Dash(__name__)\n'
file pyproject.toml '[project]\nname = "x"\n'
file uv.lock 'version = 1\n'
printf '#12 [7/9] RUN sh /usr/local/bin/pip_install.sh\n#14 [9/9] COPY app/ .\n' > "$BUILD_OUTPUT"
deploy -- '^plan=lockfile,base,packages,code,start$' '^exit=0$'
steps_are 'lockfile base packages code start'

# R, without and then with a renv.lock.
cat > "$BUILD_OUTPUT" <<'OUT'
#12 [final 2/9] COPY app/renv.lock /tmp/renv-project/renv.lock
#13 [final 3/9] COPY install_deps.R /tmp/install_deps.R
#15 [final 4/9] RUN Rscript /tmp/install_deps.R /tmp/renv-project
#17 [final 6/9] COPY app/ /srv/shiny-server/
OUT
project r
file app.R 'library(shiny)\nshinyApp(fluidPage(), function(input, output) {})\n'
deploy LOCK_FAILS=1 -- '^problem=packages$' '^problem_line=Failed to install required package' '^exit=1$'
steps_are 'base lockfile'
deploy -- '^plan=base,lockfile,packages,code,start$' '^lang=R 4.4.1$' '^exit=0$'
steps_are 'base lockfile packages code start'
deploy -- '^plan=base,packages,code,start$'
steps_are 'base packages code start'
cat > "$APP_OUTPUT" <<'OUT'
Loading required package: shiny
Error in file(file, "rt") : cannot open the connection
Calls: runApp ... eval -> eval -> read.csv
In addition: Warning message:
In file(file, "rt") :
  cannot open file 'counts.csv': No such file or directory
Execution halted
OUT
deploy ANSWER=500 -- '^problem=r-error$' '^problem_line=Error in file' "^problem_line=  cannot open file 'counts.csv'" \
  '!Calls:' '!Execution halted' '!Loading required' '^exit=1$'
# What a container really prints: the file is named before the error, not after.
cat > "$APP_OUTPUT" <<'OUT'
Warning: package 'shiny' was built under R version 4.4.2
Warning in file(file, "rt") :
  cannot open file 'counts.csv': No such file or directory
Error in file(file, "rt") : cannot open the connection
Calls: runApp ... eval -> ..stacktraceon.. -> read.csv -> read.table -> file
Execution halted
OUT
deploy ANSWER=500 -- '^problem=r-error$' '^problem_line=Warning in file' \
  "^problem_line=  cannot open file 'counts.csv'" '^problem_line=Error in file' \
  '!built under' '!Calls:' '^exit=1$'
# A warning that has nothing to do with the error isn't given as its reason.
cat > "$APP_OUTPUT" <<'OUT'
Warning: package 'shiny' was built under R version 4.4.2
Error in library(leaflet) : there is no package called 'leaflet'
Execution halted
OUT
deploy ANSWER=500 -- '^problem_line=Error in library' '!built under'

# Nobody asked: nothing is written, and nothing complains.
rm -f "$WORK/progress"
env -u DASHBOARD_PROGRESS_FILE RESTARTS=0 ANSWER=200 PATH="$STUBS:$PATH" \
  /bin/bash "$REPO/deploy/build_and_run.sh" "$PROJECT" > "$WORK/output" 2>&1
check_output "exit=$? $(cat "$WORK/progress" 2>/dev/null)" '^exit=0 $'
# A file that can't be written doesn't stop a deploy.
deploy DASHBOARD_PROGRESS_FILE="$WORK/no/such/folder" -- '^exit=0$'

finish
