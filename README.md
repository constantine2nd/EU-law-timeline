# EU law timeline

A timeline of the AI Act (Regulation (EU) 2024/1689) and 26 EU acts around it, among them the Digital Omnibus on AI, the
GDPR, the Product Liability Directive, the Digital Services Act and the Data Act. The full list is the `ACTS` list in
`tools/fetch_ai_acts.py`.

Open `timeline.html` in a browser. It needs no server and no internet connection, except to follow a link to EUR-Lex.

## What it shows

One act at a time, chosen in the list "Act" above the timeline. The list is ordered by priority (1 to 3). The page
address keeps the choice (`timeline.html#act=32016R0679` opens the GDPR), so a link or a bookmark opens the same act.

The act has four rows on a time axis that runs from its first date to its last. On a narrow screen (a phone held
upright) time runs down the page and the four rows are four columns; the axis is then as long as the marks need, and
the arrow button beside the act's name turns the axis round (today on top, or the oldest date on top):

| Row | What |
|---|---|
| Life | The Commission proposal (or proposals), the legislative procedure (dashed line) and the adoption |
| Applies | The dates from which the act applies; for a directive also the transposition deadline. A date still ahead is dashed |
| Versions | The consolidated versions of the text, each valid until the next |
| Changes | Amendments, corrigenda, proposals to amend and repeals, also implicit ones |

Selecting a mark shows its details and a link to EUR-Lex; selecting the act's name shows an overview of the act. A
document that is on the timeline of two acts (the Digital Omnibus on AI is also the AI Act's amendment) has a link in its
details to the other timeline. The table under the timeline lists the same documents.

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
- `texts`: each text of the page under its English text, the names of the acts included. A text that is missing shows
  in English.

The build checks every file and says what is wrong: a missing act name, a value such as `{date}` that the translation
lost, a text the page no longer has. The drawing measures its labels, so a language with longer dates or row names gets
the room it needs.

The translations were written by an AI model from its knowledge of EU terminology and have not been checked by native
speakers or against EUR-Lex.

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
| `tools/build_timeline.py` | Builds `timeline.html` from the data, `tools/timeline.template.html` and `tools/lang/*.json` |
| `data/titles.json` | The documents' titles in the 23 other languages, from the same refresh |
| `timeline-titles/*.js` | Built from it: the titles of one language, loaded by the page when it is chosen |
| `tools/lang/*.json` | One file a language: the page's texts and the names of the acts in it |
| `tools/refresh.py` | Both, in that order |

To add or remove an act, change the `ACTS` list in `tools/fetch_ai_acts.py`: its CELEX number, the name for the list
and its priority. Add the act's name to each file in `tools/lang`; the build says so when one is missing. Cellar refuses a long query, so the script asks about 100 documents at a time; a refresh takes about
15 seconds.

## Limits

- Metadata only: no legal text is stored. The authentic texts are on EUR-Lex.
- Dates and links are as Cellar records them. Cellar lists an act's application dates without saying which provisions start
  on each; that is set out in the act's final articles.
- An application date before the act's adoption is kept as Cellar records it, drawn in grey and labelled "Application date
  before adoption"; the refresh prints a line asking to check it on EUR-Lex. Today that is one date, 17 Feb 2022 for the
  Digital Services Act.
- An "implicit repeal" is shown as Cellar records it. It can mean that only some provisions of the act ended; four acts
  that are in force have such marks today (the Unfair Commercial Practices Directive has five).
- A document for which Cellar holds no date cannot be drawn. The page says how many there are and lists them at the end
  of the table.
- Not on the timeline yet: acts adopted on the basis of these acts, court cases, national transposition measures and
  documents that cite them.
