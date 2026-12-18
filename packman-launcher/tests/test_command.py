import os
import sys
import tempfile
import unittest
from pathlib import Path

from packman_launcher.command import build_command
from packman_launcher.settings import Demo


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "my repo"
        (self.repo / "sim").mkdir(parents=True)
        (self.repo / "sim" / "demo_full.sh").write_text("echo hi\n")
        (self.repo / "app.py").write_text("print('hi')\n")
        (self.repo / "tool").write_text("x")

    def tearDown(self):
        self.tmp.cleanup()

    def demo(self, **kw):
        return Demo("isaac_sim", **{"folder": str(self.repo), "entry": "sim/demo_full.sh", **kw})

    def test_shell_script_runs_with_bash_in_the_repository_folder(self):
        launch = build_command(self.demo(args="--scene basic --camera 'virtual cam'"))
        self.assertEqual(launch.problems, [])
        self.assertEqual(launch.argv, ["bash", str(self.repo / "sim" / "demo_full.sh"), "--scene", "basic",
                                       "--camera", "virtual cam"])
        self.assertEqual(launch.cwd, str(self.repo))

    def test_preview_is_a_copyable_shell_line(self):
        launch = build_command(self.demo(args="--scene basic"))
        self.assertEqual(launch.preview, f"cd '{self.repo}' && bash '{self.repo / 'sim' / 'demo_full.sh'}' --scene basic")

    def test_python_script_runs_with_python3(self):
        launch = build_command(self.demo(entry="app.py"))
        self.assertEqual(launch.argv[0], "python3")

    def test_other_files_are_run_directly(self):
        launch = build_command(self.demo(entry="tool"))
        self.assertEqual(launch.argv, [str(self.repo / "tool")])

    def test_absolute_entry_inside_the_folder_is_accepted(self):
        launch = build_command(self.demo(entry=str(self.repo / "app.py")))
        self.assertEqual(launch.problems, [])

    def test_missing_folder_is_reported(self):
        launch = build_command(self.demo(folder=str(self.repo / "nope")))
        self.assertIsNone(launch.argv)
        self.assertTrue(any("folder" in p for p in launch.problems))

    def test_empty_fields_are_reported(self):
        launch = build_command(Demo("robot"))
        self.assertIsNone(launch.argv)
        self.assertEqual(len(launch.problems), 2)

    def test_missing_script_is_reported(self):
        launch = build_command(self.demo(entry="sim/gone.sh"))
        self.assertIsNone(launch.argv)
        self.assertTrue(any("gone.sh" in p for p in launch.problems))

    def test_script_outside_the_folder_is_refused(self):
        outside = Path(self.tmp.name) / "evil.sh"
        outside.write_text("x")
        launch = build_command(self.demo(entry="../evil.sh"))
        self.assertIsNone(launch.argv)
        self.assertTrue(any("inside" in p for p in launch.problems))

    def test_unbalanced_quotes_are_reported(self):
        launch = build_command(self.demo(args="--scene 'basic"))
        self.assertIsNone(launch.argv)
        self.assertTrue(any("arguments" in p for p in launch.problems))


if __name__ == "__main__":
    unittest.main()
