/** Cars a visitor watches. The list lives in their browser; nothing is sent anywhere. */
type Seen = Record<string, { name: string; seen: [number, number, number] }>;
const KEY = 'precall-watch';

export function watched(): Seen {
  try { return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Seen; } catch { return {}; }
}
function save(all: Seen): boolean {
  try { localStorage.setItem(KEY, JSON.stringify(all)); return true; } catch { return false; }
}
export const watch = (slug: string, name: string, seen: [number, number, number]) => save({ ...watched(), [slug]: { name, seen } });
export function unwatch(slug: string) { const all = watched(); delete all[slug]; save(all); }

/** What is new since each car was last opened. */
export function news(seen: number[], now: number[]): string {
  const words = [['recall', 'recalls'], ['report', 'reports'], ['bulletin', 'bulletins']] as const, at = [1, 0, 2];
  const parts = at.map((i, k) => { const more = now[i]! - seen[i]!; return more > 0 ? `${more} new ${words[k]![more === 1 ? 0 : 1]}` : ''; }).filter(Boolean);
  return parts.join(', ') || 'nothing new';
}

export async function changes(base: string): Promise<{ slug: string; name: string; news: string }[]> {
  const mine = Object.entries(watched());
  if (!mine.length) return [];
  try {
    const r = await fetch(`${base}data/latest.json`);
    const { cars } = await r.json() as { cars: Record<string, number[]> };
    return mine.map(([slug, { name, seen }]) => ({ slug, name, news: cars[slug] ? news(seen, cars[slug]) : 'no longer has a page' }));
  } catch { return mine.map(([slug, { name }]) => ({ slug, name, news: 'could not check for news' })); }
}
