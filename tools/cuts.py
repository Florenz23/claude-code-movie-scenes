#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Find the cuts in a clip, to the frame.

A hard cut changes the whole picture between two neighbouring frames; motion inside a shot changes it a little, every
frame. Per frame pair this measures how different the colour histograms are (in a 4 x 4 grid of tiles, so a cut between
two similar-looking shots still shows) and calls it a cut when the jump is high AND stands far above its neighbours.

  uv run tools/cuts.py FRAMES_DIR [--sheet cuts.jpg] [--json cuts.json] [--thr 0.35]

Prints the cut list in the form every other tool takes: 0,<first frame of shot 2>,…,<number of frames>.
The sheet shows the 3 frames before and after each cut (and each near miss): LOOK AT IT. A whip pan or a flash reads as
a cut; a dissolve or a fade reads as none. Fix the list by hand where the sheet disagrees.
"""
import argparse, glob, json, os
import numpy as np, cv2

ap = argparse.ArgumentParser(); ap.add_argument('frames'); ap.add_argument('--sheet'); ap.add_argument('--json')
ap.add_argument('--thr', type=float, default=0.35); a = ap.parse_args()
files = sorted(glob.glob(os.path.join(a.frames, '[0-9][0-9][0-9][0-9].png')))
if len(files) < 2: raise SystemExit(f'no frames like 0000.png in {a.frames}')
first = int(os.path.basename(files[0])[:4])

def tiles(path):
    im = cv2.resize(cv2.imread(path), (320, 180)); hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); out = []
    for r in range(4):
        for c in range(4):
            t = hsv[r * 45:(r + 1) * 45, c * 80:(c + 1) * 80]
            h = cv2.calcHist([t], [0, 1, 2], None, [8, 4, 8], [0, 180, 0, 256, 0, 256]); out.append(cv2.normalize(h, None, 1, 0, cv2.NORM_L1).ravel())
    return out
T = [tiles(f) for f in files]
# d[i] = change from frame i-1 to frame i: the median over the tiles of each tile's histogram distance (0 same .. 1 nothing in common)
d = np.zeros(len(T))
for i in range(1, len(T)):
    d[i] = np.median([cv2.compareHist(x, y, cv2.HISTCMP_BHATTACHARYYA) for x, y in zip(T[i - 1], T[i])])
cuts, near = [], []
for i in range(1, len(d)):
    nb = np.concatenate([d[max(1, i - 6):i], d[i + 1:i + 7]]); base = float(np.median(nb)) if len(nb) else 0.0
    peak = d[i] >= d[max(1, i - 2):i + 3].max()
    if peak and d[i] > a.thr and d[i] > 2.5 * base + 0.1: cuts.append(i)
    elif peak and d[i] > 0.6 * a.thr and d[i] > 2 * base + 0.05: near.append(i)
full = [0] + cuts + [len(files)]
print(f'{len(files)} frames, {len(cuts)} cuts -> {len(cuts) + 1} shots')
for k, (s, e) in enumerate(zip(full, full[1:])): print(f'  shot {k + 1}: frames {s}-{e - 1}  ({e - s} frames)' + (f'   cut score {d[s]:.2f}' if s else ''))
if near: print('near misses (check them on the sheet): ' + ', '.join(f'f{i} ({d[i]:.2f})' for i in near))
print('cuts: ' + ','.join(map(str, full)))
if a.json: json.dump({'frames': len(files), 'cuts': full, 'near': near, 'score': [round(float(x), 3) for x in d]}, open(a.json, 'w'))
if a.sheet:
    rows = []
    for i, kind in sorted([(c, 'CUT') for c in cuts] + [(c, 'near miss') for c in near]):
        row = []
        for f in range(i - 3, i + 3):
            if 0 <= f < len(files): t = cv2.resize(cv2.imread(files[f]), (320, 180))
            else: t = np.zeros((180, 320, 3), np.uint8)
            cv2.putText(t, f'f{f}', (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4); cv2.putText(t, f'f{f}', (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            row.append(t)
        row.insert(3, np.full((180, 8, 3), (0, 0, 255) if kind == 'CUT' else (0, 200, 255), np.uint8))
        lab = np.zeros((180, 150, 3), np.uint8); cv2.putText(lab, kind, (6, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(lab, f'at f{i}', (6, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2); rows.append(np.hstack([lab] + row))
    if rows: cv2.imwrite(a.sheet, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 82]); print('sheet', a.sheet)
    else: print('no cuts found: one continuous shot (check it on the reference sheets, tools/pair-sheets.py REF - OUT)')
