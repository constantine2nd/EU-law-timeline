"""The repository as it is committed: its data, notes and languages build without a fault, and the built page that
is committed is the one the build writes. A failure here means a file was changed without the others that go with it.
"""
import contextlib
import filecmp
import io
import json
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from support import ROOT, faults

import build_timeline as build
import fetch_ai_acts as fetch


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One build of the repository's own files, written to a temporary folder."""
        cls.folder = tempfile.TemporaryDirectory()
        out = pathlib.Path(cls.folder.name)
        with mock.patch.object(build, "OUT", out / "timeline.html"), mock.patch.object(build, "TITLES_OUT", out / "timeline-titles"), \
                mock.patch.object(build, "CALENDARS_OUT", out / "timeline-calendar"), \
                mock.patch.object(build, "ROOT", out), faults() as cls.said, contextlib.redirect_stdout(io.StringIO()):
            cls.page = build.build()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_the_build_finds_no_fault(self):
        self.assertEqual(self.said, [])

    def test_the_committed_page_is_the_built_one(self):
        self.assertTrue(self.page.read_bytes() == (ROOT / "timeline.html").read_bytes(),
                        "timeline.html is not what the build writes: run python3 tools/build_timeline.py")

    def test_the_committed_titles_are_the_built_ones(self):
        built, committed = self.page.with_name("timeline-titles"), ROOT / "timeline-titles"
        names = sorted(path.name for path in built.iterdir())
        self.assertEqual(sorted(path.name for path in committed.iterdir()), names)
        _, different, missing = filecmp.cmpfiles(built, committed, names, shallow=False)
        self.assertEqual((different, missing), ([], []), "run python3 tools/build_timeline.py")


    def test_the_committed_calendars_are_the_built_ones(self):
        built, committed = self.page.with_name("timeline-calendar"), ROOT / "timeline-calendar"
        names = sorted(path.name for path in built.iterdir())
        self.assertEqual(sorted(path.name for path in committed.iterdir()), names)
        _, different, missing = filecmp.cmpfiles(built, committed, names, shallow=False)
        self.assertEqual((different, missing), ([], []), "run python3 tools/build_timeline.py")


class Sources(unittest.TestCase):
    def test_every_kind_of_mark_of_the_page_has_a_source_but_the_date_from_the_acts_text(self):
        template = (ROOT / "tools" / "timeline.template.html").read_text(encoding="utf-8")
        kinds = set(re.findall(r"^    (\w+): \{ label: ", template, re.MULTILINE))
        self.assertGreater(len(kinds), 10)
        # "text": a date from tools/provisions.json, which the page says is not from Cellar
        self.assertEqual(kinds - {"text"}, set(fetch.SOURCES))


class Published(unittest.TestCase):
    """What goes online with the page."""

    def test_the_workflow_publishes_the_calendars_the_page_links_to(self):
        workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn("cp -r timeline-calendar _site/", workflow)
        self.assertIn("- timeline-calendar/**", workflow)
        self.assertIn('href: "timeline-calendar/"', (ROOT / "tools" / "timeline.template.html").read_text(encoding="utf-8"))

    def test_the_refresh_commits_everything_the_build_writes(self):
        # a built file the refresh leaves out is stale on main after the merge: the tests there fail, nothing is published
        workflow = (ROOT / ".github" / "workflows" / "refresh.yml").read_text(encoding="utf-8")
        added = re.findall(r"^ +git add -- (.+)$", workflow, re.MULTILINE)
        self.assertEqual(len(added), 1)
        self.assertEqual(set(added[0].split()),
                         {"data", build.OUT.name, build.TITLES_OUT.name, build.CALENDARS_OUT.name})

    def test_a_calendar_calls_a_date_what_the_page_calls_its_mark(self):
        template = (ROOT / "tools" / "timeline.template.html").read_text(encoding="utf-8")
        labels = dict(re.findall(r'^    (\w+): \{ label: "([^"]+)"', template, re.MULTILINE))
        for kind, label in build.CALENDAR_KINDS.items():
            self.assertEqual(labels[kind], label)

    def test_the_preview_picture_is_the_size_the_page_says(self):
        picture = (ROOT / "preview.png").read_bytes()
        self.assertEqual(picture[:8], b"\x89PNG\r\n\x1a\n")
        width, height = (int.from_bytes(picture[at:at + 4], "big") for at in (16, 20))
        page = (ROOT / "timeline.html").read_text(encoding="utf-8")
        self.assertIn(f'<meta property="og:image:width" content="{width}">', page)
        self.assertIn(f'<meta property="og:image:height" content="{height}">', page)

    def test_the_workflow_publishes_the_picture_the_page_names(self):
        page = (ROOT / "timeline.html").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn('<meta property="og:image" content="https://eu-law.tesons.dev/preview.png">', page)
        self.assertIn("cp preview.png _site/", workflow)
        self.assertIn("      - preview.png\n", workflow)


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "data" / "ai-acts.json").read_text(encoding="utf-8"))

    def test_the_data_holds_the_acts_of_the_list_in_its_order(self):
        self.assertEqual([(act["celex"], act["short_name"], act["priority"]) for act in self.data["acts"]], fetch.ACTS,
                         "data/ai-acts.json and the ACTS list differ: run python3 tools/refresh.py")

    def test_the_stored_data_has_no_loss_against_itself(self):
        # the comparison that guards a refresh can read the data as it is stored
        self.assertEqual(fetch.losses(self.data["acts"], self.data["acts"]), [])

    def test_every_date_is_a_real_one_and_every_list_is_in_order(self):
        for act in self.data["acts"]:
            for field in ("application_dates", "deadlines"):
                self.assertEqual(act[field], sorted(act[field]), act["short_name"])
                self.assertTrue(all(fetch.real(date) for date in act[field]), act["short_name"])
            for linked in fetch.documents(act):
                self.assertTrue(linked["date"] is None or fetch.real(linked["date"]), linked["celex"])

    def test_titles_are_for_documents_of_the_data_in_languages_of_the_eu(self):
        titles = json.loads((ROOT / "data" / "titles.json").read_text(encoding="utf-8"))
        used = {linked["celex"] for act in self.data["acts"] for linked in fetch.documents(act)}
        self.assertTrue(set(titles) <= set(fetch.LANGUAGE_CODES.values()) - {"en"})
        for code, of_language in titles.items():
            self.assertTrue(set(of_language) <= used, code)


class Languages(unittest.TestCase):
    def test_every_language_file_is_kept_in_one_format(self):
        # one space of indent and real characters: a file written otherwise shows as changed from top to bottom
        for path in sorted((ROOT / "tools" / "lang").glob("*.json")):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(json.dumps(json.loads(text), ensure_ascii=False, indent=1) + "\n", text, path.name)

    def test_the_page_has_the_24_languages_of_the_eu_and_serbian(self):
        codes = {path.stem for path in (ROOT / "tools" / "lang").glob("*.json")}
        self.assertEqual(codes, (set(fetch.LANGUAGE_CODES.values()) - {"en"}) | {"sr"})


if __name__ == "__main__":
    unittest.main()
