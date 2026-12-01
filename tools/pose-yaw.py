#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["numpy", "opencv-python", "mediapipe==0.10.14", "matplotlib"]
# ///
"""Which way does a person point? Measured, per frame, relative to the camera.

Reference: MediaPipe Pose on a crop around the tracked person (tools/motion-track.py boxes) gives 3D body landmarks in
metres. The shoulder line (their right -> their left) and hip line give the BODY direction, nose vs. the ears the HEAD
direction. Angle convention (degrees, as the camera sees it): 0 = facing the camera, +90 = facing frame right,
-90 = facing frame left, +-180 = back to the camera.

Render: the same angle straight from the scene spec: the object's yaw_keys (+ twist_keys, + head_keys if it has them)
against the direction to the camera, signed by the camera's right vector. Exact, no estimation.

  uv run tools/pose-yaw.py ref    FRAMES_DIR MOTION.json OUT.json --track skier@1 head@2 skier@3 skier@4 skier@5
  uv run tools/pose-yaw.py render SPEC.json OUT.json --object skier
  uv run tools/pose-yaw.py diff   REF.json RENDER.json OUT.png [--cuts 0,14,89,150,198,240]

Limits: people only (MediaPipe finds no animals, robots or cars). It assumes a person faces the camera, so a back view
comes out mirrored (a measured 67 can mean 180 - 67 = 113): look at the frame before believing a jump. The render side
needs a spec whose camera uses shots with pos / look keys and an object with yaw_keys.
"""
import argparse, json, math, sys
import numpy as np

def angle_from_side(s):   # s = her left minus her right, in camera coords (x right, z away) -> facing angle
    fx, fz = s[2], -s[0]  # facing = s turned 90 degrees in the ground plane
    return math.degrees(math.atan2(fx, -fz))

def ref(a):
    import cv2, mediapipe as mp
    mot = json.load(open(a.motion)); W, H = mot['size']; out = {}
    pose = mp.solutions.pose.Pose(static_image_mode=True, model_complexity=2, min_detection_confidence=0.3)
    L = mp.solutions.pose.PoseLandmark
    for key in a.track:
        for f, (cx, cy, w, h) in sorted(((int(k), v) for k, v in mot['tracks'][key].items())):
            if a.until and f > a.until: continue
            img = cv2.imread(f'{a.frames}/{f + a.first:04d}.png')
            grow = 3.2 if key.startswith('head') else 1.6   # a head box needs the shoulders around it
            x0, x1 = int(max(0, (cx - w * grow / 2) * W)), int(min(W, (cx + w * grow / 2) * W))
            y0, y1 = int(max(0, (cy - h * grow / 2) * H)), int(min(H, (cy + h * grow * 0.9) * H))
            crop = img[y0:y1, x0:x1]
            if crop.size == 0: continue
            sc = 640 / max(crop.shape[:2]); crop = cv2.resize(crop, None, fx=sc, fy=sc)
            r = pose.process(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
            if not r.pose_world_landmarks: continue
            P = r.pose_world_landmarks.landmark; vis = r.pose_landmarks.landmark
            v = lambda i: np.array([P[i].x, P[i].y, P[i].z])
            rec = {'shot_track': key}
            if min(vis[L.LEFT_SHOULDER].visibility, vis[L.RIGHT_SHOULDER].visibility) > 0.3:
                s = v(L.LEFT_SHOULDER) - v(L.RIGHT_SHOULDER)
                if min(vis[L.LEFT_HIP].visibility, vis[L.RIGHT_HIP].visibility) > 0.3: s = s + (v(L.LEFT_HIP) - v(L.RIGHT_HIP))
                rec['body'] = round(angle_from_side(s), 1)
            e = (v(L.LEFT_EAR) + v(L.RIGHT_EAR)) / 2; n = v(L.NOSE) - e
            if vis[L.NOSE].visibility > 0.3: rec['head'] = round(math.degrees(math.atan2(n[0], -n[2])), 1)
            if len(rec) > 1: out[f] = rec
        print(key, 'frames with a pose:', sum(1 for r in out.values() if r['shot_track'] == key))
    json.dump(out, open(a.out, 'w'), indent=0)

def _interp(keys, t):
    if t <= keys[0][0]: return keys[0][1:]
    for p, q in zip(keys, keys[1:]):
        if t <= q[0]: k = (t - p[0]) / (q[0] - p[0]); return [x + (y - x) * k for x, y in zip(p[1:], q[1:])]
    return keys[-1][1:]

def render(a):
    spec = json.load(open(a.spec)); o = next(x for x in spec['objects'] if x['name'] == a.object); out = {}
    for f in range(round(spec['duration'] * spec['fps'])):
        t = f / spec['fps']; fr = lambda x: round(x * spec['fps'] + 1e-6); sh = next((s for s in spec['camera']['shots'] if fr(s['start']) <= f < fr(s['end'])), spec['camera']['shots'][-1])
        c, l = np.array(_interp(sh['pos'], t)), np.array(_interp(sh['look'], t)); p = np.array(_interp(o['keys'], t))
        fwd = l - c; fwd[1] = 0; fwd /= np.linalg.norm(fwd); right = np.array([-fwd[2], 0, fwd[0]])   # camera right in the ground plane
        to_cam = c - p; to_cam[1] = 0; to_cam /= np.linalg.norm(to_cam)
        ang = lambda yaw: math.degrees(math.atan2(math.sin(yaw) * right[0] + math.cos(yaw) * right[2], math.sin(yaw) * to_cam[0] + math.cos(yaw) * to_cam[2]))
        if 'yaw_keys' not in o: sys.exit(f"object {a.object} has no yaw_keys: nothing to measure")
        yaw = _interp(o['yaw_keys'], t)[0]; tw = _interp(o['twist_keys'], t)[0] if 'twist_keys' in o else 0
        hd = _interp(o['head_keys'], t)[0] if 'head_keys' in o else 0
        out[f] = {'body': round(ang(yaw + tw / 2), 1), 'head': round(ang(yaw + tw + hd), 1)}
    json.dump(out, open(a.out, 'w'), indent=0)

def diff(a):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    R, Q = json.load(open(a.ref)), json.load(open(a.render)); full = [int(c) for c in a.cuts.split(',')] if a.cuts else [0, max(int(f) for f in Q) + 1]; cuts = full[1:-1]
    fig, axes = plt.subplots(2, 1, figsize=(13, 6), sharex=True)
    for ax, k in zip(axes, ('body', 'head')):
        fr = sorted(int(f) for f in R if k in R[f]); ax.scatter(fr, [R[str(f)][k] for f in fr], s=10, c='C0', label=f'reference {k} (MediaPipe)')
        fq = sorted(int(f) for f in Q); ax.plot(fq, [Q[str(f)][k] for f in fq], 'C3', lw=2, label=f'render {k} (exact)')
        for c in cuts: ax.axvline(c, c='grey', lw=0.8)
        ax.set_ylim(-180, 180); ax.set_yticks(range(-180, 181, 45)); ax.grid(alpha=0.3); ax.legend(loc='upper left', fontsize=8)
        ax.set_ylabel(f'{k}: 0 = at camera\n+ = frame right')
    fig.tight_layout(); fig.savefig(a.out, dpi=90)
    print('shot  frames   body ref/render (median deg)   head ref/render')
    for i, (s, e) in enumerate(zip(full, full[1:])):
        fs = [f for f in range(s, e) if str(f) in R]
        med = lambda D, k, fs: np.median([D[str(f)][k] for f in fs if k in D.get(str(f), {})]) if any(k in D.get(str(f), {}) for f in fs) else float('nan')
        print(f'{i + 1:>4}  {s:>3}-{e - 1:<3}  {med(R, "body", fs):7.0f} / {med(Q, "body", range(s, e)):5.0f}            {med(R, "head", fs):7.0f} / {med(Q, "head", range(s, e)):5.0f}   ({len(fs)} ref frames with a pose)')
    print('wrote', a.out)

ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
r = sp.add_parser('ref'); r.add_argument('frames'); r.add_argument('motion'); r.add_argument('out'); r.add_argument('--first', type=int, default=0)
r.add_argument('--track', nargs='+', required=True); r.add_argument('--until', type=int, default=0)
q = sp.add_parser('render'); q.add_argument('spec'); q.add_argument('out'); q.add_argument('--object', required=True)
d = sp.add_parser('diff'); d.add_argument('ref'); d.add_argument('render'); d.add_argument('out'); d.add_argument('--cuts')
a = ap.parse_args(); {'ref': ref, 'render': render, 'diff': diff}[a.cmd](a)
