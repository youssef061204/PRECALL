/** Draws the still panel (for browsers without WebGL) and the image shown when a link is shared. */
import { chromium } from 'playwright';
const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1680, height: 1000 }, reducedMotion: 'reduce' });
await page.goto(process.env.BASE ?? 'http://localhost:4321/'); await page.waitForSelector('.panel.live'); await page.waitForTimeout(800);
await page.locator('.panel').screenshot({ path: 'public/panel.jpg', type: 'jpeg', quality: 70 });
await page.setViewportSize({ width: 1200, height: 630 });
await page.addStyleTag({ content: 'header.bar,.below,.mine,.key,.stale,fieldset,details,.send,textarea{display:none!important}.cockpit{min-height:630px!important;height:630px;grid-template-columns:500px 1fr!important}.question{border:0!important;padding-left:56px!important}h1{font-size:88px!important}.question::after{content:"PRECALL. Search every owner\'s report.";font:400 24px B612;color:#979c95}' });
await page.waitForTimeout(800); await page.screenshot({ path: 'public/share.png' });
await browser.close();
