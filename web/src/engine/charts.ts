/** Small SVG charts in black ink. One measure each, labelled directly; hover text on every mark. */
import type { Car, Case } from './match';
import { esc, month, num } from './format';

const quarterName = (q: number) => `${['Jan–Mar', 'Apr–Jun', 'Jul–Sep', 'Oct–Dec'][q % 4]} ${Math.floor(q / 4)}`;
const quarterOf = (iso: string) => { const [y, m] = iso.split('-').map(Number); return y! * 4 + (m! - 1) / 3; };

/** How far these cars had gone when it happened. The reader's own mileage is marked. */
export function mileage(c: Case, mine?: number | null): string {
  if (c.miles.reduce((a, b) => a + b, 0) < 5) return '';
  const last = Math.max(12, c.miles.length, mine ? Math.floor(mine / 10000) + 1 : 0);
  const W = 720, H = 204, base = 150, wide = W / last, most = Math.max(...c.miles);
  const bars = c.miles.map((n, i) => {
    if (!n) return '';
    const h = Math.max(2, (n / most) * 108), here = mine != null && Math.floor(mine / 10000) === i;
    return `<g class="mark"><rect x="${i * wide}" y="0" width="${wide}" height="${base}" fill="transparent"/><path class="${here ? 'here' : ''}" d="M${i * wide + 1} ${base}v${-h + 3}q0-3 3-3h${wide - 8}q3 0 3 3v${h - 3}z"/><title>${num(i * 10000)}–${num((i + 1) * 10000)} miles: ${num(n)} reports</title></g>`;
  }).join('');
  const ticks = Array.from({ length: Math.floor(last / 2) + 1 }, (_, i) => i * 4).filter((i) => i < last)
    .map((i) => `<text x="${i * wide}" y="${base + 24}">${i ? `${i * 10}k` : '0'}</text>`).join('');
  const x = mine != null ? Math.min(W - 2, (mine / 10000) * wide) : 0;
  const you = mine != null ? `<path d="M${x} 6V${base}" class="you"/><text class="strong" x="${x + (x > W * .75 ? -8 : 8)}" y="16" text-anchor="${x > W * .75 ? 'end' : 'start'}">Your car, ${num(mine)} mi</text>` : '';
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Mileage when reported. Half were under ${num(c.mid!)} miles.">
    ${bars}<path d="M0 ${base}H${W}" class="axis"/>${ticks}<text x="${W}" y="${base + 50}" text-anchor="end">miles when it happened</text>${you}</svg>`;
}

/** Reports per quarter, with what the carmaker and the government did below. */
export function timeline(c: Case, car: Car): string {
  const end = Math.floor(quarterOf(car.as_of)), events = [
    ...c.b.map((i) => ({ q: quarterOf(car.bulletins[i]!.d), kind: 'b', label: `Bulletin ${car.bulletins[i]!.doc ?? car.bulletins[i]!.id}, ${month(car.bulletins[i]!.d)}` })),
    ...c.r.map((i) => ({ q: quarterOf(car.recalls[i]!.d), kind: 'r', label: `Recall ${car.recalls[i]!.id}, ${month(car.recalls[i]!.d)}` })),
  ];
  const start = Math.min(c.q[0], ...events.map((e) => Math.floor(e.q)), end - 11);
  const W = 720, base = 130, wide = W / (end - start + 1), most = Math.max(...c.q[1]);
  const bars = c.q[1].map((n, i) => {
    if (!n) return '';
    const x = (c.q[0] + i - start) * wide, h = Math.max(2, (n / most) * 104), gap = wide > 5 ? 1 : .3;
    return `<g class="mark"><rect x="${x}" y="0" width="${wide}" height="${base}" fill="transparent"/><rect x="${x + gap}" y="${base - h}" width="${Math.max(1, wide - 2 * gap)}" height="${h}" rx="${wide > 8 ? 2 : 0}"/><title>${quarterName(c.q[0] + i)}: ${num(n)} reports</title></g>`;
  }).join('');
  const peak = c.q[1].indexOf(most), px = (c.q[0] + peak - start + .5) * wide;
  const years = [];
  const every = Math.ceil((end - start + 1) / 4 / 5);
  for (let y = Math.ceil(start / 4); y * 4 <= end; y += every) years.push(`<text x="${(y * 4 - start) * wide}" y="${base + 24}">${y}</text>`);
  const row = (kind: string, y: number, name: string) => {
    const mine = events.filter((e) => e.kind === kind);
    if (!mine.length) return '';
    return mine.map((e) => { const x = Math.min(W - 6, Math.max(6, (e.q - start) * wide)); return `<g class="mark"><circle cx="${x}" cy="${y}" r="12" fill="transparent"/>${kind === 'b' ? `<path d="M${x - 5} ${y - 6}h10v12h-10z" class="open"/>` : `<path d="M${x} ${y - 8}l8 8-8 8-8-8z"/>`}<title>${esc(e.label)}</title></g>`; }).join('')
      + `<text x="0" y="${y + 32}">${name}</text>`;
  };
  const b = row('b', base + 54, 'Bulletins to dealers'), r = row('r', base + (b ? 122 : 54), 'Recalls');
  const H = base + 30 + (b ? 66 : 0) + (r ? 66 : 0);
  return `<svg viewBox="0 -18 ${W} ${H + 18}" class="chart" role="img" aria-label="Reports per quarter, ${month(c.first)} to ${month(c.last)}, peaking at ${most} in ${quarterName(c.q[0] + peak)}.">
    ${bars}<text class="strong" x="${Math.min(W - 4, Math.max(4, px))}" y="${base - 112}" text-anchor="${px > W * .8 ? 'end' : px < W * .15 ? 'start' : 'middle'}">${num(most)} in ${quarterName(c.q[0] + peak)}</text>
    <path d="M0 ${base}H${W}" class="axis"/>${years.join('')}${b}${r}</svg>`;
}

/** A word-sized timeline for lists, as one path to keep long pages light. */
export function spark(c: Pick<Case, 'q'>, asOf: string, width = 120, height = 26): string {
  const end = Math.floor(quarterOf(asOf)), start = Math.min(c.q[0], end - 11), most = Math.max(...c.q[1]), wide = width / (end - start + 1), bar = Math.max(.8, wide - .6);
  const n1 = (x: number) => String(+x.toFixed(1));
  const bars = c.q[1].map((n, i) => { if (!n) return ''; const h = Math.max(1, n / most * height); return `M${n1((c.q[0] + i - start) * wide)} ${height}v${n1(-h)}h${n1(bar)}v${n1(h)}z`; }).join('');
  return `<svg class="spark" viewBox="0 0 ${width} ${height}" aria-hidden="true"><path class="b" d="${bars}"/><path d="M0 ${height}H${width}"/></svg>`;
}
