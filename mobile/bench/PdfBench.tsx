// PDF-chat phone bench: embedding model and answer model in memory together, on prompts made on the Mac.
// Reads Documents/bench.json, writes Documents/bench_out.json after every step, so a crash (out of memory) leaves the
// last step reached. Timings only; the answers are kept so that they can be compared with the Mac's.
import React, {useEffect, useState} from 'react';
import {AppState, ScrollView, Text} from 'react-native';
import * as FS from '@dr.pogodin/react-native-fs';
import {Ask} from './Ask';
import {addNativeLogListener, initLlama, toggleNativeLog} from 'llama.rn';

type Item = {id: string; question: string; messages: {role: string; content: string}[]};
type Input = {runId: string; llm: string; embed: string; queryPrefix: string; chunks: string[]; items: Item[]};
const DOC = FS.DocumentDirectoryPath;
// Weights mapped from the file, not copied: copied ones count against the app's memory limit and got it killed.
const MAPPED = {use_mmap: true, use_mlock: false};
const now = () => performance.now();

async function run(input: Input, say: (s: string) => void) {
  const out: Record<string, unknown> & {items: unknown[]} = {runId: input.runId, step: 'start', items: []};
  const log: string[] = [];
  await toggleNativeLog(true);
  addNativeLogListener((level, text) => {
    if (!/^\.*$|create_tensor/.test(text.trim())) log.push(`${level} ${text.trim()}`.slice(0, 300));
    log.splice(0, log.length - 60);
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
    await save('both loaded');
    for (const [n, item] of input.items.entries()) {
      const start = now();
      const vector = (await emb.embedding(input.queryPrefix + item.question)).embedding;
      const queryMs = now() - start;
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
        id: item.id, atMs: start, queryMs, dims: vector.length, firstTokenMs: firstToken,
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
    <ScrollView contentContainerStyle={{padding: 40, paddingTop: 120}}>
      <Text style={{fontSize: 22}}>PDF bench: {status}</Text>
    </ScrollView>
  );
}
