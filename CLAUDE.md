# EU law timeline

One static page, `timeline.html`, built from Cellar metadata. The README describes what it shows, the files and the
limits; read it before changing anything.

## Commands

- Build the page: `python3 tools/build_timeline.py`. It must print only `timeline.html`; every other line names a
  fault in a language file or in the notes.
- Fetch new data and build: `python3 tools/refresh.py` (about 15 seconds, asks Cellar). Never add `--force` unless
  the user asks: the script stops when Cellar's reply holds less than the stored data, and that is on purpose.
- Test: `python3 -m unittest discover -s tests` (under a second, never asks Cellar). Run it before reporting a
  change as done. `tests/test_repository.py` fails when the committed page is not what the build writes: build, do
  not edit the test. A change to `tools/*.py` comes with a test for it.
- On GitHub (`constantine2nd/EU-law-timeline`, public) the tests run on every pull request, and a weekly workflow
  proposes a refresh as a pull request from the branch `refresh` when Cellar's data changed. Never push to that
  branch by hand: the workflow replaces it.
- The page of `main` is public at https://eu-law.tesons.dev/ (GitHub Pages, `.github/workflows/pages.yml`): a merge
  that changes `timeline.html`, `timeline-titles/` or `timeline-calendar/` is published by itself. Merging is publishing.
- The page's own script is checked by `python3 tools/check_page.py` (about 3 seconds, needs Chrome): it must print one
  line that ends in "no fault". Run it after every build that changed the template or the data. It does not look at
  the picture, so also check a change to the page in a browser, at a wide width and at a phone's (420 px; time runs down the page where the drawing has less than 560 px), in
  English and one other language. `.claude/skills/timeline-provision-notes/scripts/screenshot.sh` takes the pictures.

## Rules

- `timeline.html`, `timeline-titles/*.js` and `timeline-calendar/*.ics` are built. Change `tools/timeline.template.html`, `tools/lang/*.json`,
  `tools/provisions.json` or the fetch script, then build. Both the source and the built page are committed.
- `data/*.json` comes from Cellar, through the refresh only. Never edit it by hand, and never "correct" a date in it:
  the page shows Cellar's data as Cellar records it and says where it looks wrong.
- English is the page itself. Every text is looked up in `tools/lang/<code>.json` under its English text, so
  changing an English sentence in the template or in `tools/provisions.json` means changing its key in all 24
  language files, or the page falls back to English there. Prefer a new text over rewording an old one.
- A new text of the page needs a translation in all 24 files. Say in your report that they are AI translations, as
  the README does.
- Standard library only, Python 3.9. The page loads nothing from the internet and must open from disk
  (`file://`), which is why titles are script files and not JSON.
- The page is one self-contained file without a framework, written in ES5 style (`var`, `function`). Keep it so.
- Accessibility is part of the page: every mark is a button with a label, the details panel is announced, colours
  reach 3:1 and each kind of mark has its own shape. A new kind of mark needs a label, a shape and a legend entry.
- Legal content (which provisions apply from when) is written from the act's text, not from memory: use the skill
  `timeline-provision-notes`.
