"""The real window, on real dry runs. Opens on the screen, so only on request:

    TEST_WINDOW=1 xvfb-run -a python3 -m unittest test_window
"""
import os
import pathlib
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
        backend.mount_persistence = lambda *_: ("exosphere", "")
        volumes.discover_locations = lambda *_a, **_k: [volumes.Location("/", "home")]
        cls.dialogs = []
        for name in ("showinfo", "showerror", "showwarning", "askyesno"):
            setattr(messagebox, name, lambda title, text="", **_: cls.dialogs.append(text) and False)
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
