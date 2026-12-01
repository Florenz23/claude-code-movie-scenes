#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""Contact sheets of EVERY frame, numbered, with the time and the cuts marked.

  uv run tools/pair-sheets.py REF_DIR RENDER_DIR OUT_DIR [--cuts 0,14,89,…] [--fps 24] [--range 0 239] [--ref-first 0]
        pairs: reference on top, render below, 24 pairs per sheet. This is what the validating agent reads.
  uv run tools/pair-sheets.py REF_DIR - OUT_DIR [--cuts …]
        the reference alone, bigger, 20 frames per sheet: for reading the clip before anything is built.

Both folders hold NNNN.png named by frame number (tools/fetch-clip.py and render.mjs write them that way; --ref-first 1
if the reference starts at 0001.png). Read left to right, top to bottom.
"""
import os, argparse
from PIL import Image, ImageDraw, ImageFont
ap = argparse.ArgumentParser(); ap.add_argument('ref'); ap.add_argument('render'); ap.add_argument('out')
ap.add_argument('--range', type=int, nargs=2); ap.add_argument('--fps', type=float, default=24); ap.add_argument('--ref-first', type=int, default=0); ap.add_argument('--cuts', default='')
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); F = ImageFont.load_default(size=16)
have = sorted(int(f[:4]) for f in os.listdir(a.ref) if f[:4].isdigit() and f.endswith('.png'))
if not have: raise SystemExit(f'no NNNN.png frames in {a.ref}')
solo = a.render == '-' or not os.path.isdir(a.render)
lo, hi = a.range or (0, have[-1] - a.ref_first); cuts = {int(c) for c in a.cuts.split(',') if c}
w0, h0 = Image.open(f'{a.ref}/{have[0]:04d}.png').size; TW, C, R = (480, 4, 5) if solo else (320, 6, 4); TH = round(TW * h0 / w0)
CH = (TH if solo else 2 * TH) + 30; frames = list(range(lo, hi + 1))
for s in range(0, len(frames), C * R):
    W = Image.new('RGB', (C * (TW + 6), R * CH), (0, 0, 0)); d = ImageDraw.Draw(W)
    for k, f in enumerate(frames[s:s + C * R]):
        x, y = (k % C) * (TW + 6), (k // C) * CH
        for p, dy in [(f'{a.ref}/{f + a.ref_first:04d}.png', 22)] + ([] if solo else [(f'{a.render}/{f:04d}.png', 22 + TH)]):
            if os.path.exists(p): W.paste(Image.open(p).convert('RGB').resize((TW, TH)), (x, y + dy))
        d.text((x + 2, y + 2), f'f{f}  {f / a.fps:.2f}s' + ('  CUT' if f in cuts else '') + ('' if solo else '  ref / render'), font=F, fill=(255, 90, 90) if f in cuts else (255, 220, 90))
    W.save(f'{a.out}/{"ref" if solo else "pairs"}-{frames[s]:04d}-{frames[min(s + C * R, len(frames)) - 1]:04d}.jpg', quality=86)
print('sheets in', a.out)
