#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Where is the reference fast? Motion blur per region per frame, as numbers.

A blurred patch in a sharp film frame most likely means fast motion there (a head whipping round, a pole swung across
the lens). Per frame the image is cut into a grid; each cell's sharpness = variance of the Laplacian. A cell counts as
blurred when its sharpness drops below RATIO x that same cell's sharp level in the +-WINDOW frames around it (90th
percentile, inside the shot), and only if the cell has texture at all (snow and sky are never "sharp", so they can't
blur). Steady depth-of-field blur is its own baseline; only a sudden drop counts.

Output: per shot, the frame runs with blurred cells and where they sit (left/centre/right, top/middle/bottom), plus a
sheet with the blurred cells tinted red, to check by eye.

  uv run tools/blur-map.py VIDEO --cuts 0,14,89,150,198,240 [--grid 8x4] [--ratio 0.4] [--sheet out.jpg] [--json out.json]

--cuts is the list tools/cuts.py prints. Run it on the reference to find the fast beats, and on a generated clip to
check that the beats you prompted for are there (fast = a blur run, held = sharp).
"""
import argparse, json, cv2, numpy as np

ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('--cuts', required=True)
ap.add_argument('--grid', default='8x4'); ap.add_argument('--ratio', type=float, default=0.4)
ap.add_argument('--texture', type=float, default=60.0, help='min sharp level for a cell to count')
ap.add_argument('--window', type=int, default=8); ap.add_argument('--sheet'); ap.add_argument('--json'); a = ap.parse_args()
gx, gy = map(int, a.grid.split('x')); cuts = [int(c) for c in a.cuts.split(',')]
cap = cv2.VideoCapture(a.video); frames = []
while True:
    ok, f = cap.read()
    if not ok: break
    frames.append(cv2.resize(f, (640, max(2, round(640 * f.shape[0] / f.shape[1] / 2) * 2))))
if not frames: raise SystemExit(f'cannot read {a.video}')
frames = frames[:cuts[-1]]; cuts = [min(c, len(frames)) for c in cuts]
H, W = frames[0].shape[:2]; ch, cw = H // gy, W // gx
S = np.zeros((len(frames), gy, gx))
for i, f in enumerate(frames):
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY); lap = cv2.Laplacian(g, cv2.CV_64F)
    for r in range(gy):
        for c in range(gx): S[i, r, c] = lap[r*ch:(r+1)*ch, c*cw:(c+1)*cw].var()

def where(r, c):
    return ('top', 'middle', 'middle', 'bottom')[min(3, r * 4 // gy)] + '-' + ('left', 'left', 'centre', 'right', 'right')[min(4, c * 5 // gx)]

B = np.zeros_like(S, dtype=bool); report = []
for k, (s0, s1) in enumerate(zip(cuts, cuts[1:])):
    # sharp level = the cell's 90th percentile in a +-W frame window inside the shot: steady depth-of-field blur is
    # its own baseline, only a sudden drop (motion) counts
    for i in range(s0, s1):
        ref = np.percentile(S[max(s0, i - a.window):min(s1, i + a.window + 1)], 90, axis=0)
        B[i] = (S[i] < a.ratio * ref) & (ref > a.texture)
    runs = []; cur = None
    for i in range(s0, s1):
        cells = [(r, c) for r in range(gy) for c in range(gx) if B[i, r, c]]
        share = len(cells) / (gx * gy)
        if share >= 0.06:
            regs = sorted({where(r, c) for r, c in cells})
            if cur and cur['to'] == i - 1: cur['to'] = i; cur['regions'] |= set(regs); cur['peak'] = max(cur['peak'], share)
            else: cur = {'from': i, 'to': i, 'regions': set(regs), 'peak': share}; runs.append(cur)
    for rr in runs: rr['regions'] = sorted(rr['regions']); rr['peak'] = round(rr['peak'], 2)
    report.append({'shot': k + 1, 'frames': [s0, s1 - 1], 'blur_runs': runs})
    print(f'shot {k+1} (f{s0}-f{s1-1}):' + ('' if runs else ' no blur runs'))
    for rr in runs: print(f"  f{rr['from']}-f{rr['to']}  peak {rr['peak']:.0%} of frame  {', '.join(rr['regions'])}")
if a.json: json.dump(report, open(a.json, 'w'), indent=1)
if a.sheet:
    tiles = []
    for i in range(0, len(frames), 4):
        t = frames[i].copy(); ov = t.copy()
        for r in range(gy):
            for c in range(gx):
                if B[i, r, c]: cv2.rectangle(ov, (c*cw, r*ch), ((c+1)*cw, (r+1)*ch), (0, 0, 255), -1)
        t = cv2.addWeighted(ov, 0.35, t, 0.65, 0); cv2.putText(t, f'f{i}', (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        tiles.append(cv2.resize(t, (320, H // 2)))
    while len(tiles) % 10: tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[j:j+10]) for j in range(0, len(tiles), 10)]
    cv2.imwrite(a.sheet, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80]); print('sheet', a.sheet)
