# Step 4 · Manage

<p class="meta-line">The tab you'll come back to. Tab 4 of the application.</p>

Once your dashboard is live, this tab is where you check on it, restart it, see
what it printed, and get help. Its first line answers the question you came
with: is it working? Everything else is folded away underneath, one click each.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-healthy.png"
       alt="Tab 4 with the headline 'Everything is working', the Restart, Stop, and Save a report buttons, when it was last checked, and five closed headings.">
  <figcaption>Tab 4 with a healthy dashboard: the green headline, the buttons,
  and the five headings that open.</figcaption>
</figure>

---

## The headline

The top line tells you the state of things in plain language, with what to do
about it beneath:

> **✓ Everything is working.**

It checks again **every 30 seconds** while you're looking at this tab, so a
dashboard that recovers, or stops responding, shows without you pressing
anything. The line under the buttons says when it last looked, and **Check
now** looks straight away.

(Checking pauses while you're on a different tab. Each check of a stuck
dashboard takes a while, and there's no sense doing it for a tab nobody is
looking at. The live bar at the top of the window keeps itself up to date.)

### What each verdict means

| Headline | What's happening | What to do |
|---|---|---|
| **Everything is working.** | Working | Nothing |
| **Nothing is published yet.** | No dashboard exists on this instance | Steps 1–3 |
| **Your dashboard is stopped.** | It exists but isn't running — and stays stopped, including through a reboot | **Start** |
| **The folder with your dashboard's data isn't there.** | The volume your data is on was probably detached | Attach it in Exosphere, wait a minute, then **Start** ([more](../help/troubleshooting.md#my-dashboard-was-working-and-now-isnt)) |
| **Docker, which runs your dashboard, isn't answering.** | The program that runs dashboards has stopped | Restart the instance from Exosphere |
| **Your dashboard keeps stopping with an error.** | Your app starts, fails, and is started again | Open **What your app printed**; the error is near the end |
| **Your dashboard is running, but every visit gets an error.** | Your app answers with an error page | Open **What your app printed** |
| **Your dashboard is full.** | R Shiny only: 250 people are using it at once, so new visitors are turned away | Wait, or ask some to leave. **Restart** disconnects everyone |
| **Your dashboard isn't answering.** | The container is running but your app inside it is silent | Open **What your app printed** |
| **The web server in front of your dashboard is down.** | Your app is fine; nginx in front of it isn't | [Troubleshooting](../help/troubleshooting.md#nginx-problems) |
| **The web server can't reach your dashboard.** | Both are running but not talking | [Troubleshooting](../help/troubleshooting.md#nginx-problems) |
| **Your dashboard is answering, but something is wrong with it.** | It responds, but its health check is failing | Open **What your app printed**; it may restart itself |

The same state shows in the **live bar** at the top of the window, whichever
tab you're on, and as the symbol on this tab: ✓ when it's answering, ⚠ when
it's stopped, not answering, or can't be checked, ○ when nothing is published.

That distinction between *your app* and *the web server in front of it* exists
because from a browser the two failures look identical — a page that won't load
— and they need completely different fixes.

---

## The buttons

Only the buttons that apply are shown: no **Restart** or **Stop** when nothing
is published, and no **Stop** when it's already stopped.
**Open dashboard** and **Copy link** are in the live bar at the top of the
window, on every tab.

**Restart** *(or **Start**, if it's stopped)*
:   Restarts your dashboard without rebuilding. Takes seconds.

    **This is what you press after updating data on your volume**, since that
    data is attached rather than published with the app. (Data published with
    the app is updated by publishing again.)

    Also the first thing to try if your dashboard has gone strange — sluggish,
    stuck, memory-bloated.

**Stop**
:   Takes your dashboard offline. It asks first, because:

    !!! warning "Stop is stickier than it looks"

        A stopped dashboard **stays stopped**, including across a reboot, until
        you press **Start**. It will not quietly come back on its own.

    Stopping does not save you money — the instance is what's billed, and it's
    still running. To stop being charged, shelve the *instance* in Exosphere:
    [how, and how to keep your address](share-your-dashboard.md#pausing-it-to-save-your-allocation).

**Save a report**
:   Writes one file to send to whoever is helping you. See
    [Save a report](#save-a-report-to-send-for-help).

To publish a new version of your code, use the button on
[step 3](step3-publish.md).

---

## What your app printed { #what-your-app-printed }

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-logs.png"
       alt="'What your app printed' open, showing Shiny Server starting up and then the app's own output, with the Show latest and Save to a file buttons.">
  <figcaption>"What your app printed" open, showing a healthy R Shiny dashboard's
  output.</figcaption>
</figure>

Opening this fetches your app's own output — everything it has printed,
including errors and warnings. **Show latest** fetches it again. This is where an R traceback or a Python
exception appears.

For an **R Shiny** dashboard it comes in two parts. The top is Shiny Server's
own output (starting up, listening). Below the line *Your app's own output,
latest session* is what your R code printed during the most recent visit, and
**that's where the real error behind a red "An error has occurred" message
is**. Load the page that shows the error, press **Show latest**, and read the
bottom.

Above it, up to two *earlier session* sections show how the previous visits
ended. The server starts your app afresh after everyone has closed it, and after
it crashes. So if you reloaded the page after an error, the error is often in
the earlier section just above, not in the latest one.

**Save to a file…** writes it out so you can attach or email it.

What to look for:

```console
# ✅ Healthy R Shiny startup
[2026-08-07T14:22:01.104] [INFO] shiny-server - Starting listener on 0.0.0.0:3838

# ❌ A missing data file — the single most common failure
Warning: Error in file: cannot open file 'data/counts.csv': No such file or directory

# ❌ A missing package
Error in library(leaflet) : there is no package called 'leaflet'

# ❌ Out of memory (the container was killed)
Killed
```

For the first of those, go back to
[How your app finds its data](../part2-prepare/data-paths.md) — it's nearly
always an empty or wrong data folder.

---

## Web address and HTTPS { #web-address }

Shows your dashboard's current address, and turns on HTTPS, so Chrome doesn't
warn people before opening it. The name Jetstream2 gave your server is usually
filled in already: press **Use this name with HTTPS**. It takes a minute or two.
If the box is empty, copy **Hostname** from the **Credentials** box on your
instance's page in Exosphere, paste it in and press **Check** first.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-web-address.png"
       alt="'Web address and HTTPS' open: the name Jetstream2 gave the server is filled in, and Use this name with HTTPS is ready to press.">
  <figcaption>"Web address and HTTPS" open, with the server's own name filled in and
  Use this name with HTTPS ready to press.</figcaption>
</figure>

To use a domain name of your own instead, first point it at this server: a DNS **A record** with
your instance's IP address (on Cloudflare, set to **DNS only**). See
[Turn on https://](share-your-dashboard.md#can-i-get-https). Then:

1. Type the name, such as `salmon.myuniversity.edu`, and press **Check**. It
   only looks, and changes nothing. It tells you whether the name points to
   this server, and if not, where it points instead.
2. Once Check says the name points here, press **Use this name with HTTPS**.
   It takes a minute or two. The web server restarts, so anyone using the
   dashboard at that moment needs to reload the page.

If it fails, nothing is changed and the message says why. The full output is
saved in `~/dashboard-deploy-logs/`. **Stop using this name** puts the
dashboard back on the IP address over plain `http://`; the certificate is
kept, so using the name again later is quick.

The application remembers the last name that passed **Check**, so you can
close it while waiting for a DNS change and pick up where you left off.
Press **Check** again before using it, because the DNS may have changed.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-web-address-https.png"
       alt="'Web address and HTTPS' once HTTPS is on: the dashboard is served at https:// with the server's own name, and Stop using this name can be pressed.">
  <figcaption>The same, once HTTPS is on: "served at
  https://… with HTTPS", and Stop using this name enabled.</figcaption>
</figure>

---

## Password { #password }

Asks visitors for a password before they see your dashboard. It's off until you
turn it on, and works for any kind of dashboard without changing your code.

1. [Turn on HTTPS](#web-address) first if you can. It isn't required, but at an
   `http://` address the password can be read on its way over the internet.
2. Type a password of at least 8 characters and press **Turn on**.
3. Send people three things: the link, the username **guest**, and the password.

Their browser asks once, then remembers them for 30 days.

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-password.png"
       alt="'Password: on' open: visitors are asked for a password and the username is always guest. Below are a box for a new password, the Change and Turn off buttons, and the username and password to send people.">
  <figcaption>"Password" open, just after turning one on, with what to send
  people.</figcaption>
</figure>

- **Change** sets a new password and signs everyone out.
- **Turn off** opens the dashboard to anyone with the link again.
- **Forgotten it?** It can't be shown again. Set a new one.

It stays on when you publish again, publish a different project, or restart the
server. To have a dashboard protected from the start, set the password *before*
you publish.

!!! warning "What it's for"

    One password that everyone shares is good for a draft, a review, or
    collaborators. It can't tell people apart, and anyone who has it can pass it
    on. Don't rely on it for confidential data, data about people, or anything
    under a data agreement.

---

## Storage

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-storage.png"
       alt="'Storage' open, showing how full the disk is, the size of the dashboard's image, what can be freed up, and the Free up space button.">
  <figcaption>"Storage" open, showing free space, image size, reclaimable
  space, and the Free up space button.</figcaption>
</figure>

The heading itself gives the free space. Open it for the rest:

```
Disk: 23.1 GB free of 60 GB.  Your dashboard's image is 7.2 GB.
Can be freed up: 4.1 GB of old layers, 8.9 GB of build cache.
```

Every time you republish, the previous version's leftovers stay behind and the
build cache grows. On a modest instance this eventually fills the disk — and
running out **during** a build produces one of the least readable errors this
tooling can generate, because it surfaces as a compile failure naming a file
rather than as "the disk is full".

When free space gets tight it says so explicitly, rather than leaving you to
judge whether a number is worrying.

**Free up space** removes leftover pieces of previous builds and build cache
nothing uses any more. It is deliberately conservative:

| Removed | Kept |
|---|---|
| Untagged leftover layers from previous builds | Your dashboard's current image |
| Unused build cache, from cancelled or replaced builds | Your stopped dashboard container, if you stopped it |
| | The build cache your current dashboard uses, so publishing it again stays quick |
| | The auto-restart watchdog |

Your running dashboard is unaffected, and publishing it again stays as quick as
before.

It can take a few minutes on a large cache. The button greys out while it works.

---

## Technical details { #technical-details }

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-details.png"
       alt="'Technical details' open, with all eight rows filled in: container, health check, restarts, served by, responding, auto-restart, memory, and disk.">
  <figcaption>"Technical details" open, with all eight rows filled in.</figcaption>
</figure>

Eight facts, ordered the way you'd read them while working out what's wrong.
**These are the things to quote when asking for help.**

| Row | Reading it |
|---|---|
| **Container** | `running` is what you want. `exited` means it stopped or crashed. |
| **Health check** | `healthy` / `unhealthy` / `starting`. `starting` is normal for the first few minutes. |
| **Restarts** | Should be `0` or low. A climbing number means your app is crash-looping. |
| **Served by** | `nginx on port 80 → app on 127.0.0.1:8080` is the expected setup; with a domain name it says port 443. |
| **Responding** | Raw HTTP codes from each layer. `200` is good; `502` means nginx can't reach your app; `000` means nothing answered at all. |
| **Auto-restart** | Whether the watchdog that restarts a wedged dashboard is running. |
| **Memory** | How much your dashboard is using. Climbing steadily over days suggests a leak. |
| **Disk** | Free space on the instance's own disk. |

!!! tip "Restarts climbing is the clearest signal of a crash loop"

    If **Restarts** goes up every time you press **Check now**, your app is
    starting, failing, and being restarted over and over. **What your app
    printed** shows the same error repeating. Almost always a missing data file or a missing package.

---

## Save a report { #save-a-report-to-send-for-help }

<figure class="shot">
  <img src="../../assets/screenshots/p3-tab4-report.png"
       alt="A question titled 'Report saved' giving the file's path in dashboard-deploy-logs, with the buttons Close and Open the folder.">
  <figcaption>The "Report saved" message, naming the file.</figcaption>
</figure>

Press this before asking anyone for help. It writes a single file containing the
health verdict, disk figures, what's running, the web server's settings and
recent errors, your app's own output, and the end of your last publish.

It gathers nothing you couldn't read yourself in this window — it exists so that
asking for help is one button instead of six commands read out over email.

The file lands in `~/dashboard-deploy-logs/`, and you're offered to open the
folder. The same button appears on tab 3 when publishing doesn't work. [Asking for help](../help/troubleshooting.md#asking-for-help) says who to
send it to.

---

## Everyday tasks

??? question "I changed my data. What do I do?"

    Upload the new files to your volume, then press **Restart**. Seconds, no
    rebuild — because data is attached rather than built in.

??? question "I changed my code. What do I do?"

    Get the new code onto the instance (`git pull` in the project folder, or
    download it again on tab 1), then press **Publish again** on tab 3.

    Your existing dashboard keeps serving until the new one is ready.

??? question "I want to publish a completely different dashboard here"

    Go to tab 1 and select the new project, then publish. The old one is
    replaced automatically — one instance runs one dashboard.

    If you want both reachable at once, create a second instance.

??? question "I closed the application. Did I lose anything?"

    No. Reopen it and it comes back on whatever is currently published — tabs 1
    and 2 refilled with the project and data folder your live dashboard was
    built from. If a publish is running, or failed while the application was
    closed, it comes back on that.

    It reads that from the running dashboard itself, so it's right even after a
    reboot, even if you published from a terminal, and even if you're on a
    different computer.

??? question "I deleted the project folder. Is my dashboard broken?"

    No. Your code was copied into the image when you published, so it keeps
    serving. Tab 1 will tell you the folder is gone.

    You will need the code back before you can publish again.

---

Next → **[Share and update your dashboard](share-your-dashboard.md)**
