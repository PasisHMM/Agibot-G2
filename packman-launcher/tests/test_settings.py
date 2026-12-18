import json
import os
import tempfile
import unittest
from pathlib import Path

from packman_launcher.settings import DEMO_KEYS, Demo, Settings, load_settings, save_settings, settings_path


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sub" / "settings.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_gives_the_simulation_and_the_robot_script(self):
        settings, problem = load_settings(self.path)
        self.assertIsNone(problem)
        self.assertEqual(list(settings.demos), list(DEMO_KEYS))
        for demo in settings.demos.values():      # the defaults point at scripts that exist in this repository
            self.assertTrue((Path(demo.folder) / demo.entry).is_file(), demo)
        self.assertEqual(settings.demos["isaac_sim"].entry, "g2-shirt-color/sim/demo_full.sh")
        self.assertEqual(settings.demos["robot"].entry, "g2-shirt-color/lab_g2/g2_demo.sh")

    def test_empty_records_from_an_older_version_get_the_defaults(self):
        self.path.parent.mkdir(parents=True)
        empty = {"repo_url": "", "folder": "", "entry": "", "args": ""}
        self.path.write_text(json.dumps({"demos": {"isaac_sim": empty, "robot": {**empty, "entry": "mine.sh"}}}))
        settings, _ = load_settings(self.path)
        self.assertEqual(settings.demos["isaac_sim"], Settings.default().demos["isaac_sim"])
        # page_url was not in older files: it keeps its default
        self.assertEqual(settings.demos["robot"], Demo("robot", entry="mine.sh", page_url="http://localhost:5001"))

    def test_each_tab_has_its_web_page(self):
        settings, _ = load_settings(self.path)
        self.assertEqual(settings.demos["isaac_sim"].page_url, "http://localhost:8080")
        self.assertEqual(settings.demos["robot"].page_url, "http://localhost:5001")

    def test_a_changed_web_page_is_saved(self):
        s = Settings.default()
        s = s.with_demo(Demo(**{**s.demos["robot"].__dict__, "page_url": "http://localhost:5002"}))
        save_settings(s, self.path)
        self.assertEqual(load_settings(self.path)[0].demos["robot"].page_url, "http://localhost:5002")

    def test_saved_values_come_back_after_restart(self):
        settings, _ = load_settings(self.path)
        settings = settings.with_demo(Demo("robot", repo_url="https://example.org/g2.git", folder="/home/lab/g2",
                                           entry="run.sh", args="--fast"))
        save_settings(settings, self.path)
        again, problem = load_settings(self.path)
        self.assertIsNone(problem)
        self.assertEqual(again.demos["robot"], Demo("robot", "https://example.org/g2.git", "/home/lab/g2", "run.sh", "--fast"))
        self.assertEqual(again.demos["isaac_sim"], Settings.default().demos["isaac_sim"])

    def test_saving_twice_gives_the_same_file(self):
        settings, _ = load_settings(self.path)
        save_settings(settings, self.path)
        first = self.path.read_text(encoding="utf-8")
        save_settings(settings, self.path)
        self.assertEqual(first, self.path.read_text(encoding="utf-8"))
        self.assertEqual(os.listdir(self.path.parent), ["settings.json"])  # no temp file left behind

    def test_corrupt_file_gives_defaults_and_a_message(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{not json", encoding="utf-8")
        settings, problem = load_settings(self.path)
        self.assertIn("settings.json", problem)
        self.assertEqual(settings, Settings.default())

    def test_unknown_and_wrongly_typed_fields_are_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"demos": {"robot": {"folder": 5, "entry": "a.sh", "bogus": 1}, "other": {}}}),
                             encoding="utf-8")
        settings, problem = load_settings(self.path)
        self.assertIsNone(problem)
        self.assertEqual(settings.demos["robot"], Demo("robot", entry="a.sh", page_url="http://localhost:5001"))
        self.assertNotIn("other", settings.demos)

    def test_environment_variable_overrides_the_location(self):
        old = os.environ.get("PACKMAN_LAUNCHER_CONFIG")
        os.environ["PACKMAN_LAUNCHER_CONFIG"] = str(self.path)
        try:
            self.assertEqual(settings_path(), self.path)
        finally:
            if old is None:
                del os.environ["PACKMAN_LAUNCHER_CONFIG"]
            else:
                os.environ["PACKMAN_LAUNCHER_CONFIG"] = old

    def test_linux_location_follows_xdg_config_home(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name}), mock.patch("sys.platform", "linux"):
            os.environ.pop("PACKMAN_LAUNCHER_CONFIG", None)
            self.assertEqual(settings_path(), Path(self.tmp.name) / "packman-launcher" / "settings.json")

    def test_linux_location_without_xdg_is_dot_config(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {}), mock.patch("sys.platform", "linux"):
            os.environ.pop("PACKMAN_LAUNCHER_CONFIG", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertEqual(settings_path(), Path.home() / ".config" / "packman-launcher" / "settings.json")

    def test_windows_location_is_appdata(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"APPDATA": self.tmp.name}), mock.patch("sys.platform", "win32"):
            os.environ.pop("PACKMAN_LAUNCHER_CONFIG", None)
            self.assertEqual(settings_path(), Path(self.tmp.name) / "packman-launcher" / "settings.json")

    def test_save_creates_missing_parent_folders(self):
        deep = Path(self.tmp.name) / "a" / "b" / "c" / "settings.json"
        save_settings(Settings.default(), deep)
        self.assertEqual(load_settings(deep), (Settings.default(), None))

    def test_default_location_is_in_the_user_config_folder(self):
        old = os.environ.pop("PACKMAN_LAUNCHER_CONFIG", None)
        try:
            p = settings_path()
            self.assertEqual(p.name, "settings.json")
            self.assertEqual(p.parent.name, "packman-launcher")
        finally:
            if old is not None:
                os.environ["PACKMAN_LAUNCHER_CONFIG"] = old


if __name__ == "__main__":
    unittest.main()
