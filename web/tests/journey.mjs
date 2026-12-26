/** What a visitor does: ask from the home page, enter a VIN, watch a car, print, use only the keyboard, browse without WebGL. */
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
const base = process.env.BASE ?? 'http://localhost:4321/';
const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] });
const checks = {
  async 'ask from the home page'(page) {
    await page.goto(base); await page.fill('#q', 'losing coolant, no leak on the ground, white smoke');
    await page.selectOption('#year', '2017'); await page.selectOption('#make', 'Ford'); await page.selectOption('#model', 'Escape');
    await page.click('.go'); await page.waitForSelector('.case'); assert.match(await page.textContent('.case h2'), /coolant/i);
    assert.match(await page.textContent('.case'), /21N12/); assert.doesNotMatch(await page.textContent('.case'), /26V011000/);
  },
  async 'questions never leave the browser'(page) {
    const sent = []; page.on('request', (r) => sent.push(r.url() + (r.postData() ?? '')));
    await page.goto(`${base}car/2017-ford-escape`); await page.fill('#q', 'zebra coolant smell'); await page.click('.go'); await page.waitForSelector('.case, .verdict');
    assert.ok(!sent.some((u) => /zebra/i.test(u)), 'the question was sent');
  },
  async 'a VIN picks the car'(page) {
    await page.route('**/DecodeVinValues/**', (r) => r.fulfill({ json: { Results: [{ Make: 'FORD', Model: 'Escape', ModelYear: '2017' }] } }));
    await page.goto(base); await page.click('summary'); await page.fill('#vin', '1FMCU0GD5HUA00001'); await page.click('#decode');
    await page.waitForFunction(() => /Found: 2017 Ford Escape/.test(document.getElementById('said').textContent)); assert.equal(await page.inputValue('#model'), 'Escape');
  },
  async 'watch and stop watching'(page) {
    await page.goto(`${base}car/2017-ford-escape`); await page.click('#watch'); await page.waitForSelector('#watch[aria-pressed=true]');
    await page.evaluate(() => { const w = JSON.parse(localStorage['precall-watch']); w['2017-ford-escape'].seen[0] -= 3; localStorage['precall-watch'] = JSON.stringify(w); });
    await page.goto(base); await page.waitForSelector('#mine:not([hidden])'); assert.match(await page.textContent('#mine'), /3 new reports/);
    await page.goto(`${base}car/2017-ford-escape`); await page.click('#watch'); assert.equal(await page.getAttribute('#watch', 'aria-pressed'), 'false');
  },
  async 'keyboard only'(page) {
    await page.goto(`${base}car/2017-ford-escape`); await page.focus('#q'); await page.keyboard.type('lug nuts swollen'); await page.keyboard.press('Enter');
    await page.waitForSelector('.case'); assert.equal(await page.evaluate(() => document.activeElement.id), 'case-title');
  },
  async 'a car with few reports'(page) {
    await page.goto(base); const [y, mk, md] = await page.evaluate(async (b) => { const c = await (await fetch(`${b}data/cars.json`)).json(); for (const [mk, ms] of Object.entries(c)) for (const [md, ys] of Object.entries(ms)) for (const [y, n] of Object.entries(ys)) if (n < 0) return [y, mk, md]; }, base);
    await page.fill('#q', 'noise'); await page.selectOption('#year', y); await page.selectOption('#make', mk); await page.selectOption('#model', md); await page.click('.go');
    await page.waitForFunction(() => /too few to compare/.test(document.getElementById('said').textContent));
  },
};
const wrong = await Promise.all(Object.entries(checks).map(async ([name, run]) => {
  const context = await browser.newContext({ reducedMotion: name.startsWith('keyboard') ? 'reduce' : 'no-preference' }), page = await context.newPage();
  page.setDefaultTimeout(30000);
  try { await run(page); console.log('ok  ', name); return 0; } catch (e) { console.log('FAIL', name, e.message.split('\n')[0]); return 1; }
}));
await browser.close();
const plain = await chromium.launch({ args: ['--disable-gpu', '--disable-webgl', '--disable-webgl2', '--disable-3d-apis'] }), page = await plain.newPage();
await page.goto(base); await page.waitForSelector('.panel.still'); console.log('ok   still panel without WebGL');
await page.goto(`${base}rewind`); await page.waitForFunction(() => /needs WebGL/.test(document.body.textContent)); console.log('ok   Rewind explains itself without WebGL');
await plain.close();
// First answer on a phone: slow processor, model already kept.
const phone = await chromium.launch(), p = await (await phone.newContext({ viewport: { width: 390, height: 844 } })).newPage();
await p.goto(`${base}car/2017-ford-escape`); await p.fill('#q', 'coolant'); await p.click('.go'); await p.waitForSelector('.case, .verdict'); await p.reload();
const cdp = await p.context().newCDPSession(p); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
const t = Date.now(); await p.fill('#q', 'Losing coolant, no leak on the ground, white smoke'); await p.click('.go'); await p.waitForSelector('.case, .verdict');
const ms = Date.now() - t; console.log(ms < 3000 ? 'ok  ' : 'FAIL', `answer on a slowed phone in ${ms} ms`); await phone.close();
process.exit(wrong.some(Boolean) || ms >= 3000 ? 1 : 0);
