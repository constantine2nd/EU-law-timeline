"""tools/check_links.py: which links are asked for, how far apart, and what counts as not found or not checked.

EUR-Lex is never asked: the tests answer for it.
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


def data(*changes):
    act = linked(ACT) | {
        "proposal": linked("52021PC0206"), "later_proposals": [], "versions": [linked("02024R1689-20240712")],
        "changes": [linked(celex) for celex in changes], "amends": [linked("32008R0300")], "repeals": [],
    }
    # the same document is on the timeline of two acts
    other = linked("32008R0300") | {"proposal": None, "versions": [], "changes": [], "amends": [], "repeals": []}
    return {"checked_on": "2026-12-04", "acts": [act, other]}


class Asked:
    """Stands for EUR-Lex: answers each link with the next of its answers, 200 where none is given."""

    def __init__(self, **answers):
        self.answers = {url(celex): list(got) if isinstance(got, list) else [got] for celex, got in answers.items()}
        self.calls, self.waits = [], []

    def ask(self, link):
        self.calls.append(link)
        left = self.answers.get(link, [200])
        return left.pop(0) if len(left) > 1 else left[0]

    def check(self, celex_numbers):
        return check_links.check([url(celex) for celex in celex_numbers], self.ask, self.waits.append)


class Links(unittest.TestCase):
    def test_every_document_of_the_data_once(self):
        self.assertEqual(list(check_links.links(data("32026R1744")).values()),
                         [ACT, "52021PC0206", "02024R1689-20240712", "32026R1744", "32008R0300"])

    def test_a_document_without_a_link_is_left_out(self):
        without = data()
        without["acts"][0]["proposal"]["url"] = None
        self.assertNotIn("52021PC0206", check_links.links(without).values())


class Check(unittest.TestCase):
    def test_all_found(self):
        eurlex = Asked()
        self.assertEqual(eurlex.check(["A", "B", "C"]), ({}, {}))
        self.assertEqual(eurlex.calls, [url("A"), url("B"), url("C")])

    def test_ten_seconds_between_requests_and_none_before_the_first(self):
        eurlex = Asked()
        eurlex.check(["A", "B", "C"])
        self.assertEqual(eurlex.waits, [10, 10])
        self.assertEqual(check_links.DELAY, 10)

    def test_a_document_eurlex_does_not_have_is_not_found_and_not_asked_twice(self):
        eurlex = Asked(B=404)
        self.assertEqual(eurlex.check(["A", "B"]), ({url("B"): 404}, {}))
        self.assertEqual(eurlex.calls.count(url("B")), 1)

    def test_gone_is_not_found(self):
        self.assertEqual(Asked(A=410).check(["A"]), ({url("A"): 410}, {}))

    def test_an_unclear_answer_is_asked_once_more(self):
        eurlex = Asked(A=[503, 200])
        self.assertEqual(eurlex.check(["A", "B"]), ({}, {}))
        self.assertEqual(eurlex.calls, [url("A"), url("A"), url("B")])
        self.assertEqual(eurlex.waits, [10, 10])

    def test_unclear_twice_is_not_checked_and_never_not_found(self):
        self.assertEqual(Asked(A=503).check(["A"]), ({}, {url("A"): 503}))
        self.assertEqual(Asked(A="timed out").check(["A"]), ({}, {url("A"): "timed out"}))
        self.assertEqual(Asked(A=403).check(["A"]), ({}, {url("A"): 403}))

    def test_not_found_at_the_second_answer(self):
        self.assertEqual(Asked(A=["timed out", 404]).check(["A"]), ({url("A"): 404}, {}))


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
    FOUND = {url("A"): "A", url("B"): "B", url("C"): "C"}

    def test_all_found(self):
        self.assertEqual(check_links.report(self.FOUND, {}, {}), ["3 links to EUR-Lex checked: all found."])

    def test_one_link(self):
        self.assertEqual(check_links.report({url("A"): "A"}, {}, {}), ["1 link to EUR-Lex checked: all found."])

    def test_nothing_to_check(self):
        self.assertEqual(check_links.report({}, {}, {}), ["No link to check."])

    def test_faults_are_named_by_number_and_link(self):
        self.assertEqual(check_links.report(self.FOUND, {url("B"): 404}, {url("C"): "timed out"}), [
            f"- B: not found on EUR-Lex (404): {url('B')}",
            f"- C: could not be checked (timed out): {url('C')}",
            "",
            "3 links to EUR-Lex checked: 1 not found, 1 could not be checked.",
        ])


class Main(unittest.TestCase):
    def run_with(self, new, old=None, **answers):
        eurlex = Asked(**answers)
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            (folder / "now").mkdir()
            (folder / "now" / "ai-acts.json").write_text(json.dumps(new), encoding="utf-8")
            arguments = []
            if old is not None:
                (folder / "old").mkdir()
                (folder / "old" / "ai-acts.json").write_text(json.dumps(old), encoding="utf-8")
                arguments = ["--new", str(folder / "old")]
            printed = io.StringIO()
            with mock.patch.object(check_links.fetch_ai_acts, "OUT", folder / "now" / "ai-acts.json"), \
                    contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
                code = check_links.main(arguments, eurlex.ask, eurlex.waits.append)
        return code, printed.getvalue().splitlines(), eurlex.calls

    def test_every_link_found(self):
        code, lines, calls = self.run_with(data())
        self.assertEqual((code, lines), (0, ["4 links to EUR-Lex checked: all found."]))
        self.assertEqual(len(calls), 4)

    def test_a_link_not_found_fails(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 404})
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], f"- 52021PC0206: not found on EUR-Lex (404): {url('52021PC0206')}")

    def test_a_link_not_checked_fails(self):
        code, lines, _ = self.run_with(data(), **{"52021PC0206": 503})
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], "4 links to EUR-Lex checked: 1 could not be checked.")

    def test_new_asks_only_for_documents_the_old_data_does_not_have(self):
        code, lines, calls = self.run_with(data("32026R1744"), old=data())
        self.assertEqual((code, lines), (0, ["1 link to EUR-Lex checked: all found."]))
        self.assertEqual(calls, [url("32026R1744")])

    def test_new_with_nothing_new_asks_nothing(self):
        code, lines, calls = self.run_with(data(), old=data())
        self.assertEqual((code, lines, calls), (0, ["No link to check."], []))


if __name__ == "__main__":
    unittest.main()
