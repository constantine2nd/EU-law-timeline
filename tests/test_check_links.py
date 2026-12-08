"""tools/check_links.py: which links are asked for, how far apart, and what counts as not found or not checked.

EUR-Lex is never asked: the tests answer for it, and time is a clock of their own.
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
    return {url(celex): {"celex": celex, "acts": [name]} for celex in celex_numbers}


class Asked:
    """Stands for EUR-Lex and for the clock: answers each link with the next of its answers, 200 where none is
    given; a request takes `takes` seconds and a wait as long as it is told."""

    def __init__(self, takes=0, **answers):
        self.answers = {url(celex): list(got) if isinstance(got, list) else [got] for celex, got in answers.items()}
        self.calls, self.waits, self.starts, self.now, self.takes, self.said = [], [], [], 1000.0, takes, []

    def ask(self, link):
        self.calls.append(link)
        self.starts.append(self.now)
        self.now += self.takes
        left = self.answers.get(link, [200])
        return left.pop(0) if len(left) > 1 else left[0]

    def wait(self, seconds):
        self.waits.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now

    def check(self, celex_numbers):
        return check_links.check([url(celex) for celex in celex_numbers], self.ask, self.wait, self.clock,
                                 say=self.said.append)


class Links(unittest.TestCase):
    def test_every_document_of_the_acts_once(self):
        self.assertEqual([document["celex"] for document in check_links.links(data("32026R1744")["acts"]).values()],
                         [ACT, "52021PC0206", "02024R1689-20240712", "32026R1744", "32008R0300"])

    def test_a_document_of_two_acts_names_both(self):
        self.assertEqual(check_links.links(data()["acts"])[url("32008R0300")]["acts"], ["AI Act", "Aviation Security"])

    def test_a_document_without_a_link_is_left_out(self):
        without = data()
        without["acts"][0]["proposal"]["url"] = None
        self.assertNotIn(url("52021PC0206"), check_links.links(without["acts"]))


class Turn(unittest.TestCase):
    ACTS = [act("1", "First", 1), act("2", "Second", 1),
            act("A", "A", 2, ["A1", "A2", "A3", "A4"]), act("B", "B", 3, ["B1", "B2", "B3"]),
            act("C", "C", 3, ["C1", "C2"]), act("D", "D", 3, ["D1"]), act("E", "E", 3), act("F", "F", 2)]

    def names(self, week):
        return [one["short_name"] for one in check_links.turn(self.ACTS, week)]

    def test_priority_one_every_week(self):
        for week in range(1, 54):
            self.assertEqual(self.names(week)[:2], ["First", "Second"])

    def test_four_weeks_in_a_row_ask_for_every_act_and_no_other_act_twice(self):
        for start in (1, 30, 50):
            others = [name for week in range(start, start + 4) for name in self.names(week)[2:]]
            self.assertEqual(sorted(others), ["A", "B", "C", "D", "E", "F"])

    def test_the_acts_with_the_most_documents_are_in_different_parts(self):
        # A (5 documents), B (4), C (3) and D (2) each open a part; E (1) joins the lightest, D's; then C's and D's
        # have 3 each and F joins the first of them
        self.assertEqual([self.names(week)[2:] for week in range(4)], [["A"], ["B"], ["C", "F"], ["D", "E"]])

    def test_the_order_of_the_data_is_kept(self):
        self.assertEqual(self.names(2), ["First", "Second", "C", "F"])


class Check(unittest.TestCase):
    def test_all_found(self):
        eurlex = Asked()
        self.assertEqual(eurlex.check(["A", "B", "C"]), ({}, {}))
        self.assertEqual(eurlex.calls, [url("A"), url("B"), url("C")])
        self.assertEqual(eurlex.said, [])

    def test_ten_seconds_between_requests_and_none_before_the_first(self):
        eurlex = Asked()
        eurlex.check(["A", "B", "C"])
        self.assertEqual(eurlex.waits, [10, 10])
        self.assertEqual(check_links.DELAY, 10)

    def test_the_ten_seconds_count_from_the_start_of_a_request(self):
        eurlex = Asked(takes=4)
        eurlex.check(["A", "B", "C"])
        self.assertEqual(eurlex.waits, [6, 6])
        self.assertEqual(eurlex.starts, [1000, 1010, 1020])

    def test_no_wait_after_a_request_that_took_longer(self):
        eurlex = Asked(takes=12)
        eurlex.check(["A", "B"])
        self.assertEqual(eurlex.waits, [])

    def test_a_document_eurlex_does_not_have_is_not_found_and_not_asked_twice(self):
        eurlex = Asked(B=404)
        self.assertEqual(eurlex.check(["A", "B"]), ({url("B"): 404}, {}))
        self.assertEqual(eurlex.calls.count(url("B")), 1)
        self.assertEqual(eurlex.said, [f"not found (404): {url('B')}"])

    def test_gone_is_not_found(self):
        self.assertEqual(Asked(A=410).check(["A"]), ({url("A"): 410}, {}))

    def test_an_unclear_answer_is_asked_once_more_after_the_same_wait(self):
        eurlex = Asked(A=[503, 200])
        self.assertEqual(eurlex.check(["A", "B"]), ({}, {}))
        self.assertEqual(eurlex.calls, [url("A"), url("A"), url("B")])
        self.assertEqual(eurlex.waits, [10, 10])
        self.assertEqual(eurlex.said, [])

    def test_unclear_twice_is_not_checked_and_never_not_found(self):
        self.assertEqual(Asked(A=503).check(["A"]), ({}, {url("A"): 503}))
        self.assertEqual(Asked(A="timed out").check(["A"]), ({}, {url("A"): "timed out"}))
        eurlex = Asked(A=403)
        self.assertEqual(eurlex.check(["A"]), ({}, {url("A"): 403}))
        self.assertEqual(eurlex.said, [f"could not be checked (403): {url('A')}"])

    def test_not_found_at_the_second_answer(self):
        self.assertEqual(Asked(A=["timed out", 404]).check(["A"]), ({url("A"): 404}, {}))

    def test_the_progress_after_every_fifty_links_with_the_minutes(self):
        eurlex = Asked()
        eurlex.check([str(number) for number in range(120)])
        self.assertEqual(eurlex.said, ["50 of 120 links asked, 8 min", "100 of 120 links asked, 16 min"])


class Status(unittest.TestCase):
    def answer(self, effect):
        with mock.patch.object(check_links.urllib.request, "urlopen", side_effect=effect) as opened:
            got = check_links.status(url("A"))
        return got, opened.call_args[0][0]

    def test_the_status_of_a_reply(self):
        reply = mock.MagicMock()
        reply.__enter__.return_value.status = 200
        got, request = self.answer([reply])
        self.assertEqual(got, 200)
        self.assertEqual(request.get_method(), "HEAD")
        self.assertEqual(request.get_header("User-agent"), "link-check/0.1")

    def test_the_status_of_a_refusal(self):
        error = check_links.urllib.error.HTTPError(url("A"), 404, "Not Found", None, None)
        self.assertEqual(self.answer(error)[0], 404)

    def test_no_reply_gives_the_fault_in_words(self):
        self.assertEqual(self.answer(check_links.urllib.error.URLError("no route"))[0], "no route")
        self.assertEqual(self.answer(TimeoutError("timed out"))[0], "timed out")


class Report(unittest.TestCase):
    def test_all_found(self):
        self.assertEqual(check_links.report(found("A", "B", "C"), {}, {}),
                         ["- AI Act: 3 links, all found", "", "3 links to EUR-Lex checked: all found."])

    def test_one_link(self):
        self.assertEqual(check_links.report(found("A"), {}, {})[-1], "1 link to EUR-Lex checked: all found.")

    def test_nothing_to_check(self):
        self.assertEqual(check_links.report({}, {}, {}), ["No link to check."])

    def test_faults_are_named_by_number_act_and_link(self):
        self.assertEqual(check_links.report(found("A", "B", "C"), {url("B"): 404}, {url("C"): "timed out"}), [
            f"- B (AI Act): not found on EUR-Lex (404): {url('B')}",
            f"- C (AI Act): could not be checked (timed out): {url('C')}",
            "",
            "- AI Act: 3 links, 1 not found, 1 could not be checked",
            "",
            "3 links to EUR-Lex checked: 1 not found, 1 could not be checked.",
        ])

    def test_a_line_for_each_act_and_a_shared_document_counts_for_both(self):
        both = found("A", "B") | found("C", name="GDPR")
        both[url("B")]["acts"].append("GDPR")
        self.assertEqual(check_links.report(both, {url("B"): 404}, {}), [
            f"- B (AI Act, GDPR): not found on EUR-Lex (404): {url('B')}",
            "",
            "- AI Act: 2 links, 1 not found",
            "- GDPR: 2 links, 1 not found",
            "",
            "3 links to EUR-Lex checked: 1 not found.",
        ])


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
        self.assertEqual((code, lines), (0, ["- AI Act: 4 links, all found", "- Aviation Security: 1 link, all found", "",
                                             "4 links to EUR-Lex checked: all found."]))
        self.assertEqual(len(calls), 4)

    def test_a_link_not_found_fails_and_is_said_at_once(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 404})
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], f"- 52021PC0206 (AI Act): not found on EUR-Lex (404): {url('52021PC0206')}")
        self.assertEqual(self.faults.splitlines(), [f"not found (404): {url('52021PC0206')}"])

    def test_a_link_not_checked_fails(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 503})
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], "4 links to EUR-Lex checked: 1 could not be checked.")

    def test_one_act(self):
        code, lines, calls = self.run_with(data(), arguments=["--act", "32008R0300"])
        self.assertEqual((code, lines[-1], calls), (0, "1 link to EUR-Lex checked: all found.", [url("32008R0300")]))

    def test_two_acts(self):
        _, lines, calls = self.run_with(data(), arguments=["--act", "32008R0300", "--act", ACT])
        self.assertEqual((len(calls), lines[-1]), (4, "4 links to EUR-Lex checked: all found."))

    def test_an_act_the_data_does_not_have_asks_nothing(self):
        code, lines, calls = self.run_with(data(), arguments=["--act", "39999R9999"])
        self.assertEqual((code, lines, calls), (2, [], []))
        self.assertIn("not an act of the data: 39999R9999", self.faults)

    def test_the_turn_of_a_week(self):
        both = data()
        both["acts"].append(act("32016R0679", "GDPR", 2, ["32016R0679R(01)", "32016R0679R(02)"]))
        # the GDPR has more documents than Aviation Security: it is in the part of week 0, 4, 8, ...
        self.assertEqual(self.run_with(both, arguments=["--week", "8"])[1][:2],
                         ["- AI Act: 4 links, all found", "- GDPR: 3 links, all found"])
        self.assertEqual(self.run_with(both, arguments=["--week", "9"])[1][:2],
                         ["- AI Act: 4 links, all found", "- Aviation Security: 1 link, all found"])
        self.assertEqual(self.run_with(both, arguments=["--week", "10"])[1][:2], ["- AI Act: 4 links, all found", ""])

    def test_act_and_week_together_are_refused(self):
        code, _, calls = self.run_with(data(), arguments=["--week", "8", "--act", ACT])
        self.assertEqual((code, calls), (2, []))

    def test_new_asks_only_for_documents_the_old_data_does_not_have(self):
        code, lines, calls = self.run_with(data("32026R1744"), old=data())
        self.assertEqual((code, lines), (0, ["- AI Act: 1 link, all found", "", "1 link to EUR-Lex checked: all found."]))
        self.assertEqual(calls, [url("32026R1744")])

    def test_new_with_nothing_new_asks_nothing(self):
        code, lines, calls = self.run_with(data(), old=data())
        self.assertEqual((code, lines, calls), (0, ["No link to check."], []))


if __name__ == "__main__":
    unittest.main()
