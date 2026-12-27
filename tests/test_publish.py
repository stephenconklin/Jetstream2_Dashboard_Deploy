"""deploy/publish.py: publishing without a screen, for an AI assistant or a
terminal. Projects are really looked at; only Docker and the build are faked."""
import contextlib
import importlib.util
import io
import os
import pathlib
import unittest
from unittest import mock

from test_backend import Scratch

import backend

REPO = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("publish", REPO / "deploy" / "publish.py")
publish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)


class Publish(Scratch):
    def setUp(self):
        super().setUp()
        self.live = backend.Deployment()
        self.patch("deployment", lambda: self.live)
        self.patch("own_name", lambda: "s.abc1.projects.jetstream-cloud.org")
        self.project = self.dir / "sites"
        self.write("app.py", "import dash\napp = dash.Dash()\n")
        self.write("requirements.txt", "dash\n")

    def patch(self, name, value):
        patch = mock.patch.object(backend, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, text, folder=None):
        path = (folder or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def builds(self, body):
        """Stand in for build_and_run.sh, but only for the publish itself."""
        script = self.write("build.sh", f'#!/bin/bash\nnote() {{ echo "$1" >> "$DASHBOARD_PROGRESS_FILE"; }}\n{body}\n', self.dir)
        script.chmod(0o755)
        inspect = backend.inspect_project
        real = backend.BUILD_AND_RUN

        def look(*args, **kwargs):
            with mock.patch.object(backend, "BUILD_AND_RUN", real):
                return inspect(*args, **kwargs)
        self.patch("inspect_project", look)
        self.patch("BUILD_AND_RUN", script)

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = publish.main([str(a) for a in args])
        said = {}
        for line in out.getvalue().splitlines():
            key, sep, value = line.partition("=")
            self.assertTrue(sep and key.isidentifier(), line)
            said.setdefault(key, []).append(value)
        return code, said

    def other_is_live(self):
        self.live = backend.Deployment(project_dir=str(self.dir / "Old one"), state="running",
                                       health="responding", url="http://x/")

    # -- check
    def test_check(self):
        code, said = self.run_it("check", self.project)
        self.assertEqual((code, said["ready"], said["framework"], said["replaces"]),
                         (0, ["yes"], ["dash"], [""]))
        self.assertIn("Plotly Dash dashboard “sites”, main file app.py.", said["summary"])
        self.assertFalse((self.dir / "state").exists())

    def test_check_names_what_it_would_replace(self):
        self.other_is_live()
        code, said = self.run_it("check", self.project)
        self.assertEqual((code, said["replaces"], said["url"]), (0, ["Old one"], ["http://x/"]))

    def test_several_main_files(self):
        self.write("other.py", "import dash\napp = dash.Dash()\n")
        (self.project / "app.py").rename(self.project / "one.py")
        code, said = self.run_it("check", self.project)
        self.assertEqual((code, said["ready"], sorted(said["main_file_choice"])), (1, ["no"], ["one.py", "other.py"]))
        self.assertEqual(self.run_it("check", self.project, "--main-file", "one.py")[0], 0)

    def test_no_package_list(self):
        (self.project / "requirements.txt").unlink()
        code, said = self.run_it("start", self.project)
        self.assertEqual((code, said["state"]), (1, ["refused"]))
        self.assertIn("requirements.txt", said["reason"][0])
        self.assertNotIn("step", said["reason"][0])

    def test_data_kept_elsewhere(self):
        self.write("app.py", "import dash\nimport pandas\napp = dash.Dash()\npandas.read_csv('data/x.csv')\n")
        code, said = self.run_it("check", self.project)
        self.assertEqual(code, 1)
        self.assertIn("--data-dir", said["advice"][0])
        self.assertIn("hasn't been told", said["reason"][0])
        self.assertEqual(self.run_it("check", self.project, "--data-with-app")[0], 0)
        volume = self.dir / "volume"
        volume.mkdir()
        empty = self.run_it("check", self.project, "--data-dir", volume)[1]["reason"][0]
        self.assertIn("is empty", empty)
        self.assertNotIn("step", empty)
        (volume / "x.csv").write_text("a\n")
        self.assertEqual(self.run_it("check", self.project, "--data-dir", volume)[0], 0)
        self.assertEqual(self.run_it("check", self.project, "--data-dir", self.dir / "nowhere")[0], 1)

    def test_names_are_looked_for_in_the_data_folder(self):
        self.write("app.py", "import dash\nimport pandas\napp = dash.Dash()\npandas.read_csv('data/Counts.csv')\n")
        volume = self.dir / "volume"
        volume.mkdir()
        (volume / "counts.csv").write_text("a\n")
        code, said = self.run_it("check", self.project, "--data-dir", volume)
        self.assertEqual((code, len(said["code_note"])), (0, 1))
        self.assertIn("counts.csv", said["code_note"][0])
        (volume / "counts.csv").rename(volume / "x")
        (volume / "x").rename(volume / "Counts.csv")
        self.assertNotIn("code_note", self.run_it("check", self.project, "--data-dir", volume)[1])

    def test_volume_that_is_not_attached(self):
        inspect = publish.look
        def as_volume(args):
            draft, plan, live = inspect(args)
            draft.data_dir = "/media/volume/field"
            return draft, plan, live
        for on_system_disk in (True, False):
            with mock.patch.object(publish, "look", as_volume), \
                    mock.patch.object(backend, "on_system_disk", lambda _p: on_system_disk):
                said = self.run_it("check", self.project)[1]
            self.assertEqual("no storage volume" in said.get("data_note", [""])[0], on_system_disk)

    def test_same_options_for_check_and_start(self):
        self.other_is_live()
        self.assertEqual(self.run_it("check", self.project, "--replace", "Old one")[0], 0)

    def test_not_a_dashboard(self):
        (self.project / "app.py").unlink()
        code, said = self.run_it("check", self.project)
        self.assertEqual((code, said["state"]), (1, ["refused"]))
        self.assertTrue(any("main file" in line for line in said["reason"]))

    # -- start
    def test_never_replaces_another_without_its_name(self):
        self.other_is_live()
        start = mock.Mock()
        self.patch("start_deploy", start)
        for extra in ([], ["--replace", "sites"], ["--replace", "yes"]):
            code, said = self.run_it("start", self.project, *extra)
            self.assertEqual((code, said["state"], said["replaces"]), (1, ["refused"], ["Old one"]))
        start.assert_not_called()

    def test_never_starts_without_knowing_what_is_live(self):
        start = mock.Mock()
        self.patch("start_deploy", start)
        self.live = backend.Deployment(state="docker-down")
        self.assertEqual(self.run_it("start", self.project)[1]["state"], ["refused"])
        self.patch("deployment", mock.Mock(side_effect=backend.BackendError("busy")))
        self.assertEqual(self.run_it("start", self.project)[1]["state"], ["refused"])
        start.assert_not_called()

    def test_published(self):
        self.other_is_live()
        self.builds('env > "$1/../env"; note "plan=base,start"; note "step=base 1"')
        code, said = self.run_it("start", self.project, "--replace", "Old one")
        self.assertEqual((code, said["state"]), (0, ["running"]))
        self.live = backend.Deployment(state="running", health="responding", url="http://y/")
        code, said = self.run_it("wait", "--seconds", 20)
        self.assertEqual((code, said["state"], said["url"]), (0, ["published"], ["http://y/"]))
        self.assertIn("open it", said["note"][0])
        self.assertIn("Chrome", said["https_note"][0])
        self.assertEqual(said["https_name"], ["s.abc1.projects.jetstream-cloud.org"])
        self.live = backend.Deployment(state="running", health="responding", url="https://y/")
        self.assertNotIn("https_note", self.run_it("wait")[1])
        self.assertNotIn("BUNDLE_DATA=1", (self.dir / "env").read_text())

    def test_own_data_folder_goes_with_it(self):
        self.write("data/x.csv", "a\n")
        self.builds('env > "$1/../env"')
        self.run_it("start", self.project)
        self.run_it("wait", "--seconds", 20)
        self.assertIn("BUNDLE_DATA=1", (self.dir / "env").read_text())

    def test_failed_says_why(self):
        self.builds('note "plan=base,start"; note "step=base 1"; note "step=start 2"\n'
                    'note problem=crash; note "problem_line=No such file or directory: a.csv"; exit 3')
        self.live = backend.Deployment(project_dir=str(self.project), state="running",
                                       health="responding", url="http://x/")
        self.run_it("start", self.project)
        code, said = self.run_it("wait", "--seconds", 20)
        self.assertEqual((code, said["state"], said["detail"]),
                         (1, ["failed"], ["No such file or directory: a.csv"]))
        self.assertIn("previous version", said["visitors"][0])

    def test_running_then_stopped(self):
        self.builds('note "plan=base,start"; note "step=base 1"; exec sleep 60')
        self.run_it("start", self.project)
        self.addCleanup(self.run_it, "stop")
        code, said = self.run_it("wait", "--seconds", 1)
        self.assertEqual((code, said["state"]), (publish.STILL_RUNNING, ["running"]))
        self.assertIn("Step 1 of 2", said["step"][0])
        code, said = self.run_it("start", self.project)
        self.assertEqual((code, said["state"]), (1, ["refused"]))
        self.assertIn("already running", said["reason"][0])
        self.assertEqual(self.run_it("stop")[1]["state"], ["stopped"])
        self.assertEqual(self.run_it("wait")[0], 1)

    def test_nothing_published(self):
        self.assertEqual(self.run_it("wait")[1]["state"], ["none"])
        self.assertEqual(self.run_it("stop")[1]["state"], ["none"])


# Imported for its setup; its tests run from its own file.
del Scratch

if __name__ == "__main__":
    unittest.main()
