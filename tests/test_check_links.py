"""tools/check_links.py: which documents are asked for, how far apart, and what counts as not found or not checked.

The Publications Office is never asked: the tests answer for it, and time is a clock of their own.
"""
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the tools on the import path)

import check_links

ACT = "32024R1689"


def linked(celex, **more):
    return {"celex": celex, "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:" + celex, **more}


def url(celex):
    return linked(celex)["url"]


def act(celex, name, priority=3, changes=(), **more):
    return linked(celex) | {"short_name": name, "priority": priority, "proposal": None, "later_proposals": [],
                            "versions": [], "changes": [linked(change) for change in changes], "amends": [],
                            "repeals": []} | more


def data(*changes):
    first = act(ACT, "AI Act", 1, changes, proposal=linked("52021PC0206"),
                versions=[linked("02024R1689-20240712")], amends=[linked("32008R0300")])
    # the same document is on the timeline of two acts
    return {"checked_on": "2026-12-04", "acts": [first, act("32008R0300", "Aviation Security")]}


def found(*celex_numbers, name="AI Act"):
    return {celex: {"url": url(celex), "acts": [name]} for celex in celex_numbers}


class Asked:
    """Stands for the Publications Office and for the clock: answers each number with the next of its answers,
    303 where none is given; a request takes `takes` seconds and a wait as long as it is told."""

    def __init__(self, takes=0, **answers):
        self.answers = {celex: list(got) if isinstance(got, list) else [got] for celex, got in answers.items()}
        self.calls, self.waits, self.starts, self.now, self.takes, self.said = [], [], [], 1000.0, takes, []

    def ask(self, link):
        self.calls.append(link)
        self.starts.append(self.now)
        self.now += self.takes
        left = self.answers.get(link, [303])
        return left.pop(0) if len(left) > 1 else left[0]

    def wait(self, seconds):
        self.waits.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now

    def check(self, celex_numbers):
        return check_links.check(list(celex_numbers), self.ask, self.wait, self.clock, say=self.said.append)


class Documents(unittest.TestCase):
    def test_every_document_of_the_acts_once(self):
        self.assertEqual(list(check_links.documents(data("32026R1744")["acts"])),
                         [ACT, "52021PC0206", "02024R1689-20240712", "32026R1744", "32008R0300"])

    def test_a_document_of_two_acts_names_both(self):
        self.assertEqual(check_links.documents(data()["acts"])["32008R0300"]["acts"], ["AI Act", "Aviation Security"])

    def test_a_document_the_page_has_no_link_for_is_left_out(self):
        without = data()
        without["acts"][0]["proposal"]["url"] = None
        self.assertNotIn("52021PC0206", check_links.documents(without["acts"]))

    def test_the_address_of_a_number_at_the_publications_office(self):
        self.assertEqual(check_links.address("32024R1689R(01)"),
                         "https://publications.europa.eu/resource/celex/32024R1689R%2801%29")


class Check(unittest.TestCase):
    def test_all_found(self):
        office = Asked()
        self.assertEqual(office.check(["A", "B", "C"]), ({}, {}))
        self.assertEqual(office.calls, ["A", "B", "C"])
        self.assertEqual(office.said, [])

    def test_half_a_second_between_requests_and_none_before_the_first(self):
        office = Asked()
        office.check(["A", "B", "C"])
        self.assertEqual(office.waits, [0.5, 0.5])
        self.assertEqual(check_links.DELAY, 0.5)

    def test_the_pause_counts_from_the_start_of_a_request(self):
        office = Asked(takes=0.125)
        office.check(["A", "B", "C"])
        self.assertEqual(office.waits, [0.375, 0.375])
        self.assertEqual(office.starts, [1000, 1000.5, 1001])

    def test_no_wait_after_a_request_that_took_longer(self):
        office = Asked(takes=2)
        office.check(["A", "B"])
        self.assertEqual(office.waits, [])

    def test_a_number_the_office_does_not_have_is_not_found_and_not_asked_twice(self):
        office = Asked(B=404)
        self.assertEqual(office.check(["A", "B"]), ({"B": 404}, {}))
        self.assertEqual(office.calls.count("B"), 1)
        self.assertEqual(office.said, ["B: not found (404)"])

    def test_gone_is_not_found(self):
        self.assertEqual(Asked(A=410).check(["A"]), ({"A": 410}, {}))

    def test_a_plain_ok_and_the_other_redirects_are_found_too(self):
        for answer in (200, 301, 302, 307, 308):
            self.assertEqual(Asked(A=answer).check(["A"]), ({}, {}))

    def test_an_unclear_answer_is_asked_once_more_after_the_same_wait(self):
        office = Asked(A=[503, 303])
        self.assertEqual(office.check(["A", "B"]), ({}, {}))
        self.assertEqual(office.calls, ["A", "A", "B"])
        self.assertEqual(office.waits, [0.5, 0.5])
        self.assertEqual(office.said, [])

    def test_unclear_twice_is_not_checked_and_never_not_found(self):
        self.assertEqual(Asked(A=503).check(["A"]), ({}, {"A": 503}))
        self.assertEqual(Asked(A="timed out").check(["A"]), ({}, {"A": "timed out"}))
        office = Asked(A=403)
        self.assertEqual(office.check(["A"]), ({}, {"A": 403}))
        self.assertEqual(office.said, ["A: could not be checked (403)"])

    def test_a_challenge_for_a_browser_is_not_an_answer(self):
        # what EUR-Lex gives a program: were a host to answer so, nothing would count as found
        self.assertEqual(Asked(A=202).check(["A"]), ({}, {"A": 202}))

    def test_not_found_at_the_second_answer(self):
        self.assertEqual(Asked(A=["timed out", 404]).check(["A"]), ({"A": 404}, {}))

    def test_five_in_a_row_without_an_answer_and_the_rest_is_not_asked(self):
        numbers = [str(number) for number in range(8)]
        office = Asked(**{number: "timed out" for number in numbers})
        missing, unchecked = office.check(numbers)
        self.assertEqual(missing, {})
        self.assertEqual(office.calls, [number for number in numbers[:5] for _ in range(2)])
        self.assertEqual(unchecked, {**{number: "timed out" for number in numbers[:5]},
                                     **{number: check_links.NOT_ASKED for number in numbers[5:]}})
        self.assertEqual(office.said[-1], "5 documents in a row could not be checked: the other 3 are not asked for")

    def test_an_answer_in_between_starts_the_count_again(self):
        numbers = [str(number) for number in range(9)]
        office = Asked(**{number: 503 for number in numbers if number != "4"})
        _, unchecked = office.check(numbers)
        self.assertEqual(sorted(unchecked), ["0", "1", "2", "3", "5", "6", "7", "8"])
        self.assertNotIn(check_links.NOT_ASKED, unchecked.values())

    def test_a_number_not_found_is_an_answer(self):
        numbers = [str(number) for number in range(7)]
        office = Asked(**{number: 404 for number in numbers})
        self.assertEqual(len(office.check(numbers)[0]), 7)

    def test_the_progress_after_every_hundred_documents_with_the_seconds(self):
        office = Asked()
        office.check([str(number) for number in range(250)])
        self.assertEqual(office.said, ["100 of 250 documents asked, 50 s", "200 of 250 documents asked, 100 s"])


class Status(unittest.TestCase):
    def answer(self, effect):
        with mock.patch.object(check_links.OPENER, "open", side_effect=effect) as opened:
            got = check_links.status("32024R1689R(01)")
        return got, opened.call_args[0][0]

    def test_the_status_of_a_reply(self):
        reply = mock.MagicMock()
        reply.__enter__.return_value.status = 200
        got, request = self.answer([reply])
        self.assertEqual(got, 200)
        self.assertEqual(request.get_method(), "HEAD")
        self.assertEqual(request.full_url, "https://publications.europa.eu/resource/celex/32024R1689R%2801%29")
        self.assertEqual(request.get_header("User-agent"), "link-check/0.1")

    def test_a_redirect_is_the_answer_and_is_not_followed(self):
        error = check_links.urllib.error.HTTPError("x", 303, "See Other", None, None)
        self.assertEqual(self.answer(error)[0], 303)
        self.assertIsNone(check_links.NoRedirect().redirect_request(None, None, 303, "See Other", {}, "http://x"))
        self.assertTrue(any(isinstance(handler, check_links.NoRedirect) for handler in check_links.OPENER.handlers))

    def test_the_status_of_a_refusal(self):
        error = check_links.urllib.error.HTTPError("x", 404, "Not Found", None, None)
        self.assertEqual(self.answer(error)[0], 404)

    def test_a_reply_that_is_not_http_is_a_fault_in_words_and_not_a_crash(self):
        self.assertEqual(self.answer(check_links.http.client.BadStatusLine("garbled"))[0], "garbled")
        self.assertEqual(self.answer(check_links.http.client.IncompleteRead(b""))[0], "IncompleteRead(0 bytes read)")

    def test_one_answer_is_waited_for_twenty_seconds(self):
        reply = mock.MagicMock()
        reply.__enter__.return_value.status = 303
        with mock.patch.object(check_links.OPENER, "open", side_effect=[reply]) as opened:
            check_links.status("32024R1689")
        self.assertEqual(opened.call_args[1], {"timeout": 20})

    def test_no_reply_gives_the_fault_in_words(self):
        self.assertEqual(self.answer(check_links.urllib.error.URLError("no route"))[0], "no route")
        self.assertEqual(self.answer(TimeoutError("timed out"))[0], "timed out")


class Report(unittest.TestCase):
    def test_all_found(self):
        self.assertEqual(check_links.report(found("A", "B", "C"), {}, {}),
                         ["- AI Act: 3 documents, all found", "", "3 documents checked at the Publications Office: all found."])

    def test_one_document(self):
        self.assertEqual(check_links.report(found("A"), {}, {})[-1], "1 document checked at the Publications Office: all found.")

    def test_nothing_to_check(self):
        self.assertEqual(check_links.report({}, {}, {}), ["No document to check."])

    def test_faults_are_named_by_number_and_act_with_the_link_of_the_page(self):
        self.assertEqual(check_links.report(found("A", "B", "C"), {"B": 404}, {"C": "timed out"}), [
            f"- B (AI Act): not found at the Publications Office (404). The page links to {url('B')}",
            f"- C (AI Act): could not be checked (timed out). The page links to {url('C')}",
            "",
            "- AI Act: 3 documents, 1 not found, 1 could not be checked",
            "",
            "3 documents checked at the Publications Office: 1 not found, 1 could not be checked.",
        ])

    def test_a_line_for_each_act_and_a_shared_document_counts_for_both(self):
        both = found("A", "B") | found("C", name="GDPR")
        both["B"]["acts"].append("GDPR")
        self.assertEqual(check_links.report(both, {"B": 404}, {})[2:],
                         ["- AI Act: 2 documents, 1 not found", "- GDPR: 2 documents, 1 not found", "",
                          "3 documents checked at the Publications Office: 1 not found."])


class Main(unittest.TestCase):
    def run_with(self, new, old=None, arguments=(), **answers):
        eurlex = Asked(**answers)
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            (folder / "now").mkdir()
            (folder / "now" / "ai-acts.json").write_text(json.dumps(new), encoding="utf-8")
            arguments = list(arguments)
            if old is not None:
                (folder / "old").mkdir()
                (folder / "old" / "ai-acts.json").write_text(json.dumps(old), encoding="utf-8")
                arguments += ["--new", str(folder / "old")]
            printed, faults, code = io.StringIO(), io.StringIO(), None
            with mock.patch.object(check_links.fetch_ai_acts, "OUT", folder / "now" / "ai-acts.json"), \
                    contextlib.redirect_stdout(printed), contextlib.redirect_stderr(faults):
                try:
                    code = check_links.main(arguments, eurlex.ask, eurlex.wait, eurlex.clock)
                except SystemExit as stopped:
                    code = stopped.code
        self.faults = faults.getvalue()
        return code, printed.getvalue().splitlines(), eurlex.calls

    def test_every_link_found(self):
        code, lines, calls = self.run_with(data())
        self.assertEqual((code, lines), (0, ["- AI Act: 4 documents, all found", "- Aviation Security: 1 document, all found", "",
                                             "4 documents checked at the Publications Office: all found."]))
        self.assertEqual(len(calls), 4)

    def test_a_link_not_found_fails_and_is_said_at_once(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 404})
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], "- 52021PC0206 (AI Act): not found at the Publications Office (404). "
                                   f"The page links to {url('52021PC0206')}")
        self.assertEqual(self.faults.splitlines(), ["52021PC0206: not found (404)"])

    def test_a_link_not_checked_fails(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 503})
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], "4 documents checked at the Publications Office: 1 could not be checked.")

    def test_one_act(self):
        code, lines, calls = self.run_with(data(), arguments=["--act", "32008R0300"])
        self.assertEqual((code, lines[-1], calls), (0, "1 document checked at the Publications Office: all found.", ["32008R0300"]))

    def test_two_acts(self):
        _, lines, calls = self.run_with(data(), arguments=["--act", "32008R0300", "--act", ACT])
        self.assertEqual((len(calls), lines[-1]), (4, "4 documents checked at the Publications Office: all found."))

    def test_an_act_the_data_does_not_have_asks_nothing(self):
        code, lines, calls = self.run_with(data(), arguments=["--act", "39999R9999"])
        self.assertEqual((code, lines, calls), (2, [], []))
        self.assertIn("not an act of the data: 39999R9999", self.faults)

    def test_new_asks_only_for_documents_the_old_data_does_not_have(self):
        code, lines, calls = self.run_with(data("32026R1744"), old=data())
        self.assertEqual((code, lines), (0, ["- AI Act: 1 document, all found", "",
                                             "1 document checked at the Publications Office: all found."]))
        self.assertEqual(calls, ["32026R1744"])

    def test_new_with_nothing_new_asks_nothing(self):
        code, lines, calls = self.run_with(data(), old=data())
        self.assertEqual((code, lines, calls), (0, ["No document to check."], []))


if __name__ == "__main__":
    unittest.main()
