/** Turns a question into a vector, off the main thread. What the visitor types never leaves this worker. */
import * as ort from 'onnxruntime-web/wasm';
import wasmUrl from 'onnxruntime-web/ort-wasm-simd-threaded.wasm?url';
import mjsUrl from 'onnxruntime-web/ort-wasm-simd-threaded.mjs?url';
import { Tokenizer } from './tokenizer';

export type Ask = { id: number; text: string };
export type Told =
  | { type: 'progress'; loaded: number; total: number }
  | { type: 'ready' }
  | { type: 'vector'; id: number; vector: Float32Array; ms: number }
  | { type: 'error'; id?: number; message: string };

const PREFIX = 'Represent this sentence for searching relevant passages: ';
const say = (message: Told, move: Transferable[] = []) => (self as unknown as Worker).postMessage(message, move);

ort.env.wasm.wasmPaths = { wasm: wasmUrl, mjs: mjsUrl };
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

async function download(url: string, cacheName: string): Promise<Uint8Array> {
  // The Cache API is missing on plain-http pages and in some private windows; the model still works, it just isn't kept.
  const cache = 'caches' in self ? await caches.open(cacheName).catch(() => null) : null;
  const kept = await cache?.match(url);
  if (kept) return new Uint8Array(await kept.arrayBuffer());
  const response = await fetch(url);
  if (!response.ok || !response.body) throw new Error(`The search model could not be downloaded (${response.status}).`);
  const total = Number(response.headers.get('x-size') ?? response.headers.get('content-length')) || 0;
  const reader = response.body.getReader();
  const parts: Uint8Array[] = [];
  let loaded = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    loaded += value.length;
    say({ type: 'progress', loaded, total });
  }
  const bytes = new Uint8Array(loaded);
  let at = 0;
  for (const part of parts) { bytes.set(part, at); at += part.length; }
  await cache?.put(url, new Response(bytes)).catch(() => undefined);
  return bytes;
}

let ready: Promise<{ session: ort.InferenceSession; tokenizer: Tokenizer }> | undefined;

function start(base: string, version: string) {
  ready ??= (async () => {
    const name = `precall-model-${version}`;
    if ('caches' in self) for (const key of await caches.keys().catch(() => [])) {
      if (key.startsWith('precall-model-') && key !== name) await caches.delete(key);
    }
    const [model, vocabulary] = await Promise.all([
      download(`${base}model/encoder.${version}.onnx`, name),
      fetch(`${base}model/vocab.${version}.txt`).then((r) => { if (!r.ok) throw new Error('The word list could not be downloaded.'); return r.text(); }),
    ]);
    const session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
    say({ type: 'ready' });
    return { session, tokenizer: new Tokenizer(vocabulary) };
  })();
  ready.catch(() => { ready = undefined; });
  return ready;
}

self.onmessage = async ({ data }: MessageEvent<{ start: { base: string; version: string } } | Ask>) => {
  try {
    if ('start' in data) { await start(data.start.base, data.start.version); return; }
    if (!ready) throw new Error('The search model is not loaded.');
    const { session, tokenizer } = await ready;
    const began = performance.now();
    const ids = tokenizer.encode(PREFIX + data.text, 96);
    const shape = [1, ids.length];
    const result = await session.run({
      input_ids: new ort.Tensor('int64', BigInt64Array.from(ids, BigInt), shape),
      attention_mask: new ort.Tensor('int64', new BigInt64Array(ids.length).fill(1n), shape),
    });
    const vector = new Float32Array(result.vector!.data as Float32Array);
    say({ type: 'vector', id: data.id, vector, ms: performance.now() - began }, [vector.buffer]);
  } catch (error) {
    say({ type: 'error', id: 'id' in data ? data.id : undefined, message: error instanceof Error ? error.message : String(error) });
  }
};
