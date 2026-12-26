"""The desktop app's cues: tabs, status lines and the Publish button."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "deploy" / "gui"))
import backend
import progress as p


def info(**changes):
    values = dict(framework="dash", entry_file="app.py", entry_state="conventional",
                  deps_state="ok", app_folder_kb="100", bundle_warn_kb="1000")
    values.update(changes)
    return backend.ProjectInfo(**values)


def draft(**changes):
    values = dict(project_dir="/work/a", info=info(), data_mode="bundle")
    values.update(changes)
    return p.Draft(**values)


def live(**changes):
    values = dict(state="running", health="responding", project_dir="/work/a",
                  entry_file="app.py")
    values.update(changes)
    return p.Live(**values)


class Steps(unittest.TestCase):
    def test_nothing_chosen(self):
        plan = p.assess(p.Draft(), p.Live())
        self.assertFalse(plan.publish_ready)
        self.assertEqual(plan.unlocked, {p.APP, p.MANAGE})

    def test_ready(self):
        plan = p.assess(draft(), p.Live())
        self.assertTrue(plan.publish_ready)
        self.assertEqual(plan.steps[p.APP].level, p.DONE)
        self.assertEqual(plan.unlocked, {p.APP, p.DATA, p.PUBLISH, p.MANAGE})

    def test_main_file_still_to_choose(self):
        several = info(entry_file="", entry_state="ambiguous",
                       extra={"entry_candidate_2": "b.R", "entry_candidate_1": "a/a.R"})
        self.assertEqual(several.candidates, ["a/a.R", "b.R"])
        plan = p.assess(draft(info=several), p.Live())
        self.assertFalse(plan.publish_ready)
        self.assertIn("2 files", plan.steps[p.APP].message)

    def test_missing_requirements(self):
        plan = p.assess(draft(info=info(deps_state="missing")), p.Live())
        self.assertFalse(plan.publish_ready)
        self.assertIn("requirements.txt", plan.publish_reason)

    def test_data_folder(self):
        self.assertFalse(p.assess(draft(data_mode="mount"), p.Live()).publish_ready)
        self.assertFalse(p.assess(draft(data_mode="mount", data_dir="/d", data_dir_empty=True),
                                  p.Live()).publish_ready)
        self.assertTrue(p.assess(draft(data_mode="mount", data_dir="/d"), p.Live()).publish_ready)

    def test_warnings_do_not_block(self):
        for warned in (info(app_folder_kb="5000"), info(data_dir_refs="2")):
            plan = p.assess(draft(info=warned), p.Live())
            self.assertEqual(plan.steps[p.DATA].level, p.ATTENTION)
            self.assertTrue(plan.publish_ready)

    def test_while_building(self):
        plan = p.assess(draft(), live(), "building")
        self.assertFalse(plan.publish_ready)
        self.assertEqual(plan.unlocked, {p.PUBLISH, p.MANAGE})

    def test_failed_log_stays_reachable(self):
        self.assertIn(p.PUBLISH, p.assess(p.Draft(), p.Live(), "failed").unlocked)


class WhatIsLive(unittest.TestCase):
    def test_same_project(self):
        plan = p.assess(draft(), live())
        self.assertEqual(plan.publish_label, "Publish again")
        self.assertFalse(plan.needs_confirm)

    def test_changed_settings(self):
        self.assertEqual(p.assess(draft(), live(entry_file="old.py")).publish_label,
                         "Update my dashboard")

    def test_replacing_another_project_is_confirmed(self):
        self.assertTrue(p.assess(draft(), live(project_dir="/work/b")).needs_confirm)
        self.assertTrue(p.assess(draft(), live(project_dir="")).needs_confirm)

    def test_live_line(self):
        for state, words in (("docker-down", "Docker, which runs"), ("unknown", "Can't tell"),
                             ("restarting", "keeps stopping"), ("absent", "Nothing published"),
                             ("exited", "is stopped")):
            with self.subTest(state):
                self.assertIn(words, p.assess(draft(), live(state=state, health="stopped")).live_line)

    def test_missing_data_is_said(self):
        for state, health, words in (("exited", "stopped", "isn't working"),
                                     ("running", "responding", "is up, but")):
            with self.subTest(state):
                plan = p.assess(draft(), live(state=state, health=health, data_missing="/v/data"))
                self.assertIn(words, plan.live_line)
                self.assertIn("data folder is missing", plan.live_line)
                self.assertEqual(plan.live_level, p.ATTENTION)

    def test_first_reading_is_waited_for(self):
        plan = p.assess(draft(), p.Live(state="checking"))
        self.assertIn("Checking", plan.live_line)
        self.assertFalse(plan.publish_ready)
        self.assertIn("Checking", plan.publish_reason)

    def test_docker_down_blocks_but_unknown_does_not(self):
        self.assertFalse(p.assess(draft(), p.Live(state="docker-down")).publish_ready)
        self.assertTrue(p.assess(draft(), p.Live(state="unknown")).publish_ready)


if __name__ == "__main__":
    unittest.main()
