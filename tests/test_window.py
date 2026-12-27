"""The real window, on real dry runs. Opens on the screen, so only on request:

    TEST_WINDOW=1 xvfb-run -a python3 -m unittest test_window
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

GUI = pathlib.Path(__file__).resolve().parents[1] / "deploy" / "gui"
sys.path.insert(0, str(GUI))

STREAMLIT = "import streamlit as st\nst.write(1)\n"
DASH = "import dash\napp = dash.Dash()\n"
SHINY = "library(shiny)\nui <- fluidPage()\nserver <- function(input, output) {}\nshinyApp(ui, server)\n"
RMD = "---\ntitle: x\nruntime: shiny\n---\n"


@unittest.skipUnless(os.environ.get("TEST_WINDOW") == "1", "set TEST_WINDOW=1 to open the window")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        import tkinter as tk
        from tkinter import messagebox

        import backend
        import ui
        import volumes
        cls.folder = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.folder.name)
        # Nothing here may see, or touch, this machine's own dashboard.
        backend.STATE_DIR = cls.dir / "state"
        backend.LOG_DIR = cls.dir / "logs"
        backend.PROJECTS_DIR = cls.dir / "projects"
        backend.CURRENT_FILE = backend.STATE_DIR / "current.json"
        backend.LAST_DOMAIN_FILE = cls.dir / "domain"
        backend.public_ip = lambda: "192.0.2.1"
        backend.disk = lambda: {}
        backend.health = lambda: {"verdict": "ok", "state": "running", "url": "", "detail": ""}
        backend.deployment = lambda: backend.Deployment()
        backend.container_status = lambda: {"url": ""}
        backend.read_block_devices = lambda: ("", "")
        backend.own_name = lambda: ""
        backend.mount_persistence = lambda *_: ("exosphere", "")
        volumes.discover_locations = lambda *_a, **_k: [volumes.Location("/", "home")]
        cls.dialogs = []
        for name in ("showinfo", "showerror", "showwarning"):
            setattr(messagebox, name, lambda title, text="", **_: cls.dialogs.append(text) and False)
        cls.really_ask = staticmethod(ui.ask)
        ui.ask = lambda widget, title, text, *_: cls.dialogs.append(text)
        cls.progress = __import__("progress")
        cls.backend = backend
        spec = importlib.util.spec_from_file_location("gui_main", GUI / "__main__.py")
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
        cls.errors = []
        cls.root = tk.Tk(className="dashboard-deploy")
        main._apply_theme(cls.root)
        cls.root.report_callback_exception = lambda *error: cls.errors.append(error)
        cls.window = ui.MainWindow(cls.root)
        cls.pump(1.5)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        cls.folder.cleanup()

    @classmethod
    def pump(cls, seconds):
        end = time.time() + seconds
        while time.time() < end:
            cls.root.update()
            time.sleep(.01)

    def test_missing_data_names_the_folder_and_the_button(self):
        for state, button in (("exited", "press Start"), ("running", "press Restart")):
            with self.subTest(state):
                self.window.manage_tab._apply_health(
                    {"health": {"verdict": "data-missing", "state": state,
                                "data_missing": "/v/{data}"}, "disk": {}}, None)
                shown = self.window.manage_tab.status.get()
                self.assertIn("/v/{data}\n", shown)
                self.assertIn(button, shown)

    def say_live(self, **live):
        self.window.shared.live = self.progress.Live(**live)
        self.window.shared.changed()
        self.pump(.1)

    def test_manage_offers_what_applies(self):
        tab = self.window.manage_tab
        self.window.notebook.select(3)
        for state, verdict, start, stop in (("exited", "stopped", "Start", False),
                                            ("running", "ok", "Restart", True),
                                            ("absent", "not-deployed", "", False)):
            with self.subTest(verdict):
                tab._apply_health({"health": {"verdict": verdict, "state": state}, "disk": {}}, None)
                self.pump(.1)
                self.assertEqual(tab.restart_btn.winfo_ismapped(), bool(start))
                self.assertEqual(tab.stop_btn.winfo_ismapped(), stop)
                if start:
                    self.assertEqual(tab.restart_label.get(), start)
                self.assertEqual(str(tab.restart_btn.cget("style")) == "Accent.TButton",
                                 verdict == "stopped")
        self.assertFalse(tab.logs_fold.is_open)
        # An error opens what the app printed, once: closing it is respected.
        self.backend.manage = lambda _action: "the error"
        broken = {"health": {"verdict": "app-error", "state": "running"}, "disk": {}}
        tab._apply_health(broken, None)
        self.pump(.4)
        self.assertTrue(tab.logs_fold.is_open)
        tab.logs_fold.show(False)
        tab._apply_health(broken, None)
        self.assertFalse(tab.logs_fold.is_open)
        self.assertIn("the error", tab.logs.get("1.0", "end"))

    def test_address_is_there_to_copy(self):
        self.say_live(state="running", health="responding", project_dir="/x/y", url="http://192.0.2.1/")
        self.assertTrue(self.window.live_copy.winfo_ismapped())
        self.window.live_copy.invoke()
        self.assertEqual(self.root.clipboard_get(), "http://192.0.2.1/")
        self.say_live(state="exited", health="stopped", project_dir="/x/y", url="http://192.0.2.1/")
        self.assertFalse(self.window.live_copy.winfo_ismapped())
        self.assertFalse(self.window.address_entry.winfo_ismapped())
        self.say_live()

    def web_address(self, url, own="", typed=""):
        """The panel, as a window just opened would show it."""
        tab = self.window.manage_tab
        tab._own_name, tab._checked_domain, tab._web_address_shown = None, "", False
        tab.domain_var.set(typed)
        real, self.backend.own_name = self.backend.own_name, lambda: own
        try:
            tab._apply_web_address(url)
            self.pump(.5)
        finally:
            self.backend.own_name = real
        return tab, str(tab.use_domain_btn.cget("state")), tab.web_summary.get()

    def test_https_with_the_servers_own_name(self):
        own = "s.abc1.projects.jetstream-cloud.org"
        tab, use, text = self.web_address("http://192.0.2.1/", own)
        self.assertEqual((tab.domain_var.get(), use), (own, "normal"))
        self.assertIn("Chrome", text)
        self.assertIn("Press Use this name", text)
        # A name somebody typed or checked before isn't replaced.
        tab, use, text = self.web_address("http://192.0.2.1/", own, typed="mine.example.org")
        self.assertEqual((tab.domain_var.get(), use), ("mine.example.org", "disabled"))
        self.assertIn(own, text)
        # The server can't find its name: say where to copy it from.
        tab, use, text = self.web_address("http://192.0.2.1/")
        self.assertEqual((tab.domain_var.get(), use), ("", "disabled"))
        self.assertIn("copy Hostname under Credentials", text)
        # Found again, or already on HTTPS: that isn't said.
        tab, use, text = self.web_address("http://192.0.2.1/", own)
        self.assertNotIn("Hostname", text)
        tab, use, text = self.web_address("https://mine.example.org/", own)
        self.assertEqual((tab.domain_var.get(), use), ("mine.example.org", "disabled"))
        self.assertNotIn("Chrome", text)
        self.assertNotIn("Hostname", text)
        self.web_address("")

    def test_new_address_shows_at_the_top_at_once(self):
        """Not at the next look, half a minute later: that link gets copied."""
        import ui
        own = "s.abc1.projects.jetstream-cloud.org"
        backend, tab = self.backend, self.window.manage_tab
        real = backend.deployment, backend.set_domain, ui.ask
        try:
            self.web_address("http://192.0.2.1/", own)
            backend.deployment = lambda: backend.Deployment(
                state="running", health="responding", project_dir="/x/y", url=f"https://{own}/")
            backend.set_domain = lambda name: ""
            asked = []
            ui.ask = lambda _widget, _title, text, *_: asked.append(text) or True
            tab._use_domain()
            self.assertIn("public list", asked[0])     # it can't be undone
            self.pump(1)
            self.assertEqual(self.window.shared.live.url, f"https://{own}/")
        finally:
            backend.deployment, backend.set_domain, ui.ask = real
            self.dialogs.clear()
        self.say_live()
        self.web_address("")

    def test_data_settings_only_when_they_apply(self):
        self.open({"app.py": STREAMLIT, "requirements.txt": "streamlit\n"})
        tab = self.window.data_tab
        self.window.notebook.select(1)
        self.pump(.2)
        self.assertFalse(tab.mount_frame.winfo_ismapped())
        tab.mode_var.set("mount")
        tab._mode_changed()
        self.pump(.2)
        self.assertTrue(tab.mount_frame.winfo_ismapped())
        self.window.notebook.select(0)

    def publish(self, written, code, log="a line\n"):
        """A publish that has written this much and then ends with ``code``."""
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir))
        process = subprocess.Popen(["sleep", "60"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        handle = self.backend.RunHandle(process.pid, folder / "log", folder / "x.exit",
                                        {"project_dir": self.window.shared.project_dir})
        handle.log_path.write_text(log)
        handle.progress_path.write_text(written)
        tab = self.window.deploy_tab
        tab._attach(handle)
        self.pump(.3)
        self.assertEqual(tab.view, "building")
        self.assertTrue(tab.building.winfo_ismapped())
        self.steps = [text.cget("text") for text, _ in tab.step_labels if text.cget("text")]
        handle.exit_path.write_text(f"{code}\n")
        self.pump(1)
        self.assertEqual(self.errors, [])
        return tab

    def test_publishing_and_failing(self):
        self.open({"app.py": STREAMLIT, "requirements.txt": "streamlit\n"})
        tab = self.publish("plan=base,packages,code,start\nlang=Python 3.11\nstep=base 1\n"
                           "step=packages 9\nproblem=build\nproblem_line=No matching distribution\n", 1)
        self.assertEqual(self.steps[0], "✓  Preparing Python 3.11")
        self.assertIn("◐  Installing Python packages", self.steps[1])
        self.assertEqual(tab.view, "failed")
        self.assertIn("No matching distribution", tab.fail_text.get("1.0", "end"))
        self.assertTrue(tab.output.winfo_ismapped())
        self.assertFalse(tab.output.is_open)
        self.assertEqual(self.dialogs, [])
        # Another project: nothing about that publish stays.
        self.open({"app.py": DASH, "requirements.txt": "dash\n"})
        self.window.notebook.select(2)
        self.pump(.2)
        self.assertEqual(tab.view, "form")
        self.assertFalse(tab.output.winfo_ismapped())

    def test_published(self):
        self.open({"app.py": STREAMLIT, "requirements.txt": "streamlit\n"})
        folder = self.window.shared.project_dir
        real = self.backend.deployment
        self.backend.deployment = lambda: self.backend.Deployment(
            project_dir=folder, project_dir_exists=True, state="running", health="responding",
            url="http://192.0.2.1/", entry_file="app.py")
        try:
            tab = self.publish("plan=base,packages,code,start\nstep=start 1\n", 0)
            self.assertEqual(tab.view, "done")
            self.assertIn("Published. It took", tab.done_title.get())
            self.assertEqual(str(tab.done_open.cget("state")), "normal")
            self.assertEqual(self.dialogs, [])
            # Chrome warns about http://, so HTTPS is offered before sharing.
            self.assertTrue(tab.done_http.winfo_ismapped())
            tab.on_https()
            self.pump(.2)
            self.assertEqual(self.window.notebook.index("current"), 3)
            self.assertTrue(self.window.manage_tab.web_fold.is_open)
            self.window.manage_tab.web_fold.show(False)
            self.window.notebook.select(2)
            self.say_live(state="running", health="responding", project_dir=folder,
                          url="https://a.example.org/", entry_file="app.py")
            self.assertFalse(tab.done_http.winfo_ismapped())
        finally:
            self.backend.deployment = real
            self.window.refresh_live()
            self.pump(.5)

    def test_password(self):
        import ui
        tab, said = self.window.manage_tab, []
        real = self.backend.set_password, self.backend.health
        state = {"password": "off"}

        def set_password(password):
            said.append(password)
            state["password"] = "on" if password else "off"

        self.backend.set_password = set_password
        self.backend.health = lambda: {"verdict": "ok", "state": "running", "detail": "",
                                       "url": "http://192.0.2.1/", **state}
        self.dialogs.clear()
        try:
            self.window.notebook.select(3)
            tab.password_fold.show(True)
            tab.refresh()
            self.pump(.5)
            self.assertIn("HTTPS, above", tab.password_summary.get())
            self.assertEqual(str(tab.clear_password_btn.cget("state")), "disabled")
            tab.password_var.set("short")
            tab._set_password()
            self.assertEqual((said, self.dialogs), ([], []))
            self.assertIn("at least 8", tab.password_result.get())
            # Not without a yes; the stand-in for ask() says no.
            tab.password_var.set("otter 42")
            tab._set_password()
            self.assertEqual(said, [])
            self.dialogs.clear()
            ask, ui.ask = ui.ask, lambda *_: True
            try:
                tab._set_password()
                self.pump(.8)
                self.assertEqual(said, ["otter 42"])
                self.assertIn("Username: guest\nPassword: otter 42", tab.password_result.get())
                self.assertIn("Password: on", tab.password_fold.toggle_btn.cget("text"))
                self.assertEqual(tab.set_password_btn.cget("text"), "Change")
                tab._clear_password()
                self.pump(.8)
                self.assertEqual(said, ["otter 42", ""])
                self.assertIn("Password: off", tab.password_fold.toggle_btn.cget("text"))
            finally:
                ui.ask = ask
        finally:
            self.backend.set_password, self.backend.health = real
            tab.password_fold.show(False)
            tab.refresh()
            self.pump(.5)

    def test_question_buttons(self):
        for press, expected in (("Replace it", True), ("Keep it", False), (None, False)):
            def answer():
                box = next(w for w in self.root.winfo_children() if w.winfo_class() == "Toplevel")
                buttons = {b.cget("text"): b for b in box.winfo_children()[0].winfo_children()[-1].winfo_children()}
                self.assertEqual(set(buttons), {"Replace it", "Keep it"})
                box.after(3000, box.destroy)      # not for ever, if this goes wrong
                box.focus_force()
                box.update()
                buttons[press].invoke() if press else box.event_generate("<Escape>")
            self.root.after(300, answer)
            self.assertEqual(self.really_ask(self.window, "Replace?", "Text", "Replace it", "Keep it"),
                             expected)

    def settle(self):
        end = time.time() + 15
        while self.window.shared.checking and time.time() < end:
            self.pump(.05)
        self.pump(.2)
        self.assertEqual(self.errors, [])

    def open(self, files):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir))
        for name, text in files.items():
            path = folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        self.dialogs.clear()
        self.window.app_tab._adopt(str(folder))
        self.settle()
        return self.window.shared

    def pick(self, name):
        self.window.app_tab.entry_var.set(name)
        self.window.app_tab._entry_picked()
        self.settle()

    def offered(self):
        return list(self.window.app_tab.entry_combo["values"])

    def test_ready_project(self):
        shared = self.open({"app.py": STREAMLIT, "requirements.txt": "streamlit\n"})
        self.assertEqual(shared.info.framework, "streamlit")
        self.assertEqual(self.dialogs, [])

    def test_choosing_between_two_languages(self):
        shared = self.open({"app.py": DASH, "requirements.txt": "dash\n", "scratch.R": SHINY})
        self.assertTrue(shared.info.needs_entry_choice)
        self.assertFalse(shared.plan.publish_ready)
        self.assertEqual(self.offered(), ["scratch.R", "app.py"])
        self.pick("app.py")
        self.assertEqual(shared.info.framework, "dash")
        self.assertEqual(self.offered(), ["scratch.R", "app.py"])
        self.pick("scratch.R")
        self.assertEqual(shared.info.framework, "r-shiny")

    def test_choosing_a_document(self):
        shared = self.open({"a.Rmd": RMD, "b.Rmd": RMD})
        self.pick("b.Rmd")
        self.assertEqual(shared.info.entry_file, "b.Rmd")

    def test_not_a_dashboard(self):
        self.open({"src/app.py": STREAMLIT})
        self.assertIn("in a subfolder", self.dialogs[0])
        self.assertEqual(self.window.shared.project_dir, "")


if __name__ == "__main__":
    unittest.main()
