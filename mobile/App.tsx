/**
 * iBeto mobile — offline language tutor (prototype v0).
 * download model once -> load -> chat, all on-device (llama.cpp via llama.rn).
 */
import React, {useCallback, useEffect, useRef, useState} from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Pressable,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import {SafeAreaProvider, SafeAreaView} from 'react-native-safe-area-context';
import type {LlamaContext} from 'llama.rn';

import {DEFAULT_MODEL} from './src/models';
import {
  download,
  isDownloaded,
  load,
  reply,
  type ChatMessage,
  type ReplyStats,
} from './src/llm';

type Phase =
  | {kind: 'checking'}
  | {kind: 'need-download'}
  | {kind: 'downloading'; fraction: number}
  | {kind: 'loading'; pct: number}
  | {kind: 'ready'}
  | {kind: 'error'; message: string};

const MODEL = DEFAULT_MODEL;
const GB = (b: number) => (b / 1e9).toFixed(2);

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <SafeAreaView style={s.root}>
        <Tutor />
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

function Tutor() {
  const [phase, setPhase] = useState<Phase>({kind: 'checking'});
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState('');
  const [streaming, setStreaming] = useState<string | null>(null);
  const [stats, setStats] = useState<ReplyStats | null>(null);
  const ctx = useRef<LlamaContext | null>(null);

  const loadModel = useCallback(async () => {
    try {
      setPhase({kind: 'loading', pct: 0});
      ctx.current = await load(MODEL, pct => setPhase({kind: 'loading', pct}));
      setPhase({kind: 'ready'});
    } catch (e) {
      setPhase({kind: 'error', message: String(e)});
    }
  }, []);

  useEffect(() => {
    isDownloaded(MODEL)
      .then(ok => (ok ? loadModel() : setPhase({kind: 'need-download'})))
      .catch(e => setPhase({kind: 'error', message: String(e)}));
    return () => {
      ctx.current?.release();
    };
  }, [loadModel]);

  const startDownload = async () => {
    try {
      setPhase({kind: 'downloading', fraction: 0});
      await download(MODEL, fraction => setPhase({kind: 'downloading', fraction}));
      await loadModel();
    } catch (e) {
      setPhase({kind: 'error', message: String(e)});
    }
  };

  const send = async () => {
    const text = draft.trim();
    if (!text || !ctx.current || streaming !== null) {
      return;
    }
    const history: ChatMessage[] = [...messages, {role: 'user', content: text}];
    setMessages(history);
    setDraft('');
    setStreaming('');
    try {
      const out = await reply(ctx.current, history, setStreaming);
      setMessages([...history, {role: 'assistant', content: out.text}]);
      setStats(out.stats);
    } catch (e) {
      setMessages([...history, {role: 'assistant', content: `⚠️ ${String(e)}`}]);
    } finally {
      setStreaming(null);
    }
  };

  const stop = () => ctx.current?.stopCompletion();

  if (phase.kind !== 'ready') {
    return <Setup phase={phase} onDownload={startDownload} onRetry={loadModel} />;
  }

  const shown =
    streaming !== null ? [...messages, {role: 'assistant' as const, content: streaming || '…'}] : messages;

  return (
    <KeyboardAvoidingView
      style={s.root}
      behavior="padding">
      <View style={s.header}>
        <Text style={s.title}>iBeto</Text>
        <Text style={s.sub}>
          {MODEL.name} · offline
          {stats ? ` · ${stats.tokensPerSecond.toFixed(1)} tok/s` : ''}
        </Text>
      </View>
      {shown.length === 0 && (
        <Text style={s.hint}>
          Try: "How do you say I'm hungry in German?" or write to me in any
          language.
        </Text>
      )}
      <FlatList
        style={s.list}
        data={[...shown].reverse()}
        inverted
        keyExtractor={(_, i) => String(shown.length - i)}
        renderItem={({item}) => (
          <View style={[s.bubble, item.role === 'user' ? s.user : s.bot]}>
            <Text style={s.msg}>{item.content}</Text>
          </View>
        )}
      />
      <View style={s.inputRow}>
        <TextInput
          style={s.input}
          value={draft}
          onChangeText={setDraft}
          placeholder="Message iBeto…"
          multiline
        />
        {streaming !== null ? (
          <Pressable style={s.btn} onPress={stop}>
            <Text style={s.btnText}>Stop</Text>
          </Pressable>
        ) : (
          <Pressable style={s.btn} onPress={send}>
            <Text style={s.btnText}>Send</Text>
          </Pressable>
        )}
      </View>
    </KeyboardAvoidingView>
  );
}

function Setup({
  phase,
  onDownload,
  onRetry,
}: {
  phase: Phase;
  onDownload: () => void;
  onRetry: () => void;
}) {
  return (
    <View style={s.center}>
      <Text style={s.title}>iBeto</Text>
      <Text style={s.sub}>Offline language tutor</Text>
      {phase.kind === 'checking' && <ActivityIndicator style={s.gap} />}
      {phase.kind === 'need-download' && (
        <>
          <Text style={[s.body, s.gap]}>
            iBeto runs entirely on your phone. It needs a one-time download of
            its language model ({MODEL.name}, {GB(MODEL.bytes)} GB). After that
            it works with no internet.
          </Text>
          <Pressable style={[s.btn, s.gap]} onPress={onDownload}>
            <Text style={s.btnText}>Download model</Text>
          </Pressable>
        </>
      )}
      {phase.kind === 'downloading' && (
        <Text style={[s.body, s.gap]}>
          Downloading… {(phase.fraction * 100).toFixed(0)}% of{' '}
          {GB(MODEL.bytes)} GB
        </Text>
      )}
      {phase.kind === 'loading' && (
        <Text style={[s.body, s.gap]}>Loading model… {phase.pct}%</Text>
      )}
      {phase.kind === 'error' && (
        <>
          <Text style={[s.error, s.gap]}>{phase.message}</Text>
          <Pressable style={[s.btn, s.gap]} onPress={onRetry}>
            <Text style={s.btnText}>Retry</Text>
          </Pressable>
        </>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  root: {flex: 1, backgroundColor: '#fafafa'},
  center: {flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24},
  header: {padding: 12, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: '#ccc'},
  title: {fontSize: 24, fontWeight: '700'},
  sub: {fontSize: 13, color: '#666'},
  body: {fontSize: 15, textAlign: 'center', lineHeight: 21},
  error: {fontSize: 14, color: '#b00020', textAlign: 'center'},
  gap: {marginTop: 16},
  list: {flex: 1, paddingHorizontal: 12},
  hint: {color: '#888', textAlign: 'center', marginTop: 24, paddingHorizontal: 24},
  bubble: {maxWidth: '85%', borderRadius: 14, padding: 10, marginVertical: 4},
  user: {alignSelf: 'flex-end', backgroundColor: '#d7eaff'},
  bot: {alignSelf: 'flex-start', backgroundColor: '#ececec'},
  msg: {fontSize: 16, lineHeight: 22},
  inputRow: {flexDirection: 'row', padding: 8, alignItems: 'flex-end'},
  input: {
    flex: 1,
    maxHeight: 120,
    borderWidth: 1,
    borderColor: '#ccc',
    borderRadius: 18,
    paddingHorizontal: 14,
    paddingVertical: 8,
    fontSize: 16,
    backgroundColor: '#fff',
  },
  btn: {
    marginLeft: 8,
    backgroundColor: '#1f6feb',
    borderRadius: 18,
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  btnText: {color: '#fff', fontWeight: '600'},
});
