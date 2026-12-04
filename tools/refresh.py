#!/usr/bin/env python3
"""Refresh the timeline in one step: fetch the data from Cellar, then rebuild the page.

Run from anywhere:  python3 tools/refresh.py
Exit code 1: Cellar could not be read, or its reply holds less than the stored data; the data and the page were left
as they were. With --force a reply that holds less is written all the same.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_timeline  # noqa: E402
import fetch_ai_acts  # noqa: E402


def main():
    if fetch_ai_acts.main():
        return 1
    print(build_timeline.build().relative_to(build_timeline.ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
