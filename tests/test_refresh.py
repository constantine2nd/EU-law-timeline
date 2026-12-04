"""tools/refresh.py: fetch, then build, and no build when the fetch failed."""
import contextlib
import io
import unittest
from unittest import mock

import support  # noqa: F401  (puts the tools on the import path)

import refresh


class Refresh(unittest.TestCase):
    def run_with(self, fetched):
        with mock.patch.object(refresh.fetch_ai_acts, "main", return_value=fetched), \
                mock.patch.object(refresh.build_timeline, "build", return_value=refresh.build_timeline.OUT) as built, \
                contextlib.redirect_stdout(io.StringIO()):
            return refresh.main(), built.called

    def test_the_page_is_built_after_a_good_fetch(self):
        self.assertEqual(self.run_with(0), (0, True))

    def test_the_page_is_left_as_it_is_after_a_failed_fetch(self):
        self.assertEqual(self.run_with(1), (1, False))


if __name__ == "__main__":
    unittest.main()
