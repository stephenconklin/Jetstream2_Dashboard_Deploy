"""Where the researcher is in the process, worked out in one place.

Every visual cue in the window — the symbol on each tab, the status line at
the top of each step, which tabs are locked, the live bar, the publish
button's wording and whether it's enabled — is read from the Plan this
module returns. Deriving them separately in each widget is how a window ends
up with a green tick next to a disabled button, which is precisely the
confusion these cues exist to remove.

Deliberately pure: no Tk, no subprocesses, no file system. The window gathers
the facts (including the one I/O-backed fact, whether the data folder is
empty) and passes them in, so the whole decision table can be exercised on a
machine with no display.

Every level comes with words, never colour or a symbol alone: the symbol is a
shorthand for the sentence beside it.

The second half does the same for a publish: which step it's on, and what to
say when it fails. Those come from the file lib/progress.sh writes, never from
the wording of the log.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

# Levels, in the order a step normally moves through them.
TODO = "todo"            # not started, or not available yet
ATTENTION = "attention"  # something needs the researcher before it can go on
WORKING = "working"      # a build is running
DONE = "done"
FAILED = "failed"

SYMBOLS = {TODO: "○", ATTENTION: "⚠", WORKING: "◐", DONE: "✓", FAILED: "✗"}

FRAMEWORK_NAMES = {"r-shiny": "R Shiny", "dash": "Plotly Dash",
                   "python-shiny": "Python Shiny", "streamlit": "Streamlit"}

# Tab indices.
APP, DATA, PUBLISH, MANAGE = range(4)


@dataclass
class Step:
    level: str
    message: str
    # Whether a step in this state stops publishing. False for warnings the
    # researcher is allowed to go ahead past, like a big app folder.
    blocking: bool = True

    @property
    def symbol(self) -> str:
        return SYMBOLS[self.level]


@dataclass
class Live:
    """What's actually serving, from the container's own labels."""

    # absent | running | restarting | exited | …, or "docker-down"/"unknown"
    # when there was no telling, or "checking" until the first answer.
    state: str = "absent"
    health: str = "unknown"        # responding | not-responding | stopped
    project_dir: str = ""
    data_dir: str = ""
    data_subdir: str = ""
    data_missing: str = ""         # the data folder, when it isn't there now
    entry_file: str = ""
    deployed_at: str = ""          # already made friendly by the caller
    url: str = ""
    password: bool = False         # visitors are asked for the shared one

    @property
    def exists(self) -> bool:
        return self.known and self.state not in ("", "absent")

    @property
    def known(self) -> bool:
        return self.state not in ("docker-down", "unknown", "checking")


@dataclass
class Draft:
    """What the researcher has set up in tabs 1 and 2."""

    project_dir: str = ""
    info: object | None = None     # backend.ProjectInfo; duck-typed here
    data_mode: str = ""            # bundle | mount
    data_dir: str = ""
    data_subdir: str = "data"
    data_dir_empty: bool = False
    # The project is being looked at again right now, so what's known about
    # it may be about to change.
    checking: bool = False


@dataclass
class Plan:
    steps: dict[int, Step] = field(default_factory=dict)
    unlocked: set[int] = field(default_factory=set)
    live_level: str = TODO
    live_line: str = ""
    live_address: str = ""         # shown beside it, to copy; "" when not up
    live_detail: str = ""          # what that means for visitors
    relation_line: str = ""        # how the draft relates to what's live
    publish_label: str = "Publish my dashboard"
    publish_ready: bool = False
    publish_reason: str = ""       # why the button is greyed, when it is
    needs_confirm: bool = False    # publishing replaces a different project


def _same_path(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return os.path.realpath(a) == os.path.realpath(b)


def default_data_mode(info) -> str:
    """Publish the data with the app, which asks nothing of the researcher,
    unless there's too much of it or the code reads a data folder the project
    doesn't have: its data lives elsewhere, and it would start with none."""
    return "mount" if info.too_big_to_bundle or info.reads_missing_data_dir else "bundle"


def _app_step(d: Draft) -> Step:
    info = d.info
    if d.checking and info is None:
        return Step(TODO, "Looking at your project…")
    if not d.project_dir or info is None:
        return Step(TODO, "Choose where your dashboard is now, below.")
    if info.needs_entry_choice:
        n = len(info.candidates)
        return Step(ATTENTION, f"Choose your main file — {n} files in this "
                               "folder could be your dashboard.")
    if not info.deps_ok:
        return Step(ATTENTION, "This project needs a requirements.txt before it "
                               "can be published — see step 3 for how.")
    main = info.entry_file or info.entry_point_desc
    folder = os.path.basename(d.project_dir.rstrip("/")) or d.project_dir
    kind = FRAMEWORK_NAMES.get(info.framework, info.framework)
    msg = f"{kind} dashboard in the folder “{folder}”, main file {main}."
    notes = len(info.code_notes)
    if notes:
        what = f"{notes} things" if notes != 1 else "1 thing"
        return Step(ATTENTION, f"Ready, but check {what} in your code first, "
                               f"listed below. {msg}", blocking=False)
    return Step(DONE, msg)


def _human_kb(kb: int) -> str:
    size = float(kb) * 1024
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _data_step(d: Draft, app: Step) -> Step:
    info = d.info
    if info is None or app.level == TODO:
        return Step(TODO, "Complete step 1 first.")
    if d.data_mode == "mount":
        if not d.data_dir:
            return Step(ATTENTION, "Choose the folder your data is in, below.")
        if d.data_dir_empty:
            return Step(ATTENTION, "That folder is empty — upload your data to it "
                                   "before publishing.")
        return Step(DONE, f"Your data in {d.data_dir} appears inside the app as "
                          f"{d.data_subdir}/.")
    if info.reads_missing_data_dir:
        sub = info.data_subdir or "data"
        return Step(ATTENTION, f"Your code reads files from {sub}/, but your app "
                               f"folder has no {sub}/ folder — so they won't be "
                               "there. Choose the second option and pick where "
                               "that data is.",
                    blocking=False)
    if info.too_big_to_bundle:
        return Step(ATTENTION, f"Your app folder is {_human_kb(info.app_kb)} — a lot "
                               "to publish with the app. Consider putting the data "
                               "on a storage volume (the second option).",
                    blocking=False)
    return Step(DONE, f"Your data files are published with the app "
                      f"({_human_kb(info.app_kb)} in all).")


def name_of(live: Live) -> str:
    return (os.path.basename(live.project_dir.rstrip("/")) if live.project_dir
            else "your dashboard")


def _relation(d: Draft, live: Live) -> tuple[str, str, str, bool]:
    """(kind, sentence, publish label, needs confirmation)."""
    # "Live" only for one that visitors can see.
    up = live.health == "responding"
    stopped = live.state in ("exited", "created", "paused")
    current = "the live dashboard" if up else "the current dashboard"
    if not live.exists:
        return "first", "", "Publish my dashboard", False
    if not d.project_dir or d.info is None:
        return "none", "", "Publish my dashboard", False
    if not live.project_dir:
        return ("unknown",
                f"{'A dashboard is live' if up else 'There is already a dashboard here'}"
                ", but it doesn't record which folder it came from. Publishing "
                "will replace it.",
                f"Replace {current}…", True)
    if not _same_path(d.project_dir, live.project_dir):
        return ("different",
                "You've chosen a different project. Publishing it replaces "
                f"{name_of(live)}{'' if up else ', which is stopped' if stopped else ''}.",
                f"Replace {current}…", True)

    # A container from before the entry_file label existed records none;
    # treat that as "not known to differ" rather than as a change.
    entry_same = (not live.entry_file
                  or live.entry_file == (d.info.entry_file or ""))
    if d.data_mode == "mount" and d.data_dir:
        data_same = (_same_path(d.data_dir, live.data_dir)
                     and (d.data_subdir or "data") == (live.data_subdir or "data"))
    else:
        data_same = not live.data_dir
    same = entry_same and data_same
    if same:
        return ("same", "",
                "Publish again", False)
    return ("changed",
            "You've changed the main file or the data settings since this was "
            "published. They go live when you publish.",
            "Update my dashboard", False)


def http_warning(address: str) -> str:
    """What visitors meet at a plain http:// address, or "" under HTTPS."""
    if not address.startswith("http://"):
        return ""
    return ("Chrome, and perhaps other browsers, warns people before opening an "
            "http:// address. Turning on HTTPS avoids that, and it's free.")


# The shortest that password.sh takes.
PASSWORD_MIN = 8
# The only username there is; password.sh sets it.
PASSWORD_USER = "guest"


def password_problem(typed: str) -> str:
    """Why password.sh would refuse this password, or "" if it wouldn't."""
    if len(typed) < PASSWORD_MIN:
        return f"Use at least {PASSWORD_MIN} characters."
    if len(typed) > 128:
        return "Use 128 characters or fewer."
    if not (typed.isascii() and typed.isprintable()):
        return "Use plain letters, digits and symbols, without accents."
    if typed != typed.strip():
        return "It can't start or end with a space."
    return ""


def _live_line(live: Live) -> tuple[str, str, str]:
    """(level, sentence, what it means for visitors)."""
    if live.state == "checking":
        return TODO, "Checking what's live…", ""
    if live.state == "docker-down":
        return ATTENTION, "Can't tell what's live", (
            "Docker, which runs your dashboard, isn't answering. See 4. Manage.")
    if not live.known:
        return ATTENTION, "Can't tell what's live right now", "See 4. Manage."
    if not live.exists:
        return TODO, "Nothing published yet", ""
    name = name_of(live)
    up = live.health == "responding"
    if live.data_missing:
        return ATTENTION, f"{'Live, but its' if up else 'Not working: its'} data folder is missing: {name}", (
            "Visitors may see errors. See 4. Manage." if up
            else "Visitors get an error page. See 4. Manage.")
    if live.state == "restarting":
        return ATTENTION, f"Keeps stopping with an error: {name}", (
            "Visitors get an error page. See 4. Manage.")
    if up:
        when = f"Published {live.deployed_at} · " if live.deployed_at else ""
        who = ("anyone with this link and the password can see it" if live.password
               else "anyone with this link can see it")
        return DONE, f"Live: {name}", when + (who if when else who.capitalize())
    if live.state == "running":
        return ATTENTION, f"Running, but not answering: {name}", (
            "It may still be starting. See 4. Manage.")
    return ATTENTION, f"Stopped: {name}", (
        "Visitors get an error page. Start it again from 4. Manage.")


def assess(draft: Draft, live: Live, build: str = "") -> Plan:
    """Work out every cue in the window.

    ``build`` is the state of a publish started from this window: "" (none
    yet), "building", "done" or "failed".
    """
    plan = Plan()
    app = _app_step(draft)
    data = _data_step(draft, app)

    kind, relation, label, confirm = _relation(draft, live)
    plan.live_level, plan.live_line, plan.live_detail = _live_line(live)
    plan.live_address = live.url if live.health == "responding" else ""
    plan.relation_line = relation
    plan.publish_label = label
    plan.needs_confirm = confirm

    blockers = [s for s in (app, data) if s.level != DONE and s.blocking]
    if blockers:
        first = 1 if blockers[0] is app else 2
        plan.publish_reason = f"Finish step {first} first: {blockers[0].message}"
    elif draft.checking:
        plan.publish_reason = "Checking your project…"
    elif live.state == "checking":
        # Until it's known, a click couldn't be asked whether to replace it.
        plan.publish_reason = "Checking what's live…"
    elif live.state == "docker-down":
        plan.publish_reason = ("Docker, which builds and runs dashboards, isn't "
                               "answering — see 4. Manage.")
    if build == "building":
        publish = Step(WORKING, "Publishing… " + (
            "Your current dashboard stays up until the new one is ready."
            if live.exists else "This can take a while; you can leave it running."))
        plan.publish_reason = "A publish is already running."
        plan.relation_line = ("A new version is being built. This one stays up "
                              "until it's ready."
                              if live.health == "responding" else "")
    elif build == "done" and live.state == "checking":
        publish = Step(DONE, "Published.")
    elif build == "failed":
        publish = Step(FAILED, "The last publish didn't work.")
    elif blockers:
        publish = Step(TODO, f"Finish step {first} first.")
    elif plan.publish_reason:
        publish = Step(TODO, plan.publish_reason)
    elif build == "done" and kind == "same" and live.health == "responding":
        publish = Step(DONE, "Published. Open it and check it looks the way you "
                             "expect.")
    elif kind == "same" and live.health == "responding":
        publish = Step(DONE, "This is what's live. Publish again to pick up any "
                             "edits you've made since.")
    else:
        publish = Step(TODO, f"Ready — press “{label.rstrip('…')}” below when "
                             "you are.")

    plan.publish_ready = (build != "building" and not blockers
                          and not draft.checking
                          and live.state not in ("docker-down", "checking"))
    plan.steps = {APP: app, DATA: data, PUBLISH: publish}

    plan.unlocked = {APP, MANAGE}
    if build == "building":
        # Settings can't change a build that has already started, so they
        # can't be edited while one runs — only watched.
        plan.unlocked = {PUBLISH, MANAGE}
    elif app.level != TODO:
        plan.unlocked |= {DATA, PUBLISH}
    elif build == "failed":
        # Its log is on that tab, whatever has happened to the project since.
        plan.unlocked |= {PUBLISH}
    return plan


# --------------------------------------------------------------------------
# A publish: where it's got to, and what to say if it fails
# --------------------------------------------------------------------------
@dataclass
class Run:
    """What a deploy has written about itself so far."""

    plan: list[str] = field(default_factory=list)
    lang: str = ""                                      # "R 4.4.1"
    started: dict[str, float] = field(default_factory=dict)
    problem: str = ""
    problem_lines: list[str] = field(default_factory=list)

    @property
    def current(self) -> str:
        """The step it's on, or was on when it ended."""
        reached = [key for key in self.plan if key in self.started]
        return reached[-1] if reached else ""


@dataclass
class Row:
    level: str
    text: str
    seconds: float | None = None


def read_run(text: str) -> Run:
    run = Run()
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key == "plan":
            run.plan = value.split(",")
        elif key == "lang":
            run.lang = value
        elif key == "step":
            name, _, when = value.partition(" ")
            # Goes by the first time each step appears, and never backwards:
            # a retried build writes its steps again, and one noticed late
            # must not undo a later one.
            if (name in run.plan and when.isdigit() and
                    (not run.current
                     or run.plan.index(name) > run.plan.index(run.current))):
                run.started[name] = float(when)
        elif key == "problem":
            run.problem, run.problem_lines = value, []
        elif key == "problem_line":
            run.problem_lines.append(value)
    return run


def _step_text(key: str, run: Run) -> str:
    language = run.lang.split(" ")[0]
    if key == "base":
        return f"Preparing {run.lang or 'the software it runs on'}"
    if key == "lockfile":
        return ("Reading its packages from uv.lock" if run.plan.index(key) == 0
                else "Working out which R packages it uses")
    if key == "packages":
        return f"Installing {language + ' ' if language else ''}packages"
    if key == "code":
        return "Adding your code and data"
    if key == "start":
        return "Starting it and checking it answers"
    return key


def clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def spoken(seconds: float) -> str:
    """"9 minutes", for a sentence."""
    if seconds < 90:
        count, unit = max(1, round(seconds)), "second"
    elif seconds < 5400:
        count, unit = round(seconds / 60), "minute"
    else:
        return f"{seconds / 3600:.1f} hours"
    return f"{count} {unit}{'' if count == 1 else 's'}"


def rows(run: Run, now: float, failed: bool = False) -> list[Row]:
    """The list of steps, each with how long it took."""
    current = run.current
    out = []
    for index, key in enumerate(run.plan):
        text = _step_text(key, run)
        if key == "packages":
            text += " (usually the longest)"
        at = run.plan.index(current) if current else -1
        if index > at:
            out.append(Row(TODO, text))
        elif index == at:
            out.append(Row(FAILED if failed else WORKING, text,
                           now - run.started[key]))
        else:
            # The next step that was seen ends this one. A step passed over
            # without being seen has no time of its own.
            after = next(run.started[k] for k in run.plan[index + 1:] if k in run.started)
            began = run.started.get(key)
            out.append(Row(DONE, text, None if began is None else after - began))
    return out


def headline(run: Run, so_far: float) -> str:
    current = run.current
    if not current:
        return f"Getting ready. {clock(so_far)} so far."
    text = _step_text(current, run)
    return (f"Step {run.plan.index(current) + 1} of {len(run.plan)}: "
            f"{text[0].lower()}{text[1:]}. {clock(so_far)} so far.")


@dataclass
class Failure:
    title: str
    effect: str      # what visitors see now
    caption: str     # introduces the excerpt
    excerpt: str
    advice: str


# Exit statuses that mean "told to stop" rather than "went wrong": 128 plus the
# signal, for Ctrl-C, SIGKILL and SIGTERM.
STOP_CODES = (130, 137, 143)
PUT_BACK = 3         # build_and_run.sh: the previous dashboard is back
_HELP = ("If you're not sure what it means, save a report and send it to "
         "whoever helps you.")
_MISSING_FILE = re.compile(
    r"No such file or directory|cannot open file|does not exist|FileNotFoundError")
_DISK_FULL = re.compile(r"no space left on device", re.IGNORECASE)


def last_lines(text: str) -> str:
    """The end of a log, to show when no clearer reason was recorded."""
    return "\n".join([line for line in text.splitlines() if line.strip()][-12:])


def failure(run: Run, code: int | None, live: Live, tail: str,
            cut_off: bool = False) -> Failure:
    """What to show for a publish that didn't work.

    ``tail`` is the end of the log, for when no clearer reason was recorded.
    ``cut_off``: it was stopped from outside, usually by a reboot.
    """
    ran = run.problem in ("crash", "r-error", "no-answer", "docker")
    first = "Your dashboard" if code != PUT_BACK else "The new version"
    r_packages = run.lang.startswith("R")

    # -- what visitors see
    if live.health == "responding" and (code == PUT_BACK or not ran):
        effect = "Visitors still see your previous version." + (
            " It was put back automatically." if code == PUT_BACK else "")
    elif code == PUT_BACK:
        effect = ("Your previous version was put back. It was stopped before, and "
                  "still is." if live.state in ("exited", "created") else
                  "Your previous version was put back, and may still be starting.")
    elif ran and live.health == "responding":
        effect = "It has started answering since, so open it and look."
    elif ran and live.exists:
        effect = "Visitors get an error page. There was no working version to go back to."
    elif live.known and not live.exists:
        effect = "Nothing is published yet."
    else:
        effect = ""

    # -- why
    excerpt = "\n".join(run.problem_lines).strip("\n")
    if cut_off:
        return Failure("Publishing was cut off before it finished", effect,
                       "The last thing it printed:", tail,
                       "The server probably restarted. Publish again; it carries "
                       "on from the steps already done.")
    title, caption = {
        "crash": (f"{first} didn't start", "It stopped with this error:"),
        "r-error": (f"{first} didn't start", "R stopped while loading your dashboard:"),
        "no-answer": (f"{first} never answered", "The last thing it printed:"),
        "docker": (f"{first} couldn't be started", "Docker's reason:"),
        "build": ("Your dashboard couldn't be built", "What went wrong:"),
        "packages": ("Its R packages couldn't be installed", "What went wrong:"),
    }.get(run.problem, ("It couldn't be published", "This is what stopped it:"))
    if not excerpt:
        excerpt = tail
        # Before the first step, the end of the log *is* the explanation.
        if run.problem or run.current:
            caption = "No clear reason was found. The last lines of the output:"

    # -- what to do
    if _DISK_FULL.search(excerpt):
        advice = ("The server's disk is full. Press Free up space under 4. Manage, "
                  "then publish again.")
    elif not run.current and not run.problem:
        advice = "Once that's sorted out, publish again."
    elif run.problem in ("build", "packages"):
        where = "renv.lock" if r_packages else "requirements.txt"
        advice = (f"This is usually a package that can't be installed. Check its name "
                  f"and version in {where}, then publish again. {_HELP}"
                  if run.problem_lines else f"Publishing again sometimes helps. {_HELP}")
    elif _MISSING_FILE.search(excerpt):
        advice = ("Your dashboard looked for a file that isn't there. Check its name, "
                  "including capital letters, and where your data comes from in "
                  f"step 2, then publish again. {_HELP}")
    elif run.problem == "no-answer":
        advice = ("It may be too slow to start, or waiting for something it can't "
                  f"reach. {_HELP}")
    elif run.problem == "docker":
        advice = f"Publish again. If it happens again, save a report. {_HELP}"
    else:
        advice = f"Fix this in your code, then publish again. {_HELP}"
    return Failure(title, effect, caption, excerpt, advice)


# --------------------------------------------------------------------------
# What publishing will do, in plain words
# --------------------------------------------------------------------------
def language(base_image: str) -> str:
    """rocker/geospatial:4.4.1 -> "R 4.4.1". "" for an image of someone's own."""
    match = re.fullmatch(r"(rocker/r-ver|rocker/geospatial|python):(\d[\d.]*)(-\w+)?",
                         base_image)
    if not match:
        return ""
    return f"{'Python' if match[1] == 'python' else 'R'} {match[2]}"


def summary(d: Draft, overridden: bool = False) -> list[str]:
    """What pressing Publish will do, a sentence or two to a line.

    ``overridden``: a base image was typed under Advanced.
    """
    info = d.info
    if info is None:
        return ["Choose your dashboard in step 1 first."]
    if info.needs_entry_choice:
        return ["Several files in your folder could be the dashboard. Pick its "
                "main file in step 1 first."]
    kind = FRAMEWORK_NAMES.get(info.framework, info.framework)
    folder = os.path.basename(d.project_dir.rstrip("/")) or d.project_dir
    out = [f"{kind} dashboard “{folder}”, main file "
           f"{info.entry_file or info.entry_point_desc}."]

    source = info.extra.get("base_image_source", "")
    runs_on = language(info.base_image)
    if overridden:
        out.append("Uses the base image you set under Advanced.")
    elif source == "fallback":
        # Something in the project couldn't be followed; the shell says what.
        out.append(f"Uses {runs_on}. Note: {info.extra.get('base_image_note', '')}.")
    elif runs_on:
        out.append(f"Uses {runs_on}" + (
            ", the version your project asks for." if source not in ("default", "")
            else "."))
    if info.deps_state == "missing":
        out.append("Before this can be published it needs a requirements.txt "
                   "listing the Python packages it uses. Create one where the app "
                   "already works, with:\n    pip freeze > requirements.txt")
    elif info.deps_state == "will-refresh-renv":
        out.append("Your code uses R packages that weren't there last time, so this "
                   "publish takes longer. The versions you already have don't change.")
    elif info.expect_slow_build:
        out.append("The first publish takes about twice as long, because its R "
                   "packages have to be worked out first. That happens only once.")

    if d.data_mode == "mount":
        if not d.data_dir:
            out.append("Your data is in a separate folder: choose which in step 2.")
        elif d.data_dir_empty:
            out.append(f"WARNING: the data folder you chose, {d.data_dir}, is empty, so "
                       "your dashboard would find no files. Copy your data there "
                       "first, or choose a different folder in step 2.")
        else:
            out.append(f"Its data stays in {d.data_dir}, and the dashboard reads it "
                       "from there.")
    else:
        out.append(f"Its data files are published with it ({_human_kb(info.app_kb)} "
                   "in all).")
        if info.too_big_to_bundle:
            out.append("WARNING: that's a lot to publish with the app. Consider a "
                       "storage volume instead (step 2).")
    return out
