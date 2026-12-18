import subprocess
import tempfile
import unittest
from pathlib import Path

from packman_launcher import gitrepo


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(cwd, name, text):
    (Path(cwd) / name).write_text(text)
    git(cwd, "add", name)
    git(cwd, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", f"change {name}")


class GitRepoTest(unittest.TestCase):
    """Real git on throw-away repositories: an 'upstream' working repo, served through a bare copy."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.upstream = root / "upstream"
        self.upstream.mkdir()
        git(self.upstream, "init", "-q", "-b", "main")
        commit(self.upstream, "a.txt", "one")
        self.bare = root / "remote.git"
        git(root, "clone", "-q", "--bare", str(self.upstream), str(self.bare))
        git(self.upstream, "remote", "add", "origin", str(self.bare))
        self.clone = root / "lab" / "demo"

    def tearDown(self):
        self.tmp.cleanup()

    def push_new_commit(self, name="b.txt"):
        commit(self.upstream, name, "two")
        git(self.upstream, "push", "-q", "origin", "main")

    def test_clone_into_a_new_folder(self):
        result = gitrepo.clone(str(self.bare), str(self.clone))
        self.assertTrue(result.ok, result.output)
        self.assertTrue((self.clone / "a.txt").exists())

    def test_clone_refuses_a_non_empty_folder(self):
        self.clone.mkdir(parents=True)
        (self.clone / "mine.txt").write_text("keep me")
        result = gitrepo.clone(str(self.bare), str(self.clone))
        self.assertFalse(result.ok)
        self.assertEqual((self.clone / "mine.txt").read_text(), "keep me")

    def test_clone_needs_a_url(self):
        self.assertFalse(gitrepo.clone("  ", str(self.clone)).ok)

    def test_info_shows_branch_commit_and_clean_state(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        info = gitrepo.info(str(self.clone))
        self.assertEqual(info.branch, "main")
        self.assertEqual(info.commit, git(self.clone, "rev-parse", "--short", "HEAD"))
        self.assertEqual(info.subject, "change a.txt")
        self.assertFalse(info.dirty)
        self.assertIsNone(info.error)

    def test_info_on_a_plain_folder_reports_not_a_repository(self):
        self.clone.mkdir(parents=True)
        info = gitrepo.info(str(self.clone))
        self.assertIsNotNone(info.error)

    def test_update_fast_forwards_a_clean_clone(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        self.push_new_commit()
        result = gitrepo.update(str(self.clone))
        self.assertTrue(result.ok, result.output)
        self.assertTrue((self.clone / "b.txt").exists())

    def test_update_refuses_uncommitted_changes_and_keeps_them(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        self.push_new_commit()
        (self.clone / "a.txt").write_text("my local edit")
        result = gitrepo.update(str(self.clone))
        self.assertFalse(result.ok)
        self.assertIn("uncommitted", result.output)
        self.assertEqual((self.clone / "a.txt").read_text(), "my local edit")
        self.assertFalse((self.clone / "b.txt").exists())

    def test_update_never_switches_branch(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        git(self.clone, "checkout", "-q", "-b", "experiment")
        self.push_new_commit()
        result = gitrepo.update(str(self.clone))
        self.assertEqual(git(self.clone, "rev-parse", "--abbrev-ref", "HEAD"), "experiment")
        self.assertFalse(result.ok)  # no upstream for 'experiment': nothing is pulled
        self.assertFalse((self.clone / "b.txt").exists())

    def test_update_refuses_a_diverged_branch(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        self.push_new_commit()
        commit(self.clone, "local.txt", "mine")
        result = gitrepo.update(str(self.clone))
        self.assertFalse(result.ok)
        self.assertTrue((self.clone / "local.txt").exists())

    def test_update_twice_is_harmless(self):
        gitrepo.clone(str(self.bare), str(self.clone))
        self.push_new_commit()
        self.assertTrue(gitrepo.update(str(self.clone)).ok)
        self.assertTrue(gitrepo.update(str(self.clone)).ok)


if __name__ == "__main__":
    unittest.main()
