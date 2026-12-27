# Screenshot capture checklist

Every figure in the guide is written, captioned and positioned. One without its
picture shows as a dashed box naming the file that should replace it. This
document is the shot list.

**This file is not part of the published site** (it's excluded in `mkdocs.yml`).

---

**Nothing is missing** (27 December 2026).

---

## How to swap a placeholder for a real image

1. Capture the shot and save it as the exact filename listed below, into
   `docs/user-guide/assets/screenshots/`.
2. Find the placeholder in the page (search for the filename).
3. Replace the `<div class="shot__box">…</div>` block with an `<img>`, and drop
   the `shot--todo` class. **Keep the `<figcaption>` exactly as it is** — it's
   already written.

Before:

```html
<figure class="shot shot--todo">
  <div class="shot__box">
    <span class="shot__label">Screenshot needed</span>
    <span class="shot__file">assets/screenshots/p3-tab1-detected.png</span>
  </div>
  <figcaption>Tab 1 after a successful selection, showing …</figcaption>
</figure>
```

After:

```html
<figure class="shot">
  <img src="../../assets/screenshots/p3-tab1-detected.png"
       alt="Tab 1 showing a detected r-shiny dashboard and its entry point">
  <figcaption>Tab 1 after a successful selection, showing …</figcaption>
</figure>
```

!!! note "Watch the relative path"

    Pages one level deep (`part3-deploy/step1-your-app.md`) need
    `../assets/…`. With `use_directory_urls` on — the MkDocs default — the
    served URL is one level deeper again, so `../../assets/…` is correct from a
    page inside a subfolder. A section's own `index.md` is the exception: it's
    served one level higher, so it needs `../assets/…`. Run `mkdocs serve` and check the image actually
    appears; a broken path shows as a missing-image icon, not an error.

---

## Capture guidance

**Resolution.** For full-window shots of the application, size the window to
1100×820 and capture at the desktop's normal scale. The guide's column is
narrower than that, so it stays sharp. Don't capture at a larger Tk scaling to
gain pixels: the theme's radio buttons and checkboxes are fixed-size images,
so they come out undersized next to the text and misrepresent the app.

**How the Part 3 shots were made.** The real application was driven through
each state under a virtual display (Xvfb), as `exouser`, on an Ubuntu 24.04
machine set up with `bootstrap.sh`, using the same font as the instances
(`fonts-noto-core`). The publishes are real, including the one that fails, and
the projects and their data are made up. These things were arranged for the
picture:

- Addresses are replaced with `149.165.xxx.xxx`.
- The server name in 33a and 33b is made up, in the form Jetstream2 uses. The
  window was given it, and an HTTPS address, to show; no certificate was issued.
- The volume in `p3-tab2-full`, `-locations`, `-routes` and `-verify` is a disk
  file mounted at `/media/volume/salmon-data`, shown to the application as an
  attached Exosphere volume. `p3-tab2-persist` is a real volume on a real
  instance.
- That machine isn't a Jetstream2 instance, so its free space is larger than
  one would have.

To take them again after the window changes, do the same.

**Redact before you capture, not after.** Real IP addresses, usernames other
than `exouser`, allocation IDs, project names you'd rather not publish. The
easiest approach is to set up a throwaway instance and a demo project
(`examples/r-shiny-hello-world/` in this repo works) specifically for capturing.

**Consistency matters more than beauty.** Same theme, same window size, same
zoom level throughout. A guide whose screenshots obviously come from six
different sessions reads as unmaintained.

**Crop to the subject.** For a panel-level shot, crop to the panel plus a
little surrounding context — not the whole desktop.

**Annotate sparingly.** A single red rectangle around the control being
discussed is worth adding where a shot is busy (the Exosphere create form, the
desktop with the icon). Don't annotate shots the caption already covers.

**File format.** PNG. Keep each file under about 500 KB; run them through
`pngquant` or `oxipng` if they're larger.

---

## Part 1 · The Jetstream2 instance and volume

These come from Exosphere in a browser, not from the instance.

| # | Filename | What must be visible |
|---|---|---|
| 1 | `p1-exosphere-home.png` | Exosphere home after login, showing the allocation card(s). Close the "Office hours" banner first. (The **Create** button is on the allocation's own page, not here) |
| 2 | `p1-choose-image.png` | The image chooser with the Dashboard Deploy image selected; the **By Image** tab and the search box, containing `Dashboard-Deploy`, both in frame |
| 3 | `p1-create-instance-form.png` | The Create Instance form: **Name**, **Flavor**, **Enable web desktop** (ticked), and the custom root disk size set to 60 GB. Annotate the web-desktop checkbox — it's the setting people miss |
| 4 | `p1-instance-building.png` | The instance list with the new instance in **Building**, showing its progress message |
| 5 | `p1-instance-ready.png` | The instance detail page in **Ready**, showing the IP address and the **Web Desktop** action. Redact or substitute the IP |
| 6 | `p1-create-volume.png` | The Create Volume form with **Name** and **Size** filled in |
| 7 | `p1-volume-list.png` | The volume list with the new volume in **Available** |
| 8 | `p1-attach-volume.png` | The Attach Volume dialog with a target instance selected |
| 9 | `p1-volume-attached.png` | The volume page after attaching: state **In use** and the mount point under `/media/volume/` |

!!! tip "Jetstream2's own documentation"

    [docs.jetstream-cloud.org](https://docs.jetstream-cloud.org/) has current
    screenshots of most of these flows. If Exosphere's interface changes, check
    there first — and consider linking to their page for a step rather than
    maintaining a duplicate screenshot of it. Attribute anything you reuse.

---

## Part 3 · The desktop application

Capture these on a real instance with a real (or demo) project published.

### Getting in

| # | Filename | What must be visible |
|---|---|---|
| 11 | `p3-webdesktop-link.png` | The instance page in Exosphere with the **Web Desktop** action highlighted |
| 12 | `p3-desktop-icon.png` | The Ubuntu desktop with the **Deploy My Dashboard** icon, with enough surrounding desktop to be findable. Annotate the icon |
| 13 | `p3-first-open.png` | The application freshly opened on tab 1, nothing chosen. The same picture as 15 |
| 14a | `p3-live-bar.png` | The top of the window with a dashboard live and a **different** project selected: the green Live line, its link, the buttons, the "different project" line, and the tab symbols |
| 14 | `p3-app-overview.png` | **Hero image.** The whole window with all four tabs visible, on tab 1 with a project selected and detection reported. This one is worth extra care — it's the first picture most readers see |

### Tab 1 · Your app

| # | Filename | What must be visible |
|---|---|---|
| 15 | `p3-tab1-empty.png` | Tab 1 with the three places a dashboard can be, nothing chosen |
| 19 | `p3-tab1-detected.png` | A dashboard chosen: the line saying what was found, its folder, and the **Your dashboard's main file** box. **Capture an R Shiny project** so it matches the guide's examples |
| 19a | `p3-tab1-main-file.png` | The main-file dropdown **open**, listing two candidate `.R` files. `examples/r-shiny-researcher-style` plus a copy of its main file under a second name produces this |
| 19b | `p3-tab1-code-notes.png` | The **Worth checking in your code** box with two or three notes, e.g. a `setwd()` call and a capitalisation mismatch |

### Tab 2 · Your data

| # | Filename | What must be visible |
|---|---|---|
| 19c | `p3-tab2-question.png` | The **Where are your dashboard's data files?** question with *In my app folder* selected and the size summary beneath it |
| 20 | `p3-tab2-full.png` | The whole tab with *In a separate folder* selected: folder name, locations, transfer routes, check panel. May need the window taller than usual |
| 21 | `p3-tab2-locations.png` | The location list with a mounted volume showing free space, and the home folder beneath it with its warning text |
| 22 | `p3-tab2-routes.png` | The three transfer routes with one selected and its detail panel showing. rsync makes the most illustrative choice |
| 23 | `p3-tab2-verify.png` | The check panel after a **successful** listing: file count, total size, first few filenames |
| 24 | `p3-tab2-persist.png` | The panel under the list of volumes, with an Exosphere volume selected: "Exosphere reconnects this volume by itself after a reboot". |

### Tab 3 · Publish

| # | Filename | What must be visible |
|---|---|---|
| 24a | `p3-replace-confirm.png` | Cropped to the question: the **Replace the live dashboard?** confirmation, naming both folders |
| 25 | `p3-tab3-ready.png` | Before publishing: the summary, Advanced collapsed, **Publish my dashboard** enabled |
| 26 | `p3-tab3-advanced.png` | Advanced expanded: Force framework, App's internal port, Base image, and the hint text below |
| 27 | `p3-tab3-building.png` | A publish in progress, on "Installing packages": two steps ticked with their times, the time so far, **Stop publishing** |
| 28 | `p3-tab3-published.png` | After publishing: "Published. It took …", **Open dashboard**, **Copy link**, the Chrome warning with **Turn on HTTPS…**, and the live bar above. Redact the IP |
| 29 | `p3-tab3-failed.png` | A publish that didn't work, with a working dashboard still live: "Visitors still see your previous version", the lines that stopped it, **Save a report**. Force one by reading a file that doesn't exist |

### Tab 4 · Manage

| # | Filename | What must be visible |
|---|---|---|
| 30 | `p3-tab4-healthy.png` | The whole tab with a healthy dashboard: headline, buttons, "Checked …", the five headings closed |
| 32 | `p3-tab4-details.png` | **Technical details** open with all eight rows filled in and a `200` in **Responding** |
| 33 | `p3-tab4-storage.png` | **Storage** open with free space, image size, reclaimable space, **Free up space**. Ideally on an instance with a few builds behind it, so the numbers are non-zero |
| 33a | `p3-tab4-web-address.png` | **Web address and HTTPS** open on a server still at `http://`: the name Jetstream2 gave it already filled in, and **Use this name with HTTPS** enabled |
| 33b | `p3-tab4-web-address-https.png` | The same once HTTPS is on: "served at https://… with HTTPS", **Stop using this name** enabled |
| 33c | `p3-tab4-password.png` | **Password** open just after turning one on: "Password: on", the username and password to send, **Change** and **Turn off**. Use a made-up password |
| 34 | `p3-tab4-logs.png` | **What your app printed** open with real R Shiny startup output |
| 35 | `p3-tab4-report.png` | Cropped to it: the **Report saved** question naming the file path |

---

## The README (4 pictures, done)

The repository's front page has four images of its own, in
`docs/assets/readme/`. The first three are of one demo project with made-up data:

| # | Filename | What it shows |
|---|---|---|
| R1 | `01-desktop-app.png` | The application on tab 1, with the project live |
| R2 | `02-published-dashboard.png` | That dashboard in a browser |
| R3 | `03-manage-tab.png` | The Manage tab: everything working, with the app's output open |
| R4 | `04-video.png` | The video's thumbnail with a play button, linked to YouTube |

Retake R1 and R3 when the application's look changes. Hide the server's
address, as they do: the README is the most-viewed page in the repository.

---

## Optional extras

Not referenced by any page yet — add the figure markup if you capture them.

- A published dashboard in a browser, showing the address bar with the IP.
  Would strengthen [Share and update your dashboard](part3-deploy/share-your-dashboard.md).
- A dashboard rendering an error page (Shiny's grey error, Streamlit's red box)
  to illustrate "published does not mean working" in
  [Step 3](part3-deploy/step3-publish.md#4-when-it-finishes). This is the most
  valuable optional shot — it makes an abstract warning concrete.
- The `/_deploy/unavailable.html` maintenance page.

---

## Tracking progress

- [x] Part 1 — Exosphere (9 shots)
- [x] Part 3 — getting in (5 shots)
- [x] Part 3 — tab 1 (4 shots)
- [x] Part 3 — tab 2 (6 shots)
- [x] Part 3 — tab 3 (6 shots)
- [x] Part 3 — tab 4 (8 shots)
- [x] README (4 pictures)

**38 shots for the guide, plus 4 pictures for the README** (done).
Realistically two sessions: one in Exosphere while creating
a fresh instance and volume (shots 1–12), and one on the instance working
through a real publish end to end (shots 13–35). Doing the second in one pass,
in guide order, is much faster than hunting for individual states later — and
it doubles as a full test of the guide's accuracy.
