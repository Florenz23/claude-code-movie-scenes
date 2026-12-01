#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Measure how closely a generated image matches the three.js frame it was made from: numbers, not eyeballing.

Works on COLOUR-CODED scenes: every object in the spec has its own signal colour (examples/blocks/blocks.json), and the
generated image was asked to keep those colours. Each object is found by colour (the largest blob in its hue band) in
both images. Per object it reports where it sits on screen (centre, % of the frame), how far that is from the three.js
frame, its size ratio and overlap. With 5 or more objects whose 3D positions the spec knows, it also recovers the
CAMERA from each image (perspective-n-point over the known points) and prints it next to the spec's own camera.

  uv run tools/frame-match.py REF.png TEST.png --spec SPEC.json --frame 100 [--overlay out.jpg] [--json] [--scan-fov]
  uv run tools/frame-match.py IMG.png --spec SPEC.json --frame 100          one image only

--frame is the scene frame both images show (or --t seconds). An object takes part if it has "hue": [[lo, hi], ...]
(degrees) in the spec, or a saturated "color" (then +-18 degrees around it). "pnp": false keeps an object out of the
camera solve (a person or animal: its blob centre is no fixed point). Optional per object: "tip" / "base" [dx, dy, dz]
(the top / bottom point as an extra known point), "centroid_dy" (blob centre below the key point, e.g. a cone).

It does not work on photoreal stills, where nothing has a signal colour: check those against the three.js frame with
tools/grid.py and your eyes, or track them. Use this one early, to learn how well a model keeps a layout at all.
"""
import argparse, colorsys, json, math, sys
import numpy as np, cv2

def sm(x): return x * x * (3 - 2 * x)
def interp(keys, t, ease='linear'):   # same as scene.js
    if t <= keys[0][0]: return keys[0][1:]
    for k0, k1 in zip(keys, keys[1:]):
        if t <= k1[0]:
            u = (t - k0[0]) / (k1[0] - k0[0]); e = sm(u) if ease == 'smooth' else u
            return [[w + (b[j] - w) * e for j, w in enumerate(v)] if isinstance(v, list) else v + (b - v) * e for v, b in zip(k0[1:], k1[1:])]
    return keys[-1][1:]

class Scene:
    def __init__(self, spec):
        self.s = spec; self.dur = spec['duration']; self.objects = {}
        for o in spec['objects']:
            rgb = tuple(int(o['color'][i:i + 2], 16) for i in (1, 3, 5)) if isinstance(o.get('color'), str) else (200, 200, 200)
            hue = o.get('hue')
            if not hue:
                h, s, v = colorsys.rgb_to_hsv(*[c / 255 for c in rgb])
                if s < 0.45: continue   # not a signal colour: cannot be found by hue
                lo, hi = h * 360 - 18, h * 360 + 18; hue = [[lo % 360, 360], [0, hi % 360]] if lo < 0 or hi > 360 else [[lo, hi]]
            self.objects[o['name']] = dict(hue=[tuple(b) for b in hue], rgb=rgb, o=o)
    def pos(self, o, t):
        if 'orbit' in o:
            ob = o['orbit']; a = math.radians(ob['start_deg'] + 360 * ob['turns'] * t / self.dur); c = ob['center']
            return [c[0] + ob['radius'] * math.sin(a), c[1], c[2] + ob['radius'] * math.cos(a)]
        return interp(o['keys'], t, o.get('ease', 'linear'))
    def local(self, o, t, fur):   # [forward, up, right] in the object's travel frame -> world
        p = self.pos(o, t); a = self.pos(o, max(0, t - 0.6)); b = self.pos(o, min(self.dur, t + 0.6)); dx, dz = b[0] - a[0], b[2] - a[2]; n = math.hypot(dx, dz) or 1
        hx, hz = dx / n, dz / n; f, u, r = fur; return np.array([p[0] + f * hx - r * hz, p[1] + u, p[2] + f * hz + r * hx])
    def camera(self, t):   # the camera the spec asks for at t
        cam = self.s['camera']; ease = cam.get('ease', 'linear'); fov = cam.get('fov', 45); name = ''
        if 'shots' in cam:
            fr = lambda x: round(x * self.s['fps'] + 1e-6); sh = next((s for s in cam['shots'] if fr(s['start']) <= fr(t) < fr(s['end'])), cam['shots'][-1]); by = {o['name']: o for o in self.s['objects']}; name = sh.get('name', '')
            fov = interp(sh['fov_keys'], t)[0] if 'fov_keys' in sh else sh.get('fov', fov)
            if 'pos' in sh: pos = np.array(interp(sh['pos'], t, ease), float); look = np.array(interp(sh['look'], t, ease), float)
            else: pos = self.local(by[sh['anchor']], t, interp(sh['offset'], t, ease)); look = self.local(by[sh['look_at']], t, interp(sh['look'], t, ease))
        else:
            ang, r, h, look = interp(cam['keys'], t, ease); a = math.radians(ang); pos = np.array([r * math.sin(a), h, r * math.cos(a)]); look = np.array(look, float)
        fwd = look - pos; return dict(pos=pos, fwd=fwd / np.linalg.norm(fwd), fov=fov, shot=name)

def measure(img, sc):
    H, W = img.shape[:2]; hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV_FULL).astype(int)
    h = hsv[..., 0] * 360 / 256; sat = (hsv[..., 1] / 255 > 0.3) & (hsv[..., 2] / 255 > 0.15); res, masks = {}, {}
    for name, ob in sc.objects.items():
        m = np.zeros(h.shape, bool)
        for lo, hi in ob['hue']: m |= (h >= lo) & (h < hi)
        m = cv2.morphologyEx((m & sat).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(m); res[name] = masks[name] = None
        if n <= 1: continue
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        if stats[i, cv2.CC_STAT_AREA] < 0.0003 * m.size: continue
        mk = lab == i; ys, xs = np.nonzero(mk); top, bot = ys.min(), ys.max(); masks[name] = mk
        res[name] = dict(cx=float(xs.mean() / W), cy=float(ys.mean() / H), area=float(mk.sum() / mk.size),
                         x0=float(xs.min() / W), y0=float(top / H), x1=float((xs.max() + 1) / W), y1=float((bot + 1) / H),
                         top=(float(xs[ys == top].mean() / W), float(top / H)), bottom=(float(xs[ys == bot].mean() / W), float(bot / H)))
    return res, masks, (W, H)

def solve_camera(meas, size, sc, t, scan):
    """PnP over the known 3D points; lens from the spec, or scanned with --scan-fov (needs one more point)."""
    W, H = size; P3, P2 = [], []
    for name, d in meas.items():
        o = sc.objects[name]['o']
        if d is None or o.get('pnp') is False: continue
        if d['x0'] < 0.004 or d['y0'] < 0.004 or d['x1'] > 0.996 or d['y1'] > 0.996: continue   # cut off by the frame edge
        p = sc.pos(o, t); P3.append([p[0], p[1] + o.get('centroid_dy', 0), p[2]]); P2.append((d['cx'] * W, d['cy'] * H))
        if 'tip' in o: P3.append([p[i] + o['tip'][i] for i in range(3)]); P2.append((d['top'][0] * W, d['top'][1] * H))
        if 'base' in o: P3.append([p[i] + o['base'][i] for i in range(3)]); P2.append((d['bottom'][0] * W, d['bottom'][1] * H))
    if len(P3) < (6 if scan else 5): return None
    P3 = np.array(P3, np.float64); P2 = np.array(P2, np.float64); best = None
    for fov in (np.arange(10, 110, 0.5) if scan else [sc.camera(t)['fov']]):
        f = (H / 2) / math.tan(math.radians(fov) / 2); K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]], np.float64)
        ok, rv, tv = cv2.solvePnP(P3, P2, K, None, flags=cv2.SOLVEPNP_SQPNP)
        if not ok: continue
        ok, rv, tv = cv2.solvePnP(P3, P2, K, None, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)
        R, _ = cv2.Rodrigues(rv)
        if (R @ P3.T + tv)[2].min() <= 0: continue   # points behind the camera
        proj, _ = cv2.projectPoints(P3, rv, tv, K, None); err = float(np.sqrt(((proj.reshape(-1, 2) - P2) ** 2).sum(1)).mean()) / W * 100
        if best is None or err < best['err']: best = dict(err=err, fov=float(fov), pos=(-R.T @ tv).ravel(), fwd=R.T @ np.array([0, 0, 1.0]), points=len(P3))
    return best

def compare(ref, test, ms_r, ms_t, size):
    rows = []; asp = size[1] / size[0]
    for name in ref:
        a, b = ref[name], test[name]
        if a is None or b is None: rows.append(dict(obj=name, found=(a is not None, b is not None))); continue
        d = math.hypot(a['cx'] - b['cx'], (a['cy'] - b['cy']) * asp) * 100   # % of the frame width
        ma, mb = ms_r[name], ms_t[name]
        if ma.shape != mb.shape: mb = cv2.resize(mb.astype(np.uint8), ma.shape[::-1], interpolation=cv2.INTER_NEAREST) > 0
        rows.append(dict(obj=name, ref_xy=(round(a['cx'] * 100, 1), round(a['cy'] * 100, 1)), test_xy=(round(b['cx'] * 100, 1), round(b['cy'] * 100, 1)),
                         offset_pct=round(d, 1), size_ratio=round(b['area'] / a['area'], 2), iou=round(float((ma & mb).sum() / max((ma | mb).sum(), 1)), 2)))
    ok = [r for r in rows if 'offset_pct' in r]; mean = lambda k: round(float(np.mean([r[k] for r in ok])), 2) if ok else None
    names = [r['obj'] for r in ok]; order = lambda m: sorted(names, key=lambda n: m[n]['cx'])
    return rows, dict(found=f'{len(ok)}/{len(rows)}', mean_offset_pct=mean('offset_pct'), mean_iou=mean('iou'), mean_size_ratio=mean('size_ratio'),
                      left_to_right_same=order(ref) == order(test))

def overlay(img_r, img_t, ref, test, sc, path):
    H, W = img_r.shape[:2]; o = cv2.addWeighted(img_r, 0.5, cv2.resize(img_t, (W, H)), 0.5, 0)
    for name, ob in sc.objects.items():   # circle = three.js, cross = the generated image
        col = tuple(int(v) for v in ob['rgb'][::-1]); a, b = ref[name], test[name]
        if a: pa = (int(a['cx'] * W), int(a['cy'] * H)); cv2.circle(o, pa, 14, col, 3)
        if b: pb = (int(b['cx'] * W), int(b['cy'] * H)); cv2.drawMarker(o, pb, col, cv2.MARKER_CROSS, 28, 3)
        if a and b: cv2.line(o, pa, pb, (0, 0, 0), 2)
    cv2.imwrite(path, o)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('images', nargs='+'); ap.add_argument('--spec', required=True)
    ap.add_argument('--frame', type=int); ap.add_argument('--t', type=float); ap.add_argument('--overlay'); ap.add_argument('--json', action='store_true'); ap.add_argument('--scan-fov', action='store_true')
    a = ap.parse_args(); spec = json.load(open(a.spec)); sc = Scene(spec)
    if not sc.objects: sys.exit('no colour-coded objects in the spec (give objects a saturated "color" or "hue" bands)')
    t = a.t if a.t is not None else (a.frame or 0) / spec['fps']; imgs = [cv2.imread(p) for p in a.images]
    for p, im in zip(a.images, imgs):
        if im is None: sys.exit(f'cannot read {p}')
    ms = [measure(im, sc) for im in imgs]; tc = sc.camera(t); cams = [solve_camera(m[0], m[2], sc, t, a.scan_fov) for m in ms]
    cam_out = lambda c: None if c is None else dict(pos=[round(float(v), 2) for v in c['pos']], fov=c['fov'], points=c['points'], fit_error_pct=round(c['err'], 2),
        pos_err_m=round(float(np.linalg.norm(c['pos'] - tc['pos'])), 2), dir_err_deg=round(math.degrees(math.acos(max(-1, min(1, float(c['fwd'] @ tc['fwd']))))), 1))
    res = dict(t=t, spec_camera=dict(pos=[round(float(v), 2) for v in tc['pos']], fov=tc['fov'], shot=tc['shot']), camera=[cam_out(c) for c in cams])
    if len(imgs) == 2:
        res['rows'], res['summary'] = compare(ms[0][0], ms[1][0], ms[0][1], ms[1][1], ms[0][2])
        if a.overlay: overlay(imgs[0], imgs[1], ms[0][0], ms[1][0], sc, a.overlay)
    else: res['objects'] = {k: (None if v is None else (round(v['cx'] * 100, 1), round(v['cy'] * 100, 1))) for k, v in ms[0][0].items()}
    if a.json: print(json.dumps(res, default=str)); return
    print(f"t = {t:.2f} s   spec camera: pos {tuple(res['spec_camera']['pos'])}  fov {tc['fov']}  {tc['shot']}")
    for p, c in zip(a.images, res['camera']):
        if c is None: print(f'  {p}: camera not solved (needs 5 objects with known positions fully inside the frame)'); continue
        print(f"  {p}: camera pos {tuple(c['pos'])}  fov {c['fov']}  -> {c['pos_err_m']} m and {c['dir_err_deg']} deg from the spec  ({c['points']} points, fit error {c['fit_error_pct']} % of width)")
    if 'rows' in res:
        print(f"  {'object':16} {'ref x,y %':>14} {'test x,y %':>14} {'offset %W':>9} {'size x':>7} {'IoU':>5}")
        for r in res['rows']:
            if 'offset_pct' not in r: print(f"  {r['obj']:16} found in ref / test: {r['found']}"); continue
            print(f"  {r['obj']:16} {str(r['ref_xy']):>14} {str(r['test_xy']):>14} {r['offset_pct']:>9} {r['size_ratio']:>7} {r['iou']:>5}")
        print('  SUMMARY', res['summary'])
    else:
        for k, v in res['objects'].items(): print(f'  {k:16} {v}')

if __name__ == '__main__': main()
