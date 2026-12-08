"""tools/stamp.py: the date of the last check, written into the copy of the page that is published."""
import contextlib
import io
import pathlib
import tempfile
import unittest

from support import ROOT, faults

import stamp

PAGE = "<script>\n  var DATA = {};\n  var LAST_CHECK = null;\n</script>\n"


class Stamped(unittest.TestCase):
    def test_the_date_goes_where_the_page_keeps_it(self):
        self.assertEqual(stamp.stamped(PAGE, "2026-12-14"),
                         '<script>\n  var DATA = {};\n  var LAST_CHECK = {"on":"2026-12-14","pending":false};\n</script>\n')

    def test_a_change_that_waits(self):
        self.assertIn('var LAST_CHECK = {"on":"2026-12-14","pending":true};', stamp.stamped(PAGE, "2026-12-14", True))

    def test_what_is_not_a_date_is_refused(self):
        for wrong in ("2026-13-01", "14 Dec 2026", "", "20261214", "2026-12-14T05:17:00Z"):
            with self.assertRaises(ValueError, msg=wrong):
                stamp.stamped(PAGE, wrong)

    def test_a_page_without_the_place_or_with_two_is_refused(self):
        for page in ("<script></script>", PAGE + PAGE, stamp.stamped(PAGE, "2026-12-14")):
            with self.assertRaises(ValueError):
                stamp.stamped(page, "2026-12-14")

    def test_the_built_page_has_the_place_once(self):
        for name in ("timeline.html", "tools/timeline.template.html"):
            self.assertEqual((ROOT / name).read_text(encoding="utf-8").count(stamp.PLACE), 1, name)


class Main(unittest.TestCase):
    def run_with(self, page, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "index.html"
            path.write_text(page, encoding="utf-8")
            with faults() as said, contextlib.redirect_stdout(io.StringIO()) as printed:
                code = stamp.main([str(path), *arguments])
            return code, path.read_text(encoding="utf-8"), said, printed.getvalue()

    def test_the_copy_is_changed_and_it_says_so(self):
        code, page, said, printed = self.run_with(PAGE, "2026-12-14", "--pending")
        self.assertEqual((code, said), (0, []))
        self.assertIn('"on":"2026-12-14","pending":true', page)
        self.assertIn("Cellar last asked on 2026-12-14, a change is waiting for review", printed)

    def test_a_fault_leaves_the_copy_as_it_was(self):
        code, page, said, _ = self.run_with(PAGE, "yesterday")
        self.assertEqual((code, page), (1, PAGE))
        self.assertEqual(len(said), 1)

    def test_too_few_arguments(self):
        with faults(), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(stamp.main(["only-the-page"]), 2)


if __name__ == "__main__":
    unittest.main()
