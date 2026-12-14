/**
 * iBeto mobile — offline language tutor (prototype v0).
 * download model once -> load -> chat, all on-device (llama.cpp via llama.rn).
 */
import React, {useCallback, useEffect, useRef, useState} from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import {SafeAreaProvider, SafeAreaView} from 'react-native-safe-area-context';
import type {LlamaContext} from 'llama.rn';

import {DEFAULT_MODEL, DEFAULT_PACK} from './src/models';
import {credits, enabledChecks, factsStyle, grounding, retrieval, verdictReply, type Db} from './src/pack';
import {openInstalledPack, PACK_DIR} from './src/packStore';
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
  const [pack, setPack] = useState<Db | null>(null);
  const [showCredits, setShowCredits] = useState(false);
  const [packProgress, setPackProgress] = useState<number | null>(null);

  useEffect(() => {
    openInstalledPack()
      .then(setPack)
      .catch(() => setPack(null)); // no pack: the tutor still works, ungrounded
  }, []);

  const getPack = async () => {
    try {
      setPackProgress(0);
      await download(DEFAULT_PACK, setPackProgress, PACK_DIR);
      setPack(await openInstalledPack());
    } catch (e) {
      setMessages(m => [...m, {role: 'assistant', content: `⚠️ pack download: ${String(e)}`}]);
    } finally {
      setPackProgress(null);
    }
  };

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
      // check aux5 (§27.4): a flagged sentence gets the pack's own reply; the model is not called
      const fixed = pack ? verdictReply(pack, text) : '';
      if (fixed) {
        setMessages([...history, {role: 'assistant', content: fixed}]);
        return;
      }
      const facts = pack ? grounding(pack, text) : '';
      const out = await reply(ctx.current, history, setStreaming, facts);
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
        <View style={s.headerRow}>
          <Text style={s.title}>iBeto</Text>
          <Pressable onPress={() => setShowCredits(true)}>
            <Text style={s.link}>Credits</Text>
          </Pressable>
        </View>
        <Text style={s.sub}>
          {MODEL.name} · offline · {pack ? `${DEFAULT_PACK.name} · retrieval v${retrieval(pack)}${factsStyle(pack) > 1 ? ` · facts v${factsStyle(pack)}` : ''}${enabledChecks(pack).map(c => ` · check ${c}`).join('')}` : 'no language pack'}
          {stats ? ` · ${stats.tokensPerSecond.toFixed(1)} tok/s` : ''}
        </Text>
        {!pack && (
          <Pressable onPress={packProgress === null ? getPack : undefined}>
            <Text style={s.link}>
              {packProgress === null
                ? `Get the ${DEFAULT_PACK.name} (${GB(DEFAULT_PACK.bytes)} GB, verified facts)`
                : `Downloading pack… ${(packProgress * 100).toFixed(0)}%`}
            </Text>
          </Pressable>
        )}
      </View>
      <Credits db={pack} visible={showCredits} onClose={() => setShowCredits(false)} />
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

/** Required by docs/content/SOURCES.md: every pack credits the sources it is built from. */
function Credits({db, visible, onClose}: {db: Db | null; visible: boolean; onClose: () => void}) {
  const rows = db ? credits(db) : [];
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={s.root}>
        <ScrollView contentContainerStyle={s.credits}>
          <Text style={s.title}>Credits</Text>
          <Text style={[s.body, s.gap]}>
            This course is based on the open resources listed below, adapted by iBeto.
            Language packs are published under CC BY-SA 4.0.
          </Text>
          {rows.length === 0 && (
            <Text style={[s.body, s.gap]}>No language pack installed.</Text>
          )}
          {rows.map(r => (
            <View key={r.url} style={s.creditItem}>
              <Text style={s.creditTitle}>{r.title}</Text>
              <Text style={s.sub}>{r.author}</Text>
              <Text style={s.sub}>Licence: {r.license}</Text>
              <Text style={s.sub}>Changes: {r.changes}</Text>
              <Text style={s.link} onPress={() => Linking.openURL(r.url)}>
                {r.url}
              </Text>
            </View>
          ))}
          <Text style={[s.sub, s.gap]}>
            Model: {MODEL.name}, licence {MODEL.license}. Weights: {MODEL.url}
          </Text>
          <Pressable style={[s.btn, s.gap]} onPress={onClose}>
            <Text style={s.btnText}>Close</Text>
          </Pressable>
        </ScrollView>
      </SafeAreaView>
    </Modal>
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
  headerRow: {flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center'},
  link: {color: '#1f6feb', fontSize: 14},
  credits: {padding: 20},
  creditItem: {marginTop: 16, gap: 2},
  creditTitle: {fontSize: 16, fontWeight: '600'},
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
