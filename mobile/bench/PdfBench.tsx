// PDF-chat phone bench: embedding model and answer model in memory together, on prompts made on the Mac.
// Reads Documents/bench.json, writes Documents/bench_out.json after every step, so a crash (out of memory) leaves the
// last step reached. Timings only; the answers are kept so that they can be compared with the Mac's.
import React, {useEffect, useState} from 'react';
import {AppState, ScrollView, Text} from 'react-native';
import * as FS from '@dr.pogodin/react-native-fs';
import {Ask} from './Ask';
import {addNativeLogListener, initLlama, toggleNativeLog, type LlamaContext} from 'llama.rn';

type Item = {id: string; question: string; messages: {role: string; content: string}[]; candidates?: string[]};
/** A speed run: one way of loading the answer model, then reads and writes of fixed length, and pauses, in order. */
type Speed = {load: object; alsoLoad: string[]; read: number; write: number; steps: (number | 'bench')[]}; // number: pause, s
type Input = {speed?: Speed; runId: string; llm: string; embed: string; queryPrefix: string; chunks: string[]; items: Item[]; rerank?: string; pools?: number[]};
const DOC = FS.DocumentDirectoryPath;
// Weights mapped from the file, not copied: copied ones count against the app's memory limit and got it killed.
const MAPPED = {use_mmap: true, use_mlock: false};
const now = () => performance.now();
const SLOTS = 8;

/** Candidate numbers, best first. Through the parallel queue: llama.rn 0.13.0-rc.12's own rerank() samples a token from a
 *  model that has none and aborts the app. The queue reads one text per request at a time, so the texts are dealt out. */
async function rerank(rr: LlamaContext, question: string, texts: string[]): Promise<number[]> {
  const jobs = Array.from({length: Math.min(SLOTS, texts.length)}, async (_, s) => {
    const mine = texts.map((_t, i) => i).filter(i => i % SLOTS === s);
    const {promise} = await rr.parallel.rerank(question, mine.map(i => texts[i]));
    return (await promise).map(x => ({i: mine[x.index], score: x.score}));
  });
  return (await Promise.all(jobs)).flat().sort((a, b) => b.score - a.score).map(x => x.i);
}

/** llama.rn's own bench(): it waits for the GPU before it stops the clock. The timings of completion() do not: they start
 *  counting the writing while the last part of the prompt is still being read. */
async function speed(input: Input, s: Speed, out: Record<string, unknown> & {items: unknown[]}, log: string[], save: (step: string) => Promise<void>) {
  for (const file of s.alsoLoad) { // only held in memory, to see what their presence costs
    await save(`loading ${file}`);
    await initLlama({model: `${DOC}/${file}`, embedding: true, n_ctx: 2048, n_batch: 2048, n_gpu_layers: 99, ...MAPPED});
  }
  log.length = 0;
  await save('loading answer model');
  const t = now();
  const llm = await initLlama({model: `${DOC}/${input.llm}`, n_ctx: 4096, n_gpu_layers: 99, ...MAPPED, ...s.load});
  out.llmLoadMs = now() - t;
  out.loadLog = log.filter(l => !/pipeline|kv +\d+:|control token/.test(l));
  const start = now();
  for (const [n, step] of s.steps.entries()) {
    if (step === 'bench') {
      const atMs = now() - start;
      out.items.push({atMs, ...(await llm.bench(s.read, s.write, 1, 1))});
      await save(`step ${n + 1}/${s.steps.length}`);
    } else {
      for (let left = step; left > 0; left -= 10) {
        await save(`step ${n + 1}: pause, ${left} s left`);
        await new Promise<void>(r => setTimeout(r, Math.min(left, 10) * 1000));
      }
    }
  }
  await save('done');
}

async function run(input: Input, say: (s: string) => void) {
  const out: Record<string, unknown> & {items: unknown[]} = {runId: input.runId, step: 'start', items: []};
  const log: string[] = [];
  await toggleNativeLog(true);
  addNativeLogListener((level, text) => {
    if (!/^\.*$|create_tensor/.test(text.trim())) log.push(`${level} ${text.trim()}`.slice(0, 300));
    log.splice(0, log.length - (input.speed ? 2000 : 60));
  });
  const save = async (step: string) => {
    out.step = step;
    out.appState = AppState.currentState;
    out.log = log;
    say(step);
    await FS.writeFile(`${DOC}/bench_out.json`, JSON.stringify(out), 'utf8');
  };
  const beat = setInterval(() => save(String(out.step)).catch(() => {}), 5000); // a stall still brings its log
  try {
    if (input.speed) {
      return await speed(input, input.speed, out, log, save);
    }
    await save('loading embedding model');
    let t = now();
    const emb = await initLlama({model: `${DOC}/${input.embed}`, embedding: true, n_ctx: 2048, n_batch: 2048, n_ubatch: 2048, n_gpu_layers: 99, ...MAPPED});
    out.embedLoadMs = now() - t;
    t = now();
    await save('embedding model loaded');
    for (const c of input.chunks) {
      await emb.embedding(c);
    }
    out.chunkMs = (now() - t) / input.chunks.length;
    await save('loading answer model');
    t = now();
    const llm = await initLlama({model: `${DOC}/${input.llm}`, n_ctx: 4096, n_gpu_layers: 99, ...MAPPED});
    out.llmLoadMs = now() - t;
    let rr: LlamaContext | undefined;
    if (input.rerank) { // a third model, that puts the item's candidates in order before the answer
      await save('loading reranker');
      t = now();
      rr = await initLlama({model: `${DOC}/${input.rerank}`, embedding: true, pooling_type: 'rank', n_ctx: 4096, n_batch: 4096, n_ubatch: 4096, n_parallel: SLOTS, n_gpu_layers: 99, ...MAPPED});
      await rr.parallel.enable({n_parallel: SLOTS, n_batch: 4096});
      out.rerankLoadMs = now() - t;
      const timed: unknown[] = [];
      out.pools = timed;
      for (const item of input.items.slice(0, 3)) {
        for (const pool of input.pools ?? []) {
          t = now();
          const ranked = await rerank(rr, item.question, item.candidates!.slice(0, pool));
          timed.push({id: item.id, pool, ms: now() - t, best: ranked.slice(0, 3)});
          await save(`reranked ${timed.length}`);
        }
      }
    }
    await save('all loaded');
    for (const [n, item] of input.items.entries()) {
      const start = now();
      const vector = (await emb.embedding(input.queryPrefix + item.question)).embedding;
      const queryMs = now() - start;
      const ranked = rr && (await rerank(rr, item.question, item.candidates!));
      const rerankMs = now() - start - queryMs;
      let text = '';
      let firstToken = 0;
      let firstSentence = 0;
      const r = await llm.completion(
        {messages: item.messages, temperature: 0.3, seed: 1, n_predict: 300, jinja: true, enable_thinking: false},
        d => {
          text += d.token ?? '';
          firstToken ||= now() - start;
          if (!firstSentence && /[.!?](\s|$)/.test(text)) {
            firstSentence = now() - start;
          }
        },
      );
      out.items.push({
        id: item.id, atMs: start, queryMs, rerankMs, ranked, dims: vector.length, firstTokenMs: firstToken,
        firstSentenceMs: firstSentence, totalMs: now() - start, timings: r.timings, answer: r.text,
      });
      await save(`answer ${n + 1}/${input.items.length}`);
    }
    await save('done');
  } catch (e) {
    out.error = String(e);
    await save('failed');
  } finally {
    clearInterval(beat);
  }
}

export function PdfBench() {
  const [status, setStatus] = useState('');
  const [ask, setAsk] = useState(false); // no timed run waiting: the screen to try it by hand
  useEffect(() => {
    (async () => {
      const f = `${DOC}/bench.json`;
      if (await FS.exists(f)) {
        const input: Input = JSON.parse(await FS.readFile(f, 'utf8'));
        await FS.unlink(f);
        await run(input, setStatus);
      } else {
        setAsk(true);
      }
    })().catch(e => setStatus(String(e)));
  }, []);
  if (ask) {
    return <Ask />;
  }
  return (
    <ScrollView style={{backgroundColor: 'white'}} contentContainerStyle={{padding: 40, paddingTop: 120}}>
      <Text style={{fontSize: 22, color: 'black'}}>PDF bench: {status}</Text>
    </ScrollView>
  );
}
