import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import type { APIContext } from 'astro';

export function GET({ site }: APIContext) {
  const home = new URL(import.meta.env.BASE_URL.replace(/\/?$/, '/'), site).href;
  const cars = readdirSync(join(process.cwd(), 'public/data/car')).filter((f) => f.endsWith('.json')).map((f) => `car/${f.slice(0, -5)}`);
  const all = ['', 'watchlist', 'record', 'rewind', 'methods', 'cars', ...cars].map((p) => `<url><loc>${home}${p}</loc></url>`).join('\n');
  return new Response(`<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${all}\n</urlset>\n`, { headers: { 'content-type': 'application/xml' } });
}
