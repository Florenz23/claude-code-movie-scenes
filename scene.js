// The scene: a three.js film set built entirely from one spec file (JSON). Deterministic: frame f -> one image.
// Used by scene.html (one frame, for render.mjs) and player.html (live, next to the reference clip).
//
// Spec, in short (metres, seconds, degrees for fov, radians for rotations; y is up; keyframes are [t, ...values]):
//   duration, fps, size [W, H] (optional, default 1280 x 720)
//   world: 'snow' (a ski run: slope, run_half, pines [[x, z, scale]], clearings [[x, z, r]]) | 'park' | none (white 1 m grid floor)
//   floor: size of the grid floor in metres (default 20; make it bigger for wide shots). No world has no fog: add
//   fog [near, far] for haze. far: the draw distance (default the larger of 400 and 1.5 x floor); anything farther is cut.
//   Shape sizes: box [w, h, d], sphere [radius], cone and cylinder [radius, height]. Everything is centred on its key
//   point, so a block standing on the floor has y = half its height.
//   objects: [{ name, color, keys [[t, x, y, z]], and either
//       shape: 'box' | 'sphere' | 'cone' | 'cylinder' with size (a block: the default way to start), or
//       model: one of MODELS below (human, robot, skier, raptor, trex, ...),
//     optional: yaw_keys [[t, rad]] (0 = facing +z), scale_keys [[t, s]], for blocks rot_keys [[t, pitch, yaw, roll]] (rad),
//     and per model head_keys, jaw_keys, lean_keys, ... }]
//     an object is hidden by keying its y far below the ground (e.g. -200); objects may jump to new marks at a cut
//   camera: { fov, ease, shots: [{ name, start, end (seconds = cut frame / fps; matched by frame number), fov?, fov_keys?, roll?, pos [[t, x, y, z]], look [[t, x, y, z]] }] }   hard cuts
//        or { fov, ease, keys [[t, angle_deg, radius, height, [look x, y, z]]] }   one continuous orbiting camera
// examples/blocks/blocks.json is the smallest spec (coloured blocks, one camera); examples/ski/ski.json is the worked example.
import * as THREE from 'three';

const sm = x => x * x * (3 - 2 * x);
// keyframe interpolation shared with the Python metric: keys [[t, ...values]], ease 'smooth' or 'linear' per segment
export function interp(keys, t, ease = 'linear') {
  if (t <= keys[0][0]) return keys[0].slice(1);
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, ...a] = keys[i], [t1, ...b] = keys[i + 1];
    if (t <= t1) {
      const u = (t - t0) / (t1 - t0), e = ease === 'smooth' ? sm(u) : u;
      return a.map((v, k) => Array.isArray(v) ? v.map((w, j) => w + (b[k][j] - w) * e) : v + (b[k] - v) * e);
    }
  }
  return keys[keys.length - 1].slice(1);
}
export function objectPos(o, t, dur) {
  if (o.orbit) {
    const a = THREE.MathUtils.degToRad(o.orbit.start_deg + 360 * o.orbit.turns * t / dur), c = o.orbit.center;
    return [c[0] + o.orbit.radius * Math.sin(a), c[1], c[2] + o.orbit.radius * Math.cos(a)];
  }
  return interp(o.keys, t, o.ease || 'linear');
}
// an object's direction of travel on the floor at t (over +-0.6 s, clamped to the clip): [forward x, forward z]
export function heading(o, t, dur) {
  const a = objectPos(o, Math.max(0, t - 0.6), dur), b = objectPos(o, Math.min(dur, t + 0.6), dur);
  const dx = b[0] - a[0], dz = b[2] - a[2], n = Math.hypot(dx, dz) || 1; return [dx / n, dz / n];
}
// [forward, up, right] in the object's travel frame -> world point
function local(o, t, dur, [f, u, r]) {
  const p = objectPos(o, t, dur), [hx, hz] = heading(o, t, dur);   // right of travel = (-hz, hx)
  return [p[0] + f * hx - r * hz, p[1] + u, p[2] + f * hz + r * hx];
}
export function cameraAt(cam, t, spec) {
  if (cam.shots) {   // hard cuts between shots; each shot follows an object in its own travel frame
    // by frame number, so a start written as a rounded frame / fps (9.7917 for frame 235 at 24 fps) still cuts on that frame
    const fr = x => Math.round(x * (spec.fps || 24) + 1e-6), f = fr(t);
    const sh = cam.shots.find(s => f >= fr(s.start) && f < fr(s.end)) || cam.shots[cam.shots.length - 1];
    const byName = n => spec.objects.find(o => o.name === n);
    const extra = { fov: sh.fov_keys ? interp(sh.fov_keys, t)[0] : sh.fov, roll: sh.roll ? interp(sh.roll, t, 'linear')[0] : 0 };   // per-shot lens (deg) and roll (rad), optional
    if (sh.pos) return { shot: sh.name, pos: interp(sh.pos, t, cam.ease), look: interp(sh.look, t, cam.ease), ...extra };   // fixed in the world
    return { shot: sh.name, pos: local(byName(sh.anchor), t, spec.duration, interp(sh.offset, t, cam.ease)),
             look: local(byName(sh.look_at), t, spec.duration, interp(sh.look, t, cam.ease)), ...extra };
  }
  const [ang, r, h, look] = interp(cam.keys, t, cam.ease), a = THREE.MathUtils.degToRad(ang);
  return { pos: [r * Math.sin(a), h, r * Math.cos(a)], look };
}


// ---- real-sized low-poly stand-ins (spec 'model'); only the part in the object's colour is saturated, everything
// else (skin, hair, trousers, walls, legs, ground, hills, trees) stays below 30 % saturation so the colour metric
// (tools/frame-match.py: saturation > 0.3) still sees exactly one blob per object. Models face +z, feet / base at y = 0
// unless the object's key height says otherwise.
// look 'real' (scene.html?look=real): the same scene in natural colours and smooth shading, for a reference movie a video model
// should follow without copying signal colours or polygons; the calibration look stays the default (the metric needs it)
let REAL = false;
const REAL_COLORS = { 0x18a84a: 0x4d5a3c, 0xe0249a: 0x8c2f55, 0xff7a00: 0x7a5a3c, 0x7a3fb0: 0x5c5a52, 0xd62828: 0x7a3a2a, 0x1f4fd6: 0x4a5866,
  0x00b8d4: 0x5a6a6a, 0xf2c200: 0x8a7a3a, 0x2e2e2e: 0x4a3626, 0x4a5641: 0x2f4a22, 0x515c47: 0x34502a, 0x47513f: 0x2c4620, 0x4f5a45: 0x3a5530,
  0x8a8f74: 0x5a5238, 0x8f8676: 0x6a5a40, 0x5d6656: 0x4a5a3e };
const mat = (c, r = 0.8) => { let h = new THREE.Color(c).getHex(); if (REAL) h = REAL_COLORS[h] ?? h;
  return new THREE.MeshStandardMaterial({ color: h, roughness: r, flatShading: !REAL }); };
function seeded(n) { let x = n; return () => (x = (x * 16807) % 2147483647) / 2147483647; }
function box(w, h, d, m, x = 0, y = 0, z = 0) { const g = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); g.position.set(x, y, z); g.castShadow = g.receiveShadow = true; return g; }
function limb(len, r, m) {   // pivot at the top, hangs down
  const g = new THREE.Group(), b = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 0.85, len, 6), m);
  b.position.y = -len / 2; b.castShadow = true; g.add(b); return g;
}
const MODELS = {
  human(o) {   // 1.8 m, jacket in the object's colour
    const g = new THREE.Group(), jacket = mat(o.color), skin = mat(0xcfae9a), hair = mat(0x2e2e2e), pants = mat(0x3d4045);
    const legL = limb(0.9, 0.09, pants), legR = limb(0.9, 0.09, pants); legL.position.set(-0.12, 0.92, 0); legR.position.set(0.12, 0.92, 0);
    g.add(legL, legR, box(0.42, 0.6, 0.26, jacket, 0, 1.22, 0));
    const armL = limb(0.62, 0.065, jacket), armR = limb(0.62, 0.065, jacket); armL.position.set(-0.27, 1.5, 0); armR.position.set(0.27, 1.5, 0);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.13, 12, 8), skin); head.position.y = 1.67; head.castShadow = true;
    const hairM = new THREE.Mesh(new THREE.SphereGeometry(0.135, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2), hair); hairM.position.y = 1.69;
    const back = new THREE.Mesh(new THREE.SphereGeometry(0.136, 12, 8, Math.PI, Math.PI, 0, Math.PI * 0.72), hair); back.position.y = 1.67; hairM.add(back); back.position.y = -0.02;   // back of the head: hair, so a turn reads
    if (REAL) for (const x of [-0.045, 0.045]) g.add(box(0.03, 0.025, 0.02, mat(0x1a1410), x, 1.69, 0.12));   // eyes: shows which way they face
    if (REAL) g.add(box(0.03, 0.05, 0.04, skin, 0, 1.655, 0.13));
    g.add(armL, armR, head, hairM); g.userData = { legs: [legL, legR], arms: [armL, armR], stride: 1.6, bob: 0.05 };
    if (o.ski) {   // snow scene: two skis under the boots, a pole in each hand trailing back, a dark beanie; no leg swing (he glides)
      const ski = mat(0xb8382c, 0.4), pole = mat(0x2a2a2e, 0.4);
      for (const x of [-0.12, 0.12]) g.add(box(0.09, 0.03, 1.7, ski, x, 0.015, 0.12));
      for (const A of [armL, armR]) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1.15, 6), pole); c.rotation.x = 0.5;
        c.position.set(0, -0.62 - 0.575 * Math.cos(0.5), -0.575 * Math.sin(0.5)); c.castShadow = true; A.add(c); }
      const beanie = new THREE.Mesh(new THREE.SphereGeometry(0.14, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2), mat(0x2c3440, 1)); beanie.position.y = 1.7; g.add(beanie);
      g.userData.stride = 1e9; g.userData.bob = 0;
    }
    return g;
  },
  robot(o) {   // Bolt, the robot of the character swap: ~1.45 m, an off-white egg head with ONE big
    // camera-lens eye glowing cyan under a half-closed lid, brass goggles on the forehead, a bent antenna with a red light, a round torso and
    // shoulder pads in worn raspberry (the object's colour) with a yellow lightning bolt, graphite joints, three-fingered hands, a satchel
    // on a strap; the eye only on the front so a turn reads
    const g = new THREE.Group(), shell = mat(0xdcd6ca, 0.45), dark = mat(0x34363a, 0.6), red = mat(o.color, 0.6), brass = mat(0xa8803c, 0.35),
      canvas = mat(0x9a8a68, 1), bolt = mat(0xd8b43a, 0.6);
    const glow = new THREE.MeshStandardMaterial({ color: 0x66e6ff, emissive: 0x2ab8d8, emissiveIntensity: 1.0, roughness: 0.15 });
    const redLight = new THREE.MeshStandardMaterial({ color: 0xff5a7a, emissive: 0xd8204a, emissiveIntensity: 1.0 });
    const sph = (r, m, x, y, z, sx = 1, sy = 1, sz = 1) => { const k = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 14), m); k.position.set(x, y, z); k.scale.set(sx, sy, sz); k.castShadow = true; return k; };
    const cyl = (r, h, m, x, y, z, rx = 0, rz = 0) => { const k = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 24), m); k.position.set(x, y, z); k.rotation.set(rx, 0, rz); return k; };
    const legL = limb(0.42, 0.08, dark), legR = limb(0.42, 0.08, dark); legL.position.set(-0.15, 0.5, 0); legR.position.set(0.15, 0.5, 0);
    legL.add(box(0.2, 0.13, 0.3, red, 0, -0.44, 0.04)); legR.add(box(0.2, 0.13, 0.3, red, 0, -0.44, 0.04));   // boots
    const torso = sph(0.3, red, 0, 0.8, 0, 1.15, 1.05, 1.0), belly = box(0.34, 0.08, 0.3, dark, 0, 0.5, 0);
    const padL = sph(0.13, red, -0.37, 1.0, 0, 1, 0.8, 1), padR = sph(0.13, red, 0.37, 1.0, 0, 1, 0.8, 1);
    const armL = limb(0.42, 0.055, dark), armR = limb(0.42, 0.055, dark); armL.position.set(-0.42, 0.97, 0); armR.position.set(0.42, 0.97, 0);
    for (const A of [armL, armR]) for (const fx of [-0.035, 0, 0.035]) A.add(box(0.025, 0.1, 0.03, dark, fx, -0.48, 0.02));   // three fingers
    const b1 = box(0.05, 0.13, 0.012, bolt, 0.05, 0.9, 0.305), b2 = box(0.05, 0.13, 0.012, bolt, 0.02, 0.8, 0.31); b1.rotation.z = -0.5; b2.rotation.z = -0.5;   // lightning bolt
    const strap = box(0.06, 0.8, 0.015, canvas, 0, 0.8, 0.3); strap.rotation.z = 0.75; const bag = box(0.2, 0.17, 0.09, canvas, -0.33, 0.55, 0.12);
    const head = sph(0.24, shell, 0, 1.27, 0, 1, 1.25, 0.95);
    const ring = cyl(0.105, 0.05, dark, 0, 1.24, 0.2, Math.PI / 2), eye = cyl(0.075, 0.03, glow, 0, 1.24, 0.228, Math.PI / 2);
    const lid = sph(0.118, shell, 0, 1.3, 0.2, 1, 0.42, 0.5);   // half-closed lid over the top of the lens: curious, a bit cheeky
    const gL = new THREE.Mesh(new THREE.TorusGeometry(0.055, 0.02, 8, 20), brass), gR = gL.clone(); gL.position.set(-0.08, 1.45, 0.16); gR.position.set(0.08, 1.45, 0.16);
    gL.rotation.x = gR.rotation.x = -0.6; const gStrap = new THREE.Mesh(new THREE.TorusGeometry(0.228, 0.014, 6, 32), mat(0x4a3a2a, 1)); gStrap.position.y = 1.42; gStrap.rotation.x = Math.PI / 2 - 0.25;
    const ant = cyl(0.012, 0.2, dark, 0.06, 1.62, -0.02, 0, -0.35), light = sph(0.035, redLight, 0.1, 1.72, -0.02);
    g.add(legL, legR, torso, belly, padL, padR, armL, armR, b1, b2, strap, bag, head, ring, eye, lid, gL, gR, gStrap, ant, light);
    g.userData = { legs: [legL, legR], arms: [armL, armR], stride: 1.0, bob: 0.05 };
    if (o.board) {   // snow scene: Bolt rides a small snowboard (he could never keep up running)
      const b = box(0.34, 0.04, 1.25, mat(0x2a7a8a, 0.4), 0, 0.02, 0.04); g.add(b); for (const L of [legL, legR]) L.position.y = 0.54;
      g.userData.stride = 1e9; g.userData.bob = 0;
    }
    return g;
  },
  skier(o) {   // ski scene (copy of the spot): a woman ski racer in a tight blue race suit; blue helmet, orange goggles, blonde braid,
    // red poles, skis; faces +z. ud.pose(get) poses her each frame from the object's key channels (all optional):
    //   pose_keys  [t, crouch 0..1 (0 = standing tall, 1 = deep tuck), arms_out 0..1 (poles planted wide), reach 0..1 (right arm
    //              reaches out to her right with the pole, the push-off)]
    //   twist_keys [t, rad]  upper body turned against the hips (+ = toward her left)
    //   head_keys  [t, rad]  head turned on the neck (+ = toward her left);  pitch_keys [t, rad] head up (+) / down (-)
    //   mouth_keys [t, 0..1] jaw drop (shock)
    const g = new THREE.Group(), suit = mat(0x22407a, 0.5), stripeR = mat(0xc8322c, 0.5), stripeW = mat(0xe8e8ec, 0.5), skin = mat(0xd8b49c, 0.7),
      helmet = mat(0x2a6ad0, 0.25), lens = new THREE.MeshStandardMaterial({ color: 0xd8642a, roughness: 0.1, metalness: 0.5 }), hair = mat(0xc8a868, 1), red = mat(0xc8322c, 0.4),
      dark = mat(0x1a1a1a, 0.6), lip = mat(0x9a5a52, 0.7), inside = mat(0x3a1414, 0.9);
    const TH = 0.44, SH = 0.44, BOOT = 0.1;
    const hip = new THREE.Group(); g.add(hip);
    const legs = [];
    for (const x of [-0.11, 0.11]) {
      const th = limb(TH, 0.085, suit); th.position.set(x, 0, 0);
      const sh = limb(SH, 0.068, suit); sh.position.y = -TH; th.add(sh);
      const boot = box(0.13, 0.2, 0.3, mat(0x2a2a30, 0.4), 0, -SH, 0.04); sh.add(boot);
      hip.add(th); legs.push({ th, sh, boot, x });
    }
    const pelvis = box(0.34, 0.16, 0.22, suit, 0, 0.02, 0); hip.add(pelvis);
    const torso = new THREE.Group(); hip.add(torso);
    torso.add(box(0.36, 0.52, 0.23, suit, 0, 0.3, 0), box(0.37, 0.045, 0.24, stripeR, 0, 0.44, 0.004), box(0.37, 0.025, 0.24, stripeW, 0, 0.4, 0.004),
      box(0.04, 0.4, 0.01, stripeW, 0, 0.3, 0.118));   // the white zip line down the front
    const arms = [], poles = [];
    for (const s of [-1, 1]) {   // s = -1: her right (-x), +1: her left (+x)
      const sho = new THREE.Group(); sho.position.set(s * 0.21, 0.52, 0); torso.add(sho);
      const up = limb(0.29, 0.055, suit); sho.add(up);
      const fore = limb(0.27, 0.048, suit); fore.position.y = -0.29; up.add(fore);
      fore.add(box(0.1, 0.11, 0.1, dark, 0, -0.29, 0), box(0.1, 0.03, 0.105, red, 0, -0.25, 0));   // glove with a red cuff
      const pole = new THREE.Group(); pole.position.y = -0.3; fore.add(pole);
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.009, 1.15, 6), red); shaft.position.y = -0.5; shaft.castShadow = true; pole.add(shaft);
      arms.push({ up, fore, s }); poles.push(pole);
    }
    const neck = limb(0.12, 0.055, skin); neck.position.set(0, 0.6, 0.0); neck.rotation.x = Math.PI; torso.add(neck);   // points up
    const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.085, 0.08, 10), suit); collar.position.set(0, 0.6, 0); torso.add(collar);
    const head = new THREE.Group(); head.position.set(0, 0.74, 0.01); torso.add(head);
    const face = new THREE.Mesh(new THREE.SphereGeometry(0.1, 18, 14), skin); face.scale.set(0.98, 1.12, 1.1); face.position.set(0, -0.025, 0.03); head.add(face);
    const hel = new THREE.Mesh(new THREE.SphereGeometry(0.135, 20, 14, 0, Math.PI * 2, 0, Math.PI * 0.56), helmet); hel.position.y = 0.035; hel.scale.set(1, 1, 1.05); head.add(hel);
    const helBack = new THREE.Mesh(new THREE.SphereGeometry(0.133, 16, 10, Math.PI * 0.75, Math.PI * 1.5, Math.PI * 0.45, Math.PI * 0.25), helmet); helBack.position.y = 0.035; head.add(helBack);   // covers the ears and back
    // wraparound goggles: curved orange lens on a dark frame around the front of the helmet, strap round the back
    const arc = (r, hgt, m, th = Math.PI * 0.85) => { const c = new THREE.Mesh(new THREE.CylinderGeometry(r, r, hgt, 24, 1, true, -th / 2, th), m); c.castShadow = true; return c; };
    lens.side = THREE.DoubleSide;
    const gogFrame = arc(0.139, 0.125, dark), gog = arc(0.142, 0.105, lens, Math.PI * 0.75); gogFrame.position.set(0, 0.008, 0.012); gog.position.set(0, 0.008, 0.012);
    const strap = arc(0.137, 0.022, dark, Math.PI * 2); strap.position.y = 0.035;
    const nose = box(0.03, 0.035, 0.035, skin, 0, -0.045, 0.14);
    const braid = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.014, 0.36, 6), hair); braid.position.set(0.04, 0.6, -0.15); braid.rotation.x = 0.25; torso.add(braid);   // on her back, so the head box is helmet + face only
    const mouth = new THREE.Group(); mouth.position.set(0, -0.085, 0.124); head.add(mouth);
    const gap = box(0.042, 0.02, 0.01, inside, 0, 0, 0); const upper = box(0.05, 0.01, 0.012, lip, 0, 0.012, 0.002), lower = box(0.048, 0.012, 0.012, lip, 0, -0.012, 0.002);
    mouth.add(gap, upper, lower);
    head.add(gogFrame, gog, strap, nose);
    const skis = [];
    for (const x of [-0.11, 0.11]) { const k = box(0.08, 0.025, 1.65, red, x, 0.013, 0.1); g.add(k); skis.push(k); }
    const pose = get => {   // get(name) -> interpolated key row (without t) or null
      const P = get('pose_keys') || [0.4, 0, 0], c = P[0], out = P[1] || 0, reach = P[2] || 0;
      const k = 0.2 + 0.85 * c, sAng = 0.12 + 0.55 * c;   // thigh forward from vertical, shin forward lean (knee ahead of ankle)
      const hipY = BOOT + SH * Math.cos(sAng) + TH * Math.cos(k), hipZ = SH * Math.sin(sAng) - TH * Math.sin(k);
      const stance = 0.11 + 0.1 * out;
      hip.position.set(0, hipY, hipZ);
      for (const L of legs) {
        const sx = Math.sign(L.x); L.th.position.x = sx * 0.1; L.th.rotation.set(-k, 0, sx * (stance - 0.11) * 0.9);
        L.sh.rotation.x = k + sAng; L.boot.rotation.x = -sAng;
      }
      skis.forEach((s, i) => { s.position.x = (i ? 1 : -1) * stance; });
      const lean = 0.08 + 0.75 * c;   // torso pitched forward
      const tw = get('twist_keys')?.[0] || 0;
      torso.rotation.set(lean, tw, 0, 'YXZ');
      for (const A of arms) {   // arms: forward and down; arms_out spreads them; reach swings her left arm out to her left
        const r = A.s < 0 ? reach : 0;
        A.up.rotation.set(-0.35 - 0.5 * c - 0.3 * out + 0.2 * r, 0, A.s * (0.12 + 0.55 * out + 1.0 * r));
        A.fore.rotation.set(-0.7 - 0.4 * c + 0.5 * out + 0.55 * r, 0, 0);
      }
      poles.forEach((p, i) => {   // keep the pole pointing down and back in the world, tips out when arms_out
        const A = arms[i], r = A.s < 0 ? reach : 0;
        const ax = lean + A.up.rotation.x + A.fore.rotation.x;
        p.rotation.set(0.35 - ax + 0.3 * r, 0, -A.s * (0.12 + 0.55 * out + 1.0 * r) + A.s * (0.25 * out));
      });
      const hy = get('head_keys')?.[0] || 0, hp = get('pitch_keys')?.[0] || 0;
      head.rotation.set(-lean - hp, hy, 0, 'YXZ');   // keeps the face level against the lean, then pitch
      const m = get('mouth_keys')?.[0] ?? 0.15;
      gap.scale.y = 0.3 + 1.3 * m; lower.position.y = -0.012 - 0.014 * m; gap.position.y = -0.007 * m;
    };
    g.userData = { legs: [], arms: [], stride: 1e9, bob: 0, head, pose }; pose(() => null); return g;
  },
  raptor(o) {   // ski scene: a raptor, ~1.6 m to the top of the head, ~3.5 m long; grey-blue skin with darker stripes; runs on two legs
    const g = new THREE.Group(), skin = mat(0x58626a, 0.7), dark = mat(0x2e3438, 0.8), tooth = mat(0xe8e4da), body = new THREE.Group();
    const torso = new THREE.Mesh(new THREE.SphereGeometry(1, 12, 8), skin); torso.scale.set(0.28, 0.32, 0.75); torso.position.set(0, 1.05, 0); torso.castShadow = true;
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.16, 0.6, 8), skin); neck.position.set(0, 1.35, 0.72); neck.rotation.x = 0.7; neck.castShadow = true;
    const head = box(0.2, 0.2, 0.45, skin, 0, 1.58, 0.98), jaw = box(0.17, 0.07, 0.38, skin, 0, 1.44, 0.98); jaw.rotation.x = 0.3;
    const teeth = box(0.18, 0.04, 0.3, tooth, 0, 1.49, 1.02), eyes = box(0.22, 0.04, 0.05, mat(0xd8b040, 0.3), 0, 1.63, 1.0);
    const tail = new THREE.Mesh(new THREE.ConeGeometry(0.2, 1.9, 8), skin); tail.rotation.x = -Math.PI / 2 - 0.1; tail.position.set(0, 1.1, -1.55); tail.castShadow = true;
    body.add(torso, neck, head, jaw, teeth, eyes, tail);
    for (let i = 0; i < 4; i++) body.add(box(0.5, 0.04, 0.07, dark, 0, 1.33 - i * 0.02, -0.35 + i * 0.25));   // stripes over the back
    for (const s of [-1, 1]) { const a = limb(0.35, 0.035, skin); a.position.set(s * 0.18, 1.12, 0.5); a.rotation.x = -0.8; body.add(a); }   // small clawed arms
    const legs = [];
    for (const x of [-0.17, 0.17]) {
      const L = new THREE.Group(), th = limb(0.5, 0.09, skin), sh = limb(0.5, 0.05, skin); sh.position.y = -0.5; sh.rotation.x = -0.7; th.add(sh);
      sh.add(box(0.1, 0.06, 0.28, dark, 0, -0.5, 0.1)); th.rotation.x = 0.35; L.add(th); L.position.set(x, 1.0, 0); g.add(L); legs.push(L);
    }
    g.add(body); g.userData = { legs, arms: [], stride: 1.8, bob: 0.08, body }; return g;
  },
  flagpole(o) {   // a 4 m pole with a big red flag; keys keep it in the clearing only before 5.5 s (storybook page 1)
    const g = new THREE.Group(), pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 4, 6), mat(0x3a3a3a)); pole.position.y = 2; pole.castShadow = true;
    g.add(pole, box(1.4, 0.9, 0.04, mat(0xc81e2a, 0.7), 0.72, 3.5, 0)); return g;
  },
  balloon(o) {   // a yellow hot-air balloon with orange bands and a basket, envelope 5 m wide; keys put it in the sky only from 6 s
    const g = new THREE.Group(), env = new THREE.Mesh(new THREE.SphereGeometry(2.5, 24, 16), mat(0xf2c230, 0.6)); env.scale.y = 1.2; env.position.y = 4.2;
    for (const y of [3.4, 5.0]) { const b = new THREE.Mesh(new THREE.TorusGeometry(2.42, 0.18, 8, 32), mat(0xe06a1a, 0.6)); b.rotation.x = Math.PI / 2; b.position.y = y; g.add(b); }
    g.add(env, box(0.9, 0.7, 0.9, mat(0x7a5a3a, 1), 0, 0.35, 0)); return g;
  },
  trex(o) {   // hips 2.2 m, head ~3.3 m, ~8 m nose to tail, in the object's colour (belly / teeth neutral)
    const g = new THREE.Group(), skin = mat(o.color), dark = mat(0x3a3a3a), tooth = mat(0xe8e4da), body = new THREE.Group();
    const torso = new THREE.Mesh(new THREE.SphereGeometry(1, 10, 8), skin); torso.scale.set(0.9, 0.95, 1.9); torso.position.set(0, 2.5, 0.3); torso.rotation.x = -0.15;
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.6, 1.2, 8), skin); neck.position.set(0, 3.0, 2.0); neck.rotation.x = 0.9;
    const head = box(0.75, 0.75, 1.5, skin, 0, 3.35, 2.75); const jaw = box(0.65, 0.22, 1.3, skin, 0, 2.9, 2.75); jaw.rotation.x = 0.18;
    const teeth = box(0.68, 0.1, 1.1, tooth, 0, 3.0, 2.95);
    const eyeW = mat(0xe6e2d0), eyeL = box(0.06, 0.3, 0.38, eyeW, -0.385, 3.5, 3.05), eyeR = box(0.06, 0.3, 0.38, eyeW, 0.385, 3.5, 3.05);
    const pupL = box(0.03, 0.26, 0.09, dark, -0.415, 3.5, 3.08), pupR = box(0.03, 0.26, 0.09, dark, 0.415, 3.5, 3.08);
    const browL = box(0.12, 0.08, 0.4, skin, -0.36, 3.64, 3.0), browR = box(0.12, 0.08, 0.4, skin, 0.36, 3.64, 3.0);
    const tail = new THREE.Mesh(new THREE.ConeGeometry(0.6, 4.2, 8), skin); tail.rotation.x = -Math.PI / 2 - 0.12; tail.position.set(0, 2.45, -3.3);
    const armL = limb(0.6, 0.08, skin), armR = limb(0.6, 0.08, skin); armL.position.set(-0.55, 2.5, 1.5); armR.position.set(0.55, 2.5, 1.5); armL.rotation.x = armR.rotation.x = -0.9;
    for (const m of [torso, neck, tail]) m.castShadow = true;
    body.add(torso, neck, head, jaw, teeth, eyeL, eyeR, pupL, pupR, browL, browR, tail, armL, armR);
    if (o.head === 'v6') {   // head 'v6': a head that reads as a T-rex, not a box — tapered snout, open jaw, rows of teeth, nostrils (eyes stay where the reveal expects them)
      body.remove(jaw, teeth); const gum = mat(0x5a2424, 1);
      const snout = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.36, 1.15, 8), skin); snout.rotation.x = Math.PI / 2; snout.position.set(0, 3.36, 4.0); snout.scale.x = 1.1; snout.castShadow = true;
      const mouth = box(0.5, 0.06, 1.9, gum, 0, 3.08, 3.45);
      const jawG = new THREE.Group(); jawG.position.set(0, 3.0, 2.3); jawG.rotation.x = 0.38;   // hinge at the back, opened
      const lj = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.3, 2.05, 8), skin); lj.rotation.x = Math.PI / 2; lj.position.set(0, -0.1, 1.02); lj.scale.x = 1.15; lj.castShadow = true; jawG.add(lj);
      const cone = (r, h) => new THREE.Mesh(new THREE.ConeGeometry(r, h, 6), tooth);
      for (let i = 0; i < 7; i++) {
        const z = 2.75 + i * 0.25, w = 0.3 - i * 0.012;
        for (const s of [-1, 1]) {
          const up = cone(0.045, 0.17); up.rotation.x = Math.PI; up.position.set(s * w, 3.0, z); body.add(up);   // upper teeth point down
          const lo = cone(0.04, 0.14); lo.position.set(s * (w - 0.04), 0.04, z - 2.3 + 0.05); jawG.add(lo);    // lower teeth point up
        }
      }
      const nL = box(0.06, 0.04, 0.06, dark, -0.1, 3.56, 4.5), nR = box(0.06, 0.04, 0.06, dark, 0.1, 3.56, 4.5);
      body.add(snout, mouth, jawG, nL, nR); g.userData.jawG = jawG;
    }
    const legL = new THREE.Group(), legR = new THREE.Group();
    for (const [L, x] of [[legL, -0.6], [legR, 0.6]]) {
      const thigh = limb(1.3, 0.32, skin), shin = limb(1.1, 0.18, skin); shin.position.y = -1.25; shin.rotation.x = -0.5; thigh.add(shin);
      const foot = box(0.4, 0.15, 0.7, skin, 0, -1.05, 0.25); shin.add(foot); L.add(thigh); L.position.set(x, 2.3, 0); thigh.rotation.x = 0.25;
    }
    g.add(body, legL, legR); g.userData = { legs: [legL, legR], arms: [], stride: 4.2, bob: 0.12, body, jaw: g.userData.jawG, hipY: 2.3 }; return g;
  },
  hut(o) {   // 3.4 m square, walls 2.2 m (neutral), pyramid roof in the object's colour; key height = roof blob centre
    const g = new THREE.Group(), y0 = -o.keys[0][2];
    g.add(box(3.0, 2.2, 3.0, mat(0xb8ad98), 0, y0 + 1.1, 0), box(0.8, 1.6, 0.05, mat(0x55504a), 0.6, y0 + 0.8, 1.52));
    const roof = new THREE.Mesh(new THREE.ConeGeometry(2.4, 1.0, 4), mat(o.color)); roof.rotation.y = Math.PI / 4; roof.position.y = y0 + 2.7; roof.castShadow = true; g.add(roof); return g;
  },
  tank(o) {   // round water tank 2.4 m wide, 2.2 m tall, in the object's colour, grey lid
    const g = new THREE.Group(), y0 = -o.keys[0][2], t = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.2, 2.2, 24), mat(o.color, 0.5));
    t.position.y = y0 + 1.1; t.castShadow = t.receiveShadow = true;
    const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 1.25, 0.3, 24), mat(0x8a8d90)); lid.position.y = y0 + 2.35; g.add(t, lid); return g;
  },
  pylon(o) {   // 1.5 m warning pylon in the object's colour on a black base plate
    const g = new THREE.Group(), y0 = -o.keys[0][2], c = new THREE.Mesh(new THREE.ConeGeometry(0.35, 1.5, 16), mat(o.color, 0.5));
    c.position.y = y0 + 0.8; c.castShadow = true; g.add(c, box(0.8, 0.06, 0.8, mat(0x1a1a1a), 0, y0 + 0.03, 0)); return g;
  },
  spire(o) {   // 9 m rock spire, jagged, in the object's (purple-grey) colour
    const g = new THREE.Group(), y0 = -o.keys[0][2], geo = new THREE.CylinderGeometry(0.1, 1.4, 9, 7, 6), r = seeded(7), pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) { const y = pos.getY(i); if (y > 4.4) continue; const k = 1 + (r() - 0.5) * 0.35; pos.setX(i, pos.getX(i) * k); pos.setZ(i, pos.getZ(i) * k); }
    geo.computeVertexNormals(); const m = new THREE.Mesh(geo, mat(o.color, 1)); m.position.y = y0 + 4.5; m.castShadow = m.receiveShadow = true; g.add(m); return g;
  },
  tower(o) {   // 6.5 m watchtower: grey steel legs, cabin + roof in the object's colour; key height = cabin centre
    const g = new THREE.Group(), y0 = -o.keys[0][2], steel = mat(0x6f7479), c = mat(o.color, 0.5);
    for (const [x, z] of [[-0.8, -0.8], [0.8, -0.8], [-0.8, 0.8], [0.8, 0.8]]) g.add(box(0.12, 4.5, 0.12, steel, x, y0 + 2.25, z));
    g.add(box(2.0, 1.2, 2.0, c, 0, y0 + 5.1, 0));
    const roof = new THREE.Mesh(new THREE.ConeGeometry(1.6, 0.8, 4), c); roof.rotation.y = Math.PI / 4; roof.position.y = y0 + 6.1; roof.castShadow = true; g.add(roof); return g;
  },
};
const PROPS = {
  flag(pr) {   // a red flag on a pole, 1.6 m above pr.y (on top of the watchtower roof) — not named in any prompt
    const g = new THREE.Group(), pole = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 1.6, 6), mat(0x3a3a3a)); pole.position.y = pr.y + 0.8;
    g.add(pole, box(0.9, 0.55, 0.03, mat(0xc81e2a, 0.7), 0.47, pr.y + 1.3, 0)); return g;
  },
  leaves(pr) {   // one leafy clump at a free 3D spot [x, y, z], radius pr.size (frames the T-rex's eye)
    const g = new THREE.Group(), c = new THREE.Mesh(new THREE.IcosahedronGeometry(pr.size, 1), mat(0x4a5641, 1));
    c.position.y = pr.y; c.castShadow = true; g.add(c); return g;
  },
  bigtree(pr) {   // old jungle tree: 2.4 m thick trunk, canopy from 4.5 m (all desaturated)
    const g = new THREE.Group(), bark = mat(0x4e4a44, 1), leaf = mat(0x47513f, 1), r = seeded(23);
    const t = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 1.4, 6, 9), bark); t.position.y = 3; t.castShadow = t.receiveShadow = true; g.add(t);
    for (let i = 0; i < 7; i++) { const c = new THREE.Mesh(new THREE.IcosahedronGeometry(2.2 + r() * 1.2, 0), leaf);
      c.position.set((r() - 0.5) * 5, 6.2 + r() * 2.5, (r() - 0.5) * 5); c.castShadow = true; g.add(c); }
    return g;
  },
  bush(pr) {   // dense bush, pr.size m tall
    const g = new THREE.Group(), leaf = mat(0x515c47, 1), r = seeded(Math.round(pr.pos[0] * 100 + pr.pos[1] * 7) & 0xffff || 5), h = pr.size || 2.5;
    for (let i = 0; i < 4; i++) { const c = new THREE.Mesh(new THREE.IcosahedronGeometry(h * (0.45 + r() * 0.15), 0), leaf);
      c.position.set((r() - 0.5) * h * 0.6, h * (0.4 + r() * 0.15), (r() - 0.5) * h * 0.6); c.castShadow = true; g.add(c); }
    return g;
  },
};
function parkWorld(scene, F) {   // desaturated olive ground, hazy sky, low hills and trees around (all < 30 % saturation)
  const sky = REAL ? 0xb8ccd8 : 0xcdd8e2; scene.background = new THREE.Color(sky); scene.fog = new THREE.Fog(sky, REAL ? 25 : 35, 140);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(F, F, 40, 40), mat(0x8a8f74, 1)); ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
  const r = seeded(11), dirt = mat(0x8f8676, 1);
  for (let i = 0; i < 14; i++) { const d = new THREE.Mesh(new THREE.CircleGeometry(1 + r() * 2.5, 9), dirt); d.rotation.x = -Math.PI / 2; d.position.set((r() - 0.5) * 34, 0.01, (r() - 0.5) * 22); d.receiveShadow = true; scene.add(d); }
  const hill = mat(0x5d6656, 1);
  for (let i = 0; i < 16; i++) { const a = i / 16 * Math.PI * 2, R = 55 + r() * 15, h = 8 + r() * 14;
    const m = new THREE.Mesh(new THREE.ConeGeometry(14 + r() * 10, h, 7), hill); m.position.set(Math.sin(a) * R, h / 2 - 1, Math.cos(a) * R); scene.add(m); }
  const trunk = mat(0x5a544c), leaf = mat(0x4f5a45, 1);
  for (let i = 0; i < 60; i++) { const a = r() * Math.PI * 2, R = 18 + r() * 24, x = Math.sin(a) * R, z = Math.cos(a) * R - 4, s = 0.8 + r() * 0.8;
    if (z > -8 && x > -34 && x < 16) continue;   // trees only behind and far to the sides: keep the action area and the camera side open
    const t = box(0.3 * s, 2.2 * s, 0.3 * s, trunk, x, 1.1 * s, z), c = new THREE.Mesh(new THREE.IcosahedronGeometry(1.6 * s, 0), leaf);
    c.position.set(x, 2.9 * s, z); c.castShadow = true; scene.add(t, c); }
}

function snowWorld(scene, F, slope, half = 9, extra = [], clear = []) {   // clear: [[x, z, r]] circles kept free of the random forest   // a ski run in overcast light: white ground falling toward +z (height -slope*z), pine forest both sides
  const sky = 0xc9d1d8; scene.background = new THREE.Color(sky); scene.fog = new THREE.Fog(sky, 30, 150);
  const a = Math.atan(slope), ground = new THREE.Mesh(new THREE.PlaneGeometry(F, F, 60, 60), mat(0xeef1f4, 1));
  ground.rotation.x = -Math.PI / 2 + a; ground.receiveShadow = true; scene.add(ground);
  const r = seeded(31), trunk = mat(0x4a3a2a, 1), needles = mat(0x2a4232, 1), snow = mat(0xe8ecef, 1);
  const pine = (x, z, s) => { const y = -slope * z, t = box(0.35 * s, 2 * s, 0.35 * s, trunk, x, y + 1 * s, z); scene.add(t);
    for (let k = 0; k < 4; k++) { const c = new THREE.Mesh(new THREE.ConeGeometry((2.0 - k * 0.42) * s, 2.6 * s, 8), needles);
      c.position.set(x, y + (2.4 + k * 1.6) * s, z); c.castShadow = true; scene.add(c);
      if (k < 3) { const sc = new THREE.Mesh(new THREE.ConeGeometry((1.2 - k * 0.3) * s, 0.5 * s, 8), snow); sc.position.set(x, y + (3.5 + k * 1.6) * s, z); scene.add(sc); } } };
  for (const [x, z, sc] of extra) pine(x, z, sc);   // hand-placed pines (e.g. around a T-rex)
  for (let i = 0; i < 520; i++) { const side = r() < 0.5 ? -1 : 1, x = side * (half + Math.pow(r(), 1.6) * 45), z = -80 + r() * 160, s = 0.8 + r() * 0.7;
    if (!clear.some(([cx, cz, cr]) => Math.hypot(x - cx, z - cz) < cr)) pine(x, z, s); }   // same random draws either way, so other trees stay put
}

export function buildScene(W, Hh, spec) {
  REAL = spec.look === 'real';
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(W, Hh); renderer.setPixelRatio(1);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xdfe6ee);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x888888, 1.2));
  const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(-6, 12, 8); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -26, right: 26, top: 26, bottom: -26 });
  scene.add(sun);

  const F = spec.floor || 20;   // floor size in metres 
  for (const pr of spec.props || []) { const g = PROPS[pr.model](pr); g.position.set(pr.pos[0], 0, pr.pos[1]); scene.add(g); }   // scenery the metric ignores
  if (spec.world === 'snow') { snowWorld(scene, 400, spec.slope || 0.25, spec.run_half || 9, spec.pines || [], spec.clearings || []); sun.position.set(-8, 20, 6); sun.intensity = 1.2; }
  else if (spec.world === 'park') { parkWorld(scene, Math.max(F, 300)); sun.position.set(-14, 7, 6); }   // low sun: long shadows show the figures' outlines from above
  else {
    // floor: white, 20 x 20 m, 1 m grid, thick black x and z axes
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(F, F), new THREE.MeshStandardMaterial({ color: 0xf4f4f4, roughness: 1 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
    const grid = new THREE.GridHelper(F, F, 0x000000, 0x444444); grid.position.y = 0.002; scene.add(grid);
    const axisM = new THREE.MeshBasicMaterial({ color: 0x000000 });
    const ax = new THREE.Mesh(new THREE.BoxGeometry(F, 0.01, 0.06), axisM); ax.position.y = 0.004; scene.add(ax);
    const az = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.01, F), axisM); az.position.y = 0.004; scene.add(az);

  }
  const geo = o => ({
    box: () => new THREE.BoxGeometry(...o.size),
    sphere: () => new THREE.SphereGeometry(o.size[0], 32, 16),
    cone: () => new THREE.ConeGeometry(o.size[0], o.size[1], 32),
    cylinder: () => new THREE.CylinderGeometry(o.size[0], o.size[0], o.size[1], 24),
  })[o.shape]();
  const items = spec.objects.map(o => {
    if (o.model) { const m = MODELS[o.model](o); if (o.scale) { m.scale.setScalar(o.scale); m.userData.stride *= o.scale; } scene.add(m); return { o, m }; }   // scale: 1.4 = a real-sized T-rex
    const m = new THREE.Mesh(geo(o), new THREE.MeshStandardMaterial({ color: o.color, roughness: 0.6 }));
    m.castShadow = m.receiveShadow = true; scene.add(m); return { o, m };
  });
  // distance an object has travelled by time t (drives the run cycle of people and the T-rex)
  const travelled = (o, t) => { let d = 0, q = objectPos(o, 0, spec.duration); for (let u = 0.02; u <= t + 1e-9; u += 0.02) { const p = objectPos(o, u, spec.duration); d += Math.hypot(p[0] - q[0], p[2] - q[2]); q = p; } return d; };

  const camera = new THREE.PerspectiveCamera(spec.camera.fov, W / Hh, 0.1, spec.far || Math.max(400, F * 1.5));   // far: draw distance (m)
  if (spec.fog) scene.fog = new THREE.Fog(scene.background, spec.fog[0], spec.fog[1]);   // fog [near, far] in metres: haze for a landscape
  function paint(f) {
    const t = f / spec.fps;
    for (const { o, m } of items) {
      const p = objectPos(o, t, spec.duration); m.position.set(...p);
      const ud = m.userData;
      if (ud.legs) {   // face the direction of travel (or o.face while standing), swing legs and arms with the distance run
        const a = objectPos(o, Math.max(0, t - 0.1), spec.duration), b = objectPos(o, Math.min(spec.duration, t + 0.1), spec.duration);
        const v = Math.hypot(b[0] - a[0], b[2] - a[2]) / 0.2, fk = o.face_keys ? interp(o.face_keys, t) : null;   // face_keys [t, hx, hz]: turn while standing
        const [hx, hz] = v > 0.3 ? heading(o, t, spec.duration) : fk ? [fk[0] / (Math.hypot(...fk) || 1), fk[1] / (Math.hypot(...fk) || 1)] : (o.face || [1, 0]);
        m.rotation.set(0, o.yaw_keys ? interp(o.yaw_keys, t)[0] : Math.atan2(hx, hz), 0);
        if (o.scale_keys) m.scale.setScalar(interp(o.scale_keys, t)[0]);                    // scale_keys [t, s]: a per-shot size (the AI guide needs screen size, not one true size)   // yaw_keys [t, rad]: staged facing, overrides travel
        if (ud.pose) ud.pose(k => o[k] ? interp(o[k], t) : null);                         // the skier poses herself from her key channels
        else if (ud.head && o.head_keys) ud.head.rotation.y = interp(o.head_keys, t)[0];     // head_keys [t, rad]: look over a shoulder
        if (ud.jaw && o.jaw_keys) ud.jaw.rotation.x = interp(o.jaw_keys, t)[0];              // jaw_keys [t, rad]: open the mouth
        const run = Math.min(1, v / 2.5), ph = travelled(o, t) / ud.stride * Math.PI * 2, sw = Math.sin(ph) * 0.75 * run;
        if (ud.legs.length) { ud.legs[0].rotation.x = sw; ud.legs[1].rotation.x = -sw; }   // the skier has no leg swing
        ud.arms.forEach((g, i) => { g.rotation.x = (i ? sw : -sw) * 1.1 - 0.15 * run; });
        m.position.y = p[1] + Math.abs(Math.cos(ph)) * ud.bob * run;
        if (ud.body) { const ln = o.lean_keys ? interp(o.lean_keys, t)[0] : 0, hip = ud.hipY || 0;   // lean_keys [t, rad]: tip the body forward about the hips (a T-rex lowering its head)
          ud.body.rotation.x = 0.06 * run + ln; ud.body.position.set(0, hip * (1 - Math.cos(ln)), -hip * Math.sin(ln)); }
      }
      if (!ud.legs && o.yaw_keys) m.rotation.set(0, interp(o.yaw_keys, t)[0], 0);        // blocks can be turned and resized too
      if (!ud.legs && o.rot_keys) { const [rx, ry, rz] = interp(o.rot_keys, t); m.rotation.set(rx, ry, rz, 'YXZ'); }   // rot_keys [t, pitch, yaw, roll]: a leaning or slanted block
      if (!ud.legs && o.scale_keys) m.scale.setScalar(interp(o.scale_keys, t)[0]);
      if (o.shape === 'sphere' && !o.orbit && o.keys.length > 1) {   // roll the moving ball along its travel
        const q = objectPos(o, Math.max(0, t - 0.01), spec.duration), dx = p[0] - q[0], dz = p[2] - q[2];
        m.rotation.set(0, Math.atan2(dx, dz), 0);
      }
    }
    const c = cameraAt(spec.camera, t, spec);
    const fov = c.fov || spec.camera.fov; if (camera.fov !== fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
    camera.position.set(...c.pos); camera.lookAt(...c.look); if (c.roll) camera.rotateZ(c.roll);
    renderer.render(scene, camera);
  }
  // exact screen boxes after paint(f): {name: [cx, cy, w, h]} as fractions of the frame (clipped), from every projected vertex;
  // the skier also gets name + '.head'. Used to diff a render's motion against the tracked reference (tools/motion-track.py).
  const v3 = new THREE.Vector3();
  function boxOf(root) {
    let x0 = 1, y0 = 1, x1 = 0, y1 = 0, any = false; root.updateWorldMatrix(true, true); camera.updateMatrixWorld();
    root.traverse(n => { if (!n.isMesh || !n.visible) return; const pos = n.geometry.attributes.position;
      for (let i = 0; i < pos.count; i++) { v3.fromBufferAttribute(pos, i).applyMatrix4(n.matrixWorld);
        const d = v3.clone().applyMatrix4(camera.matrixWorldInverse); if (d.z > -0.05) continue;
        v3.project(camera); const u = (v3.x + 1) / 2, w = (1 - v3.y) / 2; if (u < -0.5 || u > 1.5 || w < -0.5 || w > 1.5) continue;
        any = true; x0 = Math.min(x0, u); x1 = Math.max(x1, u); y0 = Math.min(y0, w); y1 = Math.max(y1, w); } });
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(1, x1); y1 = Math.min(1, y1);
    return any && x1 > x0 && y1 > y0 ? [(x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0] : null;
  }
  function boxes() { const out = {}; for (const { o, m } of items) { out[o.name] = boxOf(m); if (m.userData.head && o.model === 'skier') out[o.name + '.head'] = boxOf(m.userData.head); } return out; }
  return { renderer, scene, camera, paint, boxes };
}
