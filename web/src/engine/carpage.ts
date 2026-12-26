import { answer, type Answer, type Car } from './match';
import { caseFile } from './casefile';
import { embed, warm, watchStatus } from './client';
import { esc } from './format';
import limits from '../limits.json';
import { watched, watch, unwatch } from './watch';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const form = $<HTMLFormElement>('ask'), box = $<HTMLTextAreaElement>('q'), milesBox = $<HTMLInputElement>('miles');
const out = $('answer'), status = $('status'), gauge = $('gauge'), go = form.querySelector('button')!;
const base = document.body.dataset.base!;
let car: Promise<Car> | undefined, turn = 0;

const load = () => car ??= fetch(`${base}data/car/${form.dataset.slug}.gz`).then((r) => { if (!r.ok || !r.body) throw new Error('The records for this car could not be loaded. Try again.'); return new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).json() as Promise<Car>; })
  .catch((e) => { car = undefined; throw e; });
const miles = () => { const n = parseInt(milesBox.value.replace(/\D/g, ''), 10); return Number.isFinite(n) && n > 0 && n < 1e6 ? n : null; };

watchStatus((s) => {
  gauge.hidden = s.state !== 'loading';
  (gauge.firstElementChild as HTMLElement).style.transform = `scaleX(${s.share})`;
  if (s.state === 'failed') status.textContent = s.message ?? '';
});

function show(data: Car, index: number, found: Answer | null, typed: string, focus = true) {
  let intro = '';
  if (found) {
    const others = found.near.map((i) => `<button type="button" data-case="${i}">${esc(data.cases[i]!.name)}</button>`).join('');
    intro = found.strength === 'weak'
      ? `<div class="verdict"><h2>Few reports clearly match</h2><p>This is the nearest fault on file. It may not be yours.</p></div><p class="choices"><span>Also near:</span>${others}</p>`
      : `<p class="choices"><span>Not it? Also near:</span>${others}</p>`;
  }
  out.innerHTML = intro + caseFile(data, index, found, typed, miles());
  if (focus) { $('case-title').focus({ preventScroll: true }); out.scrollIntoView({ block: 'start' }); }
}

function showNone(data: Car, near: number[]) {
  out.innerHTML = `<div class="verdict"><h2>Nothing on file matches that</h2><p>No group of reports on this car is close to what you typed. Try describing what you see, hear or smell, and when it happens. If your car really does this, <a href="https://www.nhtsa.gov/report-a-safety-problem">reporting it to NHTSA</a> puts it on record.</p></div>
    ${near.length ? `<p class="choices"><span>The nearest faults on file:</span>${near.map((i) => `<button type="button" data-case="${i}">${esc(data.cases[i]!.name)}</button>`).join('')}</p>` : ''}`;
  out.scrollIntoView({ block: 'start' });
}

async function ask(text: string) {
  const mine = ++turn;
  go.disabled = true;
  status.textContent = 'Reading the reports…';
  try {
    const [data, vector] = await Promise.all([load(), embed(text)]);
    if (mine !== turn) return;
    const found = answer(vector, data, limits);
    status.textContent = '';
    if (found.strength === 'none') showNone(data, [found.top, ...found.near].filter((i) => i >= 0).slice(0, 3));
    else show(data, found.top, found, text);
  } catch (error) {
    if (mine === turn) status.textContent = error instanceof Error ? error.message : String(error);
  } finally {
    if (mine === turn) go.disabled = false;
  }
}

form.addEventListener('submit', (e) => { e.preventDefault(); const text = box.value.trim(); if (text) void ask(text); });
box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
box.addEventListener('focus', () => { warm(); void load().catch(() => undefined); }, { once: true });

document.addEventListener('click', async (e) => {
  const target = e.target as HTMLElement;
  if (target.closest('[data-print]')) window.print();
  const copy = target.closest<HTMLButtonElement>('[data-copy]');
  if (copy) {
    const area = copy.parentElement!.querySelector('textarea')!;
    await navigator.clipboard.writeText(area.value).then(() => { copy.textContent = 'Copied'; }, () => { area.select(); copy.textContent = 'Press Ctrl+C to copy'; });
  }
  if (target.closest('.clip') && !getSelection()?.toString()) target.closest('.clip')!.classList.toggle('open');
  const pick = target.closest<HTMLElement>('button[data-case]');
  if (pick) { const data = await load(); show(data, Number(pick.dataset.case), null, box.value); }
});

/** #q=... carries a question from the home page. A fragment never leaves the browser. #case=... links to one fault. */
async function fromHash() {
  const hash = new URLSearchParams(location.hash.slice(1));
  const id = hash.get('case'), q = hash.get('q');
  if (hash.get('m')) milesBox.value = hash.get('m')!;
  if (q) { box.value = q; void ask(q); }
  else if (id) {
    try { const data = await load(), index = data.cases.findIndex((c) => String(c.id) === id); if (index >= 0) show(data, index, null, ''); }
    catch (error) { status.textContent = error instanceof Error ? error.message : String(error); }
  }
}
addEventListener('hashchange', fromHash);
void fromHash();

const watchButton = $<HTMLButtonElement>('watch'), told = $('watching'), slug = form.dataset.slug!, now = JSON.parse(watchButton.dataset.now!) as [number, number, number];
const paintWatch = () => { const on = slug in watched(); watchButton.textContent = on ? 'Stop watching' : 'Watch this car'; watchButton.setAttribute('aria-pressed', String(on)); };
watchButton.hidden = false;
if (slug in watched()) watch(slug, watchButton.dataset.name!, now);         // seen now, so only later changes count as new
paintWatch();
watchButton.addEventListener('click', () => {
  if (slug in watched()) { unwatch(slug); told.textContent = 'Removed from this browser.'; }
  else told.textContent = watch(slug, watchButton.dataset.name!, now) ? 'Kept in this browser. The home page will show new reports, recalls and bulletins.' : 'This browser does not allow sites to remember anything.';
  paintWatch();
});
