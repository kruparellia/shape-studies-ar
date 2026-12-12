// Compile a card's artwork into a MindAR image target (.mind) using headless Chromium.
// Usage: node compile_target.mjs <marker.jpg> <out.mind>
// Needs Playwright with Chromium (preinstalled in Claude's cloud sandbox; elsewhere `npx playwright install chromium`).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require('playwright')); } catch { ({ chromium } = await import('playwright')); }

const [, , marker, out] = process.argv;
if (!marker || !out) { console.error('usage: node compile_target.mjs marker.jpg out.mind'); process.exit(1); }
const here = path.dirname(fileURLToPath(import.meta.url));
const lib = path.resolve(here, '../../cards/lib/mindar');
const img = fs.readFileSync(marker);

const server = http.createServer((req, res) => {
  const u = req.url.split('?')[0];
  if (u === '/') { res.writeHead(200, { 'content-type': 'text/html' }); return res.end('<!doctype html><body></body>'); }
  if (u === '/marker.jpg') { res.writeHead(200, { 'content-type': 'image/jpeg' }); return res.end(img); }
  const f = path.join(lib, path.basename(u));
  if (fs.existsSync(f)) { res.writeHead(200, { 'content-type': 'text/javascript' }); return res.end(fs.readFileSync(f)); }
  res.writeHead(404); res.end();
}).listen(0);
const port = server.address().port;

const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage();
page.on('console', m => { if (m.type() === 'error') console.error('[page]', m.text()); });
await page.goto(`http://127.0.0.1:${port}/`);
const data = await page.evaluate(async () => {
  const { Compiler } = await import('/mindar-image.prod.js');
  const im = new Image(); im.src = '/marker.jpg'; await im.decode();
  const c = new Compiler();
  await c.compileImageTargets([im], () => {});
  const buf = await c.exportData();
  return Array.from(new Uint8Array(buf));
});
fs.writeFileSync(out, Buffer.from(data));
console.log(out, data.length, 'bytes');
await browser.close(); server.close();
