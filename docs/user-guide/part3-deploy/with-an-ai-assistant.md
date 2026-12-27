# Publish with an AI assistant

<p class="meta-line">5 minutes of your time, plus the build. An alternative to Parts 2 and 3.</p>

If you already use an AI assistant that can run commands on your computer, it
can do Parts 2 and 3 for you: check your project, copy it to your server, publish
it, and help fix what goes wrong. You paste one message and answer its questions.

**You still need a server first.** Do
[Part 1 · Set up your server](../part1-instance/index.md), then come back here.

**You don't need an assistant.** The [web desktop](open-the-desktop.md) does the same
job with buttons, and you can switch between the two whenever you like. A
dashboard published by an assistant shows up in the application, and the other
way round.

!!! info "Which assistants work"

    We test with [Claude Code](https://claude.com/claude-code). The instructions
    are plain text, so another assistant should manage **if it can run commands
    on your own computer**. A chat window in a browser usually can't.

---

## Before you start

- [ ] Your server is running, made from the **Dashboard Deploy** image
      ([Part 1](../part1-instance/index.md)), and you know its **IP address**
- [ ] Your dashboard works on your own computer
- [ ] If you have more than about 1 GB of data: a
      [storage volume](../part1-instance/create-volume.md), attached to the server

You can skip [Part 2](../part2-prepare/index.md): the assistant checks those
things. It's there if you want to know why it asks for something.

!!! warning "What your assistant sees, and what the public will see"

    - **The company behind your assistant receives whatever it reads**: your
      code, and any data it opens. If your data is confidential, restricted by an
      agreement, or about people, check that you're allowed to do that. If
      you're not sure, use the web desktop instead.
    - **A published dashboard is public.** Anyone with the link can open it, unless
      you [set a password](step4-manage.md#password) in the app. The assistant is told to ask you before publishing.

---

## 1. Paste this message

Open your assistant in your dashboard's folder, change the three lines at the
top, and paste it in:

```text
Put my dashboard on my Jetstream2 server.

Server: exouser@149.165.xxx.xxx
Dashboard folder on this computer: ~/projects/my-dashboard
Data kept on a storage volume: none

Connect with SSH and read ~/Jetstream2_Dashboard_Deploy/AI_ASSISTANT.md on the
server, then follow it. If you can't connect, help me set up an SSH key first.
Ask me before anything becomes public, and before replacing a dashboard that's
already there. Never ask me for a password.
```

If your data is on a volume, or should go on one, name the folder instead of
`none`, for example `/media/volume/salmon-data`.

The instructions it reads are on your server, so they always match the version
installed there. [You can read them too](https://github.com/stephenconklin/Jetstream2_Dashboard_Deploy/blob/main/AI_ASSISTANT.md).

## 2. Let it connect

The first time, your computer needs a **key** that your server recognises. The
assistant makes one and gives you a single line to paste into the server:

1. In [Exosphere](https://jetstream2.exosphere.app/), open your instance's page
   and click **Web Shell**
2. Paste the line and press Enter
3. Tell the assistant it's done

The line it gives you contains a *public* key, starting `ssh-ed25519`, which is
safe to share. If an assistant ever asks for a password or a private key, say
no: it doesn't need one.

??? question "What if I'd rather make the key myself?"

    === "Mac or Linux"

        ```bash
        mkdir -p ~/.ssh
        ssh-keygen -t ed25519 -f ~/.ssh/jetstream2_dashboard -C dashboard
        cat ~/.ssh/jetstream2_dashboard.pub
        ```

    === "Windows (PowerShell)"

        ```powershell
        mkdir -Force "$HOME\.ssh"
        ssh-keygen -t ed25519 -f "$HOME\.ssh\jetstream2_dashboard" -C dashboard
        cat "$HOME\.ssh\jetstream2_dashboard.pub"
        ```

    Press Enter twice when it asks for a passphrase; an assistant can't type
    one. Then, in the server's Web Shell, put the line it printed between the
    quotes:

    ```bash
    mkdir -p ~/.ssh && chmod 700 ~/.ssh
    echo 'ssh-ed25519 AAAA… dashboard' >> ~/.ssh/authorized_keys
    chmod 600 ~/.ssh/authorized_keys
    ```

    Tell the assistant the key is `~/.ssh/jetstream2_dashboard`.

## 3. Answer its questions

It will normally show you what it's about to publish and ask you to agree. It
may also ask:

- **Which file is your dashboard**, if several could be
- **Where your data is**, if your code reads files that aren't in the folder
- **Whether it may change your code**, for example a path like
  `C:/Users/you/Desktop/sites.csv` that doesn't exist on a server. It should show
  you each change first
- **Whether to replace the dashboard** that's on the server now. One server runs
  one dashboard, so say yes only if you mean it

A first publish takes 2 to 15 minutes. It carries on even if your connection
drops, and a dashboard that's already live stays up while the new one is built.

## 4. Look at your dashboard

**Open the link and try everything**: each tab, menu and plot. The assistant can
tell that your dashboard answers, not that it's showing the right thing. If
something's wrong, describe what you see; it can read what your dashboard
printed on the server.

---

## Changing it later

In the same folder, ask in your own words:

- *"I've changed my dashboard. Publish the new version."*
- *"I have new data files for the volume. Copy them over and restart it."*
- *"Is my dashboard working?"*
- *"Take my dashboard offline."*

In a new conversation, paste the message from step 1 again first.

## If it gets stuck

| What happens | What to do |
|---|---|
| It can't connect | Check the server is on in Exosphere and the address is right. If it says *Permission denied*, the key's line isn't on the server: paste it again |
| It says `AI_ASSISTANT.md` isn't there | Your server's copy of the tool is older than this feature. In the Web Shell: `cd ~/Jetstream2_Dashboard_Deploy && git pull` |
| It keeps trying the same thing | Stop it, and open **Deploy My Dashboard** on the web desktop. Step 3 there shows the same failure, with the reason |
| It wants to use `sudo`, change the firewall or restart the server | Say no. Publishing never needs that |

To stop the assistant connecting at all, open `~/.ssh/authorized_keys` on the
server and delete the line ending in `dashboard`.

---

Next → **[Share and update your dashboard](share-your-dashboard.md)**
