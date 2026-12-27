"""The only module that builds shell commands.

This repo's design principle is that ``build_and_run.sh`` is the single
source of truth for how a deployment works. The GUI is a front end, not a
reimplementation. Keeping every ``subprocess`` invocation in this one file
makes that rule checkable by reading one file: if deployment logic ever
starts leaking into Python, it shows up here first.

Rules for anything added to this module:

* Never reimplement a decision the shell already makes. Ports, mount
  targets, framework detection and base-image selection all come back from
  ``--dry-run --porcelain``; do not hardcode them.
* Never parse human-readable output to decide control flow. Use exit codes,
  and the porcelain key/value stream.
* On failure, surface the script's own stderr verbatim. Its error messages
  are written for researchers and are better than anything reconstructed
  here, and this way they stay correct as the shell evolves.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

# Ubuntu 22.04 ships Python 3.10; nothing here may require newer syntax.

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BUILD_AND_RUN = REPO_ROOT / "deploy" / "build_and_run.sh"
RUN_DETACHED = REPO_ROOT / "deploy" / "gui" / "run_detached.sh"
MANAGE = REPO_ROOT / "deploy" / "manage.sh"
BOOTSTRAP = REPO_ROOT / "deploy" / "bootstrap.sh"
PASSWORD = REPO_ROOT / "deploy" / "password.sh"
DOMAIN_CHECK = REPO_ROOT / "deploy" / "lib" / "domain.sh"

LOG_DIR = Path.home() / "dashboard-deploy-logs"
STATE_DIR = Path.home() / ".local" / "state" / "dashboard-deploy"

# One instance = one app, so the container name is fixed rather than exposed
# in the UI. Matches build_and_run.sh's own default.
CONTAINER_NAME = "dashboard-app"


class BackendError(RuntimeError):
    """A shell command failed. ``stderr`` carries its verbatim output."""

    def __init__(self, message: str, stderr: str = "", returncode: int = 1) -> None:
        super().__init__(message)
        self.stderr = stderr.strip()
        self.returncode = returncode

    def full_text(self) -> str:
        """Message plus the script's own words, for display in a dialog."""
        if self.stderr:
            return f"{self}\n\n{self.stderr}"
        return str(self)


@dataclass
class ProjectInfo:
    """Parsed ``--dry-run --porcelain`` output.

    Field names mirror the porcelain keys exactly. Unknown keys are kept in
    ``extra`` so a newer shell adding a key doesn't break an older GUI.
    """

    project_dir: str = ""
    framework: str = ""
    entry_file: str = ""
    entry_point_desc: str = ""
    entry_state: str = ""
    entry_candidates: str = ""
    base_image: str = ""
    deps_state: str = ""
    uses_geospatial: bool = False
    has_data_dir: bool = False
    has_apt_txt: bool = False
    container_port: str = ""
    data_mount_target: str = ""
    data_subdir: str = ""
    app_folder_kb: str = ""
    data_subdir_kb: str = ""
    bundle_warn_kb: str = ""
    data_dir_refs: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def _kb(value: str) -> int:
        try:
            return int(value)
        except ValueError:
            return 0

    @property
    def app_kb(self) -> int:
        """Size of what publishing would copy into the image, in KB."""
        return self._kb(self.app_folder_kb)

    @property
    def data_kb(self) -> int:
        """Size of the project's own data folder (data_subdir), in KB."""
        return self._kb(self.data_subdir_kb)

    @property
    def reads_missing_data_dir(self) -> bool:
        """The code reads data_subdir/… but the project has no such folder.

        So publishing it as-is would start an app that can't find its files:
        that data has to be attached from somewhere else.
        """
        return not self.has_data_dir and self._kb(self.data_dir_refs) > 0

    @property
    def too_big_to_bundle(self) -> bool:
        """Whether the shell would warn about publishing this much inside the app."""
        limit = self._kb(self.bundle_warn_kb)
        return bool(limit) and self.app_kb > limit

    @property
    def candidates(self) -> list[str]:
        """Every file that could be the app's main file.

        Sent as numbered ``entry_candidate_N`` keys, because an R main file
        can be in a subfolder and its path then holds the "/" that the older
        ``entry_candidates`` value is split on. That split is the fallback for
        a shell from before the numbered keys existed.
        """
        numbered = [(int(k[len("entry_candidate_"):]), v)
                    for k, v in self.extra.items()
                    if k.startswith("entry_candidate_")
                    and k[len("entry_candidate_"):].isdigit()]
        if numbered:
            return [v for _, v in sorted(numbered) if v]
        return [c for c in self.entry_candidates.split("/") if c]

    @property
    def code_notes(self) -> list[str]:
        """The shell's advisory code-check notes, "file:line: message".

        Sent as numbered ``code_note_N`` keys (porcelain values are single
        lines), so they land in ``extra`` and are put back in order here.
        """
        notes = [(int(k[len("code_note_"):]), v) for k, v in self.extra.items()
                 if k.startswith("code_note_") and k[len("code_note_"):].isdigit()]
        return [v for _, v in sorted(notes)]

    @property
    def needs_entry_choice(self) -> bool:
        """Several files could be the app; a deploy refuses to guess."""
        return self.entry_state == "ambiguous"

    @property
    def deps_ok(self) -> bool:
        return self.deps_state != "missing"

    @property
    def expect_slow_build(self) -> bool:
        """R projects without a lockfile install their deps twice."""
        return self.deps_state in ("will-generate-renv", "will-refresh-renv")


_TRUTHY = {"1", "true", "yes"}


def _parse_porcelain(text: str) -> ProjectInfo:
    info = ProjectInfo()
    known = {f.name for f in info.__dataclass_fields__.values()} - {"extra"}
    bools = {"uses_geospatial", "has_data_dir", "has_apt_txt"}
    for line in text.splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key in known:
            setattr(info, key, value.lower() in _TRUTHY if key in bools else value)
        else:
            info.extra[key] = value
    return info


def _run(cmd: list[str], timeout: int = 120, text: str = "") -> subprocess.CompletedProcess[str]:
    """Run a short, synchronous command with stdout and stderr kept apart.

    Separate streams matter for porcelain: warnings (the geospatial base
    image note, the CRAN drift warning) go to stderr, and merging them would
    corrupt the key/value stream on stdout.

    ``text`` is what the command reads as its input, for a secret that mustn't
    be in its arguments, which every account on the server can see.
    """
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.PIPE if text else subprocess.DEVNULL,
            text=True,
            errors="replace",
        )
    except OSError as exc:
        raise BackendError(f"Could not run {Path(cmd[0]).name}.", str(exc)) from exc
    try:
        out, err = proc.communicate(text or None, timeout=timeout)
    except subprocess.TimeoutExpired:
        # Not subprocess.run(timeout=…): that kills the child and then waits
        # for it, and a child running as root can't be killed from here, so
        # it would wait for as long as the command cared to take.
        with contextlib.suppress(OSError):
            proc.kill()
        raise BackendError(
            f"That took longer than expected (over {_minutes(timeout)}), so it "
            "was given up on. The server may be very busy; try again in a few "
            "minutes.", returncode=124) from None
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def _minutes(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    return f"{seconds // 60} minutes"


def inspect_project(project_dir: str | os.PathLike[str],
                    framework: str = "",
                    container_port: str = "",
                    base_image: str = "",
                    entry_file: str = "",
                    data_subdir: str = "",
                    data_dir: str = "") -> ProjectInfo:
    """Ask the shell what it would do with this project. No side effects.

    ``--dry-run`` is guaranteed read-only: it never starts a container,
    never writes into the project directory, and reports a missing
    dependency file rather than failing on it. With ``data_dir``, the file
    names the code reads are looked for there too, as they'll be when it runs.
    """
    env_prefix: list[str] = []
    if framework:
        env_prefix += [f"FRAMEWORK={framework}"]
    if container_port:
        env_prefix += [f"CONTAINER_PORT={container_port}"]
    if base_image:
        env_prefix += [f"BASE_IMAGE={base_image}"]
    if entry_file:
        env_prefix += [f"ENTRY_FILE={entry_file}"]
    if data_subdir:
        env_prefix += [f"DATA_SUBDIR={data_subdir}"]
    if data_dir:
        env_prefix += [f"DATA_DIR={data_dir}"]

    cmd = ["env", *env_prefix, str(BUILD_AND_RUN),
           "--dry-run", "--porcelain", str(project_dir)]
    proc = _run(cmd)
    if proc.returncode != 0:
        raise BackendError(
            "This doesn't look like a supported dashboard project.",
            proc.stderr, proc.returncode)

    info = _parse_porcelain(proc.stdout)
    if not info.framework:
        raise BackendError(
            "Could not determine the project's framework.", proc.stderr)
    return info


@dataclass
class RunHandle:
    """A detached build: where its log is, and how to tell if it's done."""

    pid: int
    log_path: Path
    exit_path: Path
    # What was asked for (start_deploy's arguments), so a window opened while
    # this runs, or after it failed, shows the project being published rather
    # than the one that's live.
    request: dict = field(default_factory=dict)
    started: float = field(default_factory=time.time)
    # Whether a window has shown how it ended.
    seen: bool = False

    @property
    def progress_path(self) -> Path:
        """Where the deploy writes which step it's on (lib/progress.sh)."""
        return self.exit_path.with_suffix(".progress")

    def progress_text(self) -> str:
        """What it has written so far; a line half-written is left out."""
        try:
            text = self.progress_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return text[:text.rfind("\n") + 1]

    def ended(self) -> float:
        """When it finished, or 0 if that was never recorded."""
        try:
            return self.exit_path.stat().st_mtime
        except OSError:
            return 0

    def reap(self) -> None:
        """Clear the zombie left behind if this run was our own child.

        A killed process stays in the process table until its parent waits
        for it, and ``os.kill(pid, 0)`` succeeds on a zombie. Without this,
        a cancelled build looks alive forever and anything polling
        ``process_alive()`` never finishes. Raises nothing: a reattached run
        from an earlier GUI session isn't our child at all, which is fine.
        """
        try:
            os.waitpid(self.pid, os.WNOHANG)
        except (ChildProcessError, OSError):
            pass

    def process_alive(self) -> bool:
        """Whether the wrapper process still exists, ignoring the sentinel.

        Kept separate from is_running() because the two can disagree: a
        SIGKILLed wrapper is dead but never got to record an exit code, and
        callers waiting for that file need to notice.
        """
        self.reap()
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def is_running(self) -> bool:
        if self.exit_path.exists():
            return False
        return self.process_alive()

    def exit_code(self) -> int | None:
        """Exit status, or None while still running."""
        try:
            return int(self.exit_path.read_text().strip())
        except (FileNotFoundError, ValueError):
            return None


CURRENT_FILE = STATE_DIR / "current.json"


@contextlib.contextmanager
def _state_lock():
    """One window at a time may start a publish or change its record."""
    import fcntl
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE_DIR / "lock").open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _write_current(handle: RunHandle) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CURRENT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({
        "pid": handle.pid, "log": str(handle.log_path),
        "exit": str(handle.exit_path), "request": handle.request,
        "started": handle.started, "seen": handle.seen}))
    tmp.replace(CURRENT_FILE)


def _is_our_run(handle: RunHandle) -> bool:
    """Whether that process really is this publish.

    Process numbers start over at every boot, so after a server restart the
    recorded one soon belongs to something else, which looked like a publish
    that never ends. The exit file's name is on the wrapper's command line
    and is different for every run.
    """
    try:
        proc = _run(["ps", "-ww", "-p", str(handle.pid), "-o", "args="], timeout=10)
    except BackendError:
        return False
    return str(handle.exit_path) in proc.stdout


def last_run() -> RunHandle | None:
    """The most recent publish started from the app, running or not."""
    try:
        data = json.loads(CURRENT_FILE.read_text())
        return RunHandle(int(data["pid"]), Path(data["log"]), Path(data["exit"]),
                         dict(data.get("request") or {}),
                         float(data.get("started") or 0),
                         bool(data.get("seen")))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_live_run(handle: RunHandle | None) -> bool:
    """Whether this publish is still going."""
    return (handle is not None and not handle.exit_path.exists()
            and _is_our_run(handle))


def find_running_build() -> RunHandle | None:
    """Reattach to a build still running from a previous GUI session.

    The whole point of the detached model: a dropped remote-desktop session
    must not destroy a long build.
    """
    handle = last_run()
    return handle if is_live_run(handle) else None


def mark_seen(handle: RunHandle) -> None:
    """Record that a window has shown how this publish ended."""
    handle.seen = True
    with contextlib.suppress(OSError), _state_lock():
        current = last_run()
        # Another window may have started a newer one since.
        if current is not None and current.exit_path == handle.exit_path:
            _write_current(handle)


def start_deploy(project_dir: str | os.PathLike[str],
                 data_dir: str = "",
                 framework: str = "",
                 container_port: str = "",
                 base_image: str = "",
                 entry_file: str = "",
                 data_subdir: str = "",
                 bundle_data: bool = False) -> RunHandle:
    """Launch a deploy detached from this process, returning its log handle.

    ``data_dir`` must be supplied whenever the project has a ``data/``
    directory: the GUI has no TTY, so common.sh's interactive prompt cannot
    run and the script exits with an explanatory message instead.
    """
    request = {"project_dir": str(project_dir), "data_dir": str(data_dir),
               "framework": framework, "container_port": container_port,
               "base_image": base_image, "entry_file": entry_file,
               "data_subdir": data_subdir, "bundle_data": bundle_data}
    env = os.environ.copy()
    # Plain progress keeps the log free of ANSI cursor movement, so it stays
    # readable in a Tk text widget and greppable when a researcher sends it
    # to us for help.
    env["BUILDKIT_PROGRESS"] = "plain"
    if data_dir:
        env["DATA_DIR"] = str(data_dir)
    if framework:
        env["FRAMEWORK"] = framework
    if container_port:
        env["CONTAINER_PORT"] = container_port
    if base_image:
        env["BASE_IMAGE"] = base_image
    if entry_file:
        env["ENTRY_FILE"] = entry_file
    if data_subdir:
        env["DATA_SUBDIR"] = data_subdir
    if bundle_data:
        env["BUNDLE_DATA"] = "1"

    try:
        # Held from the check to the record, so two windows pressing Publish
        # together can't both start one.
        with _state_lock():
            running = find_running_build()
            if running is not None:
                raise AlreadyRunning(running)

            stamp = time.strftime("%Y%m%d-%H%M%S")
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            log_path = LOG_DIR / f"deploy-{stamp}.log"
            exit_path = STATE_DIR / f"deploy-{stamp}.exit"
            log_path.touch()      # a full disk shows itself here, in words
            env["DASHBOARD_PROGRESS_FILE"] = str(exit_path.with_suffix(".progress"))

            # start_new_session puts the build in its own process group, so a
            # cancel can signal the whole tree (build_and_run.sh *and* the
            # docker client) rather than orphaning children.
            proc = subprocess.Popen(
                [str(RUN_DETACHED), str(log_path), str(exit_path),
                 str(BUILD_AND_RUN), str(project_dir)],
                cwd=str(REPO_ROOT),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            handle = RunHandle(proc.pid, log_path, exit_path, request)
            # It's running either way; without the record it just can't be
            # picked up again by another window.
            with contextlib.suppress(OSError):
                _write_current(handle)
            return handle
    except OSError as exc:
        raise BackendError("Publishing couldn't start.", str(exc)) from exc


class AlreadyRunning(BackendError):
    """A publish is already under way, started from another window."""

    def __init__(self, handle: RunHandle) -> None:
        super().__init__("A publish is already running, started from another window.")
        self.handle = handle


def cancel(handle: RunHandle, grace_seconds: float = 5.0) -> None:
    """Stop a running build, giving it a chance to clean up first.

    SIGTERM reaches common.sh's EXIT/INT/TERM trap, which removes the temp
    build context — potentially several GB. SIGKILL would leave it behind.
    """
    try:
        pgid = os.getpgid(handle.pid)
    except ProcessLookupError:
        return

    try:
        os.killpg(pgid, 15)  # SIGTERM
    except ProcessLookupError:
        return
    deadline = time.time() + grace_seconds
    while time.time() < deadline:
        if not handle.is_running():
            handle.reap()
            return
        time.sleep(0.2)

    # Still going. `docker build` can outlive a SIGTERM, and bash defers a
    # trap until the foreground command it's waiting on returns, so the
    # wrapper may not have had the chance to record anything yet.
    try:
        os.killpg(pgid, 9)  # SIGKILL
    except ProcessLookupError:
        pass
    handle.reap()
    _stop_preflight_containers()


def _stop_preflight_containers() -> None:
    """Remove containers the build started but couldn't clean up itself.

    `docker run` is only a client. Killing it leaves the container running
    on the daemon, and `--rm` never fires because the container never
    exits — so a cancelled R Shiny build would otherwise leave an renv
    install consuming CPU on the instance indefinitely. Found and fixed by
    noticing three orphaned lockfile containers after cancellation tests.

    Named containers, so this removes exactly what the build created.
    """
    for suffix in ("lockgen", "uvgen"):
        subprocess.run(["docker", "rm", "-f", f"{CONTAINER_NAME}-{suffix}"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)


def log_app_error(text: str) -> Path | None:
    """Record an error in the app itself, for a help request to include."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / "app-errors.log"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}\n{text.rstrip()}\n")
        return path
    except OSError:
        return None


def container_status() -> dict[str, str]:
    """Current app state, via manage.sh. Empty dict if it isn't available."""
    return _porcelain("status", timeout=30)


def health() -> dict[str, str]:
    """Live diagnosis from ``manage.sh health --porcelain``.

    Distinct from ``container_status()``: that answers "is it up?", this
    answers "which layer is broken?" — the app, the nginx proxy in front of
    it, or neither. Once a proxy is involved those look identical from a
    browser and need different fixes, so the shell computes the verdict and
    the GUI only renders it.

    Empty dict when the command isn't available or fails, so callers can fall
    back to the simpler status display rather than showing an error.
    """
    # Longer than the other verbs: this runs several HTTP probes plus a
    # `docker stats` sample, and a wedged app makes each probe wait out its
    # own timeout rather than failing fast.
    return _porcelain("health", timeout=90)


# What each verdict from manage.sh means, in the words a researcher needs.
# Keyed by the shell's stable enum rather than by parsing its prose, the same
# rule the porcelain contract exists to enforce everywhere else.
HEALTH_HEADLINES = {
    "ok": "Everything is working.",
    "not-deployed": "Nothing is published yet.",
    "stopped": "Your dashboard is stopped.",
    "docker-down": "Docker, which runs your dashboard, isn't answering.",
    "data-missing": "The folder with your dashboard's data isn't there.",
    "crash-looping": "Your dashboard keeps stopping with an error.",
    "app-not-responding": "Your dashboard isn't answering.",
    "app-error": "Your dashboard is running, but every visit gets an error.",
    "too-busy": "Your dashboard is full.",
    "proxy-down": "The web server in front of your dashboard is down.",
    "proxy-cannot-reach-app": "The web server can't reach your dashboard.",
    "unhealthy": "Your dashboard is answering, but something is wrong with it.",
}


# What to do about each verdict, using what's in the window. The shell's own
# `detail` names terminal commands, which is right for a terminal; it's the
# fallback here for a verdict this table doesn't know yet.
HEALTH_ADVICE = {
    "docker-down": "Wait a minute, then press Check now. If it stays like this, "
                   "reboot the instance in Exosphere; a published dashboard "
                   "starts again by itself.",
    # The window fills in the folder and which of the two the button says.
    "data-missing": "It's looking for {folder}\nIts volume was probably "
                    "detached. Attach it again in Exosphere, wait a minute, "
                    "then press {button}. If the volume is already attached, "
                    "reboot the instance.",
    "crash-looping": "It starts, stops with an error, and is started again. "
                     "The error is under “What your app printed”, below. Once "
                     "it's fixed in your code, publish again.",
    "app-not-responding": "It may still be starting, which takes a few minutes "
                          "for a large app. If it stays like this, the reason is "
                          "probably under “What your app printed”, below.",
    "app-error": "The error is under “What your app printed”, below. Once it's "
                 "fixed in your code, publish again.",
    "too-busy": "It has as many visitors as it accepts at once, so new ones "
                "are turned away until some leave. Restarting it would "
                "disconnect everyone.",
    "proxy-down": "The dashboard itself is fine. Reboot the instance in "
                  "Exosphere, or run this in a terminal: "
                  "sudo systemctl restart nginx",
    "proxy-cannot-reach-app": "Press Restart. If that doesn't fix it, save a "
                              "report and send it for help.",
    "unhealthy": "It may be partly stuck. If it isn't working properly, press "
                 "Restart.",
}


def manage(action: str) -> str:
    """Run a manage.sh verb (restart/stop/logs). Returns its stdout."""
    proc = _run([str(MANAGE), action], timeout=120)
    if proc.returncode != 0:
        raise BackendError(f"Could not {action} the app.",
                           proc.stderr or proc.stdout, proc.returncode)
    return proc.stdout


def _porcelain(action: str, timeout: int) -> dict[str, str]:
    """Run a manage.sh verb in ``--porcelain`` mode and parse its key/values."""
    if not MANAGE.exists():
        return {}
    proc = _run([str(MANAGE), action, "--porcelain"], timeout=timeout)
    if proc.returncode != 0:
        return {}
    out: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        key, _, value = line.strip().partition("=")
        if key:
            out[key] = value
    return out


@dataclass
class Deployment:
    """Where the currently running dashboard came from.

    Read back from labels the deploy wrote onto the container itself, via
    ``manage.sh status``. The container is the source of truth on purpose: it
    describes what is *actually serving*, so it cannot disagree with reality
    the way a state file written by whichever tool did the deploy would — and
    a deploy done from a terminal shows up here exactly like one done from
    this application.

    Everything is empty for a container deployed before those labels existed,
    which is a fact to report rather than an error: the GUI simply restores
    nothing, exactly as it behaved before.
    """

    project_dir: str = ""
    project_dir_exists: bool = False
    data_dir: str = ""
    data_subdir: str = ""
    data_missing: str = ""     # the data folder, when it isn't there now
    framework: str = ""
    entry_file: str = ""
    deployed_at: str = ""
    state: str = "absent"
    health: str = "unknown"
    url: str = ""
    password: bool = False     # visitors are asked for the shared one

    @property
    def can_restore(self) -> bool:
        """Whether there is a project folder worth reopening the tabs on."""
        return bool(self.project_dir) and self.project_dir_exists


def deployment() -> Deployment:
    """Provenance of the running dashboard, or an empty Deployment.

    Raises BackendError when it couldn't be read at all. "Couldn't ask" must
    not come back looking like "nothing is published".
    """
    st = container_status()
    if not st:
        raise BackendError("Couldn't check what's published.")
    if st.get("state", "absent") == "absent":
        return Deployment(password=st.get("password") == "on")
    return Deployment(
        project_dir=st.get("project_dir", ""),
        project_dir_exists=st.get("project_dir_exists") == "1",
        data_dir=st.get("data_dir", ""),
        data_subdir=st.get("data_subdir", ""),
        data_missing=st.get("data_missing", ""),
        framework=st.get("framework", ""),
        entry_file=st.get("entry_file", ""),
        deployed_at=st.get("deployed_at", ""),
        state=st.get("state", "absent"),
        health=st.get("health", "unknown"),
        url=st.get("url", ""),
        password=st.get("password") == "on",
    )


def disk() -> dict[str, str]:
    """Free space and what Docker is using, via ``manage.sh disk``.

    The threshold in ``low_disk`` is the shell's, shared with bootstrap.sh —
    do not second-guess it here. Running out of disk mid-build is the failure
    a researcher is least equipped to recognise, because it surfaces as a
    compile error deep in a log rather than as anything about the disk.
    """
    return _porcelain("disk", timeout=45)


def cleanup() -> dict[str, str]:
    """Reclaim leftover build layers and the build cache.

    Safe by construction — see ``reclaim_disk_space()`` in lib/disk.sh for
    what is deliberately left alone (the dashboard's own image, the autoheal
    sidecar, and any stopped container). The generous timeout is because
    pruning a large build cache is disk-bound and genuinely slow on the small
    volumes these instances have.
    """
    if not MANAGE.exists():
        raise BackendError("The management script is not available here.")
    proc = _run([str(MANAGE), "cleanup", "--porcelain"], timeout=900)
    if proc.returncode != 0:
        raise BackendError("Could not free up space.",
                           proc.stderr or proc.stdout, proc.returncode)
    out: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        key, _, value = line.strip().partition("=")
        if key:
            out[key] = value
    return out


def save_report() -> Path:
    """Write a diagnostic report and return its path.

    One file to attach when asking for help, assembled by the shell from the
    same facts the GUI already shows. The alternative is asking someone on a
    remote desktop to run six commands and paste the output back, which in
    practice produces a photograph of part of one of them.
    """
    if not MANAGE.exists():
        raise BackendError("The management script is not available here.")
    proc = _run([str(MANAGE), "report"], timeout=300)
    path = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    if proc.returncode != 0 or not path:
        raise BackendError("Could not write the report.",
                           proc.stderr or proc.stdout, proc.returncode)
    return Path(path)


PROJECTS_DIR = Path.home() / "dashboard-projects"


def clone_repo(url: str, name: str = "") -> Path:
    """Clone a Git repository into ~/dashboard-projects/ and return its path.

    Refuses to overwrite an existing checkout rather than silently pulling
    or deleting — a researcher who clones twice usually means the second
    one to be a fresh copy, and quietly discarding local edits to the first
    would be the worst possible interpretation.
    """
    url = url.strip()
    if not url:
        raise BackendError("Enter the address of your repository first.")

    folder = name.strip() or url.rstrip("/").split("/")[-1]
    if folder.endswith(".git"):
        folder = folder[: -len(".git")]
    if not folder:
        raise BackendError("Could not work out a folder name from that address.")

    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    dest = PROJECTS_DIR / folder
    if dest.exists():
        raise BackendError(
            f"There's already a folder at {dest}.\n\n"
            "Rename or remove it first, or use 'Browse' to deploy what's "
            "already there.")

    try:
        proc = _run(["git", "clone", "--depth", "1", url, str(dest)], timeout=900)
    except BackendError:
        # Given up on part way: git was killed too abruptly to tidy up, and
        # the remains would block the next attempt.
        shutil.rmtree(dest, ignore_errors=True)
        raise
    if proc.returncode != 0:
        raise BackendError(
            "Could not download that repository.", proc.stderr, proc.returncode)
    return dest


def on_system_disk(path: str) -> bool:
    """Whether a folder is on the server's own disk rather than a volume. A
    folder in /media/volume/ with nothing attached there looks like one."""
    try:
        return os.stat(path).st_dev == os.stat("/").st_dev
    except OSError:
        return False


def folder_is_empty(path: str) -> bool:
    """Whether a directory holds no files at any depth.

    Cheap on purpose — stops at the first file rather than walking a
    dataset that may be very large.
    """
    try:
        for entry in Path(path).rglob("*"):
            if entry.is_file():
                return False
    except OSError:
        return False
    return True


def _is_zip_junk(name: str) -> bool:
    """Files macOS adds to every .zip it makes, which aren't the project's."""
    parts = name.split("/")
    return "__MACOSX" in parts or any(
        p == ".DS_Store" or p.startswith("._") for p in parts)


def extract_zip(zip_path: str | os.PathLike[str]) -> Path:
    """Unpack a .zip into ~/dashboard-projects/ and return the project root.

    If the archive holds a single top-level folder (GitHub's "Download ZIP"
    and most hand-made archives do) that folder becomes the project, under
    its own name; otherwise the project is named after the .zip.

    Unpacked in a scratch folder and moved into place at the end, so a
    failure part way leaves nothing behind to block the next attempt.
    """
    import tempfile
    import zipfile
    import zlib

    src = Path(zip_path).expanduser()
    if not src.is_file():
        raise BackendError(f"{src} is not a file." if str(zip_path).strip()
                           else "Choose a .zip file first.")

    scratch: Path | None = None
    try:
        with zipfile.ZipFile(src) as zf:
            members = [m for m in zf.infolist() if not _is_zip_junk(m.filename)]
            files = [m.filename for m in members if not m.is_dir()]
            if not files:
                raise BackendError(f"{src.name} has no files in it.")
            # Zip files can contain ../ paths, and this one comes from wherever
            # the researcher got it.
            for m in members:
                if m.filename.startswith("/") or ".." in m.filename.split("/"):
                    raise BackendError(
                        f"That archive contains an unsafe path ({m.filename}) "
                        "and was not extracted.")
            tops = {name.split("/", 1)[0] for name in files}
            wrapped = len(tops) == 1 and all("/" in name for name in files)
            folder = tops.pop() if wrapped else src.stem

            PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
            dest = PROJECTS_DIR / folder
            if dest.exists():
                raise BackendError(
                    f"There's already a folder at {dest}.\n\n"
                    "Rename or remove it first, or use 'Browse' to deploy it as-is.")
            need = sum(m.file_size for m in members)
            free = shutil.disk_usage(PROJECTS_DIR).free
            if need > free:
                raise BackendError(
                    f"There isn't enough room to unpack {src.name}: it needs "
                    f"{need / 1e9:.1f} GB and {free / 1e9:.1f} GB is free. "
                    "Tab 4 (Manage) has a button that frees up space.")

            # A folder inside the scratch one, because mkdtemp's own is
            # private to this account and the project shouldn't be.
            scratch = Path(tempfile.mkdtemp(prefix=".unpacking-", dir=PROJECTS_DIR))
            root = scratch / "files"
            root.mkdir()
            for member in members:
                zf.extract(member, root)
        (root / folder if wrapped else root).rename(dest)
        return dest
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise BackendError(
            f"{src.name} is damaged or isn't really a .zip file. Try making "
            "or downloading it again.") from None
    except NotImplementedError:
        raise BackendError(
            f"{src.name} uses a kind of compression that can't be unpacked "
            "here. Make it again as an ordinary .zip.") from None
    except RuntimeError as exc:
        if isinstance(exc, BackendError):
            raise
        # The only other RuntimeError zipfile raises: it's encrypted.
        raise BackendError(
            f"{src.name} is protected with a password. Make it again without "
            "one.") from None
    except OSError as exc:
        raise BackendError(f"Could not unpack {src.name}.", str(exc)) from exc
    finally:
        if scratch is not None:
            shutil.rmtree(scratch, ignore_errors=True)


def read_block_devices() -> tuple[str, str]:
    """Raw ``lsblk`` and ``findmnt`` JSON, for volumes.py to parse.

    Returns empty strings when the commands don't exist — which is the case
    on macOS, where the GUI is developed. Callers degrade to offering the
    home directory rather than failing.
    """
    lsblk_text = findmnt_text = ""
    if shutil.which("lsblk"):
        proc = _run(["lsblk", "-J", "-b", "-o",
                     "NAME,SIZE,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT"], timeout=20)
        if proc.returncode == 0:
            lsblk_text = proc.stdout
    if shutil.which("findmnt"):
        proc = _run(["findmnt", "-J", "-b", "-o",
                     "TARGET,SOURCE,FSTYPE,SIZE,USED,AVAIL"], timeout=20)
        if proc.returncode == 0:
            findmnt_text = proc.stdout
    return lsblk_text, findmnt_text


def public_ip() -> str:
    """This instance's public address, via common.sh's own lookup.

    Shelling out rather than reimplementing: a floating IP is NAT'd onto
    the instance, so the answer has to come from an external service, and
    common.sh already handles the fallbacks. Returns a placeholder string
    if it can't be determined.
    """
    common = REPO_ROOT / "deploy" / "lib" / "common.sh"
    proc = _run(["bash", "-c", f'source "{common}"; public_ip'], timeout=20)
    return proc.stdout.strip() if proc.returncode == 0 else "<instance-fixed-ip>"


def username() -> str:
    return os.environ.get("USER") or os.environ.get("LOGNAME") or "exouser"


def open_folder(path: str) -> None:
    """Show a folder in the desktop's file manager."""
    open_in_browser(path)


PERSIST_MOUNT = REPO_ROOT / "deploy" / "lib" / "persist_mount.sh"
# Preferred if the image installs it here: pkexec then runs a root-owned
# file rather than one inside a user-writable clone.
PERSIST_MOUNT_SYSTEM = Path("/usr/local/libexec/persist_mount.sh")


def _persist_mount_path() -> Path:
    return PERSIST_MOUNT_SYSTEM if PERSIST_MOUNT_SYSTEM.exists() else PERSIST_MOUNT


def mount_persistence(uuid: str, mountpoint: str) -> tuple[str, str]:
    """How this volume behaves at boot: (state, folder).

    State is "persisted", "exosphere" (Exosphere remounts it by itself),
    "elsewhere" (it remounts, but at the returned folder rather than this
    one), "not-persisted", or "" if unknown.

    Runs the unprivileged --check path so the GUI can display current state
    without provoking a password prompt merely to ask a question.
    """
    script = _persist_mount_path()
    if not script.exists() or not uuid:
        return "", ""
    proc = _run([str(script), "--check", uuid, mountpoint], timeout=20)
    if proc.returncode != 0:
        return "", ""
    facts = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
    return facts.get("status", ""), facts.get("where", "")


def _run_as_root(args: list[str], timeout: int,
                 text: str = "") -> subprocess.CompletedProcess[str]:
    """Run a root-only helper, asking for nothing the researcher can't give.

    Escalation order — passwordless sudo, then pkexec, then give up and let
    the caller show the command. Passwordless sudo first because that's how
    Jetstream2 sets up `exouser`: it works silently, while pkexec would ask
    for a password most researchers have never set. Deliberately never
    collects a password in a Tk entry and pipes it to `sudo -S`: that puts a
    credential in this process's memory for no benefit over pkexec's
    system-owned dialog, and teaches researchers to type their password into
    arbitrary windows.
    """
    if shutil.which("sudo") and _run(["sudo", "-n", "true"], timeout=15).returncode == 0:
        # `timeout` runs as root, so it can stop a root command that this
        # process can't. Ours is only the backstop.
        proc = _run(["sudo", "-n", "timeout", "--kill-after=30", str(timeout), *args],
                    timeout=timeout + 60, text=text)
        if proc.returncode in (124, 137):
            raise BackendError(
                f"That took longer than {_minutes(timeout)}, so it was stopped.",
                proc.stderr or proc.stdout, proc.returncode)
        return proc
    if shutil.which("pkexec"):
        return _run(["pkexec", *args], timeout=timeout, text=text)
    raise BackendError(
        "This step needs administrator rights, and neither passwordless sudo "
        "nor a password prompt is available here.\n\n"
        "Run this in a terminal instead:\n\n"
        f"  sudo {' '.join(args)}")


def persist_mount(uuid: str, mountpoint: str, fstype: str) -> str:
    """Add an /etc/fstab entry so a volume survives reboot."""
    script = _persist_mount_path()
    if not script.exists():
        raise BackendError(f"Helper script not found at {script}.")

    args = [str(script), uuid, mountpoint, fstype]
    proc = _run_as_root(args, timeout=180)

    if proc.returncode != 0:
        raise BackendError("Could not make the mount permanent.",
                           proc.stderr or proc.stdout, proc.returncode)
    return proc.stdout


LAST_DOMAIN_FILE = STATE_DIR / "last-domain"


def last_domain() -> str:
    """The domain name that last passed Check, or "" — a convenience only.

    So a researcher who checks a name, closes the app and comes back after
    their DNS has propagated doesn't have to retype it. Not the server's
    setting: that's SERVER_NAME in deploy.env, written only once HTTPS works.
    """
    try:
        return LAST_DOMAIN_FILE.read_text().strip()
    except OSError:
        return ""


def remember_domain(name: str) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        LAST_DOMAIN_FILE.write_text(name.strip() + "\n")
    except OSError:
        pass


def check_domain(name: str) -> dict[str, str]:
    """Whether a domain name points at this server, from domain.sh --porcelain.

    Read-only and unprivileged, so the app can check as often as it likes
    before anything is changed. Keys: domain, domain_ok ("1"/"0"), reason
    (an enum: ok, empty, invalid_name, is_ip, not_resolving,
    points_elsewhere, ipv6_elsewhere, public_ip_unknown), resolves_to, public_ip.
    """
    proc = _run(["bash", str(DOMAIN_CHECK), "--porcelain", name.strip()], timeout=30)
    out: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        key, _, value = line.strip().partition("=")
        if key:
            out[key] = value
    if "reason" not in out:
        raise BackendError("Couldn't check the domain name.",
                           proc.stderr or proc.stdout, proc.returncode)
    return out


def own_name() -> str:
    """The name Jetstream2 gave this server, when it points here, or "".

    Every Jetstream2 server has one, so HTTPS doesn't need a domain of one's
    own. Never raises: it's an offer, not something anyone asked for.
    """
    try:
        proc = _run(["bash", str(DOMAIN_CHECK), "--porcelain", "--own"], timeout=30)
    except BackendError:
        return ""
    facts = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
    return facts.get("domain", "") if facts.get("domain_ok") == "1" else ""


# certbot's own diagnostic lines: which name, what kind of failure, and Let's
# Encrypt's explanation. Matched rather than taking the last N lines, because
# what surrounds them is package-installer and progress noise.
_CERTBOT_DETAIL_PREFIXES = ("Domain:", "Type:", "Detail:", "Hint:", "Certbot failed",
                            "An unexpected error", "Error", "Challenge failed",
                            "Some challenges have failed")


def _save_bootstrap_log(proc: subprocess.CompletedProcess[str], what: str) -> Path | None:
    """Keep a bootstrap run's full output in ~/dashboard-deploy-logs/.

    The dialog shows only what matters; this is everything, for when that
    isn't enough or someone needs to send it for help.
    """
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"{what}-{time.strftime('%Y%m%d-%H%M%S')}.log"
        path.write_text(f"exit status {proc.returncode}\n\n--- output ---\n{proc.stdout}"
                        f"\n--- errors ---\n{proc.stderr}\n")
        return path
    except OSError:
        return None


def _bootstrap_failure(proc: subprocess.CompletedProcess[str], what: str) -> str:
    """What to show when a bootstrap run fails, short enough for a dialog.

    bootstrap's own explanation (its FAILED message, on stderr) first, then
    certbot's diagnostic lines, then where the full output was saved. A plain
    tail of the output didn't work: package-installer noise pushed the actual
    reason off the bottom of the dialog.
    """
    lines = [line.strip() for line in (proc.stdout + "\n" + proc.stderr).splitlines()]
    failed = proc.stderr.strip()
    if "FAILED" in failed:
        failed = failed[failed.index("FAILED"):]
    failed = "\n".join(failed.splitlines()[:12])
    details: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith(_CERTBOT_DETAIL_PREFIXES) and line not in details:
            details.append(line)
            # certbot puts the actual reason on the line after this one
            # ("An unexpected error occurred:" / "Order's status ... invalid").
            if line.endswith(":") and i + 1 < len(lines) and lines[i + 1] \
                    and lines[i + 1] not in details:
                details.append(lines[i + 1])
    parts = [failed] if failed else []
    if details:
        parts.append("Let's Encrypt / certbot said:\n" + "\n".join(details[:10]))
    log = _save_bootstrap_log(proc, what)
    if log:
        parts.append(f"The full output is in {log}")
    return "\n\n".join(parts) or "No explanation was printed."


def set_domain(name: str) -> str:
    """Serve the dashboard over HTTPS under `name` (bootstrap --set-domain).

    bootstrap gets the certificate before changing any setting, so a failure
    leaves the dashboard exactly as it was; its own message, shown verbatim,
    says why. Restarts nginx on success (a couple of seconds). --yes because
    there is no terminal to answer bootstrap's port-80 question, which can't
    arise on an instance already behind nginx anyway.
    """
    proc = _run_as_root([str(BOOTSTRAP), "--yes", "--set-domain", name.strip()],
                        timeout=900)
    if proc.returncode != 0:
        raise BackendError("HTTPS wasn't set up.", _bootstrap_failure(proc, "https-setup"),
                           proc.returncode)
    return proc.stdout


def clear_domain() -> str:
    """Go back to http://<IP>/ (bootstrap --clear-domain)."""
    proc = _run_as_root([str(BOOTSTRAP), "--yes", "--clear-domain"], timeout=900)
    if proc.returncode != 0:
        raise BackendError("Couldn't stop using the domain name.",
                           _bootstrap_failure(proc, "https-clear"), proc.returncode)
    return proc.stdout


def set_password(password: str) -> None:
    """Ask visitors for this password (password.sh --set). "" stops asking.

    Restarts nginx, so whoever has the dashboard open is disconnected for a
    moment. A failure leaves everything as it was.
    """
    proc = _run_as_root([str(PASSWORD), "--set" if password else "--off"], timeout=90,
                        text=f"{password}\n" if password else "")
    if proc.returncode != 0:
        raise BackendError("The password wasn't changed.",
                           (proc.stderr or proc.stdout).strip().removeprefix("FAILED "),
                           proc.returncode)


def fstab_preview(uuid: str, mountpoint: str, fstype: str) -> str:
    """Exactly what would be added, to show before anything is changed."""
    opts = "defaults,nofail,x-systemd.device-timeout=10s"
    return f"UUID={uuid}\t{mountpoint}\t{fstype}\t{opts}\t0\t2"


def docker_available() -> tuple[bool, str]:
    """Whether Docker is usable by this user, and why not if it isn't."""
    if shutil.which("docker") is None:
        return False, "Docker is not installed on this machine."
    try:
        proc = _run(["docker", "info"], timeout=30)
    except BackendError as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr.strip() or
                       "Docker is installed but not responding.")
    return True, ""


def open_in_browser(url: str) -> None:
    """Open a URL in the desktop's browser.

    xdg-open rather than Python's webbrowser module: on a bare remote
    desktop the module's heuristics can pick a browser that isn't installed,
    while xdg-open honours the desktop environment's own association.
    """
    if not shutil.which("xdg-open"):  # macOS, for development
        subprocess.Popen(["open", url],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if url.startswith(("http://", "https://")) and not _has_web_handler():
        # With no registered browser, xdg-open doesn't fail — it hands the
        # address to whatever it can find, which on the Jetstream2 desktop
        # was a text editor. Launch a browser by name instead.
        for browser in ("firefox", "x-www-browser", "sensible-browser"):
            if shutil.which(browser):
                subprocess.Popen([browser, url], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return
    subprocess.Popen(["xdg-open", url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _has_web_handler() -> bool:
    """Whether the desktop has a default application for web links."""
    try:
        out = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/http"],
                             capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(out.stdout.strip())
