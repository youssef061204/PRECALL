export const esc = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const num = (n: number) => n.toLocaleString('en-US');
export const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' });
export const month = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-US', { year: 'numeric', month: 'short', timeZone: 'UTC' });
export const owners = (n: number) => `${num(n)} owner${n === 1 ? '' : 's'}`;
export const list = (items: string[]) => items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`;

/** Bulletins are often typed in capitals. Sentence case reads better and changes no words. */
export function calm(text: string): string {
  const letters = text.replace(/[^A-Za-z]/g, '');
  if (letters.length < 20 || letters.replace(/[^A-Z]/g, '').length / letters.length < 0.7) return text;
  return text.toLowerCase()
    .replace(/(^|[.!?]\s+)([a-z])/g, (_, a: string, b: string) => a + b.toUpperCase())
    .replace(/\b(dtcs?|mil|abs|tsb|ssm|nhtsa|gm|pcm|ecm|tcm|awd|srs|suv|vin|rpm|mph|km|gtdi|obd|gps|usb|led|egr|cvt|hvac|sync|[pbcu]\d{4}|i|dmv|epa|aaa|usa|us)\b/g, (w) => w.toUpperCase())
    .replace(/\b(ford|toyota|honda|nissan|chevrolet|chevy|dodge|jeep|chrysler|kia|hyundai|audi|volkswagen|subaru|mazda|lexus|tesla|cadillac|buick|lincoln|escape|fusion)\b/g, (w) => w[0]!.toUpperCase() + w.slice(1));
}

const ICONS: Record<string, string> = {
  rising: '<path d="M2 13 7 8l3 3 6-7M11 4h5v5" fill="none" stroke="currentColor" stroke-width="2.2"/>',
  free: '<path d="M3 9.5 7 13.5 15 4.5" fill="none" stroke="currentColor" stroke-width="2.6"/>',
  stop: '<path d="M6 2h6l4 4v6l-4 4H6l-4-4V6z" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9 5v5M9 11.6v2" stroke="currentColor" stroke-width="2.2"/>',
};
export const state = (kind: 'rising' | 'free' | 'stop', word: string) =>
  `<span class="state ${kind}"><svg viewBox="0 0 18 18" aria-hidden="true">${ICONS[kind]}</svg>${esc(word)}</span>`;

/** Dashboard-style symbols, one per part of the car. Drawn for this site on a 32-unit grid. */
export const PARTS: Record<string, [string, string]> = {
  engine: ['Engine', 'M4 14h3v-3h4V8h8v3h4l3 3h2v9h-2l-2 2H11l-4-4H4zM9 8h12M15 5v3'],
  transmission: ['Transmission', 'M8 7v18M16 7v18M24 7v9H8M8 5.5v3M16 5.5v3M24 5.5v3'],
  brakes: ['Brakes', 'M16 8a8 8 0 1 0 .01 0M7 7a13 13 0 0 0 0 18M25 7a13 13 0 0 1 0 18M16 12v5M16 19v1.5'],
  'parking brake': ['Parking brake', 'M16 8a8 8 0 1 0 .01 0M7 7a13 13 0 0 0 0 18M25 7a13 13 0 0 1 0 18M14 20v-8h3a2.5 2.5 0 0 1 0 5h-3'],
  steering: ['Steering', 'M16 5a11 11 0 1 0 .01 0M16 13a3 3 0 1 0 .01 0M5.5 14l7.6 1.6M26.5 14l-7.6 1.6M16 19v8'],
  suspension: ['Suspension', 'M16 3v4M9 9h14M10 9l12 4-12 4 12 4-12 4M9 25h14M16 25v4'],
  electrical: ['Electrical', 'M4 10h24v15H4zM8 10V7h4v3M20 10V7h4v3M8 17h5M19 17h5M21.5 14.5v5'],
  airbags: ['Airbags', 'M11 7a3 3 0 1 0 .01 0M8 27l2-11 5 4v7M10 16l-3 5M22 11a5.5 5.5 0 1 0 .01 0'],
  'seat belts': ['Seat belts', 'M16 5a3.5 3.5 0 1 0 .01 0M9 28V17a5 5 0 0 1 5-4h4a5 5 0 0 1 5 4v11M21 14 10 27'],
  seats: ['Seats', 'M10 4h5l2 15h8v5H12zM12 24v4M23 24v4'],
  fuel: ['Fuel', 'M6 27V6h12v21M4 27h16M9 10h6v5H9zM18 14h3v9a2.5 2.5 0 0 0 5 0V11l-4-4'],
  'speed control': ['Speed control', 'M5 23a12 12 0 1 1 22 0M16 19l6-8M16 17a2 2 0 1 0 .01 0'],
  body: ['Body', 'M3 20l3-1 4-7h11l5 7 3 1v4H3zM9 21.5a3 3 0 1 0 .01 0M23 21.5a3 3 0 1 0 .01 0M15 12v7M7 19h19'],
  lights: ['Lights', 'M14 7c-7 0-10 4-10 9s3 9 10 9c3-5 3-13 0-18zM20 9l8-2M20 14h8M20 19h8M20 24l8 2'],
  visibility: ['Glass and wipers', 'M4 12c8-6 16-6 24 0l-4 13H8zM16 25 9 13M16 25a1.5 1.5 0 1 0 .01 0'],
  wheels: ['Wheels and tires', 'M16 4a12 12 0 1 0 .01 0M16 11a5 5 0 1 0 .01 0M16 4v7M16 21v7M4 16h7M21 16h7'],
  latches: ['Doors and latches', 'M8 28V9l6-5h11v24zM8 14h17M11 18h4'],
  'stability control': ['Stability control', 'M11 5h10l2 6v5H9v-5zM11 13h2M19 13h2M10 19c4 3-4 5 0 9M22 19c4 3-4 5 0 9'],
  'driver assistance': ['Driver assistance', 'M11 20h10l1.5 4v4h-13v-4zM16 16v-2M10 14a8 8 0 0 1 12 0M6 10a14 14 0 0 1 20 0'],
  other: ['Other', 'M16 4l12 22H4zM16 12v7M16 21.5v2'],
};
export const partIcon = (group: string) => {
  const [name, path] = PARTS[group] ?? PARTS.other!;
  return `<svg class="part" viewBox="0 0 32 32" role="img" aria-label="${esc(name)}"><path d="${path}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
};
