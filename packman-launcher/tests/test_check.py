import tempfile
import unittest
from pathlib import Path

from packman_launcher.command import check_environment
from packman_launcher.settings import Demo


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "run.sh").write_text("echo hi\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_everything_present_gives_only_ok_lines(self):
        lines = check_environment(Demo("robot", folder=str(self.repo), entry="run.sh"), which=lambda name: f"/usr/bin/{name}")
        self.assertTrue(all(ok for ok, _ in lines), lines)
        self.assertTrue(any("bash" in msg for _, msg in lines))

    def test_missing_interpreter_is_a_failed_line(self):
        lines = check_environment(Demo("robot", folder=str(self.repo), entry="run.sh"), which=lambda name: None)
        self.assertIn((False, "bash not found on PATH"), lines)

    def test_invalid_settings_are_failed_lines(self):
        lines = check_environment(Demo("robot"), which=lambda name: "/x")
        self.assertEqual([ok for ok, _ in lines], [False, False])


if __name__ == "__main__":
    unittest.main()
