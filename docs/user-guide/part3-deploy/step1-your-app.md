# Step 1 · Your app

<p class="meta-line">5 minutes. Tab 1 of the application.</p>

This tab asks one question: **where is your dashboard now?** It offers three
places, and once you've answered it immediately tells you what it found.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab1-empty.png"
       alt="Tab 1 before anything is chosen: On my own computer, On GitHub, and Already on this server, each with its own button.">
  <figcaption>Tab 1 before anything is chosen: "On my own computer", "On
  GitHub", and "Already on this server", each with its own button.</figcaption>
</figure>

---

## Choose where it is

=== "On my own computer"

    **The simplest option, and needs nothing set up.**

    1. On your own computer, make a `.zip` of your dashboard's folder
    2. **Drag the `.zip` onto the web desktop** and wait for it to arrive. It
       lands in your home folder (`/home/exouser`)
    3. Click **Choose the .zip…** and pick it

    It's unpacked and selected for you.

    !!! warning "Zips are for code, not large data"

        Drag-and-drop is slow and unreliable above about a gigabyte. Keep the
        zip to your code and any small data files, and move large data across
        separately in [step 2](step2-your-data.md).

=== "On GitHub"

    **The smoothest option if you'll be changing your dashboard**, and worth
    setting up for if you haven't.

    1. Paste the repository's address:
       `https://github.com/your-lab/your-dashboard`
    2. Click **Download**

    It's downloaded into your home folder on the instance and selected for
    you. Any other Git address works too.

    **Private repository?** You'll be prompted for a username and password.
    GitHub no longer accepts account passwords here — create a
    [personal access token](https://github.com/settings/tokens) with `repo`
    scope and paste that as the password.

    If that's a nuisance, download a `.zip` from GitHub's web interface
    instead and use that.

=== "Already on this server"

    Use this if you copied your project across some other way — `rsync`,
    a `git clone` from a terminal, or a previous session.

    Click **Choose its folder…** and find it. Pick the folder that
    **contains** your dashboard's code, not the folder above it and not the
    file itself.

Once a dashboard is chosen, these three make way for its folder. **Use a
different dashboard…** brings them back, and **Keep this one** puts them away
again.

---

## Read what it found

However you got here, the application immediately inspects the project and
reports back:

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab1-detected.png"
       alt="Tab 1 with a dashboard chosen: what was found, its folder, and the 'Your dashboard's main file' box with its dropdown.">
  <figcaption>Tab 1 with a dashboard chosen: what was found, its folder, and
  the "Your dashboard's main file" box with its dropdown.</figcaption>
</figure>

The line at the top gives the kind of dashboard and its main file, and the
folder is shown beneath it.

**Check two things.** It takes five seconds and catches most of the problems
that would otherwise show up 20 minutes into a build.

| What | What you're checking |
|---|---|
| **The framework** | Is it the one you expect? |
| **The main file** | Is that the file you run to start your dashboard? |

### Your dashboard's main file

This is the file you'd open and run to start your dashboard — in RStudio,
the one you press **Run App** on. It **doesn't need any particular name**:
`cc_water_quality.R` works just as well as `app.R`.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab1-main-file.png"
       alt="The 'Your dashboard's main file' box with the dropdown open, listing two candidate files.">
  <figcaption>The "Your dashboard's main file" box with the dropdown open,
  listing two candidate files.</figcaption>
</figure>

- **One likely file:** it's picked for you. If it isn't called `app.R`, a note
  says so. That's fine: when you publish, a one-line `app.R` that runs your
  file is added to the published copy. Nothing in your folder changes.
- **Several likely files:** nothing is picked, and **Publish** stays disabled
  until you choose one from the dropdown. Old versions are the usual cause
  (`app_v2.R`, `app_old.R`), or a folder with both an R and a Python app.
- **The wrong file was picked:** choose a different one from the dropdown, or
  use **Choose another file…** to pick any `.R`, `.Rmd` or `.py` file in the
  folder.

R Shiny files that *build* `ui` and `server` but never call `shinyApp()` can
be chosen too. The published copy finishes the job for you.

A `ui.R` and `server.R` pair is listed as `server.R`. Both are published.

### If it isn't recognised

When a folder holds code but nothing in it looks like a dashboard, you're asked
whether you want to choose the main file yourself. A box called **Not
recognised?** also appears: choose the kind of dashboard it is and click **Try
again**.

### If you change your files

Edit your project whenever you like. The application looks at the folder again
when you come back to its window or move between tabs, and once more when you
press Publish, so a `requirements.txt` you've just added is noticed.

### Worth checking in your code

If your code does something that works on your own computer but usually not
on a server, a box appears listing each case with its file and line number:

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab1-code-notes.png"
       alt="The 'Worth checking in your code' box listing three notes: a location on someone's own computer, a setwd() call, and a file name whose capitals don't match.">
  <figcaption>The "Worth checking in your code" box listing three notes: a
  location on your own computer, a setwd() call, and a file name whose capitals
  don't match.</figcaption>
</figure>

| It says | Why it matters on the server |
|---|---|
| uses `"C:/…"`, `"/Users/…"`, `"~/…"` | That's a location on your own computer. Put the file in your app folder and use just its name |
| calls `setwd()` | That folder doesn't exist on the server, and the app already runs from its own folder |
| calls `install.packages()` | Publishing installs your packages. Doing it again on every start is slow and can fail |
| calls `runApp()` | The server starts your app itself. A second `runApp()` stops it from ever finishing starting up |
| reads `"stations.csv"`, but the file is called `"Stations.csv"` | Mac and Windows ignore capital letters in file names. The server doesn't |
| reads a file that isn't in your app folder | It won't be on the server either, unless it's in your data folder (step 2). If the note says there's one elsewhere in your project, write the path it suggests |
| only calls `shinyApp()` inside `if (interactive())` | That's never true on the server, so the dashboard wouldn't appear |
| `requirements.txt` doesn't list `streamlit` (or `dash`, or `shiny`) | The dashboard is built with it, so it can't start |
| packages "point at a file on the computer the list was made on" | Common in lists made with conda. The note gives the command that makes a list without them |
| `requirements.txt` lists `pywin32` | It only exists for Windows, so installing the packages would fail |

These are **advice, not errors**. The tab's symbol turns to ⚠ so you don't miss
them, but they never stop you publishing, and an
occasional one may not apply (a line in a data-preparation script the
dashboard never runs, say). But if your dashboard shows an error after
publishing, start with this list.

A few things are fixed automatically and don't need you at all. They're
fixed in the published copy only, never in your folder:

- an `.Rprofile` that activates `renv` (the package library it points to
  isn't on the server — packages are installed for you instead)
- RStudio's leftovers (`.RData`, `.Rhistory`, `.Rproj.user/`, `rsconnect/`)
  are left out

---

## If it can't recognise your project

An error dialog appears with the script's own explanation. The ones you're
likely to see:

??? failure "“Couldn't find a dashboard's main file”"

    Nothing in the folder looks like a dashboard to the automatic check.
    When the reason shows, the message gives it: a Python app in a subfolder,
    a Quarto document, or an app made with something this tool can't publish,
    such as Flask or Gradio.

    If the folder does contain `.R` or `.py` files, the application offers to
    let you **choose the main file yourself** — say yes and pick the file you
    run to start your dashboard.

    Otherwise:

    - Check you selected the folder **containing** the app file, not its parent
    - Check the file is where it can be found: for R, at the top or one
      folder down (`app/app.R`); for Python, at the top
    - Check the signals in
      [Check your file layout](../part2-prepare/entry-point.md)

    See [where the starting file can be](../part2-prepare/entry-point.md#the-starting-file-must-be-at-the-top-level)
    for apps deeper in a subfolder, and for Python apps in one.

??? failure "“That file can't be used”"

    The file you chose as the main file was turned down, with the reason.
    The most common one: the folder also has an `app.R`, which the server
    always runs first. Choose `app.R`, or rename it (to `old_app.R`, say) so
    the file you chose is the one that runs.

??? failure "“…looks like more than one kind of dashboard”"

    One Python file both creates a Dash app and imports Streamlit, say. In the
    **Not recognised?** box, choose the kind it is and click **Try again**.

??? failure "“no requirements.txt was found”"

    A Python project without its package list. This is a hard stop — the
    application will let you select the project, but the Publish button on
    tab 3 stays disabled and tells you what to do.

    Go back to
    [creating a requirements.txt](../part2-prepare/python-packages.md). If your
    app already works somewhere on this instance, you can generate one here:

    ```bash
    cd ~/my-dashboard
    pip freeze > requirements.txt
    ```

    The application notices the new file when you come back to its window.

??? failure "“Could not download” from a Git address"

    Check the URL is right and reachable — paste it into the desktop's browser
    to confirm. For a private repository, use a personal access token as the
    password, not your account password.

---

Next → **[Step 2 · Your data](step2-your-data.md)**
