#!/usr/bin/env python3
"""Write into a copy of the page when Cellar was last asked: for the copy that is published.

    python3 tools/stamp.py <page> <YYYY-MM-DD> [--pending]

The built page says "Checked against Cellar on" with the date of its data, which is the day of the last change that
was accepted. A week in which Cellar was asked and nothing changed leaves the data, and so that date, as it was. The
workflow that publishes the page knows when the weekly refresh last ran well, and writes it into the published copy
with this script; the page then shows that date, and the date of its data beside it. --pending: the refresh found a
change that is still waiting for review.

Only the copy is changed, never timeline.html of the repository: that one is what the build writes, and the tests
hold it to that. Exit code 1: the page has no place for the date, or the date is not one. Standard library only.
"""
import datetime
import json
import pathlib
import sys

PLACE = "  var LAST_CHECK = null;"


def stamped(page, date, pending=False):
    """The page with the date of the last check in it. ValueError when it cannot be put there."""
    datetime.date.fromisoformat(date)
    if len(date) != 10:
        raise ValueError(f"not a date as 2026-12-14: {date}")
    if page.count(PLACE) != 1:
        raise ValueError("the page has no place for the date of the last check, or more than one")
    value = json.dumps({"on": date, "pending": bool(pending)}, separators=(",", ":"))
    return page.replace(PLACE, f"  var LAST_CHECK = {value};")


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else list(arguments)
    pending = "--pending" in arguments
    rest = [argument for argument in arguments if argument != "--pending"]
    if len(rest) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    path = pathlib.Path(rest[0])
    try:
        path.write_text(stamped(path.read_text(encoding="utf-8"), rest[1], pending), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"{path}: {error}", file=sys.stderr)
        return 1
    print(f"{path}: Cellar last asked on {rest[1]}" + (", a change is waiting for review" if pending else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
