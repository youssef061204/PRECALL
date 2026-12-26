import { chromium } from 'playwright';
const b = await chromium.launch(); const w = Number(process.argv[2] ?? 1440), h = w < 600 ? 844 : 900;
const p = await b.newPage({ viewport: { width: w, height: h } });
p.on('console', (m) => ['error', 'warning'].includes(m.type()) && console.log('console', m.text())); p.on('pageerror', (e) => console.log('pageerror', e.message));
await p.goto('http://localhost:4321/car/2017-ford-escape'); await p.waitForTimeout(400);
await p.screenshot({ path: `shots/car-${w}.png` });
const t = Date.now();
await p.fill('#q', 'Losing coolant, no leak on the ground, white smoke'); await p.fill('#miles', '82,000'); await p.click('.go');
await p.waitForSelector('.case, .verdict'); console.log('first answer ms', Date.now() - t);
await p.waitForTimeout(300);
await p.screenshot({ path: `shots/answer-${w}.png` });
await p.locator('#answer').screenshot({ path: `shots/case-${w}.png` });
console.log(await p.locator('.case h2').textContent(), '|', await p.locator('.docs .id a').allTextContents(), '| has 26V011000 in case:', (await p.locator('.case').textContent()).includes('26V011000'));
console.log('overflow', await p.evaluate(() => document.documentElement.scrollWidth - innerWidth));
if (w === 1440) { await p.pdf({ path: 'shots/case.pdf', preferCSSPageSize: true, printBackground: true }); }
for (const q of ['car shudders and will not shift out of park', 'back up camera is black', 'my cat is stuck in a tree', 'lug nuts swollen']) { await p.fill('#q', q); const t = Date.now(); await p.click('.go'); await p.waitForFunction(() => !document.querySelector('.go').disabled); console.log(q, '→', await p.locator('#answer h2').first().textContent(), Date.now() - t, 'ms'); }
await b.close();
