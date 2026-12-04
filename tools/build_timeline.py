#!/usr/bin/env python3
"""Turn data/ai-acts.json into timeline.html, a self-contained page.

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
OUT = ROOT / "timeline.html"


def build():
    """Write the page and return its path."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    # "</" must not appear inside a script element: a title could contain it.
    embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    # Written beside the page and then moved over it, so the page is never half of the new one.
    temporary = OUT.with_name(OUT.name + ".tmp")
    temporary.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", embedded), encoding="utf-8")
    os.replace(temporary, OUT)
    return OUT


if __name__ == "__main__":
    print(build().relative_to(ROOT))
    sys.exit(0)
