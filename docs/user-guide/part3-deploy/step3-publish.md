# Step 3 · Publish

<p class="meta-line">One click, then a few minutes of waiting you don't have to watch. Tab 3 of the application.</p>

This tab shows you what's about to happen, then does it.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-ready.png"
       alt="Tab 3 before publishing: a summary of what will be published, the Advanced section closed, and the Publish my dashboard button.">
  <figcaption>Tab 3 before publishing: a summary of what will be published, the
  Advanced section closed, and the Publish my dashboard button.</figcaption>
</figure>

---

## 1. Read the summary

At the top is a plain-English account of what will be published:

> R Shiny dashboard “salmon-dashboard”, main file salmon_app.R.
>
> Uses R 4.5.1, the version your project asks for.
>
> Its data files are published with it (3.5 MB in all).

or, for data kept in a separate folder:

> Its data stays in /media/volume/salmon-data, and the dashboard reads it from
> there.

Check the folder's name, the main file, and the data line. This is your last
chance to catch a wrong choice before spending build time on it.

**Publishing makes it public.** Anyone with the link can open your dashboard, so
be sure nothing in it has to stay private. To share it with only some people,
[set a password](step4-manage.md#password) first.

The summary may also tell you one of these:

??? warning "“The first publish takes about twice as long, because its R packages have to be worked out first”"

    Not an error. Your project has no `renv.lock`, so the tooling will scan your code, work out which R packages
    you use, install them once to record the exact versions, then install them
    again from that record.

    **It roughly doubles the first build time**, usually a few minutes
    extra. It only happens once; after this your project has a `renv.lock` and
    subsequent builds are normal speed.

    You can avoid it by
    [creating the lockfile yourself](../part2-prepare/r-packages.md), which is
    worth doing for anything you'll rebuild.

??? danger "“WARNING: the data folder you chose … is empty”"

    The data folder you chose in step 2 has nothing in it. It will be attached
    over your app's own data folder, hiding anything your project shipped, and
    **your app will probably fail to start**.

    Go back to [step 2](step2-your-data.md#check-what-s-arrived), upload your
    data, and press **Look in that folder now** until it lists files.

??? failure "“Before this can be published it needs a requirements.txt…”"

    A hard stop for Python projects — the Publish button stays disabled.

    Create the file in the environment where your app works:

    ```bash
    pip freeze > requirements.txt
    ```

    See [creating a requirements.txt](../part2-prepare/python-packages.md),
    then come back to this window; the new file is noticed by itself.

??? note "“Your data is in a separate folder: choose which in step 2”"

    You chose Option 2 on tab 2 but haven't picked the folder yet. The
    Publish button stays disabled until you do, or until you switch back to
    publishing the data with the app.

??? warning "“WARNING: that's a lot to publish with the app…”"

    Your app folder is over about a gigabyte, and everything in it would be
    copied into the published dashboard on every publish. Move the data into
    one folder on a storage volume and choose
    [Option 2 on step 2](step2-your-data.md#option-2-in-a-separate-folder-on-this-server).

??? failure "“Several files in your folder could be the dashboard…”"

    Go back to [step 1](step1-your-app.md#your-dashboards-main-file) and pick
    the main file from the dropdown.

### If a different dashboard is live

If the live bar says a **different** project is live, the button reads
**Replace the live dashboard…**, and pressing it asks you to confirm, naming
both folders:

<figure class="shot">
  <img src="../../assets/screenshots/p3-replace-confirm.png"
       alt="A question titled 'Replace the live dashboard?' naming the folder that's live and the folder that will replace it, with the buttons 'Keep the current one' and 'Replace it'.">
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
    R 4.4.1 or Python 3.11. The summary at the top of the tab says which version
    you'll get. Set it only when that choice doesn't build:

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

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-building.png"
       alt="Tab 3 while publishing: Step 3 of 5, installing R packages. Two steps are ticked with their times, the third is running, two are to come. A Stop publishing button is below.">
  <figcaption>A publish in progress: the list of steps, with a tick and a time
  beside each finished one, and the time so far.</figcaption>
</figure>

The tab changes to a list of steps. Each gets a ✓ and its time as it finishes,
and the line above says where it's up to:

> Step 3 of 5: installing R packages. 2:10 so far.

| Step | What's happening |
|---|---|
| **Preparing R 4.4.1** (or Python 3.11) | Getting the software your dashboard runs on. Quick when it's already on the instance: the prepared image comes with R 4.4.1, R 4.5.1 and Python 3.11. Anything in your `apt.txt` is installed here too |
| **Working out which R packages it uses** | Only for an R project without a `renv.lock`, the first time |
| **Installing packages** | Usually the longest, and where most failures happen |
| **Adding your code and data** | Copying in your folder, without the parts a server doesn't need, such as `.git` |
| **Starting it and checking it answers** | Your dashboard is started, and asked for its page until it replies |

**Show the full output** opens everything the tools print. You don't need it
unless you're curious, or somebody helping you asks for it.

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

…and the build carries on. Reopen the application later and it picks up
the running build where it is. If it finished badly in the
meantime, it opens on the reason.

This is deliberate: a long build that died because a laptop lid closed would
be unacceptable.

### Stopping a build

**Stop publishing** cancels it. Nothing is left half-published — if a dashboard was
already running, it keeps running untouched.

---

## 4. When it finishes

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-published.png"
       alt="Tab 3 after publishing: 'Published. It took 10 seconds.' with a reminder to look at it, the Open dashboard and Copy link buttons, and the offer to turn on HTTPS.">
  <figcaption>The tab after publishing: "Published", with Open dashboard and
  Copy link. The live bar above shows the link.</figcaption>
</figure>

> **✓ Published. It took 9 minutes.**
>
> Now look at it. This app can tell that your dashboard answers, not that it's
> showing the right thing.

**Click Open dashboard and actually look at it.** **Copy link** copies the
address, ready to paste into a message. If the address starts with `http://`,
press **Turn on HTTPS…** before you share it: Chrome warns people about such
addresses, and [HTTPS is free](share-your-dashboard.md#can-i-get-https).

!!! danger "“Published” does not mean “working”"

    This is the most important sentence in the guide.

    The check behind that message proves your dashboard **answered a web
    request**. It does not prove it works. Shiny and Streamlit both catch
    errors in your code and display them *as a page* — returning a perfectly
    healthy HTTP 200 while showing a traceback to whoever opens it.

    So a dashboard that can't find its data file, or has a typo in a plotting
    call, is reported as published — accurately, because it *is* reachable. It
    just shows an error to your visitors.

    That's why the application never says your dashboard is *working*.
    **The only real test is loading the page and using it.**

Click through your dashboard the way a visitor would: change the inputs, load
each tab, draw each plot. Everything that reads a data file is worth exercising
at least once, because data paths are the most common thing to be broken here.

---

## If it fails

The tab says so, with the reason in the window:

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab3-failed.png"
       alt="Tab 3 after a failed publish: 'The new version didn't start. Visitors still see your previous version.' A box shows R's message that it cannot open the file stations_2026.csv, then advice to check the file's name, and the Publish again and Save a report buttons.">
  <figcaption>A publish that didn't work: what visitors see now, the lines that
  stopped it, and what to do.</figcaption>
</figure>

1. **What visitors see now.** Usually *Visitors still see your previous
   version*: a new version that can't be built never replaces the live one, and
   one that's built but doesn't start is taken away and the previous one put
   back.
2. **What went wrong**, in the underlying tool's own words. If no clear reason
   was found, it says so and shows the last lines of the output instead.
3. **What to do next.** Usually: fix that, then publish again.

If you can't tell what it means, press **Save a report** and send the file it
makes to whoever helps you. **Show the full output** has everything that was
printed, and every attempt also leaves a timestamped log in
`~/dashboard-deploy-logs/`.

The common failures, by what you see:

| It says | Cause | Fix |
|---|---|---|
| `no space left on device` | Disk full | [Free up space](step4-manage.md#storage) |
| `there is no package called 'X'` | Missing R package, or an uploaded `renv/` folder | [renv](../part2-prepare/r-packages.md#what-renv-leaves-behind) |
| `fatal error: ...h: No such file or directory` | Package needs an older Python, or a system library | [Base image](#advanced-options) or `apt.txt` |
| `ERROR: Could not find a version that satisfies` | A pinned package doesn't exist for this Python | [Base image](#advanced-options) |
| `configure: error: ... GDAL ... PROJ ...` | Geospatial version drift | [Pinning R versions](../reference/deployment.md#pinning-r-package-versions-to-avoid-cran-version-drift) |
| `ImportError: cannot import name ...` | Unpinned transitive dependency moved on | [Pin it](../part2-prepare/python-packages.md#when-an-old-project-wont-build) |
| `R stopped while loading your dashboard` | An R Shiny app has an error at startup. R's own error is right below, most often a data file it can't find | [Data paths](../part2-prepare/data-paths.md) |
| `The new version didn't start` | It was built, then stopped with the error shown, so the one before it was put back | [Troubleshooting](../help/troubleshooting.md) |
| `never answered` | It started but didn't reply within 5 minutes: too slow to start, or waiting for something it can't reach | [Troubleshooting](../help/troubleshooting.md) |

More detail on each: **[When something goes wrong](../help/troubleshooting.md)**.

---

Next → **[Step 4 · Manage](step4-manage.md)**
