<div align="center">

# Jetstream2 Dashboard Deploy

### Get your research dashboard off your laptop and onto the open web — without learning Docker.

Point it at an **R Shiny**, **Plotly Dash**, **Python Shiny**, or **Streamlit** project.<br>
Get back a public URL that stays up.

[**📖 Read the guide**](https://jetstream2-dashboard-deploy.readthedocs.io/) · [**▶ Watch the tutorial**](https://youtu.be/TPknG3Bp8kc) · [Quick start](#quick-start-command-line) · [How it works](#how-it-works) · [Getting help](#getting-help)

[![Docs](https://readthedocs.org/projects/jetstream2-dashboard-deploy/badge/?version=latest)](https://jetstream2-dashboard-deploy.readthedocs.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Tests](https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy/actions/workflows/tests.yml/badge.svg)](https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy/actions/workflows/tests.yml)
![Frameworks](https://img.shields.io/badge/R%20Shiny%20·%20Dash%20·%20Python%20Shiny%20·%20Streamlit-supported-success)

<a href="https://youtu.be/TPknG3Bp8kc"><img src="docs/assets/readme/04-video.png" alt="Watch the video tutorial on YouTube: Put your dashboard on the web with Jetstream2, 6 minutes, no terminal needed" width="75%"></a>
<br><em>The whole process in six minutes, from creating the server to sharing the link. Opens on YouTube.</em>

</div>

---

## The problem

You built a dashboard. It works on your laptop. Now a collaborator wants to see it, a reviewer wants a link, and a funder wants it to still work in three years.

Between you and that link sits a stack most researchers were never meant to learn: containers, reverse proxies, WSGI servers, TLS certificates, package pinning, and a Linux server you have to keep alive.

**This project removes that stack from your job description.**

<div align="center">
  <img src="docs/assets/readme/01-desktop-app.png" alt="The Deploy My Dashboard application, with four tabs: your app, your data, publish and manage. It has recognised a Plotly Dash project, and the bar at the top shows that it is live, with its link and a Copy link button." width="85%">
  <br><em>The desktop application, with a demo project published.</em>
</div>

## What it does

Drop in a project. It reads your code to work out which of the four frameworks you're using, builds a self-contained image with the right dependencies, and serves it on port 80 behind a proper web server.

|  |  |
|---|---|
| 🔍 **Works out your framework from your code** | Not from filenames — `app.py` could be three different things. It reads the imports. |
| 🧩 **Takes your project as it is** | Your main file doesn't need to be called `app.R`, your spreadsheets can sit next to your code, and a stale `.Rprofile` won't crash it. If several files could be the app, it asks. |
| 🔎 **Checks your code for laptop-only habits** | Paths to your own disk, `setwd()`, file names whose capitals don't match — flagged with file and line before you publish. |
| 📦 **Handles the dependency mess** | Uses the R or Python version your project records. Generates a missing `renv.lock` for you. Detects geospatial R projects and switches to a GDAL-ready base image automatically. |
| 🗄️ **Small data travels with the app; big data stays put** | A few files next to your code are published with it. A large dataset lives on a storage volume and is attached at run time — so updating it takes a restart, not a rebuild. |
| 🌐 **Production web server included** | nginx in front, with WebSockets, gzip, rate limiting and a real maintenance page. One button turns on free HTTPS, renewed automatically, with the name Jetstream2 already gives your server or one of your own. |
| 🔒 **Open to everyone, or just your group** | Anyone with the link can see it, or add one shared password from the app. No changes to your code. |
| ❤️ **Stays up** | If a new version won't start, the previous one is put back. Restarts on crash, and a watchdog catches the harder failure — alive but no longer answering. Survives reboots. |
| 🖥️ **No terminal required** | A desktop application walks researchers through it step by step, always showing what's live and what's left to do. It's a thin front end over the same scripts, so nothing is hidden. |

<div align="center">
  <img src="docs/assets/readme/02-published-dashboard.png" alt="A published dashboard: a chart of dissolved oxygen at three river stations, with menus to choose the measure and stations" width="85%">
  <br><em>The same project, published. (A demo; the data is made up.)</em>
</div>

## Who this is for

**Researchers** who have a working dashboard and need it online, permanently, without becoming a systems administrator. → **[Start with the guide.](https://jetstream2-dashboard-deploy.readthedocs.io/)**

**Research computing staff** supporting them, who want one repeatable path instead of a bespoke setup per project. → [Technical reference](docs/user-guide/reference/deployment.md)

Built for [Jetstream2](https://jetstream-cloud.org/), the NSF-funded research cloud — free to U.S. researchers through [ACCESS](https://access-ci.org/).

## How it works

Two scripts with one clean split between them. **`bootstrap.sh` provisions the host; `build_and_run.sh` provisions the app.**

```
                    ┌────────────────────────────────────────────────┐
   internet  ───→   │  nginx  :80/:443                               │
                    │    HTTPS · password · WebSockets · rate limits │
                    └───────────────────┬────────────────────────────┘
                                        │  127.0.0.1
                    ┌───────────────────▼────────────────────────────┐
                    │  your dashboard, in a container                │
                    │    Shiny Server │ gunicorn │ shiny │ streamlit │
                    └───────────────────┬────────────────────────────┘
                                        │
                    ┌───────────────────▼────────────────────────────┐
                    │  large data, mounted from a storage volume     │
                    └────────────────────────────────────────────────┘
```

Your code — and any small data kept beside it — is baked into the image, so it's self-contained and versioned. Large data on a storage volume is not, so you can update it without rebuilding. A health check feeds a watchdog that restarts the container if it stops answering.

<div align="center">
  <img src="docs/assets/readme/03-manage-tab.png" alt="The Manage tab, which says everything is working, with buttons to restart, stop, and save a report, and what the app printed" width="85%">
  <br><em>The Manage tab says whether it's working and, if not, which part isn't.</em>
</div>

## Quick start (command line)

For the click-through version, see **[the guide](https://jetstream2-dashboard-deploy.readthedocs.io/)** — it starts from creating the Jetstream2 instance.

You need an Ubuntu 22.04 or 24.04 instance with about 60 GB of disk (an `m3.medium`, or an `m3.small` with a custom disk size).

```bash
git clone https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy.git
cd Jetstream2_Dashboard_Deploy

# One-time: provision the host (Docker, nginx, swap, TLS, watchdog)
sudo ./deploy/bootstrap.sh

# Deploy any of the 4 frameworks — no config, no Dockerfile to pick
./deploy/build_and_run.sh /path/to/your/project
```

Visit `http://<instance-ip>/`.

```bash
# See what it would do, without building anything
./deploy/build_and_run.sh --dry-run /path/to/your/project

# When the page won't load: which layer is broken?
./deploy/manage.sh health
```

Try it against a bundled example first — one per framework, in [`examples/`](examples/):

```bash
./deploy/build_and_run.sh examples/streamlit-hello-world
```

> [!NOTE]
> `bootstrap.sh` is optional. Without it the container publishes port 80 directly. With it, nginx serves port 80 while the app binds loopback only — which is what makes TLS, rate limiting and a maintenance page possible.

> [!IMPORTANT]
> A successful deploy means your dashboard is **reachable**, not that it's **correct**. Shiny and Streamlit render their own errors as a page and still answer HTTP 200. Always open it once.

## Documentation

| | |
|---|---|
| 📖 **[User guide](https://jetstream2-dashboard-deploy.readthedocs.io/)** | Start here. Creating the instance and storage volume, preparing your project, publishing it, keeping it running. Assumes no Docker and no terminal. |
| 🤖 **[Publish with an AI assistant](docs/user-guide/part3-deploy/with-an-ai-assistant.md)** | One message to paste into Claude Code, or another assistant that can run commands on your computer. It follows [`AI_ASSISTANT.md`](AI_ASSISTANT.md). |
| 🔧 **[Deployment reference](docs/user-guide/reference/deployment.md)** | Every environment variable, health verdict, and design decision, with the reasoning. |
| 📤 **[Getting files onto the instance](docs/user-guide/reference/getting-your-files-onto-the-instance.md)** | Git, drag-and-drop, rsync, cloud storage. |
| ⌨️ **[Command line equivalents](docs/user-guide/reference/command-line.md)** | Every button in the application, and the command it runs. |
| 📋 **[Command cheat sheet](docs/user-guide/reference/command-cheatsheet.md)** | Raw Docker, nginx, logs, disk and host-health commands, grouped by task. |

<details>
<summary><b>What's in this repository</b></summary>

```
deploy/
├── build_and_run.sh         # the one script: detect framework, build, run, smoke-test
├── bootstrap.sh             # root-only: provision the host (Docker, nginx, TLS, swap, autoheal)
├── publish.py               # publish in the background, with an answer a program can read
├── manage.sh                # status / health / url / logs / restart / stop / disk / cleanup / report
├── password.sh              # root-only: one shared password for the dashboard, on or off
├── deploy.env.example       # template for bootstrap's host-specific settings
├── lint.sh                  # shellcheck + python syntax check (the tests are in ../tests/)
├── lib/
│   ├── common.sh            #   shared build/run/retry/smoke-test/data-dir logic
│   ├── detect_framework.sh  #   framework and main-file detection
│   ├── base_image.sh        #   which R or Python to build on, from the project's own files
│   ├── check_code.sh        #   advisory check for laptop-only habits in the code
│   ├── deps.sh              #   the package list: whose it is, and when to refresh it
│   ├── progress.sh          #   which step a deploy is on, and why it failed
│   ├── proxy.sh             #   where the container binds, and how it's health-checked
│   ├── disk.sh              #   free space, and reclaiming it
│   ├── domain.sh            #   this server's own name, and whether another points here
│   ├── host_apt.sh          #   package installs that wait for Ubuntu's own updates
│   ├── vnc_firewall.sh      #   root-only: keep the web desktop's port off the internet
│   ├── wait_for_volumes.sh  #   root-only: at boot, start Docker after the data volume
│   └── persist_mount.sh     #   root-only: make a data volume survive reboot
├── nginx/                   # the reverse proxy config + maintenance page
├── docker/                  # one Dockerfile per framework, plus the scripts they use
├── gui/                     # the desktop application (Tkinter, stdlib only)
├── desktop/                 # launcher icon + scripts to build and clean the researcher image
└── app/                     # drop-in slot for the project to deploy (gitignored)

examples/                    # one minimal self-test app per framework, plus a
                             #   researcher-style R app (odd file name, data beside code)
tests/                       # tests that need no Docker; GitHub runs them on every push
docs/user-guide/             # the guide, published to Read the Docs
```

</details>

<details>
<summary><b>Managing a running dashboard</b></summary>

```bash
./deploy/manage.sh health     # which layer is broken — start here when the page won't load
./deploy/manage.sh status     # deployed / running / answering, plus the URL
./deploy/manage.sh logs 200   # the app's own log (stdout AND stderr)
./deploy/manage.sh restart    # restart without rebuilding
./deploy/manage.sh disk       # free space, and how much Docker can give back
./deploy/manage.sh cleanup    # give it back (safe: leaves your running image alone)
./deploy/manage.sh report     # one file to attach when asking for help
```

`health` is the one that matters. With nginx in front, an app failure and a proxy failure look identical from a browser but need completely different fixes — this says which you have.

The desktop application's **Manage** tab renders the same output, re-checks every 30 seconds, and has buttons for all of it. Full reference: [command reference](docs/user-guide/reference/deployment.md#command-reference).

</details>

<details>
<summary><b>Contributing and local development</b></summary>

```bash
./deploy/lint.sh                      # shellcheck over every tracked .sh, plus a Python syntax pass
./tests/run.sh                        # the tests: a few seconds, no Docker needed
git config core.hooksPath .githooks   # one-time: run both automatically before each commit
```

GitHub runs both on every push, on Ubuntu. They cover how a project is detected, checked and prepared, and the desktop app's logic, but not whether an image builds or an app starts; for that, run one of the bundled examples through `build_and_run.sh`. Note that R Shiny builds on Apple Silicon go through emulation, so they're slow but they do work.

Build the docs locally:

```bash
pip install -r docs/user-guide/requirements.txt
mkdocs serve        # http://127.0.0.1:8000
```

Design rationale for the repository itself lives in [`CLAUDE.md`](CLAUDE.md).

</details>

## Getting help

- **This project:** open a [GitHub issue](https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy/issues). Issues are public, so read [what to send](https://jetstream2-dashboard-deploy.readthedocs.io/en/latest/help/troubleshooting/#asking-for-help) first.
- **UMCES researchers** can also contact G. Burch Fisher, Ph.D. (Associate Research Scientist, CGC-SCIPE program, UMCES) or Stephen Conklin directly.
- **Jetstream2 itself** (allocations, instances, volumes): [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org)

## License

MIT — see [LICENSE](LICENSE).

Built for researchers using [Jetstream2](https://jetstream-cloud.org/). The desktop application vendors the MIT-licensed [Azure ttk theme](https://github.com/rdbende/Azure-ttk-theme).
