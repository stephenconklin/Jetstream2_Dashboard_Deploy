# Step 3 · Publish

<p class="meta-line">One click, then a few minutes of waiting you don't have to watch. Tab 3 of the application.</p>

This tab shows you what's about to happen, then does it.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-ready.png"
       alt="Tab 3 before publishing: the readiness summary, the Advanced panel collapsed, and the Publish my dashboard button enabled.">
  <figcaption>Tab 3 before publishing: the readiness summary, the Advanced
  panel collapsed, and the Publish my dashboard button enabled.</figcaption>
</figure>

---

## 1. Read the summary

At the top is a plain-English account of what will be built:

```
Ready to publish the r-shiny dashboard in /home/exouser/salmon-dashboard.
Main file: salmon_app.R

Data: /media/volume/salmon-data
      appears inside the app at /srv/shiny-server/data
```

or, for data kept in the app folder:

```
Data: published with the app (3.5 MB in all).
```

Check the project folder, the main file, and the data line. This is your last
chance to catch a wrong choice before spending build time on it.

The summary may also warn you about one of these:

??? warning "“This project has no renv.lock, so its R packages will be worked out and recorded first”"

    Not an error. The tooling will scan your code, work out which R packages
    you use, install them once to record the exact versions, then install them
    again from that record.

    **It roughly doubles the first build time**, usually a few minutes
    extra. It only happens once; after this your project has a `renv.lock` and
    subsequent builds are normal speed.

    You can avoid it by
    [creating the lockfile yourself](../part2-prepare/r-packages.md), which is
    worth doing for anything you'll rebuild.

??? danger "“WARNING: that folder is empty”"

    The data folder you chose in step 2 has nothing in it. It will be attached
    over your app's own data folder, hiding anything your project shipped, and
    **your app will probably fail to start**.

    Go back to [step 2](step2-your-data.md#check-what-s-arrived), upload your
    data, and press **Look in that folder now** until it lists files.

??? failure "“Before this can be published it needs a requirements.txt”"

    A hard stop for Python projects — the Publish button stays disabled.

    Create the file in the environment where your app works:

    ```bash
    pip freeze > requirements.txt
    ```

    See [creating a requirements.txt](../part2-prepare/python-packages.md),
    then re-select the folder on tab 1.

??? note "“You chose to keep your data in a separate folder — pick that folder in step 2”"

    You chose Option 2 on tab 2 but haven't picked the folder yet. The
    Publish button stays disabled until you do, or until you switch back to
    publishing the data with the app.

??? warning "“WARNING: that's a lot to publish with the app”"

    Your app folder is over about a gigabyte, and everything in it would be
    copied into the published dashboard on every publish. Move the data into
    one folder on a storage volume and choose
    [Option 2 on step 2](step2-your-data.md#option-2-in-a-separate-folder-on-this-server).

??? failure "“Several files in your folder could be the dashboard”"

    Go back to [step 1](step1-your-app.md#your-dashboards-main-file) and pick
    the main file from the dropdown.

### If a different dashboard is live

If the live bar says a **different** project is live, the button reads
**Replace the live dashboard…**, and pressing it asks you to confirm, naming
both folders:

<figure class="shot shot--todo">
  <div class="shot__box">
    <span class="shot__label">Screenshot needed</span>
    <span class="shot__file">assets/screenshots/p3-replace-confirm.png</span>
  </div>
  <figcaption>The confirmation shown before one dashboard replaces another,
  naming the folder that's live now and the one that will replace it.</figcaption>
</figure>

Your current dashboard keeps running while the new one is built, and is offline
only while the new one starts. **If the new one doesn't start, the current one
is put back.** Once the new one does start, the old one is gone; to bring it
back, select its folder on tab 1 and publish it again.

"Starts" means it answers. A dashboard that opens but shows an error, or the
wrong thing, counts as started, so always look at it after publishing.

---

## 2. Advanced options { #advanced-options }

Skip this section entirely on your first attempt. Come back if the build fails.

The panel starts closed; click **▸ Advanced (rarely needed)** to open it. While
it's closed, the heading adds **— settings in use** if any of these is filled
in. All three are cleared when you choose a different folder on tab 1, so a
setting made for one dashboard never carries over to the next.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-advanced.png"
       alt="The Advanced panel expanded, showing Force framework, App's internal port, and Base image.">
  <figcaption>The Advanced panel expanded, showing Force framework, App's
  internal port, and Base image.</figcaption>
</figure>

**Force framework**
:   Overrides the automatic detection. Use it if tab 1 detected the wrong
    framework; your project is checked again with the one you choose. (If tab 1
    didn't recognise your project at all, there's a box there for the same
    thing.) To pick which *file* is your app, use the main-file dropdown on
    tab 1 instead.

**App's internal port**
:   The port your app's server listens on inside its container. Leave blank —
    the defaults are correct (3838 R Shiny, 8050 Dash, 8000 Python Shiny, 8501
    Streamlit) unless your code hardcodes something different, which
    [it shouldn't](../part2-prepare/entry-point.md#your-app-must-listen-on-all-interfaces-not-just-localhost).
    R Shiny always uses 3838, so for an R dashboard leave this empty.

**Base image**
:   The starting environment your dashboard is built on top of. Usually
    leave it blank: the R or Python version is taken from your project when
    it records one. For R that's your `renv.lock`; for Python, a
    `.python-version`, `runtime.txt`, `pyproject.toml`, `Pipfile` or
    `environment.yml`. Otherwise it's
    R 4.4.1 or Python 3.11. The summary above the button says which was chosen
    and why. Set it only when that choice doesn't build:

    | Situation | Try |
    |---|---|
    | Old Python project, a package won't compile | `python:3.9-slim`, then `3.8`, then `3.7` (or add a `.python-version` to the project) |
    | Modern Python project | leave blank |
    | R project needing more geospatial libraries | leave blank: geospatial projects are detected; or `rocker/geospatial:<your R version>` |
    | R project, heavy tidyverse use | `rocker/shiny-verse:<your R version>` |

    The reasoning, and the specific error messages that point to it, are in
    [When an old project's pins no longer build](../part2-prepare/python-packages.md#when-an-old-project-wont-build).

---

## 3. Press Publish

Click **Publish my dashboard**.

<figure class="shot shot--todo">
  <div class="shot__box">
    <span class="shot__label">Screenshot needed</span>
    <span class="shot__file">assets/screenshots/p3-tab3-building.png</span>
  </div>
  <figcaption>A build in progress: the Progress log scrolling, the elapsed
  timer, and the Stop button enabled.</figcaption>
</figure>

The **Progress** pane fills with output, and a timer counts up beside the
buttons.

### How long to expect

| Framework | First build | Publishing again after a code change |
|---|---|---|
| Streamlit, Dash, Python Shiny | 2–10 min | under a minute |
| R Shiny (with `renv.lock`) | 2–10 min | under a minute |
| R Shiny (no `renv.lock`) | about twice that | under a minute |
| R Shiny, geospatial | 3–15 min | under a minute |

Publishing again is fast because the slow parts — the base image, the system
libraries, the packages — are cached and reused. Only what changed is redone:
editing your code takes seconds, while changing `renv.lock` or
`requirements.txt` reinstalls your packages, a few minutes. For scale: a
geospatial R dashboard with about 130 packages took 3 minutes the first time
on a fresh instance, and 15 seconds to publish again after a code change.

Two things make a first build slower. If your project uses a different R
version from the one already on the instance (see
[Base image](#advanced-options)), its base image is downloaded first: several
GB, a few minutes. And R packages normally arrive ready-built, but one that
isn't available that way — from GitHub or Bioconductor, say — is compiled,
which can take a while for a big one.

### You don't have to watch

**The build is not part of the application.** It runs independently, writing to
a log file the window merely displays. So you can:

- Close the application window
- Close the browser tab
- Lose your internet connection entirely
- Shut your laptop

…and the build carries on. Reopen the application later and it reattaches to
the running build and resumes showing you the log. If it finished badly in the
meantime, it opens on the reason.

This is deliberate: a long build that died because a laptop lid closed would
be unacceptable.

??? tip "What the log is telling you"

    You don't have to read it, but if you're curious, a build moves through
    roughly these phases:

    1. **Preparing the build context** — copying your code (skipping `.git`,
       `data/`, virtual environments)
    2. **Pulling the base image** — instant when it's already on the
       instance (the prepared image pre-downloads R 4.4.1, R 4.5.1 and Python
       3.11); a few minutes for a project on a different R or Python version
    3. **Installing system libraries** — apt output; anything from your
       `apt.txt` happens here
    4. **Installing your packages** — the long part. R packages arrive
       ready-built from Posit Package Manager, and Python's as prebuilt
       wheels; only a package without one is compiled
    5. **Starting the container**
    6. **Checking it answers** — polling your app until it responds

    Phase 4 is where nearly all failures happen, and where nearly all the time
    goes.

### Stopping a build

**Stop** cancels it. Nothing is left half-published — if a dashboard was
already running, it keeps running untouched.

---

## 4. When it finishes

<figure class="shot shot--todo">
  <div class="shot__box">
    <span class="shot__label">Screenshot needed</span>
    <span class="shot__file">assets/screenshots/p3-published-dialog.png</span>
  </div>
  <figcaption>The "Published" dialog showing the dashboard's URL and offering
  to open it.</figcaption>
</figure>

```
Your dashboard is published at:
http://149.165.170.42/

Open it and check it looks the way you expect.

                                    [ Open it now ]  [ Later ]
```

**Click "Open it now" and actually look at your dashboard.**

!!! danger "“Published” does not mean “working”"

    This is the most important sentence in the guide.

    The check behind that message proves your dashboard **answered a web
    request**. It does not prove it works. Shiny and Streamlit both catch
    errors in your code and display them *as a page* — returning a perfectly
    healthy HTTP 200 while showing a traceback to whoever opens it.

    So a dashboard that can't find its data file, or has a typo in a plotting
    call, is reported as published — accurately, because it *is* reachable. It
    just shows an error to your visitors.

    The application is deliberately worded to say *live*, never *success*.
    **The only real test is loading the page and using it.**

Click through your dashboard the way a visitor would: change the inputs, load
each tab, draw each plot. Everything that reads a data file is worth exercising
at least once, because data paths are the most common thing to be broken here.

---

## If it fails

An error dialog appears pointing you at the end of the progress log.

<figure class="shot shot--todo">
  <div class="shot__box">
    <span class="shot__label">Screenshot needed</span>
    <span class="shot__file">assets/screenshots/p3-failed-dialog.png</span>
  </div>
  <figcaption>The failure dialog, naming the log directory.</figcaption>
</figure>

**Scroll to the bottom of the Progress pane.** The actual reason is in the last
20 lines or so — everything above it is normal build output. The message is the
underlying tool's own words, so it's precise.

Every attempt also leaves a timestamped log in `~/dashboard-deploy-logs/`,
which is the most useful thing to send when asking for help.

The common failures, by what you see:

| In the log | Cause | Fix |
|---|---|---|
| `no space left on device` | Disk full | [Free up space](step4-manage.md#storage) |
| `there is no package called 'X'` | Missing R package, or an uploaded `renv/` folder | [renv](../part2-prepare/r-packages.md#what-renv-leaves-behind) |
| `fatal error: ...h: No such file or directory` | Package needs an older Python, or a system library | [Base image](#advanced-options) or `apt.txt` |
| `ERROR: Could not find a version that satisfies` | A pinned package doesn't exist for this Python | [Base image](#advanced-options) |
| `configure: error: ... GDAL ... PROJ ...` | Geospatial version drift | [Pinning R versions](../reference/deployment.md#pinning-r-package-versions-to-avoid-cran-version-drift) |
| `ImportError: cannot import name ...` | Unpinned transitive dependency moved on | [Pin it](../part2-prepare/python-packages.md#when-an-old-project-wont-build) |
| `R stopped with an error while loading it` | An R Shiny app errors at startup. R's own error is printed right below — most often a data file it can't find | [Data paths](../part2-prepare/data-paths.md) |
| `your previous dashboard is back` | The new version crashed at startup or never answered, so the one before it was put back. The reason is just above, in the log | [Troubleshooting](../help/troubleshooting.md) |
| The app never answered | App crashed at startup — the log's last 50 lines show why | [Troubleshooting](../help/troubleshooting.md) |

More detail on each: **[When something goes wrong](../help/troubleshooting.md)**.

---

Next → **[Step 4 · Manage](step4-manage.md)**
