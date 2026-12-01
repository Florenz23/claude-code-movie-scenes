#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""One frame with a 10 x 10 grid and its fractions written on it, to read a start box for tools/motion-track.py
(or any screen position: "her boots are at 0.74, 0.82") off the picture instead of guessing.

  uv run tools/grid.py FRAME.png OUT.jpg [--box x0 y0 x1 y1 ...]     --box draws boxes back on, to check them
"""
import argparse
from PIL import Image, ImageDraw, ImageFont
ap = argparse.ArgumentParser(); ap.add_argument('frame'); ap.add_argument('out'); ap.add_argument('--box', type=float, nargs='+', default=[])
a = ap.parse_args(); im = Image.open(a.frame).convert('RGB'); im = im.resize((1280, round(1280 * im.height / im.width))); W, H = im.size
d = ImageDraw.Draw(im, 'RGBA'); F = ImageFont.load_default(size=15)
for i in range(1, 10):
    x, y = W * i / 10, H * i / 10; strong = 150 if i == 5 else 90
    d.line([(x, 0), (x, H)], fill=(255, 255, 0, strong), width=1); d.line([(0, y), (W, y)], fill=(255, 255, 0, strong), width=1)
    for pos, txt in (((x + 3, 2), f'{i / 10:.1f}'), ((x + 3, H - 18), f'{i / 10:.1f}'), ((2, y + 2), f'{i / 10:.1f}'), ((W - 26, y + 2), f'{i / 10:.1f}')):
        d.rectangle([pos[0] - 1, pos[1], pos[0] + 24, pos[1] + 16], fill=(0, 0, 0, 150)); d.text(pos, txt, font=F, fill=(255, 255, 0))
for k in range(0, len(a.box) - 3, 4):
    x0, y0, x1, y1 = a.box[k:k + 4]; d.rectangle([x0 * W, y0 * H, x1 * W, y1 * H], outline=(255, 60, 60, 255), width=3)
im.save(a.out, quality=88); print('wrote', a.out, '(x across the top, y down the side, as fractions of the frame)')
