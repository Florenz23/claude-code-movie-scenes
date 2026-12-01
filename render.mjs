// Render a scene spec to PNG frames (and optionally an MP4), one deterministic frame at a time, in headless Chrome.
//   node render.mjs "scene.html?spec=examples/ski/ski.json" <outdir> all [--mp4 out.mp4]          every frame of the spec
//   node render.mjs "scene.html?spec=…" <outdir> range a b [--mp4 out.mp4]                        frames a..b
//   node render.mjs "scene.html?spec=…" <outdir> frames f1 f2 …                                   only those frames
// Writes <outdir>/0000.png … named by frame number, at the spec's size and fps. Add &look=real to the page for natural
// colours. Serves this folder over http itself (ES modules do not load from file://). --mp4 needs ffmpeg.
import { chromium } from 'playwright'; import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { fileURLToPath } from 'node:url';
const root = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2), mi = args.indexOf('--mp4'), mp4 = mi >= 0 ? args.splice(mi, 2)[1] : null;
const [page, out, mode, ...rest] = args;
if (!page || !out || !['all', 'range', 'frames'].includes(mode)) { console.log('usage: node render.mjs "scene.html?spec=SPEC.json" OUTDIR all|range a b|frames f1 f2 … [--mp4 OUT.mp4]'); process.exit(1); }
fs.mkdirSync(out, { recursive: true });
const T = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { if (q.url === '/favicon.ico') { r.writeHead(204); return r.end(); } const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (!f.startsWith(root)) { r.writeHead(403); return r.end(); }
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': T[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
// installed Chrome if there is one (GPU), else Playwright's own Chromium (npx playwright install chromium)
const gl = ['--ignore-gpu-blocklist', ...(process.platform === 'darwin' ? ['--use-angle=metal'] : [])];
const b = await chromium.launch({ channel: 'chrome', args: gl }).catch(() => chromium.launch({ args: gl }));
const p = await b.newPage(); let errs = 0, fatal = null;
p.on('pageerror', e => { errs++; if (!fatal) fatal = e.message; console.log('ERR', e.message); });
p.on('console', m => m.type() === 'error' && (errs++, console.log('CONSOLE', m.text())));
p.on('response', r => r.status() >= 400 && console.log('HTTP', r.status(), r.url()));
await p.goto(`http://127.0.0.1:${srv.address().port}/${page}`);
for (let i = 0; i < 300 && !(await p.evaluate('!!window.__ready')); i++) { if (fatal) { console.log('page failed to load:', fatal); process.exit(1); } await new Promise(r => setTimeout(r, 200)); }
const { width: W, height: H, fps: FPS, frames: N } = await p.evaluate('window.__info');
await p.setViewportSize({ width: W, height: H });
await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));   // let the new size settle before frame 0
const n = f => String(f).padStart(4, '0');
const shot = async f => { await p.evaluate(f => window.__paint(f), +f); await p.screenshot({ path: `${out}/${n(f)}.png`, clip: { x: 0, y: 0, width: W, height: H } }); };
const [a, z] = mode === 'all' ? [0, N - 1] : mode === 'range' ? [+rest[0], +rest[1]] : [0, 0];
const frames = mode === 'frames' ? rest.map(Number) : Array.from({ length: z - a + 1 }, (_, i) => a + i);
const t0 = Date.now(); for (const f of frames) await shot(f);
console.log(`${frames.length} frames at ${W}x${H}, ${((Date.now() - t0) / frames.length).toFixed(0)} ms/frame, ${errs} page errors`);
await b.close(); srv.close();
if (mp4 && mode !== 'frames') { fs.mkdirSync(path.dirname(mp4), { recursive: true });
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-start_number', String(a), '-i', `${out}/%04d.png`,
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '14', '-r', String(FPS), '-frames:v', String(z - a + 1), mp4], { stdio: 'inherit' });
  console.log('wrote', mp4); }
