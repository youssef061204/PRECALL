/** Matches a question's vector to one car's faults. Pure functions, so they can be tested without a browser. */

export type Case = {
  id: number; name: string; n: number; all: number; groups: string[]; q: [number, number[]]; first: string; last: string;
  rising: boolean; crash: number; fire: number; injured: number; deaths: number; miles: number[]; mid: number | null;
  b: number[]; r: number[]; also: { car: string; slug: string; n: number }[]; risk?: { rank: number; p?: number };
};
export type Report = { id: string; d: string; m: number | null; c: number; s: 0 | 1; t: string };
export type Bulletin = { id: string; doc: string | null; d: string; free: boolean; t: string };
export type Recall = { id: string; d: string; dnd: boolean; park: boolean; g: string[]; t: string; fix: string | null };
export type Investigation = { action: string; stage: string; opened: string; closed: string | null; subject: string | null };
export type Car = {
  id: string; make: string; model: string; year: number; n: number; since: string; until: string; as_of: string;
  cases: Case[]; vc: string; reports: Report[]; vr: string; bulletins: Bulletin[]; vb: string; recalls: Recall[]; vx: string;
  investigations: Investigation[];
};

export const DIM = 256;
/** Below WEAK nothing on file is really about the question. Between the two, say so and offer the nearest faults. */
export type Limits = { weak: number; strong: number; recall: number };

export function unpack(text: string): Int8Array {
  const raw = atob(text), out = new Int8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** Rows packed as 4-bit integers, two to a byte. */
export function unpack4(text: string): Int8Array {
  const raw = atob(text), out = new Int8Array(raw.length * 2);
  for (let i = 0; i < raw.length; i++) { const b = raw.charCodeAt(i); out[2 * i] = (b & 15) - 8; out[2 * i + 1] = (b >> 4) - 8; }
  return out;
}

export function scores(question: Float32Array, rows: Int8Array): Float32Array {
  const out = new Float32Array(rows.length / DIM);
  for (let r = 0; r < out.length; r++) {
    let sum = 0, size = 0;
    for (let i = 0, at = r * DIM; i < DIM; i++) { const x = rows[at + i]!; sum += question[i]! * x; size += x * x; }
    out[r] = size ? sum / Math.sqrt(size) : 0;
  }
  return out;
}

const mean = (a: number[]) => a.reduce((s, x) => s + x, 0) / Math.max(1, a.length);
const best = (s: Float32Array, keep: (i: number) => boolean = () => true) => [...s.keys()].filter(keep).sort((a, b) => s[b]! - s[a]!);

export type Answer = {
  strength: 'strong' | 'weak' | 'none';
  top: number; score: number; near: number[];      // case numbers in car.cases
  reports: number[]; bulletins: number[]; recalls: number[];
};

export function answer(question: Float32Array, car: Car, limits: Limits): Answer {
  const centre = scores(question, unpack(car.vc)), report = scores(question, unpack4(car.vr));
  const bulletin = scores(question, unpack4(car.vb)), recall = scores(question, unpack(car.vx));
  // A case is as close as its average and its three closest members, equally weighted.
  const total = new Float32Array(car.cases.length);
  const order = best(report);
  car.cases.forEach((_, c) => {
    const three = order.filter((i) => car.reports[i]!.c === c).slice(0, 3).map((i) => report[i]!);
    total[c] = three.length ? 0.5 * centre[c]! + 0.5 * mean(three) : centre[c]!;
  });
  const ranked = best(total), top = ranked[0] ?? -1, score = top < 0 ? 0 : total[top]!;
  const strength = top < 0 || score < limits.weak ? 'none' : score < limits.strong ? 'weak' : 'strong';
  const c = car.cases[top];
  return {
    strength, top, score, near: ranked.slice(1, 4),
    reports: order.filter((i) => car.reports[i]!.c === top).slice(0, 5),
    // Bulletins tied to the case, or closer to the question than the case itself is.
    bulletins: best(bulletin, (i) => (c?.b.includes(i) ?? false) || bulletin[i]! >= Math.max(limits.weak, score - 0.06)).slice(0, 6),
    // Recalls must be tied to the case, or match the question about as well as the case does and concern the same part. Sharing a word is not enough.
    recalls: best(recall, (i) => (c?.r.includes(i) ?? false) || (recall[i]! >= Math.max(limits.recall, score - 0.04) && car.recalls[i]!.g.some((g) => c?.groups.includes(g)))),
  };
}
