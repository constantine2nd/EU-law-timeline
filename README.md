# EU law timeline

A timeline of the AI Act (Regulation (EU) 2024/1689) and 26 EU acts around it, among them the Digital Omnibus on AI, the
GDPR, the Product Liability Directive, the Digital Services Act and the Data Act. The full list is the `ACTS` list in
`tools/fetch_ai_acts.py`.

Online: https://eu-law.tesons.dev/ (the page of the `main` branch). Or open `timeline.html` in a browser: it needs no
server and no internet connection, except to follow a link to EUR-Lex.

## What it shows

One act at a time, chosen in the list "Act" above the timeline. The list is ordered by priority (1 to 3). The page
address keeps the choice (`timeline.html#act=32016R0679` opens the GDPR), so a link or a bookmark opens the same act.

The address also keeps what is selected: `#act=32024R1689&mark=2027-12-02` opens the AI Act with the details of that
date, `&mark=32026R1744` those of that document, `&mark=act` the overview of the act. A mark is named by its
document's number, or by its date where it stands for no document, so a link still works after a refresh; two marks of
an act with the same name also carry their kind (`&mark=32009L0138~amendment`). The button "Copy link" in the
details copies the address; on a phone it is "Share" and opens the phone's share sheet.

The act has four rows on a time axis that runs from its first date to its last. On a narrow screen (a phone held
upright) time runs down the page and the four rows are four columns; the axis is then as long as the marks need, and
the arrow button beside the act's name turns the axis round (today on top, or the oldest date on top):

| Row | What |
|---|---|
| Life | The Commission proposal (or proposals), the legislative procedure (dashed line) and the adoption |
| Applies | The dates from which the act applies; for a directive also the transposition deadline. A date still ahead is dashed. For an act with notes (see below), also the dates its text sets and Cellar does not list |
| Versions | The consolidated versions of the text, each valid until the next |
| Changes | Amendments, corrigenda, proposals to amend and repeals, also implicit ones |

Selecting a mark shows its details and a link to EUR-Lex; selecting the act's name shows an overview of the act. A
document that is on the timeline of two acts (the Digital Omnibus on AI is also the AI Act's amendment) has a link in its
details to the other timeline. The table under the timeline lists the same documents.

The overview of an act has a list "What is ahead": the act's dates after today, the nearest first, each with the
days left (in the words of the browser, so with the right plural in every language) and, where the act has notes, what
starts to apply. Selecting a date in it selects its mark. An act with a date ahead says so in the list "Act"
("AI Act · next: 2 Dec 2027"), so a reader sees where something is coming without the acts being put on one
timeline: every act stays on its own. A date the act's text no longer has is not ahead. Cellar's "Other deadlines",
which come without saying what they are for, are not in the list.

The overview also links to the act's calendar file, `timeline-calendar/<CELEX number>.ics`: one whole-day entry for
each date of the row "Applies" and for the end of validity, past ones too, with the note where there is one, in
English. A calendar can open the file or, online, subscribe to its address
(`https://eu-law.tesons.dev/timeline-calendar/32024R1689.ics`); a reader who follows three acts subscribes to three
files. The build writes the files, one for each act that has such a date, and removes the file of an act that left.
**Keep that folder beside `timeline.html`** too.

The details of a mark also say where it comes from in Cellar: the field that holds its date (for an application date,
`resource_legal_date_entry-into-force`) and, for a linked document, the relation that links it to the act (for an
amendment, `resource_legal_amends_resource_legal`). The date of a consolidated version is read from the document's
number, and the details say so. The names are the `SOURCES` of `tools/fetch_ai_acts.py`, the same the queries use. A
date from the act's text names its article instead (see "What applies from when").

"About this page", under the page's title, opens a short help for a new reader: how to read the timeline, where the
data comes from, what is written by hand (the notes and the translations), how the page stays up to date, what it
covers and what it does not do. It is closed when the page opens.

## What applies from when

Cellar lists an act's application dates without saying which provisions start on each. For the AI Act the page says
it: the details of a date in the row "Applies" have a note on what starts to apply, the overview of the act lists all
dates with their notes, and the table shows the note where a document has its title.

The notes are in `tools/provisions.json`, kept by hand: they were read from the act's final articles (for the AI Act,
Article 113 as amended by the Digital Omnibus on AI) in the consolidated version the file names. They are a summary
written for this page, not Cellar's data: they have no legal effect and leave out transitional rules (Article 111 of
the AI Act, for systems already on the market). A refresh does not touch the file.

Where the act's text and Cellar differ, the page shows both and says which is which:

- A date the text sets and Cellar does not list is a mark of its own, a flag drawn as an outline ("Application date
  from the act's text"). For the AI Act these are 27 Jul 2026, 2 Dec 2026, 2 Dec 2027 and 2 Aug 2028.
- A date Cellar lists and the text, as amended, no longer sets (`"replaced": true` in the file) is drawn in grey
  ("Application date no longer in the act"). For the AI Act that is 2 Aug 2027.

To add notes for another act, add an entry under its CELEX number: `source` (the article read), `checked_against`
(the consolidated version it was read in) and one `text` a date. A date inside a text is written as `{2026-12-02}` and
shown the way the language of the page writes dates. Then add each `source` and `text` to the files in `tools/lang`
and run `python3 tools/build_timeline.py`. The build says what is wrong with the notes: an application date of Cellar
without a note, a note without a translation, and, after a refresh, an act that has a consolidated version newer than
the one its notes were checked against, which is the sign to read the final articles again.

## Languages

The page is in the 24 official languages of the EU and in Serbian (Latin script). The list "Language" at the top right
chooses one. The page opens in the language of the address (`timeline.html#act=32016R0679&lang=de`), else in the one
chosen last time, else in the browser's language if the page has it, else in English.

Titles of documents are shown in the language chosen, as Cellar holds them, and the links to EUR-Lex open the document
in that language where it exists in it. All titles in 23 languages are too much for the page itself (about 2.8 MB), so
they are in the folder `timeline-titles`, one file a language, which the page loads when the language is chosen.
**Keep that folder beside `timeline.html`**: without it, and for a document Cellar has no title for in that language
(and for Serbian, which Cellar does not have), the page shows the English title.

English is the page itself. Every other language is one file in `tools/lang`, named after its code in the address
(`de.json`). To add a language, copy one of them, translate it and run `python3 tools/build_timeline.py`. A file has two
parts:

- `language`: its own name for the list (`name`), the code for the page's `lang` attribute (`code`), twelve short
  month names (`months`; numbers where the language writes dates in numbers) and how a date is written (`date`, with
  `{d}`, `{mon}` and `{y}`). `keep_case: true` stops the page from putting a noun in lower case inside a sentence
  (German).
- `texts`: each text of the page under its English text, the names of the acts and the notes on what applies from
  when included. A text that is missing shows in English.

The build checks every file and says what is wrong: a missing act name or note, a value such as `{date}` that the
translation lost, a text the page no longer has. The drawing measures its labels, so a language with longer dates or row names gets
the room it needs.

The translations were written by an AI model from its knowledge of EU terminology and have not been checked by native
speakers or against EUR-Lex. In the notes on what applies from when, the titles of chapters and sections and the form
of the references were taken from the act's official text in each language; Serbian has no official text.

## Refresh the data

```
python3 tools/refresh.py
```

It asks the EU Publications Office (Cellar) for the current data and rebuilds the page. Python 3.9 or later, standard library
only. If Cellar cannot be reached, the data and the page are left as they were.

The same holds when Cellar's reply holds less than the stored data (an act without its proposal, fewer versions, changes,
languages or titles): that is what an empty or cut-short reply looks like, so the script lists what is missing and stops.
If Cellar really dropped the documents, run `python3 tools/refresh.py --force`.

| File | What |
|---|---|
| `tools/fetch_ai_acts.py` | Fetches the metadata from Cellar into `data/ai-acts.json` |
| `tools/build_timeline.py` | Builds `timeline.html` from the data, `tools/timeline.template.html`, `tools/provisions.json` and `tools/lang/*.json` |
| `tools/stamp.py` | Writes when Cellar was last asked into the copy of the page that is published (see "Publishing") |
| `tools/provisions.json` | Kept by hand: which provisions start to apply on which date |
| `data/titles.json` | The documents' titles in the 23 other languages, from the same refresh |
| `timeline-titles/*.js` | Built from it: the titles of one language, loaded by the page when it is chosen |
| `timeline-calendar/*.ics` | Built: the calendar file of one act, which the act's overview links to |
| `tools/lang/*.json` | One file a language: the page's texts and the names of the acts in it |
| `tools/refresh.py` | Both, in that order |
| `tools/changes.py` | What a refresh changed, in words: for the pull request of the weekly refresh |
| `tools/check_links.py` | Asks the Publications Office whether it has the documents the page links to (see "The documents the page links to") |

### Every week, on GitHub

The workflow `.github/workflows/refresh.yml` runs the refresh every Monday morning, and from the button "Run workflow"
on its page under Actions. When something besides the date of the check changed, it opens a pull request from the
branch `refresh` that says what changed (`tools/changes.py`), with the messages of the refresh and the build and the
result of the tests. A week without a change opens nothing. The workflow never pushes to `main` and never uses `--force`:
when Cellar cannot be read or its reply holds less than the stored data, the run fails and nothing is proposed.

A message in the pull request that an act has a newer consolidated version means its notes in `tools/provisions.json`
must be read against that version before the pull request is merged (see "What applies from when").

GitHub switches a scheduled workflow off after 60 days in which the repository did not change; the Actions page then
has a button to switch it on again. The pull request needs the repository setting Actions > General > "Allow GitHub
Actions to create and approve pull requests".

To add or remove an act, change the `ACTS` list in `tools/fetch_ai_acts.py`: its CELEX number, the name for the list
and its priority. Add the act's name to each file in `tools/lang`; the build says so when one is missing. Cellar refuses a long query, so the script asks about 100 documents at a time; a refresh takes about
15 seconds.

### The documents the page links to

```
python3 tools/check_links.py
```

It asks the Publications Office whether it knows the number (the CELEX number) of every document the page links to,
at `https://publications.europa.eu/resource/celex/<number>`, the address the Office keeps for programs: 303 for a
number it has, 404 for one it does not. It lists the documents that were not found or could not be checked (no
reply, or another answer, twice) and says for each act how many it has and how many failed. After five documents in
a row without a clear answer it stops asking and counts the rest as not checked. One request for each
document, half a second apart: about 5 minutes for the 565 of today.

| Option | Which documents |
|---|---|
| none | Every document of every act |
| `--act <CELEX>` | Those of one act; can be given more than once |
| `--new <folder>` | Only the documents that `<folder>/ai-acts.json` does not have; can be combined with `--act` |

A document on the timeline of two acts is asked for once, and a fault names both acts.

On GitHub the weekly refresh checks the new documents and puts the result in its pull request; a document that was
not found fails the run. The workflow `.github/workflows/links.yml` checks every document on Thursdays, and from the
button "Run workflow". It fails when a document is not found or could not be checked, and changes nothing in the
repository.

**EUR-Lex itself is not checked.** EUR-Lex answers a program with a challenge that only a browser passes (status
202 with `x-amzn-waf-action: challenge`): a run that asked it for all 565 links, 10 seconds apart as its `robots.txt`
asks, got that answer for 430 of them and a page for 135, none of them missing. So the check shows that the number
behind each link exists at the source EUR-Lex shows its documents from, not that the page on EUR-Lex opens, nor in
which language. That is for a person to see.

## Publishing

The page says "Checked against Cellar on" with a date. In the repository, and opened from disk, that is the date of
its data: the day of the last change that was merged. The published page knows more: after every run of the weekly
refresh that went well, with a change or without, it is published again with the day of that run written into it
(`tools/stamp.py`, on the published copy only; nothing is committed). It then reads "Checked against Cellar on 14 Dec
2026. The data shown is from 4 Dec 2026.", and while a change the refresh found waits as a pull request, also "A
change found then is waiting for review." A date that stops moving on the published page means the refresh has
stopped running or is failing.

The workflow `.github/workflows/pages.yml` publishes the page with GitHub Pages at https://eu-law.tesons.dev/ whenever
`timeline.html`, `timeline-titles/` or `timeline-calendar/` changes on `main`, so a merged weekly refresh is online a minute later. It
publishes the page (as `index.html`), its titles, the calendar files and `preview.png` only, after running the tests. The address of an act stays the
same in form: `https://eu-law.tesons.dev/#act=32016R0679&lang=de`.

A link to the page shows in a chat or on a network with a title, a description and the picture `preview.png`
(the page's `og:` tags). They are the same for every act and language, because the part of the address after the `#`
is not sent to the server. The picture is made from `tools/preview.html`; the command is in that file.

Set up once: the repository's Pages source is "GitHub Actions" with the custom domain `eu-law.tesons.dev`, and the
domain's DNS (Namecheap) has the CNAME record `eu-law` → `constantine2nd.github.io`. GitHub issues the certificate
itself once the record is there.

## Tests

```
python3 -m unittest discover -s tests
```

Standard library only, and Cellar is never asked: the tests answer the script's queries from rows of their own. They
take under a second. On GitHub they run on every push to `main` and on every pull request
(`.github/workflows/tests.yml`), with Python 3.9 and with the newest Python.

| File | What |
|---|---|
| `tests/test_fetch.py` | What the fetch makes of Cellar's rows, and that a failed, cut-short or smaller reply leaves the stored data as it was |
| `tests/test_build.py` | The faults the build finds in a language file and in the notes, and the page, titles and calendar files it writes |
| `tests/test_refresh.py` | That a failed fetch builds nothing |
| `tests/test_changes.py` | What `tools/changes.py` says about a refresh, and that it says nothing when only the date of the check changed |
| `tests/test_check_links.py` | Which documents are asked for (all, an act's, the new ones) and how far apart, and what counts as not found or not checked; the Publications Office is never asked |
| `tests/test_repository.py` | The repository as committed: the build finds no fault, `timeline.html` and `timeline-titles/` are what the build writes, the data holds the acts of the `ACTS` list |
| `tests/test_check_page.py` | The marks `tools/check_page.py` expects for an act and the faults it finds in what the page drew; Chrome is never started |
| `tests/test_stamp.py` | The date of the last check, written into a copy of the page, and what is refused |

### The page's script

```
python3 tools/check_page.py
```

The page's own script (the drawing, the details, the languages in the browser) is not covered by the tests above.
This check opens the built page in headless Chrome three times (wide in English, narrow in English, wide in German),
chooses every act, selects every mark and compares with the data: the script raises no error, every act is in the
list, an act has as many marks as the data has dates and dated documents for it, every mark has a label and its
details a link to EUR-Lex, the links are those of the data and each is in a language Cellar has the document in, an
act's overview lists the dates the data has after today, the list "Act" names the nearest, and the overview links to
the act's calendar file. It
takes about 3 seconds, needs Chrome or Chromium (`CHROME` names another one) and asks nothing of the internet. On
GitHub it runs with the tests, as the job "page".

It does not look at the picture: a mark at the wrong place on the axis, a colour, or a text that is cut off is still
for a person to see in a browser. `tests/test_check_page.py` tests the check itself, without Chrome.

`test_repository.py` also holds the calendar files in `timeline-calendar/` against what the build writes. It fails
when the template, a language file, the notes or the data was changed without a build:
run `python3 tools/build_timeline.py` and commit the page with the change.

## Limits

- Metadata only: no legal text is stored. The authentic texts are on EUR-Lex.
- Dates and links are as Cellar records them. Cellar lists an act's application dates without saying which provisions start
  on each; that is set out in the act's final articles. The page has notes on it for the AI Act only (see "What applies
  from when"); for the other acts, and wherever a note and the act differ, the act's text on EUR-Lex decides.
- An application date before the act's adoption is kept as Cellar records it, drawn in grey and labelled "Application date
  before adoption"; the refresh prints a line asking to check it on EUR-Lex. Today that is one date, 17 Feb 2022 for the
  Digital Services Act.
- An "implicit repeal" is shown as Cellar records it. It can mean that only some provisions of the act ended; four acts
  that are in force have such marks today (the Unfair Commercial Practices Directive has five).
- A document for which Cellar holds no date cannot be drawn. The page says how many there are and lists them at the end
  of the table.
- Not on the timeline yet: acts adopted on the basis of these acts, court cases, national transposition measures and
  documents that cite them.
