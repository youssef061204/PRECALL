/** Records the short walkthrough used on the portfolio, with stills. Usage: node tests/film.mjs <folder> */
import { chromium } from 'playwright';
const base = process.env.BASE ?? 'http://localhost:4321/', out = process.argv[2] ?? 'shots';
const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, recordVideo: { dir: out, size: { width: 1440, height: 900 } } });
const page = await context.newPage(), wait = (ms) => page.waitForTimeout(ms);
const still = (name) => page.screenshot({ path: `${out}/${name}.png` });
const glide = async (y, ms = 1200) => { await page.evaluate(([y, ms]) => new Promise((done) => { const from = scrollY, t0 = performance.now(); const step = (t) => { const k = Math.min(1, (t - t0) / ms); scrollTo({ top: from + (y - from) * (k * k * (3 - 2 * k)), behavior: 'instant' }); k < 1 ? requestAnimationFrame(step) : done(); }; requestAnimationFrame(step); }), [y, ms]); };
await page.goto(base); await page.waitForSelector('.panel.live'); await wait(2200); await still('home');
await page.locator('#q').pressSequentially('losing coolant, no leak on the ground, white smoke', { delay: 42 });
await page.selectOption('#year', '2017'); await wait(350); await page.selectOption('#make', 'Ford'); await wait(350); await page.selectOption('#model', 'Escape'); await wait(700);
await page.click('.go'); await page.waitForSelector('.case'); await wait(2200); await still('answer');
const height = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
await glide(Math.min(700, height)); await wait(1800); await still('evidence'); await glide(Math.min(1500, height)); await wait(1800);
await page.goto(`${base}rewind`); await wait(9000); await still('rewind');
await page.goto(`${base}watchlist`); await wait(1800); await still('watchlist'); await glide(500); await wait(1200);
await page.goto(`${base}record`); await wait(1800); await still('record'); await glide(500); await wait(1400);
const video = page.video(); await context.close(); await video.saveAs(`${out}/demo.webm`); await browser.close();
