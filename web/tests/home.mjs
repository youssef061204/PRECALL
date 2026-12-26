import { chromium } from 'playwright';
const b = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] });
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const p = await b.newPage({ viewport: { width: w, height: h } });
  p.on('console', (m) => ['error', 'warning'].includes(m.type()) && console.log('console', m.text())); p.on('pageerror', (e) => console.log('pageerror', e.message));
  await p.goto('http://localhost:4321/'); await p.waitForSelector('.panel.live'); await p.waitForTimeout(150); await p.screenshot({ path: `shots/home-lit-${w}.png` });
  await p.waitForTimeout(1500); await p.screenshot({ path: `shots/home-${w}.png`, fullPage: w < 600 });
  console.log(w, 'overflow', await p.evaluate(() => document.documentElement.scrollWidth - innerWidth));
}
await b.close();
