// Serves dist/ the way the real host does: clean addresses and a 404 page.
import { createReadStream, existsSync, statSync } from 'node:fs';
import { createServer } from 'node:http';
import { extname, join, normalize } from 'node:path';

const root = new URL('../dist', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.gz': 'application/gzip', '.bin': 'application/octet-stream', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.wasm': 'application/wasm', '.woff2': 'font/woff2', '.png': 'image/png', '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml' };
const isFile = (p) => existsSync(p) && statSync(p).isFile();
createServer((req, res) => {
  const path = join(root, normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)));
  let file = [path, `${path}.html`, join(path, 'index.html')].find(isFile), code = 200;
  if (!file) { file = join(root, '404.html'); code = 404; if (!isFile(file)) { res.writeHead(404).end('Not found'); return; } }
  res.writeHead(code, { 'content-type': types[extname(file)] ?? 'application/octet-stream', 'content-length': statSync(file).size });
  createReadStream(file).pipe(res);
}).listen(Number(process.env.PORT ?? 4321), () => console.log('ready'));
