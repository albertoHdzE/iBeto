// Try PDF chat by hand in the bench app. Documents/docs.json is made on the Mac (scripts/make_phone_docs.py); the phone
// does the rest itself: embeds the chunks, finds the passages, answers. Every question stands alone (no history).
import React, {useEffect, useRef, useState} from 'react';
import {KeyboardAvoidingView, NativeModules, Pressable, ScrollView, Text, TextInput, View} from 'react-native';
import * as FS from '@dr.pogodin/react-native-fs';
import {initLlama, type LlamaContext} from 'llama.rn';
import {stopRecording} from '../src/audio';

type Chunk = {page: number; text: string};
type Docs = {
  llm: string; embed: string; prompt: string; queryPrefix: string; docPrefix: string; k: number;
  docs: {name: string; chunks: Chunk[]}[];
};
const DOC = FS.DocumentDirectoryPath;
const LANGUAGES: Record<string, string> = {English: 'en', Spanish: 'es', German: 'de', French: 'fr', Japanese: 'ja'};
const VOICE: Record<string, string> = {en: 'en-US', es: 'es-MX', de: 'de-DE', fr: 'fr-FR', ja: 'ja-JP'};
const MAPPED = {use_mmap: true, use_mlock: false, n_gpu_layers: 99};

const unit = (v: number[]) => {
  const n = Math.hypot(...v) || 1;
  return v.map(x => x / n);
};
const dot = (a: number[], b: number[]) => a.reduce((s, x, i) => s + x * b[i], 0);

export function Ask() {
  const [docs, setDocs] = useState<Docs | null>(null);
  const [status, setStatus] = useState('Loading the models…');
  const [busy, setBusy] = useState(true);
  const [doc, setDoc] = useState(-1);
  const [language, setLanguage] = useState('English');
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [voice, setVoice] = useState(true); // the iPhone's own voice, until one of the tested voices runs here
  const turn = useRef(0); // a new question or 'voice off' silences what is still queued
  const [found, setFound] = useState<Chunk[]>([]);
  const models = useRef<{emb: LlamaContext; llm: LlamaContext} | null>(null);
  const vectors = useRef<Record<number, number[][]>>({});

  const guard = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (e) {
      setStatus(`Failed: ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    guard(async () => {
      const d: Docs = JSON.parse(await FS.readFile(`${DOC}/docs.json`, 'utf8'));
      const emb = await initLlama({model: `${DOC}/${d.embed}`, embedding: true, n_ctx: 2048, n_batch: 2048, n_ubatch: 2048, ...MAPPED});
      const llm = await initLlama({model: `${DOC}/${d.llm}`, n_ctx: 4096, ...MAPPED});
      models.current = {emb, llm};
      setDocs(d);
      setStatus('Choose a document');
    });
  }, []);

  const embed = async (text: string) => unit(Array.from((await models.current!.emb.embedding(text)).embedding));
  const open = (n: number) =>
    guard(async () => {
      setDoc(n);
      setAnswer('');
      setFound([]);
      const {chunks} = docs!.docs[n];
      if (!vectors.current[n]) {
        const rows: number[][] = [];
        for (const c of chunks) {
          rows.push(await embed(docs!.docPrefix + c.text));
          if (rows.length % 10 === 0) {
            setStatus(`Reading the document: ${rows.length} of ${chunks.length}`);
          }
        }
        vectors.current[n] = rows;
      }
      setStatus('Ask a question');
    });
  const hush = () => {
    turn.current += 1;
    stopRecording().catch(() => {});
  };
  const ask = () =>
    guard(async () => {
      hush();
      const mine = turn.current;
      let said = 0;
      let queue = Promise.resolve();
      const start = performance.now();
      const seconds = () => ((performance.now() - start) / 1000).toFixed(1);
      setAnswer('');
      setFound([]);
      setStatus('Thinking…');
      const q = await embed(docs!.queryPrefix + question.trim());
      const best = vectors.current[doc]
        .map((v, i) => [dot(v, q), i])
        .sort((a, b) => b[0] - a[0])
        .slice(0, docs!.k)
        .map(([, i]) => docs!.docs[doc].chunks[i]);
      setFound(best);
      const passages = best.map((c, i) => `[${i + 1}] ${c.text}`).join('\n\n');
      const system = docs!.prompt.split('{language}').join(language).split('{passages}').join(passages);
      let text = '';
      let first = '';
      const sayUpTo = (end: number) => {
        const part = text.slice(said, end).trim();
        said = end;
        if (voice && part) {
          queue = queue.then(async () => {
            if (turn.current === mine && !(await NativeModules.IBetoAudio.say(part, VOICE[LANGUAGES[language]])) && turn.current === mine) {
              setStatus('The phone could not speak this answer');
            }
          }).catch(e => setStatus(`Voice failed: ${String(e)}`));
        }
      };
      await models.current!.llm.completion(
        {
          messages: [{role: 'system', content: system}, {role: 'user', content: question.trim()}],
          temperature: 0.3, n_predict: 300, jinja: true, enable_thinking: false,
        },
        d => {
          text += d.token ?? '';
          first ||= seconds();
          setAnswer(text);
          const ends = [...text.slice(said).matchAll(/[.!?](?=\s)|[。！？]/g)];
          if (ends.length) {
            sayUpTo(said + ends[ends.length - 1].index + 1);
          }
        },
      );
      sayUpTo(text.length);
      setStatus(`First word after ${first} s, finished after ${seconds()} s`);
    });

  const chip = (label: string, on: boolean, press: () => void) => (
    <Pressable key={label} accessibilityRole="button" disabled={busy} onPress={press}
      style={{padding: 12, margin: 4, borderRadius: 10, backgroundColor: on ? '#1b2f91' : '#dde2f5'}}>
      <Text style={{fontSize: 16, color: on ? 'white' : 'black'}}>{label}</Text>
    </Pressable>
  );
  const ready = !busy && doc >= 0 && !!question.trim();
  return (
    <KeyboardAvoidingView behavior="padding" style={{flex: 1, backgroundColor: 'white'}}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding: 20, paddingTop: 70, paddingBottom: 60}}>
        <Text style={{fontSize: 16, color: '#444', marginBottom: 10}}>{status}</Text>
        <View style={{flexDirection: 'row', flexWrap: 'wrap'}}>{docs?.docs.map((d, n) => chip(d.name, n === doc, () => open(n)))}</View>
        <Text style={{fontSize: 14, color: '#444', marginTop: 10}}>Answer in</Text>
        <View style={{flexDirection: 'row', flexWrap: 'wrap'}}>{Object.keys(LANGUAGES).map(l => chip(l, l === language, () => setLanguage(l)))}</View>
        <View style={{flexDirection: 'row'}}>{chip(voice ? 'Voice on' : 'Voice off', voice, () => { hush(); setVoice(!voice); })}</View>
        <TextInput value={question} onChangeText={setQuestion} placeholder="Your question" placeholderTextColor="#666" multiline
          style={{fontSize: 18, color: 'black', borderWidth: 1, borderColor: '#888', borderRadius: 10, padding: 12, marginVertical: 12, minHeight: 60}} />
        <Pressable accessibilityRole="button" disabled={!ready} onPress={ask}
          style={{padding: 14, borderRadius: 10, alignItems: 'center', backgroundColor: ready ? '#1b2f91' : '#999'}}>
          <Text style={{fontSize: 18, color: 'white'}}>Ask</Text>
        </Pressable>
        <Text selectable style={{fontSize: 19, color: 'black', marginVertical: 16}}>{answer}</Text>
        {found.length > 0 && <Text style={{fontSize: 16, color: '#444'}}>Searched pages: {[...new Set(found.map(c => c.page))].join(', ')}</Text>}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
