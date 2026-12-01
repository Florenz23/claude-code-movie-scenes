#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""Draw the tracked boxes from tools/motion-track.py onto the frames, every Nth frame, as contact sheets.
Check the tracker with this BEFORE you trust its numbers: a box that slid off its character is the tracker's error.

  uv run tools/track-overlay.py FRAMES_DIR MOTION.json OUT_DIR [--first 0] [--every 3] [--only skier,head]
"""
import json, os, argparse
from PIL import Image, ImageDraw, ImageFont
ap = argparse.ArgumentParser(); ap.add_argument('frames'); ap.add_argument('motion'); ap.add_argument('out')
ap.add_argument('--first', type=int, default=0); ap.add_argument('--every', type=int, default=3); ap.add_argument('--only', default='')
a = ap.parse_args(); m = json.load(open(a.motion)); os.makedirs(a.out, exist_ok=True)
only = set(a.only.split(',')) if a.only else None; F = ImageFont.load_default(size=16)
PAL = [(255, 60, 60), (60, 220, 255), (255, 200, 40), (120, 255, 90), (255, 110, 230), (255, 255, 255)]
names = sorted({k.split('@')[0] for k in m['tracks']}); COL = {n: PAL[i % len(PAL)] for i, n in enumerate(names)}
W0, H0 = m['size']; TW = 400; TH = round(TW * H0 / W0); C, R = 5, 4; fs = list(range(0, m['cuts'][-1], a.every))
for s in range(0, len(fs), C * R):
    W = Image.new('RGB', (C * TW, R * TH)); d = ImageDraw.Draw(W)
    for k, f in enumerate(fs[s:s + C * R]):
        x, y = (k % C) * TW, (k // C) * TH; W.paste(Image.open(f'{a.frames}/{f + a.first:04d}.png').convert('RGB').resize((TW, TH)), (x, y))
        for key, tr in m['tracks'].items():
            n = key.split('@')[0]
            if only and n not in only or str(f) not in tr: continue
            cx, cy, w, h = tr[str(f)]; d.rectangle([x + (cx - w / 2) * TW, y + (cy - h / 2) * TH, x + (cx + w / 2) * TW, y + (cy + h / 2) * TH], outline=COL[n], width=2)
            d.text((x + (cx - w / 2) * TW + 3, y + (cy - h / 2) * TH + 2), n, font=F, fill=COL[n])
        d.text((x + 4, y + 4), f'f{f}', font=F, fill=(255, 255, 0))
    W.save(f'{a.out}/overlay-{fs[s]:03d}.jpg', quality=85)
print('sheets in', a.out)
