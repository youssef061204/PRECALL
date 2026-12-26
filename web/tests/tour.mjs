/** Opens every kind of page at phone, tablet, laptop and wide sizes; reports errors, overflow and accessibility problems. */
import { chromium } from 'playwright';
import AxeBuilder from '@axe-core/playwright';
const base = process.env.BASE ?? 'http://localhost:4321/';
const pages = { home: '', watchlist: 'watchlist', record: 'record', rewind: 'rewind', methods: 'methods', cars: 'cars', car: 'car/2017-ford-escape', small: 'car/2007-chevrolet-cobalt' };
const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] });
let bad = 0;
await Promise.all([[390, 844], [768, 1024], [1440, 900], [2560, 1300]].map(async ([width, height]) => {
  const context = await browser.newContext({ viewport: { width, height } }), page = await context.newPage();
  const say = (...m) => { bad++; console.log(width, ...m); };
  page.on('pageerror', (e) => say('error', e.message));
  page.on('response', (r) => r.status() >= 400 && say(r.status(), r.url()));
  for (const [name, path] of Object.entries(pages)) {
    await page.goto(base + path); await page.waitForTimeout(name === 'home' ? 2200 : name === 'rewind' ? 5000 : 500);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (over > 0) say(name, 'overflows by', over);
    await page.screenshot({ path: `shots/${name}-${width}.png` });
    if (width === 390 || width === 1440) for (const v of (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()).violations) say(name, 'axe', v.id, v.nodes.length, v.nodes[0].target.join(' '), v.nodes[0].any[0]?.message ?? '');
  }
}));
await browser.close();
console.log(bad ? `${bad} problems` : 'no problems'); process.exit(bad ? 1 : 0);
