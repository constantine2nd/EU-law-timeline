#!/usr/bin/env python3
"""Open the built page in headless Chrome and check what its script draws against the data.

    python3 tools/check_page.py

The page's own script has no tests in tests/: this is the check for it. It opens timeline.html three times (wide in
English, narrow in English, wide in German), chooses every act in the list "Act", selects every mark and compares
with data/ai-acts.json and tools/provisions.json:

- the script raises no error;
- every act of the data is in the list, and no other;
- an act has as many marks as the data has dates and dated documents for it;
- every mark has a label (it is a button) and its details have a link to EUR-Lex;
- the links are those of the data, each in a language Cellar has the document in;
- an act's overview lists as many dates ahead as the data has after today, the list "Act" names the nearest of
  them, and the overview links to the act's calendar file where the build wrote one;
- the wide page draws time across and the narrow one down.

Prints one line when all is well, else one line a fault. Exit code 0: no fault. 1: a fault. 2: no Chrome was found
(set CHROME to its path; CHROME_FLAGS adds flags, such as --no-sandbox where Chrome's sandbox cannot start).
Standard library only; needs Chrome or Chromium. Nothing is asked of the internet.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_timeline  # noqa: E402
import datetime  # noqa: E402

BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
NARROW = 560  # as in the page: the drawing's box under this width draws time down the page
# (name, window width, language). Headless Chrome lays a page out at 500 px or more: that is narrow enough.
RUNS = (("wide, English", 1400, "en"), ("narrow, English", 500, "en"), ("wide, German", 1400, "de"))
LANGUAGE = re.compile(r"/legal-content/([A-Za-z]{2})/")

# Runs before the page's script, so an error in it is kept.
BEFORE = """<script>window.pageCheckFaults = [];
window.onerror = function (message, source, line) { window.pageCheckFaults.push(String(message) + " (line " + line + ")"); };</script>"""
# Runs after it: every act, every mark.
AFTER = """<script>window.addEventListener("load", function () { setTimeout(function () {
  var out = { faults: window.pageCheckFaults, acts: {}, order: [] };
  try {
    var list = document.getElementById("act");
    out.width = document.getElementById("scroll").clientWidth;
    out.order = [].map.call(list.querySelectorAll("option"), function (option) { return option.value; });
    out.order.forEach(function (celex) {
      var found = { marks: 0, unlabelled: 0, unlinked: 0, links: [] };
      out.acts[celex] = found;
      try {
        list.value = celex;
        list.dispatchEvent(new Event("change", { bubbles: true }));
        var keys = [].map.call(document.querySelectorAll("#chart g.mark"), function (mark) { return mark.getAttribute("data-key"); });
        found.marks = keys.length;
        keys.forEach(function (key) {
          var mark = [].filter.call(document.querySelectorAll("#chart g.mark"), function (node) { return node.getAttribute("data-key") === key; })[0];
          if (!mark.getAttribute("aria-label")) found.unlabelled++;
          mark.dispatchEvent(new MouseEvent("click", { bubbles: true }));
          var link = document.querySelector('#panel a[href*="eur-lex.europa.eu"]');
          if (link) found.links.push(link.getAttribute("href")); else found.unlinked++;
        });
        // the overview of the act: what is ahead, and its calendar file
        document.querySelector("#chart g.actname").dispatchEvent(new MouseEvent("click", { bubbles: true }));
        found.ahead = document.querySelectorAll("#panel ul.ahead > li").length;
        var calendar = document.querySelector("#panel a.calendar");
        found.calendar = calendar ? calendar.getAttribute("href") : null;
        var entry = [].filter.call(list.querySelectorAll("option"), function (option) { return option.value === celex; })[0];
        found.entry = entry.textContent;
      } catch (error) { out.faults.push(celex + ": " + error); }
    });
  } catch (error) { out.faults.push(String(error)); }
  var result = document.createElement("pre");
  result.id = "page-check";
  result.textContent = JSON.stringify(out);
  document.body.appendChild(result);
}, 600); });</script>"""


def neutral(url):
    """A link to EUR-Lex without its language, and the language: the page puts its own language into a link."""
    found = LANGUAGE.search(url)
    return LANGUAGE.sub("/legal-content/XX/", url), (found.group(1).lower() if found else None)


def expected(act):
    """The marks the page must draw for an act: for each the link of its details and the languages the link can be
    in, as (link without its language, languages). The same rules as the page's script, written a second time."""
    own = (neutral(act["url"])[0], act.get("languages") or [])

    def of(document):
        return neutral(document["url"])[0], document.get("languages") or []
    marks = [of(proposal) for proposal in [act.get("proposal"), *act.get("later_proposals", [])] if proposal and proposal.get("date")]
    if act.get("date"):
        marks.append(own)
    notes = (act.get("provisions") or {}).get("dates", {})
    dates = set(act.get("application_dates", [])) | set(notes)
    marks += [own] * (len(dates) + bool(act.get("transposition_date")) + bool(act.get("end_of_validity")))
    marks += [of(version) for version in act.get("versions", [])]
    marks += [of(change) for change in act.get("changes", []) if change.get("date")]
    return marks


def ahead(act, today):
    """The dates of an act's marks after today, the nearest first, without the ones its text no longer has."""
    dates = [date for date, kind in build_timeline.applies(act) if kind != "replaced"]
    dates += [document["date"] for document in [act.get("proposal"), *act.get("later_proposals", []),
                                                *act.get("versions", []), *act.get("changes", [])]
              if document and document.get("date")]
    if act.get("date"):
        dates.append(act["date"])
    return sorted(date for date in dates if date > today)


def compare(data, got, run, today=None):
    """What one run of the page shows that the data does not say, as a list of sentences."""
    name, width, _ = run
    # as the page: its today is never before the day of its data (the clock here may be behind the refresh's)
    today = max(today or datetime.date.today().isoformat(), data["checked_on"])
    faults = [f"{name}: the script failed: {fault}" for fault in got.get("faults", [])]
    acts = {act["celex"]: act for act in data["acts"]}
    if got.get("order") != list(acts):
        faults.append(f"{name}: the list \"Act\" has {len(got.get('order', []))} acts, the data {len(acts)}, or in another order")
    # the page draws time down where its box has less than NARROW px: each run must be on its side of that
    if ((got.get("width") or 0) < NARROW) is not (width < NARROW):
        faults.append(f"{name}: the drawing's box is {got.get('width')} px wide in a window of {width} px, "
                      f"so time does not run {'down' if width < NARROW else 'across'} the page as this run needs")
    for celex, found in got.get("acts", {}).items():
        act = acts.get(celex)
        if act is None:
            continue
        who, marks = f"{name}: {act['short_name']} ({celex})", expected(act)
        if found["marks"] != len(marks):
            faults.append(f"{who}: {found['marks']} marks drawn, the data has {len(marks)}")
        if found["unlabelled"]:
            faults.append(f"{who}: {found['unlabelled']} marks without a label")
        if found["unlinked"]:
            faults.append(f"{who}: the details of {found['unlinked']} marks have no link to EUR-Lex")
        coming = ahead(act, today)
        if found.get("ahead") != len(coming):
            faults.append(f"{who}: the overview lists {found.get('ahead')} dates ahead, the data has {len(coming)}")
        # the nearest date is in the entry of the list "Act" with its year; an act with none has only its name there
        if coming and coming[0][:4] not in found.get("entry", "").split("·", 1)[-1]:
            faults.append(f"{who}: its entry in the list \"Act\" does not name the next date, {coming[0]}")
        if not coming and "·" in found.get("entry", ""):
            faults.append(f"{who}: its entry in the list \"Act\" names a next date, and the data has none")
        wanted = f"{build_timeline.CALENDARS_OUT.name}/{celex}.ics" if celex in data.get("calendars", []) else None
        if found.get("calendar") != wanted:
            faults.append(f"{who}: the overview links to the calendar file {found.get('calendar')}, not to {wanted}")
        links, languages = [neutral(link) for link in found["links"]], {}
        for link, known in marks:
            languages.setdefault(link, set()).update(known)
        if sorted(link for link, _ in links) != sorted(link for link, _ in marks) and not found["unlinked"]:
            faults.append(f"{who}: the links in the details are not those of the data")
        for link, language in links:
            if link in languages and languages[link] and language not in languages[link]:
                faults.append(f"{who}: a link in a language the document is not in ({language}): {link}")
    return faults


def prepared(page):
    """The page with the two scripts of the check in it."""
    if "<head>" not in page or "</body>" not in page:
        raise ValueError("not the page: no <head> or no </body>")
    return page.replace("<head>", "<head>" + BEFORE, 1).replace("</body>", AFTER + "</body>")


def result(dom):
    """What the check's script wrote into the page, from Chrome's dump of it."""
    found = re.search(r'<pre id="page-check">(.*?)</pre>', dom, re.DOTALL)
    if not found:
        return {"faults": ["the page did not finish: no result of the check in it"], "acts": {}, "order": []}
    text = found.group(1)
    for entity, character in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&amp;", "&")):
        text = text.replace(entity, character)
    return json.loads(text)


def browser():
    named = os.environ.get("CHROME")
    return named or next((path for path in map(shutil.which, BROWSERS) if path), None)


def show(chrome, folder, width, language):
    """Chrome's dump of the prepared page at a window width, in a language."""
    address = (folder / "page.html").as_uri() + "#lang=" + language
    done = subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={folder / 'profile'}",
         f"--window-size={width},900", "--virtual-time-budget=20000", *os.environ.get("CHROME_FLAGS", "").split(),
         "--dump-dom", address],
        capture_output=True, text=True, timeout=300)
    return done.stdout


def main():
    chrome = browser()
    if not chrome:
        print("No Chrome or Chromium was found; set CHROME to its path. The page was not checked.", file=sys.stderr)
        return 2
    data = json.loads(build_timeline.DATA.read_text(encoding="utf-8"))
    build_timeline.add_provisions(data)
    # the acts that have a calendar file beside the page, as the build tells the page
    data["calendars"] = sorted(path.stem for path in build_timeline.CALENDARS_OUT.glob("*.ics"))
    due = {act["celex"] for act in data["acts"] if build_timeline.calendar(act, data["checked_on"])}
    faults = [f"{build_timeline.CALENDARS_OUT.name}/{celex}.ics is missing, or is the file of an act without a date for it"
              for celex in sorted(set(data["calendars"]) ^ due)]
    marks = sum(len(expected(act)) for act in data["acts"])
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        (folder / "page.html").write_text(prepared(build_timeline.OUT.read_text(encoding="utf-8")), encoding="utf-8")
        # the titles of a language are files beside the page
        shutil.copytree(build_timeline.TITLES_OUT, folder / build_timeline.TITLES_OUT.name)
        today = datetime.date.today().isoformat()  # once: a check that runs over midnight compares with one day
        for run in RUNS:
            faults += compare(data, result(show(chrome, folder, run[1], run[2])), run, today)
    if faults:
        print("\n".join(faults), file=sys.stderr)
        return 1
    print(f"{build_timeline.OUT.name}: {len(data['acts'])} acts and {marks} marks, drawn {len(RUNS)} times "
          f"({'; '.join(run[0] for run in RUNS)}): no fault.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
