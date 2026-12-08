"""tools/check_page.py: the marks it expects for an act and the faults it finds in what the page drew.

Chrome is never started: the tests give the check what the page would have shown.
"""
import contextlib
import io
import unittest
from unittest import mock

import support  # noqa: F401  (puts the tools on the import path)

import check_page as check

ACT = "32024R1689"
WIDE, NARROW = ("wide, English", 1400, "en"), ("narrow, English", 500, "en")
TODAY = "2024-12-08"   # between the act's two application dates: one of them is ahead


def url(celex, language="EN"):
    return f"https://eur-lex.europa.eu/legal-content/{language}/TXT/?uri=CELEX:{celex}"


def linked(celex, date="2025-01-01", languages=("de", "en"), **more):
    # as the fetch stores it: the link in English, or in the first language the document is in
    stored = url(celex, "EN" if "en" in languages else languages[0].upper())
    return {"celex": celex, "date": date, "url": stored, "languages": list(languages), **more}


def act(**changed):
    return linked(ACT, "2024-06-13") | {
        "short_name": "AI Act", "application_dates": ["2024-08-01", "2025-02-02"], "transposition_date": None,
        "end_of_validity": None, "proposal": linked("52021PC0206"), "later_proposals": [],
        "versions": [linked("02024R1689-20240712")], "changes": [linked("32024R1689R(01)", languages=["de"])],
        "amends": [linked("32008R0300")], "repeals": [],
    } | changed


def shown(of_act, language="en", **changed):
    """What the page shows for an act when it draws it as the data says: each link in the language of the page
    where the document is in it, else in the first language it is in."""
    links = [link.replace("/XX/", f"/{(language if language in known else known[0]).upper()}/")
             for link, known in check.expected(of_act)]
    return {"marks": len(links), "unlabelled": 0, "unlinked": 0, "links": links, "ahead": 4,
            "entry": "AI Act · next: 1 Jan 2025", "calendar": "timeline-calendar/32024R1689.ics"} | changed


def got(of_act=None, width=1400, **changed):
    of_act = of_act or act()
    return {"faults": [], "order": [ACT], "width": width - 80, "acts": {ACT: shown(of_act)}} | changed


class Expected(unittest.TestCase):
    def links(self, **changed):
        return [link.split("CELEX:")[1] for link, _ in check.expected(act(**changed))]

    def test_a_mark_for_the_proposal_the_adoption_each_date_each_version_and_each_change(self):
        self.assertEqual(self.links(), ["52021PC0206", ACT, ACT, ACT, "02024R1689-20240712", "32024R1689R(01)"])

    def test_the_documents_the_act_amends_are_not_marks(self):
        self.assertNotIn("32008R0300", self.links())

    def test_a_document_without_a_date_is_not_a_mark(self):
        self.assertNotIn("32024R1689R(01)", self.links(changes=[linked("32024R1689R(01)", None)]))
        self.assertNotIn("52021PC0206", self.links(proposal=linked("52021PC0206", None)))

    def test_no_proposal(self):
        self.assertEqual(len(self.links(proposal=None)), 5)

    def test_later_proposals_the_transposition_and_the_end_are_marks(self):
        self.assertEqual(len(self.links(later_proposals=[linked("52022PC0001")], transposition_date="2026-01-01",
                                        end_of_validity="2030-01-01")), 9)

    def test_a_date_of_the_notes_that_cellar_does_not_list_is_a_mark_and_one_it_lists_is_not_a_second(self):
        notes = {"dates": {"2025-02-02": {"text": "…"}, "2026-12-02": {"text": "…"}}}
        self.assertEqual(len(self.links(provisions=notes)), 7)

    def test_a_link_comes_without_its_language_and_with_the_languages_of_the_document(self):
        self.assertEqual(check.expected(act())[-1], (url("32024R1689R(01)", "XX"), ["de"]))


class Compare(unittest.TestCase):
    def faults(self, page, run=WIDE, calendars=(ACT,), today=TODAY, checked_on="2000-01-01", **changed):
        data = {"acts": [act(**changed)], "calendars": list(calendars), "checked_on": checked_on}
        return check.compare(data, page, run, today)

    def test_today_is_never_before_the_day_of_the_data_as_on_the_page(self):
        # the clock here is a day behind the refresh: the page counts from the day of its data, so nothing is ahead
        page = got(acts={ACT: shown(act(), ahead=0, entry="AI Act")})
        self.assertEqual(self.faults(page, today="2025-02-01", checked_on="2025-02-02"), [])
        self.assertNotEqual(self.faults(page, today="2025-02-01", checked_on="2025-01-15"), [])

    def test_the_dates_ahead_are_those_after_today_the_nearest_first(self):
        # the proposal, the version and the corrigendum of 1 Jan 2025 and the application date of 2 Feb 2025
        self.assertEqual(check.ahead(act(), TODAY), ["2025-01-01", "2025-01-01", "2025-01-01", "2025-02-02"])
        self.assertEqual(check.ahead(act(), "2025-02-02"), [])

    def test_a_date_the_text_no_longer_has_is_not_ahead(self):
        replaced = act(provisions={"dates": {"2025-02-02": {"text": "…", "replaced": True}}})
        self.assertNotIn("2025-02-02", check.ahead(replaced, TODAY))

    def test_an_overview_with_a_date_ahead_too_few(self):
        self.assertEqual(self.faults(got(acts={ACT: shown(act(), ahead=2)})),
                         ["wide, English: AI Act (32024R1689): the overview lists 2 dates ahead, the data has 4"])

    def test_the_entry_in_the_list_must_name_the_next_date_and_only_where_there_is_one(self):
        self.assertEqual(self.faults(got(acts={ACT: shown(act(), ahead=4, entry="AI Act")})),
                         ['wide, English: AI Act (32024R1689): its entry in the list "Act" does not name the next date, 2025-01-01'])
        late = self.faults(got(acts={ACT: shown(act(), ahead=0)}), today="2026-01-01")
        self.assertEqual(late, ['wide, English: AI Act (32024R1689): its entry in the list "Act" names a next date, and the data has none'])

    def test_the_calendar_link_must_be_there_where_the_act_has_a_file_and_only_there(self):
        self.assertIn("the overview links to the calendar file None", self.faults(got(acts={ACT: shown(act(), ahead=4, calendar=None)}))[0])
        self.assertIn("not to None", self.faults(got(acts={ACT: shown(act(), ahead=4)}), calendars=())[0])

    def test_the_page_as_the_data_says_has_no_fault(self):
        self.assertEqual(self.faults(got()), [])
        self.assertEqual(self.faults(got(width=500), NARROW), [])

    def test_an_error_of_the_script(self):
        self.assertEqual(self.faults(got(faults=["x is not defined (line 5)"])),
                         ["wide, English: the script failed: x is not defined (line 5)"])

    def test_an_act_missing_from_the_list(self):
        self.assertIn('the list "Act" has 0 acts, the data 1', self.faults(got(order=[], acts={}))[0])

    def test_a_mark_too_few(self):
        page = got()
        page["acts"][ACT]["marks"] -= 1
        self.assertEqual(self.faults(page), ["wide, English: AI Act (32024R1689): 5 marks drawn, the data has 6"])

    def test_a_mark_without_a_label_and_details_without_a_link(self):
        page = got()
        page["acts"][ACT] |= {"unlabelled": 2, "unlinked": 1, "links": page["acts"][ACT]["links"][1:]}
        self.assertEqual(self.faults(page), ["wide, English: AI Act (32024R1689): 2 marks without a label",
                                             "wide, English: AI Act (32024R1689): the details of 1 marks have no link to EUR-Lex"])

    def test_a_link_that_is_not_the_datas(self):
        page = got()
        page["acts"][ACT]["links"][0] = url("59999PC0001")
        self.assertEqual(self.faults(page), ["wide, English: AI Act (32024R1689): the links in the details are not those of the data"])

    def test_a_link_in_the_language_of_the_page_where_the_document_has_it(self):
        page = got(acts={ACT: shown(act(), "de")})
        self.assertEqual(self.faults(page), [])

    def test_a_link_in_a_language_the_document_is_not_in(self):
        page = got()
        self.assertEqual(page["acts"][ACT]["links"][-1], url("32024R1689R(01)", "DE"))  # in German only
        page["acts"][ACT]["links"][-1] = url("32024R1689R(01)", "FR")
        self.assertEqual(self.faults(page), ["wide, English: AI Act (32024R1689): a link in a language the document is not in "
                                             f"(fr): {url('32024R1689R(01)', 'XX')}"])

    def test_a_wide_page_that_draws_time_down_and_a_narrow_one_that_draws_it_across(self):
        self.assertIn("so time does not run across the page", self.faults(got(width=500))[0])
        self.assertIn("so time does not run down the page", self.faults(got(width=1400), NARROW)[0])


class Prepared(unittest.TestCase):
    def test_the_first_script_is_before_the_pages_and_the_second_after_it(self):
        page = check.prepared("<html><head><script>page()</script></head><body><p>x</p></body></html>")
        self.assertLess(page.index("pageCheckFaults = []"), page.index("page()"))
        self.assertLess(page.index("<p>x</p>"), page.index('result.id = "page-check"'))

    def test_what_is_not_the_page_is_refused(self):
        with self.assertRaises(ValueError):
            check.prepared("<p>not a page</p>")


class Result(unittest.TestCase):
    def test_what_the_script_wrote_into_the_page(self):
        dom = '<body><pre id="page-check">{"faults":["a &lt; b &amp;&amp; c (line 3)"],"acts":{},"order":[]}</pre></body>'
        self.assertEqual(check.result(dom)["faults"], ["a < b && c (line 3)"])

    def test_a_page_that_did_not_finish(self):
        self.assertEqual(check.result("<body></body>")["faults"], ["the page did not finish: no result of the check in it"])


class Main(unittest.TestCase):
    def test_without_chrome_nothing_is_checked_and_it_says_so(self):
        said = io.StringIO()
        with mock.patch.object(check, "browser", return_value=None), contextlib.redirect_stderr(said):
            self.assertEqual(check.main(), 2)
        self.assertIn("No Chrome or Chromium was found", said.getvalue())

    def test_chrome_is_the_one_named_or_the_first_found(self):
        with mock.patch.dict(check.os.environ, {"CHROME": "/opt/chrome"}):
            self.assertEqual(check.browser(), "/opt/chrome")
        with mock.patch.dict(check.os.environ, clear=True), \
                mock.patch.object(check.shutil, "which", lambda name: "/usr/bin/chromium" if name == "chromium" else None):
            self.assertEqual(check.browser(), "/usr/bin/chromium")


if __name__ == "__main__":
    unittest.main()
