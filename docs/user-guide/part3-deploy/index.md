# Part 3 · Publish it

<p class="meta-line">15 minutes of clicking, plus a few minutes of build time you don't have to watch.</p>

Everything from here happens in the **Deploy My Dashboard** application on your
instance's desktop. It has four tabs, and they're numbered because they're
meant to be done in order.

<ul class="steps">
  <li><span class="steps__n">Tab 1</span> Your app — where your code is</li>
  <li><span class="steps__n">Tab 2</span> Your data — where your data lives</li>
  <li><span class="steps__n">Tab 3</span> Publish — build and go live</li>
  <li><span class="steps__n">Tab 4</span> Manage — check on it, restart it, read its logs, turn on HTTPS or a password</li>
</ul>

<figure class="shot">
  <img src="../assets/screenshots/p3-app-overview.png"
       alt="The Deploy My Dashboard window on tab 1: the live bar with the dashboard's name, link, and buttons across the top, four numbered tabs, and the chosen dashboard's folder and main file.">
  <figcaption>The Deploy My Dashboard window, on tab 1. The bar across the top says
  what's live, and the four tabs are the four steps.</figcaption>
</figure>

---

## Finding your way around

The window is built to tell you, at every moment, two separate things: **what's
live now**, and **how far you've got** with what you're preparing.

<figure class="shot">
  <img src="../assets/screenshots/p3-live-bar.png"
       alt="The live bar in green: Live, stream-stations, with its link, when it was published, and the Open dashboard and Copy link buttons. An amber line says a different project has been chosen and publishing it replaces stream-stations. The four tabs are below, each with a symbol.">
  <figcaption>The top of the window: the live bar with a dashboard live, its link, and
  the "different project" line, then the tabs with their symbols.</figcaption>
</figure>

**The live bar**, across the top, is about the dashboard people can visit
right now, whichever tab you're on. It reads *Nothing published yet* until you
publish. After that it shows your dashboard's name, its link, when it was
published, and two buttons: **Open dashboard**, and **Copy link** to share it.
*Anyone with this link can see it* means exactly that, unless you
[set a password](step4-manage.md#password).

A last line appears when what you're preparing isn't simply what's live:

| It says | Meaning |
|---|---|
| *You've changed the main file or the data settings…* | They go live when you publish |
| *You've chosen a different project. Publishing it replaces…* | You'll be asked to confirm, with both folders named |
| *A new version is being built. This one stays up until it's ready* | Visitors keep the current one for now |

If your dashboard isn't reachable, the bar turns amber and says so: *Stopped*,
*Running, but not answering*, *Keeps stopping with an error*, or that its data
folder is missing. Tab 4 says what to do about it.

**The symbols** on each tab show where each step stands, and the coloured line
at the top of tabs 1–3 says it in words:

| Symbol | Means |
|---|---|
| ○ | To do, or not available yet |
| ⚠ | Worth a look: the line says what |
| ◐ | Working: a publish is running |
| ✓ | Done |
| ✗ | Didn't work: the reason is on that tab |

**Greyed out means "not yet", not "broken".** Tabs 2 and 3 open once step 1
has found your dashboard. While a publish is running, tabs 1 and 2 are locked,
since changing them couldn't affect a build that has already started. The
publish button says why it's greyed, right beside it. The **Next** button
at the bottom of steps 1 and 2 lights up once that step is done.

**The publish button says what it will do:** *Publish my dashboard* the first
time, *Update my dashboard* after you've changed settings, *Publish again* when
the settings are the same, and *Replace the live dashboard…* when you've picked
a different project.

---

## What the application actually does

Worth knowing, because it changes how you read its error messages.

The application is a **thin front end**. Every button runs the same shell
scripts that a command-line user would run. Nothing is hidden from you, and
nothing happens that you couldn't do yourself in a terminal.

Two consequences:

- **Error messages are literal and precise.** When publishing fails, the box on
  tab 3 shows the lines that stopped it, exactly as the underlying tool wrote
  them. When it says a package failed to compile, that's the compiler talking.
- **You can switch between the two freely.** A deploy done from a terminal
  shows up in the application, and vice versa. See
  [Command line equivalents](../reference/command-line.md).

!!! tip "Do you use an AI assistant that can run commands?"

    It can do this part for you, from your own computer, with one message to
    paste. See [Publish with an AI assistant](with-an-ai-assistant.md).

---

## Before you open it

Make sure you have to hand:

- [ ] Your **prepared project** — as a Git URL, a `.zip`, or a folder you're
      about to copy across *(from [Part 2](../part2-prepare/index.md))*
- [ ] Your **volume path** — `/media/volume/<name>` *(from [Part 1](../part1-instance/attach-volume.md))*
- [ ] Your **data**, ready to upload
- [ ] Your instance's **IP address**

---

Start → **[Open the web desktop](open-the-desktop.md)**
