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
  noteSections,
  retrieval,
  packCoverage,
  units,
  unitNotes,
  unitVocab,
  type Db,
  type Target,
  type Unit,
} from './src/pack';
import {
  activeTarget,
  DEFAULT_SETTINGS,
  loadSettings,
  REPLY_LANGUAGES,
  saveSettings,
  type Settings,
} from './src/settings';
import {
  closePack,
  germanPackOutdated,
  installPack,
  openInstalledPack,
  openInstalledPacks,
  preparePacks,
  TARGET_PACKS,
  TARGETS,
} from './src/packStore';
import {targetName} from './src/courseStrings';
import {
  lessonLeft,
  lessonStarted,
  prepareModel,
  quizStart,
  quizStop,
  releaseQuietly,
  stopGeneration,
  targetSwitchedSays,
  turn,
  type ModelPhase,
  type Quiz,
} from './src/tutor';
import {pendingSelftest, runSelftest} from './src/selftest';
import {hasLessonPath, markDone, migrateProgress, resolveAlias, unitStatus, type Progress} from './src/course';
import {LessonView} from './src/LessonView';
import {course} from './src/courses';
import {type ChatMessage, type ReplyStats} from './src/llm';

type Phase = ModelPhase;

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
  // installed packs by course language: German is downloaded in the app, the French pilot ships with it
  const [packs, setPacks] = useState<Partial<Record<Target, Db>>>({});
  const packsRef = useRef<Partial<Record<Target, Db>>>({});
  packsRef.current = packs;
  // the installed German pack is not the verified one the app offers (e.g. pack-de-v1): an update is offered
  const [germanOutdated, setGermanOutdated] = useState(false);
  const [showTarget, setShowTarget] = useState(false);
  const [showCredits, setShowCredits] = useState(false);
  const [packProgress, setPackProgress] = useState<number | null>(null);
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [showCourse, setShowCourse] = useState(false);
  const [showLanguage, setShowLanguage] = useState(false);
  const [quiz, setQuizState] = useState<Quiz | null>(null);
  // the chapter's lesson path (packs with one): open or not, and a step to open first
  const [lesson, setLesson] = useState<{focus: number | null} | null>(null);
  // Refs are read synchronously: a second tap before the re-render sees the first (double taps), and async work
  // that finishes after unmount does nothing.
  const mounted = useRef(true);
  const modelBusy = useRef(false);
  const packBusy = useRef(false);
  const sending = useRef(false);
  const quizRef = useRef<Quiz | null>(null);
  const lessonEpoch = useRef(0); // bumped by every lesson/quiz action: a reply finishing later does not undo it
  const chatEpoch = useRef(0); // bumped by a course switch: a reply finishing later is dropped, not shown in the new chat
  const settingsRef = useRef<Settings>(DEFAULT_SETTINGS);
  const settingsLoaded = useRef(false);
  const settingsPatch = useRef<Partial<Settings>>({});

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const setQuiz = (q: Quiz | null) => {
    quizRef.current = q;
    setQuizState(q);
  };

  useEffect(() => {
    loadSettings().then(loaded => {
      // a change made before the file was read is merged into it, not saved over it (keeps the stored settings)
      const patch = settingsPatch.current;
      const next = {...loaded, ...patch};
      settingsLoaded.current = true;
      settingsRef.current = next;
      if (mounted.current) {
        setSettings(next);
      }
      if (Object.keys(patch).length > 0) {
        saveSettings(next).catch(() => {});
      }
    });
  }, []);
  const updateSettings = (patch: Partial<Settings>) => {
    const next = {...settingsRef.current, ...patch};
    settingsRef.current = next;
    setSettings(next);
    if (settingsLoaded.current) {
      saveSettings(next).catch(() => {}); // the setting still applies this session
    } else {
      settingsPatch.current = {...settingsPatch.current, ...patch};
    }
  };
  const target = activeTarget(settings.target, packs);
  const pack: Db | null = packs[target] ?? null;
  const unit: Unit | null = (pack && settings.unit && units(pack).find(u => u.id === settings.unit)) || null;
  const withPath = !!pack && hasLessonPath(pack);

  // A chapter saved by an older pack (the French pilot's fi-01/02/03) moves to the chapter that now teaches it,
  // opened at that topic; unknown ids are left as they are (the lesson bar simply does not show).
  useEffect(() => {
    const saved = settings.unit;
    if (!pack || !saved || unit) {
      return;
    }
    const moved = resolveAlias(pack, saved);
    if (moved) {
      updateSettings({unit: moved.unit});
      setLesson({focus: moved.ord});
    }
  }, [pack, settings.unit, unit]);

  // Progress saved by step position (build 4) moves onto step keys once this course's pack is open.
  useEffect(() => {
    if (!pack || !settingsLoaded.current) {
      return; // before the saved settings are read there is nothing to move (and nothing to overwrite)
    }
    const migrated = migrateProgress(pack, settingsRef.current.progress);
    if (migrated !== settingsRef.current.progress) {
      updateSettings({progress: migrated});
    }
  }, [pack, settings.progress]);

  /** Switch course language: lesson, quiz and chat start afresh (nothing of one course reaches the other). */
  const switchTarget = (t: Target) => {
    setShowTarget(false);
    if (t === target || (!packs[t] && !TARGET_PACKS[t].download)) {
      return; // German without its pack is still chosen: its download link shows
    }
    lessonEpoch.current++;
    chatEpoch.current++;
    if (sending.current) {
      stopGeneration(ctx.current);
    }
    updateSettings({target: t, unit: null});
    setQuiz(null);
    setLesson(null);
    setDraft('');
    setStats(null);
    setStreaming(null);
    setMessages([targetSwitchedSays(packs[t] ?? null, t, settingsRef.current.language)]);
  };

  const startLesson = (u: Unit) => {
    lessonEpoch.current++;
    updateSettings({unit: u.id});
    setQuiz(null);
    setShowCourse(false);
    setMessages(m => [...m, lessonStarted(u, settingsRef.current.language, target)]);
    if (pack && hasLessonPath(pack)) {
      setLesson({focus: null});
    }
  };
  const stepDone = (key: string, result: {right: number; total: number}) => {
    const id = settingsRef.current.unit;
    if (id) {
      updateSettings({progress: markDone(settingsRef.current.progress, id, key, result)});
    }
  };
  const leaveLesson = () => {
    const id = settingsRef.current.unit;
    if (!id) {
      return; // a second tap
    }
    const left = pack ? units(pack).find(u => u.id === id) : undefined;
    lessonEpoch.current++;
    updateSettings({unit: null});
    setQuiz(null);
    setLesson(null);
    if (left) {
      setMessages(m => [...m, lessonLeft(left, settingsRef.current.language)]);
    }
  };
  const startQuiz = () => {
    if (!pack || !unit || quizRef.current) {
      return;
    }
    lessonEpoch.current++;
    const q = quizStart(pack, unit, 'random', settingsRef.current.language);
    setQuiz(q.quiz);
    // an empty chapter's notice once, however often Quiz is tapped
    setMessages(m => (m[m.length - 1]?.content === q.message.content ? m : [...m, q.message]));
  };
  const stopQuiz = () => {
    const q = quizRef.current;
    if (!q) {
      return; // a second tap
    }
    lessonEpoch.current++;
    setQuiz(null);
    setMessages(m => [...m, quizStop(q, settingsRef.current.language)]);
  };

  useEffect(() => {
    // finish or undo an interrupted pack update, install the bundled French pack, then open what is there
    packBusy.current = true;
    preparePacks()
      .then(async problems => {
        const found = await openInstalledPacks();
        if (mounted.current) {
          setPacks(found);
          for (const p of problems) {
            setMessages(m => [...m, {role: 'assistant', content: `⚠️ language pack: ${p}`, code: true}]);
          }
        }
        if (found.de && (await germanPackOutdated().catch(() => false)) && mounted.current) {
          setGermanOutdated(true);
        }
      })
      .catch(() => {}) // no pack: the tutor still works, ungrounded
      .finally(() => {
        packBusy.current = false;
      });
  }, []);

  /** Download the verified German pack (first install, or the update from an older pack). The old pack stays
   * open and usable until the new file is complete and checked; settings are not touched. */
  const getPack = async () => {
    if (packBusy.current) {
      return;
    }
    packBusy.current = true;
    try {
      setPackProgress(0);
      await installPack(DEFAULT_PACK, f => mounted.current && setPackProgress(f), () => {
        if (sending.current) {
          chatEpoch.current++; // a reply still reading the old pack is dropped, not shown half-grounded
          stopGeneration(ctx.current);
        }
        closePack(packsRef.current.de);
        setPacks(cur => ({...cur, de: undefined}));
      });
      const p = await openInstalledPack('de');
      if (mounted.current) {
        setPacks(cur => ({...cur, de: p ?? undefined}));
        setGermanOutdated(false);
      }
    } catch (e) {
      if (mounted.current) {
        setMessages(m => [...m, {role: 'assistant', content: `⚠️ pack download: ${String(e)}`, code: true}]);
      }
    } finally {
      packBusy.current = false;
      if (mounted.current) {
        setPackProgress(null);
      }
    }
  };

  // One model operation at a time (start-up check, Download, Retry, Download again); see prepareModel.
  const prepare = useCallback(async (mode: 'check' | 'download' | 'redownload') => {
    if (modelBusy.current || ctx.current) {
      return; // a second tap, or already loaded
    }
    modelBusy.current = true;
    try {
      const c = await prepareModel(MODEL, mode, setPhase, () => mounted.current);
      if (c) {
        ctx.current = c;
        setPhase({kind: 'ready'});
      }
    } finally {
      modelBusy.current = false;
    }
  }, []);

  useEffect(() => {
    prepare('check');
    return () => {
      const c = ctx.current;
      ctx.current = null;
      if (c) {
        stopGeneration(c).finally(() => releaseQuietly(c));
      }
    };
  }, [prepare]);

  const send = async () => {
    const text = draft.trim();
    if (!text || sending.current) {
      return;
    }
    sending.current = true;
    const base = messages;
    const epoch = lessonEpoch.current;
    const chat = chatEpoch.current;
    const live = () => mounted.current && chat === chatEpoch.current;
    // no model (absent, downloading, loading, failed): quiz and pack verdicts still answer, by code (tutor.turn)
    const model = phase.kind === 'ready' ? ctx.current : null;
    setMessages([...base, {role: 'user', content: text}]);
    setDraft('');
    setStreaming('');
    try {
      const r = await turn(model, pack, settings.language, unit, quizRef.current, base, text, t => {
        if (live()) {
          setStreaming(t);
        }
      });
      if (!live()) {
        return; // unmounted, or the course was switched meanwhile: this reply belongs to the old chat
      }
      // a lesson/quiz action taken during the reply keeps its message (after the reply) and its quiz state
      setMessages(cur => [...r.messages, ...cur.slice(base.length + 1)]);
      if (epoch === lessonEpoch.current) {
        setQuiz(r.quiz);
      }
      if (r.stats) {
        setStats(r.stats);
      }
    } catch (e) {
      if (live()) {
        setMessages(m => [...m, {role: 'assistant', content: `⚠️ ${String(e)}`, code: true}]);
      }
    } finally {
      sending.current = false;
      if (mounted.current) {
        setStreaming(null);
      }
    }
  };

  // on-device self-test (src/selftest.ts): runs once when the Mac has copied a script in
  const [selftest, setSelftest] = useState<string | null>(null);
  const selftestQueue = useRef(Promise.resolve());
  useEffect(() => {
    if (!Object.keys(packs).length || (phase.kind !== 'ready' && phase.kind !== 'need-download' && phase.kind !== 'error')) {
      return;
    }
    selftestQueue.current = selftestQueue.current.then(async () => {
      if (!mounted.current) {
        return;
      }
      const model = ctx.current;
      const script = await pendingSelftest(!!model);
      if (!script || !mounted.current) {
        return;
      }
      setSelftest(`Self-test "${script.name}" starting…`);
      try {
        const testPack = packs[script.target ?? 'de'];
        if (!testPack) {
          throw new Error('The course requested by the test is missing.');
        }
        await runSelftest(model, testPack, script, (done, total, m) => {
          setMessages(m);
          setSelftest(`Self-test "${script.name}": ${done}/${total}`);
        });
        setSelftest(`Self-test "${script.name}" done`);
      } catch (e) {
        setSelftest(`Self-test failed: ${String(e)}`);
      }
    }).catch(e => setSelftest(`Self-test failed: ${String(e)}`));
  }, [phase.kind, packs]);

  const stop = () => stopGeneration(ctx.current);
  const ready = phase.kind === 'ready';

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
            <Pressable onPress={() => setShowTarget(true)}>
              <Text style={s.link}>{targetName(target, 'English')}</Text>
            </Pressable>
            <Pressable onPress={() => setShowLanguage(true)}>
              <Text style={s.link}>{REPLY_LANGUAGES.find(([, n]) => n === settings.language)?.[0] ?? settings.language}</Text>
            </Pressable>
            <Pressable onPress={() => setShowCredits(true)}>
              <Text style={s.link}>Credits</Text>
            </Pressable>
          </View>
        </View>
        <Text style={s.sub}>
          {MODEL.name} · {ready ? 'offline' : 'not loaded'} · {pack ? (target !== 'de' ? `${TARGET_PACKS[target].name} · lessons offline${course(target).chat === 'none' ? ' · no chat' : ''}` : `${germanOutdated ? 'older German pack' : DEFAULT_PACK.name} · retrieval v${retrieval(pack)}${factsStyle(pack) > 1 ? ` · facts v${factsStyle(pack)}` : ''}${enabledChecks(pack).map(c => ` · check ${c}`).join('')}`) : 'no language pack'}
          {stats ? ` · ${stats.tokensPerSecond.toFixed(1)} tok/s` : ''}
        </Text>
        {target === 'de' && (!packs.de || germanOutdated || packProgress !== null) && (
          <Pressable onPress={packProgress === null ? getPack : undefined}>
            <Text style={s.link}>
              {packProgress !== null
                ? `Downloading the German pack… ${(packProgress * 100).toFixed(0)}%`
                : packs.de
                  ? `Update to the ${DEFAULT_PACK.name} (${GB(DEFAULT_PACK.bytes)} GB). Your lessons and settings stay.`
                  : `Get the ${DEFAULT_PACK.name} (${GB(DEFAULT_PACK.bytes)} GB, verified facts)`}
            </Text>
          </Pressable>
        )}
      </View>
      <Setup
        phase={phase}
        onDownload={() => prepare('download')}
        onRetry={() => prepare('check')}
        onRedownload={() => prepare('redownload')}
      />
      {selftest && <Text style={s.hint}>{selftest}</Text>}
      {unit && (
        <View style={s.lessonBar}>
          <Text style={s.lessonTitle} numberOfLines={1}>
            {unit.title}
            {quiz ? ` · quiz ${quiz.right}/${quiz.done}` : ''}
          </Text>
          {withPath && (
            <Pressable testID="open-path" onPress={() => setLesson({focus: null})}>
              <Text style={s.link}>Path</Text>
            </Pressable>
          )}
          <Pressable onPress={quiz ? stopQuiz : startQuiz}>
            <Text style={s.link}>{quiz ? 'Stop quiz' : 'Quiz'}</Text>
          </Pressable>
          <Pressable onPress={leaveLesson}>
            <Text style={s.link}>Leave</Text>
          </Pressable>
        </View>
      )}
      <Credits dbs={TARGETS.flatMap(t => packs[t] ?? [])} visible={showCredits} onClose={() => setShowCredits(false)} />
      {pack && (
        <Course
          key={target}
          db={pack}
          visible={showCourse}
          progress={settings.progress}
          onStart={startLesson}
          onClose={() => setShowCourse(false)}
        />
      )}
      {pack && unit && lesson && withPath && (
        <LessonView
          key={unit.id}
          db={pack}
          unit={unit}
          progress={settings.progress}
          focus={lesson.focus}
          onDone={stepDone}
          onClose={() => setLesson(null)}
        />
      )}
      <TargetPicker
        visible={showTarget}
        value={target}
        options={TARGETS.filter(t => packs[t] || TARGET_PACKS[t].download)}
        installed={packs}
        onPick={switchTarget}
      />
      <Language
        visible={showLanguage}
        target={target}
        value={settings.language}
        onPick={language => {
          updateSettings({language});
          setShowLanguage(false);
        }}
      />
      {shown.length === 0 && (
        <Text style={s.hint}>
          {target !== 'de'
            ? `${targetName(target, 'English')}${course(target).preview ? ' (preview)' : ''}: open Course and start a chapter. Its lessons and exercises work offline, without the AI model.`
            : !pack
              ? `German needs its language pack: get it above. Or tap ${targetName(target, 'English')} at the top to choose another course, which is already installed.`
              : ready
                ? 'Open Course to start a chapter, or try: "How do you say I\'m hungry in German?"'
                : 'Open Course to study a chapter and practise its words. Chat needs the AI model.'}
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
            {item.aside ? <Text style={s.aside}>{item.aside}</Text> : null}
          </View>
        )}
      />
      {!quiz && (
        <Text style={s.experimental}>
          Free conversation is experimental: AI replies can be wrong. Lessons and quizzes are checked by the app.
        </Text>
      )}
      <View style={s.inputRow}>
        <TextInput
          style={s.input}
          value={draft}
          onChangeText={setDraft}
          placeholder={
            quiz
              ? `Your answer in ${targetName(target, 'English')} (or ask with ?)…`
              : course(target).chat === 'none'
                ? `Chat in ${targetName(target, 'English')} is not available: use Course`
                : ready ? 'Message iBeto…' : 'Chat needs the AI model (see above)…'
          }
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

/** Required by docs/content/SOURCES.md: every pack credits the sources it is built from (every installed pack,
 * whichever course is shown; a source two packs share is listed once). */
function Credits({dbs, visible, onClose}: {dbs: Db[]; visible: boolean; onClose: () => void}) {
  if (!visible) {
    return null;
  }
  const rows = dbs.flatMap(credits).filter((r, i, all) => all.findIndex(x => x.url === r.url && x.title === r.title) === i);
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
            <View key={`${r.url} ${r.title}`} style={s.creditItem}>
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
function Course({db, visible, progress, onStart, onClose}: {
  db: Db;
  visible: boolean;
  progress: Progress;
  onStart: (u: Unit) => void;
  onClose: () => void;
}) {
  const [open, setOpen] = useState<Unit | null>(null);
  const [note, setNote] = useState<{id: string; title: string} | null>(null);
  const close = () => {
    setNote(null);
    setOpen(null);
    onClose();
  };
  if (!visible) {
    return null;
  }
  const vocab = open && !note ? unitVocab(db, open.id) : [];
  const sections = note ? noteSections(db, note.id) : [];
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={() => note ? setNote(null) : open ? setOpen(null) : close()}>
      <SafeAreaView style={s.root}>
        <ScrollView key={note?.id ?? open?.id ?? 'chapters'} contentContainerStyle={s.credits}>
          {!open && (
            <>
              <Text style={s.title}>Course</Text>
              <Text style={[s.sub, s.gap]}>{units(db)[0]?.course}. Pick a chapter.</Text>
              {units(db).map(u => (
                <Pressable key={u.id} style={s.creditItem} onPress={() => setOpen(u)}>
                  <Text style={s.creditTitle}>{u.title}</Text>
                  <Text style={s.sub}>
                    Level {u.level} · {unitVocab(db, u.id).length} words · {unitNotes(db, u.id).length} grammar notes
                    {hasLessonPath(db) ? ` · ${pathSays(unitStatus(db, u.id, progress))}` : ''}
                  </Text>
                </Pressable>
              ))}
            </>
          )}
          {open && !note && (
            <>
              <Pressable onPress={() => setOpen(null)}>
                <Text style={s.link}>‹ All chapters</Text>
              </Pressable>
              <Text style={[s.title, s.gap]}>{open.title}</Text>
              <Pressable testID="start-chapter" style={[s.btn, s.gap]} onPress={() => { setOpen(null); onStart(open); }}>
                <Text style={s.btnText}>{hasLessonPath(db) && unitStatus(db, open.id, progress).done ? 'Continue this chapter' : 'Start this chapter'}</Text>
              </Pressable>
              {unitNotes(db, open.id).length > 0 && <Text style={[s.creditTitle, s.gap]}>Grammar</Text>}
              {unitNotes(db, open.id).map(n => (
                <Text key={n.id} accessibilityRole="button" style={s.link} onPress={() => setNote({id: n.id, title: n.title})}>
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
          {note && open && (
            <>
              <Text accessibilityRole="button" style={s.link} onPress={() => setNote(null)}>‹ {open.title}</Text>
              <Text style={[s.title, s.gap]}>{note.title}</Text>
              {!sections.length && <Text style={s.gap}>This reading is missing from the installed pack.</Text>}
              {sections.map((section, i) => (
                <View key={i} style={s.gap}>
                  {section.heading && section.heading !== sections[i - 1]?.heading ? (
                    <Text style={s.creditTitle}>{section.heading}</Text>
                  ) : null}
                  <Text selectable style={s.msg}>{section.body}</Text>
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

const pathSays = (st: {done: number; required: number; complete: boolean}) =>
  st.complete ? 'completed' : st.done ? `${st.done}/${st.required} steps` : `${st.required} steps`;

/** The language every reply is written in (ibeto/prompts/reply_language.md). */
function Language({visible, target, value, onPick}: {visible: boolean; target: Target; value: string; onPick: (name: string) => void}) {
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={() => onPick(value)}>
      <SafeAreaView style={s.root}>
        <View style={s.credits}>
          <Text style={s.title}>Reply language</Text>
          <Text style={[s.sub, s.gap]}>
            Choose the language for explanations and feedback while studying {targetName(target, 'English')}.
          </Text>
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

/** The course language (German, or French when its pack is installed); independent of the reply language.
 * Switching starts a new chat: lesson, quiz and conversation of one course never carry over to the other. */
function TargetPicker({visible, value, options, installed, onPick}: {
  visible: boolean;
  value: Target;
  options: Target[];
  installed: Partial<Record<Target, Db>>;
  onPick: (t: Target) => void;
}) {
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={() => onPick(value)}>
      <SafeAreaView style={s.root}>
        <View style={s.credits}>
          <Text style={s.title}>Course language</Text>
          <Text style={[s.sub, s.gap]}>
            Switching starts a new chat. Your reply language stays as it is.
          </Text>
          {options.map(t => {
            const db = installed[t];
            const c = db ? packCoverage(db) : null;
            return (
              <Pressable key={t} style={s.creditItem} onPress={() => onPick(t)}>
                <Text style={[s.creditTitle, t === value && s.link]}>
                  {targetName(t, 'English')}
                  {course(t).preview ? ' (preview)' : ''}
                </Text>
                <Text style={s.sub}>
                  {TARGET_PACKS[t].name}
                  {c
                    ? ` · ${c.units} chapter${c.units === 1 ? '' : 's'} · ${c.words} words${c.notes ? ' · grammar notes' : ''} · offline`
                    : ` · not installed yet (${GB(DEFAULT_PACK.bytes)} GB download)`}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </SafeAreaView>
    </Modal>
  );
}

/** What to do about each failed step. Retry re-checks the file: if it is missing, Download is offered. */
const MODEL_ERROR_SAYS: Record<'check' | 'download' | 'load', string> = {
  check: 'Could not check the AI model file. Tap Retry.',
  download: `The AI model download stopped. Check the internet connection and that ${GB(MODEL.bytes)} GB are free, then tap Retry.`,
  load: 'The AI model did not load. Tap Retry; if it keeps failing, close other apps or download the model again.',
};

/** The model's status, above the chat: the course, quiz, credits and language work whatever it says. */
function Setup({
  phase,
  onDownload,
  onRetry,
  onRedownload,
}: {
  phase: Phase;
  onDownload: () => void;
  onRetry: () => void;
  onRedownload: () => void;
}) {
  if (phase.kind === 'ready') {
    return null;
  }
  return (
    <View style={s.status} accessibilityLiveRegion="polite">
      {phase.kind === 'checking' && (
        <View style={s.statusRow}>
          <ActivityIndicator />
          <Text style={s.statusText}>Checking the AI model…</Text>
        </View>
      )}
      {phase.kind === 'need-download' && (
        <>
          <Text style={s.statusText}>
            Download the AI model ({GB(MODEL.bytes)} GB) for free conversation (experimental). Lessons and quizzes work without it.
          </Text>
          <View style={s.statusRow}>
            <Pressable style={s.btn} accessibilityRole="button" onPress={onDownload}>
              <Text style={s.btnText}>Download model</Text>
            </Pressable>
          </View>
        </>
      )}
      {phase.kind === 'downloading' && (
        <Text style={s.statusText}>
          Downloading the AI model… {(phase.fraction * 100).toFixed(0)}% of {GB(MODEL.bytes)} GB. You can use the
          course meanwhile.
        </Text>
      )}
      {phase.kind === 'loading' && (
        <View style={s.statusRow}>
          <ActivityIndicator />
          <Text style={s.statusText}>Loading the AI model… {phase.pct}%</Text>
        </View>
      )}
      {phase.kind === 'error' && (
        <>
          <Text style={s.statusError}>{MODEL_ERROR_SAYS[phase.step]}</Text>
          <Text style={s.sub}>{phase.message}</Text>
          <View style={s.statusRow}>
            <Pressable style={s.btn} accessibilityRole="button" onPress={onRetry}>
              <Text style={s.btnText}>Retry</Text>
            </Pressable>
            {phase.step === 'load' && (
              <Pressable style={s.btn} accessibilityRole="button" onPress={onRedownload}>
                <Text style={s.btnText}>Download again</Text>
              </Pressable>
            )}
          </View>
        </>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  root: {flex: 1, backgroundColor: '#fafafa'},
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
  status: {padding: 12, gap: 8, backgroundColor: '#fff8e1', borderBottomWidth: StyleSheet.hairlineWidth, borderColor: '#ccc'},
  statusRow: {flexDirection: 'row', alignItems: 'center', gap: 8},
  statusText: {flexShrink: 1, fontSize: 14, lineHeight: 20},
  statusError: {fontSize: 14, lineHeight: 20, color: '#b00020'},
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
  aside: {fontSize: 13, lineHeight: 18, color: '#555', marginTop: 8, fontStyle: 'italic'},
  experimental: {fontSize: 12, color: '#8a5a00', paddingHorizontal: 16, paddingTop: 4},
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
