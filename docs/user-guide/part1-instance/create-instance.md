# Create your instance

<p class="meta-line">About 10 minutes, most of it waiting for the instance to build.</p>

You'll create the server from a **prepared image** — a snapshot of an instance
that already has Docker, nginx, the deployment tooling and the **Deploy My
Dashboard** desktop application installed and tested. Starting from that image
is what turns this from a systems-administration exercise into a few clicks.

---

## 1. Start the Create Instance flow

In Exosphere, open your allocation (click its card on the home page), then click
**Create** (top right) → **Instance**.

You'll land on the image chooser.

---

## 2. Choose the Dashboard Deploy image

Open the **By Image** tab and search for **`Dashboard-Deploy`**. If several
versions are listed, take the highest number.

!!! note "If you can't find it"

    This is a **community** image: made by this project and shared with other
    Jetstream2 users, not one of Jetstream2's own. It won't be under
    **By Type**, which lists only the official ones.

    If a search under **By Image** finds nothing, it may not have been shared
    with your allocation yet. [Ask us](../help/troubleshooting.md#asking-for-help).
    Don't substitute a plain Ubuntu image: it won't have the desktop
    application on it, and Part 3 will not work.

<figure class="shot">
  <img src="../../assets/screenshots/p1-choose-image.png"
       alt="The By Image tab with Dashboard-Deploy in the search box and the image listed below it.">
  <figcaption>The <strong>By Image</strong> tab with <code>Dashboard-Deploy</code> in the search
  box. Press <strong>Create Instance</strong> beside the image.</figcaption>
</figure>

??? info "What's actually on this image"

    So you know what you're getting, and what to re-create if you ever have to
    build one yourself:

    - Ubuntu 24.04 with a graphical desktop and web-desktop access
    - Docker, plus a swapfile so a big build doesn't run out of memory
    - nginx, configured as a reverse proxy in front of your dashboard
    - The `autoheal` watchdog, which restarts your dashboard if it wedges
    - The deployment tooling, cloned to `~/Jetstream2_Dashboard_Deploy`
    - The **Deploy My Dashboard** desktop icon
    - The base images for all four frameworks, including R 4.4.1 and 4.5.1,
      pre-downloaded — this alone saves 10 minutes on your first publish

    It is built by `deploy/desktop/setup_image.sh` in the repository. See
    [Building the researcher image](../reference/deployment.md#building-the-researcher-image).

---

## 3. Fill in the instance settings

<figure class="shot">
  <img src="../../assets/screenshots/p1-create-instance-form.png"
       alt="The Create Instance form: name river-dashboard, flavor m3.small, a custom disk of 60 GB, and Enable web desktop set to Yes, outlined in red.">
  <figcaption>The form filled in: a name, <code>m3.small</code>, a custom disk of 60 GB, and
  <strong>Enable web desktop</strong> set to Yes, outlined here in red.</figcaption>
</figure>

Work down the form:

**Name**
:   Something you'll recognise in six months. `salmon-dashboard`, not
    `instance-3`. It becomes part of your dashboard's web address if you use
    the free `https://` name, so leave out anything private, such as somebody's
    name.

**Flavor** *(the size of the server)*
:   Start with **`m3.small`** (2 vCPU, 6 GB RAM). This is enough for almost
    every dashboard, and you can resize later. **It needs a bigger disk than
    it comes with**; see *root disk size* below.

    Choose **`m3.medium`** (8 vCPU, 30 GB RAM) up front if your dashboard is
    an R geospatial project, loads more than about 2 GB into memory at once, or
    you expect many people using it simultaneously. R Shiny builds in
    particular are much faster with more cores. It comes with the 60 GB disk
    you need.

**Instance count**
:   Leave at **1**. One instance runs one dashboard.

**Enable web desktop**
:   :material-alert: **Turn this ON.** This is the setting that lets you reach
    the graphical desktop from your browser in Part 3. Without it you'd be
    limited to SSH, and the **Deploy My Dashboard** icon would be unreachable.

**Choose a root disk size**
:   :material-alert: **It must be at least 60 GB.** The prepared image and the
    room a build needs won't fit on less.

    - **`m3.medium`**: keep the default, which is 60 GB.
    - **`m3.small`**: the default is only 20 GB. Choose a **custom disk size**
      and enter **60**. The custom disk counts against your allocation's
      *storage* quota, so you need 60 GB free there, on top of any volume for
      your data.

    Your data doesn't belong on this disk. It goes on a volume, which is next.

**SSH public key**
:   Optional. Add one if you already have a key and want to use `rsync` or
    `ssh` later. You can skip it entirely and still complete this guide.

**Advanced options**
:   Leave alone. In particular, do not change the network settings.

---

## 4. Create it, then wait

Click **Create**. Your instance appears on your allocation's page, marked
**Building**.

<figure class="shot">
  <img src="../../assets/screenshots/p1-instance-building.png"
       alt="The Instances card, with river-dashboard marked Building.">
  <figcaption>The <strong>Instances</strong> card on your allocation's page, with the new
  instance Building.</figcaption>
</figure>

This usually takes **3 to 10 minutes**. Exosphere shows what it's doing
underneath the status.

You're finished with this step when the instance shows **Ready** and has an
**IP address** listed.

!!! success "Write down the IP address"

    Something like `149.165.170.42`. This is your dashboard's permanent web
    address — `http://149.165.170.42/` — once you publish in Part 3. Put it
    somewhere you'll find it.

---

## 5. Confirm the web desktop works

Don't wait until Part 3 to discover this is off. Click your instance's name,
then look for **Web Desktop** in the actions.

<figure class="shot">
  <img src="../../assets/screenshots/p1-instance-ready.png"
       alt="The instance's page: Ready at the top right, Web Desktop under Interactions, and its hostname and public IP address under Credentials.">
  <figcaption>The instance's page once it's Ready. <strong>Web Desktop</strong> is under
  Interactions, and the address is under Credentials.</figcaption>
</figure>

Clicking it opens a Linux desktop in a new browser tab. If you see one — with a
**Deploy My Dashboard** icon on it — Part 1's hardest step is behind you. Close
the tab for now; you'll come back to it in Part 3.

??? failure "Web Desktop isn't offered"

    You almost certainly left **Enable web desktop** off when creating the
    instance. It cannot be switched on afterwards from Exosphere.

    The quickest fix is to delete this instance and create a new one with the
    box ticked — you've lost nothing but the build time. See the
    [Jetstream2 web desktop documentation](https://docs.jetstream-cloud.org/ui/exo/webdesktop/)
    for the alternative.

---

## Common problems

??? failure "It says the root disk isn't big enough for the image"

    You picked `m3.small` with its standard 20 GB disk. Choose a **custom disk
    size** of 60 GB, or pick `m3.medium`. If a custom size isn't possible
    because the storage quota is used up, delete volumes you no longer need, or
    use `m3.medium`, whose disk doesn't count against that quota.

??? failure "The instance is stuck in Building for more than 20 minutes"

    Check the status message beneath it. If it mentions quota, you've hit a
    limit on your allocation — Exosphere shows your quota usage on the
    allocation page. Delete any instances you're not using and try again.

    Otherwise, delete it and retry once. If it fails a second time, email
    [help@jetstream-cloud.org](mailto:help@jetstream-cloud.org) with the
    instance name and time.

??? failure "It says Ready but has no IP address"

    Give it another minute and refresh. If there's still no address, the
    floating-IP pool may be exhausted; see
    [Jetstream2's IP address documentation](https://docs.jetstream-cloud.org/ui/exo/instance_management/).

??? question "Can I resize the instance later?"

    Yes — Exosphere has a **Resize** action on the instance. It reboots the
    instance, and your dashboard comes back automatically afterwards. When it's
    done, Exosphere asks you to confirm the new size: check your dashboard
    first, then choose **Confirm resize**.

    Resizing changes the processors and memory. A custom-size disk stays the
    size you gave it. Going from `m3.medium` to `m3.small` can be refused,
    because the smaller flavor's own disk is only 20 GB.

---

Next → **[Create a storage volume](create-volume.md)**
