/** Draws one fault as a docket that can be read on screen or printed for the dealer. */
import type { Answer, Bulletin, Car, Case } from './match';
import { mileage, timeline } from './charts';
import { calm, day, esc, list, month, num, owners, state } from './format';

const bulletinUrl = (b: Bulletin) => `https://static.nhtsa.gov/odi/tsbs/${b.d.slice(0, 4)}/MC-${b.id}-0001.pdf`;
const recallUrl = (id: string) => `https://www.nhtsa.gov/recalls?nhtsaId=${encodeURIComponent(id)}`;

function harm(c: Case): string {
  const parts = [c.crash && `${num(c.crash)} ${c.crash === 1 ? 'mentions' : 'mention'} a crash`, c.fire && `${num(c.fire)} ${c.fire === 1 ? 'mentions' : 'mention'} a fire`, c.injured && `${num(c.injured)} ${c.injured === 1 ? 'person was' : 'people were'} hurt`, c.deaths && `${num(c.deaths)} ${c.deaths === 1 ? 'person died' : 'people died'}`].filter(Boolean) as string[];
  return parts.length ? `<p>In these reports, ${list(parts)}.</p>` : '';
}

export function complaintDraft(car: Car, c: Case, typed: string, miles: number | null): string {
  return [`${car.year} ${car.make} ${car.model}${miles ? `, ${num(miles)} miles` : ''}.`, typed ? `What happens: ${typed.trim()}` : 'What happens: [describe it in your own words]',
    'When it started: [date]. Speed at the time: [mph]. Warning lights: [which].', 'What the dealer or mechanic said: [diagnosis and quote].',
    `Other owners report "${c.name.toLowerCase()}" on this car (for example NHTSA complaint numbers ${car.reports.filter((r) => car.cases[r.c] === c).slice(0, 3).map((r) => r.id).join(', ')}).`].join('\n');
}

export function caseFile(car: Car, index: number, found: Answer | null, typed: string, miles: number | null): string {
  const c = car.cases[index]!, name = `${car.year} ${car.make} ${car.model}`;
  const recalls = (found ? found.recalls : c.r).map((i) => car.recalls[i]!);
  const matched = (found ? found.bulletins : c.b.slice(0, 6)).map((i) => car.bulletins[i]!);
  const free = [...new Set([...matched, ...c.b.map((i) => car.bulletins[i]!)])].filter((b) => b.free).sort((a, b) => b.d.localeCompare(a.d));
  const bulletins = [...new Set([...free.slice(0, 3), ...matched])].slice(0, 6);       // a free repair always comes first
  const reports = (found?.reports.length ? found.reports : car.reports.map((_, i) => i).filter((i) => car.reports[i]!.c === index).slice(-5).reverse()).map((i) => car.reports[i]!);
  const quote = [...new Set([...free, ...bulletins].map((b) => b.doc).filter(Boolean))].slice(0, 4) as string[];
  const early = miles != null && c.mid != null ? (miles < c.mid ? `Half of them had gone further than ${num(c.mid)} miles when it happened. Yours has done ${num(miles)}.` : `Half of them saw it before ${num(c.mid)} miles. Yours has done ${num(miles)}.`) : c.mid != null ? `Half of them saw it before ${num(c.mid)} miles.` : '';

  const steps = [
    recalls.length ? `<li><b>Get the recall repair.</b> Check your VIN with <a href="https://www.nhtsa.gov/recalls">NHTSA</a>. If ${list(recalls.map((r) => r.id))} covers your car, the repair is free at any dealer.</li>` : '',
    free.length ? `<li><b>Ask about the repair program.</b> Quote ${esc(list(free.slice(0, 3).map((b) => b.doc ?? b.id)))} and ask if your VIN is covered, and until what date or mileage.</li>` : '',
    quote.length ? `<li><b>Show the dealer what they were sent.</b> The bulletins below describe this fault and how to repair it.</li>` : '<li><b>Ask for the diagnosis in writing.</b> No bulletin on file clearly matches, so your own paperwork matters more.</li>',
    '<li><b>Report it to NHTSA.</b> Reports like these are what investigations are built on. A draft is at the end of this file.</li>',
    '<li><b>Keep your receipts.</b> If a recall comes later, carmakers must have a plan to pay owners back for some earlier repairs (<a href="https://www.law.cornell.edu/cfr/text/49/573.13">49 CFR 573.13</a>).</li>',
  ].filter(Boolean).join('');

  let letter = 0;
  const exhibit = (title: string, body: string, note = '') => body ? `<section class="exhibit"><h3><span>Exhibit ${String.fromCharCode(65 + letter++)}</span>${title}</h3>${note ? `<p class="note">${note}</p>` : ''}${body}</section>` : '';

  return `<article class="case" aria-labelledby="case-title">
    <header>
      <p class="docket"><span>Case ${c.id}</span><span>${esc(name)}</span><span>Data to ${day(car.as_of)}</span></p>
      <h2 id="case-title" tabindex="-1">${esc(c.name)}</h2>
      <p class="lead"><strong>${owners(c.n)}</strong> of this car ${c.n === 1 ? 'reports' : 'report'} the same kind of fault${c.all > c.n ? `, and ${num(c.all)} across all ${esc(car.model)} model years` : ''}.</p>
      ${early ? `<p>${early}</p>` : ''}${harm(c)}
      <p class="states">${c.rising ? state('rising', 'Reports are rising') : ''}${recalls.length ? state('free', 'Recall: free repair') : free.length ? state('free', 'Repair program on file') : ''}${recalls.some((r) => r.dnd) ? state('stop', 'NHTSA: do not drive') : ''}${recalls.some((r) => r.park) ? state('stop', 'NHTSA: park outside') : ''}</p>
      ${!recalls.length ? `<p class="none">None of this car's ${car.recalls.length ? `${car.recalls.length} recalls appear` : 'recalls appear'} to cover it.</p>` : ''}
    </header>
    <aside class="steps"><h3>What to do next</h3><ol>${steps}</ol><button type="button" class="act" data-print>Print this file for the dealer</button></aside>
    <div class="exhibits">
    <div class="pair">
    ${exhibit('How far these cars had gone', mileage(c, miles))}
    ${exhibit('When it was reported', timeline(c, car))}
    </div>
    ${exhibit('What the carmaker told dealers', bulletins.length ? `<ul class="docs">${bulletins.map((b) => `<li><p class="id"><a href="${bulletinUrl(b)}">${esc(b.doc ?? 'Bulletin')} (PDF)</a><span>NHTSA ${esc(b.id)}</span><span>${month(b.d)}</span>${b.free ? state('free', 'Repair program') : ''}</p><p class="said clip">${esc(calm(b.t))}</p></li>`).join('')}</ul>` : '')}
    ${exhibit('Recalls that may cover it', recalls.length ? `<ul class="docs">${recalls.map((r) => `<li><p class="id"><a href="${recallUrl(r.id)}">${esc(r.id)}</a><span>${month(r.d)}</span></p><p class="said">${esc(r.t)}</p>${r.fix ? `<p class="said"><b>Repair:</b> ${esc(r.fix)}</p>` : ''}</li>`).join('')}</ul>` : '')}
    ${exhibit(found ? 'The closest reports to yours' : 'Recent reports', `<ul class="reports">${reports.map((r) => `<li><p class="id"><span>NHTSA ${esc(r.id)}</span><span>${day(r.d)}</span>${r.m ? `<span>${num(r.m)} mi</span>` : ''}</p><blockquote class="clip">${esc(calm(r.t))}</blockquote></li>`).join('')}</ul>`, 'Written by owners. NHTSA has not verified them.')}
    ${exhibit('Other cars with this fault', c.also.length ? `<ul class="also">${c.also.map((a) => `<li><a href="./${a.slug}">${esc(a.car)}</a><span>${owners(a.n)}</span></li>`).join('')}</ul>` : '', 'These cars are named together in service bulletins, a sign that they share parts.')}
    <section class="exhibit draft"><h3><span>Draft</span>Your report to NHTSA</h3><p class="note">Fill in the brackets, then paste it into <a href="https://www.nhtsa.gov/report-a-safety-problem">NHTSA's form</a>.</p>
      <textarea rows="8" aria-label="Draft report to NHTSA" spellcheck="true">${esc(complaintDraft(car, c, typed, miles))}</textarea><button type="button" data-copy>Copy the draft</button></section>
    <p class="caution">Owners' reports are not proof of a defect, and this file cannot say whether your car has it or is safe to drive. A mechanic can.</p>
    </div>
  </article>`;
}
