#!/usr/bin/env python3
"""Turn data/ai-acts.json into timeline.html, a self-contained page in English and every language in tools/lang.

The page embeds its data, so it opens from disk with no server. Standard library only.
Run from anywhere:  python3 tools/build_timeline.py
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "ai-acts.json"
TEMPLATE = pathlib.Path(__file__).resolve().with_name("timeline.template.html")
# One file a language, named after its code in the address (sr.json -> #lang=sr): the language's own name, its
# dates, and the page's texts by their English text. English is the page itself and has no file.
LANGUAGES = pathlib.Path(__file__).resolve().with_name("lang")
OUT = ROOT / "timeline.html"


def build():
    """Write the page and return its path."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    # "</" must not appear inside a script element: a title could contain it.
    embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    languages = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(LANGUAGES.glob("*.json"))}
    # An act on the list without a name in a language shows its English one: say so, it is easy to miss.
    for code, language in languages.items():
        for act in data["acts"]:
            if act["short_name"] not in language["texts"]:
                print(f"No name in lang/{code}.json for: {act['short_name']}", file=sys.stderr)
    translated = json.dumps(languages, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    # Written beside the page and then moved over it, so the page is never half of the new one.
    temporary = OUT.with_name(OUT.name + ".tmp")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__LANGS__", translated).replace("__DATA__", embedded)
    temporary.write_text(page, encoding="utf-8")
    os.replace(temporary, OUT)
    return OUT


if __name__ == "__main__":
    print(build().relative_to(ROOT))
    sys.exit(0)
