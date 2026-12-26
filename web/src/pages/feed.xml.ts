import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { APIContext } from 'astro';
import { esc } from '../engine/format';

/** The Watchlist as a feed: one entry per week, so any reader can alert on it without an account. */
export function GET({ site }: APIContext) {
  const watch = JSON.parse(readFileSync(join(process.cwd(), 'public/data/watchlist.json'), 'utf8'));
  const home = new URL(import.meta.env.BASE_URL.replace(/\/?$/, '/'), site).href;
  const rows = watch.items.map((w: any) => `${w.rank}. ${w.car}: ${w.name ?? w.part} (${w.recent} reports in a year)`).join('\n');
  return new Response(`<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>PRECALL Watchlist</title><id>${home}watchlist</id><link href="${home}watchlist"/><link rel="self" href="${home}feed.xml"/><updated>${watch.day}T12:00:00Z</updated><author><name>PRECALL</name></author>
<entry><title>50 faults to watch, ${watch.day}</title><id>${home}watchlist?list=${watch.day}</id><link href="${home}watchlist"/><updated>${watch.day}T12:00:00Z</updated><content type="text">${esc(rows)}</content></entry></feed>\n`, { headers: { 'content-type': 'application/atom+xml' } });
}
