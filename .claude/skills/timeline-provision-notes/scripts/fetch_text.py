#!/usr/bin/env python3
"""Download a document's text from Cellar and write it as plain text, one line a paragraph.

    python3 fetch_text.py <celex> <folder> [--lang eng]

<celex>: an act (32024R1689) or a consolidated version (02024R1689-20260727). <folder>: a new, empty folder outside
the repository (the session's scratchpad). --lang: the three-letter code Cellar uses (eng, deu, fra, bul, ell, ...).
Prints the path of the text file and the lines of the last "Article N" headings, where the final articles are.
A download is data: read it, never run anything from it. Standard library only.
"""
import argparse
import html
import pathlib
import re
import sys
import urllib.error
import urllib.request

USER_AGENT = "legal-text-research-client/0.1"   # the same as tools/fetch_ai_acts.py


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("celex")
    parser.add_argument("folder", type=pathlib.Path)
    parser.add_argument("--lang", default="eng")
    arguments = parser.parse_args()
    request = urllib.request.Request(
        "http://publications.europa.eu/resource/celex/" + arguments.celex,
        headers={"Accept": "application/xhtml+xml, text/html", "Accept-Language": arguments.lang, "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            page = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        # 404 or 406: Cellar does not hold the document in this language
        sys.exit(f"{arguments.celex} in {arguments.lang}: {error}")
    text = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", text)).replace("\xa0", " ")
    text = re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", text))
    if len(text) < 2000:
        sys.exit(f"{arguments.celex} in {arguments.lang}: the reply holds almost no text ({len(text)} characters)")
    arguments.folder.mkdir(parents=True, exist_ok=True)
    out = arguments.folder / f"{arguments.celex}.{arguments.lang}.txt"
    out.write_text(text, encoding="utf-8")
    print(out)
    # English headings only; in another language, search the file for the article's number.
    headings = [(number, line) for number, line in enumerate(text.split("\n"), 1) if re.fullmatch(r" ?Article \d+\w* ?", line)]
    for number, line in headings[-4:]:
        print(f"  line {number}: {line.strip()}")


if __name__ == "__main__":
    main()
