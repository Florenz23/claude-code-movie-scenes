// Local static server for player.html (node tools/serve.mjs [port]); supports Range requests so the reference video can seek.
// Serves this repository folder only, on 127.0.0.1.
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), port = +(process.argv[2] || 8770);
const T = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.mp4': 'video/mp4', '.webm': 'video/webm', '.css': 'text/css' };
http.createServer((q, r) => {
  if (q.url === '/favicon.ico') { r.writeHead(204); return r.end(); }
  const f = path.join(root, decodeURIComponent(q.url.split('?')[0] === '/' ? '/player.html' : q.url.split('?')[0]));
  if (!f.startsWith(root)) { r.writeHead(403); return r.end(); }
  fs.stat(f, (e, st) => {
    if (e || !st.isFile()) { r.writeHead(404); return r.end(); }
    const type = T[path.extname(f)] || 'application/octet-stream', m = /bytes=(\d*)-(\d*)/.exec(q.headers.range || '');
    if (m) { const a = m[1] ? +m[1] : 0, b = m[2] ? +m[2] : st.size - 1;
      r.writeHead(206, { 'content-type': type, 'content-range': `bytes ${a}-${b}/${st.size}`, 'accept-ranges': 'bytes', 'content-length': b - a + 1, 'cache-control': 'no-store' });
      return fs.createReadStream(f, { start: a, end: b }).pipe(r); }
    r.writeHead(200, { 'content-type': type, 'content-length': st.size, 'accept-ranges': 'bytes', 'cache-control': 'no-store' });
    fs.createReadStream(f).pipe(r);
  });
}).listen(port, '127.0.0.1', () => console.log(`player: http://127.0.0.1:${port}/player.html?spec=examples/ski/ski.json\nwith your own reference clip: add &ref=work/<name>/ref.mp4`));
