#!/usr/bin/env bash
# What a dry run says about some seventy small projects: the framework, the
# main file, the base image, and the notes about the code.
# shellcheck source-path=SCRIPTDIR
# shellcheck disable=SC2016  # the $ in the R code is meant literally
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

STREAMLIT='import streamlit as st\nst.write(1)\n'
DASH='import dash\napp = dash.Dash()\nserver = app.server\nif __name__ == "__main__":\n    app.run()\n'
SHINY='library(shiny)\nui <- fluidPage()\nserver <- function(input, output) {}\nshinyApp(ui, server)\n'
rmd() { file "$1" "---\ntitle: x\n$2\n---\n"; }

# --- the examples ---
example() {
  PROJECT="$REPO/examples/$1"
  shift
  check -- "$@"
}
example r-shiny-hello-world      '^framework=r-shiny$'      '^entry_file=app.R$'  '^entry_state=conventional$'
example dash-hello-world         '^framework=dash$'         '^entry_file=app.py$' '^deps_state=present$'
example python-shiny-hello-world '^framework=python-shiny$' '^entry_file=app.py$' '^deps_state=present$'
example streamlit-hello-world    '^framework=streamlit$'    '^deps_state=present$'
example r-shiny-researcher-style '^framework=r-shiny$'      '^entry_state=detected$'

# --- which Python file is the dashboard ---
project app-py-wins
file app.py "$DASH"
file another.py "$DASH"
check -- '^entry_file=app.py$' '^entry_state=conventional$'
project streamlit-app-wins
file app.py "$STREAMLIT"
file streamlit_app.py "$STREAMLIT"
check -- '^entry_file=streamlit_app.py$' '^entry_state=conventional$'
project dash-with-helper
file app.py "$DASH"; file callbacks.py 'from dash import Input, Output\n'; file requirements.txt 'dash\n'
check -- '^entry_file=app.py$' '^entry_state=conventional$' '^code_notes=0$'

project dash-helper-sorts-first
file dashboard.py "$DASH"; file callbacks.py 'from dash import Input\n'
check -- '^entry_file=dashboard.py$'

project two-streamlit-files
file main.py "$STREAMLIT"; file charts.py 'import streamlit as st\ndef f(): st.write(1)\n'
check -- '^entry_state=ambiguous$' '^entry_file=$' '^entry_candidate_1=charts.py$' \
         '^entry_candidate_2=main.py$' '^framework=streamlit$'

project helper-is-imported
file main.py "from utils import x\n$STREAMLIT"; file utils.py 'from charts import y\n'
file charts.py 'import streamlit as st\n'; file test_main.py 'import streamlit\nimport main\n'
check -- '^entry_file=main.py$' '^entry_candidate_count=2$'

project streamlit-pages-by-name
file home.py "$STREAMLIT"; file nav.py 'import streamlit as st\nst.navigation([st.Page("home.py")]).run()\n'
check -- '^entry_file=nav.py$'

project dash-started-from-index
file app.py 'import dash\napp = dash.Dash()\nserver = app.server\n'
file callbacks.py 'from dash import Input\nfrom app import app\n'
file index.py 'from dash import dcc\nfrom app import app\nimport callbacks\napp.layout = 1\n'
check -- '^entry_file=index.py$'

project files-import-each-other
file app.py "$DASH\nimport callbacks\n"; file callbacks.py 'from app import app\nfrom dash import Input\n'
check -- '^entry_file=app.py$'

project two-dash-apps
file one.py "$DASH"; file two.py "$DASH"
check -- '^entry_state=ambiguous$'
check FRAMEWORK=dash -- '^entry_state=ambiguous$'
check ENTRY_FILE=two.py -- '^entry_state=chosen$' '^entry_file=two.py$' '^entry_candidate_1=one.py$'

project streamlit-by-convention
file app.py "$STREAMLIT"; file streamlit_app.py "$STREAMLIT"
check -- '^entry_file=streamlit_app.py$'

# --- R beside Python, and two frameworks ---
project python-app-old-r-subfolder
file app.py "$STREAMLIT"; file old_shiny/app.R "$SHINY"
check -- '^framework=streamlit$' '^entry_file=app.py$'

project r-and-python
file app.py "$DASH"; file scratch.R "$SHINY"; file requirements.txt 'dash\n'
check -- '^entry_state=ambiguous$' '^entry_candidate_1=scratch.R$' '^entry_candidate_2=app.py$'
check ENTRY_FILE=app.py -- '^framework=dash$' '^entry_file=app.py$' '^entry_candidate_1=scratch.R$'
check ENTRY_FILE=scratch.R -- '^framework=r-shiny$' '^entry_candidate_2=app.py$'

project dash-and-streamlit-files
file app.py "$DASH"; file old.py "$STREAMLIT"
check -- '^entry_state=ambiguous$' '^entry_candidate_2=old.py$'

project r-with-weak-python
file app.R "$SHINY"; file helper.py 'import dash\n'
check -- '^framework=r-shiny$' '^entry_file=app.R$'

project one-file-two-frameworks
file app.py "import streamlit as st\n$DASH"
check -- 'more than one kind'
check FRAMEWORK=dash -- '^framework=dash$'

# --- how each framework is recognised ---
project shiny-express;   file app.py 'from shiny.express import input, render, ui\n'
check -- '^framework=python-shiny$' '^entry_file=app.py$'
project shiny-dotted;    file app.py 'import shiny\nfrom shiny import ui\napp = shiny.App(ui.page_fluid(), None)\n'
check -- '^framework=python-shiny$'
project shiny-core;      file app.py 'from shiny import App, ui\napp = App(ui.page_fluid(), None)\n'
file module.py 'from shiny import module, ui\n'
check -- '^framework=python-shiny$' '^entry_candidate_count=1$'
project commented-out;   file app.py "# was: import dash\n# app = Dash()\n$STREAMLIT"
check -- '^framework=streamlit$'
project similar-names;   file app.py "import dashscope\nfrom dash_utils import x\n$STREAMLIT"
check -- '^framework=streamlit$'
project dash-second-import; file app.py 'import pandas as pd, dash\napp = dash.Dash(__name__)\n'
check -- '^framework=dash$'
project dash-extensions; file app.py 'from dash_extensions.enrich import DashProxy\napp = DashProxy()\n'
file requirements.txt 'dash-extensions\n'
check -- '^framework=dash$' '^code_notes=0$'
project hyphen;          file my-app.py "$DASH"
check ENTRY_FILE=my-app.py -- '^entry_file=my-app.py$'
project dot-in-name;     file v1.2.py 'from shiny.express import ui\n'
check -- 'has a dot'

# --- R main files ---
project pair;            file ui.R 'x\n'; file server.R 'x\n'
check -- '^entry_file=server.R$' '^entry_candidate_count=1$'
check ENTRY_FILE=ui.R -- '^entry_file=server.R$'
project pair-lower-case; file ui.r 'x\n'; file server.r 'x\n'
check -- '^entry_file=server.r$' '^entry_state=conventional$' '^entry_point_desc=ui.R/server.R$'
project pair-subfolder;  file app/ui.R 'x\n'; file app/server.R 'x\n'
check -- '^entry_file=app/server.R$' '^entry_state=detected$'
check ENTRY_FILE=app/ui.R -- '^entry_file=app/server.R$' '^entry_state=chosen$'
project other-name-beside-app-r; file app.R "$SHINY"; file new.R "$SHINY"
check -- '^entry_file=app.R$'
check ENTRY_FILE=new.R -- 'also contains an app.R'
project two-rmds;        rmd a.Rmd 'runtime: shiny'; rmd b.Rmd 'runtime: shiny'
check -- '^entry_state=ambiguous$' '^entry_candidate_2=b.Rmd$'
check ENTRY_FILE=b.Rmd -- '^entry_file=b.Rmd$' '^framework=r-shiny$'
project index-rmd;       rmd a.Rmd 'runtime: shiny'; rmd index.Rmd 'server: shiny'
check -- '^entry_file=index.Rmd$'
project rmd-and-readme;  rmd a.Rmd 'runtime: shinyrmd'; rmd README.Rmd 'output: x'
check -- '^entry_file=a.Rmd$' '^entry_candidate_count=1$'

# --- saying what's wrong ---
project not-there;       rmdir "$PROJECT"
check -- "There's no folder at"
project a-file;          rmdir "$PROJECT"; printf x > "$PROJECT"
check -- 'is a file'
project python-subfolder; file src/app.py "$STREAMLIT"
check -- 'in a subfolder \(src/app.py\)'
project flask;           file app.py 'from flask import Flask\n'
check -- 'is a Flask app'
project quarto;          file d.qmd 'x\n'
check -- 'Quarto'
project notebook;        file d.ipynb 'x\n'
check -- 'Jupyter'
project plain-report;    rmd a.Rmd 'output: html_document'
check -- "it's a report"
project never-called;    file w.R 'ui <- 1\nserver <- 2\n'
check -- 'never calls shinyApp'
project golem;           file DESCRIPTION x; file inst/app.R x
check -- 'golem'
project empty
check -- "What's looked for"
check FRAMEWORK=Dash -- 'Unknown FRAMEWORK'
check DATA_SUBDIR=a/b -- 'must be a single folder name'

# --- base image ---
for line in 'library(sf, quietly = TRUE)' 'pacman::p_load(shiny, sf, terra)' \
            'p_load(\n  shiny,\n  tmap\n)' 'library(tmap)' 'x <- ggspatial::annotation_scale()' \
            'pk <- c("shiny", "sf")\nlapply(pk, library, character.only = TRUE)'; do
  project mapping; file app.R "$line\n$SHINY"
  check -- '^base_image=rocker/geospatial:4.4.1$' '^uses_geospatial=1$'
done
for line in '# library(sf)' 'library(dplyr)' 'library(sfun)' 'x <- "sf"'; do
  project not-mapping; file app.R "$line\n$SHINY"
  check -- '^base_image=rocker/r-ver:4.4.1$'
done
project lock-beside-subfolder-app; file app/app.R "$SHINY"
file app/renv.lock '{\n "R": {\n  "Version": "4.3.2"\n },\n "Packages": {\n  "raster": {\n   "Package": "raster"\n  }\n }\n}\n'
check -- '^base_image=rocker/geospatial:4.3.2$' '^deps_state=present$'
check BASE_IMAGE=my/image:1 -- '^base_image=my/image:1$' '^base_image_source=override$'
# "default" is nothing recorded; "fallback" is something that can't be used.
project no-version; file app.R "$SHINY"
check -- '^base_image=rocker/r-ver:4.4.1$' '^base_image_source=default$'
project too-old; file app.R "$SHINY"
file renv.lock '{\n "R": {\n  "Version": "3.6.3"\n },\n "Packages": {}\n}\n'
check -- '^base_image=rocker/r-ver:4.4.1$' '^base_image_source=fallback$' '^lang_version=3.6.3$'

python_version() {
  project python-version; file app.py "$STREAMLIT"; file "$1" "$2"
  check -- "$3"
}
POETRY='[tool.poetry.dependencies]\npython = '
python_version .python-version '3.10\n'                                   '^base_image=python:3.10-slim$'
python_version runtime.txt     'python-3.9.18\n'                          '^base_image=python:3.9-slim$'
python_version pyproject.toml  'requires-python = ">=3.12"\n'             '^base_image=python:3.12-slim$'
python_version pyproject.toml  "$POETRY\"~3.9\"\n"                        '^base_image=python:3.9-slim$'
python_version pyproject.toml  "$POETRY\"^3.10\"\n"                       '^base_image=python:3.11-slim$'
python_version pyproject.toml  "$POETRY\">=3.8,<3.11\"\n"                 '^base_image=python:3.10-slim$'
python_version Pipfile         '[requires]\npython_version = "3.10"\n'    '^base_image=python:3.10-slim$'
python_version environment.yml 'dependencies:\n  - python=3.9\n'          '^base_image=python:3.9-slim$'
python_version environment.yml 'dependencies:\n  - python=3.10.4=h12_0\n' '^base_image=python:3.10-slim$'
python_version environment.yml 'dependencies:\n  - python-dateutil=2.8\n' '^base_image=python:3.11-slim$'

# --- notes about the code ---
project files-it-writes-r; mkdir "$PROJECT/data"
file app.R 'library(shiny)
output$d <- downloadHandler(filename = "results.csv", content = function(f) write.csv(x, f))
saveRDS(x, "cache.rds")
y <- readRDS("cache.rds")
write.csv(read.csv("really_missing.csv"), "out.csv")
a <- tags$a(href = "/home/")
b <- read.csv("/Users/me/x.csv")
setwd("/x")
shinyApp(ui, server)
'
check -- '^code_notes=3$' 'app.R:5: reads "really_missing.csv"' 'app.R:7: uses "/Users/me/x.csv"' 'app.R:8: calls setwd'

project files-it-writes-python; mkdir "$PROJECT/data"; file requirements.txt 'streamlit\n'
file app.py 'import streamlit as st
df.to_csv("o1.csv")
with open("o2.txt", "w") as f: pass
with open("gone.txt") as f: pass
st.download_button("Get", data, file_name="o3.csv")
'
check -- '^code_notes=1$' 'app.py:4: reads "gone.txt"'

project where-files-are
file data/area/area.geojson x; file data/Deep/One.csv x; file Top.csv x
file app.R 'a <- file.path(D, "area", "area.geojson")
b <- read.csv("top.csv")
c <- read.csv("One.csv")
d <- file.path(D, "one.csv")
e <- read.csv("data/Deep/One.csv")
f <- read.csv("data/deep/One.csv")
g <- file.path(D, "nothere.csv")
shinyApp(ui, server)
'
check -- '^code_notes=5$' '_1=app.R:2: .*called "Top.csv"' '_2=app.R:3: .*one at "data/Deep/One.csv"' \
         '_3=app.R:4: .*called "One.csv"' '_4=app.R:6: .*called "data/Deep/One.csv"' '_5=app.R:7: .*nothere.csv'

project data-attached-later; file app.R 'read.csv("data/a.csv")\nshinyApp(ui, server)\n'
check -- '^code_notes=0$' '^data_dir_refs=1$'

project missing-framework; file app.py "$STREAMLIT"; file requirements.txt 'pandas\n'
check -- "doesn't list streamlit"
project nested-list;     file app.py "$STREAMLIT"; file requirements.txt '-r base.txt\n'; file base.txt 'Streamlit\n'
check -- '^code_notes=0$'
project utf16-list;      file app.py "$STREAMLIT"
printf 'streamlit==1.4\r\n' | iconv -t UTF-16 > "$PROJECT/requirements.txt"
check -- '^code_notes=0$'
project latin1-code
printf '# r\351sum\351\nx <- "caf\351"\nlibrary(shiny)\nlibrary(sf)\nshinyApp(ui, server)\n' > "$PROJECT/app.R"
check -- '^framework=r-shiny$' '^entry_file=app.R$' '^base_image=rocker/geospatial'
project latin1-rmd
printf -- '---\ntitle: r\351sum\351\nruntime: shiny\n---\n' > "$PROJECT/report.Rmd"
check -- '^framework=r-shiny$' '^entry_file=report.Rmd$'
project conda-list;      file app.py "$STREAMLIT"
file requirements.txt 'streamlit==1.40\npandas @ file:///croot/pandas_1/work\npywin32==306\ncolorama; sys_platform == "win32"\n'
check -- '^code_notes=2$' 'starting with pandas' 'lists pywin32, which'
project no-list;         file app.py "$STREAMLIT"
check -- '^deps_state=missing$'

project interactive;     file app.R 'library(shiny)\nif (interactive()) {\n  shinyApp(ui, server)\n}\n'
check -- 'app.R:2: only calls shinyApp'
file app.R 'library(shiny)\nif (interactive()) {\n  print(1)\n} else {\n  shinyApp(ui, server)\n}\n'
check -- '^code_notes=0$'

# Data kept in a folder of its own: names are checked once it's been chosen.
project chosen-data;     file app.py "import dash\nimport pandas as pd\napp = dash.Dash()\npd.read_csv('data/Counts.csv')\n"
file requirements.txt 'dash\npandas\n'
mkdir -p "$WORK/volume/sites"; : > "$WORK/volume/counts.csv"; : > "$WORK/volume/sites/a.csv"
ln -s "$WORK/volume" "$WORK/linked-volume"
check -- '^code_notes=0$' '^data_dir_refs=1$'
check DATA_DIR="$WORK/volume" -- '^code_notes=1$' 'the file is called "data/counts.csv"' '^data_dir_refs=1$'
file app.py "import dash\nimport pandas as pd\napp = dash.Dash()\npd.read_csv('data/counts.csv')\npd.read_csv('data/sites/a.csv')\n"
check DATA_DIR="$WORK/volume" -- '^code_notes=0$'
check DATA_DIR="$WORK/linked-volume" -- '^code_notes=0$'
file app.py "import dash\nimport pandas as pd\napp = dash.Dash()\npd.read_csv('data/birds.csv')\n"
check DATA_DIR="$WORK/volume" -- '^code_notes=1$' 'no "birds.csv" in the data folder you chose'

# A project folder that is itself called data is still read.
project data;            file app.R "setwd('/x')\n$SHINY"
check -- 'calls setwd'

# --- where it will be published ---
project proxy;           file app.R "$SHINY"
check -- '^proxy_enabled=0$' '^app_bind_addr=0.0.0.0$' '^app_host_port=80$'
printf 'APP_BIND_ADDR=127.0.0.1\nAPP_HOST_PORT=8080\n' > "$WORK/proxy.env"
check DASHBOARD_PROXY_ENV="$WORK/proxy.env" -- '^proxy_enabled=1$' '^app_bind_addr=127.0.0.1$' '^app_host_port=8080$'
# A damaged settings file must stop, never fall back to an open port.
printf 'APP_HOST_PORT=\n' > "$WORK/proxy.env"
check DASHBOARD_PROXY_ENV="$WORK/proxy.env" -- 'does not define a usable' '!^app_bind_addr'

# A dry run changes nothing in the project.
project untouched;       file app.R "library(sf)\n$SHINY"; file .Rprofile 'source("renv/activate.R")\n'
before="$(find "$PROJECT" -type f -exec cksum {} + | sort)"
check -- '^deps_state=will-generate-renv$'
CHECKS=$((CHECKS + 1))
[[ "$before" == "$(find "$PROJECT" -type f -exec cksum {} + | sort)" ]] || fail "the dry run changed the project"

finish
