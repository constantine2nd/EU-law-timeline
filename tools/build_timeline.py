#!/usr/bin/env python3
"""Turn data/ai-acts.json into timeline.html, a self-contained page in English and every language in tools/lang.

The notes on which provisions start to apply on which date (tools/provisions.json, kept by hand) are put with their
acts on the way.

The page embeds its data, so it opens from disk with no server. Standard library only.
Run from anywhere:  python3 tools/build_timeline.py
"""
import json
import re
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fetch_ai_acts  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "ai-acts.json"
TEMPLATE = pathlib.Path(__file__).resolve().with_name("timeline.template.html")
# One file a language, named after its code in the address (sr.json -> #lang=sr): the language's own name, its
# dates, and the page's texts by their English text. English is the page itself and has no file.
LANGUAGES = pathlib.Path(__file__).resolve().with_name("lang")
# Which provisions start to apply on which date: read from the acts' final articles and kept by hand, since Cellar
# does not hold it. The file says how it is written.
PROVISIONS = pathlib.Path(__file__).resolve().with_name("provisions.json")
DATE = re.compile(r"\d{4}-\d\d-\d\d")
OUT = ROOT / "timeline.html"
# The documents' titles in the other languages. Too much for the page itself: one script file a language, beside the
# page, which the page loads when that language is chosen. (A page opened from disk may load a script, not a JSON file.)
TITLES = ROOT / "data" / "titles.json"
TITLES_OUT = ROOT / "timeline-titles"
# One calendar file an act, with the dates of its row "Applies": beside the page, which links to its act's file.
CALENDARS_OUT = ROOT / "timeline-calendar"
SITE = "https://eu-law.tesons.dev/"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# What each kind of date is called in a calendar: the labels of the page's marks.
CALENDAR_KINDS = {"force": "Entry into force", "applies": "Application date", "early": "Application date before adoption",
                  "text": "Application date from the act's text", "transposition": "Transposition deadline",
                  "ended": "End of validity"}


def add_provisions(data):
    """Put each act's notes with the act, as act["provisions"], and return what is wrong with the notes, as a list of
    sentences. None of it stops the build: a note that cannot be used is left out."""
    try:
        notes = json.loads(PROVISIONS.read_text(encoding="utf-8"))["acts"]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [f"could not be read ({error}); the page has no notes"]
    found = []
    acts = {act["celex"]: act for act in data["acts"]}
    for celex, of_act in notes.items():
        act = acts.get(celex)
        if act is None:
            found.append(f"{celex} is not an act on the page")
            continue
        if not of_act.get("source"):
            found.append(f"{celex}: no source; its notes were left out")
            continue
        dates = {}
        for note in of_act.get("dates", []):
            date, text = note.get("date", ""), note.get("text")
            if not DATE.fullmatch(date) or not text:
                found.append(f"{celex}: a note needs a date (2026-12-02) and a text, not {date!r}; it was left out")
                continue
            if date in dates:
                found.append(f"{celex}: two notes for {date}; the first was kept")
                continue
            dates[date] = {"text": text}
            if note.get("replaced"):
                dates[date]["replaced"] = True
                if date not in act["application_dates"]:
                    found.append(f"{celex}: {date} is marked as replaced, but Cellar no longer lists it as an application "
                                 f"date; the page draws it as a date from the act's text. Remove the note")
        for date in act["application_dates"]:
            if date not in dates and not (act["date"] and date < act["date"]):
                found.append(f"{celex}: no note for the application date {date}, which Cellar lists")
        # The notes were read in one version of the text: a newer one may have changed the final articles.
        checked, version_date = of_act.get("checked_against"), None
        versions = [version["celex"] for version in act["versions"]]
        if checked:
            version_date = next((version["date"] for version in act["versions"] if version["celex"] == checked), None)
            if version_date is None:
                found.append(f"{celex}: checked_against names {checked}, which is not a consolidated version of the act")
        if versions and checked != versions[-1]:
            found.append(f"{celex}: the act has a newer consolidated version, {versions[-1]}: check the notes against it "
                         f"and name it in checked_against")
        act["provisions"] = {"source": of_act["source"], "version_date": version_date, "dates": dates}
    return found


def note_texts(data):
    """The texts of the notes: the page shows them like its own, so each language translates them."""
    texts = []
    for act in data["acts"]:
        of_act = act.get("provisions")
        if of_act:
            texts.append(of_act["source"])
            texts.extend(note["text"] for note in of_act["dates"].values())
    return texts


def problems(language, data, template):
    """What is wrong with one language file, as a list of sentences. None of it stops the build: the page then shows
    the English text, and a wrong date format shows as it is."""
    found = []
    about, texts = language.get("language", {}), language.get("texts", {})
    if not about.get("name"):
        found.append("no name for the list of languages")
    if len(about.get("months", [])) != 12:
        found.append("months: 12 are needed")
    if not all(part in about.get("date", "") for part in ("{d}", "{mon}", "{y}")):
        found.append("date: needs {d}, {mon} and {y}")
    for act in data["acts"]:
        if act["short_name"] not in texts:
            found.append(f"no name for the act: {act['short_name']}")
    # the texts the page can show: its own (some run over two lines there), the acts' names and the kinds of act
    page = " ".join(template.split())
    names = {act["short_name"] for act in data["acts"]} | {"Regulation", "Directive", "Decision"}
    notes = note_texts(data)
    names.update(notes)
    for english in notes:
        if english not in texts:
            found.append(f"no translation of the note: {english[:60]!r}")
    for english, translation in texts.items():
        if english not in page and english not in names:
            found.append(f"a text the page does not have: {english!r}")
        # a value the page fills in, such as {date}, must be in the translation too
        for value in re.findall(r"\{[\w-]+\}", english):
            if value not in translation:
                found.append(f"{value} is missing in the translation of {english!r}")
    return found


def applies(act):
    """The dates of an act's row "Applies", and the end of its validity, each with its kind, as the page draws them:
    [(date, kind)]. The first application date from the act's adoption on is the entry into force. Needs the act's
    notes (add_provisions) for the dates its text sets and for the ones it no longer has ("replaced")."""
    notes, found, in_force = (act.get("provisions") or {}).get("dates", {}), [], False
    for date in act.get("application_dates", []):
        if act.get("date") and date < act["date"]:
            kind = "early"
        elif not in_force:
            kind, in_force = "force", True
        else:
            kind = "replaced" if notes.get(date, {}).get("replaced") else "applies"
        found.append((date, kind))
    found += [(date, "text") for date in sorted(notes) if date not in act.get("application_dates", [])]
    if act.get("transposition_date"):
        found.append((act["transposition_date"], "transposition"))
    if act.get("end_of_validity"):
        found.append((act["end_of_validity"], "ended"))
    return found


def english(date):
    """2026-12-02 -> 2 Dec 2026, as the page writes a date in English."""
    year, month, day = date.split("-")
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def calendar_line(name, value):
    """One line of a calendar file: the text escaped, and a long line folded at 75 bytes, as RFC 5545 asks."""
    text = name + ":" + value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    lines, line = [], ""
    for character in text:
        if len((line + character).encode("utf-8")) > (75 if not lines else 74):
            lines.append(line)
            line = ""
        line += character
    return "\r\n ".join(lines + [line])


def calendar(act, checked_on):
    """The calendar file of an act: one whole-day entry for each date of its row "Applies" and for the end of its
    validity, or None when it has none. A date the act's text no longer has is left out. In English."""
    marks = [(date, kind) for date, kind in applies(act) if kind != "replaced"]
    if not marks:
        return None
    notes, of_act = (act.get("provisions") or {}).get("dates", {}), act.get("provisions") or {}
    stamp = checked_on.replace("-", "") + "T000000Z"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//EU law timeline//EN", "CALSCALE:GREGORIAN",
             calendar_line("X-WR-CALNAME", f"{act['short_name']} (EU law timeline)")]
    for date, kind in sorted(marks):
        # the mark's name in the page's address: its date, with its kind where two marks of the act share the date
        twins = sum(1 for other, _ in applies(act) if other == date) > 1
        link = f"{SITE}#act={act['celex']}&mark={date}{'~' + kind if twins else ''}"
        about = [f"{CALENDAR_KINDS[kind]} of {act['short_name']} ({act['celex']})."]
        if kind == "text" or (date in notes and kind != "early"):
            note = re.sub(r"\{(\d{4}-\d\d-\d\d)\}", lambda found: english(found.group(1)), notes[date]["text"])
            about += [note, f"Read from the act's text: {of_act['source']}. A summary written for the EU law timeline: "
                            "it is not from Cellar, has no legal effect and leaves out transitional rules."]
        if kind != "text":
            about.append("The date is as Cellar, the database of the EU Publications Office, records it.")
        about.append("The act's text on EUR-Lex decides. " + link)
        year, month, day = (int(part) for part in date.split("-"))
        lines += ["BEGIN:VEVENT", f"UID:{act['celex']}-{date}-{kind}@eu-law.tesons.dev", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{date.replace('-', '')}",
                  calendar_line("SUMMARY", f"{act['short_name']}: {CALENDAR_KINDS[kind].lower()}"),
                  calendar_line("DESCRIPTION", "\n\n".join(about)), calendar_line("URL", link).replace("\\,", ",").replace("\\;", ";"),
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR"]) + "\r\n"


def write_calendars(data):
    """Write timeline-calendar/<CELEX>.ics for each act that has a date for it, remove the files of acts that left,
    and return the CELEX numbers of the acts that have a file."""
    CALENDARS_OUT.mkdir(exist_ok=True)
    written = []
    for act in data["acts"]:
        text = calendar(act, data["checked_on"])
        if text is None:
            continue
        temporary = CALENDARS_OUT / (act["celex"] + ".ics.tmp")
        temporary.write_bytes(text.encode("utf-8"))
        os.replace(temporary, CALENDARS_OUT / (act["celex"] + ".ics"))
        written.append(act["celex"])
    for old in CALENDARS_OUT.glob("*.ics"):
        if old.stem not in written:
            old.unlink()
    return written


def write_titles():
    """Write timeline-titles/<language>.js from data/titles.json and return the languages that have one."""
    try:
        titles = json.loads(TITLES.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        # Not fetched yet, or not readable: the files that are there stay, and the page uses them.
        existing = sorted(path.stem for path in TITLES_OUT.glob("*.js"))
        print(f"{TITLES.relative_to(ROOT)} could not be read ({error}); {TITLES_OUT.name}/ was left as it is, "
              f"with titles in {len(existing)} languages. Run tools/refresh.py to fetch them.", file=sys.stderr)
        return existing
    TITLES_OUT.mkdir(exist_ok=True)
    for code, of_language in titles.items():
        text = "timelineTitles(" + json.dumps(code) + "," + json.dumps(of_language, ensure_ascii=False, separators=(",", ":")) + ");\n"
        temporary = TITLES_OUT / (code + ".js.tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, TITLES_OUT / (code + ".js"))
    for old in TITLES_OUT.glob("*.js"):  # a language the data no longer has
        if old.stem not in titles:
            old.unlink()
    return sorted(titles)


def build():
    """Write the page and return its path."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    for problem in add_provisions(data):
        print(f"{PROVISIONS.name}: {problem}", file=sys.stderr)
    # the acts that have a calendar file: the page links to it in the act's overview
    data["calendars"] = write_calendars(data)
    # where each kind of mark comes from in Cellar: the page says it in a mark's details
    data["sources"] = fetch_ai_acts.SOURCES
    # "</" must not appear inside a script element: a title could contain it.
    embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    languages = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(LANGUAGES.glob("*.json"))}
    template = TEMPLATE.read_text(encoding="utf-8")
    for code, language in list(languages.items()):
        for problem in problems(language, data, template):
            print(f"lang/{code}.json: {problem}", file=sys.stderr)
        # The page reads both parts of every language without asking: a file without one would break it for all.
        if not all(isinstance(language.get(part), dict) for part in ("language", "texts")):
            print(f"lang/{code}.json: \"language\" or \"texts\" is missing; the language was left out of the page", file=sys.stderr)
            del languages[code]
    with_titles = write_titles()
    translated = json.dumps(languages, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    # Written beside the page and then moved over it, so the page is never half of the new one.
    temporary = OUT.with_name(OUT.name + ".tmp")
    page = template.replace("__LANGS__", translated).replace("__TITLE_LANGS__", json.dumps(with_titles)).replace("__DATA__", embedded)
    temporary.write_text(page, encoding="utf-8")
    os.replace(temporary, OUT)
    return OUT


if __name__ == "__main__":
    print(build().relative_to(ROOT))
    sys.exit(0)
