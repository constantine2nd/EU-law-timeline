#!/bin/bash
# A screenshot of the built page in headless Chrome, after an optional click.
#
#   screenshot.sh <folder> <name> <width> <height> <address part> [<text of a mark> | act]
#
# <folder>: outside the repository (the session's scratchpad); the picture is <folder>/<name>.png.
# <address part>: what follows the # in the address, e.g. "act=32024R1689&lang=de".
# Last argument: "act" selects the act's name (its overview); any other text selects the first mark whose
# description contains it, e.g. "2 Dec 2027" (the date as the page's language writes it). Without it nothing is selected.
# Run from the repository's root, after python3 tools/build_timeline.py. A width of 420 gives the phone layout (the drawing's box under 560 px).
set -eu
folder=$1 name=$2 width=$3 height=$4 address=$5 select=${6:-}
mkdir -p "$folder/page"
rm -rf "$folder/page/timeline-titles"
cp -r timeline-titles "$folder/page/"
python3 - timeline.html "$folder/page/$name.html" "$select" <<'P'
import json, sys
page, select = open(sys.argv[1], encoding="utf-8").read(), sys.argv[3]
click = ""
if select == "act":
    click = 'document.querySelector("g.actname").dispatchEvent(new MouseEvent("click", { bubbles: true }));'
elif select:
    click = ('var mark = [].filter.call(document.querySelectorAll("g.mark"), function (node) { return node.getAttribute("aria-label").indexOf('
             + json.dumps(select) + ') >= 0; })[0]; mark.dispatchEvent(new MouseEvent("click", { bubbles: true }));')
# an error shows in red at the top of the picture
script = ("<script>function fault(text) { document.body.insertAdjacentHTML('afterbegin', '<pre style=\"color:red;font-size:20px\">' + text + '</pre>'); }"
          "window.onerror = fault; window.addEventListener('load', function () { setTimeout(function () { try { " + click +
          " } catch (error) { fault('select: ' + error); } }, 400); });</script>")
open(sys.argv[2], "w", encoding="utf-8").write(page.replace("</body>", script + "</body>"))
P
google-chrome --headless=new --disable-gpu --hide-scrollbars --no-first-run --user-data-dir="$folder/chrome-profile" \
  --window-size="$width,$height" --virtual-time-budget=5000 --screenshot="$folder/$name.png" \
  "file://$(cd "$folder" && pwd)/page/$name.html#$address" >/dev/null 2>&1
echo "$folder/$name.png"
