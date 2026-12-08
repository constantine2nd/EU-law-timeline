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
# Headless Chrome lays a page out at 500 px or more, whatever the window size says, and cuts the picture to the size
# asked for: a page asked for at 420 px would be drawn for 500 px with its right edge cut off. So a narrower page is
# shown in a frame of that width, in a window that is wide enough; the picture is then cut to the frame.
target="$name.html#$address" window=$width
if [ "$width" -lt 500 ]; then
  printf '<!doctype html><body style="margin:0"><iframe src="%s" style="width:%spx;height:%spx;border:0;display:block"></iframe>' \
    "$name.html#$address" "$width" "$height" > "$folder/page/$name.frame.html"
  target="$name.frame.html" window=500
fi
google-chrome --headless=new --disable-gpu --hide-scrollbars --no-first-run --user-data-dir="$folder/chrome-profile" \
  --window-size="$window,$height" --virtual-time-budget=5000 --screenshot="$folder/$name.full.png" \
  "file://$(cd "$folder" && pwd)/page/$target" >/dev/null 2>&1
python3 - "$folder/$name.full.png" "$folder/$name.png" "$width" <<'P'
import struct, sys, zlib
# Cut the picture to the width asked for: standard library only, for the 8-bit RGB or RGBA pictures Chrome writes.
source, out, width = sys.argv[1], sys.argv[2], int(sys.argv[3])
data = open(source, "rb").read()
chunks, at = [], 8
while at < len(data):
    size, kind = struct.unpack(">I4s", data[at:at + 8])
    chunks.append((kind, data[at + 8:at + 8 + size]))
    at += 12 + size
full, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
if full <= width:
    open(out, "wb").write(data)
    sys.exit()
assert depth == 8 and colour in (2, 6) and not interlace, "a picture this script cannot cut"
size = 4 if colour == 6 else 3
raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
stride, before, rows = full * size, bytearray(full * size), []
for line in range(height):
    kind, row = raw[line * (stride + 1)], bytearray(raw[line * (stride + 1) + 1:(line + 1) * (stride + 1)])
    for i in range(stride):   # undo the PNG filter of the line
        left, up, corner = (row[i - size] if i >= size else 0), before[i], (before[i - size] if i >= size else 0)
        if kind == 1: row[i] = (row[i] + left) & 255
        elif kind == 2: row[i] = (row[i] + up) & 255
        elif kind == 3: row[i] = (row[i] + (left + up) // 2) & 255
        elif kind == 4:
            p = left + up - corner
            a, b, c = abs(p - left), abs(p - up), abs(p - corner)
            row[i] = (row[i] + (left if a <= b and a <= c else up if b <= c else corner)) & 255
    rows.append(b"\0" + bytes(row[:width * size]))
    before = row
def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
open(out, "wb").write(data[:8] + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0))
                      + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
P
rm -f "$folder/$name.full.png"
echo "$folder/$name.png"
