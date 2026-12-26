/** Page-side handle on the search worker. */
import type { Told } from './worker';
import model from '../model.json';

export type Status = { state: 'idle' | 'loading' | 'ready' | 'failed'; share: number; message?: string };

let worker: Worker | undefined, next = 1;
let status: Status = { state: 'idle', share: 0 };
const waiting = new Map<number, { resolve: (v: Float32Array) => void; reject: (e: Error) => void }>();
const listeners = new Set<(s: Status) => void>();
const set = (s: Status) => { status = s; listeners.forEach((f) => f(s)); };

export function watchStatus(f: (s: Status) => void) { listeners.add(f); f(status); return () => listeners.delete(f); }

export function warm() {
  if (worker && status.state !== 'failed') return;
  worker?.terminate();
  worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' });
  set({ state: 'loading', share: 0 });
  worker.onerror = () => fail('Search could not start in this browser.');
  worker.onmessage = ({ data }: MessageEvent<Told>) => {
    if (data.type === 'progress') set({ state: 'loading', share: Math.min(1, data.loaded / model.bytes) });
    if (data.type === 'ready') set({ state: 'ready', share: 1 });
    if (data.type === 'vector') { waiting.get(data.id)?.resolve(data.vector); waiting.delete(data.id); }
    if (data.type === 'error') {
      if (data.id === undefined) fail(data.message);
      else { waiting.get(data.id)?.reject(new Error(data.message)); waiting.delete(data.id); }
    }
  };
  worker.postMessage({ start: { base: new URL(document.body.dataset.base!, location.href).href, version: model.version } });
}

function fail(message: string) {
  set({ state: 'failed', share: 0, message });
  waiting.forEach((w) => w.reject(new Error(message)));
  waiting.clear();
}

export function embed(text: string): Promise<Float32Array> {
  warm();
  return new Promise((resolve, reject) => { const id = next++; waiting.set(id, { resolve, reject }); worker!.postMessage({ id, text }); });
}
