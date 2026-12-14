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
import {
  credits,
  enabledChecks,
  factsStyle,
  grounding,
  lessonContext,
  coursePointer,
  quizCheck,
  quizItems,
  retrieval,
  units,
  unitNotes,
  unitVocab,
  verdictReply,
  type Db,
  type QuizVerdict,
  type Unit,
} from './src/pack';
import {DEFAULT_SETTINGS, loadSettings, REPLY_LANGUAGES, saveSettings, type Settings} from './src/settings';
import {openInstalledPack, PACK_DIR} from './src/packStore';
import {
  download,
  isDownloaded,
  load,
  reply,
  tutorSetup,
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

type Quiz = {queue: [string, string[]][]; asked: [string, string[]] | null; right: number; done: number};

/** The quiz's words to the learner, written by code: the verdict is quizCheck's, the answer the course's. */
const QUIZ_SAYS: Record<QuizVerdict, (t: string) => string> = {
  right: t => `Right! ${t}`,
  case: t => `Right, but mind the capital letters: ${t}`,
  article: t => `Almost: German nouns go with their article: ${t}`,
  wrong: t => `Not quite. The course says: ${t}`,
};
const quizAsk = (q: [string, string[]]) => `How do you say "${q[0]}" in German?`;
function shuffled<T>(xs: T[]): T[] {
  const a = [...xs];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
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
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [showCourse, setShowCourse] = useState(false);
  const [showLanguage, setShowLanguage] = useState(false);
  const [quiz, setQuiz] = useState<Quiz | null>(null);

  useEffect(() => {
    loadSettings().then(setSettings);
  }, []);
  const updateSettings = (s: Settings) => {
    setSettings(s);
    saveSettings(s).catch(() => {}); // the setting still applies this session
  };
  const unit: Unit | null = (pack && settings.unit && units(pack).find(u => u.id === settings.unit)) || null;

  const startLesson = (u: Unit) => {
    updateSettings({...settings, unit: u.id});
    setQuiz(null);
    setShowCourse(false);
    setMessages(m => [...m, {role: 'assistant', content:
      `Lesson: ${u.title}. Ask me anything about this chapter, or tap Quiz to practise its words.`}]);
  };
  const leaveLesson = () => {
    updateSettings({...settings, unit: null});
    setQuiz(null);
    if (unit) {
      setMessages(m => [...m, {role: 'assistant', content: `You left ${unit.title}. Open Course to pick a chapter.`}]);
    }
  };
  const startQuiz = () => {
    if (!pack || !unit) {
      return;
    }
    const [first, ...rest] = shuffled(quizItems(pack, unit.id));
    setQuiz({queue: rest, asked: first, right: 0, done: 0});
    setMessages(m => [...m, {role: 'assistant', content: `Quiz on ${unit.title}. ${quizAsk(first)}`}]);
  };
  const stopQuiz = () => {
    if (quiz) {
      setMessages(m => [...m, {role: 'assistant', content: `Quiz over: ${quiz.right} of ${quiz.done} right.`}]);
    }
    setQuiz(null);
  };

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
    // a question during the quiz goes to the tutor; the quiz word stays open
    if (quiz?.asked && !text.endsWith('?')) {
      // the quiz is code: checked against the course's own list, the model is not called
      const v = quizCheck(quiz.asked[1], text);
      const ok = v === 'right' || v === 'case';
      const [next, ...rest] = quiz.queue;
      const said = QUIZ_SAYS[v](quiz.asked[1].join(' / '));
      setQuiz({queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1});
      setMessages([...history, {role: 'assistant', content: next ? `${said}\n\n${quizAsk(next)}` : `${said}\n\nThat was the last word.`}]);
      return;
    }
    setStreaming('');
    try {
      // check aux5 (§27.4): a flagged sentence gets the pack's own reply; the model is not called
      const fixed = pack ? verdictReply(pack, text) : '';
      if (fixed) {
        setMessages([...history, {role: 'assistant', content: fixed}]);
        return;
      }
      const facts = pack ? grounding(pack, text, unit?.id ?? null) : '';
      const lesson = pack && unit ? lessonContext(pack, unit.id) : null;
      const out = await reply(ctx.current, history, setStreaming, facts, tutorSetup(settings.language, lesson));
      // §28.2: the chapter that teaches the topic the learner named, written by code
      const pointer = pack ? coursePointer(pack, text, unit?.id ?? null) : '';
      setMessages([...history, {role: 'assistant', content: pointer ? `${out.text}\n\n${pointer}` : out.text}]);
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
          <View style={s.headerLinks}>
            {pack && (
              <Pressable onPress={() => setShowCourse(true)}>
                <Text style={s.link}>Course</Text>
              </Pressable>
            )}
            <Pressable onPress={() => setShowLanguage(true)}>
              <Text style={s.link}>{REPLY_LANGUAGES.find(([, n]) => n === settings.language)?.[0] ?? settings.language}</Text>
            </Pressable>
            <Pressable onPress={() => setShowCredits(true)}>
              <Text style={s.link}>Credits</Text>
            </Pressable>
          </View>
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
      {unit && (
        <View style={s.lessonBar}>
          <Text style={s.lessonTitle} numberOfLines={1}>
            {unit.title}
            {quiz ? ` · quiz ${quiz.right}/${quiz.done}` : ''}
          </Text>
          <Pressable onPress={quiz ? stopQuiz : startQuiz}>
            <Text style={s.link}>{quiz ? 'Stop quiz' : 'Quiz'}</Text>
          </Pressable>
          <Pressable onPress={leaveLesson}>
            <Text style={s.link}>Leave</Text>
          </Pressable>
        </View>
      )}
      <Credits db={pack} visible={showCredits} onClose={() => setShowCredits(false)} />
      {pack && <Course db={pack} visible={showCourse} onStart={startLesson} onClose={() => setShowCourse(false)} />}
      <Language
        visible={showLanguage}
        value={settings.language}
        onPick={language => {
          updateSettings({...settings, language});
          setShowLanguage(false);
        }}
      />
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
          placeholder={quiz ? 'Your answer in German (or ask with ?)…' : 'Message iBeto…'}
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

/** The course in the pack: chapters, then one chapter's words and grammar notes. */
function Course({db, visible, onStart, onClose}: {db: Db; visible: boolean; onStart: (u: Unit) => void; onClose: () => void}) {
  const [open, setOpen] = useState<Unit | null>(null);
  const close = () => {
    setOpen(null);
    onClose();
  };
  const vocab = open ? unitVocab(db, open.id) : [];
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={close}>
      <SafeAreaView style={s.root}>
        <ScrollView contentContainerStyle={s.credits}>
          {!open && (
            <>
              <Text style={s.title}>Course</Text>
              <Text style={[s.sub, s.gap]}>{units(db)[0]?.course}. Pick a chapter.</Text>
              {units(db).map(u => (
                <Pressable key={u.id} style={s.creditItem} onPress={() => setOpen(u)}>
                  <Text style={s.creditTitle}>{u.title}</Text>
                  <Text style={s.sub}>
                    Level {u.level} · {unitVocab(db, u.id).length} words · {unitNotes(db, u.id).length} grammar notes
                  </Text>
                </Pressable>
              ))}
            </>
          )}
          {open && (
            <>
              <Pressable onPress={() => setOpen(null)}>
                <Text style={s.link}>‹ All chapters</Text>
              </Pressable>
              <Text style={[s.title, s.gap]}>{open.title}</Text>
              <Pressable style={[s.btn, s.gap]} onPress={() => { setOpen(null); onStart(open); }}>
                <Text style={s.btnText}>Start this lesson</Text>
              </Pressable>
              <Text style={[s.creditTitle, s.gap]}>Grammar</Text>
              {unitNotes(db, open.id).map(n => (
                <Text key={n.id} style={s.link} onPress={() => Linking.openURL(n.url)}>
                  {n.title}
                </Text>
              ))}
              <Text style={[s.creditTitle, s.gap]}>Words</Text>
              {vocab.map((v, i) => (
                <View key={i}>
                  {(i === 0 || vocab[i - 1].topic !== v.topic) && <Text style={[s.sub, s.gap]}>{v.topic}</Text>}
                  <Text style={s.msg}>
                    {v.target} <Text style={s.sub}>— {v.gloss}</Text>
                  </Text>
                </View>
              ))}
            </>
          )}
          <Pressable style={[s.btn, s.gap]} onPress={close}>
            <Text style={s.btnText}>Close</Text>
          </Pressable>
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

/** The language every reply is written in (ibeto/prompts/reply_language.md). */
function Language({visible, value, onPick}: {visible: boolean; value: string; onPick: (name: string) => void}) {
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={() => onPick(value)}>
      <SafeAreaView style={s.root}>
        <View style={s.credits}>
          <Text style={s.title}>Reply language</Text>
          <Text style={[s.sub, s.gap]}>iBeto always answers in this language, even when you write German.</Text>
          {REPLY_LANGUAGES.map(([label, name]) => (
            <Pressable key={name} style={s.creditItem} onPress={() => onPick(name)}>
              <Text style={[s.creditTitle, name === value && s.link]}>{label}</Text>
            </Pressable>
          ))}
        </View>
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
  headerLinks: {flexDirection: 'row', gap: 16},
  lessonBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#eef4ff',
  },
  lessonTitle: {flex: 1, fontSize: 14, fontWeight: '600'},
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
