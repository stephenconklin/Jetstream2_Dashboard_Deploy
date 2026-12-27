# Publish your dashboard on Jetstream2

You built a dashboard — in **R Shiny**, **Plotly Dash**, **Python Shiny**, or
**Streamlit** — and it works on your laptop. Now you want a web address you can
put in a paper, send to a collaborator, or hand to a funder, and have it still
work six months from now.

This guide takes you there. It assumes you have never used Docker, never
configured a web server, and would rather not open a terminal. Where a terminal
is genuinely the easiest tool for a job, the exact command is given and you can
copy it.

!!! tip "The short version"

    Rent a server from Jetstream2 built from a prepared image, put your code and
    data on it, then click **Publish my dashboard**. Your dashboard gets a
    permanent web address and stays up.

## Watch it done

The whole process in six minutes, from creating the server to sharing the link.
The pages that follow cover the same steps in more detail.

<div class="video">
  <iframe src="https://www.youtube-nocookie.com/embed/TPknG3Bp8kc"
          title="Video tutorial: put your dashboard on the web with Jetstream2"
          loading="lazy" referrerpolicy="strict-origin-when-cross-origin"
          allow="encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe>
</div>

[Watch on YouTube](https://youtu.be/TPknG3Bp8kc) if the player doesn't appear.
It has captions and chapters.

---

## What you'll do

<ul class="steps">
  <li><span class="steps__n">Part 1</span> Create a server and a place to keep your data</li>
  <li><span class="steps__n">Part 2</span> Get your dashboard ready to travel</li>
  <li><span class="steps__n">Part 3</span> Publish it and keep it running</li>
</ul>

<div class="grid cards" markdown>

-   :material-server: **[Part 1 · Set up your server](part1-instance/index.md)**

    Launch a Jetstream2 instance from the **Dashboard Deploy** image, create a
    storage volume for your data, and attach it.

    *About 20 minutes, most of it waiting.*

-   :material-folder-check: **[Part 2 · Prepare your dashboard](part2-prepare/index.md)**

    Three things have to be true before a dashboard can be published: the right
    file layout, a list of the packages it needs, and data paths that survive
    the move. Do this on your own computer.

    *30 minutes to an afternoon, depending on the project.*

-   :material-rocket-launch: **[Part 3 · Publish it](part3-deploy/index.md)**

    Open the web desktop, click the **Deploy My Dashboard** icon, and work
    through its four tabs. Then check on it, read its logs, and update it.

    *15 minutes of clicking; the build itself takes a few minutes.*

-   :material-robot-outline: **[Shortcut: publish with an AI assistant](part3-deploy/with-an-ai-assistant.md)**

    If you use an assistant that can run commands on your computer, such as
    Claude Code, it can do Parts 2 and 3 for you once you've done Part 1.

-   :material-lifebuoy: **[Help](help/troubleshooting.md)**

    Symptom-by-symptom fixes for the things that actually go wrong, plus the
    questions people ask most.

</div>

---

## Is this guide for you?

**Yes, if** you have a working dashboard in one of the four supported
frameworks and access to a Jetstream2 allocation.

**Not quite yet, if** you don't have a Jetstream2 allocation. See
[Before you start](before-you-start.md) — it takes a few days to get one, so
begin there.

**You may want something else, if** you need several dashboards reachable at
once, or a separate login for each person. This tooling runs **one dashboard
per server**, open to anyone with the link or to anyone with one shared password. See
[Questions people ask](help/faq.md).

---

## What "published" actually means here

Your dashboard runs inside a **container** on a Linux server that Jetstream2
rents you. A container is a sealed box holding your code plus every package it
needs, so what runs on the server is not affected by anything else installed
there. You never have to build or think about that box — the **Deploy My
Dashboard** application does it.

The result:

| | |
|---|---|
| **Address** | `http://<your-instance-ip>/`, or `https://` with a free name after one more click. Yours as long as the instance exists |
| **Uptime** | Restarts by itself if it crashes, and comes back after the server reboots |
| **Your data** | Small files are published with your code. Large data lives on a separate storage volume, so you can update it without rebuilding anything |
| **Cost** | Charged against your Jetstream2 allocation while the instance is on |

!!! warning "It is public by default"

    Anyone with the address can open your dashboard, unless you
    [set a password](part3-deploy/step4-manage.md#password).
    Don't publish anything you wouldn't put on a public web page — see
    [Questions people ask](help/faq.md#is-my-dashboard-private).

---

## Getting help

If something breaks, start with
[When something goes wrong](help/troubleshooting.md). If that doesn't settle it,
[Asking for help](help/troubleshooting.md#asking-for-help) says who to ask and what
to send. The application's **Save a report** button, on its
**Manage** tab, collects most of it for you.

For questions about Jetstream2 itself — allocations, quotas, instances that
won't start — the Jetstream2 team is at
[help@jetstream-cloud.org](mailto:help@jetstream-cloud.org) and their
documentation is at [docs.jetstream-cloud.org](https://docs.jetstream-cloud.org/).
