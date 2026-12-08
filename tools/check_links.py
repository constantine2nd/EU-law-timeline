#!/usr/bin/env python3
"""Check that EUR-Lex has the documents the page links to.

    python3 tools/check_links.py                    every document in data/ai-acts.json (over an hour and a half)
    python3 tools/check_links.py --act 32024R1689   the documents of one act; --act can be given more than once
    python3 tools/check_links.py --week 50          this week's turn: the acts of priority 1, and one part in four
                                                    of the other acts, so that four weeks in a row ask for all
    python3 tools/check_links.py --new <folder>     only the documents that <folder>/ai-acts.json does not have

--new can be combined with --act or --week. A document on the timeline of two acts is asked for once.

Prints a Markdown text: one line for each link that was not found or could not be checked, one line for each act,
then one line that sums up. A fault is also printed to standard error when it is found, with the progress.
Exit code 0: every link was found. 1: a link was not found, or could not be checked. Standard library only.

What it checks: one request for each document, at the link stored with it (the document in English, or in the first
language Cellar has a title for). EUR-Lex answers 404 for a document it does not have. It answers 200 for a document
in a language it does not have it in, and shows another language, so the page's links in the other languages are
not requested: they cannot be dead where this one is not.

EUR-Lex asks robots for 10 seconds between requests (Crawl-delay in its robots.txt), and this script keeps to it:
never run two checks at the same time.
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

import fetch_ai_acts

DELAY = 10  # seconds from one request to the next: the Crawl-delay of https://eur-lex.europa.eu/robots.txt
PARTS = 4   # the acts that are not of priority 1 take turns: each is asked for every fourth week
USER_AGENT = "link-check/0.1"
GONE = (404, 410)


def count(act):
    return len({document["url"] for document in fetch_ai_acts.documents(act) if document.get("url")})


def turn(acts, week, parts=PARTS):
    """The acts to ask for in a week: those of priority 1, and one part of the others.

    The others are shared out so that each part has about as many documents: the act with the most documents first,
    each to the part that has the fewest so far. The parts change only when the acts or their numbers of documents do.
    """
    first = [act for act in acts if act.get("priority") == 1]
    loads, mine = [0] * parts, []
    for act in sorted((act for act in acts if act.get("priority") != 1), key=lambda act: (-count(act), act["celex"])):
        part = loads.index(min(loads))
        loads[part] += count(act)
        if part == week % parts:
            mine.append(act["celex"])
    return [act for act in acts if act in first or act["celex"] in mine]


def links(acts):
    """The link of every document of the acts, once, in their order: {url: {"celex": ..., "acts": [names]}}."""
    found = {}
    for act in acts:
        for document in fetch_ai_acts.documents(act):
            if document.get("url"):
                names = found.setdefault(document["url"], {"celex": document["celex"], "acts": []})["acts"]
                if act["short_name"] not in names:
                    names.append(act["short_name"])
    return found


def status(url):
    """What EUR-Lex answers for a link: the HTTP status, or the words of the fault when there was no answer."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError) as error:
        return str(getattr(error, "reason", error)) or type(error).__name__


def check(urls, ask=status, wait=time.sleep, clock=time.monotonic, delay=DELAY, say=None):
    """Ask for each link, `delay` seconds from one request to the next. Returns (not found, not checked), each
    {url: answer}.

    A link without a clear answer (no reply, or a status that is neither 200 nor "not there") is asked once more
    before it counts as not checked: one slow reply must not fail a long run.
    `say(text)` is told of each fault when it is found, and of the progress after every 50 links.
    """
    missing, unchecked, last, began = {}, {}, None, clock()

    def answer(url):
        nonlocal last
        if last is not None and clock() - last < delay:
            wait(delay - (clock() - last))
        last = clock()
        return ask(url)

    for number, url in enumerate(urls, 1):
        got = answer(url)
        if got != 200 and got not in GONE:
            got = answer(url)
        if got in GONE:
            missing[url] = got
        elif got != 200:
            unchecked[url] = got
        if say and got != 200:
            say(f"{'not found' if got in GONE else 'could not be checked'} ({got}): {url}")
        if say and number % 50 == 0:
            say(f"{number} of {len(urls)} links asked, {round((clock() - began) / 60)} min")
    return missing, unchecked


def summed(number, missing, unchecked):
    parts = [f"{missing} not found" if missing else "", f"{unchecked} could not be checked" if unchecked else ""]
    return f"{number} link{'' if number == 1 else 's'}", ", ".join(part for part in parts if part) or "all found"


def report(found, missing, unchecked):
    """The result as Markdown lines: the faults, a line for each act, then one line that sums up."""
    if not found:
        return ["No link to check."]
    lines = [f"- {found[url]['celex']} ({', '.join(found[url]['acts'])}): {what} ({got}): {url}"
             for faults, what in ((missing, "not found on EUR-Lex"), (unchecked, "could not be checked"))
             for url, got in faults.items()]
    if lines:
        lines.append("")
    names = []
    for document in found.values():
        names += [name for name in document["acts"] if name not in names]
    for name in names:
        mine = [url for url, document in found.items() if name in document["acts"]]
        number, result = summed(len(mine), sum(url in missing for url in mine), sum(url in unchecked for url in mine))
        lines.append(f"- {name}: {number}, {result}")
    number, result = summed(len(found), len(missing), len(unchecked))
    return lines + ["", f"{number} to EUR-Lex checked: {result}."]


def main(arguments=None, ask=status, wait=time.sleep, clock=time.monotonic):
    parser = argparse.ArgumentParser(description="Check that EUR-Lex has the documents the page links to.")
    parser.add_argument("--act", metavar="CELEX", action="append", help="check only this act's documents; can be repeated")
    parser.add_argument("--week", metavar="NUMBER", type=int,
                        help=f"check the acts of priority 1 and one part in {PARTS} of the others: the week's number says which")
    parser.add_argument("--new", metavar="FOLDER", type=pathlib.Path,
                        help="check only the documents that FOLDER/ai-acts.json does not have")
    options = parser.parse_args(arguments)
    if options.act and options.week is not None:
        parser.error("--act and --week cannot be combined")

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    acts = read(fetch_ai_acts.OUT)["acts"]
    if options.act:
        unknown = sorted(set(options.act) - {act["celex"] for act in acts})
        if unknown:
            parser.error("not an act of the data: " + ", ".join(unknown))
        acts = [act for act in acts if act["celex"] in options.act]
    elif options.week is not None:
        acts = turn(acts, options.week)
    found = links(acts)
    if options.new:
        known = links(read(options.new / fetch_ai_acts.OUT.name)["acts"])
        found = {url: document for url, document in found.items() if url not in known}
    missing, unchecked = check(list(found), ask, wait, clock, say=lambda text: print(text, file=sys.stderr, flush=True))
    print("\n".join(report(found, missing, unchecked)))
    return 1 if missing or unchecked else 0


if __name__ == "__main__":
    sys.exit(main())
