#!/usr/bin/env python3
"""Publish without a screen: what the desktop app does, one command at a time.

For an AI assistant working over SSH (see AI_ASSISTANT.md), or anyone in a
terminal who doesn't want a publish tied to their connection.

    deploy/publish.py check PROJECT [options]    look only; changes nothing
    deploy/publish.py start PROJECT [options]    begin, and return at once
    deploy/publish.py wait [--seconds 50]        how it's going, or how it ended
    deploy/publish.py stop                       stop the one that's running

Everything it prints is one `key=value` per line; a key can repeat, for text of
several lines. Keys may be added, but not renamed.

Exit status: 0 done (for `wait`, published), 1 refused or failed, 2 wrong
usage, 10 still running.

It adds no logic of its own. The decisions, the record of a running publish
and the words for a failure are the app's (gui/backend.py, gui/progress.py),
so a publish begun here can be watched in the app, and the other way round.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "gui"))
import backend    # noqa: E402
import progress   # noqa: E402
import runner     # noqa: E402

STILL_RUNNING = 10


def say(key: str, text: str) -> None:
    """One line for each line of the text, so a value is never split."""
    for line in str(text).splitlines() or [""]:
        print(f"{key}={line}")


def read_live() -> progress.Live:
    try:
        dep = backend.deployment()
    except backend.BackendError:
        return progress.Live(state="unknown")
    return progress.Live(
        state=dep.state, health=dep.health, project_dir=dep.project_dir,
        data_dir=dep.data_dir, data_subdir=dep.data_subdir,
        data_missing=dep.data_missing, entry_file=dep.entry_file,
        deployed_at=dep.deployed_at, url=dep.url)


def look(args) -> tuple[progress.Draft, progress.Plan, progress.Live]:
    """What publishing this would do, judged exactly as the app judges it."""
    project = str(Path(args.project).expanduser().resolve())
    data_dir = str(Path(args.data_dir).expanduser().resolve()) if args.data_dir else ""
    if data_dir and not Path(data_dir).is_dir():
        raise backend.BackendError(f"There's no folder at {data_dir} for the data.")
    info = backend.inspect_project(
        project, framework=args.framework, base_image=args.base_image,
        entry_file=args.main_file, data_subdir=args.data_subdir, data_dir=data_dir)
    mode = ("mount" if data_dir else "bundle" if args.data_with_app
            else progress.default_data_mode(info))
    draft = progress.Draft(
        project_dir=project, info=info, data_mode=mode, data_dir=data_dir,
        data_subdir=args.data_subdir or info.data_subdir or "data",
        data_dir_empty=bool(data_dir) and backend.folder_is_empty(data_dir))
    live = read_live()
    return draft, progress.assess(draft, live), live


def replaced(plan: progress.Plan, live: progress.Live) -> str:
    """The dashboard this would take the place of, when it's another project."""
    if not plan.needs_confirm:
        return ""
    return progress.name_of(live) if live.project_dir else "unnamed"


def refusal(plan: progress.Plan, live: progress.Live) -> str:
    if not live.known:
        # The app greys its button until it can tell; so does this.
        return plan.publish_reason or ("Couldn't tell what's live on this server, so "
                                       "it isn't safe to publish. Try again shortly.")
    return "" if plan.publish_ready else plan.publish_reason


def why_not(draft: progress.Draft, plan: progress.Plan, live: progress.Live) -> str:
    """The refusal, without sending somebody to the app's numbered steps when an
    option here answers it."""
    why = refusal(plan, live)
    if why and live.known:
        if draft.info.needs_entry_choice:
            return "Several files could be the dashboard's main file."
        if not draft.info.deps_ok:
            return ("It has no requirements.txt, the list of packages it needs. Make "
                    "one from the environment where the dashboard works.")
        if draft.data_mode == "mount" and not draft.data_dir:
            return "It hasn't been told where the dashboard's data is."
        if draft.data_mode == "mount" and draft.data_dir_empty:
            return f"{draft.data_dir} is empty. Copy the data there first."
    return why


def advice_for(draft: progress.Draft, plan: progress.Plan) -> None:
    """The options that answer what's stopping it."""
    if draft.info.needs_entry_choice:
        for name in draft.info.candidates:
            say("main_file_choice", name)
        say("advice", "Ask which one is the dashboard, then add --main-file NAME.")
    elif draft.data_mode == "mount" and not draft.data_dir:
        say("advice", "Add --data-dir FOLDER for data kept on this server, or "
                      "--data-with-app to publish what's in the project folder.")


def cmd_check(args) -> int:
    draft, plan, live = look(args)
    why = why_not(draft, plan, live)
    say("ready", "no" if why else "yes")
    if why:
        say("reason", why)
        advice_for(draft, plan)
    say("framework", draft.info.framework)
    say("main_file", draft.info.entry_file or draft.info.entry_point_desc)
    for line in progress.summary(draft, bool(args.base_image)):
        say("summary", line)
    for note in draft.info.code_notes:
        say("code_note", note)
    data = plan.steps[progress.DATA]
    if data.level == progress.ATTENTION and not data.blocking:
        say("data_note", data.message)
    if draft.data_dir.startswith("/media/") and backend.on_system_disk(draft.data_dir):
        say("data_note", f"{draft.data_dir} is on the server's own disk: no storage "
                         "volume is attached there. It works, but the data is lost if "
                         "the server is deleted, and attaching a volume there hides it.")
    say("live_now", plan.live_line)
    if live.url and live.exists:
        say("url", live.url)
    say("replaces", replaced(plan, live))
    return 1 if why else 0


def cmd_start(args) -> int:
    draft, plan, live = look(args)
    why = why_not(draft, plan, live)
    if why:
        say("state", "refused")
        say("reason", why)
        advice_for(draft, plan)
        return 1
    other = replaced(plan, live)
    if other != args.replace:
        say("state", "refused")
        if other:
            say("reason", f"Another dashboard is here: {other}. Publishing would take "
                          "its place, and only its own folder could bring it back.")
            say("replaces", other)
            say("advice", f"Ask first. If the answer is yes, add --replace '{other}'.")
        else:
            say("reason", f"--replace {args.replace} was given, but this wouldn't "
                          "replace another project.")
            say("advice", "Run it again without --replace.")
        return 1
    mounting = draft.data_mode == "mount"
    try:
        run = backend.start_deploy(
            draft.project_dir, data_dir=draft.data_dir if mounting else "",
            data_subdir=args.data_subdir,
            bundle_data=not mounting and draft.info.has_data_dir,
            entry_file=args.main_file, framework=args.framework,
            base_image=args.base_image)
    except backend.AlreadyRunning as exc:
        say("state", "refused")
        say("reason", "A publish is already running, of "
                      f"{exc.handle.request.get('project_dir', 'another project')}.")
        say("advice", "Use `wait` to follow it. This one hasn't been started.")
        return 1
    say("state", "running")
    say("project", draft.project_dir)
    say("log", str(run.log_path))
    say("advice", "Use `wait` until it stops saying running.")
    return 0


def report(run: backend.RunHandle) -> int:
    """How it's going, or how it ended."""
    now, seen = time.time(), progress.read_run(run.progress_text())
    # In this order: one ending between the two is then read as ended.
    running = backend.is_live_run(run)
    code = run.exit_code()
    stopped = not running and code in progress.STOP_CODES
    state = ("running" if running else "published" if code == 0
             else "stopped" if stopped else "failed")
    say("state", state)
    say("project", run.request.get("project_dir", ""))
    say("log", str(run.log_path))
    if running:
        say("step", progress.headline(seen, now - run.started))
        return STILL_RUNNING
    live = read_live()
    if code == 0:
        say("took", progress.spoken((run.ended() or now) - run.started))
        say("url", live.url)
        say("note", "It answers. That doesn't show it's right: a dashboard with an "
                    "error in it answers too. Have somebody open it and look.")
        warning = progress.http_warning(live.url)
        if warning:
            say("https_note", warning)
            name = backend.own_name()
            if name:
                say("https_name", name)
        return 0
    if stopped:
        say("reason", "It was told to stop before it finished.")
        say("live_now", progress.assess(progress.Draft(), live).live_line)
        return 1
    shown = progress.failure(seen, code, live,
                             progress.last_lines(runner.read_tail(run.log_path)),
                             cut_off=code is None)
    say("reason", shown.title)
    say("visitors", shown.effect)
    say("detail", shown.excerpt)
    say("advice", shown.advice)
    if live.url and live.exists:
        say("url", live.url)
    return 1


def cmd_wait(args) -> int:
    run = backend.last_run()
    if run is None:
        say("state", "none")
        say("reason", "Nothing has been published from here or from the app.")
        return 1
    until = time.time() + args.seconds
    while time.time() < until and backend.is_live_run(run):
        time.sleep(1)
    return report(run)


def cmd_stop(_args) -> int:
    run = backend.find_running_build()
    if run is None:
        say("state", "none")
        say("reason", "Nothing is being published.")
        return 1
    backend.cancel(run)
    say("state", "stopped")
    say("live_now", progress.assess(progress.Draft(), read_live()).live_line)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="publish.py", allow_abbrev=False,
                                     description="Publish a dashboard on this server.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, about in (("check", cmd_check, "look at a project; changes nothing"),
                             ("start", cmd_start, "begin publishing, and return at once")):
        sub = commands.add_parser(name, help=about, allow_abbrev=False)
        sub.set_defaults(run=run)
        sub.add_argument("project", help="the project's folder on this server")
        sub.add_argument("--main-file", default="", help="when several could be the app")
        data = sub.add_mutually_exclusive_group()
        data.add_argument("--data-dir", default="",
                          help="a folder on this server its data stays in")
        data.add_argument("--data-with-app", action="store_true",
                          help="publish the data that's in the project folder")
        sub.add_argument("--data-subdir", default="",
                         help="what the code calls its data folder (default: data)")
        sub.add_argument("--framework", default="",
                         choices=["", *progress.FRAMEWORK_NAMES])
        sub.add_argument("--base-image", default="")
        sub.add_argument("--replace", default="", metavar="NAME",
                         help="agree to replace this other dashboard (only matters "
                              "to start)")
    sub = commands.add_parser("wait", help="how it's going, or how it ended",
                              allow_abbrev=False)
    sub.set_defaults(run=cmd_wait)
    sub.add_argument("--seconds", type=int, default=50, help="how long to wait at most")
    commands.add_parser("stop", help="stop the publish that's running",
                        allow_abbrev=False).set_defaults(run=cmd_stop)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except backend.BackendError as exc:
        say("state", "refused")
        say("reason", exc.full_text())
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
