"""tools/build_timeline.py: the faults it finds in a language file and in the notes, and the page it writes.

Each test builds from files of its own in a temporary folder; the repository's data is checked in test_repository.py.
"""
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from support import faults

import build_timeline as build

ACT = "32024R1689"
TEMPLATE = """<html><p data-t>Timeline</p><script>
var DATA = __DATA__; var LANGS = __LANGS__; var TITLE_LANGS = __TITLE_LANGS__;
T("Checked against Cellar on {date}."); T("Applies from");
</script></html>
"""
MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"]


def data(**changed):
    act = {"celex": ACT, "short_name": "AI Act", "date": "2024-06-13", "application_dates": ["2024-08-01", "2025-02-02"],
           "versions": [{"celex": "02024R1689-20240712", "date": "2024-07-12"},
                        {"celex": "02024R1689-20260727", "date": "2026-07-27"}]}
    return {"checked_on": "2026-12-04", "acts": [act | changed]}


def language(**texts):
    return {"language": {"name": "Srpski", "code": "sr-Latn", "months": MONTHS, "date": "{d}. {mon} {y}."},
            "texts": {"AI Act": "Akt o veštačkoj inteligenciji", **texts}}


def notes(*dates, **changed):
    entry = {"source": "Article 113", "checked_against": "02024R1689-20260727",
             "dates": list(dates) or [{"date": "2024-08-01", "text": "Enters into force."},
                                      {"date": "2025-02-02", "text": "Chapters I and II, not yet {2026-12-02}."}]}
    return {"acts": {ACT: entry | changed}}


class LanguageFile(unittest.TestCase):
    def problems(self, of_language, of_data=None):
        return build.problems(of_language, of_data or data(), TEMPLATE)

    def test_a_good_file_has_no_fault(self):
        self.assertEqual(self.problems(language(**{"Timeline": "Vremenska linija", "Applies from": "Primenjuje se od",
                                                    "Checked against Cellar on {date}.": "Provereno u Cellaru {date}"})), [])

    def test_what_the_language_says_about_itself(self):
        broken = language()
        broken["language"] = {"months": MONTHS[:11], "date": "{d}. {mon}"}
        self.assertEqual(self.problems(broken), ["no name for the list of languages", "months: 12 are needed",
                                                 "date: needs {d}, {mon} and {y}"])

    def test_an_act_without_a_name(self):
        broken = language()
        del broken["texts"]["AI Act"]
        self.assertEqual(self.problems(broken), ["no name for the act: AI Act"])

    def test_a_text_the_page_does_not_have(self):
        self.assertEqual(self.problems(language(**{"Gone from the page": "Nema"})),
                         ["a text the page does not have: 'Gone from the page'"])

    def test_the_kinds_of_act_are_texts_of_the_page(self):
        self.assertEqual(self.problems(language(Regulation="Uredba", Directive="Direktiva", Decision="Odluka")), [])

    def test_a_value_the_translation_lost(self):
        self.assertEqual(self.problems(language(**{"Checked against Cellar on {date}.": "Provereno u Cellaru."})),
                         ["{date} is missing in the translation of 'Checked against Cellar on {date}.'"])

    def test_a_text_that_runs_over_two_lines_in_the_page_is_found(self):
        template = TEMPLATE.replace("Timeline", "The\n      timeline")
        self.assertEqual(build.problems(language(**{"The timeline": "Linija"}), data(), template), [])

    def with_notes(self):
        of_data = data()
        of_data["acts"][0]["provisions"] = {"source": "Article 113", "version_date": None, "dates": {
            "2025-02-02": {"text": "Chapters I and II, not yet {2026-12-02}."}}}
        return of_data

    def test_a_note_and_its_source_need_a_translation(self):
        self.assertEqual(self.problems(language(), self.with_notes()),
                         ["no translation of the note: 'Article 113'",
                          "no translation of the note: 'Chapters I and II, not yet {2026-12-02}.'"])

    def test_a_translated_note_is_a_text_of_the_page(self):
        translated = language(**{"Article 113": "Član 113", "Chapters I and II, not yet {2026-12-02}.": "Poglavlja I i II, još ne {2026-12-02}."})
        self.assertEqual(self.problems(translated, self.with_notes()), [])

    def test_a_date_the_translation_of_a_note_lost(self):
        translated = language(**{"Article 113": "Član 113", "Chapters I and II, not yet {2026-12-02}.": "Poglavlja I i II."})
        self.assertEqual(self.problems(translated, self.with_notes()),
                         ["{2026-12-02} is missing in the translation of 'Chapters I and II, not yet {2026-12-02}.'"])


class Notes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = pathlib.Path(folder.name) / "provisions.json"
        patch = mock.patch.object(build, "PROVISIONS", self.file)
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, content, of_data=None):
        """The faults found, and the act with whatever notes it got."""
        if content is not None:
            self.file.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        of_data = of_data or data()
        return build.add_provisions(of_data), of_data["acts"][0]

    def test_good_notes_go_with_their_act(self):
        found, act = self.add(notes())
        self.assertEqual(found, [])
        self.assertEqual(act["provisions"], {"source": "Article 113", "version_date": "2026-07-27", "dates": {
            "2024-08-01": {"text": "Enters into force."}, "2025-02-02": {"text": "Chapters I and II, not yet {2026-12-02}."}}})

    def test_no_file_no_notes_and_no_fault(self):
        found, act = self.add(None)
        self.assertEqual(found, [])
        self.assertNotIn("provisions", act)

    def test_a_file_that_cannot_be_read(self):
        for content in ("{ not json", "[]", '{"no acts": 1}'):
            found, act = self.add(content)
            self.assertEqual(len(found), 1, content)
            self.assertIn("could not be read", found[0])
            self.assertTrue(found[0].endswith("the page has no notes"))
            self.assertNotIn("provisions", act)

    def test_an_act_that_is_not_on_the_page(self):
        found, act = self.add({"acts": {"32099R0001": notes()["acts"][ACT]}})
        self.assertEqual(found, ["32099R0001 is not an act on the page"])
        self.assertNotIn("provisions", act)

    def test_notes_without_a_source_are_left_out(self):
        found, act = self.add(notes(source=""))
        self.assertEqual(found, [f"{ACT}: no source; its notes were left out"])
        self.assertNotIn("provisions", act)

    def test_a_note_without_a_date_or_a_text_is_left_out(self):
        found, act = self.add(notes({"date": "2024-08-01", "text": "Enters into force."}, {"date": "2 Feb 2025", "text": "Chapters."},
                                    {"date": "2025-02-02", "text": ""}, {"text": "No date."}))
        self.assertEqual(len([line for line in found if "a note needs a date" in line]), 3)
        self.assertEqual(list(act["provisions"]["dates"]), ["2024-08-01"])

    def test_of_two_notes_for_a_date_the_first_is_kept(self):
        found, act = self.add(notes({"date": "2024-08-01", "text": "First."}, {"date": "2024-08-01", "text": "Second."},
                                    {"date": "2025-02-02", "text": "Chapters."}))
        self.assertEqual(found, [f"{ACT}: two notes for 2024-08-01; the first was kept"])
        self.assertEqual(act["provisions"]["dates"]["2024-08-01"], {"text": "First."})

    def test_an_application_date_of_cellar_without_a_note(self):
        found, _ = self.add(notes({"date": "2024-08-01", "text": "Enters into force."}))
        self.assertEqual(found, [f"{ACT}: no note for the application date 2025-02-02, which Cellar lists"])

    def test_an_application_date_before_the_act_needs_no_note(self):
        found, _ = self.add(notes(), data(application_dates=["2022-02-17", "2024-08-01", "2025-02-02"]))
        self.assertEqual(found, [])

    def test_a_date_cellar_does_not_list_is_a_note_like_any_other(self):
        found, act = self.add(notes({"date": "2024-08-01", "text": "Enters into force."}, {"date": "2025-02-02", "text": "Chapters."},
                                    {"date": "2027-12-02", "text": "High-risk."}))
        self.assertEqual(found, [])
        self.assertEqual(act["provisions"]["dates"]["2027-12-02"], {"text": "High-risk."})

    def test_a_replaced_date_is_marked(self):
        found, act = self.add(notes({"date": "2024-08-01", "text": "Enters into force."},
                                    {"date": "2025-02-02", "text": "Was for Article 6(1).", "replaced": True}))
        self.assertEqual(found, [])
        self.assertEqual(act["provisions"]["dates"]["2025-02-02"], {"text": "Was for Article 6(1).", "replaced": True})

    def test_a_replaced_date_that_cellar_dropped_too(self):
        found, _ = self.add(notes({"date": "2024-08-01", "text": "Enters into force."}, {"date": "2025-02-02", "text": "Chapters."},
                                  {"date": "2027-08-02", "text": "Was for Article 6(1).", "replaced": True}))
        self.assertEqual(len(found), 1)
        self.assertIn("2027-08-02 is marked as replaced, but Cellar no longer lists it", found[0])

    def test_the_act_has_a_newer_consolidated_version_than_the_notes_were_read_in(self):
        found, act = self.add(notes(checked_against="02024R1689-20240712"))
        self.assertEqual(found, [f"{ACT}: the act has a newer consolidated version, 02024R1689-20260727: check the notes "
                                 "against it and name it in checked_against"])
        self.assertEqual(act["provisions"]["version_date"], "2024-07-12")

    def test_a_version_that_is_not_one_of_the_act(self):
        found, act = self.add(notes(checked_against="02016R0679-20160504"))
        self.assertIn("checked_against names 02016R0679-20160504, which is not a consolidated version of the act", found[0])
        self.assertIsNone(act["provisions"]["version_date"])

    def test_notes_read_in_the_act_itself_when_it_has_no_consolidated_version(self):
        entry = notes()
        del entry["acts"][ACT]["checked_against"]
        found, act = self.add(entry, data(versions=[]))
        self.assertEqual(found, [])
        self.assertIsNone(act["provisions"]["version_date"])

    def test_the_first_consolidated_version_of_an_act_whose_notes_named_none(self):
        entry = notes()
        del entry["acts"][ACT]["checked_against"]
        found, _ = self.add(entry)
        self.assertEqual(len(found), 1)
        self.assertIn("the act has a newer consolidated version", found[0])

    def test_the_texts_of_the_notes_are_the_source_and_each_note(self):
        _, act = self.add(notes())
        self.assertEqual(build.note_texts({"acts": [act, {"celex": "32016R0679"}]}),
                         ["Article 113", "Enters into force.", "Chapters I and II, not yet {2026-12-02}."])


def with_notes(of_data, of_notes):
    """The data with its notes put with their acts, as the build does it."""
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "provisions.json"
        path.write_text(json.dumps(of_notes), encoding="utf-8")
        with mock.patch.object(build, "PROVISIONS", path):
            build.add_provisions(of_data)
    return of_data


class Applies(unittest.TestCase):
    """applies(): the dates of the row "Applies" with their kinds, as the page draws them."""

    def kinds(self, of_notes=None, **changed):
        of_data = data(**changed)
        if of_notes:
            with_notes(of_data, of_notes)
        return build.applies(of_data["acts"][0])

    def test_the_first_date_is_the_entry_into_force_and_the_later_ones_application_dates(self):
        self.assertEqual(self.kinds(), [("2024-08-01", "force"), ("2025-02-02", "applies")])

    def test_a_date_before_the_adoption_is_not_the_entry_into_force(self):
        self.assertEqual(self.kinds(application_dates=["2022-02-17", "2024-08-01"]),
                         [("2022-02-17", "early"), ("2024-08-01", "force")])

    def test_a_date_of_the_notes_that_cellar_does_not_list(self):
        of_notes = notes({"date": "2024-08-01", "text": "In force."}, {"date": "2025-02-02", "text": "Chapter I."},
                         {"date": "2027-12-02", "text": "Chapter III."})
        self.assertEqual(self.kinds(of_notes)[-1], ("2027-12-02", "text"))

    def test_a_date_the_text_no_longer_has(self):
        of_notes = notes({"date": "2024-08-01", "text": "In force."}, {"date": "2025-02-02", "text": "Once.", "replaced": True})
        self.assertEqual(self.kinds(of_notes), [("2024-08-01", "force"), ("2025-02-02", "replaced")])

    def test_the_transposition_deadline_and_the_end_of_validity(self):
        self.assertEqual(self.kinds(transposition_date="2026-12-09", end_of_validity="2030-01-01")[2:],
                         [("2026-12-09", "transposition"), ("2030-01-01", "ended")])


class Calendar(unittest.TestCase):
    """calendar(): the calendar file of an act."""

    def text(self, of_notes=None, **changed):
        of_data = data(**changed)
        if of_notes:
            with_notes(of_data, of_notes)
        return build.calendar(of_data["acts"][0], of_data["checked_on"])

    def entries(self, *arguments, **changed):
        text = self.text(*arguments, **changed).replace("\r\n ", "")   # unfolded
        return [dict(line.split(":", 1) for line in entry.split("\r\n") if ":" in line)
                for entry in text.split("BEGIN:VEVENT")[1:]]

    def test_one_whole_day_entry_a_date(self):
        first, second = self.entries()
        self.assertEqual(first["DTSTART;VALUE=DATE"], "20240801")
        self.assertEqual(first["SUMMARY"], "AI Act: entry into force")
        self.assertEqual(second["SUMMARY"], "AI Act: application date")
        self.assertEqual(second["URL"], "https://eu-law.tesons.dev/#act=32024R1689&mark=2025-02-02")

    def test_the_file_is_a_calendar_with_the_acts_name(self):
        text = self.text()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(text.endswith("END:VEVENT\r\nEND:VCALENDAR\r\n"))
        self.assertIn("X-WR-CALNAME:AI Act (EU law timeline)\r\n", text)

    def test_every_line_ends_as_the_format_asks_and_has_at_most_75_bytes(self):
        text = self.text(notes())
        self.assertEqual(text.count("\n"), text.count("\r\n"))
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n")))

    def test_an_entry_keeps_its_name_from_one_build_to_the_next(self):
        self.assertEqual(self.entries()[1]["UID"], "32024R1689-2025-02-02-applies@eu-law.tesons.dev")
        self.assertEqual(self.entries()[1]["DTSTAMP"], "20261204T000000Z")   # the date of the check, not of the build

    def test_a_note_is_in_the_entry_with_its_dates_in_words_and_what_it_is_not(self):
        about = self.entries(notes())[1]["DESCRIPTION"]
        self.assertIn("Chapters I and II\\, not yet 2 Dec 2026.", about)
        self.assertIn("Read from the act's text: Article 113.", about)
        self.assertIn("has no legal effect", about)
        self.assertIn("The act's text on EUR-Lex decides.", about)

    def test_a_date_from_the_acts_text_does_not_say_it_is_cellars(self):
        of_notes = notes({"date": "2024-08-01", "text": "In force."}, {"date": "2025-02-02", "text": "Chapter I."},
                         {"date": "2027-12-02", "text": "Chapter III."})
        entries = self.entries(of_notes)
        self.assertEqual(entries[2]["SUMMARY"], "AI Act: application date from the act's text")
        self.assertNotIn("as Cellar", entries[2]["DESCRIPTION"])
        self.assertIn("as Cellar", entries[1]["DESCRIPTION"])

    def test_a_date_the_text_no_longer_has_is_left_out(self):
        of_notes = notes({"date": "2024-08-01", "text": "In force."}, {"date": "2025-02-02", "text": "Once.", "replaced": True})
        self.assertEqual([entry["DTSTART;VALUE=DATE"] for entry in self.entries(of_notes)], ["20240801"])

    def test_two_marks_on_one_date_carry_their_kind_in_the_link(self):
        entries = self.entries(transposition_date="2025-02-02")
        self.assertEqual([entry["URL"].split("mark=")[1] for entry in entries[1:]],
                         ["2025-02-02~applies", "2025-02-02~transposition"])

    def test_an_act_without_a_date_has_no_calendar(self):
        self.assertIsNone(self.text(application_dates=[]))

    def test_a_comma_a_semicolon_and_a_long_text_in_a_line(self):
        self.assertEqual(build.calendar_line("SUMMARY", "a, b; c"), "SUMMARY:a\\, b\\; c")
        folded = build.calendar_line("DESCRIPTION", "é" * 100)
        self.assertEqual(folded.replace("\r\n ", ""), "DESCRIPTION:" + "é" * 100)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in folded.split("\r\n")))


class Page(unittest.TestCase):
    """build(): the page and the titles' files, in a folder of its own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        (self.root / "data").mkdir()
        (self.root / "lang").mkdir()
        places = {"ROOT": self.root, "DATA": self.root / "data" / "ai-acts.json", "TITLES": self.root / "data" / "titles.json",
                  "TEMPLATE": self.root / "template.html", "LANGUAGES": self.root / "lang", "OUT": self.root / "timeline.html",
                  "TITLES_OUT": self.root / "timeline-titles", "PROVISIONS": self.root / "provisions.json",
                  "CALENDARS_OUT": self.root / "timeline-calendar"}
        for name, value in places.items():
            patch = mock.patch.object(build, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        build.TEMPLATE.write_text(TEMPLATE, encoding="utf-8")
        self.write(build.DATA, data())
        self.write(build.TITLES, {"de": {ACT: "KI-Verordnung"}, "fr": {ACT: "Règlement sur l'IA"}})
        self.write(build.LANGUAGES / "sr.json", language())

    def write(self, path, content):
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")

    def build(self):
        """The page as text and what was printed as a fault."""
        with faults() as said, contextlib.redirect_stdout(io.StringIO()):
            page = build.build().read_text(encoding="utf-8")
        return page, said

    def test_the_page_holds_the_data_the_languages_and_the_languages_with_titles(self):
        page, said = self.build()
        self.assertEqual(said, [])
        for placeholder in ("__DATA__", "__LANGS__", "__TITLE_LANGS__"):
            self.assertNotIn(placeholder, page)
        self.assertIn('var DATA = {"checked_on":"2026-12-04"', page)
        self.assertIn('var LANGS = {"sr":{"language":{"name":"Srpski"', page)
        self.assertIn('var TITLE_LANGS = ["de", "fr"];', page)
        self.assertIn("Akt o veštačkoj inteligenciji", page)

    def test_the_page_holds_where_each_kind_of_mark_comes_from(self):
        page, _ = self.build()
        self.assertIn('"sources":{"adopted":{"field":"work_date_document"}', page)
        self.assertIn('"amendment":{"field":"work_date_document","relation":"resource_legal_amends_resource_legal"}', page)

    def test_one_calendar_file_an_act_and_the_page_knows_which_acts_have_one(self):
        page, _ = self.build()
        self.assertEqual([path.name for path in build.CALENDARS_OUT.iterdir()], ["32024R1689.ics"])
        self.assertIn('"calendars":["32024R1689"]', page)

    def test_the_calendar_of_an_act_that_left_or_lost_its_dates_is_removed(self):
        self.build()
        (build.CALENDARS_OUT / "32016R0679.ics").write_text("old", encoding="utf-8")
        self.write(build.DATA, data(application_dates=[]))
        page, _ = self.build()
        self.assertEqual(list(build.CALENDARS_OUT.iterdir()), [])
        self.assertIn('"calendars":[]', page)

    def test_no_temporary_file_is_left(self):
        self.build()
        self.assertEqual([path.name for path in self.root.rglob("*.tmp")], [])

    def test_a_title_cannot_end_the_script(self):
        self.write(build.DATA, data(title="An act </script><script>alert(1)</script>"))
        self.write(build.LANGUAGES / "sr.json", language(**{"Timeline": "</script>"}))
        page, _ = self.build()
        self.assertEqual(page.count("</script>"), 1)
        self.assertIn("<\\/script>", page)

    def test_the_notes_go_into_the_page(self):
        self.write(build.PROVISIONS, notes())
        self.write(build.LANGUAGES / "sr.json", language(**{"Article 113": "Član 113", "Enters into force.": "Stupa na snagu.",
                                                              "Chapters I and II, not yet {2026-12-02}.": "Još ne {2026-12-02}."}))
        page, said = self.build()
        self.assertEqual(said, [])
        self.assertIn('"provisions":{"source":"Article 113","version_date":"2026-07-27"', page)

    def test_the_faults_of_the_notes_and_of_a_language_are_said_with_their_file(self):
        self.write(build.PROVISIONS, notes({"date": "2024-08-01", "text": "Enters into force."}))
        _, said = self.build()
        self.assertEqual(said, [f"provisions.json: {ACT}: no note for the application date 2025-02-02, which Cellar lists",
                                "lang/sr.json: no translation of the note: 'Article 113'",
                                "lang/sr.json: no translation of the note: 'Enters into force.'"])

    def test_a_language_without_one_of_its_two_parts_is_left_out(self):
        self.write(build.LANGUAGES / "xx.json", {"texts": {}})
        page, said = self.build()
        self.assertIn('lang/xx.json: "language" or "texts" is missing; the language was left out of the page', said)
        self.assertNotIn('"xx":', page)
        self.assertIn('"sr":', page)

    def test_one_file_of_titles_a_language(self):
        self.build()
        self.assertEqual(sorted(path.name for path in build.TITLES_OUT.iterdir()), ["de.js", "fr.js"])
        self.assertEqual((build.TITLES_OUT / "fr.js").read_text(encoding="utf-8"),
                         'timelineTitles("fr",{"' + ACT + '":"Règlement sur l\'IA"});\n')

    def test_the_titles_of_a_language_the_data_no_longer_has_are_removed(self):
        self.build()
        self.write(build.TITLES, {"de": {ACT: "KI-Verordnung"}})
        page, _ = self.build()
        self.assertEqual([path.name for path in build.TITLES_OUT.iterdir()], ["de.js"])
        self.assertIn('var TITLE_LANGS = ["de"];', page)

    def test_without_the_titles_data_the_files_that_are_there_stay(self):
        self.build()
        build.TITLES.unlink()
        page, said = self.build()
        self.assertEqual(sorted(path.name for path in build.TITLES_OUT.iterdir()), ["de.js", "fr.js"])
        self.assertIn('var TITLE_LANGS = ["de", "fr"];', page)
        self.assertEqual(len(said), 1)
        self.assertIn("timeline-titles/ was left as it is, with titles in 2 languages", said[0])


if __name__ == "__main__":
    unittest.main()
