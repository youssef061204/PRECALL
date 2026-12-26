/** The panel around the lamps: district labels, and a readout for the lamp under the pointer. */
import { loadField, type Field, type Side } from './field';
import { PARTS, esc, num } from './format';

export async function mountPanel(root: HTMLElement, base: string, { ignite = true } = {}): Promise<{ field: Field; side: Side } | null> {
  const canvas = root.querySelector('canvas')!, labels = root.querySelector<HTMLElement>('.labels')!, readout = root.querySelector<HTMLElement>('.readout')!;
  let loaded: { field: Field; side: Side };
  try { loaded = await loadField(canvas, base, 6); }
  catch { root.classList.add('still'); return null; }            // the still image underneath stays
  const { field, side } = loaded;
  root.classList.add('live');
  const place = () => {
    labels.innerHTML = field.districts().filter((d) => d.w > 74 && d.h > 34)
      .map((d) => `<span style="left:${d.x}px;top:${d.y}px;max-width:${d.w}px">${PARTS[d.group]?.[0] ?? d.group}</span>`).join('');
  };
  canvas.addEventListener('fit', place);
  place();
  let current = -1;
  const point = (e: PointerEvent) => {
    const box = canvas.getBoundingClientRect(), lamp = field.lampAt(e.clientX - box.left, e.clientY - box.top);
    const index = lamp?.index ?? -1;
    if (index !== current) { current = field.hot = index; field.draw(); }
    readout.hidden = !lamp;
    canvas.style.cursor = lamp && side.cases[index]?.[2] ? 'pointer' : 'default';
    if (!lamp) return;
    const [car, name] = side.cases[index]!;
    readout.innerHTML = `<b>${esc(name)}</b><span>${esc(car)}</span><span>${num(lamp.shown)} report${lamp.shown === 1 ? '' : 's'}</span>`;
    const left = lamp.x > box.width * .6;
    readout.style.cssText = `${left ? `right:${box.width - lamp.x + lamp.r + 10}px` : `left:${lamp.x + lamp.r + 10}px`};top:${Math.min(box.height - 90, Math.max(8, lamp.y - 20))}px`;
  };
  canvas.addEventListener('pointermove', point);
  canvas.addEventListener('pointerdown', point);
  canvas.addEventListener('pointerleave', () => { current = field.hot = -1; readout.hidden = true; field.draw(); });
  canvas.addEventListener('click', () => { const to = side.cases[current]; if (to?.[2]) location.href = `${base}car/${to[2]}#case=${to[3]}`; });
  if (ignite) field.ignite();
  return loaded;
}
