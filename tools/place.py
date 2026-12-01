#!/usr/bin/env python3
"""Place things by where they must land ON SCREEN, not by eye. Camera maths only, no dependencies.

You measured a screen position in the reference (tools/grid.py, tools/motion-track.py): "her boots are at u 0.74,
v 0.82 on frame 0". These three commands turn that into scene numbers for the spec (u, v = fractions of the frame,
u from the left, v from the top; world in metres, y up):

  ground   the ground point seen at (u, v) through a camera: where a character must stand
     python3 tools/place.py ground  --pos 0,1.6,0 --look 0.2,10.5,-40 --fov 26 --uv 0.735,0.82 [--slope 0.25]
  aim      the look point that puts a world point at (u, v): how a camera must point
     python3 tools/place.py aim     --pos 0,1.6,0 --point 3.1,2.4,-12 --fov 26 --uv 0.5,0.3
  project  where a world point lands on screen: check a placement before rendering
     python3 tools/place.py project --pos 0,1.6,0 --look 0.2,10.5,-40 --fov 26 --point 3.1,2.4,-12
  point    the point seen at (u, v) at a distance you choose: for what does not stand on the floor (a hanging lamp,
           a far tower whose foot is out of frame, a head): pick the distance, then check its size in the render
     python3 tools/place.py point   --pos 0,1.6,0 --look 0.2,10.5,-40 --fov 26 --uv 0.7,0.2 --dist 25

--fov is the vertical field of view in degrees (as in three.js and the spec). The frame's shape matters: pass
--clip work/<name>/clip.json (takes width / height from the clip) or --aspect 2.39. Without either it assumes 16:9 and
says so. --slope: the ground falls toward +z, height = -slope * z (the 'snow' world; 0 = flat floor at y 0).
Every solve has to use the lens of THAT frame: on a zooming shot the fov changes per frame.
Also importable: from place import ray_ground, aim, project.
"""
import argparse, math

def _n(v): l = math.sqrt(sum(c * c for c in v)); return tuple(c / l for c in v)
def _x(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def basis(pos, look):
    f = _n(tuple(l - p for l, p in zip(look, pos))); r = _n(_x(f, (0, 1, 0))); return f, r, _x(r, f)

def ray_ground(pos, look, fov, u, v, slope=0.0, aspect=16 / 9):
    """The ground point (x, y, z) seen at screen (u, v); None if that ray never reaches the ground."""
    f, r, up = basis(pos, look); th = math.tan(math.radians(fov) / 2)
    d = tuple(f[i] + (2 * u - 1) * th * aspect * r[i] + (1 - 2 * v) * th * up[i] for i in range(3))
    den = d[1] + slope * d[2]
    if abs(den) < 1e-9: return None
    t = (-slope * pos[2] - pos[1]) / den
    if t <= 0: return None
    x, z = pos[0] + t * d[0], pos[2] + t * d[2]; return x, -slope * z, z

def project(pos, look, fov, P, aspect=16 / 9):
    """World point -> screen (u, v); None if it is behind the camera."""
    f, r, up = basis(pos, look); th = math.tan(math.radians(fov) / 2); d = tuple(p - q for p, q in zip(P, pos))
    z = sum(a * b for a, b in zip(d, f))
    if z <= 0: return None
    return 0.5 + 0.5 * sum(a * b for a, b in zip(d, r)) / (z * th * aspect), 0.5 - 0.5 * sum(a * b for a, b in zip(d, up)) / (z * th)

def aim(pos, P, fov, u, v, aspect=16 / 9):
    """The look point that puts world point P at screen (u, v): shift the look the other way, refine."""
    look = tuple(P)
    for _ in range(8):
        f, r, up = basis(pos, look); th = math.tan(math.radians(fov) / 2); dist = math.dist(pos, P)
        pu, pv = project(pos, look, fov, P, aspect)
        look = tuple(look[i] - (u - pu) * 2 * th * aspect * dist * r[i] + (v - pv) * 2 * th * dist * up[i] for i in range(3))
    return look

if __name__ == '__main__':
    import sys, json, re
    argv = []   # '--pos -99,1,4' would read as a flag: glue a negative vector onto its option
    for x in sys.argv[1:]:
        if argv and re.fullmatch(r'-[\d.].*', x) and argv[-1].startswith('--') and '=' not in argv[-1]: argv[-1] += '=' + x
        else: argv.append(x)
    vec = lambda s: tuple(float(x) for x in s.split(','))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('ground', 'aim', 'project', 'point'):
        p = sp.add_parser(name); p.add_argument('--pos', type=vec, required=True); p.add_argument('--fov', type=float, required=True)
        p.add_argument('--aspect', type=float); p.add_argument('--clip')
        if name != 'aim': p.add_argument('--look', type=vec, required=True)
        if name in ('aim', 'project'): p.add_argument('--point', type=vec, required=True)
        if name != 'project': p.add_argument('--uv', type=vec, required=True)
        if name == 'point': p.add_argument('--dist', type=float, required=True)
        if name == 'ground': p.add_argument('--slope', type=float, default=0.0)
    a = ap.parse_args(argv)
    if a.clip: w, h = json.load(open(a.clip))['size']; a.aspect = w / h
    if not a.aspect: a.aspect = 16 / 9; print('(no --clip or --aspect given: assuming a 16:9 frame)')
    r3 = lambda v: '[' + ', '.join(f'{c:.3f}' for c in v) + ']'
    if a.cmd == 'ground':
        g = ray_ground(a.pos, a.look, a.fov, *a.uv, a.slope, a.aspect)
        print('that ray never reaches the ground (it points at or above the horizon): the spot is not on the floor, or the camera is wrong' if g is None
              else f'ground point [x, y, z] = {r3(g)}   ({math.dist(a.pos, g):.1f} m from the camera)')
    elif a.cmd == 'point':
        f, r, up = basis(a.pos, a.look); th = math.tan(math.radians(a.fov) / 2); u, v = a.uv
        d = _n(tuple(f[i] + (2 * u - 1) * th * a.aspect * r[i] + (1 - 2 * v) * th * up[i] for i in range(3)))
        print(f'point [x, y, z] = {r3(tuple(a.pos[i] + a.dist * d[i] for i in range(3)))}')
    elif a.cmd == 'aim':
        l = aim(a.pos, a.point, a.fov, *a.uv, a.aspect); print(f'look [x, y, z] = {r3(l)}   check: lands at {tuple(round(c, 3) for c in project(a.pos, l, a.fov, a.point, a.aspect))}')
    else:
        s = project(a.pos, a.look, a.fov, a.point, a.aspect); print('behind the camera' if s is None else f'screen (u, v) = ({s[0]:.3f}, {s[1]:.3f})' + ('' if 0 <= s[0] <= 1 and 0 <= s[1] <= 1 else '   outside the frame'))
