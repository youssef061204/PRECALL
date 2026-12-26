import { mountPanel } from './panel';
import { esc, num } from './format';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const base = document.body.dataset.base!, slider = $<HTMLInputElement>('when'), play = $<HTMLButtonElement>('play'), date = $('date'), count = $('count'), rising = $<HTMLOListElement>('rising');
const mounted = await mountPanel(document.querySelector<HTMLElement>('.panel')!, base, { ignite: false });

if (!mounted) $('controls').innerHTML = '<p>This page needs WebGL, which this browser does not offer. Every fault is also listed on its car\'s own page.</p>';
else {
  const { field, side } = mounted, speed = 365 * 1.1;            // days per second: 26 years in about 24 seconds
  slider.max = String(field.last);
  let running = 0, before = 0, at = 0, listed = 0;
  const show = (full: boolean) => {
    field.travel(at);
    slider.value = String(Math.round(at));
    const words = field.date(Math.round(at)).toLocaleDateString('en-US', { year: 'numeric', month: 'long', timeZone: 'UTC' });
    if (date.textContent !== words) { date.textContent = words; slider.setAttribute('aria-valuetext', words); }
    count.textContent = num(field.total());
    const now = performance.now();
    if (!full && now - listed < 400) return;
    listed = now;
    rising.innerHTML = field.risers(6).map((r) => { const [car, name, slug, id] = side.cases[r.index]!; const text = `<b>${esc(name)}</b><span>${esc(car)}, ${num(r.half)} in six months</span>`; return `<li>${slug ? `<a href="${base}car/${slug}#case=${id}">${text}</a>` : text}</li>`; }).join('') || '<li><span>Nothing was rising fast.</span></li>';
  };
  const stop = () => { cancelAnimationFrame(running); running = 0; play.textContent = 'Play'; show(true); };
  const step = (t: number) => {
    at += Math.min(.1, (t - before) / 1000) * speed; before = t;
    if (at >= field.last) { at = field.last; stop(); return; }
    show(false); running = requestAnimationFrame(step);
  };
  play.addEventListener('click', () => {
    if (running) { stop(); return; }
    if (at >= field.last) at = 0;
    before = performance.now(); play.textContent = 'Pause'; running = requestAnimationFrame(step);
  });
  slider.addEventListener('input', () => { if (running) stop(); at = Number(slider.value); show(true); });
  document.querySelectorAll<HTMLButtonElement>('[data-day]').forEach((b) => b.addEventListener('click', () => { if (running) stop(); at = (Date.parse(`${b.dataset.day}T00:00:00Z`) / 864e5) - field.first; show(true); }));
  at = field.last;
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) { at = 0; play.click(); } else show(true);
}
