"""tools/fetch_ai_acts.py: what it makes of Cellar's rows, and that a bad reply never costs the stored data.

Cellar is never asked: the function that sends a query is replaced by one that answers from rows written here.
"""
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from support import faults

import fetch_ai_acts as fetch

CDM = "http://publications.europa.eu/ontology/cdm#"
LANGUAGE = "http://publications.europa.eu/resource/authority/language/"
ACT = "32024R1689"


def linked(celex, date=None, title="A title", **more):
    """A document as the script stores it."""
    return {"celex": celex, "date": date, "title": title, "title_language": "en", "languages": ["en"], "url": "", **more}


def act(**changed):
    """An act as the script stores it, small."""
    record = linked(ACT, "2024-06-13") | {
        "short_name": "AI Act", "priority": 1, "type": "Regulation", "published": "2024-07-12", "in_force": True,
        "application_dates": ["2024-08-01"], "end_of_validity": None, "transposition_date": None, "deadlines": [],
        "proposal": linked("52021PC0206", "2021-04-21"), "later_proposals": [], "versions": [], "changes": [],
        "amends": [], "repeals": [],
    }
    return record | changed


class SmallFunctions(unittest.TestCase):
    def test_a_placeholder_is_not_a_real_date(self):
        self.assertTrue(fetch.real("2024-08-01"))
        for placeholder in (None, "9999-12-31", "1001-01-01", "2200-01-01"):
            self.assertFalse(fetch.real(placeholder), placeholder)

    def test_the_date_of_a_consolidated_version_is_in_its_number(self):
        self.assertEqual(fetch.version_date("02024R1689-20260727"), "2026-07-27")

    def test_only_gives_one_value_or_none(self):
        self.assertIsNone(fetch.only(None))
        self.assertIsNone(fetch.only(set()))
        self.assertEqual(fetch.only({"2024-06-13"}), "2024-06-13")
        self.assertEqual(fetch.only({"2024-06-14", "2024-06-13"}), "2024-06-13")

    def test_name_is_the_last_part_of_a_property_address(self):
        self.assertEqual(fetch.name(CDM + "work_date_document"), "work_date_document")

    def test_values_are_typed_strings(self):
        self.assertEqual(fetch.values(["A", "B"]), '"A"^^xsd:string "B"^^xsd:string')

    def test_a_query_is_asked_in_batches_and_the_rows_are_joined(self):
        asked = []

        def answer(query):
            asked.append(query)
            return [{"n": len(asked)}]

        with mock.patch.object(fetch, "sparql", answer), mock.patch.object(fetch, "BATCH", 2):
            rows = fetch.ask({"E", "A", "C", "B", "D"}, "VALUES { {values} }")
        self.assertEqual(rows, [{"n": 1}, {"n": 2}, {"n": 3}])
        self.assertEqual(asked[0], 'VALUES { "A"^^xsd:string "B"^^xsd:string }')
        self.assertEqual(asked[2], 'VALUES { "E"^^xsd:string }')

    def test_write_whole_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "data.json"
            path.write_text("old", encoding="utf-8")
            fetch.write_whole(path, "new")
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual([entry.name for entry in pathlib.Path(folder).iterdir()], ["data.json"])


class Document(unittest.TestCase):
    def test_the_english_title_is_taken_first(self):
        stored = fetch.document("X", "2024-01-01", {"X": {"de": "Titel", "en": "Title"}})
        self.assertEqual((stored["title"], stored["title_language"], stored["languages"]), ("Title", "en", ["de", "en"]))
        self.assertIn("/legal-content/EN/", stored["url"])

    def test_without_an_english_title_the_first_language_that_has_one(self):
        stored = fetch.document("X", None, {"X": {"fr": "Titre", "de": "Titel", "en": None}})
        self.assertEqual((stored["title"], stored["title_language"]), ("Titel", "de"))
        self.assertIn("/legal-content/DE/", stored["url"])

    def test_without_any_title_a_language_the_document_exists_in(self):
        self.assertEqual(fetch.document("X", None, {"X": {"en": None, "cs": None}})["title_language"], "en")
        only_czech = fetch.document("X", None, {"X": {"cs": None}})
        self.assertEqual((only_czech["title"], only_czech["title_language"]), (None, "cs"))

    def test_a_document_cellar_says_nothing_about(self):
        stored = fetch.document("X", None, {})
        self.assertEqual((stored["title"], stored["title_language"], stored["languages"]), (None, "en", []))

    def test_brackets_in_a_number_are_escaped_in_the_link(self):
        self.assertTrue(fetch.document("32024R1689R(01)", None, {})["url"].endswith("CELEX:32024R1689R%2801%29"))


class Keep(unittest.TestCase):
    def test_a_document_is_kept_once_with_its_earlier_date(self):
        kept = []
        fetch.keep(kept, linked("A", "2025-10-09", kind="corrigendum"))
        fetch.keep(kept, linked("A", "2025-10-01", kind="corrigendum"))
        fetch.keep(kept, linked("A", "2025-12-01", kind="corrigendum"))
        self.assertEqual([(one["celex"], one["date"]) for one in kept], [("A", "2025-10-01")])

    def test_a_date_fills_a_missing_one_and_is_not_lost_to_one(self):
        kept = [linked("A", None)]
        fetch.keep(kept, linked("A", "2025-10-09"))
        fetch.keep(kept, linked("A", None))
        self.assertEqual(kept[0]["date"], "2025-10-09")

    def test_the_same_document_as_two_kinds_of_change_is_two_marks(self):
        kept = []
        fetch.keep(kept, linked("A", "2025-01-01", kind="amendment"))
        fetch.keep(kept, linked("A", "2025-01-01", kind="implicit_repeal"))
        self.assertEqual(len(kept), 2)


class Losses(unittest.TestCase):
    def test_the_same_data_has_no_loss(self):
        self.assertEqual(fetch.losses([act()], [act()]), [])

    def test_more_data_is_no_loss(self):
        self.assertEqual(fetch.losses([act()], [act(changes=[linked("32026R1744", "2026-07-08", kind="amendment")])]), [])

    def test_a_proposal_that_is_gone(self):
        self.assertEqual(fetch.losses([act()], [act(proposal=None)])[0], "AI Act: the proposal is gone")

    def test_a_field_of_the_act_that_is_gone(self):
        found = fetch.losses([act(transposition_date="2025-11-20")],
                             [act(date=None, published=None, in_force=None, transposition_date=None)])
        self.assertEqual(found, ["AI Act: the act's date is gone", "AI Act: the publication date is gone",
                                 "AI Act: the in-force flag is gone", "AI Act: the transposition date is gone"])

    def test_a_flag_that_changed_is_news_not_a_loss(self):
        self.assertEqual(fetch.losses([act(in_force=True)], [act(in_force=False)]), [])

    def test_fewer_documents_dates_languages_or_titles(self):
        old = act(application_dates=["2024-08-01", "2025-02-02"], languages=["de", "en"],
                  versions=[linked("02024R1689-20240712", "2024-07-12")])
        found = fetch.losses([old], [act(versions=[])])
        self.assertEqual(found, ["AI Act: application dates went from 2 to 1", "AI Act: versions went from 1 to 0",
                                 "AI Act: languages went from 2 to 1", "AI Act: titles went from 3 to 2"])

    def test_a_title_that_is_gone_is_a_loss_though_the_document_stayed(self):
        found = fetch.losses([act()], [act(proposal=linked("52021PC0206", "2021-04-21", title=None))])
        self.assertEqual(found, ["AI Act: titles went from 2 to 1"])

    def test_an_act_taken_off_the_list_is_no_loss(self):
        self.assertEqual(fetch.losses([act(), act(celex="32016R0679", short_name="GDPR")], [act()]), [])


class Titles(unittest.TestCase):
    def test_the_titles_of_the_documents_used_in_every_language_but_english(self):
        languages = {ACT: {"en": "Act", "de": "Akt", "fr": None}, "52021PC0206": {"fr": "Proposition"},
                     "UNUSED": {"de": "Nicht gebraucht"}}
        self.assertEqual(fetch.other_titles([act()], languages), {"de": {ACT: "Akt"}, "fr": {"52021PC0206": "Proposition"}})

    def test_a_title_that_is_gone_is_named_by_language(self):
        old = {"de": {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e"}, "fr": {"A": "a"}}
        new = {"de": {"E": "e", "NEW1": "x", "NEW2": "x", "NEW3": "x", "NEW4": "x"}, "fr": {"A": "a"}}
        self.assertEqual(fetch.title_losses(old, new, {"A", "B", "C", "D", "E"}), ["titles in de: 4 gone (A, B, C, ...)"])

    def test_the_title_of_a_document_that_left_the_data_is_no_loss(self):
        self.assertEqual(fetch.title_losses({"de": {"A": "a", "GONE": "g"}}, {"de": {"A": "a"}}, {"A"}), [])

    def test_a_language_that_is_gone_altogether(self):
        self.assertEqual(fetch.title_losses({"de": {"A": "a"}}, {}, {"A"}), ["titles in de: 1 gone (A)"])


class Reply(io.BytesIO):
    """What urlopen gives back: a body to read, with headers."""
    def __init__(self, body, headers=None):
        super().__init__(json.dumps(body).encode())
        self.headers = headers or {}


class Sparql(unittest.TestCase):
    def ask(self, reply):
        with mock.patch("urllib.request.urlopen", return_value=reply) as opened:
            rows = fetch.sparql("SELECT 1")
        return rows, opened.call_args.args[0]

    def test_rows_are_given_as_plain_values(self):
        rows, request = self.ask(Reply({"results": {"bindings": [{"celex": {"type": "literal", "value": ACT}}]}}))
        self.assertEqual(rows, [{"celex": ACT}])
        self.assertEqual(request.full_url, fetch.ENDPOINT)
        self.assertIn(b"PREFIX+cdm", request.data)

    def test_a_reply_cut_short_by_the_server_is_an_error(self):
        # the server answers 200 with part of the rows, and says so only in a header
        reply = Reply({"results": {"bindings": []}}, {"X-SQL-State": "S1T00", "X-SQL-Message": "timeout"})
        with self.assertRaisesRegex(fetch.CellarError, "partial result, S1T00 timeout"):
            self.ask(reply)

    def test_a_reply_without_results_is_an_error(self):
        for body in ({}, {"results": None}, {"results": {}}):
            with self.assertRaises(fetch.CellarError):
                self.ask(Reply(body))


def rows_for(dates=(), links=(), languages=()):
    """A stand-in for Cellar: answers the three queries of the script from the rows given."""
    def answer(query):
        if "?field ?value" in query:
            return [dict(row) for row in dates]
        if "?watched" in query:
            return [dict(row) for row in links]
        if "expression_uses_language" in query:
            return [dict(row) for row in languages]
        raise AssertionError("a query the tests do not know: " + query[:80])
    return answer


def date_row(field, value, celex=ACT):
    return {"celex": celex, "field": CDM + field, "value": value}


def link_row(direction, relation, celex, date=None, watched=ACT):
    row = {"watched": watched, "direction": direction, "relation": CDM + relation, "celex": celex}
    return row | ({"date": date} if date else {})


def language_row(celex, code, title=None):
    row = {"celex": celex, "lang": LANGUAGE + code}
    return row | ({"title": title} if title else {})


class Fetches(unittest.TestCase):
    def test_dates_are_grouped_by_act_and_field(self):
        rows = [date_row("work_date_document", "2024-06-13"), date_row("resource_legal_in-force", "1"),
                date_row("resource_legal_date_entry-into-force", "2024-08-01"),
                date_row("resource_legal_date_entry-into-force", "2025-02-02")]
        with mock.patch.object(fetch, "sparql", rows_for(dates=rows)):
            dates = fetch.fetch_dates([ACT])
        self.assertEqual(dates, {ACT: {"work_date_document": {"2024-06-13"}, "resource_legal_in-force": {"1"},
                                       "resource_legal_date_entry-into-force": {"2024-08-01", "2025-02-02"}}})

    def test_no_end_is_kept_apart_and_any_other_placeholder_is_left_out_with_a_line(self):
        rows = [date_row(fetch.END_OF_VALIDITY, "9999-12-31"), date_row("resource_legal_date_entry-into-force", "1001-01-01")]
        with mock.patch.object(fetch, "sparql", rows_for(dates=rows)), faults() as said:
            dates = fetch.fetch_dates([ACT])
        self.assertEqual(dates, {ACT: {fetch.END_OF_VALIDITY + " open": {"9999-12-31"}}})
        self.assertEqual(said, [f"Left out, not a real date: {ACT} resource_legal_date_entry-into-force 1001-01-01"])

    def test_a_linked_document_loses_a_date_that_is_a_placeholder(self):
        rows = [link_row("in", "resource_legal_amends_resource_legal", "A", "1001-01-01"),
                link_row("in", "resource_legal_amends_resource_legal", "B", "2026-07-08")]
        with mock.patch.object(fetch, "sparql", rows_for(links=rows)):
            links = fetch.fetch_links([ACT])
        self.assertNotIn("date", links[0])
        self.assertEqual(links[1]["date"], "2026-07-08")

    def test_languages_get_their_two_letter_codes_and_others_are_left_out(self):
        rows = [language_row(ACT, "ENG", "Act"), language_row(ACT, "DEU"), language_row(ACT, "NOR", "Lov")]
        with mock.patch.object(fetch, "sparql", rows_for(languages=rows)):
            self.assertEqual(fetch.fetch_languages([ACT]), {ACT: {"en": "Act", "de": None}})


class WholeRun(unittest.TestCase):
    """main(): from Cellar's rows to the two files, in a folder of its own."""

    DATES = [
        date_row("work_date_document", "2024-06-13"),
        date_row("official-journal-act_date_publication", "2024-07-12"),
        date_row("resource_legal_in-force", "1"),
        date_row("resource_legal_date_entry-into-force", "2025-02-02"),
        date_row("resource_legal_date_entry-into-force", "2024-08-01"),
        date_row("resource_legal_date_deadline", "2027-08-02"),
        date_row(fetch.END_OF_VALIDITY, "9999-12-31"),
        # the date on which one provision ended: the act itself has not ended
        date_row(fetch.END_OF_VALIDITY, "2026-07-27"),
    ]
    LINKS = [
        link_row("out", "resource_legal_adopts_resource_legal", "52022PC0001", "2022-01-01"),
        link_row("out", "resource_legal_adopts_resource_legal", "52021PC0206", "2021-04-21"),
        link_row("out", "resource_legal_amends_resource_legal", "32008R0300", "2008-03-11"),
        link_row("in", fetch.CONSOLIDATES, "02024R1689-20260727"),
        link_row("in", fetch.CONSOLIDATES, "02024R1689-20240712"),
        # a consolidated text of another act, which this act amended: not a version of this act
        link_row("in", fetch.CONSOLIDATES, "02008R0300-20240801"),
        link_row("in", "resource_legal_amends_resource_legal", "32026R1744", "2026-07-08"),
        link_row("in", "resource_legal_corrects_resource_legal", "32024R1689R(01)", "2025-10-09"),
        link_row("in", "resource_legal_corrects_resource_legal", "32024R1689R(01)", "2025-10-01"),
        link_row("in", "resource_legal_implicitly_repeals_resource_legal", "32030R0001"),
    ]
    LANGUAGES = [
        language_row(ACT, "ENG", "The AI Act"), language_row(ACT, "DEU", "KI-Verordnung"),
        language_row("52021PC0206", "ENG", "Proposal"), language_row("52021PC0206", "FRA", "Proposition"),
        language_row("52022PC0001", "ENG", "Later proposal"),
        language_row("32026R1744", "ENG", "Omnibus"),
        language_row("32024R1689R(01)", "DEU", "Berichtigung"),
        language_row("02024R1689-20240712", "ENG", "Consolidated"),
        language_row("32008R0300", "ENG", "Aviation security"),
    ]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.out, self.titles = self.root / "data" / "ai-acts.json", self.root / "data" / "titles.json"
        for name, value in (("ROOT", self.root), ("OUT", self.out), ("TITLES", self.titles), ("ACTS", [(ACT, "AI Act", 1)])):
            patch = mock.patch.object(fetch, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_with(self, answer, *arguments):
        """The exit code and what was printed as a fault."""
        with mock.patch.object(fetch, "sparql", answer), faults() as said, contextlib.redirect_stdout(io.StringIO()):
            code = fetch.main(list(arguments))
        return code, said

    def full(self, **changed):
        rows = {"dates": self.DATES, "links": self.LINKS, "languages": self.LANGUAGES} | changed
        return rows_for(**rows)

    def stored(self):
        return json.loads(self.out.read_text(encoding="utf-8"))

    def files(self):
        return {path.name: path.read_bytes() for path in sorted((self.root / "data").iterdir())}

    def test_the_act_as_it_is_stored(self):
        code, said = self.run_with(self.full())
        self.assertEqual((code, said), (0, []))
        data = self.stored()
        self.assertRegex(data["checked_on"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(data["source"], fetch.ENDPOINT)
        (stored,) = data["acts"]
        self.assertEqual({key: stored[key] for key in ("celex", "short_name", "priority", "type", "date", "published",
                                                         "in_force", "title", "languages")},
                         {"celex": ACT, "short_name": "AI Act", "priority": 1, "type": "Regulation", "date": "2024-06-13",
                          "published": "2024-07-12", "in_force": True, "title": "The AI Act", "languages": ["de", "en"]})
        self.assertEqual(stored["application_dates"], ["2024-08-01", "2025-02-02"])
        self.assertEqual(stored["deadlines"], ["2027-08-02"])
        # "no end" is among the values: the act has not ended, whatever other end dates Cellar lists
        self.assertIsNone(stored["end_of_validity"])
        self.assertIsNone(stored["transposition_date"])

    def test_the_earliest_proposal_is_the_proposal(self):
        self.run_with(self.full())
        stored = self.stored()["acts"][0]
        self.assertEqual(stored["proposal"]["celex"], "52021PC0206")
        self.assertEqual([later["celex"] for later in stored["later_proposals"]], ["52022PC0001"])

    def test_versions_are_the_acts_own_with_the_date_from_their_number(self):
        self.run_with(self.full())
        self.assertEqual([(version["celex"], version["date"]) for version in self.stored()["acts"][0]["versions"]],
                         [("02024R1689-20240712", "2024-07-12"), ("02024R1689-20260727", "2026-07-27")])

    def test_changes_have_their_kind_are_kept_once_and_are_in_order_of_date(self):
        self.run_with(self.full())
        stored = self.stored()["acts"][0]
        self.assertEqual([(change["celex"], change["date"], change["kind"]) for change in stored["changes"]],
                         [("32030R0001", None, "implicit_repeal"), ("32024R1689R(01)", "2025-10-01", "corrigendum"),
                          ("32026R1744", "2026-07-08", "amendment")])
        self.assertEqual([other["celex"] for other in stored["amends"]], ["32008R0300"])
        # a corrigendum that exists in German only: its title and its link are German
        corrigendum = stored["changes"][1]
        self.assertEqual((corrigendum["title"], corrigendum["title_language"]), ("Berichtigung", "de"))

    def test_the_titles_in_other_languages_go_to_their_own_file(self):
        self.run_with(self.full())
        self.assertEqual(json.loads(self.titles.read_text(encoding="utf-8")),
                         {"de": {ACT: "KI-Verordnung", "32024R1689R(01)": "Berichtigung"}, "fr": {"52021PC0206": "Proposition"}})

    def test_an_act_whose_end_cellar_gives_has_ended(self):
        dates = [row for row in self.DATES if row["value"] != "9999-12-31"] + [date_row(fetch.END_OF_VALIDITY, "2030-01-01")]
        self.run_with(self.full(dates=dates))
        self.assertEqual(self.stored()["acts"][0]["end_of_validity"], "2030-01-01")

    def test_an_act_without_a_flag_is_not_known_to_be_in_force(self):
        self.run_with(self.full(dates=[row for row in self.DATES if "in-force" not in row["field"]]))
        self.assertIsNone(self.stored()["acts"][0]["in_force"])

    def test_an_application_date_before_the_act_is_kept_and_said(self):
        code, said = self.run_with(self.full(dates=self.DATES + [date_row("resource_legal_date_entry-into-force", "2022-02-17")]))
        self.assertEqual(code, 0)
        self.assertEqual(said, [f"Check on EUR-Lex: AI Act ({ACT}) has the application date 2022-02-17, "
                                "before the act's own date 2024-06-13."])
        self.assertEqual(self.stored()["acts"][0]["application_dates"][0], "2022-02-17")

    def test_a_second_run_with_the_same_reply_changes_nothing_but_is_written(self):
        self.run_with(self.full())
        before = self.files()
        self.assertEqual(self.run_with(self.full()), (0, []))
        self.assertEqual(self.files(), before)

    # ---- a bad reply never costs the stored data ----
    def assert_refused(self, answer, message, *arguments):
        self.run_with(self.full())
        before = self.files()
        code, said = self.run_with(answer, *arguments)
        self.assertEqual(code, 1)
        self.assertIn(message, "\n".join(said))
        self.assertEqual(self.files(), before)

    def test_cellar_cannot_be_reached(self):
        def down(query):
            raise OSError("no route to host")
        self.assert_refused(down, "Cellar could not be read (no route to host)")

    def test_cellar_answers_with_part_of_the_rows(self):
        def partial(query):
            raise fetch.CellarError("partial result, S1T00")
        self.assert_refused(partial, "Cellar could not be read (partial result, S1T00)")

    def test_cellar_answers_with_something_that_is_not_json(self):
        def broken(query):
            raise json.JSONDecodeError("Expecting value", "<html>", 0)
        self.assert_refused(broken, "Cellar could not be read")

    def test_cellar_returns_no_linked_documents(self):
        self.assert_refused(self.full(links=[]), "Cellar returned no linked documents; nothing was written.")

    def test_cellar_returns_no_languages(self):
        self.assert_refused(self.full(languages=[]), "Cellar returned no languages; nothing was written.")

    def test_cellar_returns_nothing_for_an_act(self):
        self.assert_refused(self.full(dates=[]), f"Cellar returned nothing for {ACT} (AI Act); nothing was written.")

    def test_a_reply_that_holds_less_is_refused_and_says_what_is_missing(self):
        fewer = [row for row in self.LINKS if row["celex"] != "32026R1744"]
        self.assert_refused(self.full(links=fewer), "AI Act: changes went from 3 to 2")

    def test_a_reply_that_lost_titles_in_a_language_is_refused(self):
        fewer = [row for row in self.LANGUAGES if not (row["celex"] == "52021PC0206" and row["lang"].endswith("FRA"))]
        self.assert_refused(self.full(languages=fewer), "titles in fr: 1 gone (52021PC0206)")

    def test_force_writes_a_reply_that_holds_less(self):
        self.run_with(self.full())
        code, said = self.run_with(self.full(links=[row for row in self.LINKS if row["celex"] != "32026R1744"]), "--force")
        self.assertEqual((code, said), (0, []))
        self.assertEqual(len(self.stored()["acts"][0]["changes"]), 2)

    def test_force_does_not_help_when_cellar_cannot_be_reached(self):
        def down(query):
            raise OSError("timed out")
        self.assert_refused(down, "Cellar could not be read", "--force")

    def test_stored_data_that_cannot_be_read_is_replaced_and_said(self):
        self.out.parent.mkdir(parents=True)
        self.out.write_text('{"acts": [{"cel', encoding="utf-8")
        code, said = self.run_with(self.full())
        self.assertEqual(code, 0)
        self.assertEqual(said, ["data/ai-acts.json could not be read as stored data; the new data was not compared with it."])
        self.assertEqual(len(self.stored()["acts"]), 1)


class TheList(unittest.TestCase):
    def test_every_act_is_listed_once_with_a_number_a_name_and_a_priority(self):
        numbers = [celex for celex, _, _ in fetch.ACTS]
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertEqual(len({name for _, name, _ in fetch.ACTS}), len(fetch.ACTS))
        for celex, name, priority in fetch.ACTS:
            self.assertRegex(celex, r"^3\d{4}[RLD]\d{4}$")
            self.assertTrue(name)
            self.assertIn(priority, (1, 2, 3))

    def test_every_relation_asked_for_has_a_place(self):
        self.assertTrue(set(fetch.CHANGED_BY.values()) <= {"amendment", "corrigendum", "proposal_amend", "repeal", "implicit_repeal"})
        self.assertTrue(set(fetch.POINTS_TO.values()) <= {"proposal", "amends", "repeals"})
        self.assertEqual(len(set(fetch.LANGUAGE_CODES.values())), 24)

    def test_every_kind_of_change_names_its_relation_and_the_date_of_the_document_as_its_source(self):
        for relation, kind in fetch.CHANGED_BY.items():
            self.assertEqual(fetch.SOURCES[kind], {"field": "work_date_document", "relation": relation})

    def test_the_sources_of_the_other_marks(self):
        self.assertEqual(fetch.SOURCES["adopted"], {"field": "work_date_document"})
        for kind in ("force", "applies", "early", "replaced"):
            self.assertEqual(fetch.SOURCES[kind], {"field": "resource_legal_date_entry-into-force"})
        self.assertEqual(fetch.SOURCES["transposition"], {"field": "directive_date_transposition"})
        self.assertEqual(fetch.SOURCES["ended"], {"field": "resource_legal_date_end-of-validity"})
        self.assertEqual(fetch.SOURCES["proposal"], {"field": "work_date_document",
                                                     "relation": "resource_legal_adopts_resource_legal"})
        # the date of a consolidated version is read from its number, not from a field
        self.assertEqual(fetch.SOURCES["version"], {"relation": "act_consolidated_consolidates_resource_legal"})

    def test_a_source_names_only_fields_and_relations_the_queries_ask_for(self):
        relations = {*fetch.CHANGED_BY, *fetch.POINTS_TO, fetch.CONSOLIDATES}
        for kind, source in fetch.SOURCES.items():
            self.assertIn(source.get("relation", fetch.CONSOLIDATES), relations, kind)
            # fetch_dates asks for every field of the act with "date" in its name
            self.assertIn("date", source.get("field", "date"), kind)


if __name__ == "__main__":
    unittest.main()
