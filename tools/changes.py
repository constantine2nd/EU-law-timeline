#!/usr/bin/env python3
"""Say what a refresh changed, as a Markdown list: for the pull request of the scheduled refresh.

    python3 tools/changes.py <folder>

<folder> holds ai-acts.json and titles.json as they were before the refresh; they are compared with the ones in
data/. Prints nothing when only the date of the check changed: that is how the workflow knows there is nothing to
propose. Documents are named by their CELEX number, never by their title. Standard library only.
"""
import json
import pathlib
import sys

import fetch_ai_acts

# The act's own fields, and what each is called in a line.
FIELDS = (("date", "the act's date"), ("published", "the publication date"), ("in_force", "the in-force flag"),
          ("end_of_validity", "the end of validity"), ("transposition_date", "the transposition date"),
          ("short_name", "the name"), ("priority", "the priority"), ("type", "the type"))
DATES = (("application_dates", "application dates"), ("deadlines", "deadlines"))
KINDS = {"amendment": "amendment", "corrigendum": "corrigendum", "proposal_amend": "proposal to amend",
         "repeal": "repeal", "implicit_repeal": "implicit repeal"}


def shown(value):
    return "none" if value is None else "yes" if value is True else "no" if value is False else str(value)


def linked(act):
    """Every document in the act's record, by what it is to the act and its number."""
    found = {}
    # the proposal and the later ones together: which of them is the earliest is not a change of its own
    for proposal in ([act["proposal"]] if act.get("proposal") else []) + act.get("later_proposals", []):
        found["proposal", proposal["celex"]] = proposal
    for version in act.get("versions", []):
        found["consolidated version", version["celex"]] = version
    for change in act.get("changes", []):
        found[KINDS.get(change.get("kind"), str(change.get("kind"))), change["celex"]] = change
    for field, what in (("amends", "act it amends"), ("repeals", "act it repeals")):
        for other in act.get(field, []):
            found[what, other["celex"]] = other
    return found


def act_changes(old, new):
    """What changed in one act, as parts of a sentence."""
    parts = [f"{what}: {shown(old.get(field))} → {shown(new.get(field))}"
             for field, what in FIELDS if old.get(field) != new.get(field)]
    for field, what in DATES:
        before, after = set(old.get(field, ())), set(new.get(field, ()))
        if before != after:
            added, gone = sorted(after - before), sorted(before - after)
            parts.append(f"{what}: " + "; ".join(text for text in (
                "new " + ", ".join(added) if added else "", "gone " + ", ".join(gone) if gone else "") if text))
    if old.get("title") != new.get("title"):
        parts.append("its title changed")
    if old.get("languages") != new.get("languages"):
        parts.append(f"languages: {len(old.get('languages', ()))} → {len(new.get('languages', ()))}")
    before, after = linked(old), linked(new)
    for what, celex in sorted(set(after) - set(before)):
        parts.append(f"new {what} {celex} ({shown(after[what, celex].get('date'))})")
    for what, celex in sorted(set(before) - set(after)):
        parts.append(f"{what} {celex} is gone")
    for key in sorted(set(before) & set(after)):
        was, now = before[key], after[key]
        about = []
        if was.get("date") != now.get("date"):
            about.append(f"date {shown(was.get('date'))} → {shown(now.get('date'))}")
        if was.get("title") != now.get("title") or was.get("title_language") != now.get("title_language"):
            about.append("title changed")
        if was.get("languages") != now.get("languages"):
            about.append(f"languages {len(was.get('languages', ()))} → {len(now.get('languages', ()))}")
        if about:
            parts.append(f"{key[0]} {key[1]}: " + ", ".join(about))
    return parts


def data_changes(old, new):
    """What changed between two states of data/ai-acts.json, as lines. The date of the check is not a change."""
    before = {act["celex"]: act for act in old["acts"]}
    after = {act["celex"]: act for act in new["acts"]}
    lines = [f"- **{act['short_name']}** ({celex}) is new on the list" for celex, act in after.items() if celex not in before]
    lines += [f"- **{act['short_name']}** ({celex}) is off the list" for celex, act in before.items() if celex not in after]
    for celex, act in after.items():
        if celex in before:
            lines += [f"- **{act['short_name']}**: {part}" for part in act_changes(before[celex], act)]
    rest = lambda data: {key: value for key, value in data.items() if key != "checked_on"}  # noqa: E731
    if not lines and rest(old) != rest(new):
        # never drop a change because this script has no words for it
        lines.append("- The data changed in a way this summary does not name: see the diff of `data/ai-acts.json`.")
    return lines


def title_changes(old, new):
    """What changed between two states of data/titles.json: one line a language."""
    lines = []
    for code in sorted(set(old) | set(new)):
        before, after = old.get(code, {}), new.get(code, {})
        counts = (("new", len(set(after) - set(before))), ("gone", len(set(before) - set(after))),
                  ("changed", sum(1 for celex in set(before) & set(after) if before[celex] != after[celex])))
        if any(count for _, count in counts):
            lines.append(f"- Titles in {code}: " + ", ".join(f"{count} {what}" for what, count in counts if count))
    return lines


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    if len(arguments) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    folder = pathlib.Path(arguments[0])

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    lines = data_changes(read(folder / fetch_ai_acts.OUT.name), read(fetch_ai_acts.OUT))
    lines += title_changes(read(folder / fetch_ai_acts.TITLES.name), read(fetch_ai_acts.TITLES))
    if lines:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
