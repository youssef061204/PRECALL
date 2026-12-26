import { mountPanel } from './panel';
import { embed } from './client';
import { changes } from './watch';
import { esc } from './format';

/** make -> model -> { year: reports }. A negative count means too few reports for a page of its own. */
type Cars = Record<string, Record<string, Record<string, number>>>;
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const base = document.body.dataset.base!;
const year = $<HTMLSelectElement>('year'), make = $<HTMLSelectElement>('make'), model = $<HTMLSelectElement>('model'), q = $<HTMLTextAreaElement>('q'), said = $('said');

let cars: Promise<Cars> | undefined;
const load = () => cars ??= fetch(`${base}data/cars.json`).then((r) => { if (!r.ok) throw new Error(); return r.json() as Promise<Cars>; }).catch(() => { cars = undefined; throw new Error('The list of cars could not be loaded. Check your connection and try again.'); });
export const slug = (y: string, mk: string, md: string) => `${y} ${mk} ${md}`.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const fill = (box: HTMLSelectElement, name: string, options: string[]) => {
  box.replaceChildren(new Option(name, ''), ...options.map((o) => new Option(o, o)));
  box.disabled = !options.length;
};
const fail = (e: unknown) => { said.textContent = e instanceof Error ? e.message : String(e); };

async function makes() {
  const all = await load();
  fill(make, 'Make', Object.keys(all).filter((mk) => Object.values(all[mk]!).some((years) => year.value in years)).sort());
  fill(model, 'Model', []);
}
async function models() {
  const all = await load();
  fill(model, 'Model', Object.entries(all[make.value] ?? {}).filter(([, years]) => year.value in years).map(([md]) => md).sort());
}
year.addEventListener('change', () => makes().catch(fail));
make.addEventListener('change', () => models().catch(fail));

$('decode').addEventListener('click', async () => {
  const vin = $<HTMLInputElement>('vin').value.trim().toUpperCase();
  if (!/^[A-HJ-NPR-Z0-9]{17}$/.test(vin)) { said.textContent = 'A VIN has 17 letters and digits, and never uses I, O or Q.'; return; }
  said.textContent = 'Asking NHTSA…';
  try {
    const r = await fetch(`https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/${vin}?format=json`);
    if (!r.ok) throw new Error('NHTSA\'s decoder did not answer. Pick the car from the lists instead.');
    const [v] = (await r.json()).Results as { Make: string; Model: string; ModelYear: string }[];
    const all = await load(), same = (a: string, b: string) => a.toLowerCase().replace(/[^a-z0-9]/g, '') === b.toLowerCase().replace(/[^a-z0-9]/g, '');
    const mk = Object.keys(all).find((k) => same(k, v!.Make));
    if (!mk || !v!.ModelYear) throw new Error('NHTSA could not match that VIN to a car. Pick it from the lists instead.');
    year.value = v!.ModelYear; await makes(); make.value = mk; await models();
    const md = [...model.options].find((o) => same(o.value, v!.Model)) ?? [...model.options].find((o) => o.value && o.value.toLowerCase().startsWith(v!.Model.toLowerCase()));
    if (md) { model.value = md.value; said.textContent = `Found: ${year.value} ${mk} ${md.value}.`; }
    else said.textContent = `It is a ${v!.ModelYear} ${mk} ${v!.Model}. Pick the closest model above.`;
  } catch (e) { fail(e instanceof TypeError ? new Error('NHTSA\'s decoder could not be reached. Pick the car from the lists instead.') : e); }
});

$<HTMLFormElement>('start').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const n = (await load())[make.value]?.[model.value]?.[year.value] ?? 0, name = `${year.value} ${make.value} ${model.value}`;
    if (n < 0) { said.innerHTML = `Only ${-n} owner${n === -1 ? ' has' : 's have'} reported anything on the ${name.replace(/[<&]/g, '')}, too few to compare. <a href="https://www.nhtsa.gov/recalls">Check its VIN for recalls</a>.`; return; }
    location.href = `${base}car/${slug(year.value, make.value, model.value)}#${new URLSearchParams({ q: q.value.trim() })}`;
  } catch (error) { fail(error); }
});
// Fetch the search model while the visitor is still typing.
q.addEventListener('input', () => { void embed('warm').catch(() => undefined); void load().catch(() => undefined); }, { once: true });
void load().catch(() => undefined);
void mountPanel(document.querySelector<HTMLElement>('.panel')!, base);

const mine = await changes(base);
if (mine.length) {
  $('mine').hidden = false;
  $('mine-list').innerHTML = mine.map((m) => `<li><a href="${base}car/${m.slug}"><b>${esc(m.name)}</b><span>${esc(m.news)}</span></a></li>`).join('');
}
