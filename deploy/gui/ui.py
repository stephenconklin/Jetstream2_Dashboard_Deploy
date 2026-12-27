"""The window: four tabs that read as a linear workflow.

    1. Your app  →  2. Your data  →  3. Publish  →  4. Manage

No shell commands are constructed here; everything goes through backend.py.
Wording throughout assumes a researcher who has never used Docker and may
never have opened a terminal, so error text explains consequences rather
than naming mechanisms.
"""

from __future__ import annotations

import os
import queue
import threading
import time
import tkinter as tk
import traceback
from dataclasses import dataclass, field
from tkinter import filedialog, font as tkfont, messagebox, ttk

import backend
import progress
import runner
import transfer
import volumes

PAD = 10

# Secondary text: hints, examples, captions. Dark enough to read on Azure
# light's white, clearly quieter than body text.
MUTED_FG = "#5c5c5c"

# One colour per progress level (see progress.py). Always shown with the
# level's symbol and a sentence, never alone, so nothing depends on telling
# the colours apart. Each is dark enough to read as text on white.
LEVEL_COLOURS = {
    progress.TODO: "#757575",
    progress.ATTENTION: "#a15c00",
    progress.WORKING: "#1565c0",
    progress.DONE: "#2e7d32",
    progress.FAILED: "#c62828",
}


# Name -> (the named Tk font it's made from, size, weight).
FONTS = {
    "DashTitle": ("TkDefaultFont", 13, "bold"),
    "DashLive": ("TkDefaultFont", 11, "bold"),
    "DashBold": ("TkDefaultFont", 10, "bold"),
    "DashCode": ("TkFixedFont", 10, "normal"),
    "DashOutput": ("TkFixedFont", 9, "normal"),
}
_fonts: list = []        # Tk drops a font once nothing refers to it


def _init_fonts() -> None:
    """Make FONTS. A tuple such as ("TkFixedFont", 9) won't do: there the name
    is taken for a family's, which it isn't, and on Linux the size, the weight
    and the fixed width were all quietly dropped."""
    for name, (base, size, weight) in FONTS.items():
        made = tkfont.Font(name=name, exists=name in tkfont.names())
        made.configure(**{**tkfont.nametofont(base).actual(),
                          "size": size, "weight": weight})
        _fonts.append(made)


def _init_styles() -> None:
    """Name the few appearance variants this window uses.

    Everything here exists because an inline ``foreground=``/``font=`` option
    on a widget overrides the active theme outright — so hardcoding them is
    the one thing in this file that a theme change cannot reach. Naming them
    instead keeps the whole window's appearance settable from one place.

    Deliberately does not set colours the theme already handles. Called once
    from MainWindow, which is the only funnel every widget is built through.
    """
    _init_fonts()
    style = ttk.Style()
    # _apply_theme's "*font" option reaches a ttk label's own -font, which
    # beats its style's, so no style could make one bold. Leave it to the style.
    style.master.option_add("*TLabel.font", "")
    style.configure("Muted.TLabel", foreground=MUTED_FG)
    style.configure("Title.TLabel", font="DashTitle")
    for level, colour in LEVEL_COLOURS.items():
        style.configure(f"{level}.Status.TLabel", foreground=colour)
        style.configure(f"{level}.Title.TLabel", foreground=colour,
                        font="DashTitle")
    style.configure("Live.TLabel", font="DashLive")
    style.configure("Bold.TLabel", font="DashBold")


def _roomy_chooser(widget) -> None:
    """Make the file chooser about to open show what people are looking for.

    Tk's own chooser on Linux opens small and lists hidden folders first, so
    in a home folder the .zip someone has just dragged across is off the
    right-hand edge. Its hidden-files switch and window name are Tk internals
    (tkfbox.tcl), hence the guards: without them it's only less convenient.
    """
    call = widget.tk.call
    try:
        # The namespace exists only once the chooser has been loaded, and a
        # wrong option is the usual way to load it without opening it.
        call("tk_getOpenFile", "-foobarbaz")
    except tk.TclError:
        pass
    try:
        call("set", "::tk::dialog::file::showHiddenBtn", "1")
        call("set", "::tk::dialog::file::showHiddenVar", "0")
    except tk.TclError:
        return

    def enlarge() -> None:
        for name in (".__tk_filedialog", ".__tk_choosedir"):
            try:
                if int(call("winfo", "ismapped", name)):
                    call("wm", "geometry", name, "680x400")
            except tk.TclError:
                pass

    widget.after(100, enlarge)


def in_background(widget, work, done) -> None:
    """Run ``work()`` off the UI thread, then ``done(result, error)`` on it.

    For anything that runs a command or walks a folder: done inline, it stops
    the window repainting, which on a remote desktop is indistinguishable
    from a crash. ``error`` is a BackendError ready to show, or None.
    """
    box: queue.Queue[tuple] = queue.Queue()

    def run() -> None:
        try:
            box.put((work(), None))
        except backend.BackendError as exc:
            box.put((None, exc))
        except Exception as exc:      # never let a worker thread die silently
            backend.log_app_error(traceback.format_exc())
            box.put((None, backend.BackendError(
                "Something unexpected went wrong.",
                f"{type(exc).__name__}: {exc}")))

    def drain() -> None:
        try:
            result, error = box.get_nowait()
        except queue.Empty:
            widget.after(100, drain)
            return
        done(result, error)

    threading.Thread(target=run, daemon=True).start()
    widget.after(50, drain)


@dataclass
class Shared:
    """State the tabs pass between each other."""

    project_dir: str = ""
    # The main file the researcher picked by hand, or "" to let the shell's
    # detection decide. Passed to both the dry-run and the deploy, so the
    # two can never disagree about which file is the app.
    entry_file: str = ""
    # Where the data comes from: "bundle" (published inside the app with the
    # code), "mount" (data_dir, mounted at run time), or "" until the data
    # tab has picked a default for the current project.
    data_mode: str = ""
    # The folder name the app's code reads data from; data_dir is mounted
    # there. Also passed to every dry-run, since it decides has_data_dir.
    data_subdir: str = "data"
    data_dir: str = ""
    # Where a new project's data starts out pointing: the one attached
    # storage volume, or "" when there's none or a choice between several.
    default_data_dir: str = ""
    # Whether data_dir has no files in it. Worked out once per change.
    data_dir_empty: bool = False
    # The framework the researcher named by hand, or "" to detect it. Like
    # entry_file, it goes to every dry-run as well as to the deploy.
    framework: str = ""
    # Whether the researcher has picked a project in this window, after which
    # nothing that finishes late may put a different one in its place.
    chose: bool = False
    # The project is being looked at (a dry-run is out).
    checking: bool = False
    look: int = 0
    info: backend.ProjectInfo | None = None
    # What's actually serving (refreshed by MainWindow's poll), and the state
    # of a publish started from this window: "", building, done or failed.
    live: progress.Live = field(
        default_factory=lambda: progress.Live(state="checking"))
    build: str = ""
    # The folder that publish was of. What's said about it goes away once a
    # different project is chosen.
    build_project: str = ""
    # Every visual cue reads from this. Recomputed *before* any listener
    # runs, so no listener can see a plan that's one change out of date.
    plan: progress.Plan = field(default_factory=progress.Plan)
    listeners: list = field(default_factory=list)

    def changed(self) -> None:
        if self.info is not None and not self.data_mode:
            self.data_mode = progress.default_data_mode(self.info)
        self.data_dir_empty = (self.data_mode == "mount" and bool(self.data_dir)
                               and backend.folder_is_empty(self.data_dir))
        if (self.build in ("done", "failed") and self.project_dir
                and self.project_dir != self.build_project):
            self.build = ""
        self.plan = progress.assess(self.draft(), self.live, self.build)
        for fn in self.listeners:
            fn()

    def draft(self) -> progress.Draft:
        return progress.Draft(
            project_dir=self.project_dir, info=self.info,
            data_mode=self.data_mode, data_dir=self.data_dir,
            data_subdir=self.data_subdir, data_dir_empty=self.data_dir_empty,
            checking=self.checking)

    def look_at(self, widget, done, path: str, entry_file: str = "",
                data_subdir: str = "", framework: str = "",
                data_dir: str = "", passive: bool = False) -> None:
        """Ask the shell about a project, then call ``done(info, error)``.

        Only the latest question is answered: a slow reply about a project
        that has since been changed is dropped. ``passive`` is a re-check
        nobody asked for, which doesn't hold up publishing. ``done`` must end
        by calling changed().
        """
        self.look += 1
        mine = self.look
        if not passive:
            self.checking = True
            self.changed()

        def finish(info, error) -> None:
            if mine != self.look:
                return
            self.checking = False
            done(info, error)

        in_background(widget, lambda: backend.inspect_project(
            path, entry_file=entry_file, data_subdir=data_subdir,
            framework=framework, data_dir=data_dir), finish)


def _epoch(stamp: str) -> float:
    """The deploy label's UTC timestamp as seconds, or 0 if it isn't one."""
    # calendar.timegm, not time.mktime minus time.timezone: the latter uses
    # the zone's standard offset and so lands an hour out for half the year,
    # which makes "published at" disagree with the clock the researcher
    # pressed the button by.
    import calendar
    try:
        return calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, OverflowError):
        return 0


def _friendly_time(stamp: str) -> str:
    """Render the deploy label's UTC timestamp in the instance's local time.

    Falls back to the raw string rather than guessing: the label is written by
    the shell, and a value this can't parse is more useful shown verbatim than
    silently dropped.
    """
    when = _epoch(stamp)
    if not when:
        return stamp
    return time.strftime("%d %b %Y at %H:%M", time.localtime(when))


class WrapLabel(ttk.Label):
    """A paragraph that wraps to the width its container actually has.

    A fixed ``wraplength`` is in pixels, so the same paragraph that fills a
    small window bunches up in the left half of a large one (or of a remote
    desktop with a bigger font). This re-wraps whenever the container is
    resized. Only for labels that span their container's full width — a
    label sharing its row with a button would wrap underneath it.
    """

    # Room for the frame's own padding and, in a status line, the colour strip.
    RESERVE = 2 * PAD + 12

    def __init__(self, master=None, **kw) -> None:
        super().__init__(master, **kw)
        master.bind("<Configure>", self._fit, add="+")

    def _fit(self, event) -> None:
        # The route panel rebuilds its labels, so a binding can outlive the
        # label it was made for.
        if not self.winfo_exists():
            return
        width = event.width - self.RESERVE
        if width > 200:
            self.configure(wraplength=width)


class StatusLine(ttk.Frame):
    """One sentence with a coloured edge: where a step stands, in words."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.columnconfigure(1, weight=1)
        self.strip = tk.Frame(self, width=5, bg=LEVEL_COLOURS[progress.TODO])
        self.strip.grid(row=0, column=0, sticky="ns", padx=(0, PAD))
        self.text = tk.StringVar()
        self.label = WrapLabel(self, textvariable=self.text, wraplength=640,
                               justify="left", style="todo.Status.TLabel")
        self.label.grid(row=0, column=1, sticky="w", pady=4)

    def show(self, step: progress.Step) -> None:
        self.strip.configure(bg=LEVEL_COLOURS[step.level])
        self.label.configure(style=f"{step.level}.Status.TLabel")
        self.text.set(f"{step.symbol}  {step.message}")


class Fold(ttk.Frame):
    """A section that starts closed: one line to press, contents in ``.body``.

    For what's needed occasionally. ``on_open`` is called each time it opens.
    ``grows``: its row takes up the tab's spare height, but only while open.
    """

    def __init__(self, parent, title: str, on_open=None, grows: bool = False) -> None:
        super().__init__(parent)
        self._grows = grows
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.is_open = False
        self._title = title
        self._on_open = on_open
        self.toggle_btn = ttk.Button(self, style="Toolbutton", command=self.toggle)
        self.toggle_btn.grid(row=0, column=0, sticky="w")
        self.body = ttk.Frame(self, padding=(PAD, 4, 0, PAD))
        self.body.columnconfigure(0, weight=1)
        self.set_title(title)

    def set_title(self, title: str) -> None:
        self._title = title
        self.toggle_btn.configure(text=f"{'▾' if self.is_open else '▸'}  {title}")

    def toggle(self) -> None:
        self.show(not self.is_open)

    def show(self, is_open: bool) -> None:
        if is_open == self.is_open:
            return
        self.is_open = is_open
        self.set_title(self._title)
        if self._grows:
            self.master.rowconfigure(self.grid_info()["row"], weight=int(is_open))
        if is_open:
            self.body.grid(row=1, column=0, sticky="nsew")
            if self._on_open is not None:
                self._on_open()
        else:
            self.body.grid_remove()
        _refit(self)


def _refit(widget) -> None:
    """Tell the scrolling page around ``widget`` that it needs more room, or
    less. A page made to fill the window has a height of its own, so Tk
    doesn't report a change in what its contents would like."""
    while widget is not None and not isinstance(widget, ScrollableFrame):
        widget = widget.master
    if widget is not None:
        widget.after_idle(widget.refit)


def ask(widget, title: str, text: str, yes: str, no: str = "Cancel") -> bool:
    """A question whose buttons say what they do ("Replace it", not "Yes").

    Closing the window or pressing Escape is ``no``. The buttons don't take
    the Return key until one is reached with Tab, so nothing is agreed to by
    a key pressed a moment too late.
    """
    top = widget.winfo_toplevel()
    window = tk.Toplevel(top)
    window.withdraw()
    window.title(title)
    window.transient(top)
    window.resizable(False, False)
    answer = [False]

    def close(value: bool) -> None:
        answer[0] = value
        window.destroy()

    frame = ttk.Frame(window, padding=2 * PAD)
    frame.grid(sticky="nsew")
    ttk.Label(frame, text=title, style="Title.TLabel", wraplength=460,
              justify="left").grid(row=0, column=0, sticky="w")
    ttk.Label(frame, text=text, wraplength=460, justify="left").grid(
        row=1, column=0, sticky="w", pady=(PAD, 2 * PAD))
    buttons = ttk.Frame(frame)
    buttons.grid(row=2, column=0, sticky="e")
    ttk.Button(buttons, text=no, command=lambda: close(False)).grid(row=0, column=0)
    accept = ttk.Button(buttons, text=yes, style="Accent.TButton",
                        command=lambda: close(True))
    accept.grid(row=0, column=1, padx=(PAD, 0))
    accept.bind("<Return>", lambda _e: close(True))
    window.bind("<Escape>", lambda _e: close(False))
    window.protocol("WM_DELETE_WINDOW", lambda: close(False))
    window.update_idletasks()
    x = top.winfo_rootx() + (top.winfo_width() - window.winfo_reqwidth()) // 2
    y = top.winfo_rooty() + (top.winfo_height() - window.winfo_reqheight()) // 3
    window.geometry(f"+{max(0, x)}+{max(0, y)}")
    window.deiconify()
    window.wait_visibility()
    window.grab_set()
    window.focus_set()
    top.wait_window(window)
    return answer[0]


class CopyButton(ttk.Button):
    """Copies the dashboard's address, and says so."""

    def __init__(self, parent, address) -> None:
        super().__init__(parent, text="Copy link", width=9, command=self._copy)
        self._address = address

    def _copy(self) -> None:
        if self._address():
            self.clipboard_clear()
            self.clipboard_append(self._address())
            self.configure(text="Copied")
            self.after(2000, lambda: self.configure(text="Copy link"))


def _fill_text(widget: tk.Text, text: str) -> None:
    """Replace what a read-only Text shows, and go to its end."""
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.see("end")
    widget.configure(state="disabled")


def _save_report(tab, button) -> None:
    """Write the diagnostic report and show where it went."""
    def done(path, error) -> None:
        if error is not None:
            messagebox.showerror("That didn't work", error.full_text())
        elif ask(tab, "Report saved",
                 f"Saved to:\n{path}\n\nAttach this file to an email when asking "
                 "for help. It has your dashboard's status, its recent output, how "
                 "the last publish went, and how much space is left.",
                 "Open the folder", "Close"):
            backend.open_folder(str(path.parent))

    _with_button(tab, button, "Saving…", backend.save_report, done)


def _with_button(tab, button, busy_text: str, work, done) -> None:
    """Run something slow for a button, which says so until it's done."""
    text = button.cget("text")
    button.configure(state="disabled", text=busy_text)

    def finish(result, error) -> None:
        button.configure(state="normal", text=text)
        done(result, error)

    in_background(tab, work, finish)


def _set_subtree_enabled(widget, enabled: bool) -> None:
    """Grey out (or restore) everything inside a frame.

    Text widgets are skipped: every one in this window is a read-only
    display that is kept disabled permanently, and re-enabling it here would
    make it editable.
    """
    for child in widget.winfo_children():
        if isinstance(child, tk.Text):
            continue
        if isinstance(child, ttk.Widget):
            try:
                child.state(["!disabled"] if enabled else ["disabled"])
            except tk.TclError:
                pass
        elif isinstance(child, tk.Listbox):
            child.configure(state="normal" if enabled else "disabled")
        _set_subtree_enabled(child, enabled)


def _has_code_files(path: str) -> bool:
    """Whether a folder has an .R, .Rmd or .py file to choose from, at the top
    or one folder down (where an R app may keep its main file, e.g. app/app.R)."""
    from pathlib import Path
    kinds = (".R", ".r", ".Rmd", ".rmd", ".py")
    try:
        for p in Path(path).iterdir():
            if p.is_file() and p.suffix in kinds:
                return True
            if p.is_dir() and not p.name.startswith(".") and any(
                    c.is_file() and c.suffix in kinds
                    for c in p.iterdir()):
                return True
    except OSError:
        return False
    return False


def _selectable_text(parent, content: str, height: int = 2) -> tk.Text:
    """A read-only Text the user can still select and copy from.

    Not a Label: researchers need to copy the rsync command out, and Tk
    loses clipboard ownership when the app exits, so a copy button alone
    isn't dependable. Selectable text always works.
    """
    widget = tk.Text(parent, height=height, wrap="word", font="DashCode",
                     relief="solid", borderwidth=1)
    widget.insert("1.0", content)
    widget.configure(state="disabled")
    return widget


class ScrollableFrame(ttk.Frame):
    """A frame whose contents may be taller than the window.

    Needed because widget heights depend on the desktop's font size, which
    varies a lot between a developer's laptop and a remote desktop session.
    A tab that fits comfortably at one font size silently clips its bottom
    widgets at another — and a clipped widget looks like a broken feature,
    not a layout problem, because the button is visible and the output it
    writes is not.

    Put children into ``.body``.

    ``fill_height`` is for tabs whose layout stretches a pane (a log) to use
    spare height. A plain canvas gives its contents only their natural height,
    which would freeze that pane at its minimum; with ``fill_height`` the
    contents are made at least as tall as the viewport, so they stretch when
    the window has room and scroll when it doesn't. Tabs 3 and 4 relied on a
    window minimum size instead until a researcher's screen was shorter than
    it and the bottom of the Manage tab became unreachable.
    """

    def __init__(self, parent, fill_height: bool = False, padding=PAD) -> None:
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._fill_height = fill_height
        self._viewport_height = 0

        self._canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._bar = ttk.Scrollbar(self, orient="vertical",
                                  command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._on_scroll_set)

        self.body = ttk.Frame(self._canvas, padding=padding)
        self._window = self._canvas.create_window((0, 0), window=self.body,
                                                  anchor="nw")

        self.body.bind("<Configure>", self._on_body_resize)
        self._canvas.bind("<Configure>", self._on_canvas_resize)
        # Wheel bindings are per-widget in Tk, and differ by platform:
        # X11 sends Button-4/5, macOS and Windows send MouseWheel.
        for seq, delta in (("<Button-4>", -1), ("<Button-5>", 1)):
            self._canvas.bind_all(seq, self._make_wheel(delta), add="+")
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _on_body_resize(self, _event=None) -> None:
        self._fit_height()
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resize(self, event) -> None:
        # Keep the inner frame as wide as the viewport so wraplength and
        # sticky="ew" behave as they would without the canvas.
        self._canvas.itemconfigure(self._window, width=event.width)
        self._viewport_height = event.height
        self._fit_height()

    def refit(self) -> None:
        if self.winfo_exists():
            self.update_idletasks()
            self._fit_height()

    def _fit_height(self) -> None:
        # The body's *requested* height is what its contents need; giving it
        # more than that lets a weighted row absorb the rest. Setting the
        # height doesn't change the request, so this can't feed back on itself.
        if self._fill_height and self._viewport_height:
            height = max(self.body.winfo_reqheight(), self._viewport_height)
            self._canvas.itemconfigure(self._window, height=height)
            self._canvas.configure(scrollregion=(0, 0, 0, height))

    def _on_scroll_set(self, first: str, last: str) -> None:
        # Only show the scrollbar when it's actually needed, so the common
        # case looks like an ordinary tab.
        if float(first) <= 0.0 and float(last) >= 1.0:
            self._bar.grid_remove()
        else:
            self._bar.grid(row=0, column=1, sticky="ns")
        self._bar.set(first, last)

    def _scrollable(self) -> bool:
        first, last = self._canvas.yview()
        return not (first <= 0.0 and last >= 1.0)

    def _pointer_inside(self) -> bool:
        widget = self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery())
        # Over a text pane that has more to show (a log), the wheel belongs to
        # it: scrolling the page as well would move the log out from under
        # the pointer.
        if isinstance(widget, tk.Text) and widget.yview() != (0.0, 1.0):
            return False
        while widget is not None:
            if widget is self:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _make_wheel(self, delta: int):
        def handler(_event=None):
            if self._scrollable() and self._pointer_inside():
                self._canvas.yview_scroll(delta, "units")
        return handler

    def _on_mousewheel(self, event) -> None:
        if self._scrollable() and self._pointer_inside():
            self._canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


# --------------------------------------------------------------------------
# Tab 1 — the app
# --------------------------------------------------------------------------
class AppTab(ttk.Frame):
    def __init__(self, parent, shared: Shared) -> None:
        super().__init__(parent)
        self.shared = shared
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # A fixed stack of controls with no row that wants extra height, so
        # it scrolls rather than clipping — same reasoning as DataTab, and
        # more pressing since the theme pads more than Tk's default did.
        # Tabs 3 and 4 deliberately do NOT do this: both weight their log
        # pane to absorb spare height, which a canvas viewport would take
        # away, freezing the log at its minimum size.
        self._scroll = ScrollableFrame(self)
        self._scroll.grid(row=0, column=0, sticky="nsew")
        body = self._scroll.body
        body.columnconfigure(0, weight=1)

        # -- choosing a project, while there isn't one (or it's being changed)
        self.start = start = ttk.Frame(body)
        start.columnconfigure(0, weight=1)
        ttk.Label(start, text="Put your dashboard on the web",
                  style="Title.TLabel").grid(row=0, column=0, sticky="w")
        WrapLabel(start, wraplength=620, justify="left",
                  text="Choose your app, check its data, and publish. You'll get a "
                       "link to share. Nothing is public until step 3.").grid(
            row=1, column=0, sticky="w", pady=(4, PAD))
        ttk.Label(start, text="Where is your dashboard now?",
                  style="Bold.TLabel").grid(row=2, column=0, sticky="w")

        self.git_var = tk.StringVar()
        own = self._place(3, "On my own computer",
                          "Zip its folder there, drag the .zip onto this desktop, wait "
                          "for it to arrive, then choose it here.")
        ttk.Button(own, text="Choose the .zip…", command=self._pick_zip).grid(
            row=2, column=0, sticky="w", pady=(6, 0))
        git = self._place(4, "On GitHub",
                          "Paste its address, such as "
                          "https://github.com/your-lab/your-dashboard, and it's "
                          "downloaded for you.")
        row = ttk.Frame(git)
        row.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        row.columnconfigure(0, weight=1)
        address = ttk.Entry(row, textvariable=self.git_var)
        address.grid(row=0, column=0, sticky="ew")
        address.bind("<Return>", lambda _e: self._clone())
        ttk.Button(row, text="Download", command=self._clone).grid(
            row=0, column=1, padx=(PAD, 0))
        here = self._place(5, "Already on this server", "Choose the folder it's in.")
        ttk.Button(here, text="Choose its folder…", command=self._browse).grid(
            row=2, column=0, sticky="w", pady=(6, 0))

        # -- the project chosen
        self.chosen = chosen = ttk.Frame(body)
        chosen.columnconfigure(0, weight=1)
        self.path_var = tk.StringVar()
        self.chosen_text = tk.StringVar()
        ttk.Label(chosen, textvariable=self.chosen_text, wraplength=460,
                  justify="left").grid(row=0, column=0, sticky="w")
        self.change_btn = ttk.Button(chosen, command=self._toggle_choosing)
        self.change_btn.grid(row=0, column=1, sticky="e")
        self._choosing = False

        self.result = tk.StringVar(value="")

        result = WrapLabel(body, textvariable=self.result, wraplength=620, justify="left")

        def show_result(*_) -> None:
            if self.result.get():
                result.grid(row=3, column=0, sticky="w", pady=(PAD, 0))
            else:
                result.grid_remove()
        self.result.trace_add("write", show_result)

        # -- which file is the app. Researchers name their main file after
        # their project, not app.R, and a folder often holds several
        # scripts — so the detected choice is shown and can be changed, and
        # an ambiguous folder asks rather than failing.
        self.entry_box = ttk.LabelFrame(body, text="Your dashboard's main file",
                                        padding=PAD)
        self.entry_box.columnconfigure(1, weight=1)
        ttk.Label(self.entry_box, text="Main file:").grid(row=0, column=0, sticky="w")
        self.entry_var = tk.StringVar()
        self.entry_combo = ttk.Combobox(self.entry_box, textvariable=self.entry_var,
                                        state="readonly", width=36)
        self.entry_combo.grid(row=0, column=1, sticky="w", padx=PAD)
        self.entry_combo.bind("<<ComboboxSelected>>", self._entry_picked)
        ttk.Button(self.entry_box, text="Choose another file…",
                   command=self._choose_entry).grid(row=0, column=2)
        self.entry_note = tk.StringVar()
        WrapLabel(self.entry_box, textvariable=self.entry_note, wraplength=640,
                  justify="left").grid(row=1, column=0, columnspan=3,
                                       sticky="w", pady=(PAD, 0))

        # -- habits that work on a laptop and break on the server. Advisory:
        # the shell's checks are pattern matches, so this never blocks
        # publishing — it says what to look at if the app misbehaves.
        self.notes_box = ttk.LabelFrame(body, text="Worth checking in your code",
                                        padding=PAD)
        self.notes_box.columnconfigure(0, weight=1)
        WrapLabel(self.notes_box,
                  text="These work on your own computer but usually not on the "
                       "server. They won't stop you publishing, but if your "
                       "dashboard shows an error, start here.",
                  wraplength=640, justify="left").grid(row=0, column=0, sticky="w")
        self.notes_text = tk.Text(self.notes_box, height=6, wrap="word",
                                  state="disabled", font="TkDefaultFont")
        self.notes_text.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))

        # -- when detection comes up empty. The same setting is under Advanced
        # in step 3, but that tab can't be reached until a project is
        # recognised, which is exactly when this is needed.
        self.kind_box = ttk.LabelFrame(body, text="Not recognised?", padding=PAD)
        self.kind_box.columnconfigure(2, weight=1)
        WrapLabel(self.kind_box, wraplength=640, justify="left",
                  text="If you know what kind of dashboard this is, choose it "
                       "and try again.").grid(row=0, column=0, columnspan=3,
                                              sticky="w")
        self.kind_var = tk.StringVar()
        self.kind_combo = ttk.Combobox(
            self.kind_box, textvariable=self.kind_var, state="readonly", width=20,
            values=list(progress.FRAMEWORK_NAMES.values()))
        self.kind_combo.grid(row=1, column=0, sticky="w", pady=(PAD, 0))
        ttk.Button(self.kind_box, text="Try again",
                   command=self._try_kind).grid(row=1, column=1, padx=PAD,
                                                pady=(PAD, 0))
        self._failed = ("", "")
        self._show_source()

    def _place(self, row: int, title: str, text: str) -> ttk.Frame:
        """One of the places a dashboard can be now."""
        box = ttk.Frame(self.start, style="Card.TFrame", padding=PAD)
        box.grid(row=row, column=0, sticky="ew", pady=(PAD, 0))
        box.columnconfigure(0, weight=1)
        ttk.Label(box, text=title, style="Bold.TLabel").grid(row=0, column=0, sticky="w")
        WrapLabel(box, text=text, wraplength=600, justify="left").grid(
            row=1, column=0, sticky="w")
        return box

    def _show_source(self) -> None:
        """The three places to choose from, or the project already chosen."""
        path = self.shared.project_dir
        if path:
            self.chosen_text.set(f"Your dashboard's folder:\n{path}")
            self.change_btn.configure(text="Keep this one" if self._choosing
                                      else "Use a different dashboard…")
            self.chosen.grid(row=0, column=0, sticky="ew", pady=(0, PAD))
        else:
            self.chosen.grid_remove()
        if self._choosing or not path:
            self.start.grid(row=1, column=0, sticky="ew")
        else:
            self.start.grid_remove()

    def _toggle_choosing(self) -> None:
        self._choosing = not self._choosing
        self._show_source()

    def _browse(self) -> None:
        _roomy_chooser(self)
        chosen = filedialog.askdirectory(title="Select your dashboard folder")
        if chosen:
            self._adopt(chosen)

    def _pick_zip(self) -> None:
        # Where files dragged onto the web desktop arrive.
        _roomy_chooser(self)
        chosen = filedialog.askopenfilename(
            title="Select the .zip of your dashboard",
            initialdir=transfer.drag_and_drop_landing(),
            filetypes=[("Zip archives", "*.zip *.ZIP")])
        if chosen:
            self._unzip(chosen)

    def _working(self, text: str) -> None:
        """Say what's under way and grey out this tab's controls, or "" to
        give them back."""
        for frame in (self.start, self.chosen, self.entry_box, self.kind_box):
            _set_subtree_enabled(frame, not text)
        self.result.set(text)

    def _clone(self) -> None:
        url = self.git_var.get()
        self._working("Downloading… a large repository can take several minutes.")
        in_background(self, lambda: backend.clone_repo(url),
                      self._fetched("Could not download"))

    def _unzip(self, path: str) -> None:
        self._working("Unpacking…")
        in_background(self, lambda: backend.extract_zip(path),
                      self._fetched("Could not unpack"))

    def _fetched(self, failure_title: str):
        def done(dest, error) -> None:
            self._working("")
            if error is not None:
                self._show_entry(self.shared.info)
                messagebox.showerror(failure_title, error.full_text())
                return
            self._adopt(str(dest))
        return done

    def _adopt(self, path: str, entry_file: str = "",
               framework: str | None = None) -> None:
        """Make this folder the project, once the shell has recognised it."""
        path = path.strip()
        if not path:
            return
        # "~/my-app" and a trailing slash are both natural to type. Relative
        # to the home folder, since this app has no folder of its own.
        path = os.path.normpath(os.path.join(os.path.expanduser("~"),
                                             os.path.expanduser(path)))
        self.path_var.set(path)
        self.shared.chose = True
        # A different project starts its choices over; re-picking the main
        # file of the same project keeps them.
        new_project = path != self.shared.project_dir
        data_subdir = "data" if new_project else self.shared.data_subdir
        if framework is None:
            framework = "" if new_project else self.shared.framework
        self._working("Looking at your project…")
        self.shared.look_at(
            self, lambda info, error: self._adopted(
                info, error, path, entry_file, framework, data_subdir),
            path, entry_file=entry_file, data_subdir=data_subdir,
            framework=framework)

    def _adopted(self, info, error, path: str, entry_file: str,
                 framework: str, data_subdir: str) -> None:
        self._working("")
        if error is not None:
            self._not_adopted(error, path, entry_file, framework)
            return
        shared = self.shared
        if path != shared.project_dir:
            shared.data_subdir = data_subdir
            shared.data_mode = ""
            # Not the last project's folder: that would attach one
            # dashboard's data to another without anyone having said so.
            shared.data_dir = shared.default_data_dir
        shared.entry_file = entry_file
        shared.framework = framework
        self._apply(path, info)

    def _not_adopted(self, error, path: str, entry_file: str,
                     framework: str) -> None:
        shared = self.shared
        has_code = _has_code_files(path)
        self._failed = (path, entry_file)
        if (entry_file or framework) and shared.project_dir == path:
            # A rejected change to the current project. Keep it as it was and
            # put the controls back, rather than forgetting the whole folder
            # over one bad pick.
            shared.changed()
            self._show_entry(shared.info)
            if entry_file.endswith(".py"):
                self._show_kind_box()
            messagebox.showerror("That can't be used", error.full_text())
            return
        shared.project_dir = ""
        shared.entry_file = ""
        shared.framework = ""
        shared.info = None
        shared.changed()
        self._show_source()
        self.entry_box.grid_remove()
        self.notes_box.grid_remove()
        # Detection found nothing it recognised, but the folder does hold
        # code — most often an app whose main file is shaped unusually. The
        # researcher knows which file they run; let them say so.
        if has_code:
            self._show_kind_box(framework)
        else:
            self.kind_box.grid_remove()
        if has_code and not entry_file:
            if ask(self, "Which file is your dashboard?",
                   error.full_text() + "\n\nIf you know which file starts "
                   "your dashboard (the one you open and run in RStudio, "
                   "say), you can choose it yourself.",
                   "Choose the file…", "Not now"):
                self._choose_entry(path, framework)
            return
        messagebox.showerror("This doesn't look like a dashboard yet",
                             error.full_text())

    def _show_kind_box(self, framework: str = "") -> None:
        self.kind_var.set(progress.FRAMEWORK_NAMES.get(framework, ""))
        self.kind_box.grid(row=6, column=0, sticky="ew", pady=(PAD, 0))

    def _try_kind(self) -> None:
        for key, name in progress.FRAMEWORK_NAMES.items():
            if name == self.kind_var.get():
                path, entry_file = self._failed
                self._adopt(path, entry_file, framework=key)
                return
        messagebox.showinfo("Choose one first",
                            "Choose what kind of dashboard this is, then press "
                            "Try again.")

    def set_framework(self, framework: str) -> None:
        """Step 3's "Force framework": the same setting, for this project."""
        if self.shared.info is not None and framework != self.shared.framework:
            self._adopt(self.shared.project_dir, self.shared.entry_file, framework)

    def recheck(self, done=None) -> None:
        """Look at the current project again, in case its files have changed.

        A project is edited while this window is open: a requirements.txt
        added because step 1 asked for one, a second app file. ``done(error)``
        is called afterwards when given; without it this is a quiet
        background check, and a failure waits for the next publish to be
        reported.
        """
        shared = self.shared
        if shared.info is None or shared.checking or shared.build == "building":
            return

        def finish(info, error) -> None:
            if info is not None and info != shared.info:
                shared.info = info
                self._show_entry(info)
                self._show_notes(info)
            shared.changed()
            if done is not None:
                done(error)

        shared.look_at(self, finish, shared.project_dir,
                       entry_file=shared.entry_file,
                       data_subdir=shared.data_subdir,
                       framework=shared.framework,
                       data_dir=shared.data_dir if shared.data_mode == "mount" else "",
                       passive=done is None)

    def _entry_picked(self, _event=None) -> None:
        chosen = self.entry_var.get()
        info = self.shared.info
        if info is None or not chosen or chosen == info.entry_file:
            return
        self._adopt(self.shared.project_dir, entry_file=chosen)

    def _choose_entry(self, project_dir: str = "",
                      framework: str | None = None) -> None:
        from pathlib import Path
        project_dir = project_dir or self.shared.project_dir
        if not project_dir:
            messagebox.showinfo("Choose your folder first",
                                "Pick the folder your dashboard is in, above.")
            return
        _roomy_chooser(self)
        chosen = filedialog.askopenfilename(
            title="Select the file that runs your dashboard",
            initialdir=project_dir,
            filetypes=[("R or Python files", "*.R *.r *.Rmd *.rmd *.py"), ("All files", "*")])
        if not chosen:
            return
        # Sent as a path from the project folder (app/app.R). Whether a file
        # in a subfolder can be the main file is the shell's to decide (an R
        # one can, a Python one can't), and its refusal is shown verbatim.
        try:
            relative = Path(chosen).resolve().relative_to(
                Path(project_dir).resolve())
        except ValueError:
            messagebox.showerror(
                "Choose a file inside your dashboard folder",
                f"The main file has to be inside\n{project_dir}\n"
                "— your dashboard is published from that folder.")
            return
        self._adopt(project_dir, relative.as_posix(), framework)

    def _show_notes(self, info: backend.ProjectInfo | None) -> None:
        notes = info.code_notes if info is not None else []
        if not notes:
            self.notes_box.grid_remove()
            return
        self.notes_box.grid(row=5, column=0, sticky="ew", pady=(PAD, 0))
        self.notes_text.configure(state="normal", height=min(10, 2 * len(notes) + 1))
        self.notes_text.delete("1.0", "end")
        self.notes_text.insert("1.0", "\n".join(f"• {n}" for n in notes))
        self.notes_text.configure(state="disabled")

    def _show_entry(self, info: backend.ProjectInfo | None) -> None:
        """Fill the main-file row from what the shell reported."""
        if info is None:
            self.entry_box.grid_remove()
            return
        self.entry_box.grid(row=4, column=0, sticky="ew", pady=(PAD, 0))
        candidates = info.candidates
        if info.entry_file and info.entry_file not in candidates:
            candidates.append(info.entry_file)
        self.entry_combo.configure(values=candidates)

        self.entry_combo.configure(state="readonly")
        self.entry_var.set(info.entry_file)
        if info.needs_entry_choice:
            self.entry_note.set(
                "More than one file in this folder could be your dashboard. "
                "Pick the one you run to start it.")
        elif info.framework == "r-shiny" and (
                os.path.basename(info.entry_file).lower() == "server.r"):
            # A pair is named by its server.R, and a subfolder is no problem.
            self.entry_note.set(
                "Your dashboard is a ui.R and server.R pair; they're published "
                "together." + (" Not the right one? Pick a different file."
                               if len(candidates) > 1 else ""))
        elif info.framework == "r-shiny" and info.entry_file.lower().endswith(".rmd"):
            self.entry_note.set(
                "Your dashboard is an R Markdown document." + (
                    " Not the right one? Pick a different file."
                    if len(candidates) > 1 else ""))
        elif info.framework == "r-shiny" and "/" in info.entry_file:
            self.entry_note.set(
                f"Your main file is in a subfolder ({info.entry_file}). That's "
                "fine: publishing adds a small app.R at the top of your folder "
                "that runs it from there. Nothing in your folder is changed.")
        elif info.framework == "r-shiny" and info.entry_file != "app.R":
            self.entry_note.set(
                f"Your main file is called {info.entry_file} rather than app.R. "
                "That's fine: publishing adds a small app.R that runs it. "
                "Nothing in your folder is changed.")
        elif len(candidates) > 1:
            self.entry_note.set("Not the right file? Pick a different one.")
        else:
            self.entry_note.set("")

    def show_restored(self, path: str, info: backend.ProjectInfo, message: str,
                      entry_file: str = "", data_subdir: str = "",
                      framework: str = "") -> None:
        """Reopen on a project this window didn't pick itself."""
        self.shared.entry_file = entry_file
        self.shared.framework = framework
        self.shared.data_subdir = data_subdir or "data"
        self.shared.data_mode = ""
        self._apply(path, info)
        self.result.set(message)

    def show_missing(self, path: str) -> None:
        """Explain a published dashboard whose source folder has gone.

        Nothing can be restored in this state, and saying nothing would leave
        the first three tabs blank while tab 4 reports a perfectly healthy
        dashboard — which reads as the application having lost track of it.
        The app itself is fine: the code was baked into the image at build
        time, so it keeps serving regardless of what happened to the folder.
        """
        self.result.set(
            f"Your dashboard is running, but the folder it was published "
            f"from is no longer there:\n{path}\n\n"
            "It keeps running — its code was copied into the image when you "
            "published. But to publish again you'll need to point step 1 at "
            "the code's new location, or download it again.")

    def _apply(self, path: str, info: backend.ProjectInfo) -> None:
        self.shared.project_dir = path
        self.shared.info = info
        self.shared.changed()
        self._choosing = False
        self._show_source()
        self.kind_box.grid_remove()
        self._show_entry(info)
        self._show_notes(info)
        self.path_var.set(path)
        # The status line above the tab now says what was found; this only
        # holds the occasional longer explanation (restored, folder gone).
        self.result.set("")


# --------------------------------------------------------------------------
# Tab 2 — the data
# --------------------------------------------------------------------------
class DataTab(ttk.Frame):
    def __init__(self, parent, shared: Shared) -> None:
        super().__init__(parent)
        self.shared = shared
        self.shared.listeners.append(self._refresh_header)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # This is the tallest tab and its height varies with the selected
        # transfer route, so it scrolls. Without it the results box at the
        # bottom is simply unreachable at larger font sizes.
        self._scroll = ScrollableFrame(self)
        self._scroll.grid(row=0, column=0, sticky="nsew")
        body = self._scroll.body
        body.columnconfigure(0, weight=1)

        self.header = tk.StringVar()
        WrapLabel(body, textvariable=self.header, wraplength=620,
                  justify="left").grid(row=0, column=0, sticky="w")

        # -- the one question this tab asks. Researchers mostly keep data
        # right next to their code, and that should just work; a storage
        # volume is for data too big to publish with the app.
        mode_box = ttk.LabelFrame(body, text="Where are your dashboard's data files?",
                                  padding=PAD)
        mode_box.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        self.mode_var = tk.StringVar(value="bundle")
        ttk.Radiobutton(mode_box, value="bundle", variable=self.mode_var,
                        command=self._mode_changed,
                        text="In my app folder, with the code — publish them along "
                             "with it").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(mode_box, value="mount", variable=self.mode_var,
                        command=self._mode_changed,
                        text="In a separate folder on this server, such as a storage "
                             "volume (best for large data)").grid(row=1, column=0, sticky="w")

        # -- option 1
        self.bundle_text = tk.StringVar()
        self.bundle_panel = WrapLabel(body, textvariable=self.bundle_text,
                                      wraplength=620, justify="left")

        # -- option 2: everything from here down only applies to a mount.
        self.mount_frame = mf = ttk.Frame(body)
        mf.columnconfigure(0, weight=1)

        name_box = ttk.LabelFrame(mf, text="What your code calls that folder",
                                  padding=PAD)
        name_box.grid(row=0, column=0, sticky="ew", pady=(PAD, 0))
        name_box.columnconfigure(2, weight=1)
        ttk.Label(name_box, text="Folder name:").grid(row=0, column=0, sticky="w")
        self.subdir_var = tk.StringVar(value="data")
        self.subdir_entry = subdir_entry = ttk.Entry(
            name_box, textvariable=self.subdir_var, width=18)
        subdir_entry.grid(row=0, column=1, sticky="w", padx=PAD)
        subdir_entry.bind("<Return>", lambda _e: self._apply_subdir())
        subdir_entry.bind("<FocusOut>", lambda _e: self._apply_subdir())
        ttk.Label(name_box,
                  text="The folder your code reads from. If it says "
                       "read.csv(\"data/sites.csv\"), this is data.",
                  style="Muted.TLabel", wraplength=340, justify="left").grid(
            row=0, column=2, sticky="w")

        dest_box = ttk.LabelFrame(mf, text="Where your data lives on this server",
                                  padding=PAD)
        dest_box.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        dest_box.columnconfigure(0, weight=1)

        self.locations: list[volumes.Location] = []
        # The place shared.data_dir is in, when it's one of the above.
        self.selected_location: volumes.Location | None = None
        # Set when a chosen folder turned out to be gone, so nothing else is
        # quietly picked in its place.
        self._lost_choice = False
        self._persist_key: tuple | None = None
        self._route_shown: tuple | None = None
        self._public_ip = ""
        self.loc_list = tk.Listbox(dest_box, height=4, exportselection=False)
        self.loc_list.grid(row=0, column=0, sticky="ew")
        self.loc_list.bind("<<ListboxSelect>>", self._pick_location)

        btns = ttk.Frame(dest_box)
        btns.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        ttk.Button(btns, text="Refresh", command=self._load_locations).grid(row=0, column=0)
        ttk.Button(btns, text="Choose another folder…",
                   command=self._browse).grid(row=0, column=1, padx=PAD)

        self.mapping = tk.StringVar()
        ttk.Label(dest_box, textvariable=self.mapping, style="Muted.TLabel",
                  font="DashCode").grid(row=2, column=0, sticky="w",
                                                 pady=(PAD, 0))

        # Reboot persistence. Presented as its own optional step rather than
        # folded into publishing: it changes system configuration, so it
        # should be a deliberate act with the exact change shown first.
        self.persist_row = ttk.Frame(dest_box)
        self.persist_row.columnconfigure(0, weight=1)
        self.persist_note = tk.StringVar()
        ttk.Label(self.persist_row, textvariable=self.persist_note,
                  wraplength=620, justify="left").grid(row=0, column=0, sticky="w")
        self.persist_btn = ttk.Button(self.persist_row,
                                      text="Make this permanent",
                                      command=self._persist)
        self.persist_btn.grid(row=0, column=1, padx=(PAD, 0))

        # -- how to get it there
        route_box = ttk.LabelFrame(mf, text="How to get your data here",
                                   padding=PAD)
        route_box.grid(row=2, column=0, sticky="ew", pady=(PAD, 0))
        route_box.columnconfigure(0, weight=1)

        self.route_var = tk.StringVar(value="cloud")
        for i, route in enumerate(transfer.build_routes("", backend.username(), "")):
            ttk.Radiobutton(route_box, text=route.title, value=route.key,
                            variable=self.route_var,
                            command=self._show_route).grid(row=i, column=0, sticky="w")

        self.route_panel = ttk.Frame(mf)
        self.route_panel.grid(row=3, column=0, sticky="ew", pady=(PAD, 0))
        self.route_panel.columnconfigure(0, weight=1)

        # -- did it arrive?
        check_box = ttk.LabelFrame(mf, text="Check what's arrived", padding=PAD)
        check_box.grid(row=4, column=0, sticky="ew", pady=(PAD, 0))
        check_box.columnconfigure(0, weight=1)
        check_box.rowconfigure(1, weight=1)
        self.verify_btn = ttk.Button(check_box, text="Look in that folder now",
                                     command=self._verify)
        self.verify_btn.grid(row=0, column=0, sticky="w")
        self.verify_out = tk.Text(check_box, height=6, wrap="none",
                                  state="disabled", font="DashCode")
        self.verify_out.grid(row=1, column=0, sticky="nsew", pady=(PAD, 0))

        self._refresh_header()
        self._load_locations()
        # Asks a service on the internet, so it can take a while or fail.
        in_background(self, backend.public_ip, self._got_public_ip)

    def _got_public_ip(self, ip, error) -> None:
        self._public_ip = ip or ""
        self._show_route()

    def _refresh_header(self) -> None:
        """Re-render for the current project. A Shared listener.

        The default data_mode is chosen in Shared.changed(), before any
        listener runs, so this only ever reads it.
        """
        self._sync_locations()
        self._show_route()
        info = self.shared.info
        if info is None:
            self.header.set("Choose your dashboard in step 1 first.")
            self.bundle_panel.grid_remove()
            self.mount_frame.grid_remove()
            self._update_mapping()
            return

        self.mode_var.set(self.shared.data_mode)
        # This runs on every 30-second refresh; leave a name being typed alone.
        # Asked of Tk directly: focus_get() fails while a dropdown is open.
        if str(self.tk.call("focus")) != str(self.subdir_entry):
            self.subdir_var.set(self.shared.data_subdir)

        self.header.set(
            "Your dashboard can only read files it can see on this server. "
            "Choose where they are, below. If it doesn't read any data files, "
            "leave this as it is and go on to step 3.")

        if self.shared.data_mode == "bundle":
            self.bundle_panel.grid(row=2, column=0, sticky="ew", pady=(PAD, 0))
            self.bundle_text.set(self._bundle_summary(info))
            self.mount_frame.grid_remove()
        else:
            self.bundle_panel.grid_remove()
            self.mount_frame.grid(row=4, column=0, sticky="ew")
        self._update_mapping()

    def _bundle_summary(self, info: backend.ProjectInfo) -> str:
        size = volumes._human(info.app_kb * 1024)
        lines = [f"Everything in your app folder is published with your "
                 f"dashboard — {size} in all. Your code can keep reading its "
                 "files exactly as it does on your own computer."]
        if info.has_data_dir:
            lines.append(f"That includes your {info.data_subdir}/ folder "
                         f"({volumes._human(info.data_kb * 1024)}).")
        lines.append("\nWhen a data file changes, publish again (step 3) to "
                     "update it.")
        if info.too_big_to_bundle:
            lines.append(
                f"\nWARNING: {size} is too much to publish with the app — every "
                "re-publish copies all of it again. Move your data into one "
                "folder on a storage volume and choose the second option above.")
        return "\n".join(lines)

    def _mode_changed(self) -> None:
        self.shared.data_mode = self.mode_var.get()
        self.shared.changed()

    def _apply_subdir(self) -> None:
        """Re-ask the shell about the project with the new folder name."""
        name = self.subdir_var.get().strip().strip("/")
        if not name or name == self.shared.data_subdir or self.shared.info is None:
            self.subdir_var.set(self.shared.data_subdir)
            return
        if self.shared.checking:
            self.after(300, self._apply_subdir)
            return

        def done(info, error) -> None:
            if error is None:
                self.shared.data_subdir = name
                self.shared.info = info
            self.shared.changed()
            self.subdir_var.set(self.shared.data_subdir)
            if error is not None:
                messagebox.showerror("That folder name can't be used",
                                     error.full_text())

        self.shared.look_at(self, done, self.shared.project_dir,
                            entry_file=self.shared.entry_file, data_subdir=name,
                            framework=self.shared.framework)

    def _load_locations(self) -> None:
        in_background(
            self,
            lambda: volumes.discover_locations(*backend.read_block_devices()),
            self._show_locations)

    def _show_locations(self, locations, error) -> None:
        """Fill the list, without changing a choice already made."""
        if error is not None:
            return
        self.locations = locations
        self.loc_list.configure(state="normal")   # a disabled one ignores this
        self.loc_list.delete(0, "end")
        for loc in locations:
            self.loc_list.insert("end", loc.describe())

        # Preselect the mounted storage volume, since that is nearly always
        # the right answer — but only when there's exactly one, and only when
        # nothing has been chosen. Never the home directory: it's on the
        # instance's root disk, so silently defaulting to it would put a
        # research dataset somewhere small and impermanent without the
        # researcher ever choosing it.
        mounted = [loc.path for loc in locations if loc.kind == "volume"]
        self.shared.default_data_dir = mounted[0] if len(mounted) == 1 else ""
        if self.shared.data_dir and not os.path.isdir(self.shared.data_dir):
            self.shared.data_dir = ""
            self._lost_choice = True
        elif not self.shared.data_dir and not self._lost_choice:
            self.shared.data_dir = self.shared.default_data_dir
        self._persist_key = None                  # ask again about this too
        self.shared.changed()

    def _sync_locations(self) -> None:
        """Make the list, and what's said about the volume, match data_dir."""
        chosen = self.shared.data_dir
        self.loc_list.configure(state="normal")
        self.loc_list.selection_clear(0, "end")
        self.selected_location = None
        for i, loc in enumerate(self.locations):
            if not loc.path or not chosen:
                continue
            if chosen == loc.path:
                self.loc_list.selection_set(i)
            if chosen == loc.path or chosen.startswith(loc.path.rstrip("/") + "/"):
                # Volumes are listed before the home folder, so the first
                # match is the most particular one.
                self.selected_location = self.selected_location or loc
        self._update_persist()

    def _pick_location(self, _event=None) -> None:
        sel = self.loc_list.curselection()
        if not sel:
            return
        loc = self.locations[sel[0]]
        if not loc.is_usable:
            messagebox.showinfo(
                "Not ready to use",
                loc.describe() + "\n\nAttach and mount it in Exosphere first, "
                "then press Refresh.")
            self._refresh_header()     # puts the highlight back
            return
        self._choose(loc.path)

    def _choose(self, path: str) -> None:
        self._lost_choice = False
        self.shared.data_dir = path
        self.shared.changed()

    def show_restored(self, path: str) -> None:
        """Reselect the data folder a dashboard was published with, or, with
        "", that its data was published inside it."""
        self.shared.data_mode = "mount" if path else "bundle"
        if path:
            self._lost_choice = not os.path.isdir(path)
            self.shared.data_dir = "" if self._lost_choice else path
        self.shared.changed()

    def _update_persist(self) -> None:
        """Offer reboot persistence only when it's both possible and needed."""
        loc = self.selected_location
        key = (loc.uuid, loc.path) if loc is not None else None
        if key == self._persist_key:
            return
        self._persist_key = key
        self.persist_row.grid_forget()
        if loc is None or loc.kind != "volume" or not loc.uuid:
            return
        in_background(
            self, lambda: backend.mount_persistence(loc.uuid, loc.path),
            lambda result, error: self._show_persist(key, result or ("", "")))

    def _show_persist(self, key: tuple, result: tuple[str, str]) -> None:
        if key != self._persist_key:       # another folder since
            return
        state, where = result
        if state in ("persisted", "exosphere"):
            self.persist_note.set(
                "This volume reconnects by itself after a reboot."
                if state == "persisted" else
                "Exosphere reconnects this volume by itself after a reboot, "
                "for as long as it's attached to this instance.")
            self.persist_btn.grid_remove()
        elif state == "elsewhere":
            self.persist_note.set(
                f"This volume reconnects after a reboot, but at {where} rather "
                "than here. Choose your data from that folder instead.")
            self.persist_btn.grid_remove()
        elif state == "not-persisted":
            self.persist_note.set(
                "This volume is mounted now, but will NOT reconnect by itself "
                "after the instance reboots — your dashboard would restart "
                "with no data. This is worth fixing once.")
            self.persist_btn.grid()
        else:
            return
        self.persist_row.grid(row=3, column=0, sticky="ew", pady=(PAD, 0))

    def _persist(self) -> None:
        loc = self.selected_location
        if loc is None:
            return
        preview = backend.fstab_preview(loc.uuid, loc.path, loc.fstype)
        if not ask(self, "Make this permanent?",
                   "This adds one line to the system's /etc/fstab so the volume "
                   "reconnects automatically at every boot:\n\n"
                   f"{preview}\n\n"
                   "It includes 'nofail', which means the instance will still "
                   "start normally even if this volume is ever removed. The "
                   "current file is backed up first, and the change is undone "
                   "automatically if it doesn't validate.\n\n"
                   "You may be asked for an administrator password.",
                   "Make it permanent"):
            return
        self.persist_btn.state(["disabled"])

        def done(out, error) -> None:
            self.persist_btn.state(["!disabled"])
            if error is not None:
                messagebox.showerror("Could not make it permanent", error.full_text())
                return
            self._persist_key = None
            self._update_persist()
            messagebox.showinfo(
                "Done",
                out.strip() or "This volume will now reconnect after a reboot.")

        in_background(
            self, lambda: backend.persist_mount(loc.uuid, loc.path, loc.fstype), done)

    def _browse(self) -> None:
        _roomy_chooser(self)
        chosen = filedialog.askdirectory(title="Select the folder holding your data")
        if chosen:
            self._choose(chosen)

    def _update_mapping(self) -> None:
        info = self.shared.info
        if self.shared.data_dir and info is not None:
            self.mapping.set(volumes.mount_mapping(
                self.shared.data_dir, info.data_mount_target))
        elif self.shared.data_dir:
            self.mapping.set(f"Selected: {self.shared.data_dir}")
        else:
            self.mapping.set("")
        if self.selected_location is not None and self.selected_location.on_root_disk:
            self.mapping.set(self.mapping.get() +
                             "\nNote: this is the system disk — fine for trying "
                             "things out, but use a storage volume for real data.")

    def _show_route(self) -> None:
        dest = self.shared.data_dir
        # Called on every refresh, but rebuilt only when something it shows
        # has changed: rebuilding would drop a half-made text selection.
        wanted = (self.route_var.get(), dest, self._public_ip)
        if wanted == self._route_shown:
            return
        self._route_shown = wanted
        for child in self.route_panel.winfo_children():
            child.destroy()
        routes = transfer.build_routes(self._public_ip, backend.username(), dest)
        route = next(r for r in routes if r.key == self.route_var.get())

        WrapLabel(self.route_panel, text=route.blurb, wraplength=620,
                  justify="left").grid(row=0, column=0, sticky="w")
        ttk.Label(self.route_panel, text=f"Best for: {route.best_for}",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w")

        row = 2
        if route.command:
            _selectable_text(self.route_panel, route.command, height=2).grid(
                row=row, column=0, sticky="ew", pady=(PAD, 0))
            ttk.Label(self.route_panel,
                      text="Select the text above and copy it — then run it on "
                           "your own computer, not here.",
                      style="Muted.TLabel").grid(row=row + 1, column=0, sticky="w")
            row += 2

        link_row = ttk.Frame(self.route_panel)
        link_row.grid(row=row, column=0, sticky="w", pady=(PAD, 0))
        for i, (label, url) in enumerate(route.links):
            ttk.Button(link_row, text=label,
                       command=lambda u=url: backend.open_in_browser(u)).grid(
                row=0, column=i, padx=(0, PAD))
        if route.folder:
            ttk.Button(link_row, text="Open that folder",
                       command=lambda f=route.folder: backend.open_folder(f)).grid(
                row=0, column=len(route.links), padx=(0, PAD))

    def _verify(self) -> None:
        target = self.shared.data_dir
        if not target:
            messagebox.showinfo("Pick a folder first",
                                "Choose where your data will live, above.")
            return
        self._set_verify("Looking…")
        self.verify_btn.state(["disabled"])

        def done(summary, error) -> None:
            self.verify_btn.state(["!disabled"])
            self._set_verify(summary if error is None else error.full_text())
            self.shared.changed()      # it may have stopped being empty

        in_background(self, lambda: transfer.summarise_folder(target), done)

    def _set_verify(self, text: str) -> None:
        self.verify_out.configure(state="normal")
        self.verify_out.delete("1.0", "end")
        self.verify_out.insert("1.0", text)
        self.verify_out.configure(state="disabled")


# --------------------------------------------------------------------------
# Tab 3 — publish
# --------------------------------------------------------------------------
class DeployTab(ttk.Frame):
    """What publishing will do, then how it's going, then how it went.

    One of four views: "form", "building", "done" or "failed". The full output
    is always one press away, and never the only place something is said.
    """

    MAX_STEPS = 5

    def __init__(self, parent, shared: Shared, app_tab: AppTab) -> None:
        super().__init__(parent, padding=PAD)
        self.shared = shared
        self.app_tab = app_tab
        self.shared.listeners.append(self._refresh)
        self.columnconfigure(0, weight=1)

        self.handle: backend.RunHandle | None = None
        self.tailer: runner.LogTailer | None = None
        self._tick_id: str | None = None
        self.on_deployed = lambda: None
        self.on_finished = lambda: None
        self.on_https = lambda: None
        # Between pressing Stop and the build having stopped.
        self._stopping = False
        # The publish the views below describe, and how it ended.
        self._run = progress.Run()
        self._code: int | None = None
        self._cut_off = False
        self._took = 0.0
        self._failure_shown: progress.Failure | None = None
        self.view = "form"

        # -- before: what pressing the button will do
        self.form = ttk.Frame(self)
        self.form.columnconfigure(0, weight=1)
        self.summary = tk.StringVar()
        WrapLabel(self.form, textvariable=self.summary, wraplength=620,
                  justify="left").grid(row=0, column=0, sticky="w")
        self.note = tk.StringVar()
        self.note_label = WrapLabel(self.form, textvariable=self.note,
                                    wraplength=620, justify="left",
                                    style="attention.Status.TLabel")

        self._build_progress()
        self._build_done()
        self._build_failed()
        self._build_advanced()

        self.actions = actions = ttk.Frame(self)
        actions.grid(row=3, column=0, sticky="ew", pady=(PAD, 0))
        # Its wording says what pressing it will do — publish, update, or
        # replace a different dashboard — and comes from the shared plan.
        self.deploy_label = tk.StringVar(value="Publish my dashboard")
        self.deploy_btn = ttk.Button(actions, textvariable=self.deploy_label,
                                     command=self._deploy, state="disabled",
                                     style="Accent.TButton")
        self.deploy_btn.grid(row=0, column=0)
        self.report_btn = ttk.Button(actions, text="Save a report",
                                     command=lambda: _save_report(self, self.report_btn))
        # Why the button is greyed, right beside it. A disabled button with
        # no reason is the most confusing thing a window can show.
        self.reason = tk.StringVar(value="")
        ttk.Label(actions, textvariable=self.reason, style="Muted.TLabel",
                  wraplength=420, justify="left").grid(row=0, column=2, sticky="w",
                                                       padx=(PAD, 0))
        # Said before the button is pressed, not after: someone may have
        # unpublished data in there.
        self.who_sees = WrapLabel(
            self, style="Muted.TLabel", wraplength=620, justify="left")

        self.output = Fold(self, "Show the full output", grows=True,
                           on_open=lambda: self.log.see("end"))
        self.output.grid(row=5, column=0, sticky="nsew", pady=(PAD, 0))
        self.output.body.rowconfigure(0, weight=1)
        self.log = tk.Text(self.output.body, height=14, wrap="none", state="disabled",
                           font="DashOutput")
        self.log.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(self.output.body, orient="vertical", command=self.log.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=bar.set)

        self._refresh()

    # -- the four views ---------------------------------------------------
    def _build_progress(self) -> None:
        """While publishing: the steps, and how long each has taken."""
        self.building = box = ttk.Frame(self)
        box.columnconfigure(0, weight=1)
        self.build_title = tk.StringVar()
        ttk.Label(box, textvariable=self.build_title,
                  style="working.Title.TLabel").grid(row=0, column=0, sticky="w")
        self.elapsed = tk.StringVar()
        WrapLabel(box, textvariable=self.elapsed, wraplength=620,
                  justify="left").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.bar = ttk.Progressbar(box, maximum=1.0)
        self.bar.grid(row=2, column=0, sticky="ew", pady=PAD)
        steps = ttk.Frame(box)
        steps.grid(row=3, column=0, sticky="w")
        self.step_labels = []
        for i in range(self.MAX_STEPS):
            text, took = ttk.Label(steps), ttk.Label(steps, style="Muted.TLabel")
            text.grid(row=i, column=0, sticky="w", pady=2)
            took.grid(row=i, column=1, sticky="e", padx=(2 * PAD, 0))
            self.step_labels.append((text, took))
        WrapLabel(box, wraplength=620, justify="left", style="Muted.TLabel",
                  text="The first publish of a project is the slowest. You can close "
                       "this window: publishing carries on, and shows here when you "
                       "come back.").grid(row=4, column=0, sticky="w", pady=PAD)
        self.cancel_btn = ttk.Button(box, text="Stop publishing", command=self._cancel)
        self.cancel_btn.grid(row=5, column=0, sticky="w")

    def _build_done(self) -> None:
        self.done = box = ttk.Frame(self)
        box.columnconfigure(0, weight=1)
        self.done_title = tk.StringVar()
        ttk.Label(box, textvariable=self.done_title,
                  style="done.Title.TLabel").grid(row=0, column=0, sticky="w")
        # Not "success": run_smoke_test only proves the app answered. Shiny
        # and Streamlit show script errors in the browser and still return
        # 200, so looking at it is the only real check.
        WrapLabel(box, wraplength=620, justify="left",
                  text="Now look at it. This app can tell that your dashboard "
                       "answers, not that it's showing the right thing.").grid(
            row=1, column=0, sticky="w", pady=PAD)
        row = ttk.Frame(box)
        row.grid(row=2, column=0, sticky="w")
        self.done_open = ttk.Button(row, text="Open dashboard", style="Accent.TButton",
                                    command=lambda: self._open_live())
        self.done_open.grid(row=0, column=0)
        self.done_copy = CopyButton(row, lambda: self.shared.plan.live_address)
        self.done_copy.grid(row=0, column=1, padx=PAD)
        # Only for an http:// address, before the link is sent to anyone.
        self.done_http = ttk.Frame(box)
        self.done_http.columnconfigure(0, weight=1)
        self.done_http_text = tk.StringVar()
        WrapLabel(self.done_http, textvariable=self.done_http_text, wraplength=620,
                  justify="left").grid(row=0, column=0, sticky="ew")
        ttk.Button(self.done_http, text="Turn on HTTPS…",
                   command=lambda: self.on_https()).grid(
            row=1, column=0, sticky="w", pady=(4, 0))
        self.done_http.grid(row=3, column=0, sticky="ew", pady=(2 * PAD, 0))
        WrapLabel(box, wraplength=620, justify="left",
                  text="Changed your code or data? Publish again. The live one stays "
                       "up while the new one is built.").grid(
            row=4, column=0, sticky="w", pady=(2 * PAD, 0))

    def _build_failed(self) -> None:
        self.failed = box = ttk.Frame(self)
        box.columnconfigure(0, weight=1)
        self.fail_title, self.fail_effect = tk.StringVar(), tk.StringVar()
        self.fail_caption, self.fail_advice = tk.StringVar(), tk.StringVar()
        ttk.Label(box, textvariable=self.fail_title, wraplength=620, justify="left",
                  style="failed.Title.TLabel").grid(row=0, column=0, sticky="w")
        WrapLabel(box, textvariable=self.fail_effect, wraplength=620,
                  justify="left").grid(row=1, column=0, sticky="w", pady=(4, PAD))
        WrapLabel(box, textvariable=self.fail_caption, wraplength=620, justify="left",
                  style="Bold.TLabel").grid(row=2, column=0, sticky="w")
        self.fail_text = tk.Text(box, height=4, wrap="word", state="disabled",
                                 font="DashCode", relief="solid",
                                 borderwidth=1, padx=6, pady=4)
        self.fail_text.grid(row=3, column=0, sticky="ew", pady=(4, PAD))
        WrapLabel(box, textvariable=self.fail_advice, wraplength=620,
                  justify="left").grid(row=4, column=0, sticky="w")

    def _build_advanced(self) -> None:
        # Closed by default: almost nobody needs these, and three empty
        # fields above the publish button read as three things to fill in.
        # The title says when any are set, so a value can't sit unseen in a
        # closed section and quietly change the next build.
        self.advanced = Fold(self, "")
        adv = self.advanced.body
        self.framework_var = tk.StringVar()
        self.port_var = tk.StringVar()
        self.base_image_var = tk.StringVar()
        self._overrides_project = None
        grid = ttk.Frame(adv)
        grid.grid(row=0, column=0, sticky="w")
        ttk.Label(grid, text="Force framework:").grid(row=0, column=0, sticky="w")
        combo = ttk.Combobox(grid, textvariable=self.framework_var, width=16,
                             values=["", *progress.FRAMEWORK_NAMES],
                             state="readonly")
        combo.grid(row=0, column=1, padx=PAD)
        combo.bind("<<ComboboxSelected>>",
                   lambda _e: self.app_tab.set_framework(self.framework_var.get()))
        ttk.Label(grid, text="App's internal port:").grid(row=0, column=2, sticky="w")
        ttk.Entry(grid, textvariable=self.port_var, width=8).grid(row=0, column=3, padx=PAD)

        # The escape hatch for old projects. A requirements.txt pinning a
        # package released years ago often cannot build against a current
        # Python at all, but installs from a prebuilt wheel on the Python it
        # was written for — so choosing an older base image is frequently the
        # difference between "won't build" and "works first time". Editable
        # rather than a fixed list, since R projects need rocker/* values.
        ttk.Label(grid, text="Base image:").grid(row=1, column=0, sticky="w",
                                                 pady=(PAD, 0))
        ttk.Combobox(grid, textvariable=self.base_image_var, width=28,
                     values=["", "python:3.11-slim", "python:3.10-slim",
                             "python:3.9-slim", "python:3.8-slim",
                             "python:3.7-slim", "rocker/r-ver:4.4.1",
                             "rocker/geospatial:4.4.1"]).grid(
            row=1, column=1, columnspan=2, sticky="w", padx=PAD, pady=(PAD, 0))
        self.base_note = tk.StringVar()
        WrapLabel(adv, textvariable=self.base_note, style="Muted.TLabel",
                  wraplength=560, justify="left").grid(row=1, column=0, sticky="w",
                                                       pady=(4, 0))
        for var in (self.framework_var, self.port_var, self.base_image_var):
            var.trace_add("write", lambda *_: self._label_advanced())
        self._label_advanced()

    def _label_advanced(self) -> None:
        in_use = any(v.get().strip() for v in
                     (self.framework_var, self.port_var, self.base_image_var))
        self.advanced.set_title("Advanced (rarely needed)"
                                + (" — settings in use" if in_use else ""))
        self._show_summary()

    def _refresh(self) -> None:
        # The Advanced overrides describe one project. Carried over to the
        # next, an old Python base image chosen to rescue a Dash app made an
        # R dashboard fail with "Rscript: not found".
        if self.shared.project_dir != self._overrides_project:
            self._overrides_project = self.shared.project_dir
            for var in (self.port_var, self.base_image_var):
                var.set("")
            if self.handle is None:
                self.note.set("")
        self.framework_var.set(self.shared.framework)

        plan = self.shared.plan
        self.view = {"building": "building", "done": "done",
                     "failed": "failed"}.get(self.shared.build, "form")
        self.deploy_label.set(plan.publish_label)
        ready = plan.publish_ready and self.handle is None
        self.deploy_btn.configure(
            state="normal" if ready else "disabled",
            # Just published, the thing to do next is look at it.
            style="Accent.TButton" if ready and self.view != "done" else "TButton")
        self.reason.set("" if ready or self.handle is not None
                        else plan.publish_reason)

        def show(widget, wanted: bool, row: int, **options) -> None:
            if wanted:
                widget.grid(row=row, column=0, sticky="ew", **options)
            else:
                widget.grid_remove()

        show(self.form, self.view == "form", 0)
        show(self.building, self.view == "building", 0)
        show(self.done, self.view == "done", 0)
        show(self.failed, self.view == "failed", 0)
        show(self.advanced, self.view != "building" and self.shared.info is not None,
             1, pady=(PAD, 0))
        self.who_sees.configure(
            text="Once it's published, anyone with the link and the password can open it."
            if self.shared.live.password else
            "Once it's published, anyone with the link can open it. You can set a "
            "password under 4. Manage.")
        show(self.who_sees, self.view in ("form", "failed")
             and self.shared.info is not None, 2, pady=(PAD, 0))
        show(self.actions, self.view != "building", 3, pady=(PAD, 0))
        if self.view == "failed":
            self.report_btn.grid(row=0, column=1, padx=(PAD, 0))
        else:
            self.report_btn.grid_remove()
        if self.note.get():
            self.note_label.grid(row=1, column=0, sticky="w", pady=(PAD, 0))
        else:
            self.note_label.grid_remove()
        # Another project's output isn't kept on screen under this one.
        if self.view == "form" and not self.note.get():
            self.output.grid_remove()
        else:
            self.output.grid(row=5, column=0, sticky="nsew", pady=(PAD, 0))

        self._show_summary()
        if self.view == "done":
            up = bool(plan.live_address) or self.shared.live.state == "checking"
            self.done_title.set(
                f"{progress.SYMBOLS[progress.DONE]}  Published. It took "
                f"{progress.spoken(self._took)}." if up else
                "Published, but it isn't answering now. See 4. Manage.")
            for button in (self.done_open, self.done_copy):
                button.configure(state="normal" if plan.live_address else "disabled")
            warning = progress.http_warning(plan.live_address)
            self.done_http_text.set(warning)
            if warning:
                self.done_http.grid()
            else:
                self.done_http.grid_remove()
        elif self.view == "failed":
            self._show_failure()
        _refit(self)

    def _show_summary(self) -> None:
        image = self.base_image_var.get().strip()
        self.summary.set("\n".join(progress.summary(self.shared.draft(), bool(image))))
        info = self.shared.info
        now = info.base_image if info is not None else ""
        note = info.extra.get("base_image_note", "") if info is not None else ""
        self.base_note.set(
            (f"Without one, this uses {now}" + (f": {note}" if note else "") + ".\n"
             if now else "")
            + "Leave it blank unless a dependency won't build. An older Python often "
              "fixes an old project.")

    def _show_failure(self) -> None:
        """Said again on every refresh, since what visitors see can change."""
        tail = progress.last_lines(self.log.get("1.0", "end"))
        shown = progress.failure(self._run, self._code, self.shared.live, tail,
                                 self._cut_off)
        if shown == self._failure_shown:
            return
        self._failure_shown = shown
        self.fail_title.set(f"{progress.SYMBOLS[progress.FAILED]}  {shown.title}")
        self.fail_effect.set(shown.effect)
        self.fail_caption.set(shown.caption)
        self.fail_advice.set(shown.advice)
        # Long lines wrap, so count them as the rows they'll take.
        lines = sum(1 + len(line) // 90 for line in shown.excerpt.splitlines())
        self.fail_text.configure(height=max(2, min(9, lines)))
        _fill_text(self.fail_text, shown.excerpt)

    # -- publishing -------------------------------------------------------
    def _open_live(self) -> None:
        if self.shared.plan.live_address:
            backend.open_in_browser(self.shared.plan.live_address)

    def _deploy(self) -> None:
        plan = self.shared.plan
        if (self.shared.info is None or not plan.publish_ready
                or self.handle is not None):
            return
        # Published as the folder is now, not as it was when it was picked.
        self.app_tab.recheck(self._deploy_checked)

    def _deploy_checked(self, error) -> None:
        if error is not None:
            messagebox.showerror("This can't be published as it is now",
                                 error.full_text())
            return
        plan = self.shared.plan
        if not plan.publish_ready:
            messagebox.showinfo("Your project has changed", plan.publish_reason)
            return
        if plan.needs_confirm:
            was = self.shared.live.project_dir or "a folder it didn't record"
            up = self.shared.live.health == "responding"
            if not ask(self, plan.publish_label.rstrip("…") + "?",
                       f"The dashboard that's {'live' if up else 'here'} now was "
                       f"published from:\n{was}\n\nPublishing will replace it with:\n"
                       f"{self.shared.project_dir}\n\n"
                       + ("The current one keeps running while the new one is built. "
                          "If the new one doesn't start, the current one is put back. "
                          if up else "")
                       + "Once the new one starts, the old one is gone. To bring it "
                         "back you'd publish its folder again.",
                       "Replace it", "Keep the current one"):
                return
        mounting = self.shared.data_mode == "mount"
        try:
            handle = backend.start_deploy(
                self.shared.project_dir,
                data_dir=self.shared.data_dir if mounting else "",
                data_subdir=self.shared.data_subdir,
                # Only meaningful when the project has its own data folder;
                # the shell needs to be told explicitly rather than asked on
                # a terminal the GUI doesn't have.
                bundle_data=not mounting and self.shared.info.has_data_dir,
                entry_file=self.shared.entry_file,
                framework=self.shared.framework,
                container_port=self.port_var.get().strip(),
                base_image=self.base_image_var.get().strip())
        except backend.AlreadyRunning as exc:
            self._attach(exc.handle)
            messagebox.showinfo(
                "Already publishing",
                f"{exc}\n\nIts progress is shown here now. Yours hasn't been "
                "started; publish again when this one has finished.")
            return
        except backend.BackendError as exc:
            messagebox.showerror("Publishing couldn't start", exc.full_text())
            return
        self._attach(handle)

    def _describe(self, handle: backend.RunHandle) -> None:
        """Make the views be about this publish."""
        self.note.set("")
        self._failure_shown = None
        self._run = progress.read_run(handle.progress_text())
        self.shared.build_project = str(handle.request.get("project_dir", ""))

    def _attach(self, handle: backend.RunHandle) -> None:
        """Follow a publish: one just started, or one already under way."""
        self.handle = handle
        self._stopping = False
        _fill_text(self.log, "")
        self._describe(handle)
        self.output.show(False)
        self.shared.build = "building"
        self.shared.changed()
        self.cancel_btn.configure(state="normal")
        self.tailer = runner.LogTailer(
            handle,
            on_line=lambda chunk: runner.append_to_text(self.log, chunk),
            on_finish=self._finished)
        self.tailer.start(self.after)
        self._tick()

    def _tick(self) -> None:
        if self.tailer is None or self.handle is None:
            return
        self._run = run = progress.read_run(self.handle.progress_text())
        name = os.path.basename(self.shared.build_project.rstrip("/"))
        self.build_title.set(f"Publishing {name}")
        now = time.time()
        self.elapsed.set("Stopping…" if self._stopping else
                         progress.headline(run, now - self.tailer.started_at))
        rows = progress.rows(run, now)
        at = next((i for i, row in enumerate(rows)
                   if row.level == progress.WORKING), None)
        self.bar.configure(value=0 if at is None else (at + .5) / len(rows))
        for i, (text, took) in enumerate(self.step_labels):
            row = rows[i] if i < len(rows) else None
            text.configure(
                text=f"{progress.SYMBOLS[row.level]}  {row.text}" if row else "",
                style=f"{row.level}.Status.TLabel" if row else "TLabel")
            took.configure(text=progress.clock(row.seconds)
                           if row and row.seconds is not None else "")
        self._tick_id = self.after(1000, self._tick)

    def _finished(self, code: int) -> None:
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None
        handle, stopping = self.handle, self._stopping
        self.handle = None
        self.tailer = None
        self._stopping = False
        if handle is not None:
            backend.mark_seen(handle)
            self._run = progress.read_run(handle.progress_text())
            self._took = (handle.ended() or time.time()) - handle.started
        self._code, self._cut_off = code, False
        stopped = code != 0 and (stopping or code in progress.STOP_CODES)
        self.shared.build = "done" if code == 0 else "" if stopped else "failed"
        if stopping:
            self.note.set("Publishing was stopped. The bar at the top shows what's "
                          "live now.")
        elif stopped:
            self.note.set("Publishing was stopped before it finished, from somewhere "
                          "other than this window. If you didn't stop it, the full "
                          "output may say why.")
        # What was live is about to be read again; until then, don't say
        # anything about it that this publish may have changed.
        self.shared.live = progress.Live(state="checking")
        self.shared.changed()
        self.on_deployed()
        self.on_finished()

    def _cancel(self) -> None:
        handle = self.handle
        if handle is None or not ask(
                self, "Stop publishing?",
                "What has been done so far is dropped, though the next publish may "
                "reuse some of it. A dashboard that's live now stays live.",
                "Stop publishing", "Carry on"):
            return
        # It can finish, or another can start, while the question is open.
        if self.handle is not handle:
            return
        self._stopping = True
        self.cancel_btn.configure(state="disabled")
        self.elapsed.set("Stopping…")

        def done(_result, error) -> None:
            if error is not None:
                self._stopping = False
                if self.handle is handle:
                    self.cancel_btn.configure(state="normal")
                messagebox.showerror("That didn't work", error.full_text())

        in_background(self, lambda: backend.cancel(handle), done)

    def show_last_failure(self, run: backend.RunHandle) -> None:
        """Report a publish that ended badly with no window open to say so."""
        _fill_text(self.log, runner.read_tail(run.log_path))
        self._describe(run)
        self._code = run.exit_code()
        self._cut_off = self._code in (None, *progress.STOP_CODES)
        backend.mark_seen(run)
        self.shared.build = "failed"
        self.shared.changed()

    def restore_overrides(self, port: str, base_image: str) -> None:
        self.port_var.set(port)
        self.base_image_var.set(base_image)


# --------------------------------------------------------------------------
# Tab 4 — manage
# --------------------------------------------------------------------------
class ManageTab(ttk.Frame):
    """Is it working, and if not, what to press. Everything else is folded."""

    # How often the tab re-checks itself while the researcher is looking at
    # it. Slow enough that the probes never queue up behind each other (a
    # wedged app makes each health check wait out its own timeouts), fast
    # enough that "it just came back" is visible without pressing anything.
    AUTO_REFRESH_MS = 30_000

    # The answer's colour. Anything not listed needs attention.
    VERDICT_LEVELS = {"ok": progress.DONE, "not-deployed": progress.TODO}
    # Where the app's own output is the next thing to read...
    READ_OUTPUT = ("crash-looping", "app-not-responding", "app-error")
    # ...and where starting it again is the next thing to do.
    RESTART_HELPS = ("stopped", "data-missing", "app-not-responding",
                     "proxy-cannot-reach-app", "unhealthy")

    def __init__(self, parent, shared: Shared) -> None:
        super().__init__(parent, padding=PAD)
        self.shared = shared
        self.columnconfigure(0, weight=1)

        self.headline = tk.StringVar(value="Checking…")
        self.headline_label = ttk.Label(self, textvariable=self.headline,
                                        wraplength=640, justify="left",
                                        style="todo.Title.TLabel")
        self.headline_label.grid(row=0, column=0, sticky="w")
        self.status = tk.StringVar()
        WrapLabel(self, textvariable=self.status, wraplength=620,
                  justify="left").grid(row=1, column=0, sticky="w", pady=(4, 0))

        row = ttk.Frame(self)
        row.grid(row=2, column=0, sticky="w", pady=(PAD, 0))
        # Label switches to "Start" when the container is stopped: `docker
        # restart` starts a stopped container perfectly well, but a button
        # offering to "restart" something a researcher just stopped reads as
        # though it will do nothing.
        self.restart_label = tk.StringVar(value="Restart")
        self.restart_btn = ttk.Button(row, textvariable=self.restart_label,
                                      command=lambda: self._do("restart"))
        self.stop_btn = ttk.Button(row, text="Stop", command=lambda: self._do("stop"))
        self.report_btn = ttk.Button(row, text="Save a report",
                                     command=lambda: _save_report(self, self.report_btn))
        for column, button in enumerate((self.restart_btn, self.stop_btn, self.report_btn)):
            button.grid(row=0, column=column, padx=(0, PAD))

        checked = ttk.Frame(self)
        checked.grid(row=3, column=0, sticky="w", pady=(6, PAD))
        self.checked_at = tk.StringVar(value="")
        ttk.Label(checked, textvariable=self.checked_at,
                  style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.check_btn = ttk.Button(checked, text="Check now", style="Toolbutton",
                                    command=self.refresh)
        self.check_btn.grid(row=0, column=1, padx=(PAD, 0))

        # -- what your app printed
        self.logs_fold = Fold(self, "What your app printed",
                              on_open=self._show_logs, grows=True)
        self.logs_fold.grid(row=4, column=0, sticky="nsew")
        box = self.logs_fold.body
        box.rowconfigure(0, weight=1)
        self.logs = tk.Text(box, height=12, wrap="none", state="disabled",
                            font="DashOutput")
        self.logs.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(box, orient="vertical", command=self.logs.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.logs.configure(yscrollcommand=bar.set)
        log_buttons = ttk.Frame(box)
        log_buttons.grid(row=1, column=0, sticky="w", pady=(PAD, 0))
        self.logs_btn = ttk.Button(log_buttons, text="Show latest",
                                   command=self._show_logs)
        self.logs_btn.grid(row=0, column=0)
        self.save_logs_btn = ttk.Button(log_buttons, text="Save to a file…",
                                        command=self._save_logs)
        self.save_logs_btn.grid(row=0, column=1, padx=PAD)

        # The dashboard's address, and the way to put it on the researcher's
        # own domain name with HTTPS. Everything except pointing the name at
        # this server happens here: Check is read-only and unprivileged, and
        # "Use this name" runs bootstrap.sh --set-domain, which gets the
        # certificate before changing anything — so a failure leaves the
        # dashboard exactly where it was.
        web_fold = self.web_fold = Fold(self, "Web address and HTTPS")
        web_fold.grid(row=5, column=0, sticky="ew")
        web_box = web_fold.body
        web_box.columnconfigure(0, weight=0)
        web_box.columnconfigure(1, weight=1)
        self.web_summary = tk.StringVar(value="Checking…")
        WrapLabel(web_box, textvariable=self.web_summary, wraplength=560,
                  justify="left").grid(row=0, column=0, columnspan=3, sticky="ew")
        ttk.Label(web_box, text="Your domain name:").grid(
            row=1, column=0, sticky="w", pady=(PAD, 0))
        self.domain_var = tk.StringVar()
        domain_entry = ttk.Entry(web_box, textvariable=self.domain_var, width=32)
        domain_entry.grid(row=1, column=1, sticky="ew", padx=PAD, pady=(PAD, 0))
        domain_entry.bind("<Return>", lambda _e: self._check_domain())
        self.check_domain_btn = ttk.Button(web_box, text="Check",
                                           command=self._check_domain)
        self.check_domain_btn.grid(row=1, column=2, pady=(PAD, 0))
        self.domain_result = tk.StringVar(value="")
        WrapLabel(web_box, textvariable=self.domain_result, wraplength=560,
                  justify="left", style="Muted.TLabel").grid(
            row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        use = ttk.Frame(web_box)
        use.grid(row=3, column=0, columnspan=3, sticky="w", pady=(PAD, 0))
        self.use_domain_btn = ttk.Button(use, text="Use this name with HTTPS",
                                         command=self._use_domain, state="disabled")
        self.use_domain_btn.grid(row=0, column=0)
        self.clear_domain_btn = ttk.Button(use, text="Stop using this name",
                                           command=self._clear_domain, state="disabled")
        self.clear_domain_btn.grid(row=0, column=1, padx=(PAD, 0))
        # The name that last passed Check. "Use this name" works only for that
        # exact name, so editing the field after a check disables it again.
        self._checked_domain = ""
        self._https_name = ""
        # The name Jetstream2 gave this server: None until it's been asked for.
        self._own_name: str | None = None
        self._own_name_missing = False
        self._domain_busy = False
        self._web_address_shown = False
        self.domain_var.trace_add("write", lambda *_: self._update_domain_buttons())
        # The name last checked here, so it survives closing the app while a
        # DNS change propagates. Only fills an empty field; when HTTPS is on,
        # _apply_web_address shows the name actually in use instead.
        self.domain_var.set(backend.last_domain())

        # One shared password, asked for by nginx (password.sh). Shown as it's
        # typed: it's for sending to other people, so it has to be readable.
        self.password_fold = Fold(self, "Password")
        self.password_fold.grid(row=6, column=0, sticky="ew")
        password_box = self.password_fold.body
        password_box.columnconfigure(0, weight=0)
        password_box.columnconfigure(1, weight=1)
        self.password_summary = tk.StringVar(value="Checking…")
        WrapLabel(password_box, textvariable=self.password_summary, wraplength=560,
                  justify="left").grid(row=0, column=0, columnspan=3, sticky="ew")
        self.password_label = tk.StringVar(value="Password:")
        ttk.Label(password_box, textvariable=self.password_label).grid(
            row=1, column=0, sticky="w", pady=(PAD, 0))
        self.password_var = tk.StringVar()
        password_entry = ttk.Entry(password_box, textvariable=self.password_var, width=32)
        password_entry.grid(row=1, column=1, sticky="ew", padx=PAD, pady=(PAD, 0))
        password_entry.bind("<Return>", lambda _e: self._set_password())
        buttons = ttk.Frame(password_box)
        buttons.grid(row=1, column=2, pady=(PAD, 0))
        self.set_password_btn = ttk.Button(buttons, text="Turn on", state="disabled",
                                           command=self._set_password)
        self.set_password_btn.grid(row=0, column=0)
        self.clear_password_btn = ttk.Button(buttons, text="Turn off", state="disabled",
                                             command=self._clear_password)
        self.clear_password_btn.grid(row=0, column=1, padx=(PAD, 0))
        self.password_result = tk.StringVar(value="")
        WrapLabel(password_box, textvariable=self.password_result, wraplength=560,
                  justify="left", style="Muted.TLabel").grid(
            row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self._password_on: bool | None = None      # None until it's been read
        self._password_busy = False

        # Storage: the free space is in the title, so it's seen without
        # opening this, and the button that helps is beside the number.
        self.disk_fold = Fold(self, "Storage")
        self.disk_fold.grid(row=7, column=0, sticky="ew")
        disk_box = self.disk_fold.body
        self.disk_summary = tk.StringVar(value="Checking…")
        WrapLabel(disk_box, textvariable=self.disk_summary, wraplength=560,
                  justify="left").grid(row=0, column=0, sticky="w")
        self.cleanup_btn = ttk.Button(disk_box, text="Free up space",
                                      command=self._cleanup)
        self.cleanup_btn.grid(row=1, column=0, sticky="w", pady=(PAD, 0))

        # The detail behind the headline, for reading out when asking for
        # help. It's in the report too.
        detail_fold = Fold(self, "Technical details")
        detail_fold.grid(row=8, column=0, sticky="ew")
        detail_box = ttk.Frame(detail_fold.body)
        detail_box.grid(row=0, column=0, sticky="w")
        self._detail_vars: dict[str, tk.StringVar] = {}
        for i, (key, caption) in enumerate(self.DETAIL_ROWS):
            ttk.Label(detail_box, text=caption).grid(row=i, column=0, sticky="w", padx=(0, PAD))
            var = tk.StringVar(value="—")
            self._detail_vars[key] = var
            ttk.Label(detail_box, textvariable=var, font="DashOutput").grid(
                row=i, column=1, sticky="w")

        self.url = ""
        self._health_pending = False
        self._health_again = False
        # The verdict last shown, so its output is opened once and not again
        # each time the researcher closes it.
        self._verdict = ""
        # While these run, a check that finishes mustn't hand back the buttons
        # that started them.
        self._action_busy = False
        self._cleanup_busy = False
        self.on_changed = lambda: None
        self._auto_job: str | None = None
        self.refresh()
        self._schedule_auto()

    # Porcelain key -> caption. Ordered as someone would read down them when
    # working out what is wrong: what is running, then how it is served, then
    # what it is consuming.
    DETAIL_ROWS = (
        ("state", "Container"),
        ("docker_health", "Health check"),
        ("restarts", "Restarts"),
        ("serving", "Served by"),
        ("probes", "Responding"),
        ("autoheal", "Auto-restart"),
        ("mem_usage", "Memory"),
        ("root_disk", "Disk"),
    )

    def refresh(self, quiet: bool = False) -> None:
        """Kick off a health and storage check on a worker thread.

        Not run inline: ``manage.sh health`` makes several HTTP probes and
        samples ``docker stats``, and each probe waits out its own timeout
        when something is wedged — which is exactly when a researcher presses
        Check now. Inline, that would freeze the window for the better part of a
        minute and look like the GUI itself had hung.

        ``quiet`` is for the automatic poll: it leaves the previous reading on
        screen instead of blanking it to "Checking…" every 30 seconds, which
        otherwise makes a perfectly healthy dashboard look like it is
        constantly being re-diagnosed.
        """
        if self._health_pending:
            # The one under way may have looked before whatever just changed.
            self._health_again = self._health_again or not quiet
            return
        self._health_pending = True
        if not quiet:
            self.check_btn.configure(state="disabled", text="Checking…")

        def work() -> dict:
            # Both from one worker, so the tab can never show a verdict and a
            # disk figure taken at meaningfully different times.
            payload: dict = {}
            try:
                payload["health"] = backend.health()
            except backend.BackendError as exc:
                payload["health"] = {"verdict": "", "detail": str(exc)}
            try:
                payload["disk"] = backend.disk()
            except backend.BackendError:
                # Storage is secondary. A failure here must not cost the
                # researcher the health verdict, which is the reason they
                # opened this tab.
                payload["disk"] = {}
            if not payload["health"]:
                # manage.sh unavailable or it failed outright. Fall back to
                # the simpler status call rather than showing nothing.
                payload["status"] = backend.container_status()
            return payload

        in_background(self, work, self._apply_health)

    def _schedule_auto(self) -> None:
        """Queue the next automatic poll, replacing any already queued."""
        if self._auto_job is not None:
            self.after_cancel(self._auto_job)
        self._auto_job = self.after(self.AUTO_REFRESH_MS, self._auto_tick)

    def _auto_tick(self) -> None:
        """The periodic check.

        Skipped entirely when this tab isn't the one on screen: the probes
        cost a second or two of a wedged app's timeouts, and there is no
        reason to spend that on a tab nobody is looking at. The timer keeps
        running either way, so switching back to this tab shows a current
        reading within one interval.
        """
        if self.winfo_ismapped():
            self.refresh(quiet=True)
        self._schedule_auto()

    def _apply_health(self, payload, error) -> None:
        """Show a finished check."""
        self._health_pending = False
        self.check_btn.configure(state="normal", text="Check now")
        if self._health_again:
            self._health_again = False
            self.refresh(quiet=True)
        if error is not None:
            self._say(progress.ATTENTION, "Couldn't check on your dashboard", str(error))
            return
        health = payload["health"]
        self._apply_disk(payload["disk"])
        self.checked_at.set(f"Checked {time.strftime('%H:%M')}. "
                            "Checks again every 30 seconds.")
        if not health:
            self._apply_status_fallback(payload.get("status") or {})
            return

        verdict = health.get("verdict", "")
        detail = backend.HEALTH_ADVICE.get(verdict) or health.get("detail", "")
        self.url = health.get("url", "") if verdict in ("ok", "unhealthy") else ""
        button = ("Start" if health.get("state") in ("exited", "created", "paused")
                  else "Restart")
        if verdict == "data-missing":
            detail = detail.format(folder=health.get("data_missing", ""), button=button)

        headline = backend.HEALTH_HEADLINES.get(verdict, "")
        if verdict == "ok":
            detail = ("Visitors can use it. If it reads data files that have changed, "
                      "press Restart to have it read them again.")
        elif verdict == "not-deployed":
            detail = "Use steps 1 to 3 to publish your dashboard."
        elif verdict == "stopped":
            detail = "It stays stopped, even after a reboot, until you press Start."
        elif not headline:
            headline, detail = "Couldn't work out how your dashboard is", detail or ""
        self._say(self.VERDICT_LEVELS.get(verdict, progress.ATTENTION),
                  headline.rstrip("."), detail)
        self.restart_btn.configure(style="Accent.TButton" if verdict in self.RESTART_HELPS
                                   else "TButton")
        if verdict != self._verdict:
            self._verdict = verdict
            if verdict in self.READ_OUTPUT:
                self.logs_fold.show(True)

        proxied = health.get("proxy_enabled") == "1"
        https = (health.get("url", "") or "").startswith("https://")
        serving = (f"nginx on port {'443 (HTTPS; port 80 redirects)' if https else '80'}"
                   f" → app on {health.get('app_bind', '?')}"
                   if proxied else
                   f"app directly on {health.get('app_bind', '?')} (no web server in front)")
        # HTTP codes as-is: they are the single most useful thing to quote
        # when asking for help, and 000 (nothing answered at all) is a
        # meaningfully different symptom from 502.
        probes = f"app {health.get('app_http', '?')}"
        if proxied:
            probes += (f" · nginx {health.get('nginx_http', '?')}"
                       f" · public {health.get('public_http', '?')}")

        values = dict(health)
        values["serving"] = serving
        values["probes"] = probes
        for key, var in self._detail_vars.items():
            var.set(values.get(key) or "—")

        self._apply_web_address(health.get("url", "") or self.url)
        self._apply_password(health.get("password", ""), health.get("url", ""))
        self.restart_label.set(button)
        self._apply_container_state(health.get("state", ""))

    def _say(self, level: str, headline: str, detail: str) -> None:
        """The answer at the top of the tab."""
        self.headline_label.configure(style=f"{level}.Title.TLabel")
        self.headline.set(f"{progress.SYMBOLS[level]}  {headline}")
        self.status.set(detail)
        _refit(self)

    def _apply_disk(self, disk: dict[str, str]) -> None:
        """Render the storage line. UI thread only.

        The wording is the point of this panel. "9GB free" means nothing to
        someone who has never watched a build run out of it, so a low reading
        says what it will cost them and what to press.
        """
        if not disk:
            self.disk_fold.set_title("Storage")
            self.disk_summary.set("Storage information isn't available.")
            self.cleanup_btn.configure(state="disabled")
            return
        if self._cleanup_busy:
            return

        low, free = disk.get("low_disk") == "1", disk.get("root_free_gb") or ""
        self.disk_fold.set_title(
            "Storage" + (f": {free} GB free" if free else "")
            + (f"  {progress.SYMBOLS[progress.ATTENTION]} getting full" if low else ""))
        summary = disk.get("root_summary") or "unknown"
        reclaimable = disk.get("cache_reclaimable") or ""
        images_reclaimable = disk.get("images_reclaimable") or ""
        app_size = disk.get("app_image_size") or ""

        line = f"Disk: {summary}."
        if app_size:
            line += f"  Your dashboard's image is {app_size}."
        if reclaimable or images_reclaimable:
            line += (f"\nCan be freed up: {images_reclaimable or '0B'} of old layers, "
                     f"{reclaimable or '0B'} of build cache.")

        if low:
            threshold = disk.get("low_disk_threshold_gb", "15")
            line += (f"\n\nThis is tight — a large build wants more than {threshold}GB and "
                     "can fail partway through with a confusing error. Freeing up space "
                     "now is worthwhile.")
        self.disk_summary.set(line)
        self.cleanup_btn.configure(state="normal")

    def _cleanup(self) -> None:
        """Reclaim disk space, on a worker thread with the button disabled.

        Pruning a large build cache is disk-bound and can take minutes, so
        this cannot run inline. The confirmation spells out the one real
        consequence — a slower next publish — rather than asking a researcher
        to reason about what a dangling layer is.
        """
        if not ask(self, "Free up space?",
                   "This removes leftover pieces of previous builds and build "
                   "cache nothing uses any more.\n\nYour dashboard keeps running "
                   "and is not affected, and publishing it again stays as quick as "
                   "before.", "Free up space"):
            return

        self._cleanup_busy = True
        self.cleanup_btn.configure(state="disabled")
        self.disk_summary.set("Freeing up space… this can take a few minutes.")

        def done(result, error) -> None:
            self._cleanup_busy = False
            self.cleanup_btn.configure(state="normal")
            self.refresh()
            if error is not None:
                messagebox.showerror("That didn't work", error.full_text())
                return
            freed = result.get("freed_gb", "")
            summary = result.get("root_summary", "")
            if freed and freed != "0":
                messagebox.showinfo(
                    "Space freed",
                    f"Reclaimed about {freed}GB.\n\nThe disk is now {summary}.")
            else:
                messagebox.showinfo(
                    "Nothing left to free",
                    "There was nothing significant to clean up.\n\n"
                    f"The disk is {summary}.")

        in_background(self, backend.cleanup, done)

    # domain.sh's reason enum -> what to tell the researcher. The app never
    # parses domain.sh's sentences; it renders the enum from this table.
    DOMAIN_REASONS = {
        "ok": "{domain} points to this server ({public_ip}). You can use it.",
        "empty": "Type your domain name first, such as dashboard.example.org.",
        "invalid_name": "That isn't a domain name. Type just the name, such as "
                        "dashboard.example.org, without https:// or a slash.",
        "is_ip": "That's an IP address. HTTPS needs a domain name pointed at this "
                 "server, such as dashboard.example.org.",
        "not_resolving": "{domain} doesn't exist in DNS yet. Whoever manages your "
                         "domain needs to add an A record pointing it at this "
                         "server's IP address. A new record can take up to an hour "
                         "to appear; check again then.",
        "points_elsewhere": "{domain} points to {resolves_to}, not this server "
                            "({public_ip}). Its A record needs to say {public_ip}. "
                            "A change can take up to an hour to appear.",
        "ipv6_elsewhere": "{domain} also has an IPv6 (AAAA) record, pointing to "
                          "{resolves_to}, which isn't this server. Ask whoever "
                          "manages your domain to delete the AAAA record and keep "
                          "the A record.",
        "public_ip_unknown": "Couldn't work out this server's public address to "
                             "compare with. It may not have internet access right "
                             "now; try again in a minute.",
    }

    def _apply_web_address(self, url: str) -> None:
        """Show the current address and which domain actions apply. UI thread."""
        if self._domain_busy:
            return
        first_reading = not self._web_address_shown
        if url.startswith("https://"):
            self._https_name = url[len("https://"):].strip("/")
            # The name in use replaces whatever was last checked — but only on
            # the first reading after the app opens (or into an empty field):
            # this runs on every 30-second refresh, and must never overwrite a
            # new name someone is typing to switch to.
            if not self._web_address_shown or not self.domain_var.get().strip():
                self.domain_var.set(self._https_name)
            self.web_summary.set(
                f"Your dashboard is served at {url} with HTTPS. Its certificate "
                "renews automatically. Plain http:// addresses, including this "
                "server's IP, redirect to it.")
        else:
            self._https_name = ""
            where = url or "this server's IP address"
            text = f"Your dashboard's address is {where}. "
            warning = progress.http_warning(url)
            if warning:
                text += warning + "\n\n"
            if self._own_name:
                ready = self.domain_var.get().strip() == self._own_name
                text += (f"This server already has a name you can use: {self._own_name}. "
                         + ("Press Use this name with HTTPS." if ready else
                            "Type it below and press Check.")
                         + "\n\nTo use a name of your own instead, ")
            elif self._own_name_missing:
                text += ("Your server has a name you can use. In Exosphere, open this "
                         "server's page, copy Hostname under Credentials, paste it "
                         "below and press Check.\n\nTo use a name of your own instead, ")
            else:
                text += "To use your own domain name with HTTPS, "
            self.web_summary.set(
                text + "point it at this server (an A record with this server's IP "
                "address), type it below and press Check.")
            if url and self._own_name is None:
                self._find_own_name(url)
        if url and first_reading:
            self._web_address_shown = True
        self._update_domain_buttons()

    def _find_own_name(self, url: str) -> None:
        """Offer the server's own name, ready to use, in an empty box."""
        self._own_name = ""

        def done(name, error) -> None:
            if error is not None or not name:
                # Jetstream2 can still have an address down as the server that
                # used it before. Exosphere shows the right name.
                self._own_name_missing = True
                if not self._https_name:
                    self._apply_web_address(url)
                return
            self._own_name_missing = False
            self._own_name = name
            if not self._https_name and not self.domain_var.get().strip():
                # It was found by looking up this server's address, and
                # checked to point back here: the same as pressing Check.
                self._checked_domain = name
                self.domain_var.set(name)
            if not self._https_name:
                self._apply_web_address(url)

        in_background(self, backend.own_name, done)

    def _update_domain_buttons(self) -> None:
        if self._domain_busy:
            for btn in (self.check_domain_btn, self.use_domain_btn, self.clear_domain_btn):
                btn.configure(state="disabled")
            return
        typed = self.domain_var.get().strip().lower().rstrip(".")
        self.check_domain_btn.configure(state="normal")
        ready = bool(typed) and typed == self._checked_domain and typed != self._https_name
        self.use_domain_btn.configure(state="normal" if ready else "disabled")
        self.clear_domain_btn.configure(state="normal" if self._https_name else "disabled")

    def _run_domain_job(self, start_text: str, job, on_done) -> None:
        """Run a domain call on a worker thread, with the buttons disabled."""
        self._domain_busy = True
        self._update_domain_buttons()
        self.domain_result.set(start_text)

        def done(result, error) -> None:
            self._domain_busy = False
            on_done({"ok": result} if error is None else {"error": error.full_text()})
            self._update_domain_buttons()

        in_background(self, job, done)

    def _check_domain(self) -> None:
        name = self.domain_var.get().strip()
        self._checked_domain = ""

        def done(outcome: dict) -> None:
            if "error" in outcome:
                self.domain_result.set(outcome["error"])
                return
            result = outcome["ok"]
            template = self.DOMAIN_REASONS.get(result.get("reason", ""),
                                               "Couldn't check that name: {reason}")
            self.domain_result.set(template.format(
                domain=result.get("domain", name), reason=result.get("reason", ""),
                resolves_to=result.get("resolves_to", "") or "nowhere",
                public_ip=result.get("public_ip", "") or "this server's address"))
            if result.get("domain_ok") == "1":
                self._checked_domain = result.get("domain", name.lower())
                backend.remember_domain(self._checked_domain)
                if self._checked_domain == self._https_name:
                    self.domain_result.set(
                        f"{self._checked_domain} is already this dashboard's "
                        "address, and still points here correctly.")

        self._run_domain_job("Checking…", lambda: backend.check_domain(name), done)

    def _use_domain(self) -> None:
        name = self._checked_domain
        if not name or not ask(
                self, "Use this name with HTTPS?",
                f"Your dashboard will be served at https://{name}/\n\n"
                "This gets a free certificate from Let's Encrypt and restarts the "
                "web server, which takes a minute or two. Anyone using the "
                "dashboard right now is disconnected for a moment and will need "
                "to reload the page.\n\nThe name goes on a public list of "
                "certificates for good, so check that you're happy for anyone to "
                "see it.\n\nIf anything goes wrong, nothing is "
                "changed and the dashboard stays at its current address.",
                "Use this name"):
            return

        def done(outcome: dict) -> None:
            if "error" in outcome:
                self.domain_result.set("HTTPS wasn't set up; the dashboard is "
                                       "unchanged. The reason is in the message.")
                messagebox.showerror("HTTPS wasn't set up", outcome["error"])
            else:
                self.domain_result.set(f"Done. Your dashboard is at https://{name}/")
                messagebox.showinfo("Your dashboard has a new address",
                                    f"Your dashboard is now at\n\nhttps://{name}/\n\n"
                                    "The old http:// address redirects there.")
                self._checked_domain = ""
            self.refresh()
            self.on_changed()      # the address to copy, at the top

        self._run_domain_job("Setting up HTTPS… this takes a minute or two.",
                             lambda: backend.set_domain(name), done)

    def _clear_domain(self) -> None:
        name = self._https_name
        if not name or not ask(
                self, "Stop using this name?",
                f"Your dashboard will stop being served at https://{name}/ and "
                "go back to this server's IP address, over plain http://.\n\n"
                "The web server restarts, so anyone using the dashboard is "
                "disconnected for a moment. The certificate is kept, so using "
                "the name again later is quick.", "Stop using it", "Keep it"):
            return

        def done(outcome: dict) -> None:
            if "error" in outcome:
                self.domain_result.set("The name is still in use. The reason is "
                                       "in the message.")
                messagebox.showerror("That didn't work", outcome["error"])
            else:
                self.domain_result.set("Done. Your dashboard is back on this "
                                       "server's IP address.")
                self._https_name = ""
            self.refresh()
            self.on_changed()      # the address to copy, at the top

        self._run_domain_job("Switching back to the IP address…",
                             backend.clear_domain, done)

    def _apply_password(self, state: str, url: str) -> None:
        """Show whether visitors are asked for a password. UI thread."""
        if self._password_busy or state not in ("on", "off"):
            return
        on = self._password_on = state == "on"
        self.password_fold.set_title(f"Password: {state}")
        if on:
            text = ("Visitors are asked for a password before they see your dashboard. "
                    f"The username is always {progress.PASSWORD_USER}. The password "
                    "can't be shown again, so if it's forgotten, set a new one. That "
                    "signs everyone out.")
        else:
            text = ("Anyone with the link can see your dashboard. To limit it to people "
                    "you choose, set a password to share with them. It keeps the public "
                    "out, but it isn't strong enough for confidential data.")
        if url.startswith("http://"):
            text += ("\n\nYour dashboard's address is http://, so the password could be "
                     "read on its way over the internet. Turning on HTTPS, above, "
                     "prevents that.")
        self.password_summary.set(text)
        self.password_label.set("New password:" if on else "Password:")
        self.set_password_btn.configure(text="Change" if on else "Turn on")
        self._update_password_buttons()

    def _update_password_buttons(self) -> None:
        ready = self._password_on is not None and not self._password_busy
        self.set_password_btn.configure(state="normal" if ready else "disabled")
        self.clear_password_btn.configure(
            state="normal" if ready and self._password_on else "disabled")

    def _set_password(self) -> None:
        if self._password_on is None or self._password_busy:
            return
        password = self.password_var.get()
        problem = progress.password_problem(password)
        if problem:
            self.password_result.set(problem)
            return
        if not ask(self, "Change the password?" if self._password_on else "Ask for a password?",
                   "The web server restarts, so anyone using the dashboard is disconnected "
                   "for a moment, and has to sign in with the new password.",
                   "Change it" if self._password_on else "Turn it on"):
            return
        self._run_password_job(
            password, "Setting the password…",
            "Done. Send people the link, and these to sign in with:\n"
            f"Username: {progress.PASSWORD_USER}\nPassword: {password}")

    def _clear_password(self) -> None:
        if not self._password_on or self._password_busy or not ask(
                self, "Turn off the password?",
                "Anyone with the link will be able to see your dashboard. The web server "
                "restarts, so anyone using it now is disconnected for a moment.",
                "Turn it off", "Keep it"):
            return
        self._run_password_job("", "Turning off the password…",
                               "Done. Anyone with the link can see your dashboard.")

    def _run_password_job(self, password: str, start_text: str, done_text: str) -> None:
        self._password_busy = True
        self._update_password_buttons()
        self.password_result.set(start_text)

        def done(_result, error) -> None:
            self._password_busy = False
            if error is None:
                self.password_result.set(done_text)
                self.password_var.set("")
                self._apply_password("on" if password else "off", self.url)
            else:
                self.password_result.set("Nothing was changed. The reason is in the message.")
                messagebox.showerror("That didn't work", error.full_text())
            self._update_password_buttons()
            self.refresh()
            self.on_changed()      # who can see it, at the top

        in_background(self, lambda: backend.set_password(password), done)

    def _save_logs(self) -> None:
        """Write the app's recent output to a file the researcher chooses."""
        def done(out, error) -> None:
            if error is not None:
                messagebox.showerror("That didn't work", error.full_text())
                return
            _roomy_chooser(self)
            path = filedialog.asksaveasfilename(
                title="Save your app's output",
                defaultextension=".txt",
                initialfile=f"dashboard-log-{time.strftime('%Y%m%d-%H%M%S')}.txt")
            if not path:
                return
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(out)
            except OSError as exc:
                messagebox.showerror("Could not save", str(exc))
                return
            messagebox.showinfo("Saved", f"Your app's output was saved to:\n{path}")

        _with_button(self, self.save_logs_btn, "Reading…",
                          lambda: backend.manage("logs"), done)

    def _apply_status_fallback(self, st: dict[str, str]) -> None:
        """The pre-health display, for when manage.sh health isn't usable."""
        state, health = st.get("state", "unknown"), st.get("health", "unknown")
        self.url = st.get("url", "")
        if state in ("unknown", "docker-down"):
            said = (progress.ATTENTION, "Couldn't check on your dashboard",
                    backend.HEALTH_ADVICE["docker-down"])
        elif state == "absent":
            said = (progress.TODO, "Nothing is published yet",
                    "Use steps 1 to 3 to publish your dashboard.")
        elif health == "responding":
            said = (progress.DONE, "Your dashboard is running and answering", "")
        elif state == "running":
            said = (progress.ATTENTION, "Your dashboard isn't answering",
                    backend.HEALTH_ADVICE["app-not-responding"])
        else:
            said = (progress.ATTENTION, "Your dashboard is stopped",
                    "It stays stopped, even after a reboot, until you press Start.")
        self._say(*said)
        self.restart_label.set(
            "Start" if state in ("exited", "created", "paused") else "Restart")
        self._apply_container_state(state)

    def _apply_container_state(self, state: str) -> None:
        """Show only what applies: nothing to restart or stop if there's no
        dashboard, and nothing to stop if it's already stopped."""
        if self._action_busy:
            return
        exists = state not in ("", "absent", "unknown", "docker-down")
        for button, wanted in (
                (self.restart_btn, exists),
                (self.stop_btn, state in ("running", "restarting", "paused"))):
            button.configure(state="normal")
            if wanted:
                button.grid()
            else:
                button.grid_remove()

    def _do(self, action: str) -> None:
        if action == "stop" and not ask(
                self, "Stop the dashboard?",
                "Visitors will get an error page. It stays stopped, even after a "
                "reboot, until you press Start here.", "Stop it", "Leave it running"):
            return
        starting = self.restart_label.get() == "Start"
        self._action_busy = True
        self.restart_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self._say(progress.WORKING, "Stopping…" if action == "stop"
                  else "Starting…" if starting else "Restarting…", "")

        def done(_out, error) -> None:
            self._action_busy = False
            self.refresh()
            self.on_changed()
            if error is not None:
                messagebox.showerror("That didn't work", error.full_text())

        in_background(self, lambda: backend.manage(action), done)

    def _show_logs(self) -> None:
        def done(out, error) -> None:
            _fill_text(self.logs, out if error is None else error.full_text())

        _with_button(self, self.logs_btn, "Reading…",
                          lambda: backend.manage("logs"), done)


# --------------------------------------------------------------------------
class MainWindow(ttk.Frame):
    def __init__(self, root: tk.Tk) -> None:
        # Before any widget is built: a ttk style is read when a widget is
        # created, not re-read afterwards.
        _init_styles()
        super().__init__(root, padding=PAD)
        self.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        shared = Shared()
        self.shared = shared

        # -- what's live, above everything: it's the one fact that doesn't
        # belong to any single step, and the one a researcher most needs to
        # be sure of while preparing a change.
        self.rowconfigure(1, weight=1)      # the notebook
        live = ttk.Frame(self)
        live.grid(row=0, column=0, sticky="ew")
        live.columnconfigure(1, weight=1)
        self.live_strip = tk.Frame(live, width=6, bg=LEVEL_COLOURS[progress.TODO])
        self.live_strip.grid(row=0, column=0, rowspan=4, sticky="ns", padx=(0, PAD))
        self.live_line = tk.StringVar(value="Checking what's live…")
        self.live_label = ttk.Label(live, textvariable=self.live_line,
                                    style="Live.TLabel", justify="left")
        self.live_label.grid(row=0, column=1, sticky="w")
        self.address = tk.StringVar()
        # An entry that looks like text, so it can be selected: what "Copy
        # link" copies is lost when this app closes.
        plain = ttk.Style().lookup("TFrame", "background") or "white"
        self.address_entry = tk.Entry(
            live, textvariable=self.address, state="readonly", relief="flat",
            borderwidth=0, highlightthickness=0, readonlybackground=plain,
            font="TkDefaultFont")
        self.live_detail = tk.StringVar()
        self.detail_label = ttk.Label(live, textvariable=self.live_detail,
                                      style="Muted.TLabel", justify="left")
        self.relation_line = tk.StringVar(value="")
        self.relation_label = ttk.Label(live, textvariable=self.relation_line,
                                        justify="left")
        self.live_buttons = ttk.Frame(live)
        self.live_buttons.grid(row=0, column=2, rowspan=4, sticky="ne")
        self.live_open = ttk.Button(self.live_buttons, text="Open dashboard",
                                    command=self._open_live)
        self.live_copy = CopyButton(self.live_buttons,
                                    lambda: self.shared.plan.live_address)
        self.live_bar = live
        live.bind("<Configure>", lambda _e: self._fit_live_bar())

        nb = ttk.Notebook(self)
        nb.grid(row=1, column=0, sticky="nsew", pady=(PAD, 0))

        # Steps 1-3 are each wrapped in a page: its status line on top, the
        # step itself, and (for 1 and 2) a button to the next step.
        self.status_lines: dict[int, StatusLine] = {}
        self.next_buttons: dict[int, ttk.Button] = {}
        pages = []
        for index in (progress.APP, progress.DATA, progress.PUBLISH):
            page = ttk.Frame(nb, padding=(0, PAD, 0, 0))
            page.columnconfigure(0, weight=1)
            page.rowconfigure(1, weight=1)
            line = StatusLine(page)
            line.grid(row=0, column=0, sticky="ew", padx=PAD)
            self.status_lines[index] = line
            pages.append(page)

        self.app_tab = AppTab(pages[0], shared)
        self.data_tab = DataTab(pages[1], shared)
        # Tabs 1 and 2 scroll inside themselves. Tabs 3 and 4 are wrapped in a
        # height-filling scroller here, so their log panes still grow with the
        # window but nothing is out of reach on a short screen.
        publish_scroll = ScrollableFrame(pages[2], fill_height=True, padding=0)
        publish_scroll.body.columnconfigure(0, weight=1)
        publish_scroll.body.rowconfigure(0, weight=1)
        self.deploy_tab = DeployTab(publish_scroll.body, shared, self.app_tab)
        self.deploy_tab.grid(row=0, column=0, sticky="nsew")
        for page, tab in zip(pages, (self.app_tab, self.data_tab, publish_scroll)):
            tab.grid(row=1, column=0, sticky="nsew")
        for index, target, text in ((progress.APP, progress.DATA, "Next: Your data  →"),
                                    (progress.DATA, progress.PUBLISH, "Next: Publish  →")):
            btn = ttk.Button(pages[index], text=text, style="Accent.TButton",
                             command=lambda t=target: self.notebook.select(t))
            btn.grid(row=2, column=0, sticky="e", padx=PAD, pady=(0, PAD))
            self.next_buttons[index] = btn

        manage_page = ScrollableFrame(nb, fill_height=True, padding=0)
        manage_page.body.columnconfigure(0, weight=1)
        manage_page.body.rowconfigure(0, weight=1)
        self.manage_tab = ManageTab(manage_page.body, shared)
        self.manage_tab.grid(row=0, column=0, sticky="nsew")
        self.deploy_tab.on_deployed = self._after_deploy
        self.deploy_tab.on_finished = lambda: self.notebook.select(progress.PUBLISH)
        self.deploy_tab.on_https = self._show_https
        self.manage_tab.on_changed = self.refresh_live

        self.tab_names = ("1. Your app", "2. Your data", "3. Publish", "4. Manage")
        for page in (*pages, manage_page):
            nb.add(page, text="")
        self.notebook = nb

        shared.listeners.append(self._apply_plan)
        self._live_pending = False
        self._live_again = False
        self._live_failures = 0
        shared.changed()
        self.refresh_live()
        self._schedule_live()
        self._reopen()

        # The project's files change while this window is open, so look again
        # when the researcher comes back to it or moves between steps.
        self._rechecked_at = time.monotonic()
        nb.bind("<<NotebookTabChanged>>", lambda _e: self._recheck())
        root.bind("<FocusIn>", lambda e: self._recheck() if e.widget is root else None,
                  add="+")

    def _show_https(self) -> None:
        self.notebook.select(progress.MANAGE)
        self.manage_tab.web_fold.show(True)

    RECHECK_SECONDS = 5

    def _recheck(self) -> None:
        if time.monotonic() - self._rechecked_at < self.RECHECK_SECONDS:
            return
        self._rechecked_at = time.monotonic()
        self.app_tab.recheck()

    def _reopen(self) -> None:
        """Pick up where things stand: a publish under way, one that failed
        with no window open to say so, or else whatever is live.

        Without this the window comes back blank after every restart, even
        while a dashboard of the researcher's is serving — so the application
        appears to have forgotten something the instance plainly still knows.

        The first two come from the record of what was asked for. The live
        container can't answer for them: until a publish has succeeded, it
        describes the one before.
        """
        run = backend.last_run()
        running = backend.is_live_run(run)
        if running:
            self.deploy_tab._attach(run)
        in_background(self, lambda: self._gather(run, running), self._reopened)

    @staticmethod
    def _gather(run: backend.RunHandle | None, running: bool) -> dict:
        """What to reopen on. Worker thread: this runs manage.sh and a dry-run,
        which on a busy instance takes long enough to look like a hang.

        A project that can't be read any more is left out rather than
        reported. This only restores what can be re-entered by hand, and an
        error dialog at startup would be alarming out of proportion to that.
        """
        found: dict = {}
        want: dict | None = None
        if running:
            want = run.request
        else:
            dep = backend.Deployment()
            try:
                dep = backend.deployment()
            except backend.BackendError:
                pass
            if run is not None and not run.seen and run.exit_code() != 0:
                try:
                    ended = run.log_path.stat().st_mtime
                except OSError:
                    ended = run.started
                # Unless something has been published since, from a terminal.
                if _epoch(dep.deployed_at) <= ended:
                    found["failed"] = run
                    want = run.request
            if want is None:
                found["live"] = dep
                if not dep.can_restore:
                    return found
                want = {"project_dir": dep.project_dir, "data_dir": dep.data_dir,
                        "data_subdir": dep.data_subdir, "entry_file": dep.entry_file}
                # Only needed if it was forced; tried second, below.
                found["framework"] = dep.framework
        found["want"] = want

        # As it was published; failing that, with the framework spelled out;
        # failing that, detected afresh, in case the file has been renamed.
        entry = want.get("entry_file", "")
        framework = want.get("framework", "")
        for attempt in ((entry, framework), (entry, found.get("framework", "")), ("", "")):
            try:
                found["info"] = backend.inspect_project(
                    want.get("project_dir", ""), entry_file=attempt[0],
                    framework=attempt[1], data_subdir=want.get("data_subdir", ""))
                found["entry_file"], found["framework"] = attempt
                break
            except backend.BackendError:
                continue
        return found

    def _reopened(self, found, error) -> None:
        if error is not None:
            return
        failed = found.get("failed")
        if failed is not None and self.deploy_tab.handle is None:
            self.deploy_tab.show_last_failure(failed)
        # Anything picked in the meantime wins.
        if self.shared.chose or self.shared.project_dir:
            return

        dep = found.get("live")
        info = found.get("info")
        if info is None:
            if dep is not None and dep.project_dir and not dep.project_dir_exists:
                self.app_tab.show_missing(dep.project_dir)
        else:
            want = found["want"]
            path = want["project_dir"]
            if dep is not None:
                # The folder may have moved on since: the container records
                # where it was built from, not a copy of what was in it.
                message = ("This is the folder it was published from. If you've "
                           "changed anything in it since, publish again in step 3 "
                           "to put the changes live.")
            elif failed is not None:
                message = ("This is the project whose last publish didn't finish. "
                           "Step 3 shows why.")
            else:
                message = "This is the project being published now."
            self.app_tab.show_restored(
                path, info, message, found["entry_file"],
                want.get("data_subdir", ""), found["framework"])
            # Order matters: the data tab's mapping line needs shared.info,
            # which the app tab has just set.
            self.data_tab.show_restored(want.get("data_dir", ""))
            self.deploy_tab.restore_overrides(want.get("container_port", ""),
                                              want.get("base_image", ""))
        if failed is not None:
            self.notebook.select(progress.PUBLISH)

    # -- the live bar and the step cues -----------------------------------
    LIVE_REFRESH_MS = 30_000

    def _apply_plan(self) -> None:
        """Push the shared plan into every cue the window owns."""
        plan = self.shared.plan
        # A locked tab can't stay selected: move to the first open one. Before
        # locking anything, or Tk picks a neighbour of its own choosing.
        for index in plan.unlocked:
            self.notebook.tab(index, state="normal")
        if self.notebook.index(self.notebook.select()) not in plan.unlocked:
            self.notebook.select(min(plan.unlocked))
        for index, name in enumerate(self.tab_names):
            if index in plan.steps:
                symbol = plan.steps[index].symbol
            else:  # Manage: how the live dashboard is doing
                symbol = progress.SYMBOLS[plan.live_level]
            self.notebook.tab(index, text=f" {symbol} {name} ",
                              state="normal" if index in plan.unlocked else "disabled")
        for index, line in self.status_lines.items():
            line.show(plan.steps[index])
            # How a publish is going, or went, is said by the tab itself.
            if index == progress.PUBLISH and self.deploy_tab.view != "form":
                line.grid_remove()
            else:
                line.grid()
        for index, btn in self.next_buttons.items():
            done = plan.steps[index].level == progress.DONE or (
                not plan.steps[index].blocking)
            ready = done and (index + 1) in plan.unlocked
            btn.configure(state="normal" if ready else "disabled",
                          style="Accent.TButton" if ready else "TButton")

        self.live_strip.configure(bg=LEVEL_COLOURS[plan.live_level])
        self.live_label.configure(foreground=LEVEL_COLOURS[plan.live_level])
        self.live_line.set(f"{progress.SYMBOLS[plan.live_level]}  {plan.live_line}")
        self.address.set(plan.live_address)
        self.address_entry.configure(width=len(plan.live_address))
        self.live_detail.set(plan.live_detail)
        self.relation_line.set(plan.relation_line)
        # Replacing a different dashboard is the one irreversible thing here,
        # so say it in the warning colour, not body text.
        self.relation_label.configure(
            style="attention.Status.TLabel" if plan.needs_confirm else "TLabel")
        # Nothing takes up room until it has something to say.
        for row, (widget, wanted) in enumerate((
                (self.address_entry, plan.live_address),
                (self.detail_label, plan.live_detail),
                (self.relation_label, plan.relation_line)), start=1):
            if wanted:
                widget.grid(row=row, column=1, sticky="w", pady=(2, 0))
            else:
                widget.grid_remove()
        for column, button in enumerate((self.live_open, self.live_copy)):
            if plan.live_address:
                button.grid(row=0, column=column, padx=(PAD, 0))
            else:
                button.grid_remove()

        self._fit_live_bar()

    def _fit_live_bar(self) -> None:
        """Wrap the bar's sentences to the room its buttons leave."""
        self.update_idletasks()
        room = (self.live_bar.winfo_width() - self.live_buttons.winfo_reqwidth()
                - 4 * PAD)
        if room < 200:                 # not laid out yet
            return
        for label in (self.live_label, self.detail_label, self.relation_label):
            label.configure(wraplength=room)

    def _open_live(self) -> None:
        if self.shared.live.url:
            backend.open_in_browser(self.shared.live.url)

    def _after_deploy(self) -> None:
        self.manage_tab.refresh()
        self.refresh_live()
        # Publishing can add a requirements.txt or renv.lock to the project.
        self.app_tab.recheck()

    def refresh_live(self) -> None:
        """Re-read what's serving, on a worker: manage.sh status probes the
        app over HTTP, which waits out a timeout when the app is wedged."""
        if self._live_pending:
            self._live_again = True
            return
        self._live_pending = True

        def read() -> progress.Live:
            dep = backend.deployment()
            return progress.Live(
                state=dep.state, health=dep.health,
                project_dir=dep.project_dir, data_dir=dep.data_dir,
                data_subdir=dep.data_subdir, data_missing=dep.data_missing,
                entry_file=dep.entry_file,
                deployed_at=_friendly_time(dep.deployed_at), url=dep.url,
                password=dep.password)

        in_background(self, read, self._apply_live)

    def _apply_live(self, live, error) -> None:
        self._live_pending = False
        if error is None:
            self._live_failures = 0
            self.shared.live = live
        else:
            # One missed reading on a busy server isn't news; keep the last.
            # But never "nothing published", and not for long.
            self._live_failures += 1
            if self._live_failures >= 3 or not self.shared.live.exists:
                self.shared.live = progress.Live(state="unknown")
        self.shared.changed()
        if self._live_again:
            self._live_again = False
            self.refresh_live()

    def _schedule_live(self) -> None:
        # Unlike the Manage tab's own poll, this runs whichever tab is on
        # screen: the bar is always visible, so it must always be current.
        def tick() -> None:
            self.refresh_live()
            self._schedule_live()
        self.after(self.LIVE_REFRESH_MS, tick)
