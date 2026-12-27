# Questions people ask

---

## Access and privacy

### Is my dashboard private?

**No.** Anyone with the address can open it. There is no login screen, no
password, and no access control.

The address is a number nobody would guess, which is *obscurity*, not
*security* — search engines and automated scanners find IP addresses routinely.

If your dashboard shows anything you wouldn't put on a public web page, don't
publish it this way.

### Can I add a password?

Not through this tooling, which deliberately does one job. Your options, in
increasing order of effort:

1. **Put the login in your app.** Every framework can do it —
   [`shinymanager`](https://datastorm-open.github.io/shinymanager/) for R Shiny,
   [`streamlit-authenticator`](https://github.com/mkhorasani/Streamlit-Authenticator)
   for Streamlit, `dash-auth` for Dash. Simplest, and it stays with your app.
2. **Add HTTP basic auth in nginx.** A shared username and password in front of
   everything. Needs editing
   `deploy/nginx/dashboard.conf.template` and re-running provisioning — see
   [the nginx front end](../reference/deployment.md#the-nginx-front-end).
3. **Restrict by network.** Limit the instance's security group to your
   institution's IP range, so it's only reachable from campus.

### Can I restrict it to my institution?

Yes, and it's the most robust option if it fits. Edit the instance's security
group in Exosphere to allow inbound `80/tcp` only from your institution's IP
range, instead of from anywhere. Ask your IT department for the range.

### How do I give my dashboard a secret API key?

Not through a `.env` file — those are deliberately excluded from what gets
uploaded, so a secret can't end up baked into an image that might be shared.

The workable approaches:

- **A file on your data volume.** Read it at startup like any other data file.
  It never enters the image, and it's as protected as the instance is.
- **A file outside your project**, read with an absolute path on the instance.

Either way, remember your dashboard is public — anything it can display, a
visitor can see. Don't build a feature that echoes the key back.

---

## Cost and resources

### How much does this cost?

Your allocation is charged for **instance time**, whether or not anyone is
using your dashboard. An `m3.small` costs 2 service units per hour, roughly
1,500 SU/month, so 100,000 SU covers that for years.

Volumes are charged separately, by reserved size, to your storage allocation.

### Does stopping the dashboard save money?

**No.** The **Stop** button stops your dashboard; the instance keeps running
and keeps being charged. To stop the charge, **shelve** the *instance* in
Exosphere. Shutting it down only halves it. Before you shelve, read
[how to keep your address](../part3-deploy/share-your-dashboard.md#pausing-it-to-save-your-allocation).

### How big an instance do I need?

Start with `m3.small` (2 vCPU, 6 GB) and a custom 60 GB disk. It handles most
dashboards and most audiences.

Go to `m3.medium` (8 vCPU, 30 GB, 60 GB disk included) if:

- Your dashboard loads more than about 2 GB into memory
- It's an R geospatial project (builds are much faster with more cores)
- You expect many simultaneous users

You can resize later — it reboots the instance, and your dashboard comes back
automatically.

### How many people can use it at once?

More than you probably expect for browsing, fewer than you'd like for heavy
computation.

All four frameworks serve from a small pool of workers, so a user running a
long calculation occupies one for its duration. A dashboard that's mostly
displaying precomputed results handles dozens of concurrent users on an
`m3.small`. One that runs a model on every click handles a handful.

If concurrency matters, precompute what you can and resize up.

---

## Multiple dashboards

### Can I run two dashboards on one instance?

**No.** One instance runs one dashboard, by design. Publishing a second
replaces the first.

The reason is that supporting several would mean routing, port management and
per-dashboard package isolation — which is most of what makes deployment hard,
and all of what this tooling exists to avoid.

**Create a second instance instead.** It's a few clicks and its own IP address.

### Can two dashboards share one volume?

Not simultaneously — a volume attaches to one instance at a time. Either keep
two copies of the data, or put both dashboards on one instance… which you
can't. So: two copies.

---

## Frameworks and code

### Can I deploy Flask / FastAPI / Panel / Voilà / Quarto?

Not with this tooling. It supports R Shiny, Plotly Dash, Python Shiny and
Streamlit.

You can run anything you like on a Jetstream2 instance, but you'd be doing the
Docker and web-server work yourself. Start from the
[Jetstream2 documentation](https://docs.jetstream-cloud.org/).

### It detected the wrong framework. Why?

Detection reads your code for framework-specific signals rather than trusting
filenames — because `app.py` alone could be any of three frameworks plus Flask.

It gets it wrong when there's a **leftover file** with signals from an old
version. Pick the right main file on
[tab 1](../part3-deploy/step1-your-app.md#your-dashboards-main-file) — when
several files could be the app it asks you anyway — or delete or rename the
leftover.

If the framework itself is wrong, force it on tab 3 →
[Advanced](../part3-deploy/step3-publish.md#advanced-options).

### Can I use a Jupyter notebook?

Not directly. Convert it to one of the four frameworks first — for a notebook
that's already mostly plots and widgets, Streamlit is usually the quickest
translation.

### Does my app need to be in Git?

No. Git, a `.zip`, or a folder copied across all work equally well.

Git makes updating much easier, though: `git push` on your machine,
`git pull` on the instance, **Publish again**.

---

## Data

### How big can my data be?

As big as your volume, if it's attached from one. Volumes can be hundreds of
gigabytes, and your dashboard reads from the volume directly rather than
loading it all. Data published with the app (kept in your project folder)
should stay under about a gigabyte.

What matters more is how much your dashboard loads into **memory** at once —
that's bounded by the instance size, not the volume.

### Do I have to rebuild when my data changes?

**Not if it's on a volume.** Replace the files there and press **Restart**.
Seconds rather than minutes. Data kept in your project folder is published
with the app, so it's updated by publishing again.

This is the payoff for attaching data at run time instead of building it in,
and it's why the [data paths](../part2-prepare/data-paths.md) page is worth
getting right.

### Can my dashboard write files?

Yes, if you attach a data folder from a volume (step 2, *In a separate folder
on this server*): write under `data/`. That folder is attached read-write, and
anything written there lands on the volume and survives restarts and
republishes.

Anything written elsewhere inside the container — including into data
published with the app — is lost on the next republish.

### What if I don't have a volume?

Small data can live inside your project folder, next to your code or in a
`data/` directory, and is published with the app. Choose *In my app folder* in
step 2 (it's the default).

Fine up to about a gigabyte. Beyond that, every publish gets slower and the
instance's disk fills up, and the application warns you. Create a volume.

---

## Operations

### What happens when the instance reboots?

Your dashboard starts again automatically — *provided* the data volume
remounts. One you attached in Exosphere does; for any other, see
[Make it survive a reboot](../part3-deploy/step2-your-data.md#make-it-survive-a-reboot).

The exception: a dashboard you stopped with the **Stop** button stays stopped,
deliberately.

### What if I publish a broken version?

If it can't be built, nothing changes: your current dashboard stays up. If it
builds but crashes as it starts, the current one is put back automatically.

If it starts but shows an error or the wrong thing, it replaces the old one.
Nothing but looking at it can tell, so open it after every publish.

### What happens if my dashboard crashes?

It's restarted automatically.

If it *wedges* rather than crashing — alive but no longer answering, which
nothing built into Docker detects — a watchdog notices within a few minutes and
restarts it.

### Can I get a proper domain name?

Yes. Your server already has one from Jetstream2, and you can use your own
instead. Either gives you `https://`, free. See
[Turn on https](../part3-deploy/share-your-dashboard.md#can-i-get-https).

### Why does Chrome warn people about my dashboard?

Because its address starts with `http://`. Chrome asks people before opening any
such address, whatever is on the page.
[Turning on HTTPS](../part3-deploy/share-your-dashboard.md#can-i-get-https) stops it.

### Will the address change?

Not from reboots, republishes or resizes. Deleting the instance releases it, and
so does *shelving* it, unless you
[untick the box that does so](../part3-deploy/share-your-dashboard.md#pausing-it-to-save-your-allocation).

### Can I move my dashboard to a different instance?

Yes. Create the new instance from the same image, move the volume across
(detach, attach), get your code onto it, and publish. Your project is
self-describing by this point, which is what makes that straightforward.

The address changes.

---

## The tooling itself

### Do I need to know Docker?

No. It's used underneath, and you never write a Dockerfile or run a `docker`
command.

If you're curious, [the technical reference](../reference/deployment.md)
explains exactly what's built and why.

### Can I use the command line instead?

Yes — the application is a thin front end over the same scripts, and the two
are interchangeable. A deploy done from a terminal shows up in the application
and vice versa. See
[Command line equivalents](../reference/command-line.md).

### Where are the logs?

`~/dashboard-deploy-logs/` on the instance. Every publish leaves a timestamped
file, and **Save a report** writes its bundle there too.

### Can an AI assistant do this for me?

Yes, if it can run commands on your own computer, as Claude Code can. See
[Publish with an AI assistant](../part3-deploy/with-an-ai-assistant.md), which
also says what the assistant's company gets to see.

### How do I update the deployment tooling itself?

```bash
cd ~/Jetstream2_Dashboard_Deploy
git pull
```

Then publish again if a change affects how your dashboard is built. Your
running dashboard is unaffected until you do.

### Something's wrong that isn't covered anywhere

- Dashboard problems → [When something goes wrong](troubleshooting.md), then
  [ask for help](troubleshooting.md#asking-for-help)
- Instance, volume, allocation problems →
  [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org)
