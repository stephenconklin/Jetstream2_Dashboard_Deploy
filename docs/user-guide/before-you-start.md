# Before you start

Two things have to be in place before Part 1, and one of them can take several
days. Read this page first even if you plan to skip ahead.

---

## 1. A Jetstream2 allocation

Jetstream2 is a national cloud resource funded by the U.S. National Science
Foundation and operated by Indiana University. Access is free to U.S.-based
researchers and educators, but it is *allocated* rather than open — you request
a share of it through **ACCESS**, the NSF's allocation system.

If you don't have one yet:

1. **Register for an ACCESS ID** at
   [access-ci.org](https://access-ci.org/) if you don't already have one.
2. **Request an allocation.** For a dashboard, an *Explore* allocation
   (the smallest tier) is normally plenty and is the quickest to be granted.
3. **Wait.** Explore requests are typically reviewed within a week.

The Jetstream2 documentation walks through this in detail:
[Getting started → Allocations](https://docs.jetstream-cloud.org/alloc/overview/).

!!! question "Already in a lab that uses Jetstream2?"

    Ask your PI to add you to their existing allocation instead — that takes
    minutes rather than days. You'll need to give them your ACCESS ID.

### What an allocation actually buys you

Allocations are measured in **service units (SUs)**, which are roughly
*CPU-cores × hours*. A dashboard server is small and cheap to run:

| Instance size | vCPUs | RAM | Disk included | SUs per hour | Roughly |
|---|---|---|---|---|---|
| `m3.small` | 2 | 6 GB | 20 GB | 2 | 1,500 SU/month |
| `m3.medium` | 8 | 30 GB | 60 GB | 8 | 5,800 SU/month |

This guide needs a **60 GB** disk. An `m3.medium` has one; for an `m3.small` you
ask for a larger one when you create it, which uses 60 GB of your allocation's
*storage* quota.

100,000 SUs would run an `m3.small` continuously for over five years, or an
`m3.medium` for about 17 months. Storage volumes are charged separately, to a
storage allocation, so ask for some storage too when you request yours.

An instance is charged whenever it's on, whether or not anyone is using it.
That's what the allocation is for, so don't agonise about leaving a dashboard
running. When you don't need one for a while, **shelve** it, which costs
nothing. Merely shutting it down still costs half. See
[Pausing it to save your allocation](part3-deploy/share-your-dashboard.md#pausing-it-to-save-your-allocation).

---

## 2. A working dashboard

The tooling supports four frameworks. It works out which one you're using by
reading your code, so you don't have to tell it.

<div class="grid cards" markdown>

-   **R Shiny**

    An `.R` file that calls `shinyApp()` — `app.R` or any other name — or a
    `ui.R` + `server.R` pair, or an R Markdown document with `runtime: shiny`
    in its front matter.

-   **Plotly Dash**

    A `.py` file that does `import dash` and creates the app, `Dash(...)`.

-   **Python Shiny**

    A `.py` file with a top-level `app = App(...)`, or a Shiny Express app
    (`from shiny.express import ...`).

-   **Streamlit**

    A `.py` file that does `import streamlit`.

</div>

"Working" means: you can start it on your own computer and use it in a browser
without errors. If it doesn't work on your laptop, publishing it will not fix
it — and debugging is far harder once it's inside a container on a remote
server. Get it working locally first.

!!! info "Using something else?"

    Flask, FastAPI, Panel, Voilà, Quarto dashboards and Observable are **not**
    supported by this tooling. You can still run them on a Jetstream2 instance,
    but you'd be doing the Docker and web-server work yourself — start from the
    [Jetstream2 documentation](https://docs.jetstream-cloud.org/) instead of
    this guide.

---

## What you do *not* need

You do not need any of the following, and this guide will not ask you to learn
them:

- **Docker.** The application builds and runs the container for you.
- **A web server.** nginx is already installed and configured on the prepared
  image.
- **A domain name.** Your dashboard gets a numeric IP address, which works
  fine. A domain name is optional and only needed for `https://` — see
  [Share and update your dashboard](part3-deploy/share-your-dashboard.md#can-i-get-https).
- **SSH keys**, unless you specifically want to copy files with `rsync`. The
  web desktop needs only a browser.
- **A terminal.** Everything in Part 3 is done by clicking.

---

## A note on how long this takes

Be realistic about the first time through:

| | |
|---|---|
| Getting an allocation | Hours to a week (do this first) |
| Part 1 — server and volume | 20 minutes |
| Part 2 — preparing your project | 30 minutes for a simple app; an afternoon for an old or complicated one |
| Part 3 — publishing | 15 minutes of clicking, plus the build |
| **The build itself** | Usually **2–15 minutes** the first time, for any framework; geospatial R projects are at the top of that range |

Publishing the same project again after a code change takes under a minute,
because the slow parts are cached.

---

Ready? → **[Part 1 · Set up your server](part1-instance/index.md)**
