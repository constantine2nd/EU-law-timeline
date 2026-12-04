---
name: timeline-provision-notes
description: Add or update the notes on which provisions of an act start to apply on which date (tools/provisions.json) - reads the act's final articles in its latest consolidated version from Cellar, writes the notes, translates them into every language of the page with the official chapter titles, rebuilds and checks the page in a browser. Use when the user asks for provision notes for an act ("add notes for the GDPR", "what applies from when for the Data Act"), or when the build says an act has a newer consolidated version than its notes were checked against.
---

# Provision notes for an act

Cellar lists an act's application dates without saying what starts on each. `tools/provisions.json` says it, by hand,
for the acts that have an entry. This skill adds or updates one entry. The README's section "What applies from when"
describes the file and what the page does with it; read it first.

`$S` below is a folder outside the repository: the session's scratchpad. `$K` is this skill's `scripts` folder.
Run everything from the repository's root.

## 1. Read the act

1. Find the act in `data/ai-acts.json`: its CELEX number, its `application_dates`, and the last entry of `versions`
   (the latest consolidated version). An act without a consolidated version is read in its own text (`3…`).
2. `python3 $K/fetch_text.py <celex of the version> $S/dl` writes the English text and prints where the last articles
   are. The final article is usually "Entry into force and application"; a directive also has "Transposition".
3. Read that article in full, and every provision it names. Where the act was amended, also download the original
   act (`3…`) and compare the two final articles: a difference is a date Cellar may still list, or not list yet.
   In a consolidated version, `▼M1` marks text an amending act put in and `▼B` the original text.

## 2. Write the entry

One entry under the act's CELEX number: `source`, `checked_against` (the version read) and `dates`.

- **Only what the article says.** A note names the chapters, sections and articles the final article names, with
  their official titles in brackets, in lower case. No examples from memory, no interpretation, no advice.
- One note for every application date Cellar lists, the entry into force included (the build asks for it).
- A date the text sets and Cellar does not list gets a note too: the page draws it as a mark of its own.
- A date Cellar lists and the amended text no longer sets gets `"replaced": true` and a note on what it was for and
  what replaced it.
- A date inside a text is written `{2026-12-02}`: the page shows it in the language's own format.
- "Not yet: …" names what the article excepts from a date.
- Transitional rules (for products already on the market, say) stay out: the page says so under every note.
- Deadlines (`deadlines` in the data: reports, reviews, dates for the Commission) are not application dates and get
  no note.

- Put an "except …" at the very end of a list: "Chapter IX except Article 78, Article 6(5) and Article 101" reads
  as three exceptions. All four translation agents stumbled on that sentence in the first run.

Show the user the English notes, beside the article's text, before translating: a change to an English text
afterwards means translating it again in 24 languages.

## 3. Translate

Every `source` and `text` is a text of the page: each file in `tools/lang` holds its translation under the English
text. A missing one shows in English.

1. `python3 $K/texts.py missing $S/tr` writes `$S/tr/en.json`, the list of texts to translate. A new text of the page
   itself (a label added to the template) is not in it: add it to the list by hand.
2. Translate into all 24 languages, `$S/tr/<code>.json` each (English text → translation). Four agents in parallel,
   six languages each, is what worked. Each needs to be told:
   - to read `tools/lang/<code>.json` first and keep its terms and tone;
   - to take the titles of chapters, sections and articles from the official text in the language
     (`python3 $K/fetch_text.py <celex> $S/dl/<code> --lang <three-letter code>`), not from memory;
   - to write references the way the official text of the final article does in that language: letters of points,
     "paragraph", "first subparagraph", the order of the parts;
   - to keep `{…}` values as they are, and to build the sentence so that a bare short date ("2 Dec 2026") is
     grammatical where `{2026-12-02}` stands, with no case ending and no double full stop;
   - that the date formats of hr, hu and sr end in a full stop, so a sentence must not end with the bare date and
     a full stop of its own;
   - that the official texts have slips (in the first run: Maltese "Articles 102 and 110" for "102 to 110", an
     Irish point without its exception, a Dutch article title with "systems" for "models"): a title is copied as
     the official text has it, but what applies from when follows the English note, and the report names the slip;
   - that the official title of another act named in a note (a directive, say) is in the footnotes of the
     amending act in that language;
   - that Serbian (`sr`) has no official text: Latin script, ekavian, the terms of `tools/lang/sr.json`;
   - not to edit the repository.
   The three-letter codes: bg bul, cs ces, da dan, de deu, el ell, es spa, et est, fi fin, fr fra, ga gle, hr hrv,
   hu hun, it ita, lt lit, lv lav, mt mlt, nl nld, pl pol, pt por, ro ron, sk slk, sl slv, sv swe.
3. `python3 $K/texts.py merge $S/tr` checks the files; with `--write` it puts them into `tools/lang`.
4. Read a few translations yourself against the official text, at least the references with letters in Bulgarian and
   Greek, before telling the user they are in.

## 4. Build and check

1. `python3 tools/build_timeline.py` must print only `timeline.html`. Every other line names a fault: fix it.
2. Look at the page, in English and in two other languages, one of them with long words (German, Finnish):
   - `$K/screenshot.sh $S/shots wide 1500 1250 "act=<celex>" "<a date with a note>"`: the mark's details;
   - `… overview 1500 1600 "act=<celex>" act`: the act's overview with all notes;
   - `… phone 420 1500 "act=<celex>"`: the phone layout;
   - `… de 1500 1250 "act=<celex>&lang=de" "<the date as German writes it>"`.
   Check that every new date is drawn, that an outline flag is a date from the text and a grey one a replaced date,
   and that no label runs over another more than before.
3. Update the README where it names the acts that have notes and their dates.

## Rules

- `timeline.html` is built: change `tools/timeline.template.html` or the data, never the page.
- `data/` is Cellar's: a note never changes a date there. Where the text and Cellar differ, the page shows both.
- The notes are a summary with no legal effect, and the README and the page say so. Do not weaken that wording.
- Do not commit: the user does.
