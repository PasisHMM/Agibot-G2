import unittest

from packman_launcher.app import page_problem


class PageTest(unittest.TestCase):
    def test_local_pages_are_accepted(self):
        for url in ("http://localhost:8080", "http://localhost:5001", "https://example.org/x"):
            self.assertIsNone(page_problem(url), url)

    def test_empty_or_non_web_addresses_are_refused(self):
        self.assertIn("No web page", page_problem(""))
        for url in ("localhost:8080", "file:///etc/passwd", "javascript:alert(1)", "http:// x"):
            self.assertIn("Not a web address", page_problem(url), url)
