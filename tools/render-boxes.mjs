// node tools/render-boxes.mjs "scene.html?spec=examples/ski/ski.json" OUT.json [first last]   (default: every frame)
// Exact screen boxes of every modelled object per frame, straight from three.js (no tracker): {frame: {name: [cx, cy, w, h]}}.
// Diff them against tools/motion-track.py's tracked reference boxes with tools/motion-diff.py.
import { chromium } from 'playwright'; import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [page, out, a = 0, zArg] = process.argv.slice(2);
const T = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.json': 'application/json' };
const srv = http.createServer((q, r) => { if (q.url === '/favicon.ico') { r.writeHead(204); return r.end(); } const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (!f.startsWith(root)) { r.writeHead(403); return r.end(); }
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': T[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
const b = await chromium.launch({ channel: 'chrome' }).catch(() => chromium.launch()); const p = await b.newPage();
p.on('pageerror', e => console.log('ERR', e.message));
await p.goto(`http://127.0.0.1:${srv.address().port}/${page}`);
for (let i = 0; i < 300 && !(await p.evaluate('!!window.__ready')); i++) await new Promise(r => setTimeout(r, 200));
const info = await p.evaluate('window.__info'), z = zArg ?? info.frames - 1; await p.setViewportSize({ width: info.width, height: info.height }); await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
const res = await p.evaluate(([a, z]) => { const o = {}; for (let f = a; f <= z; f++) o[f] = window.__boxes(f); return o; }, [+a, +z]);
fs.writeFileSync(out, JSON.stringify(res)); console.log('wrote', out, Object.keys(res).length, 'frames'); await b.close(); srv.close();
