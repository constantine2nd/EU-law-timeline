#!/usr/bin/env python3
"""Check that the Publications Office has the documents the page links to.

    python3 tools/check_links.py                    every document in data/ai-acts.json (about 5 minutes for 565)
    python3 tools/check_links.py --act 32024R1689   the documents of one act; --act can be given more than once
    python3 tools/check_links.py --new <folder>     only the documents that <folder>/ai-acts.json does not have

--new can be combined with --act. A document on the timeline of two acts is asked for once.

Prints a Markdown text: one line for each document that was not found or could not be checked, one line for each
act, then one line that sums up. A fault is also printed to standard error when it is found, with the progress.
Exit code 0: every document was found. 1: one was not found, or could not be checked. Standard library only.

What it checks: that the number of each document (its CELEX number) is known at the Publications Office, at
https://publications.europa.eu/resource/celex/<number>, the address the Office keeps for programs. It answers 303
for a number it has and 404 for one it does not. EUR-Lex shows the documents of the Office under the same numbers,
and the page's links to EUR-Lex are built from them.

What it does not check: EUR-Lex itself. EUR-Lex answers a program with a challenge that only a browser passes
(status 202, x-amzn-waf-action: challenge), whatever the pause between requests, so a program cannot tell from it
whether a page is there. That a link opens on EUR-Lex, and in which language, is for a person to see.
"""
import argparse
import http.client
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import fetch_ai_acts

RESOLVER = "https://publications.europa.eu/resource/celex/"
DELAY = 0.5  # seconds from one request to the next: the host's robots.txt asks for no pause; this is courtesy
TIMEOUT = 20  # seconds to wait for one answer
GIVE_UP = 5  # numbers in a row without a clear answer, each asked twice: the Office is not answering, the rest is left
NOT_ASKED = "not asked: the Publications Office did not answer"
USER_AGENT = "link-check/0.1"
FOUND = (200, 301, 302, 303, 307, 308)  # 303: the number is known, and this is where its data is
GONE = (404, 410)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The answer itself is what the check wants: the redirect is not followed."""

    def redirect_request(self, *arguments, **named):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def address(celex):
    return RESOLVER + urllib.parse.quote(celex, safe="")


def documents(acts):
    """Every document of the acts that the page links to, once, in their order:
    {celex: {"url": the page's link to EUR-Lex, "acts": [names]}}."""
    found = {}
    for act in acts:
        for document in fetch_ai_acts.documents(act):
            if document.get("url"):
                names = found.setdefault(document["celex"], {"url": document["url"], "acts": []})["acts"]
                if act["short_name"] not in names:
                    names.append(act["short_name"])
    return found


def status(celex):
    """What the Publications Office answers for a number: the HTTP status, or the words of the fault when there
    was no answer."""
    request = urllib.request.Request(address(celex), method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with OPENER.open(request, timeout=TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError, http.client.HTTPException) as error:  # the last: a reply that is not HTTP
        return str(getattr(error, "reason", error)) or type(error).__name__


def check(numbers, ask=status, wait=time.sleep, clock=time.monotonic, delay=DELAY, say=None):
    """Ask for each number, `delay` seconds from one request to the next. Returns (not found, not checked), each
    {celex: answer}.

    A number without a clear answer (no reply, or a status that is neither "known" nor "not there") is asked once
    more before it counts as not checked: one slow reply must not fail the run. After GIVE_UP such numbers in a row
    the rest is not asked and counts as not checked: a host that is down must not hold the run for hours.
    `say(text)` is told of each fault when it is found, and of the progress after every 100 numbers.
    """
    missing, unchecked, last, began, row = {}, {}, None, clock(), 0

    def answer(celex):
        nonlocal last
        if last is not None and clock() - last < delay:
            wait(delay - (clock() - last))
        last = clock()
        return ask(celex)

    for number, celex in enumerate(numbers, 1):
        if row == GIVE_UP:
            unchecked[celex] = NOT_ASKED
            continue
        got = answer(celex)
        if got not in FOUND and got not in GONE:
            got = answer(celex)
        if got in GONE:
            missing[celex] = got
        elif got not in FOUND:
            unchecked[celex] = got
        row = row + 1 if celex in unchecked else 0
        if say and got not in FOUND:
            say(f"{celex}: {'not found' if got in GONE else 'could not be checked'} ({got})")
        if say and row == GIVE_UP and number < len(numbers):
            say(f"{GIVE_UP} documents in a row could not be checked: the other {len(numbers) - number} are not asked for")
        if say and number % 100 == 0:
            say(f"{number} of {len(numbers)} documents asked, {round(clock() - began)} s")
    return missing, unchecked


def summed(number, missing, unchecked):
    parts = [f"{missing} not found" if missing else "", f"{unchecked} could not be checked" if unchecked else ""]
    return f"{number} document{'' if number == 1 else 's'}", ", ".join(part for part in parts if part) or "all found"


def report(found, missing, unchecked):
    """The result as Markdown lines: the faults, a line for each act, then one line that sums up."""
    if not found:
        return ["No document to check."]
    lines = [f"- {celex} ({', '.join(found[celex]['acts'])}): {what} ({got}). The page links to {found[celex]['url']}"
             for faults, what in ((missing, "not found at the Publications Office"), (unchecked, "could not be checked"))
             for celex, got in faults.items()]
    if lines:
        lines.append("")
    names = []
    for document in found.values():
        names += [name for name in document["acts"] if name not in names]
    for name in names:
        mine = [celex for celex, document in found.items() if name in document["acts"]]
        number, result = summed(len(mine), sum(celex in missing for celex in mine), sum(celex in unchecked for celex in mine))
        lines.append(f"- {name}: {number}, {result}")
    number, result = summed(len(found), len(missing), len(unchecked))
    return lines + ["", f"{number} checked at the Publications Office: {result}."]


def main(arguments=None, ask=status, wait=time.sleep, clock=time.monotonic):
    parser = argparse.ArgumentParser(description="Check that the Publications Office has the documents the page links to.")
    parser.add_argument("--act", metavar="CELEX", action="append", help="check only this act's documents; can be repeated")
    parser.add_argument("--new", metavar="FOLDER", type=pathlib.Path,
                        help="check only the documents that FOLDER/ai-acts.json does not have")
    options = parser.parse_args(arguments)

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    acts = read(fetch_ai_acts.OUT)["acts"]
    if options.act:
        unknown = sorted(set(options.act) - {act["celex"] for act in acts})
        if unknown:
            parser.error("not an act of the data: " + ", ".join(unknown))
        acts = [act for act in acts if act["celex"] in options.act]
    found = documents(acts)
    if options.new:
        known = documents(read(options.new / fetch_ai_acts.OUT.name)["acts"])
        found = {celex: document for celex, document in found.items() if celex not in known}
    missing, unchecked = check(list(found), ask, wait, clock, say=lambda text: print(text, file=sys.stderr, flush=True))
    print("\n".join(report(found, missing, unchecked)))
    return 1 if missing or unchecked else 0


if __name__ == "__main__":
    sys.exit(main())
