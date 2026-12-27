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

    def test_things_to_check_are_not_green(self):
        for count, words in ((1, "check 1 thing "), (3, "check 3 things ")):
            notes = {f"code_note_{i}": "app.py:1: x" for i in range(count)}
            plan = p.assess(draft(info=info(extra=notes)), p.Live())
            self.assertEqual(plan.steps[p.APP].level, p.ATTENTION)
            self.assertIn(words, plan.steps[p.APP].message)
            self.assertTrue(plan.publish_ready)
            self.assertIn(p.DATA, plan.unlocked)
            self.assertEqual(plan.steps[p.DATA].level, p.DONE)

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
                             ("restarting", "Keeps stopping"), ("absent", "Nothing published"),
                             ("exited", "Stopped: a")):
            with self.subTest(state):
                plan = p.assess(draft(), live(state=state, health="stopped", url="http://x/"))
                self.assertIn(words, f"{plan.live_line}. {plan.live_detail}")
                # An address that doesn't work isn't offered for copying.
                self.assertEqual(plan.live_address, "")

    def test_address_and_who_can_see_it(self):
        plan = p.assess(draft(), live(url="http://x/", deployed_at="1 Jan at 10:00"))
        self.assertEqual(plan.live_address, "http://x/")
        self.assertIn("nyone with this link", plan.live_detail)
        self.assertIn("1 Jan", plan.live_detail)

    def test_only_a_working_dashboard_is_called_live(self):
        other = dict(project_dir="/work/b")
        self.assertIn("live", p.assess(draft(), live(**other)).publish_label)
        plan = p.assess(draft(), live(state="exited", health="stopped", **other))
        self.assertNotIn("live", plan.publish_label)
        self.assertIn("b, which is stopped", plan.relation_line)

    def test_missing_data_is_said(self):
        for state, health, words in (("exited", "stopped", "Not working"),
                                     ("running", "responding", "Live, but")):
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


R_RUN = """plan=base,lockfile,packages,code,start
lang=R 4.4.1
step=base 100
step=lockfile 105
step=packages 295
"""


class Publishing(unittest.TestCase):
    def test_steps_and_times(self):
        run = p.read_run(R_RUN)
        rows = p.rows(run, now=543)
        self.assertEqual([(r.level, r.seconds) for r in rows],
                         [(p.DONE, 5), (p.DONE, 190), (p.WORKING, 248), (p.TODO, None), (p.TODO, None)])
        self.assertEqual(rows[0].text, "Preparing R 4.4.1")
        self.assertEqual(p.headline(run, 443), "Step 3 of 5: installing R packages. 7:23 so far.")
        self.assertEqual(p.rows(run, 543, failed=True)[2].level, p.FAILED)

    def test_nothing_written_yet(self):
        run = p.read_run("")
        self.assertEqual(p.rows(run, 10), [])
        self.assertIn("Getting ready", p.headline(run, 3))
        # A plan, and no step begun.
        self.assertEqual([r.level for r in p.rows(p.read_run("plan=base,start\n"), 1)],
                         [p.TODO, p.TODO])

    def test_repeated_late_and_skipped_steps(self):
        run = p.read_run("plan=base,packages,code,start\nstep=base 10\nstep=base 20\n"
                         "step=code 30\nstep=packages 31\nstep=nonsense 32\nstep=start x\n")
        self.assertEqual(run.current, "code")
        self.assertEqual([(r.level, r.seconds) for r in p.rows(run, 50)],
                         [(p.DONE, 20), (p.DONE, None), (p.WORKING, 20), (p.TODO, None)])

    def test_uv(self):
        run = p.read_run("plan=lockfile,base,packages,code,start\nlang=Python 3.11\nstep=lockfile 1\n")
        self.assertIn("uv.lock", p.rows(run, 2)[0].text)

    def test_durations(self):
        self.assertEqual([p.clock(s) for s in (5, 443, 3725)], ["0:05", "7:23", "1:02:05"])
        self.assertEqual([p.spoken(s) for s in (0, 1, 30, 100, 540, 7200)],
                         ["1 second", "1 second", "30 seconds", "2 minutes", "9 minutes", "2.0 hours"])


class Failing(unittest.TestCase):
    def failed(self, text, code=1, alive=None, tail="last line", **more):
        return p.failure(p.read_run(R_RUN + text), code, alive or live(), tail, **more)

    def test_put_back(self):
        shown = self.failed("step=start 600\nproblem=r-error\nproblem_line=Error: bad\n", 3)
        self.assertEqual(shown.title, "The new version didn't start")
        self.assertIn("still see your previous version. It was put back", shown.effect)
        self.assertEqual(shown.excerpt, "Error: bad")
        self.assertIn("R stopped", shown.caption)
        self.assertIn("in your code", shown.advice)

    def test_put_back_but_not_answering(self):
        text = "problem=crash\nproblem_line=boom\n"
        self.assertIn("still is", self.failed(text, 3, live(state="exited", health="stopped")).effect)
        for unsure in (live(health="not-responding"), p.Live(state="unknown")):
            shown = self.failed(text, 3, unsure)
            self.assertNotIn("still see", shown.effect)
            self.assertIn("put back", shown.effect)

    def test_nothing_to_put_back(self):
        # What's there now is the broken one itself, even if it answers.
        for state, words in ((live(state="restarting", health="not-responding"), "error page"),
                             (live(), "answering since")):
            shown = self.failed("problem=crash\nproblem_line=boom\n", 1, state)
            self.assertNotIn("previous version", shown.effect)
            self.assertIn(words, shown.effect)
            self.assertEqual(shown.title, "Your dashboard didn't start")

    def test_build(self):
        shown = self.failed("problem=build\nproblem_line=no package called ‘sff’\n")
        self.assertIn("still see your previous", shown.effect)
        self.assertNotIn("put back", shown.effect)
        self.assertIn("renv.lock", shown.advice)
        self.assertIn("Nothing is published", self.failed("problem=build\n", 1, p.Live()).effect)

    def test_no_clear_reason(self):
        shown = self.failed("problem=build\n")
        self.assertIn("No clear reason", shown.caption)
        self.assertEqual(shown.excerpt, "last line")

    def test_refused_before_it_began(self):
        shown = p.failure(p.read_run(""), 1, p.Live(), "There's no folder at /x")
        self.assertEqual(shown.excerpt, "There's no folder at /x")
        self.assertNotIn("No clear reason", shown.caption)

    def test_advice(self):
        self.assertIn("isn't there", self.failed(
            "problem=crash\nproblem_line=FileNotFoundError: 'a.csv'\n").advice)
        self.assertIn("disk is full", self.failed(
            "problem=build\nproblem_line=write: No space left on device\n").advice)

    def test_cut_off(self):
        shown = self.failed("", None, cut_off=True)
        self.assertIn("cut off", shown.title)
        self.assertEqual(shown.excerpt, "last line")


class Summary(unittest.TestCase):
    def text(self, overridden=False, mode="bundle", data_dir="", **changes):
        return "\n".join(p.summary(draft(info=info(**changes), data_mode=mode, data_dir=data_dir),
                                   overridden))

    def test_versions(self):
        self.assertEqual([p.language(i) for i in (
            "rocker/r-ver:4.4.1", "rocker/geospatial:4.5.1", "python:3.11-slim", "me/python:3")],
            ["R 4.4.1", "R 4.5.1", "Python 3.11", ""])
        for source, words in (("default", "Uses R 4.4.1."), ("renv-lock", "your project asks for"),
                              ("fallback", "Note: too old")):
            shown = self.text(base_image="rocker/r-ver:4.4.1",
                              extra={"base_image_source": source, "base_image_note": "too old"})
            self.assertIn(words, shown)
            self.assertNotIn("rocker", shown)
        self.assertIn("Advanced", self.text(True, base_image="rocker/r-ver:4.4.1"))

    def test_data(self):
        self.assertIn("published with it", self.text())
        self.assertIn("/v/data", self.text(mode="mount", data_dir="/v/data"))
        self.assertIn("step 2", self.text(mode="mount"))

    def test_slow_first_build(self):
        self.assertIn("twice as long", self.text(deps_state="will-generate-renv"))


class Password(unittest.TestCase):
    def test_who_can_see_it(self):
        for password, words in ((False, "Anyone with this link can see it"),
                                (True, "Anyone with this link and the password can see it")):
            self.assertEqual(p.assess(draft(), live(password=password)).live_detail, words)
        dated = p.assess(draft(), live(password=True, deployed_at="today")).live_detail
        self.assertEqual(dated, "Published today · anyone with this link and the password can see it")

    def test_what_is_refused(self):
        for good in ("otter 42", "a:b$c`d\"e'", "x" * 128):
            self.assertEqual(p.password_problem(good), "", good)
        for bad in ("", "short12", "x" * 129, "pässword123", " leading1", "trailing1 ", "two\nlines1"):
            self.assertNotEqual(p.password_problem(bad), "", bad)


if __name__ == "__main__":
    unittest.main()
