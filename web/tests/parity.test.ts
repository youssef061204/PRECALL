import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import * as ort from 'onnxruntime-web/wasm';
import { Tokenizer } from '../src/engine/tokenizer';
import model from '../src/model.json';
import cases from './parity.json';

const PREFIX = 'Represent this sentence for searching relevant passages: ';
const file = (name: string) => readFileSync(new URL(`../public/model/${name}`, import.meta.url));
const tokenizer = new Tokenizer(file(`vocab.${model.version}.txt`).toString('utf8'));

test('the browser tokenizer gives exactly the ids Python gives', () => {
  for (const c of cases) expect(tokenizer.encode(PREFIX + c.text, 96), c.text).toEqual(c.ids);
});

test('the same file gives the same vector in the browser runtime as in Python', async () => {
  ort.env.wasm.numThreads = 1;
  const session = await ort.InferenceSession.create(new Uint8Array(file(`encoder.${model.version}.onnx`)));
  let worst = 1;
  for (const c of cases) {
    const ids = BigInt64Array.from(c.ids, BigInt), shape = [1, ids.length];
    const out = await session.run({ input_ids: new ort.Tensor('int64', ids, shape), attention_mask: new ort.Tensor('int64', new BigInt64Array(ids.length).fill(1n), shape) });
    const v = out.vector!.data as Float32Array;
    worst = Math.min(worst, c.vector.reduce((s, x, i) => s + x * v[i]!, 0));
  }
  console.log('worst cosine', worst);
  expect(worst).toBeGreaterThan(0.999);
}, 60000);
