#!/usr/bin/env python3
"""Check that EUR-Lex has the documents the page links to.

    python3 tools/check_links.py                 every document in data/ai-acts.json (about 95 minutes for 565)
    python3 tools/check_links.py --new <folder>  only the documents that <folder>/ai-acts.json does not have

Prints a Markdown text: one line for each link that was not found or could not be checked, then one line that sums
up. Exit code 0: every link was found. 1: a link was not found, or could not be checked. Standard library only.

What it checks: one request for each document, at the link stored with it (the document in English, or in the first
language Cellar has a title for). EUR-Lex answers 404 for a document it does not have. It answers 200 for a document
in a language it does not have it in, and shows another language, so the page's links in the other languages are
not requested: they cannot be dead where this one is not.

EUR-Lex asks robots for 10 seconds between requests (Crawl-delay in its robots.txt), and this script keeps to it.
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

import fetch_ai_acts

DELAY = 10  # seconds between requests: the Crawl-delay of https://eur-lex.europa.eu/robots.txt
USER_AGENT = "link-check/0.1"
GONE = (404, 410)


def links(data):
    """The link of every document in the data, once: {url: celex}, in the order of the data."""
    found = {}
    for act in data["acts"]:
        for document in fetch_ai_acts.documents(act):
            if document.get("url"):
                found.setdefault(document["url"], document["celex"])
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


def check(urls, ask=status, wait=time.sleep, delay=DELAY, progress=None):
    """Ask for each link, `delay` seconds apart. Returns (not found, not checked), each {url: answer}.

    A link without a clear answer (no reply, or a status that is neither 200 nor "not there") is asked once more
    before it counts as not checked: one slow reply must not fail a run of an hour and a half.
    """
    missing, unchecked, asked = {}, {}, 0

    def answer(url):
        nonlocal asked
        if asked:
            wait(delay)
        asked += 1
        return ask(url)

    for number, url in enumerate(urls, 1):
        got = answer(url)
        if got != 200 and got not in GONE:
            got = answer(url)
        if got in GONE:
            missing[url] = got
        elif got != 200:
            unchecked[url] = got
        if progress and number % 50 == 0:
            progress(f"{number} of {len(urls)} links asked")
    return missing, unchecked


def report(found, missing, unchecked):
    """The result as Markdown lines: the faults, then one line that sums up."""
    lines = [f"- {found[url]}: not found on EUR-Lex ({got}): {url}" for url, got in missing.items()]
    lines += [f"- {found[url]}: could not be checked ({got}): {url}" for url, got in unchecked.items()]
    count = f"{len(found)} link{'' if len(found) == 1 else 's'} to EUR-Lex checked"
    if not found:
        return ["No link to check."]
    if not missing and not unchecked:
        return [count + ": all found."]
    parts = [f"{len(missing)} not found" if missing else "", f"{len(unchecked)} could not be checked" if unchecked else ""]
    return lines + ["", count + ": " + ", ".join(part for part in parts if part) + "."]


def main(arguments=None, ask=status, wait=time.sleep):
    parser = argparse.ArgumentParser(description="Check that EUR-Lex has the documents the page links to.")
    parser.add_argument("--new", metavar="FOLDER", type=pathlib.Path,
                        help="check only the documents that FOLDER/ai-acts.json does not have")
    options = parser.parse_args(arguments)

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    found = links(read(fetch_ai_acts.OUT))
    if options.new:
        known = links(read(options.new / fetch_ai_acts.OUT.name))
        found = {url: celex for url, celex in found.items() if url not in known}
    missing, unchecked = check(list(found), ask, wait, progress=lambda text: print(text, file=sys.stderr, flush=True))
    print("\n".join(report(found, missing, unchecked)))
    return 1 if missing or unchecked else 0


if __name__ == "__main__":
    sys.exit(main())
