"""Drives the real window (no mainloop: events are pumped by hand). Skipped when there is no display."""
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAVE_DISPLAY = True
except Exception:  # no Tk or no display
    HAVE_DISPLAY = False


@unittest.skipUnless(HAVE_DISPLAY and shutil.which("bash"), "needs a display and bash")
class AppTest(unittest.TestCase):
    def setUp(self):
        from packman_launcher.app import LauncherApp
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows: git files may still be open
        self.cfg = Path(self.tmp.name) / "cfg" / "settings.json"
        self.env = mock.patch.dict(os.environ, {"PACKMAN_LAUNCHER_CONFIG": str(self.cfg)})
        self.env.start()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        (self.repo / "demo.sh").write_text('echo "args: $*"\nexit 4\n', newline="\n")
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = LauncherApp(self.root)
        for p in self.app.panels.values():      # start empty: no test may reach the real demo scripts
            self.fill(p, repo_url="", folder="", entry="", args="")

    def tearDown(self):
        for p in self.app.panels.values():
            if p.runner.running:
                p.runner.stop()
        if not self.app.closed:
            self.pump(lambda: not any(p.runner.running for p in self.app.panels.values()))
            self.app.destroy()
        self.env.stop()
        self.tmp.cleanup()

    def pump(self, until, timeout=15.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end and not until() and not self.app.closed:
            self.root.update()
            time.sleep(0.02)
        if not self.app.closed:
            self.root.update()

    def text(self, panel):
        return panel.log.get("1.0", "end")

    def fill(self, panel, **values):
        for k, v in values.items():
            panel.vars[k].set(v)

    def test_launch_shows_output_and_exit_code(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo), entry="demo.sh", args="--scene basic")
        self.assertIn("--scene basic", panel.preview.get())
        panel.launch()
        self.pump(lambda: "exit code" in panel.status.get())
        self.assertIn("args: --scene basic", self.text(panel))
        self.assertEqual(panel.status.get(), "finished, exit code 4")
        self.assertEqual(str(panel.launch_btn["state"]), "normal")

    def test_invalid_settings_show_problems_instead_of_a_command(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo / "missing"), entry="demo.sh")
        self.assertIn("does not exist", panel.preview.get())
        with mock.patch("packman_launcher.app.messagebox.showerror") as err:
            panel.launch()
        err.assert_called_once()
        self.assertFalse(panel.runner.running)

    def test_physical_robot_is_not_launched_without_confirmation(self):
        panel = self.app.panels["robot"]
        self.fill(panel, folder=str(self.repo), entry="demo.sh")
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=False) as ask:
            panel.launch()
        ask.assert_called_once()
        self.pump(lambda: False, timeout=0.3)
        self.assertNotIn("args:", self.text(panel))
        self.assertEqual(panel.status.get(), "idle")

    def test_settings_are_saved_and_restored(self):
        from packman_launcher.app import LauncherApp
        panel = self.app.panels["robot"]
        self.fill(panel, folder=str(self.repo), entry="demo.sh", repo_url="https://example.org/r.git")
        self.app.save()
        saved = json.loads(self.cfg.read_text())
        self.assertEqual(saved["demos"]["robot"]["entry"], "demo.sh")
        second = LauncherApp(tk.Toplevel(self.root))
        try:
            self.assertEqual(second.panels["robot"].vars["repo_url"].get(), "https://example.org/r.git")
        finally:
            second.destroy()

    def test_check_reports_into_the_output(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo), entry="demo.sh")
        panel.check()
        self.assertIn("OK   launch script", self.text(panel))

    def test_typing_a_folder_shows_its_branch(self):
        import subprocess
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m",
                        "first"], check=True)
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo))
        self.pump(lambda: "main" in panel.repo_state.get())
        self.assertIn("main @", panel.repo_state.get())
        self.assertIn("first", panel.repo_state.get())

    def test_repository_state_of_a_plain_folder(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo))
        panel.refresh_repo()
        self.pump(lambda: "git" in panel.repo_state.get())
        self.assertIn("not a git repository", panel.repo_state.get())

    # ------------------------------------------------------------------ repository buttons
    def make_remote(self):
        import subprocess
        up = Path(self.tmp.name) / "up"
        up.mkdir()
        (up / "run.sh").write_text("echo hi\n")
        for cmd in (["init", "-q", "-b", "main"], ["add", "."],
                    ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "first"]):
            subprocess.run(["git", "-C", str(up), *cmd], check=True)
        bare = Path(self.tmp.name) / "remote.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(up), str(bare)], check=True)
        return bare

    def test_download_clones_after_confirmation_and_shows_the_branch(self):
        panel = self.app.panels["isaac_sim"]
        dest = Path(self.tmp.name) / "lab" / "clone"
        self.fill(panel, repo_url=str(self.make_remote()), folder=str(dest))
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True):
            panel.download()
        self.pump(lambda: "[download] OK" in self.text(panel))
        self.pump(lambda: "main @" in panel.repo_state.get())
        self.assertTrue((dest / "run.sh").exists())
        self.assertIn("main @", panel.repo_state.get())

    def test_download_without_url_only_warns(self):
        panel = self.app.panels["isaac_sim"]
        with mock.patch("packman_launcher.app.messagebox.showwarning") as warn:
            panel.download()
        warn.assert_called_once()
        self.assertNotIn("[download]", self.text(panel))

    def test_download_cancelled_does_nothing(self):
        panel = self.app.panels["isaac_sim"]
        dest = Path(self.tmp.name) / "clone"
        self.fill(panel, repo_url=str(self.make_remote()), folder=str(dest))
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=False):
            panel.download()
        self.assertFalse(dest.exists())

    def test_update_of_a_plain_folder_only_warns(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo))
        with mock.patch("packman_launcher.app.messagebox.showwarning") as warn:
            panel.update_repo()
        warn.assert_called_once()

    def test_update_after_confirmation_reports_ok(self):
        import subprocess
        panel = self.app.panels["isaac_sim"]
        dest = Path(self.tmp.name) / "clone"
        subprocess.run(["git", "clone", "-q", str(self.make_remote()), str(dest)], check=True)
        self.fill(panel, folder=str(dest))
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True) as ask:
            panel.update_repo()
        self.assertIn("main", ask.call_args[0][1])
        self.pump(lambda: "[update] OK" in self.text(panel))
        self.assertIn("[update] OK", self.text(panel))

    def test_browse_folder_and_script_fill_the_fields(self):
        panel = self.app.panels["robot"]
        with mock.patch("packman_launcher.app.filedialog.askdirectory", return_value=str(self.repo)):
            panel.browse_folder()
        with mock.patch("packman_launcher.app.filedialog.askopenfilename", return_value=str(self.repo / "demo.sh")):
            panel.browse_script()
        self.assertEqual(panel.vars["folder"].get(), str(self.repo))
        self.assertEqual(panel.vars["entry"].get(), "demo.sh")

    def test_browse_cancelled_keeps_the_fields(self):
        panel = self.app.panels["robot"]
        self.fill(panel, folder="x", entry="y")
        with mock.patch("packman_launcher.app.filedialog.askdirectory", return_value=""):
            panel.browse_folder()
        with mock.patch("packman_launcher.app.filedialog.askopenfilename", return_value=""):
            panel.browse_script()
        self.assertEqual((panel.vars["folder"].get(), panel.vars["entry"].get()), ("x", "y"))

    # ------------------------------------------------------------------ quitting
    def start_long_script(self):
        (self.repo / "long.sh").write_text("echo started\nsleep 60\n", newline="\n")
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, folder=str(self.repo), entry="long.sh")
        panel.launch()
        self.pump(lambda: "started" in self.text(panel))
        return panel

    def test_quit_while_running_can_be_cancelled(self):
        panel = self.start_long_script()
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=False):
            self.app.close()
        self.assertTrue(panel.runner.running)
        self.assertFalse(self.app.closed)

    def test_quit_while_running_stops_the_script_then_closes(self):
        panel = self.start_long_script()
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True):
            self.app.close()
        self.pump(lambda: self.app.closed, timeout=20)
        self.assertTrue(self.app.closed)
        self.assertFalse(panel.runner.running)

    # ------------------------------------------------------------------ smaller behaviours
    def test_buttons_follow_the_process_state(self):
        panel = self.start_long_script()
        self.assertEqual(str(panel.launch_btn["state"]), "disabled")
        self.assertEqual(str(panel.stop_btn["state"]), "normal")

    def test_emoji_never_reach_the_text_widget(self):
        panel = self.app.panels["robot"]
        panel.write("\U0001F464 P8.4 Name \u2192 \u26a0\ufe0f ok")
        self.assertEqual(self.text(panel).strip(), "* P8.4 Name \u2192 * ok")

    @unittest.skipUnless(os.name == "posix", "needs a pseudo-terminal")
    def test_answers_reach_the_script_and_passwords_stay_hidden(self):
        (self.repo / "ask.sh").write_text(
            'read -r -p "Name? " n </dev/tty; echo "hello $n"\n'
            'read -r -s -p "Password: " p </dev/tty; echo "length ${#p}"\n'
            'read -r -p "Press Enter" _ </dev/tty; echo "finished"\n', newline="\n")
        panel = self.app.panels["robot"]
        self.fill(panel, folder=str(self.repo), entry="ask.sh")
        self.assertEqual(str(panel.answer_entry["state"]), "disabled")
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True):
            panel.launch()

        def shown(text):
            def check():
                panel.poll()
                return text in self.text(panel)
            self.pump(check)
            self.assertIn(text, self.text(panel))

        shown("Name? ")
        panel.answer.set("Anna")
        panel.send_answer()
        shown("hello Anna")
        shown("Password: ")
        self.pump(lambda: panel.poll() or panel.answer_entry["show"] == "*")
        self.assertEqual(panel.answer_entry["show"], "*")
        panel.answer.set("secret")
        panel.send_answer()
        self.assertEqual(panel.answer.get(), "")
        shown("length 6")
        self.assertNotIn("secret", self.text(panel))
        shown("Press Enter")
        panel.send_answer()
        shown("finished")
        self.pump(lambda: panel.poll() or "exit code 0" in panel.status.get())
        self.assertEqual(str(panel.answer_entry["state"]), "disabled")
        self.assertFalse(panel.runner.send_line("too late"))

    def test_output_keeps_only_the_newest_lines(self):
        panel = self.app.panels["isaac_sim"]
        with mock.patch("packman_launcher.app.MAX_LOG_LINES", 5):
            for i in range(12):
                panel.write(f"line {i}\n")
        self.assertEqual(self.text(panel).strip().splitlines(), [f"line {i}" for i in range(8, 12)])

    def test_a_second_git_click_while_busy_is_ignored_and_buttons_come_back(self):
        panel = self.app.panels["isaac_sim"]
        dest = Path(self.tmp.name) / "clone"
        self.fill(panel, repo_url=str(self.make_remote()), folder=str(dest))
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True):
            panel.download()
            panel.download()
        self.assertEqual(str(panel.git_buttons[0]["state"]), "disabled")
        self.pump(lambda: "[download] OK" in self.text(panel))
        self.assertEqual(self.text(panel).count("[download] running"), 1)
        self.assertEqual(str(panel.git_buttons[0]["state"]), "normal")
        with mock.patch("packman_launcher.app.messagebox.askokcancel", return_value=True):
            panel.update_repo()
        self.pump(lambda: "[update]" in self.text(panel) and "running" not in self.text(panel).split("[update]")[-1])
        self.assertIn("[update] running", self.text(panel))

    def test_download_with_url_but_no_folder_only_warns(self):
        panel = self.app.panels["isaac_sim"]
        self.fill(panel, repo_url="https://example.org/x.git")
        with mock.patch("packman_launcher.app.messagebox.showwarning") as warn:
            panel.download()
        warn.assert_called_once()

    def test_repository_line_for_empty_and_missing_folder(self):
        panel = self.app.panels["isaac_sim"]
        panel.refresh_repo()
        self.pump(lambda: False, timeout=0.5)
        self.assertEqual(panel.repo_state.get(), "-")
        self.fill(panel, folder=str(self.repo / "nope"))
        panel.refresh_repo()
        self.pump(lambda: "not found" in panel.repo_state.get())
        self.assertEqual(panel.repo_state.get(), "folder not found")

    def test_unreadable_settings_are_reported_in_the_window(self):
        from packman_launcher.app import LauncherApp
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_text("{broken")
        second = LauncherApp(tk.Toplevel(self.root))
        try:
            self.assertIn("[settings] could not read", second.panels["isaac_sim"].log.get("1.0", "end"))
        finally:
            second.destroy()

    def test_settings_that_cannot_be_saved_are_reported(self):
        self.cfg.mkdir(parents=True)          # a folder where the file should be
        self.app.save()
        self.assertIn("[settings] could not save", self.text(self.app.panels["isaac_sim"]))


if __name__ == "__main__":
    unittest.main()
