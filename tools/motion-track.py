#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-contrib-python", "matplotlib"]
# ///
"""Measure motion in a clip, frame by frame — numbers, not eyes.

1. Characters: a CSRT tracker per character per shot, started from one hand-set box (init file) and run forward and
   backward to the shot's ends -> box per frame (centre x, centre y, width, height as fractions of the frame).
2. Camera: background features (characters masked out), Lucas-Kanade flow to the next frame, a robust similarity fit
   -> per frame: pan dx, tilt dy (fraction of frame per frame), zoom (scale per frame), roll (deg per frame).
3. World motion of a character = its screen motion minus the background flow at its position: ~0 means it stands
   still in the world (the camera alone moves it on screen).

  uv run tools/motion-track.py FRAMES_DIR INIT.json OUT.json [--fps 24] [--first 0]
FRAMES_DIR holds 0000.png … (tools/fetch-clip.py writes them; --first 1 if yours start at 0001.png).
INIT.json is the only thing you set by hand, once per character per shot (see examples/ski/track-init.json):
  {"cuts": [0, 14, 89, 150, 198, 240],            from tools/cuts.py: first frame of every shot, then the frame count
   "fps": 24,                                     optional, same as --fps
   "tracks": [{"name": "skier", "shot": 1, "frame": 0, "box": [x0, y0, x1, y1]}, ...]}
box = the character on that frame, as fractions of the frame (0 0 = top left); read it off tools/grid.py. Pick a frame
where the character is sharp and fully visible. A track is named name@shot in the output. A name starting with "head"
is treated as a head box by tools/pose-yaw.py.
Check the result with tools/track-overlay.py before trusting a number: a tracked box keeps roughly the size you start
it with (compare centres, not sizes), and on a fast, blurred subject the tracker slides onto the background.
"""
import argparse, json
import numpy as np, cv2

ap = argparse.ArgumentParser(); ap.add_argument('frames'); ap.add_argument('init'); ap.add_argument('out'); ap.add_argument('--first', type=int, default=0)
ap.add_argument('--fps', type=float)
a = ap.parse_args(); cfg = json.load(open(a.init)); cuts = cfg['cuts']; FPS = a.fps or cfg.get('fps', 24)
load = lambda f: cv2.imread(f'{a.frames}/{f + a.first:04d}.png')
fr0 = load(0); H, W = fr0.shape[:2]; N = cuts[-1]
frames = [load(f) for f in range(N)]
if any(x is None for x in frames): raise SystemExit(f'missing frames in {a.frames}: need {a.first:04d}.png … {N - 1 + a.first:04d}.png (cuts end at {N})')
grey = [cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) for x in frames]

def track(name, shot, f0, box):
    s, e = cuts[shot - 1], cuts[shot] - 1; out = {}
    for step, stop in ((1, e), (-1, s)):
        tr = cv2.TrackerCSRT_create(); x0, y0, x1, y1 = box
        tr.init(frames[f0], (int(x0 * W), int(y0 * H), int((x1 - x0) * W), int((y1 - y0) * H)))
        out[f0] = [(x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0]
        for f in range(f0 + step, stop + step, step):
            ok, (x, y, w, h) = tr.update(frames[f])
            if ok: out[f] = [(x + w / 2) / W, (y + h / 2) / H, w / W, h / H]
    return out

tracks = {}
for t in cfg['tracks']:
    key = f"{t['name']}@{t['shot']}"; tracks[key] = track(t['name'], t['shot'], t['frame'], t['box'])

camera = {}
for i in range(len(cuts) - 1):
    for f in range(cuts[i], cuts[i + 1] - 1):
        mask = np.full((H, W), 255, np.uint8)
        for key, tr in tracks.items():
            if f in tr:
                cx, cy, w, h = tr[f]; cv2.rectangle(mask, (int((cx - w / 2) * W), int((cy - h / 2) * H)), (int((cx + w / 2) * W), int((cy + h / 2) * H)), 0, -1)
        p0 = cv2.goodFeaturesToTrack(grey[f], 400, 0.01, 12, mask=mask)
        if p0 is None or len(p0) < 8: continue
        p1, st, _ = cv2.calcOpticalFlowPyrLK(grey[f], grey[f + 1], p0, None, winSize=(21, 21), maxLevel=3)
        g0, g1 = p0[st == 1], p1[st == 1]
        if len(g0) < 8: continue
        M, inl = cv2.estimateAffinePartial2D(g0, g1, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if M is None: continue
        sc = float(np.hypot(M[0, 0], M[1, 0])); rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
        camera[f] = [float(M[0, 2] / W), float(M[1, 2] / H), sc, rot, int(inl.sum())]

def bg_at(f, cx, cy):   # where the background at (cx, cy) moves from f to f+1 (fraction of frame)
    if f not in camera: return None
    dx, dy, sc, rot, _ = camera[f]; r = np.radians(rot); x, y = cx * W, cy * H
    # similarity about the image origin, as estimateAffinePartial2D fits it
    nx = sc * (np.cos(r) * x - np.sin(r) * y) + dx * W; ny = sc * (np.sin(r) * x + np.cos(r) * y) + dy * H
    return (nx - x) / W, (ny - y) / H

world = {}
for key, tr in tracks.items():
    w = {}
    for f in sorted(tr):
        if f + 1 in tr:
            b = bg_at(f, tr[f][0], tr[f][1])
            if b is not None: w[f] = [tr[f + 1][0] - tr[f][0] - b[0], tr[f + 1][1] - tr[f][1] - b[1]]
    world[key] = w

json.dump({'cuts': cuts, 'fps': FPS, 'size': [W, H], 'tracks': {k: {str(f): v for f, v in t.items()} for k, t in tracks.items()},
           'camera': {str(f): v for f, v in camera.items()}, 'world': {k: {str(f): v for f, v in t.items()} for k, t in world.items()}},
          open(a.out, 'w'), indent=0)

print('Camera, read off the BACKGROUND: + pan = the background moves right on screen (the camera pans left), + tilt = the\nbackground moves down (the camera tilts up); fractions of the frame. Per shot: the average per second, the total over\nthe shot, and any fast move inside it (frames, and how far the background travelled).')
print('shot  frames   camera pan/tilt per s (frac)   zoom per s   roll deg/s   total pan/tilt')
for i in range(len(cuts) - 1):
    fs = [f for f in range(cuts[i], cuts[i + 1] - 1) if f in camera]
    if not fs: print(i + 1, 'no camera data'); continue
    dx = np.mean([camera[f][0] for f in fs]) * FPS; dy = np.mean([camera[f][1] for f in fs]) * FPS
    z = np.prod([camera[f][2] for f in fs]) ** (FPS / len(fs)); r = np.mean([camera[f][3] for f in fs]) * FPS
    print(f'{i + 1:>4}  {cuts[i]:>3}-{cuts[i + 1] - 1:<3}  {dx:+.3f} {dy:+.3f}                   x{z:.3f}       {r:+.2f}        {sum(camera[f][0] for f in fs):+.2f} {sum(camera[f][1] for f in fs):+.2f}')
    sp = {f: float(np.hypot(camera[f][0], camera[f][1])) for f in fs}; lim = max(0.008, 3 * float(np.median(list(sp.values())))); run = []
    for f in fs + [None]:
        if f is not None and sp[f] > lim and (not run or f - run[-1] <= 2): run.append(f); continue
        if len(run) >= 3: print(f'        fast move f{run[0]}-f{run[-1]}: pan {sum(camera[g][0] for g in run):+.2f}, tilt {sum(camera[g][1] for g in run):+.2f} of the frame')
        run = [f] if f is not None and sp[f] > lim else []
print('\ntrack            first box (cx cy w h)        last box                 world speed (frac/s, median)')
for key, tr in tracks.items():
    fs = sorted(tr); w = world[key]
    ws = np.median([np.hypot(*w[f]) for f in w]) * FPS if w else float('nan')
    print(f'{key:<16} f{fs[0]:<3} {" ".join(f"{v:.2f}" for v in tr[fs[0]])}   f{fs[-1]:<3} {" ".join(f"{v:.2f}" for v in tr[fs[-1]])}   {ws:.3f}')
