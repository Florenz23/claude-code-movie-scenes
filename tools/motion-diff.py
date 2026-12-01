#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "matplotlib"]
# ///
"""Diff a render's motion against the reference, as numbers: per tracked character, per frame, the screen box of the
reference (tools/motion-track.py) vs the exact box from three.js (tools/render-boxes.mjs).

  uv run tools/motion-diff.py REF_MOTION.json RENDER_BOXES.json OUT.png --map skier@1=skier head@2=skier.head ... [--until skier@5=206]

--map pairs a tracked reference track (name@shot) with a scene object (its name in the spec). --until stops a pair at
a frame, for when the tracker is known to be lost after it.

Prints, per pair, the mean and worst gap in centre x, top edge and bottom edge (fractions of the frame), and plots the
curves (reference solid, render dashed) so a wrong move shows as two lines that part.
"""
import argparse, json
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt

ap = argparse.ArgumentParser(); ap.add_argument('ref'); ap.add_argument('render'); ap.add_argument('out')
ap.add_argument('--map', nargs='+', required=True); ap.add_argument('--until', nargs='*', default=[])
a = ap.parse_args(); ref = json.load(open(a.ref)); ren = json.load(open(a.render))
until = {k: int(v) for k, v in (u.split('=') for u in a.until)}
pairs = [m.split('=') for m in a.map]
fig, axes = plt.subplots(len(pairs), 1, figsize=(12, 2.6 * len(pairs)), squeeze=False)
print(f'{"pair":<26} frames   centre x  mean/worst    top  mean/worst    bottom mean/worst')
for ax, (rk, nk) in zip(axes[:, 0], pairs):
    tr = ref['tracks'][rk]; fs = sorted(int(f) for f in tr if int(f) <= until.get(rk, 10 ** 6))
    R, Q, F = [], [], []
    for f in fs:
        b = ren.get(str(f), {}).get(nk)
        if b is None: continue
        r = tr[str(f)]; R.append([r[0], r[1] - r[3] / 2, r[1] + r[3] / 2]); Q.append([b[0], b[1] - b[3] / 2, b[1] + b[3] / 2]); F.append(f)
    R, Q = np.array(R), np.array(Q)
    if not len(F): print(f'{rk + " ~ " + nk:<26} no overlap (render object not on screen)'); continue
    d = np.abs(R - Q); m, w = d.mean(0), d.max(0)
    print(f'{rk + " ~ " + nk:<26} {len(F):>4}     {m[0]:.3f} / {w[0]:.3f}       {m[1]:.3f} / {w[1]:.3f}      {m[2]:.3f} / {w[2]:.3f}')
    for i, (lab, c) in enumerate((('centre x', 'C0'), ('top', 'C1'), ('bottom', 'C2'))):
        ax.plot(F, R[:, i], c, lw=2, label=f'ref {lab}'); ax.plot(F, Q[:, i], c, ls='--', lw=1.5, label=f'render {lab}')
    ax.set_title(f'{rk}  vs  {nk}', fontsize=10); ax.set_ylim(1.05, -0.05); ax.grid(alpha=0.3); ax.legend(fontsize=7, ncol=6, loc='lower left')
fig.tight_layout(); fig.savefig(a.out, dpi=90); print('wrote', a.out)
