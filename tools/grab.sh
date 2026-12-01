#!/bin/sh
# Chat-made stills (Gemini in the browser) land in your Downloads folder under random names. This waits for the NEXT
# new image there, saves it as OUT.png, and, for a colour-coded scene, scores it against its three.js frame right away.
#
#   tools/grab.sh OUT.png                              wait (60 s) for a new download, save it as OUT.png
#   tools/grab.sh OUT.png REF.png SPEC.json FRAME      … and run tools/frame-match.py REF.png OUT.png --spec SPEC.json --frame FRAME
#
# Start it, then click download in the chat. DOWNLOADS=/some/dir overrides ~/Downloads. Remembers the last file it
# took (in OUT's folder, .last-download), so the same download is never taken twice.
set -e
[ -n "$1" ] || { echo "usage: tools/grab.sh OUT.png [REF.png SPEC.json FRAME]"; exit 1; }
here=$(cd "$(dirname "$0")" && pwd); out=$1; dir=$(dirname "$out"); mkdir -p "$dir"; dl=${DOWNLOADS:-$HOME/Downloads}
last=$(cat "$dir/.last-download" 2>/dev/null || true); newest() { ls -t "$dl"/*.png "$dl"/*.jpg "$dl"/*.jpeg "$dl"/*.webp 2>/dev/null | head -1; }
[ -n "$last" ] || last=$(newest)
for i in $(seq 1 60); do f=$(newest); [ -n "$f" ] && [ "$f" != "$last" ] && break; sleep 1; done
{ [ -z "$f" ] || [ "$f" = "$last" ]; } && { echo "no new image in $dl within 60 s"; exit 1; }
sleep 1; echo "$f" > "$dir/.last-download"
uv run -q --with pillow python -c "import sys; from PIL import Image; Image.open(sys.argv[1]).convert('RGB').save(sys.argv[2])" "$f" "$out"
echo "saved $out (from $(basename "$f"))"
[ -n "$4" ] && uv run -q "$here/frame-match.py" "$2" "$out" --spec "$3" --frame "$4" --overlay "${out%.*}-overlay.jpg" | tail -14
exit 0
