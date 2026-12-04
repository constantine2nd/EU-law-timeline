#!/usr/bin/env python3
"""The notes' texts that the languages still lack, and their translations back into tools/lang.

    python3 texts.py missing <folder>        writes <folder>/en.json: a list of the English texts (each source and
                                             note of tools/provisions.json) that at least one language lacks, and
                                             prints which language lacks how many
    python3 texts.py merge <folder>          checks <folder>/<code>.json (English text -> translation) for every
                                             language and prints what is wrong; changes nothing
    python3 texts.py merge <folder> --write  the same, and puts the translations of the files without a fault into
                                             tools/lang/<code>.json

Run from the repository's root. <folder> is outside the repository (the session's scratchpad). A text of the page
itself (a new label in tools/timeline.template.html) is not found by "missing": add it to en.json by hand.
"""
import json
import pathlib
import re
import sys

LANGUAGES = pathlib.Path("tools/lang")
PROVISIONS = pathlib.Path("tools/provisions.json")
VALUE = re.compile(r"\{[\w-]+\}")


def note_texts():
    texts = []
    for of_act in json.loads(PROVISIONS.read_text(encoding="utf-8"))["acts"].values():
        texts.append(of_act["source"])
        texts.extend(note["text"] for note in of_act["dates"])
    return list(dict.fromkeys(texts))


def missing(folder):
    wanted, lacking = note_texts(), {}
    for path in sorted(LANGUAGES.glob("*.json")):
        have = json.loads(path.read_text(encoding="utf-8"))["texts"]
        lacking[path.stem] = [text for text in wanted if text not in have]
        if lacking[path.stem]:
            print(f"{path.stem}: {len(lacking[path.stem])} of {len(wanted)}")
    todo = [text for text in wanted if any(text in texts for texts in lacking.values())]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "en.json").write_text(json.dumps(todo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(todo)} texts to translate, in {folder / 'en.json'}")


def merge(folder, write):
    english = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    for path in sorted(LANGUAGES.glob("*.json")):
        source = folder / path.name
        if not source.exists():
            print(f"{path.stem}: no file")
            continue
        try:
            translated = json.loads(source.read_text(encoding="utf-8"))
        except ValueError as error:
            print(f"{path.stem}: not JSON ({error})")
            continue
        faults = [f"not asked for: {key[:40]!r}" for key in translated if key not in english]
        for key in english:
            value = translated.get(key)
            if not isinstance(value, str) or not value.strip():
                faults.append(f"no translation of {key[:40]!r}")
            elif sorted(VALUE.findall(value)) != sorted(VALUE.findall(key)):
                faults.append(f"the values in braces differ in {key[:40]!r}")
        if faults:
            print(f"{path.stem}: " + "; ".join(faults))
            continue
        print(f"{path.stem}: ok")
        if write:
            language = json.loads(path.read_text(encoding="utf-8"))
            for key in english:
                language["texts"][key] = translated[key]
            # the format the files are kept in: one space of indent, real characters
            path.write_text(json.dumps(language, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("missing", "merge"):
        sys.exit(__doc__)
    if sys.argv[1] == "missing":
        missing(pathlib.Path(sys.argv[2]))
    else:
        merge(pathlib.Path(sys.argv[2]), "--write" in sys.argv[3:])
