# Command line equivalents

The desktop application is a thin front end: every button runs one of the same
shell scripts a terminal user would run. Nothing is hidden, and the two paths
cannot drift apart because there is only one implementation.

This page maps one to the other. Run everything from the tooling directory:

```bash
cd ~/Jetstream2_Dashboard_Deploy
```

---

## Tab 1 · Your app

| In the application | On the command line |
|---|---|
| Choosing a folder, and what's reported about it | `./deploy/build_and_run.sh --dry-run /path/to/project` |
| The same, as parseable `key=value` | `./deploy/build_and_run.sh --dry-run --porcelain /path/to/project` |
| **Download** from a Git address | `git clone <url> ~/my-dashboard` |
| **Choose the .zip…** | `unzip ~/my-dashboard.zip -d ~/` |
| Choosing the **Main file** | `ENTRY_FILE=water_quality.R ./deploy/build_and_run.sh --dry-run /path/to/project` |
| **Not recognised?** and **Try again** | `FRAMEWORK=dash ./deploy/build_and_run.sh --dry-run /path/to/project` |
| **Worth checking in your code** | The `Code check:` lines of the dry run |

The dry run is strictly read-only: it starts nothing, writes nothing into your
project, and reports a missing dependency file rather than failing on it.

---

## Tab 2 · Your data

| In the application | On the command line |
|---|---|
| *In my app folder* | nothing — or `BUNDLE_DATA=1` if the project has a `data/` folder |
| *In a separate folder on this server* | `DATA_DIR=/media/volume/<name>` |
| **Folder name** your code uses | `DATA_SUBDIR=Inputs` |
| The list of locations | `lsblk -J -b` and `findmnt -J -b` |
| **Look in that folder now** | `ls -lh /media/volume/<name>/` · `du -sh` · `df -h` |
| **Make this permanent** | `sudo /usr/local/libexec/persist_mount.sh <uuid> /media/volume/<name> ext4` |
| Checking without changing | `./deploy/lib/persist_mount.sh --check <uuid> /media/volume/<name>` |

Transfer routes are covered in
[Getting files onto the instance](getting-your-files-onto-the-instance.md).

---

## Tab 3 · Publish

| In the application | On the command line |
|---|---|
| **Publish my dashboard** | `DATA_DIR=/media/volume/<name> ./deploy/build_and_run.sh /path/to/project`, plus `ENTRY_FILE=`, `DATA_SUBDIR=` or `BUNDLE_DATA=1` if tabs 1–2 set them |
| **Force framework** | `FRAMEWORK=dash ./deploy/build_and_run.sh …` |
| **Base image** | `BASE_IMAGE=python:3.9-slim ./deploy/build_and_run.sh …` |
| **App's internal port** | `CONTAINER_PORT=8080 ./deploy/build_and_run.sh …` |
| **Stop publishing** | ++ctrl+c++ |

The named steps and the reason for a failure come from a small file the deploy
writes as it goes. Set `DASHBOARD_PROGRESS_FILE=/path/to/file` to get the same
from a terminal; [what's in it](deployment.md#following-a-deploy-from-another-program).

A full deploy with everything specified:

```bash
DATA_DIR=/media/volume/salmon-data \
BASE_IMAGE=rocker/geospatial:4.4.1 \
./deploy/build_and_run.sh ~/salmon-dashboard
```

The application runs builds **detached** so they survive a dropped desktop
session. `publish.py` does the same from a terminal, and says how it ended:

```bash
./deploy/publish.py check ~/salmon-dashboard   # look only; changes nothing
./deploy/publish.py start ~/salmon-dashboard   # begins, and returns at once
./deploy/publish.py wait                       # the step it's on, or the result
./deploy/publish.py stop
```

It shares the application's record of what's running, so either can follow a
publish the other started. What it prints is in
[the reference](deployment.md#publishing-in-the-background).

---

## Tab 4 · Manage

| In the application | On the command line |
|---|---|
| The headline and **Technical details** | `./deploy/manage.sh health` |
| The same, as `key=value` | `./deploy/manage.sh health --porcelain` |
| Is it up? | `./deploy/manage.sh status` |
| **Open dashboard**, **Copy link** | `./deploy/manage.sh url` |
| **Restart** / **Start** | `./deploy/manage.sh restart` |
| **Stop** | `./deploy/manage.sh stop` |
| **What your app printed** · **Show latest** | `./deploy/manage.sh logs [N]` |
| **Storage** | `./deploy/manage.sh disk` |
| **Free up space** | `./deploy/manage.sh cleanup` |
| **Web address and HTTPS** · the name filled in | `./deploy/lib/domain.sh --own` (read-only) |
| **Web address and HTTPS** · **Check** | `./deploy/lib/domain.sh <name>` (read-only) |
| **Use this name with HTTPS** | `sudo ./deploy/bootstrap.sh --set-domain <name>` |
| **Stop using this name** | `sudo ./deploy/bootstrap.sh --clear-domain` |
| **Password** · **Turn on** / **Change** | `sudo ./deploy/password.sh --set` (asks for it) |
| **Password** · **Turn off** | `sudo ./deploy/password.sh --off` |
| **Save a report** | `./deploy/manage.sh report` |

`status`, `health`, `disk` and `cleanup` all accept `--porcelain`.

### The raw Docker equivalents

`manage.sh` is a wrapper. Underneath:

```bash
docker ps                                # what's running
docker ps -a                             # including stopped
docker logs dashboard-app                # your app's output
docker logs -f --tail 100 dashboard-app  # follow it live
docker stats --no-stream dashboard-app   # memory and CPU now
docker restart dashboard-app
docker exec -it dashboard-app bash       # a shell inside the container
```

!!! note "Why `manage.sh logs` and not `docker logs`"

    `manage.sh logs` merges stderr into stdout deliberately. Shiny Server,
    gunicorn and Streamlit all log to **stderr**, so anything capturing stdout
    alone comes back empty and looks broken.

---

## Host provisioning

A one-time setup that the prepared image has already done. The application
uses it for one thing: the buttons under **Web address and HTTPS** on the Manage tab run
`--set-domain` and `--clear-domain`.

```bash
sudo ./deploy/bootstrap.sh              # provision; safe to re-run
sudo ./deploy/bootstrap.sh <project>    # provision, then deploy
sudo ./deploy/bootstrap.sh --check      # read-only status snapshot
sudo ./deploy/bootstrap.sh --remove-proxy   # roll back to direct port 80
sudo ./deploy/bootstrap.sh --set-domain <name> [--email <addr>]   # HTTPS under a name
sudo ./deploy/bootstrap.sh --clear-domain    # back to http://<IP>/
```

Re-running it is the normal way to apply a change from `deploy/deploy.env`.
Every step detects existing state and skips.

---

## Useful checks

```bash
# Is the app exposed to the internet, or only reachable through nginx?
sudo ss -tlnp | grep -E ':80|:8080'
# Expect nginx on 0.0.0.0:80 and docker-proxy on 127.0.0.1:8080 ONLY.

# What the tooling believes the topology is
cat /etc/dashboard-deploy/proxy.env

# nginx alone, without involving your app
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1/_deploy/health

# What the watchdog is reacting to
docker inspect -f '{{.State.Health.Status}}' dashboard-app

# Where the running dashboard was published from
docker inspect -f '{{json .Config.Labels}}' dashboard-app
```

That last one is how the application restores tabs 1–3 when you reopen it: the
running container records its own origin, so there's no state file to go stale.
(A publish that is running, or that failed while the application was closed, is
the exception. The live container can't describe it, so the application keeps a
record of its own in `~/.local/state/dashboard-deploy/current.json`.)

---

More commands by task — logs, disk, nginx, host health:
**[Command cheat sheet](command-cheatsheet.md)**.

Everything here in far more detail:
**[Full deployment reference](deployment.md#command-reference)**.
