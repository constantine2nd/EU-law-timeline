"""tools/changes.py: what a refresh changed, in words, and nothing when only the date of the check changed."""
import contextlib
import copy
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from support import ROOT, faults

import changes

ACT = "32024R1689"


def linked(celex, date=None, **more):
    return {"celex": celex, "date": date, "title": "A title", "title_language": "en", "languages": ["de", "en"], **more}


def data(checked_on="2026-12-04", **changed):
    act = linked(ACT, "2024-06-13") | {
        "short_name": "AI Act", "priority": 1, "type": "Regulation", "published": "2024-07-12", "in_force": True,
        "application_dates": ["2024-08-01", "2025-02-02"], "end_of_validity": None, "transposition_date": None,
        "deadlines": ["2027-08-02"], "proposal": linked("52021PC0206", "2021-04-21"), "later_proposals": [],
        "versions": [linked("02024R1689-20240712", "2024-07-12")],
        "changes": [linked("32024R1689R(01)", "2025-10-09", kind="corrigendum")],
        "amends": [linked("32008R0300", "2008-03-11")], "repeals": [],
    }
    return {"checked_on": checked_on, "source": "Cellar", "acts": [act | changed]}


class DataChanges(unittest.TestCase):
    def lines(self, **changed):
        return changes.data_changes(data(), data(**changed))

    def test_the_date_of_the_check_is_not_a_change(self):
        self.assertEqual(changes.data_changes(data("2026-12-04"), data("2026-12-07")), [])

    def test_a_new_consolidated_version_and_a_new_amendment(self):
        lines = self.lines(versions=[linked("02024R1689-20240712", "2024-07-12"), linked("02024R1689-20270101", "2027-01-01")],
                           changes=[linked("32024R1689R(01)", "2025-10-09", kind="corrigendum"),
                                    linked("32027R0001", "2026-12-20", kind="amendment")])
        self.assertEqual(lines, ["- **AI Act**: new amendment 32027R0001 (2026-12-20)",
                                 "- **AI Act**: new consolidated version 02024R1689-20270101 (2027-01-01)"])

    def test_a_document_that_is_gone(self):
        self.assertEqual(self.lines(changes=[]), ["- **AI Act**: corrigendum 32024R1689R(01) is gone"])

    def test_a_document_whose_date_title_or_languages_changed(self):
        lines = self.lines(changes=[linked("32024R1689R(01)", "2025-10-01", kind="corrigendum", title="Another",
                                           languages=["de", "en", "fr"])])
        self.assertEqual(lines, ["- **AI Act**: corrigendum 32024R1689R(01): date 2025-10-09 → 2025-10-01, title changed, languages 2 → 3"])

    def test_a_document_without_a_date(self):
        self.assertEqual(self.lines(repeals=[linked("31999L0001")]), ["- **AI Act**: new act it repeals 31999L0001 (none)"])

    def test_the_acts_own_fields(self):
        lines = self.lines(in_force=False, end_of_validity="2030-01-01")
        self.assertEqual(lines, ["- **AI Act**: the in-force flag: yes → no", "- **AI Act**: the end of validity: none → 2030-01-01"])

    def test_application_dates_and_deadlines(self):
        lines = self.lines(application_dates=["2024-08-01", "2027-12-02"], deadlines=[])
        self.assertEqual(lines, ["- **AI Act**: application dates: new 2027-12-02; gone 2025-02-02",
                                 "- **AI Act**: deadlines: gone 2027-08-02"])

    def test_the_acts_title_and_languages(self):
        self.assertEqual(self.lines(title="Another", languages=["de", "en", "ga"]),
                         ["- **AI Act**: its title changed", "- **AI Act**: languages: 2 → 3"])

    def test_a_later_proposal_that_turns_out_to_be_the_earliest_is_one_new_proposal(self):
        lines = self.lines(proposal=linked("52020PC0001", "2020-01-01"), later_proposals=[linked("52021PC0206", "2021-04-21")])
        self.assertEqual(lines, ["- **AI Act**: new proposal 52020PC0001 (2020-01-01)"])

    def test_an_act_put_on_the_list_or_taken_off_it(self):
        both = data()
        both["acts"].append(data()["acts"][0] | {"celex": "32016R0679", "short_name": "GDPR"})
        self.assertEqual(changes.data_changes(data(), both), ["- **GDPR** (32016R0679) is new on the list"])
        self.assertEqual(changes.data_changes(both, data()), ["- **GDPR** (32016R0679) is off the list"])

    def test_a_change_the_summary_has_no_words_for_is_still_a_change(self):
        new = data()
        new["acts"][0]["url"] = "https://example.org/"
        self.assertEqual(changes.data_changes(data(), new),
                         ["- The data changed in a way this summary does not name: see the diff of `data/ai-acts.json`."])
        reordered = copy.deepcopy(data())
        reordered["source"] = "another endpoint"
        self.assertEqual(len(changes.data_changes(data(), reordered)), 1)

    def test_a_title_never_gets_into_a_line(self):
        lines = self.lines(title="@someone see #1", changes=[linked("32027R0001", "2026-12-20", kind="amendment", title="@someone")])
        self.assertFalse(any("@" in line for line in lines))


class TitleChanges(unittest.TestCase):
    def test_the_same_titles_are_no_change(self):
        self.assertEqual(changes.title_changes({"de": {"A": "a"}}, {"de": {"A": "a"}}), [])

    def test_new_gone_and_changed_titles_are_counted_by_language(self):
        old = {"de": {"A": "a", "B": "b", "C": "c"}, "fr": {"A": "a"}, "it": {"A": "a"}}
        new = {"de": {"A": "a", "B": "other", "D": "d", "E": "e"}, "fr": {"A": "a"}, "pl": {"A": "a"}}
        self.assertEqual(changes.title_changes(old, new), ["- Titles in de: 2 new, 1 gone, 1 changed",
                                                           "- Titles in it: 1 gone", "- Titles in pl: 1 new"])


class Run(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        (self.root / "old").mkdir()
        (self.root / "data").mkdir()
        for name in ("OUT", "TITLES"):
            patch = mock.patch.object(changes.fetch_ai_acts, name, self.root / "data" / getattr(changes.fetch_ai_acts, name).name)
            patch.start()
            self.addCleanup(patch.stop)

    def run_with(self, old, new, old_titles=None, new_titles=None):
        for folder, of_data, titles in (("old", old, old_titles), ("data", new, new_titles)):
            (self.root / folder / "ai-acts.json").write_text(json.dumps(of_data), encoding="utf-8")
            (self.root / folder / "titles.json").write_text(json.dumps(titles or {}), encoding="utf-8")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = changes.main([str(self.root / "old")])
        return code, printed.getvalue()

    def test_nothing_is_printed_when_only_the_date_of_the_check_changed(self):
        self.assertEqual(self.run_with(data("2026-12-04"), data("2026-12-07")), (0, ""))

    def test_the_changes_of_the_data_and_of_the_titles_are_printed(self):
        code, printed = self.run_with(data(), data(in_force=False), {"de": {}}, {"de": {ACT: "KI-Verordnung"}})
        self.assertEqual((code, printed), (0, "- **AI Act**: the in-force flag: yes → no\n- Titles in de: 1 new\n"))

    def test_without_a_folder_it_says_how_it_is_run(self):
        with faults() as said:
            self.assertEqual(changes.main([]), 2)
        self.assertIn("python3 tools/changes.py <folder>", "\n".join(said))

    def test_the_repositorys_data_has_no_change_against_itself(self):
        stored = json.loads((ROOT / "data" / "ai-acts.json").read_text(encoding="utf-8"))
        titles = json.loads((ROOT / "data" / "titles.json").read_text(encoding="utf-8"))
        self.assertEqual(self.run_with(stored, stored, titles, titles), (0, ""))


if __name__ == "__main__":
    unittest.main()
