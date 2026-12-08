#!/usr/bin/env python3
"""Fetch the life story of the acts on the timeline from the EU Publications Office (Cellar).

For each act in ACTS (the AI Act and the EU acts around it) it asks Cellar for: the act's own
dates (signature, publication, entry into force and application, deadlines), the proposal it came from, its
consolidated versions, what changed it (amendments, corrigenda, proposals to amend, repeals) and what it
amends or repeals itself. Only metadata is stored, no legal text.

Writes data/ai-acts.json. Standard library only. Run from anywhere:  python3 tools/fetch_ai_acts.py
If Cellar cannot be reached, or its reply holds less than the existing file (an empty or cut-short reply), the
existing file is left as it is and the exit code is 1. With --force a reply that holds less is written all the same.
"""
import datetime
import http.client
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "ai-acts.json"
TITLES = ROOT / "data" / "titles.json"  # the documents' titles in the other languages: {"de": {celex: title}}
ENDPOINT = "https://publications.europa.eu/webapi/rdf/sparql"
USER_AGENT = "legal-text-research-client/0.1"
# Cellar fills a date it does not know with a placeholder: 9999-12-31 for "no end of validity", 1001-01-01 and the
# like for an entry into force that depends on an event. Only a date in this range is taken as a real one.
EARLIEST, LATEST = "1950-01-01", "2200-01-01"
# Cellar refuses a long query (HTTP 403 somewhere between 150 and 300 CELEX numbers), so each query asks about
# at most this many documents at a time.
BATCH = 100
# Cellar's fields for the dates on the timeline.
DOCUMENT_DATE = "work_date_document"
APPLIES_FROM = "resource_legal_date_entry-into-force"
TRANSPOSITION = "directive_date_transposition"
END_OF_VALIDITY = "resource_legal_date_end-of-validity"

# (celex, short name, priority): the acts on the timeline, in the order of the page's list. The priority (1 to 3) is the
# heading the act stands under in that list.
ACTS = [
    ("32024R1689", "AI Act", 1),
    ("32023L2225", "Consumer Credit Directive", 1),
    ("32026R1744", "Digital Omnibus on AI", 1),
    ("32016R0679", "GDPR", 1),
    ("32024R2847", "Cyber Resilience Act", 2),
    ("32022R2065", "Digital Services Act", 2),
    ("32000L0078", "Employment Equality Directive", 2),
    ("32024L2853", "Product Liability Directive", 2),
    ("32009L0138", "Solvency II", 2),
    ("32024R1624", "Anti-Money Laundering Regulation", 3),
    ("32010L0013", "Audiovisual Media Services Directive", 3),
    ("32013L0036", "Capital Requirements Directive", 3),
    ("32013R0575", "Capital Requirements Regulation", 3),
    ("32011L0083", "Consumer Rights Directive", 3),
    ("32023R2854", "Data Act", 3),
    ("32022R1925", "Digital Markets Act", 3),
    ("32014R0910", "eIDAS Regulation", 3),
    ("32002L0058", "ePrivacy Directive", 3),
    ("32019L0882", "European Accessibility Act", 3),
    ("32006L0054", "Gender Equality Directive (recast)", 3),
    ("32023R0988", "General Product Safety Regulation", 3),
    ("32023R1230", "Machinery Regulation", 3),
    ("32014L0065", "MiFID II", 3),
    ("32015L2366", "Payment Services Directive 2", 3),
    ("32000L0043", "Racial Equality Directive", 3),
    ("32005L0029", "Unfair Commercial Practices Directive", 3),
    ("32019L1937", "Whistleblower Protection Directive", 3),
]

PREFIXES = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

# Cellar relation from another document to the act -> kind of change.
CHANGED_BY = {
    "resource_legal_amends_resource_legal": "amendment",
    "resource_legal_corrects_resource_legal": "corrigendum",
    "resource_legal_proposes_to_amend_resource_legal": "proposal_amend",
    "resource_legal_repeals_resource_legal": "repeal",
    # Kept apart from a repeal: Cellar uses it also where only some provisions ended and the act stays in force.
    "resource_legal_implicitly_repeals_resource_legal": "implicit_repeal",
}
CONSOLIDATES = "act_consolidated_consolidates_resource_legal"
# Cellar relation from the act to another document -> where it goes in the act's record.
POINTS_TO = {
    "resource_legal_adopts_resource_legal": "proposal",
    "resource_legal_amends_resource_legal": "amends",
    "resource_legal_repeals_resource_legal": "repeals",
    "resource_legal_implicitly_repeals_resource_legal": "repeals",
}

# Cellar language codes -> the two-letter codes EUR-Lex uses, for the 24 official languages.
LANGUAGE_CODES = {
    "BUL": "bg", "CES": "cs", "DAN": "da", "DEU": "de", "ELL": "el", "ENG": "en", "SPA": "es", "EST": "et",
    "FIN": "fi", "FRA": "fr", "GLE": "ga", "HRV": "hr", "HUN": "hu", "ITA": "it", "LIT": "lt", "LAV": "lv",
    "MLT": "mt", "NLD": "nl", "POL": "pl", "POR": "pt", "RON": "ro", "SLK": "sk", "SLV": "sl", "SWE": "sv",
}


# Where each kind of mark on the timeline comes from, for the page to say so: the field of Cellar that holds its date
# and, for a linked document, the relation that links it to the act. A consolidated version has no field: its date is
# read from its number (version_date). A date from the act's text (tools/provisions.json) is not from Cellar and not here.
ADOPTS = "resource_legal_adopts_resource_legal"
SOURCES = {
    "adopted": {"field": DOCUMENT_DATE},
    "force": {"field": APPLIES_FROM}, "applies": {"field": APPLIES_FROM}, "early": {"field": APPLIES_FROM},
    "replaced": {"field": APPLIES_FROM},
    "transposition": {"field": TRANSPOSITION},
    "ended": {"field": END_OF_VALIDITY},
    "proposal": {"field": DOCUMENT_DATE, "relation": ADOPTS},
    "version": {"relation": CONSOLIDATES},
    **{kind: {"field": DOCUMENT_DATE, "relation": relation} for relation, kind in CHANGED_BY.items()},
}


class CellarError(Exception):
    """Cellar answered, but not with the whole result."""


def real(date):
    """Whether a date from Cellar is a real one and not a placeholder."""
    return date is not None and EARLIEST <= date < LATEST


def sparql(query):
    request = urllib.request.Request(
        ENDPOINT,
        data=urllib.parse.urlencode({"query": PREFIXES + query}).encode(),
        headers={"Accept": "application/sparql-results+json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        # When a query runs out of time, the server answers 200 with part of the rows and says so only in this header.
        state = response.headers.get("X-SQL-State")
        if state:
            raise CellarError(f"partial result, {state} {response.headers.get('X-SQL-Message', '')}".strip())
        try:
            rows = json.load(response)["results"]["bindings"]
        except (KeyError, TypeError) as error:
            raise CellarError("a reply without results") from error
    return [{key: cell["value"] for key, cell in row.items()} for row in rows]


def values(celex_numbers):
    return " ".join(f'"{celex}"^^xsd:string' for celex in celex_numbers)


def ask(celex_numbers, query):
    """The rows of a query run for all the documents, BATCH at a time; {values} in the query stands for them."""
    ordered = sorted(celex_numbers)
    rows = []
    for start in range(0, len(ordered), BATCH):
        rows += sparql(query.replace("{values}", values(ordered[start:start + BATCH])))
    return rows


def name(uri):
    """The last part of a Cellar property address."""
    return uri.rsplit("#", 1)[-1]


def fetch_dates(celex_numbers):
    """Every date field, and the in-force flag, that Cellar holds on the acts themselves."""
    rows = ask(celex_numbers, """SELECT DISTINCT ?celex ?field ?value WHERE {
 VALUES ?celex { {values} }
 ?act cdm:resource_legal_id_celex ?celex ; ?field ?value .
 FILTER(CONTAINS(STR(?field), "date") || CONTAINS(STR(?field), "in-force"))
}""")
    dates = {}
    for row in rows:
        own, field = dates.setdefault(row["celex"], {}), name(row["field"])
        if "date" in field and not real(row["value"]):
            if row["value"].startswith("9999"):  # "no end" is expected; any other placeholder is worth a line
                own.setdefault(field + " open", set()).add(row["value"])
            else:
                print(f"Left out, not a real date: {row['celex']} {field} {row['value']}", file=sys.stderr)
            continue
        own.setdefault(field, set()).add(row["value"])
    return dates


def fetch_links(celex_numbers):
    """Documents linked to the acts, in either direction, by one of the relations this timeline shows."""
    incoming = ", ".join("cdm:" + relation for relation in [*CHANGED_BY, CONSOLIDATES])
    outgoing = ", ".join("cdm:" + relation for relation in POINTS_TO)
    rows = ask(celex_numbers, """SELECT DISTINCT ?watched ?direction ?relation ?celex ?date WHERE {
 VALUES ?watched { {values} }
 ?act cdm:resource_legal_id_celex ?watched .
 { ?other ?relation ?act . BIND("in" AS ?direction) FILTER(?relation IN (INCOMING)) }
 UNION { ?act ?relation ?other . BIND("out" AS ?direction) FILTER(?relation IN (OUTGOING)) }
 ?other cdm:resource_legal_id_celex ?celex .
 OPTIONAL { ?other cdm:DOCUMENT_DATE ?date }
}""".replace("INCOMING", incoming).replace("OUTGOING", outgoing).replace("DOCUMENT_DATE", DOCUMENT_DATE))
    for row in rows:
        if "date" in row and not real(row["date"]):
            del row["date"]
    return rows


def fetch_languages(celex_numbers):
    """For each document: the languages it can be read in, and its title in each."""
    rows = ask(celex_numbers, """SELECT ?celex ?lang (SAMPLE(?t) AS ?title) WHERE {
 VALUES ?celex { {values} }
 ?work cdm:resource_legal_id_celex ?celex .
 ?expression cdm:expression_belongs_to_work ?work ; cdm:expression_uses_language ?lang .
 ?file cdm:manifestation_manifests_expression ?expression .
 OPTIONAL { ?expression cdm:expression_title ?t }
} GROUP BY ?celex ?lang""")
    versions = {}
    for row in rows:
        code = LANGUAGE_CODES.get(row["lang"].rsplit("/", 1)[-1])
        if code:
            versions.setdefault(row["celex"], {})[code] = row.get("title")
    return versions


def document(celex, date, languages):
    """A linked document as stored: its title in English, or in the first language that has a title."""
    titles = languages.get(celex, {})
    titled = sorted(code for code, title in titles.items() if title)
    if titles.get("en") or not titles:
        language = "en"
    elif titled:
        language = titled[0]
    else:  # no title in any language: the link still needs a language the document exists in
        language = "en" if "en" in titles else sorted(titles)[0]
    return {
        "celex": celex,
        "date": date,
        "title": titles.get(language),
        "title_language": language,
        "languages": sorted(titles),
        "url": f"https://eur-lex.europa.eu/legal-content/{language.upper()}/TXT/?uri=CELEX:" + urllib.parse.quote(celex, safe=""),
    }


def keep(kept, linked):
    """Add a linked document to a list once. Cellar can return a document twice, with two dates: the earlier one stays."""
    for other in kept:
        if other["celex"] == linked["celex"] and other.get("kind") == linked.get("kind"):
            if linked["date"] and (not other["date"] or linked["date"] < other["date"]):
                other["date"] = linked["date"]
            return
    kept.append(linked)


def write_whole(path, text):
    """Write a file so that it is either the old one or the new one, never half of the new one."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def version_date(celex):
    """The date in a consolidated version's CELEX number: 02024R1689-20260727 -> 2026-07-27."""
    stamp = celex.rsplit("-", 1)[-1]
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"


def only(field_values):
    """The single value of a field Cellar holds once, or None."""
    return min(field_values) if field_values else None


def documents(act):
    """The act and every document in its record."""
    return [act, *([act["proposal"]] if act["proposal"] else []), *act.get("later_proposals", []),
            *act["versions"], *act["changes"], *act["amends"], *act["repeals"]]


def losses(old_acts, new_acts):
    """What the stored data has and the new data lacks: the sign of an empty or cut-short reply from Cellar."""
    new_by_celex = {act["celex"]: act for act in new_acts}
    found = []
    for old in old_acts:
        new = new_by_celex.get(old["celex"])
        if new is None:
            continue  # taken off the ACTS list
        if old["proposal"] and not new["proposal"]:
            found.append(f"{old['short_name']}: the proposal is gone")
        # The act's own fields: a value Cellar held before and holds no more. A flag that changed (in force, then not)
        # is news, not a loss; a flag that is missing is a loss.
        found += [f"{old['short_name']}: {what} is gone"
                  for what, field in (("the act's date", "date"), ("the publication date", "published"),
                                      ("the in-force flag", "in_force"), ("the transposition date", "transposition_date"))
                  if old.get(field) is not None and new[field] is None]
        counts = [(field.replace("_", " "), len(old.get(field, ())), len(new[field]))
                  for field in ("application_dates", "deadlines", "later_proposals", "versions", "changes", "amends", "repeals")]
        counts.append(("languages", len(old["languages"]), len(new["languages"])))
        counts.append(("titles", *(sum(1 for linked in documents(act) if linked["title"]) for act in (old, new))))
        found += [f"{old['short_name']}: {what} went from {before} to {after}"
                  for what, before, after in counts if after < before]
    return found


def other_titles(acts, languages):
    """The titles of the acts and their linked documents in every language but English, which the acts carry."""
    used = {linked["celex"] for act in acts for linked in [act, *documents(act)]}
    titles = {}
    for celex in sorted(used):
        for code, title in languages.get(celex, {}).items():
            if title and code != "en":
                titles.setdefault(code, {})[celex] = title
    return dict(sorted(titles.items()))


def title_losses(old_titles, new_titles, still):
    """Per language, the documents that had a title before and have none now. `still`: the CELEX numbers of the
    documents the new data has; a document that is gone from the data (an act taken off the list) is not a loss.
    Document by document, so that the titles of new documents cannot hide lost ones."""
    found = []
    for code, old in sorted(old_titles.items()):
        gone = sorted(celex for celex in old if celex in still and celex not in new_titles.get(code, ()))
        if gone:
            found.append(f"titles in {code}: {len(gone)} gone ({', '.join(gone[:3])}{', ...' if len(gone) > 3 else ''})")
    return found


def main(arguments=None):
    force = "--force" in (sys.argv[1:] if arguments is None else arguments)
    celex_numbers = [celex for celex, _, _ in ACTS]
    try:
        dates, links = fetch_dates(celex_numbers), fetch_links(celex_numbers)
        languages = fetch_languages(set(celex_numbers) | {row["celex"] for row in links})
    # OSError covers every network failure, also one while the reply is being read (a reset, a timeout).
    except (OSError, http.client.HTTPException, json.JSONDecodeError, CellarError) as error:
        print(f"Cellar could not be read ({error}); {OUT.relative_to(ROOT)} was left as it is.", file=sys.stderr)
        return 1
    if not links or not languages:
        print(f"Cellar returned no {'languages' if links else 'linked documents'}; nothing was written.", file=sys.stderr)
        return 1

    today = datetime.date.today().isoformat()
    acts = []
    for celex, short_name, priority in ACTS:
        own = dates.get(celex)
        if not own:
            print(f"Cellar returned nothing for {celex} ({short_name}); nothing was written.", file=sys.stderr)
            return 1
        act = document(celex, only(own.get(DOCUMENT_DATE)), languages) | {
            "short_name": short_name,
            "priority": priority,
            "type": {"R": "Regulation", "L": "Directive", "D": "Decision"}.get(celex[5], "Act"),
            "published": only(own.get("official-journal-act_date_publication")),
            # None: Cellar gave no flag, which is not the same as "not in force".
            "in_force": only(own["resource_legal_in-force"]) in ("1", "true") if own.get("resource_legal_in-force") else None,
            "application_dates": sorted(own.get(APPLIES_FROM, ())),
            # Cellar also lists the dates on which single provisions ended. The act itself has ended only when
            # "no end" is not among the values; its end is then the last of them.
            "end_of_validity": None if own.get(END_OF_VALIDITY + " open") else max(own.get(END_OF_VALIDITY, ()), default=None),
            "transposition_date": only(own.get(TRANSPOSITION)),
            "deadlines": sorted(own.get("resource_legal_date_deadline", ())),
            "proposal": None, "later_proposals": [], "versions": [], "changes": [], "amends": [], "repeals": [],
        }
        proposals = []
        for row in links:
            if row["watched"] != celex:
                continue
            relation, other = name(row["relation"]), row["celex"]
            if row["direction"] == "out":
                field = POINTS_TO[relation]
                linked = document(other, row.get("date"), languages)
                keep(proposals if field == "proposal" else act[field], linked)
            elif relation == CONSOLIDATES:
                # A consolidated text also 'consolidates' the acts that amended it: keep only the act's own.
                if other.startswith("0" + celex[1:] + "-"):
                    keep(act["versions"], document(other, version_date(other), languages))
            else:
                keep(act["changes"], document(other, row.get("date"), languages) | {"kind": CHANGED_BY[relation]})
        # An act can come from more than one proposal (an original and an amended one). The earliest is "the" proposal,
        # whatever the order of Cellar's rows; a proposal without a date goes last.
        proposals.sort(key=lambda linked: (linked["date"] or "9999", linked["celex"]))
        act["proposal"], act["later_proposals"] = (proposals[0], proposals[1:]) if proposals else (None, [])
        # Kept as Cellar records it, but worth a look: the act applies with retroactive effect, or the date is a slip.
        for early in (when for when in act["application_dates"] if act["date"] and when < act["date"]):
            print(f"Check on EUR-Lex: {short_name} ({celex}) has the application date {early}, "
                  f"before the act's own date {act['date']}.", file=sys.stderr)
        for field in ("versions", "changes", "amends", "repeals"):
            act[field].sort(key=lambda linked: (linked["date"] or "", linked["celex"]))
        acts.append(act)

    try:
        stored = json.loads(OUT.read_text(encoding="utf-8"))["acts"]
        lost = losses(stored, acts)
    except OSError:
        lost = []  # no file yet: nothing to compare with
    except (ValueError, KeyError, TypeError, AttributeError):
        lost = []  # cut off, or of another shape than this script writes: nothing to compare with either
        print(f"{OUT.relative_to(ROOT)} could not be read as stored data; the new data was not compared with it.",
              file=sys.stderr)
    titles = other_titles(acts, languages)
    try:
        still = {linked["celex"] for act in acts for linked in [act, *documents(act)]}
        lost += title_losses(json.loads(TITLES.read_text(encoding="utf-8")), titles, still)
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # no stored titles, or not as this script writes them: nothing to compare with
    if lost and not force:
        print(f"Cellar's reply holds less than {OUT.relative_to(ROOT)}; nothing was written:", file=sys.stderr)
        for line in lost:
            print(f"  {line}", file=sys.stderr)
        print("If Cellar really dropped these, run again with --force.", file=sys.stderr)
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    write_whole(TITLES, json.dumps(titles, ensure_ascii=False, indent=0, sort_keys=True) + "\n")
    write_whole(OUT, json.dumps({"checked_on": today, "source": ENDPOINT, "acts": acts}, ensure_ascii=False, indent=1) + "\n")
    for act in acts:
        print(f"{act['short_name']}: proposal {act['proposal']['celex'] if act['proposal'] else 'none'}"
              f"{' and %d later' % len(act['later_proposals']) if act['later_proposals'] else ''}, "
              f"{len(act['application_dates'])} application dates, {len(act['versions'])} consolidated versions, "
              f"{len(act['changes'])} changes, amends {len(act['amends'])}, repeals {len(act['repeals'])}")
    print(f"Titles in {len(titles)} other languages: {TITLES.relative_to(ROOT)}")
    print(OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
