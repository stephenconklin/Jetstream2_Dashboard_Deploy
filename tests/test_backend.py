"""The desktop app's file handling and its record of a running publish."""
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "deploy" / "gui"))
import backend
import runner
import transfer

GUI = pathlib.Path(backend.__file__).parent


class Scratch(unittest.TestCase):
    """Points everything the app writes at a temporary folder."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = pathlib.Path(folder.name)
        for name, value in (("PROJECTS_DIR", self.dir / "projects"),
                            ("STATE_DIR", self.dir / "state"),
                            ("LOG_DIR", self.dir / "logs"),
                            ("CURRENT_FILE", self.dir / "state" / "current.json")):
            patch = mock.patch.object(backend, name, value)
            patch.start()
            self.addCleanup(patch.stop)


class Zips(Scratch):
    def zip(self, name, members):
        path = self.dir / name
        with zipfile.ZipFile(path, "w") as archive:
            for member, content in members:
                archive.writestr(member, content)
        return path

    def files(self, folder):
        return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())

    def refused(self, path, words):
        with self.assertRaises(backend.BackendError) as caught:
            backend.extract_zip(path)
        self.assertIn(words, caught.exception.full_text())

    def test_made_on_a_mac(self):
        out = backend.extract_zip(self.zip("myapp.zip", [
            ("myapp/app.py", "x"), ("__MACOSX/myapp/notes", "y"), ("myapp/._app.py", "y"), ("myapp/.DS_Store", "z")]))
        self.assertEqual((out.name, self.files(out)), ("myapp", ["app.py"]))

    def test_without_a_folder_inside(self):
        out = backend.extract_zip(self.zip("flat.zip", [("app.py", "x"), ("d/a", "x")]))
        self.assertEqual((out.name, self.files(out)), ("flat", ["app.py", "d/a"]))
        self.refused(self.dir / "flat.zip", "already a folder")

    def test_paths_that_escape(self):
        for name in ("../evil", "/tmp/evil"):
            with self.subTest(name):
                self.refused(self.zip("u.zip", [(name, "x")]), "unsafe")

    def test_damaged(self):
        path = self.zip("t.zip", [("a/app.py", "x" * 5000)])
        path.write_bytes(path.read_bytes()[:100])
        self.refused(path, "damaged")

    def test_no_room(self):
        path = self.zip("big.zip", [("a/x", "y" * 100)])
        with mock.patch.object(backend.shutil, "disk_usage", lambda _: mock.Mock(free=10)):
            self.refused(path, "enough room")
        self.assertEqual(list(backend.PROJECTS_DIR.glob(".unpacking*")), [])


class Publishing(Scratch):
    def script(self, body):
        path = self.dir / "build.sh"
        path.write_text("#!/bin/bash\n" + body)
        path.chmod(0o755)
        patch = mock.patch.object(backend, "BUILD_AND_RUN", path)
        patch.start()
        self.addCleanup(patch.stop)
        project = self.dir / "project"
        project.mkdir()
        return project

    @unittest.skipUnless(sys.platform.startswith("linux"), "run_detached.sh needs setsid")
    def test_one_at_a_time_and_stoppable(self):
        project = self.script("trap 'exit 143' TERM\necho hi; sleep 30 & wait\n")
        handle = backend.start_deploy(project, entry_file="x.R")
        self.addCleanup(backend.cancel, handle)
        found = backend.find_running_build()
        self.assertEqual(found.pid, handle.pid)
        self.assertEqual(found.request["entry_file"], "x.R")
        with self.assertRaises(backend.AlreadyRunning):
            backend.start_deploy(project)
        time.sleep(.5)
        backend.cancel(handle)
        time.sleep(.5)
        self.assertIsNone(backend.find_running_build())

    def test_reused_pid_is_not_a_publish(self):
        other = subprocess.Popen(["sleep", "30"], start_new_session=True)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        backend._write_current(backend.RunHandle(other.pid, self.dir / "l", self.dir / "e"))
        self.assertIsNone(backend.find_running_build())


class Commands(Scratch):
    def test_slow_and_missing_programs_are_explained(self):
        with self.assertRaises(backend.BackendError) as caught:
            backend._run(["sleep", "5"], timeout=1)
        self.assertIn("longer than expected", caught.exception.full_text())
        with self.assertRaises(backend.BackendError):
            backend._run(["/nope/x"])

    def test_failed_status_is_not_nothing_published(self):
        script = self.dir / "manage.sh"
        script.write_text("#!/bin/sh\nexit 1\n")
        script.chmod(0o755)
        with mock.patch.object(backend, "MANAGE", script):
            with self.assertRaises(backend.BackendError):
                backend.deployment()

    def test_real_dry_run_is_understood(self):
        example = GUI.parents[1] / "examples" / "dash-hello-world"
        info = backend.inspect_project(str(example))
        self.assertEqual((info.framework, info.entry_file, info.deps_ok), ("dash", "app.py", True))
        self.assertEqual(info.candidates, ["app.py"])


class Text(Scratch):
    def test_rsync_command(self):
        self.assertEqual(transfer.rsync_command("1.2.3.4", "u", "/media/volume/a-b"),
                         "rsync -avP ~/mydata/ u@1.2.3.4:/media/volume/a-b/")
        self.assertIn('"u@1.2.3.4:/h/My?Data/"', transfer.rsync_command("1.2.3.4", "u", "/h/My Data"))

    def test_long_logs_are_cut_from_the_front(self):
        log = self.dir / "big.log"
        log.write_text("".join(f"line {i} é\n" for i in range(400000)), encoding="utf-8")
        text = runner.read_tail(log)
        self.assertLess(len(text), 310000)
        self.assertTrue(text.rstrip().endswith("line 399999 é"))

    def test_code_runs_on_python_310(self):
        # Ubuntu 22.04's Python. Catches newer syntax, not newer functions.
        import ast
        for path in GUI.glob("*.py"):
            with self.subTest(path.name):
                ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
