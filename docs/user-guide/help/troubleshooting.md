# When something goes wrong

Organised by **what you're seeing**, not by what's technically at fault — since
if you knew that, you wouldn't need this page.

!!! tip "Start here, whatever the problem"

    Open the application → **Manage** tab → read the **headline** and the line
    under it, then open **What your app printed**.

    Between them, those two things identify most problems in under a minute.
    And **Save a report** captures all of it in one file if you need to ask
    someone.

    If it was *publishing* that failed, look at tab 3 instead: the reason is
    shown there.

---

## My dashboard page won't load

The browser shows nothing, an error, or spins forever.

**If Chrome says the site isn't secure or doesn't support a secure connection,**
your dashboard is fine: choose to continue, then
[turn on HTTPS](../part3-deploy/share-your-dashboard.md#can-i-get-https) so other
people don't see that.

**Otherwise, first check the address.** `http://` and not `https://` (unless you
turned on HTTPS), the right IP, no port number, no trailing path. `http://149.165.170.42/`.

Then open the Manage tab and match the headline:

??? failure "“Nothing is published yet”"

    No dashboard exists on this instance. Either you haven't published, or you
    published on a *different* instance.

    Check the IP in Exosphere matches the one you're visiting.

??? failure "“Your dashboard is stopped”"

    Somebody pressed **Stop**, or it was stopped from a terminal. It stays
    stopped until started, including through reboots.

    Press **Start**.

??? failure "“The folder with your dashboard's data isn't there.”"

    The volume your data is on was probably detached. The dashboard can't
    start without it, though the instance itself starts normally.

    1. In Exosphere, check the volume says **In use**. If it says
       **Available**, press **Attach** and choose this instance.
    2. Wait a minute, then Manage tab → **Start** (or **Restart**)
    3. If the volume is attached and the message stays, reboot the instance

    If you deleted or renamed the folder yourself, put it back, or choose the
    new one on tab 2 and publish again.

??? failure "“The new version didn't start”"

    It was built, but then it crashed, or didn't answer within 5 minutes. Your
    previous dashboard was put back, so visitors still have that one.

    The new version's own error is shown in the box on tab 3. Fix that, then publish again. The usual causes are the same as for a
    dashboard that isn't answering, below.

??? failure "“Your dashboard isn't answering.”"

    The container is running but your app inside it is silent. Nearly always
    your app crashed at startup.

    1. Open **What your app printed** and read the bottom. If you've just
       published an R Shiny app, tab 3 is often more useful: when R errors
       while loading the app, publishing stops within seconds and shows R's
       own error
    2. Check **Restarts** under **Technical details**: climbing means a crash
       loop
    3. The usual causes, in order of frequency:
       - **A data file it can't find** →
         [data paths](../part2-prepare/data-paths.md)
       - **A missing package** → your package list is incomplete
       - **An error in the startup code** → the traceback names the line

??? failure "“The web server in front of your dashboard is down” / “can't reach your dashboard”"

    The problem is in nginx, the web server in front of your app, or between the
    two. See
    [nginx problems](#nginx-problems) below.

??? failure "The Manage tab says everything is fine, but I still can't load it"

    The dashboard is reachable *from the instance* but not from where you are.
    That's a network path problem, not a dashboard problem.

    - **Try from a different network** — phone on cellular data is the quickest
      test. Many campus and corporate networks block outbound traffic to
      unusual hosts.
    - **Check the security group** in Exosphere allows inbound `80/tcp`.
    - **Check you're using `http://`** — a browser that silently upgraded you
      to `https://` will fail if you haven't set up a certificate.

---

## My dashboard loads but shows an error

The page opens and shows a traceback, a red error box, or a broken plot.

**This is the normal outcome of a data-path problem**, and it's why the
application never claims your dashboard is "working" — only that it's live.
Shiny and Streamlit catch errors in your code and render them as a page.

!!! tip "R Shiny's “An error has occurred. Check your logs…”"

    Shiny hides the real error from visitors and shows that sentence instead.
    To see it: open the page so the error happens, then go to **4. Manage** →
    **What your app printed** → **Show latest** and read the bottom, under *Your app's own output*. The
    line starting `Warning: Error in` is the real message; the numbered lines
    after it say which part of your app it came from (`output$map`, say).

    Errors that appear only on the server, and not on your own computer, are
    usually a package-version difference: your project has no `renv.lock`,
    so the server installed the newest versions. Making a `renv.lock` on the
    computer where it works pins the versions that work.

### `cannot open file 'data/...': No such file or directory`

By far the most common. Your data isn't where your app is looking.

Work through these in order:

1. **Where is that data supposed to come from?** If it's in your project
   folder, check the file is really there with exactly that name — capital
   letters included — and that tab 1 has no note about it under **Worth
   checking in your code**. If it's on a volume, go to tab 2 and check *In a
   separate folder on this server* is chosen and a folder is selected.
   Publishing again without changing anything is not the fix.

2. **Does your code call the folder something other than `data`?** `Data/`,
   `inputs/`? Type that name under **What your code calls that folder** on
   tab 2, then publish again.

3. **Is that folder actually empty?** Tab 2 → **Look in that folder now**. If
   it says empty, that's your answer — and note that an empty folder is
   attached *over* whatever your project shipped, hiding it.

4. **Are the files at the right level?** The **contents** of your chosen folder
   appear at `data/`. So:

    ```
    ✅ /media/volume/salmon-data/counts.csv      → data/counts.csv
    ❌ /media/volume/salmon-data/mydata/counts.csv → data/mydata/counts.csv
    ```

    The second is the classic `rsync` trailing-slash mistake. Either move the
    files up a level, or select the inner folder instead.

5. **Is your code using a relative path?** `read.csv("data/counts.csv")`, not
   an absolute path from your own machine. See
   [checking your paths](../part2-prepare/data-paths.md#checking-your-paths-before-you-upload).

### `there is no package called 'X'` (R), at run time

The build installed it, but the running app can't see it. Two causes:

- **Your `.Rprofile` points R at another library** in a way the publish
  step doesn't recognise. It switches off the standard
  `source("renv/activate.R")` line automatically; a hand-written
  `.libPaths(...)` or a different activation script isn't touched. Remove that
  line and publish again. See
  [what renv leaves behind](../part2-prepare/r-packages.md#what-renv-leaves-behind).
- **The package is loaded dynamically** and the static scan missed it. Add it
  explicitly to your `renv.lock`.

### `ModuleNotFoundError` (Python), at run time

The package isn't in your `requirements.txt`. Add it and publish again.

Check you generated the file in the environment where the app actually works —
a `pip freeze` in the wrong environment produces a plausible-looking file that's
missing the important entries.

---

### `cannot open file` or `Permission denied`, for a file that's there (R)

An R dashboard runs as its own user, not as you, so it can only read a data
folder that is open to everyone on the server. The publish log says so, with
the command that fixes it, which you can paste into a terminal:

```bash
chmod -R o+rX /media/volume/your-volume/your-data
```

An app that also **saves** files into that folder needs `o+rwX` instead.

## The build fails

**Read the box on tab 3.** It shows the lines that stopped the build, in the
underlying tool's own words. If it says no clear reason was found, open **Show
the full output** and read upwards from the bottom.

Every attempt leaves a full log in `~/dashboard-deploy-logs/`.

??? failure "`no space left on device`"

    The instance's disk filled up mid-build.

    1. Manage tab → **Storage** → **Free up space**
    2. Publish again

    If it happens repeatedly, the instance's root disk is too small for your
    project — R geospatial images are 8 GB or more before the build cache, and
    each R version a project uses brings its own. Create a new instance with a
    bigger custom disk and publish there. Resizing won't help: no `m3` size
    comes with more than 60 GB, and a custom disk keeps its size.

??? failure "`fatal error: <something>.h: No such file or directory`"

    A package is compiling from source and can't find a system library.

    **For Python**, this usually means the package is too old for the base
    image's Python. Set **Base image** to an older Python on tab 3 →
    [Advanced](../part3-deploy/step3-publish.md#advanced-options).

    **For R**, or if the header is clearly a library name (`gdal.h`, `proj.h`,
    `udunits2.h`), add an `apt.txt` to your project naming the Ubuntu package:

    ```
    libgdal-dev
    libudunits2-dev
    ```

??? failure "`configure: error: ... GDAL ... PROJ ... GEOS ...`"

    Geospatial version drift: CRAN shipped a version of `sf`/`terra` needing
    newer system libraries than the image has. Your code didn't change; CRAN
    did.

    - If you have **no `renv.lock`**, create one — see
      [R packages](../part2-prepare/r-packages.md). `terra` specifically is
      pinned automatically for the known case.
    - If you **do** have one that pins a too-new version, pin an older one by
      hand:
      [Pinning R package versions](../reference/deployment.md#pinning-r-package-versions-to-avoid-cran-version-drift).

??? failure "`ERROR: Could not find a version that satisfies the requirement`"

    A pinned Python package has no release for this Python version.

    Set **Base image** to the Python your project was written for — try
    `python:3.9-slim`, then `3.8`, then `3.7`.

??? failure "`ImportError: cannot import name '...' from '...'`"

    The build succeeded and the app died at startup. An unpinned transitive
    dependency has moved on — classically Werkzeug under an old Dash.

    Pin the underlying packages explicitly. See
    [when an old project won't build](../part2-prepare/python-packages.md#when-an-old-project-wont-build).

??? failure "It hangs for a long time with no output"

    Usually normal. Downloading a base image of several GB, or compiling an R
    package that doesn't come ready-built, produces long silences.

    Genuine hangs are rare. Give it 10 minutes past the last output before
    concluding anything, then press **Stop publishing** and open
    **Show the full output**.

??? failure "apt errors, connection timeouts, `Connection failed`"

    A network hiccup. The tooling retries automatically, so if you're seeing
    this as a final failure, retries were exhausted.

    Simply publishing again is usually enough. If it fails every time in the
    same place, the instance may be blocking outbound traffic; report it to
    [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org).

---

## My dashboard was working and now isn't

??? failure "After a reboot"

    **The volume isn't there.** By far the most likely cause: it was detached,
    or it was attached some way other than Exosphere and nothing remounted it.
    Without its data folder your dashboard can't start, and the Manage tab says
    the folder isn't there.

    1. Check the volume in Exosphere is **In use**
    2. Application → tab 2 → is the volume in the list with its free space?
    3. If a **Make this permanent** button is offered, press it — that's the
       fix that stops this recurring. See
       [Make it survive a reboot](../part3-deploy/step2-your-data.md#make-it-survive-a-reboot)
    4. Manage tab → **Restart** (or **Start**)

??? failure "It got slow, or stopped responding"

    1. Manage tab → **Technical details** → **Memory**. If it's near the instance's limit,
       your dashboard is running out of RAM.
    2. **Restart** clears it temporarily.
    3. If it recurs, either resize the instance up in Exosphere, or reduce what
       your dashboard loads into memory at once.

    A container killed for using too much memory shows `Killed` in the log,
    with no traceback.

??? failure "Restarts keeps climbing"

    A crash loop: your app starts, fails, is restarted, repeats.

    Open **What your app printed** — you'll see the same error over and over.
    That error is the whole problem. Fix it and publish again.

    Pressing **Stop** breaks the loop while you investigate.

??? failure "Nothing changed and it broke anyway"

    Something outside your project moved. The usual suspects:

    - The instance rebooted and the volume didn't remount (see above)
    - The disk filled up
    - You republished, and CRAN or PyPI shipped a new version in the meantime —
      which is what lockfiles prevent

---

## nginx problems

nginx is the web server sitting in front of your dashboard, handling port 80.
When the Manage tab distinguishes a *web server* problem from an *app* problem,
this is what it means.

Some of these need a terminal.

??? failure "“The web server in front of your dashboard is down.”"

    Reboot the instance in Exosphere, or in a terminal:

    ```bash
    sudo systemctl status nginx
    sudo nginx -t                  # check the config is valid
    sudo systemctl restart nginx
    ```

    If `nginx -t` reports an error, re-run the provisioning to regenerate the
    configuration from its template:

    ```bash
    cd ~/Jetstream2_Dashboard_Deploy
    sudo ./deploy/bootstrap.sh
    ```

??? failure "“The web server can't reach your dashboard.”"

    Both are running but not talking. Press **Restart** on the Manage tab, wait
    a minute, then press **Check now**.

    If it persists:

    ```bash
    cd ~/Jetstream2_Dashboard_Deploy
    ./deploy/manage.sh health
    sudo tail -50 /var/log/nginx/dashboard.error.log
    ```

??? warning "Never edit the nginx config directly"

    `/etc/nginx/sites-available/dashboard` is regenerated from a template every
    time provisioning runs, so edits there are silently lost.

    Change `deploy/deploy.env` and re-run `sudo ./deploy/bootstrap.sh` instead.

---

## HTTPS and your domain name

??? failure "Check says the name doesn't exist, or points somewhere else"

    The name's DNS record isn't pointing at this server yet. The message shows
    where it points now and this server's address. Ask whoever manages the
    domain to set its **A record** to this server's IP address. A new or
    changed record can take up to an hour to be seen everywhere; press
    **Check** again then. Nothing is set up until Check passes.

    **If it points to addresses like `104.21.x.x` or `172.67.x.x`**, the name
    is on Cloudflare with its proxy turned on (the orange cloud). Turn it off
    for that record (**DNS only**, grey cloud), wait a minute, and Check
    again.

    Keeping Cloudflare's proxy instead is possible, but it's a different
    setup: Cloudflare then provides the HTTPS, so don't press **Use this name
    with HTTPS**. With Cloudflare's SSL mode on *Flexible*, it causes an
    endless redirect loop.

??? failure "“HTTPS wasn't set up”"

    The certificate couldn't be obtained, so nothing was changed and the
    dashboard stays at its old address. The message includes Let's Encrypt's
    own reason. The usual ones:

    - **The DNS record changed in the last hour.** Let's Encrypt may still see
      the old one. Wait, then try again.
    - **Port 80 is blocked** in the instance's security group (in Exosphere or
      Horizon). Let's Encrypt checks the name by connecting to port 80, so it
      has to stay open even though visitors are sent to HTTPS.
    - **Too many attempts.** Let's Encrypt allows only five failed checks an
      hour for a name. Wait an hour.
    - **`too many certificates already issued for "jetstream-cloud.org"`.** Let's
      Encrypt limits new certificates per week for all Jetstream2 names
      together, and others used them up. The message says when to try again. A
      name of your own isn't affected.
    - **Let's Encrypt was busy.** Messages like `Service busy; retry later`
      or `Order's status ("invalid") is not acceptable` come from Let's
      Encrypt's side, not yours. The application already waits and retries
      once; press the button again a few minutes later.

    The message shows the important lines. The full output is saved in
    `~/dashboard-deploy-logs/https-setup-<date-time>.log`, named in the
    message, if you need to send it to someone.

??? failure "`https://` doesn't load, but `http://` did"

    Port **443** is probably blocked in the instance's security group. Allow
    inbound `443/tcp` (Exosphere's default rules usually allow it), or press
    **Stop using this name** to go back to the IP address meanwhile.

??? failure "The browser warns about the certificate"

    Usually it's the address being visited: the certificate is for your
    domain name, so `https://<the IP address>/` will always warn. Use
    `https://your-name/`. Plain `http://` addresses redirect there by
    themselves.

---

## Application problems

??? failure "The window is bigger than my screen, or part of a tab is out of reach"

    Every tab scrolls when its content is taller than the window: use the
    scrollbar on the right, or the mouse wheel. Over a log, the wheel scrolls
    the log; elsewhere it scrolls the tab. The window can also be made as
    small as 720×520. If a tab has no scrollbar and its bottom is cut off,
    the application is older than this: update it with
    `cd ~/Jetstream2_Dashboard_Deploy && git pull`, then close it and open it
    again.

??? failure "The desktop icon does nothing"

    Try the applications menu → **Deploy My Dashboard** instead.

    If that also does nothing, launch it from a terminal so you can see the
    error:

    ```bash
    ~/Jetstream2_Dashboard_Deploy/deploy/gui/launch_gui.sh
    ```

    A `ModuleNotFoundError: No module named 'tkinter'` means the graphical
    toolkit is missing — which shouldn't happen on the prepared image, and
    suggests you're on a plain Ubuntu image instead. Fix:

    ```bash
    sudo apt-get install -y python3-tk
    ```

??? failure "The window opened but tabs 1–3 are blank while a dashboard is running"

    Expected if the dashboard was published before the application learned to
    record where it came from. Publish once more and it will restore correctly
    from then on.

??? failure "“Your dashboard is running, but the folder it was published from is no longer there”"

    You deleted or moved the project folder. **Your dashboard is unaffected** —
    its code was copied into the image when you published.

    To publish again, point tab 1 at the code's new location, or download it
    again.

??? failure "A build seems stuck and Stop doesn't respond"

    Give it 30 seconds — it asks the build to stop cleanly first.

    Builds run independently of the application, so closing the window does not
    stop a build. To be certain nothing is running:

    ```bash
    docker ps
    ```

---

## Instance and volume problems

For anything about the instance itself — it won't start, it has no IP, you're
over quota, a volume won't attach — the Jetstream2 team are the right people:

- [docs.jetstream-cloud.org](https://docs.jetstream-cloud.org/)
- [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org)

Common ones are covered in [Part 1](../part1-instance/create-instance.md#common-problems).

??? failure "The web desktop won't connect, though the instance is running"

    The Web Desktop link opens but never shows the desktop, or connects and
    drops a few seconds later. Your dashboard may be working fine meanwhile.

    The likely cause is internet bots. The desktop's VNC port can be left open
    to the internet, and bots scanning for it fill all of its connection
    slots, so the web desktop can't get one. **Rebooting isn't needed.** Over
    SSH, as `exouser`, from the tooling folder:

    ```bash
    sudo ./deploy/bootstrap.sh          # closes the VNC ports to the internet, for good
    sudo ss -K -tn state established '( sport = :5901 )'   # drops the bots' connections
    ```

    Then reload the web desktop. The first command keeps the ports closed
    across reboots too; `sudo ./deploy/bootstrap.sh --check` confirms it. To
    see whether this was the cause, look for `Limit of 100 connections
    reached` in `~/.vnc/*.log`.

---

## Asking for help

### Who to ask

| About | Ask |
|---|---|
| This guide, the **Deploy My Dashboard** application, or publishing | Open an issue on [GitHub](https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy/issues) (needs a free account) |
| The same, if you're a **UMCES** researcher | A GitHub issue, or contact G. Burch Fisher, Ph.D. (Associate Research Scientist, CGC-SCIPE program, UMCES) or Stephen Conklin directly |
| Jetstream2: allocations, quotas, instances or volumes that won't start | [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org) |

### What to send

Before you write:

1. Press **Save a report**, on the Manage tab or, if publishing failed, on
   tab 3
2. Note the file path it gives you (in `~/dashboard-deploy-logs/`)
3. If **publishing** failed, also grab the newest `deploy-*.log` from that
   folder: the report has only the end of it

Then include:

- **What you expected and what happened instead**
- **What you'd changed** since it last worked, if it ever did
- **The framework** — R Shiny, Dash, Python Shiny, Streamlit
- **The report file**, attached

!!! warning "GitHub issues are public"

    Read the report and any log before attaching them. They include your
    server's address, visitors' IP addresses, and whatever your app printed,
    which could be data, file names or a password. Delete anything you
    wouldn't put on a web page.

The report contains the health verdict, disk figures, what's running, the
nginx configuration and error log, and your app's own output — which is most of
what anyone would ask you for.
