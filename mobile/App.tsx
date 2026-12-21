/**
 * Beto mobile — offline language tutor.
 * Laid out like a messaging app: Chats (one chat per course language; tapping its header opens the class screen),
 * Courses (every course and its material) and Profile (reply language, AI model, packs, credits). The model and the
 * packs run on the device (llama.cpp via llama.rn, SQLite packs).
 */
import React, {useCallback, useEffect, useRef, useState} from 'react';
import {
  AppState,
  BackHandler,
  Dimensions,
  FlatList,
  Keyboard,
  type KeyboardEvent,
  LayoutAnimation,
  Platform,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import {SafeAreaProvider, SafeAreaView, useSafeAreaInsets} from 'react-native-safe-area-context';
import type {LlamaContext} from 'llama.rn';

import {DEFAULT_MODEL, DEFAULT_PACK} from './src/models';
import {enabledChecks, factsStyle, retrieval, packCoverage, packLang, units, type Db, type Target, type Unit} from './src/pack';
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
import {stepStrings, targetName} from './src/courseStrings';
import {
  lessonLeft,
  lessonStarted,
  lessonStartedSteps,
  practiceStart,
  prepareModel,
  quizStart,
  quizStop,
  releaseQuietly,
  stopGeneration,
  targetSwitchedSays,
  welcomeBack,
  turn,
  type ModelPhase,
  type Quiz,
} from './src/tutor';
import {pendingSelftest, runSelftest} from './src/selftest';
import {hasLessonPath, markDone, migrateProgress, resolveAlias, unitStatus} from './src/course';
import {LessonView} from './src/LessonView';
import {WordsView} from './src/WordsView';
import {ClassView} from './src/ClassView';
import type {LetterDiff} from './src/practice';
import {dueCount, loadCards, saveCards, wordsLearned, type Card, type Cards} from './src/cards';
import {chapterHasWords} from './src/lessonPlan';
import {course} from './src/courses';
import {type ChatMessage, type ReplyStats} from './src/llm';
import {reveal} from './src/pace';
import {TabBar, type Tab} from './src/ui/TabBar';
import {SendIcon} from './src/ui/icons';
import {Avatar, Button, CourseBrowser, Credits, GB, ReplyPicker, ScreenTitle, Setup, s as ui} from './src/ui/parts';
import {C, R} from './src/ui/theme';

type Phase = ModelPhase;
/** One course's chat: its messages and when the last one was added (shown in the chat list). */
type Thread = {messages: ChatMessage[]; at: number};

const MODEL = DEFAULT_MODEL;

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <Tutor />
    </SafeAreaProvider>
  );
}

/** The course's name as the app's screens show it (English UI). */
const nameOf = (t: Target) => targetName(t, 'English');
const clock = (at: number) => {
  const d = new Date(at);
  return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
};

function Tutor() {
  const insets = useSafeAreaInsets();
  const [phase, setPhase] = useState<Phase>({kind: 'checking'});
  const [threads, setThreads] = useState<Partial<Record<Target, Thread>>>({});
  const [draft, setDraft] = useState('');
  const [streaming, setStreaming] = useState<string | null>(null);
  const [stats, setStats] = useState<ReplyStats | null>(null);
  const ctx = useRef<LlamaContext | null>(null);
  // installed packs by course language: German is downloaded in the app, the others ship with it
  const [packs, setPacks] = useState<Partial<Record<Target, Db>>>({});
  const packsRef = useRef<Partial<Record<Target, Db>>>({});
  packsRef.current = packs;
  const [packProblems, setPackProblems] = useState<string[]>([]);
  // the installed German pack is not the verified one the app offers (e.g. pack-de-v1): an update is offered
  const [germanOutdated, setGermanOutdated] = useState(false);
  const [showCredits, setShowCredits] = useState(false);
  const [packProgress, setPackProgress] = useState<number | null>(null);
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  // the course whose material (chapters, words, notes) is open, or null
  const [browse, setBrowse] = useState<Target | null>(null);
  const [tab, setTab] = useState<Tab>('chats');
  const [chatOpen, setChatOpen] = useState(false);
  // height of the on-screen keyboard (0 when hidden): the chat is lifted by it so the message box stays visible
  const [kb, setKb] = useState(0);
  const keyboard = kb > 0;
  const [quiz, setQuizState] = useState<Quiz | null>(null);
  // the chapter's lesson path (packs with one): open or not, and a step to open first
  const [lesson, setLesson] = useState<{focus: number | null} | null>(null);
  // flashcards (src/cards.ts): the stored cards, the Words screen (for a chapter or reviews only), and the clock
  // the due counts are read against (ticks each minute and when the app comes back)
  const [cards, setCards] = useState<Cards>({});
  const [words, setWords] = useState<{unit: string | null; thenLesson: boolean} | null>(null);
  const [now, setNow] = useState(() => new Date());
  // the class screen (ClassView), opened from the chat's header
  const [classOpen, setClassOpen] = useState(false);
  // Refs are read synchronously: a second tap before the re-render sees the first (double taps), and async work
  // that finishes after unmount does nothing.
  const mounted = useRef(true);
  const modelBusy = useRef(false);
  const packBusy = useRef(false);
  const sending = useRef(false);
  const quizRef = useRef<Quiz | null>(null);
  const lessonEpoch = useRef(0); // bumped by every lesson/quiz action: a reply finishing later does not undo it
  const hurry = useRef(false); // Stop pressed: the paced messages left are shown without their pauses
  const chatEpoch = useRef(0); // bumped by a course switch: a reply finishing later is dropped, not shown in the new chat
  const settingsRef = useRef<Settings>(DEFAULT_SETTINGS);
  const settingsLoaded = useRef(false);
  const settingsPatch = useRef<Partial<Settings>>({});
  const cardsRef = useRef<Cards>({});

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    // Own handling, not KeyboardAvoidingView: on the iPhone (iOS 26) it left the message box under the keyboard.
    // iOS: the frame is known before the keyboard moves (Will…), animated with it; Android (edge-to-edge, the window
    // is not resized): Did….
    const ios = Platform.OS === 'ios';
    const move = (e: KeyboardEvent, h: number) => {
      if (ios && e.duration) {
        LayoutAnimation.configureNext({duration: e.duration, update: {type: LayoutAnimation.Types.keyboard}});
      }
      setKb(h);
    };
    // the keyboard covers the screen from its top (screenY) down; on Android `height` leaves out the navigation bar
    // the keyboard also covers (edge-to-edge), so the top is used on both
    const subs = [
      Keyboard.addListener(ios ? 'keyboardWillChangeFrame' : 'keyboardDidShow', e =>
        move(e, Math.max(0, Dimensions.get('screen').height - e.endCoordinates.screenY)),
      ),
      Keyboard.addListener(ios ? 'keyboardWillHide' : 'keyboardDidHide', e => move(e, 0)),
    ];
    return () => subs.forEach(x => x.remove());
  }, []);

  // Android back: out of a chat to the list, then to the Chats tab, then the system's
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (classOpen) {
        setClassOpen(false);
        return true;
      }
      if (chatOpen) {
        setChatOpen(false);
        return true;
      }
      if (tab !== 'chats') {
        setTab('chats');
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [chatOpen, classOpen, tab]);

  const setQuiz = (q: Quiz | null) => {
    quizRef.current = q;
    setQuizState(q);
  };

  /** Change one course's chat; every message goes to the chat of the course it belongs to. */
  const setMessagesFor = (t: Target, next: ChatMessage[] | ((m: ChatMessage[]) => ChatMessage[])) =>
    setThreads(all => {
      const cur = all[t]?.messages ?? [];
      const messages = typeof next === 'function' ? next(cur) : next;
      return messages === cur ? all : {...all, [t]: {messages, at: Date.now()}};
    });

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
  useEffect(() => {
    loadCards().then(loaded => {
      // a card answered before the file was read is kept over the stored one
      cardsRef.current = {...loaded, ...cardsRef.current};
      if (mounted.current) {
        setCards(cardsRef.current);
      }
    });
    const tick = setInterval(() => setNow(new Date()), 60_000);
    const sub = AppState.addEventListener('change', st => st === 'active' && setNow(new Date()));
    return () => {
      clearInterval(tick);
      sub.remove();
    };
  }, []);
  const cardRated = (c: Card) => {
    cardsRef.current = {...cardsRef.current, [c.key]: c};
    setCards(cardsRef.current);
    setNow(new Date());
    saveCards(cardsRef.current).catch(() => {}); // the answer still counts this session
  };
  const dueOf = (t: Target) => (packs[t] ? dueCount(cards, packLang(packs[t]!) ?? '', now) : 0);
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
  const messages = threads[target]?.messages ?? [];
  // the courses the learner can open: installed, or German with its download
  const available = TARGETS.filter(t => packs[t] || TARGET_PACKS[t].download);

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

  /** Open a course's chat. Another course's chat keeps its messages and its chapter (back when it is reopened);
   * its quiz ends and a reply it was still writing is stopped and dropped (nothing of one course reaches another). */
  const openChat = (t: Target) => {
    if (!packs[t] && !TARGET_PACKS[t].download) {
      return; // not installed and nothing to download
    }
    // coming back after a while to a chapter under way: Beto says welcome back (src/tutor.ts welcomeBack)
    const db = packs[t];
    const openId = t === target ? settingsRef.current.unit : settingsRef.current.chapters?.[t] ?? null;
    const openUnit = db && openId ? units(db).find(u => u.id === openId) ?? null : null;
    // chats are not kept between launches: an empty chat after a restart counts as long ago (progress is kept)
    const lastAt = threads[t]?.messages.length ? threads[t]!.at : 0;
    const welcome = db && !(t === target && chatOpen) ? welcomeBack(db, openUnit, {progress: settingsRef.current.progress,
      cards: cardsRef.current}, settingsRef.current.language, lastAt, Date.now()) : null;
    if (t !== target) {
      lessonEpoch.current++;
      chatEpoch.current++;
      if (sending.current) {
        stopGeneration(ctx.current);
      }
      const chapters = {...settingsRef.current.chapters};
      const left = settingsRef.current.unit;
      if (left) {
        chapters[target] = left;
      } else {
        delete chapters[target];
      }
      const back = chapters[t] ?? null;
      delete chapters[t];
      updateSettings({target: t, unit: back, chapters});
      setQuiz(null);
      setLesson(null);
      setDraft('');
      setStats(null);
      setStreaming(null);
    }
    setMessagesFor(t, m => (m.length || welcome ? m : [targetSwitchedSays(packs[t] ?? null, t, settingsRef.current.language)]));
    setChatOpen(true);
    if (welcome) {
      betoSays(t, [welcome]);
    }
  };

  /** Start a chapter in its course's chat (the chat is opened first if it is another course's). */
  const startLesson = (t: Target, u: Unit) => {
    openChat(t);
    lessonEpoch.current++;
    updateSettings({unit: u.id});
    setQuiz(null);
    setBrowse(null);
    const db = packs[t];
    const epoch = lessonEpoch.current;
    if (db && hasLessonPath(db) && !chapterHasWords(db, u.id)) {
      // no word list (most Spanish units): nothing for the Words screen or the gap round; its steps open instead
      betoSays(t, [lessonStartedSteps(u, settingsRef.current.language)]).then(shown => {
        if (shown && epoch === lessonEpoch.current) {
          setLesson({focus: null});
        }
      });
      return;
    }
    const wordsFirst = !!db && !wordsLearned(db, u.id, cardsRef.current);
    // Beto says hello first, then its words (Close skips them: not locked) or, already seen, the round
    betoSays(t, [lessonStarted(u, settingsRef.current.language, wordsFirst)]).then(shown => {
      if (!shown || epoch !== lessonEpoch.current) {
        return; // another chat or another lesson action meanwhile
      }
      if (wordsFirst) {
        setWords({unit: u.id, thenLesson: true});
      } else {
        startPractice(t, u);
      }
    });
  };
  /** Beto's own messages appended to a course's chat one at a time, each after a short "writing…" pause (src/pace.ts);
   * false if that chat was left meanwhile (the rest is not shown). Sending waits until they are all shown. */
  const betoSays = async (t: Target, said: ChatMessage[]): Promise<boolean> => {
    const chat = chatEpoch.current;
    const live = () => mounted.current && chat === chatEpoch.current;
    const mine = !sending.current;
    sending.current = true;
    hurry.current = false;
    try {
      await reveal(said, m => setMessagesFor(t, cur => [...cur, m]), on => live() && setStreaming(on ? '' : null), live,
        () => hurry.current);
    } finally {
      if (mine) {
        sending.current = false;
      }
    }
    return live();
  };
  /** Beto's fill-in-the-blank round on a chapter's starter words (src/practice.ts), in its course's chat.
   * `afterWords`: the learner has just seen them. */
  const startPractice = (t: Target, u: Unit, afterWords = false) => {
    const db = packs[t];
    const p = db ? practiceStart(db, u, settingsRef.current.language, cardsRef.current, afterWords) : null;
    if (!p) {
      return; // a chapter with no words: its lesson message stays the last word
    }
    lessonEpoch.current++;
    setQuiz(p.quiz);
    betoSays(t, p.messages);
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
      setMessagesFor(target, m => [...m, lessonLeft(left, settingsRef.current.language)]);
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
    setMessagesFor(target, m => (m[m.length - 1]?.content === q.message.content ? m : [...m, q.message]));
  };
  const stopQuiz = () => {
    const q = quizRef.current;
    if (!q) {
      return; // a second tap
    }
    lessonEpoch.current++;
    setQuiz(null);
    setMessagesFor(target, m => [...m, quizStop(q, settingsRef.current.language)]);
  };

  useEffect(() => {
    // finish or undo an interrupted pack update, install the bundled packs, then open what is there
    packBusy.current = true;
    preparePacks()
      .then(async problems => {
        const found = await openInstalledPacks();
        if (mounted.current) {
          setPacks(found);
          setPackProblems(problems);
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
        setMessagesFor('de', m => [...m, {role: 'assistant', content: `⚠️ pack download: ${String(e)}`, code: true}]);
        setPackProblems(p => [...p, `German pack download: ${String(e)}`]);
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

  /** Send the draft, or `typed` (a quick reply's label, as if typed; the draft is kept). */
  const send = async (typed?: string) => {
    const text = (typed ?? draft).trim();
    if (!text || sending.current) {
      return;
    }
    sending.current = true;
    const t = target;
    const base = messages;
    const epoch = lessonEpoch.current;
    const chat = chatEpoch.current;
    const live = () => mounted.current && chat === chatEpoch.current;
    // no model (absent, downloading, loading, failed): quiz and pack verdicts still answer, by code (tutor.turn)
    const model = phase.kind === 'ready' ? ctx.current : null;
    setMessagesFor(t, [...base, {role: 'user', content: text}]);
    if (typed === undefined) {
      setDraft('');
    }
    setStreaming('');
    try {
      const r = await turn(model, pack, settings.language, unit, quizRef.current, base, text, out => {
        if (live()) {
          setStreaming(out);
        }
      }, {progress: settingsRef.current.progress, cards: cardsRef.current});
      if (!live()) {
        return; // unmounted, or another course's chat was opened meanwhile: this reply is dropped
      }
      // a lesson/quiz action taken during the reply keeps its message (after the reply) and its quiz state
      const head = r.messages[base.length]?.role === 'user' ? base.length + 1 : base.length;
      setMessagesFor(t, cur => [...r.messages.slice(0, head), ...cur.slice(base.length + 1)]);
      if (epoch === lessonEpoch.current) {
        setQuiz(r.quiz);
      }
      if (r.stats) {
        setStats(r.stats);
      }
      // the chapter's plan (src/lessonPlan.ts): steps done or skipped are saved; a chapter Beto opened becomes the open one
      if (r.marks?.length) {
        updateSettings({progress: r.marks.reduce((p, m) => markDone(p, m.unit, m.key, m.result), settingsRef.current.progress)});
      }
      if (r.unit && r.unit !== settingsRef.current.unit) {
        updateSettings({unit: r.unit});
      }
      // what Beto says back appears one message at a time, each after a short pause (src/pace.ts)
      hurry.current = false;
      await reveal(r.messages.slice(head), (m, i) => setMessagesFor(t, cur => [...cur.slice(0, head + i), m, ...cur.slice(head + i)]),
        on => live() && setStreaming(on ? '' : null), live, () => hurry.current);
    } catch (e) {
      if (live()) {
        setMessagesFor(t, m => [...m, {role: 'assistant', content: `⚠️ ${String(e)}`, code: true}]);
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
        const t = script.target ?? 'de';
        const testPack = packs[t];
        if (!testPack) {
          throw new Error('The course requested by the test is missing.');
        }
        await runSelftest(model, testPack, script, (done, total, m) => {
          setMessagesFor(t, m);
          setSelftest(`Self-test "${script.name}": ${done}/${total}`);
        });
        setSelftest(`Self-test "${script.name}" done`);
      } catch (e) {
        setSelftest(`Self-test failed: ${String(e)}`);
      }
    }).catch(e => setSelftest(`Self-test failed: ${String(e)}`));
  }, [phase.kind, packs]);

  const stop = () => {
    hurry.current = true; // Beto's own messages still to come appear at once
    return stopGeneration(ctx.current);
  };
  const ready = phase.kind === 'ready';
  const replyLabel = REPLY_LANGUAGES.find(([, n]) => n === settings.language)?.[0] ?? settings.language;

  /** German's pack: get it, update it, or the download's progress (null when there is nothing to do). */
  const germanPackLink =
    !packs.de || germanOutdated || packProgress !== null ? (
      <Pressable
        accessibilityRole="button"
        style={({pressed}) => [st.packLink, pressed && ui.pressed]}
        onPress={packProgress === null ? getPack : undefined}>
        <Text style={st.packLinkText}>
          {packProgress !== null
            ? `Downloading the German pack… ${(packProgress * 100).toFixed(0)}%`
            : packs.de
              ? `Update to the ${DEFAULT_PACK.name} (${GB(DEFAULT_PACK.bytes)} GB). Your lessons and settings stay.`
              : `Get the ${DEFAULT_PACK.name} (${GB(DEFAULT_PACK.bytes)} GB, verified facts)`}
        </Text>
      </Pressable>
    ) : null;

  const germanPackLine = packs.de
    ? `${germanOutdated ? 'older German pack' : DEFAULT_PACK.name} · retrieval v${retrieval(packs.de)}${factsStyle(packs.de) > 1 ? ` · facts v${factsStyle(packs.de)}` : ''}${enabledChecks(packs.de).map(c => ` · check ${c}`).join('')}`
    : 'German pack not installed';

  const coverageLine = (t: Target) => {
    const db = packs[t];
    const c = db ? packCoverage(db) : null;
    return `${TARGET_PACKS[t].name}${
      c
        ? ` · ${c.units} chapter${c.units === 1 ? '' : 's'} · ${c.words} words${c.notes ? ' · grammar notes' : ''} · offline`
        : ` · not installed yet (${GB(DEFAULT_PACK.bytes)} GB download)`
    }`;
  };
  const chatKind = (t: Target) =>
    course(t).chat === 'none' ? 'Lessons and quizzes' : `Lessons, quizzes and AI chat (experimental)`;

  const hasBanners = !!selftest || packProblems.length > 0;
  const banners = (
    <>
      {selftest ? <Text style={st.selftest}>{selftest}</Text> : null}
      {packProblems.map((p, i) => (
        <Text key={i} style={st.problem}>⚠️ language pack: {p}</Text>
      ))}
    </>
  );

  // ---- a course's chat ----
  if (chatOpen) {
    const shown =
      streaming !== null ? [...messages, {role: 'assistant' as const, content: streaming || '…'}] : messages;
    const noChat = course(target).chat === 'none';
    const subtitle = streaming !== null
      ? 'writing…'
      : unit
        ? unit.title
        : target === 'de' && !packs.de
          ? 'German pack needed'
          : noChat
            ? 'Lessons and quizzes'
            : 'Lessons · AI chat (experimental)';
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={[st.root, {backgroundColor: C.surface}]}>
        <View style={[st.flex, {paddingBottom: kb}]}>
          <View style={st.chatHead}>
            <Pressable
              testID="chat-back"
              accessibilityRole="button"
              accessibilityLabel="Back to chats"
              hitSlop={12}
              onPress={() => setChatOpen(false)}>
              <Text style={st.back}>‹</Text>
            </Pressable>
            {/* the whole header opens the class screen, as a messaging app opens a group's info */}
            <Pressable
              testID="open-class"
              accessibilityRole="button"
              accessibilityLabel={`${nameOf(target)} class`}
              style={({pressed}) => [st.headTap, pressed && ui.pressed]}
              onPress={() => setClassOpen(true)}>
              <Avatar id={target} size={38} />
              <View style={st.flex}>
                <Text style={st.chatName} numberOfLines={1}>
                  {nameOf(target)}
                  {course(target).preview ? ' (preview)' : ''}
                </Text>
                <Text style={ui.sub} numberOfLines={1}>{subtitle}</Text>
              </View>
              {dueOf(target) ? (
                <Text testID="head-due" style={st.headDue} accessibilityLabel={`${dueOf(target)} words to review`}>
                  {dueOf(target)}
                </Text>
              ) : null}
            </Pressable>
          </View>
          <View style={st.wall}>
            {(hasBanners || (target === 'de' && germanPackLink) || (!noChat && !ready)) && (
              <View style={st.chatBanners}>
                {banners}
                {target === 'de' ? germanPackLink : null}
                {!noChat && (
                  <Setup
                    phase={phase}
                    onDownload={() => prepare('download')}
                    onRetry={() => prepare('check')}
                    onRedownload={() => prepare('redownload')}
                  />
                )}
              </View>
            )}
            {quiz && !quiz.teach && (
              <View style={st.lessonBar}>
                <Text style={st.lessonTitle} numberOfLines={1}>
                  {quiz.practice ? 'Practice' : 'Quiz'}
                </Text>
                <Text testID="score" style={st.score} accessibilityLabel={`score ${quiz.right}/${quiz.done}`}>
                  {quiz.right}/{quiz.done}
                </Text>
                <Chip testID="stop-quiz" label="Stop" onPress={stopQuiz} />
              </View>
            )}
            <FlatList
              style={st.flex}
              contentContainerStyle={st.listPad}
              data={[...shown].reverse()}
              inverted
              keyboardShouldPersistTaps="handled"
              keyExtractor={(_, i) => String(shown.length - i)}
              ListFooterComponent={
                <View style={st.noticeWrap}>
                  <Text style={st.notice}>
                    {noChat
                      ? `Chat in ${nameOf(target)} is not available yet. Tap ${nameOf(target)} at the top for chapters and practice; answers are checked by the app.`
                      : 'Free conversation is experimental: AI replies can be wrong. Lessons and quizzes are checked by the app.'}
                  </Text>
                  {!unit && pack ? (
                    <Pressable accessibilityRole="button" onPress={() => setBrowse(target)}>
                      <Text style={st.noticeLink}>Open the lessons and pick a chapter</Text>
                    </Pressable>
                  ) : null}
                </View>
              }
              renderItem={({item}) => (
                <View style={item.role === 'assistant' && !item.code ? st.aiRow : null}>
                {item.role === 'assistant' && !item.code ? (
                  <View testID="ai-mark" style={st.aiMark}>
                    <Avatar id={target} size={28} />
                  </View>
                ) : null}
                <View style={[st.bubble, item.role === 'user' ? st.user : st.bot, item.role === 'assistant' && !item.code && st.aiBubble]}>
                  {item.letters ? <Letters d={item.letters} /> : null}
                  <Text style={st.msg}>{item.content}</Text>
                  {item.aside ? <Text style={st.aside}>{item.aside}</Text> : null}
                  {item.replies && item === messages[messages.length - 1] && streaming === null ? (
                    <View style={st.replies}>
                      {item.replies.map(id => (
                        <Chip
                          key={id}
                          testID={`reply-${id}`}
                          label={stepStrings(settings.language).replies[id]}
                          onPress={() => (id === 'words' ? setWords({unit: unit?.id ?? null, thenLesson: true})
                            : send(stepStrings(settings.language).replies[id]))}
                        />
                      ))}
                    </View>
                  ) : null}
                  {item.start && pack ? (
                    <ChapterButton
                      isOpen={item.start === unit?.id}
                      quizOn={!!quiz}
                      onStart={() => {
                        const u = units(pack).find(x => x.id === item.start);
                        if (u) {
                          startLesson(target, u);
                        }
                      }}
                      onQuiz={startQuiz}
                    />
                  ) : null}
                </View>
                </View>
              )}
            />
            <View style={[st.inputRow, {paddingBottom: 8 + (keyboard ? 0 : insets.bottom)}]}>
              {/* one pill, as in messaging apps: the round Send appears inside it once there is something to send,
                  and Stop takes its place while a reply is written */}
              <View style={st.inputPill}>
                <TextInput
                  testID="message"
                  style={st.input}
                  value={draft}
                  onChangeText={setDraft}
                  placeholderTextColor={C.muted}
                  placeholder={
                    quiz?.practice
                      ? 'The missing word (or ask me anything)…'
                      : quiz?.teach
                        ? 'Got it? Or ask me anything…'
                      : quiz
                        ? `Your answer in ${nameOf(target)} (or ask with ?)…`
                        : noChat
                          ? `Ask how to say something in ${nameOf(target)}…`
                          : ready ? 'Message Beto…' : 'Chat needs the AI model (see above)…'
                  }
                  multiline
                />
                {streaming !== null ? (
                  <Pressable testID="stop" accessibilityRole="button" accessibilityLabel="Stop" hitSlop={6} style={st.send} onPress={stop}>
                    <View style={st.stopSquare} />
                  </Pressable>
                ) : draft.trim() ? (
                  <Pressable testID="send" accessibilityRole="button" accessibilityLabel="Send" hitSlop={6} style={st.send} onPress={() => send()}>
                    <SendIcon color={C.onAccent} under={C.accent} />
                  </Pressable>
                ) : null}
              </View>
            </View>
          </View>
        </View>
        {browse && packs[browse] && (
          <CourseBrowser
            key={browse}
            db={packs[browse]!}
            name={nameOf(browse)}
            visible
            progress={settings.progress}
            onStart={u => startLesson(browse, u)}
            onClose={() => setBrowse(null)}
          />
        )}
        {pack && words && (
          <WordsView
            key={`${target}-${words.unit}`}
            db={pack}
            unit={(words.unit && units(pack).find(u => u.id === words.unit)) || null}
            cards={cards}
            onRate={cardRated}
            onLesson={
              words.unit
                ? () => {
                    const u = units(pack).find(x => x.id === words.unit);
                    setWords(null);
                    if (u && !quizRef.current?.practice) {
                      startPractice(target, u, true); // Beto starts the practice in the chat
                    }
                  }
                : null
            }
            onClose={() => setWords(null)}
          />
        )}
        {classOpen && (
          <ClassView
            db={pack}
            id={target}
            name={nameOf(target)}
            unit={unit}
            progress={settings.progress}
            cards={cards}
            due={dueOf(target)}
            language={settings.language}
            practising={!!quiz?.practice}
            onPractice={() => {
              setClassOpen(false);
              if (unit && !quizRef.current?.practice) {
                if (quizRef.current) {
                  stopQuiz();
                }
                startPractice(target, unit);
              }
            }}
            onWords={() => {
              setClassOpen(false);
              setWords({unit: unit?.id ?? null, thenLesson: false});
            }}
            onChapters={() => {
              setClassOpen(false);
              setBrowse(target);
            }}
            onSteps={() => {
              setClassOpen(false);
              setLesson({focus: null});
            }}
            onLeave={() => {
              setClassOpen(false);
              leaveLesson();
            }}
            onLanguage={name => updateSettings({language: name})}
            onCredits={() => {
              setClassOpen(false);
              setShowCredits(true);
            }}
            onClose={() => setClassOpen(false)}
          />
        )}
        <Credits dbs={pack ? [pack] : []} visible={showCredits} onClose={() => setShowCredits(false)} />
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
      </SafeAreaView>
    );
  }

  // ---- the tabs: Chats, Courses, Profile ----
  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={st.root}>
      <View style={st.flex}>
        {tab === 'chats' && (
          <>
            <ScreenTitle
              title="Chats"
              sub="One chat per language. Lessons work offline."
              right={
                <Pressable
                  testID="new-chat"
                  accessibilityRole="button"
                  accessibilityLabel="All courses"
                  style={({pressed}) => [st.plus, pressed && ui.pressed]}
                  onPress={() => setTab('courses')}>
                  <Text style={st.plusText}>+</Text>
                </Pressable>
              }
            />
            <ScrollView contentContainerStyle={st.tabPage}>
              {banners}
              {available.map(t => {
                const th = threads[t];
                const last = th?.messages[th.messages.length - 1];
                const chapterId = t === target ? settings.unit : settings.chapters[t];
                const chapter = chapterId && packs[t] ? units(packs[t]!).find(u => u.id === chapterId) : undefined;
                const preview =
                  t === target && streaming !== null
                    ? 'writing…'
                    : last
                      ? `${last.role === 'user' ? 'You: ' : ''}${last.content.replace(/\s+/gu, ' ')}`
                      : chapter
                        ? `Chapter: ${chapter.title}`
                        : packs[t]
                          ? chatKind(t)
                          : `Get the ${DEFAULT_PACK.name} to start`;
                return (
                  <Pressable
                    key={t}
                    testID={`chat-${t}`}
                    accessibilityRole="button"
                    accessibilityLabel={`${nameOf(t)} chat`}
                    style={({pressed}) => [st.chatRow, pressed && st.rowPressed]}
                    onPress={() => openChat(t)}>
                    <Avatar id={t} />
                    <View style={st.chatRowBody}>
                      <View style={st.chatRowTop}>
                        <Text style={st.chatRowName} numberOfLines={1}>
                          {nameOf(t)}
                          {course(t).preview ? <Text style={st.previewTag}>  preview</Text> : null}
                        </Text>
                        {th ? <Text style={st.time}>{clock(th.at)}</Text> : null}
                      </View>
                      <Text style={st.chatRowLast} numberOfLines={2}>{preview}</Text>
                      {dueOf(t) ? (
                        <Text testID={`due-${t}`} style={st.due}>
                          {dueOf(t)} {dueOf(t) === 1 ? 'word' : 'words'} to review
                        </Text>
                      ) : null}
                    </View>
                  </Pressable>
                );
              })}
              <Text style={st.footnote}>
                Each language has its own chat, lessons and quiz. Reply language: {replyLabel} (change it in Profile).
              </Text>
            </ScrollView>
          </>
        )}

        {tab === 'courses' && (
          <>
            <ScreenTitle title="Courses" sub="Every course works offline. Pick one to study." />
            <ScrollView contentContainerStyle={st.tabPage}>
              {available.map(t => {
                const db = packs[t];
                const done = db && hasLessonPath(db)
                  ? units(db).filter(u => unitStatus(db, u.id, settings.progress).complete).length
                  : null;
                return (
                  <View key={t} style={[ui.card, st.courseCard]}>
                    <View style={st.courseHead}>
                      <Avatar id={t} size={46} />
                      <View style={st.flex}>
                        <Text style={ui.cardTitle}>
                          {nameOf(t)}
                          {course(t).preview ? ' (preview)' : ''}
                        </Text>
                        <Text style={ui.sub}>{chatKind(t)}</Text>
                      </View>
                    </View>
                    <Text style={[ui.sub, ui.gapSmall]}>{coverageLine(t)}</Text>
                    {db && done !== null ? (
                      <Text style={[ui.sub, st.progressText]}>
                        {done} of {units(db).length} chapter{units(db).length === 1 ? '' : 's'} completed
                      </Text>
                    ) : null}
                    {t === 'de' ? germanPackLink : null}
                    <View style={[ui.row, ui.gap]}>
                      {db ? <Button testID={`lessons-${t}`} label="Lessons" onPress={() => setBrowse(t)} /> : null}
                      <Button testID={`open-chat-${t}`} label="Open chat" light onPress={() => openChat(t)} />
                    </View>
                  </View>
                );
              })}
            </ScrollView>
          </>
        )}

        {tab === 'profile' && (
          <>
            <ScreenTitle title="Profile" sub="Lessons, quizzes and AI replies all run on this phone." />
            <ScrollView contentContainerStyle={st.tabPage}>
              {banners}
              <Text style={[ui.section, st.sectionGap]}>Reply language</Text>
              <Text style={[ui.sub, st.groupNote]}>
                The language for explanations and feedback, in every course.
              </Text>
              <ReplyPicker language={settings.language} onPick={name => updateSettings({language: name})} />

              <Text style={[ui.section, st.sectionGap]}>AI model</Text>
              <View style={[st.group, st.groupPad]}>
                <Text style={ui.cardTitle}>{MODEL.name}</Text>
                <Text style={ui.sub}>
                  {ready ? 'Ready · runs offline on this phone' : 'Not loaded'}
                  {stats ? ` · ${stats.tokensPerSecond.toFixed(1)} tok/s` : ''}
                </Text>
                <Setup
                  phase={phase}
                  onDownload={() => prepare('download')}
                  onRetry={() => prepare('check')}
                  onRedownload={() => prepare('redownload')}
                />
              </View>

              <Text style={[ui.section, st.sectionGap]}>Language packs</Text>
              <View style={[st.group, st.groupPad]}>
                {TARGETS.map(t => (
                  <View key={t} style={st.packRow}>
                    <Text style={ui.cardTitle}>{nameOf(t)}</Text>
                    <Text style={ui.sub}>{t === 'de' ? germanPackLine : coverageLine(t)}</Text>
                    {t === 'de' ? germanPackLink : null}
                  </View>
                ))}
              </View>

              <Text style={[ui.section, st.sectionGap]}>About</Text>
              <View style={st.group}>
                <Pressable
                  accessibilityRole="button"
                  style={({pressed}) => [st.option, pressed && st.rowPressed]}
                  onPress={() => setShowCredits(true)}>
                  <Text style={st.optionText}>Credits</Text>
                  <Text style={st.chev}>›</Text>
                </Pressable>
              </View>
            </ScrollView>
          </>
        )}
      </View>
      {!keyboard && (
        <View style={{paddingBottom: Math.max(insets.bottom - 8, 4)}}>
          <TabBar tab={tab} onTab={setTab} />
        </View>
      )}
      <Credits dbs={TARGETS.flatMap(t => packs[t] ?? [])} visible={showCredits} onClose={() => setShowCredits(false)} />
      {browse && packs[browse] && (
        <CourseBrowser
          key={browse}
          db={packs[browse]!}
          name={nameOf(browse)}
          visible
          progress={settings.progress}
          onStart={u => startLesson(browse, u)}
          onClose={() => setBrowse(null)}
        />
      )}
    </SafeAreaView>
  );
}

/** Under the app's answer about a chapter: start it, or (already open) practise its words. */
function ChapterButton({isOpen, quizOn, onStart, onQuiz}: {isOpen: boolean; quizOn: boolean; onStart: () => void; onQuiz: () => void}) {
  if (isOpen && quizOn) {
    return null;
  }
  return (
    <Pressable
      testID={isOpen ? 'chat-quiz' : 'chat-start'}
      accessibilityRole="button"
      style={({pressed}) => [st.bubbleBtn, pressed && ui.pressed]}
      onPress={isOpen ? onQuiz : onStart}>
      <Text style={st.bubbleBtnText}>{isOpen ? 'Quiz' : 'Start this chapter'}</Text>
    </Pressable>
  );
}

/** A practice answer's letters: the learner's with the wrong ones marked, then the course's with the right ones. */
function Letters({d}: {d: LetterDiff}) {
  return (
    <Text testID="letters" style={st.letters}>
      {d.said.map((x, i) => (
        <Text key={`s${i}`} style={x.bad ? st.letterBad : null}>{x.t}</Text>
      ))}
      <Text style={st.arrow}>{'  →  '}</Text>
      {d.want.map((x, i) => (
        <Text key={`w${i}`} style={x.bad ? st.letterGood : null}>{x.t}</Text>
      ))}
    </Text>
  );
}

/** A small pill button in a chat's practice bar. */
function Chip({label, onPress, strong, testID}: {label: string; onPress: () => void; strong?: boolean; testID?: string}) {
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      hitSlop={6}
      style={({pressed}) => [st.chip, strong && st.chipStrong, pressed && ui.pressed]}
      onPress={onPress}>
      <Text style={[st.chipText, strong && st.chipTextStrong]}>{label}</Text>
    </Pressable>
  );
}

const st = StyleSheet.create({
  root: {flex: 1, backgroundColor: C.bg},
  flex: {flex: 1},
  tabPage: {paddingHorizontal: 16, paddingBottom: 24},
  // chats list
  plus: {
    width: 44,
    height: 44,
    borderRadius: R.pill,
    backgroundColor: C.accent,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  plusText: {color: C.onAccent, fontSize: 28, lineHeight: 30, fontWeight: '400'},
  chatRow: {flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 12, paddingHorizontal: 6, borderRadius: R.card},
  rowPressed: {backgroundColor: C.accentSoft},
  chatRowBody: {flex: 1, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: C.line, paddingBottom: 12},
  chatRowTop: {flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8},
  chatRowName: {flex: 1, fontSize: 18, fontWeight: '700', color: C.ink},
  due: {fontSize: 14, fontWeight: '700', color: C.accent, marginTop: 4},
  previewTag: {fontSize: 13, fontWeight: '500', color: C.accent},
  chatRowLast: {fontSize: 15, color: C.muted, marginTop: 3, lineHeight: 20},
  time: {fontSize: 13, color: C.muted},
  footnote: {fontSize: 13, color: C.muted, textAlign: 'center', marginTop: 24, paddingHorizontal: 20, lineHeight: 18},
  // courses
  courseCard: {padding: 18},
  courseHead: {flexDirection: 'row', alignItems: 'center', gap: 12},
  progressText: {color: C.ok, marginTop: 2},
  packLink: {marginTop: 10, padding: 12, borderRadius: 12, backgroundColor: C.accentSoft},
  packLinkText: {color: C.accent, fontSize: 14, fontWeight: '600', lineHeight: 19},
  // profile
  sectionGap: {marginTop: 22, marginBottom: 8, marginLeft: 6},
  group: {backgroundColor: C.surface, borderRadius: R.card, borderWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  groupPad: {padding: 16, gap: 8},
  groupNote: {paddingHorizontal: 16, paddingTop: 12, paddingBottom: 4},
  option: {flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 14},
  optionLine: {borderTopWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  optionText: {fontSize: 16, color: C.ink},
  optionOn: {color: C.accent, fontWeight: '700'},
  check: {fontSize: 17, color: C.accent, fontWeight: '700'},
  chev: {fontSize: 22, color: C.muted},
  packRow: {gap: 2, paddingVertical: 6},
  // banners
  selftest: {color: C.muted, textAlign: 'center', marginVertical: 8},
  problem: {color: C.bad, marginVertical: 6, paddingHorizontal: 8},
  // a chat
  chatHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: C.surface,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderColor: C.line,
  },
  back: {fontSize: 36, lineHeight: 38, color: C.accent, paddingHorizontal: 4, marginTop: -4},
  chatName: {fontSize: 17, fontWeight: '700', color: C.ink},
  headTap: {flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10},
  headDue: {fontSize: 13, fontWeight: '700', color: C.onAccent, backgroundColor: C.accent, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, overflow: 'hidden'},
  letters: {fontSize: 20, lineHeight: 28, color: C.ink, marginBottom: 6, fontWeight: '600'},
  letterBad: {color: C.bad, textDecorationLine: 'underline', backgroundColor: C.badSoft},
  letterGood: {color: C.ok, textDecorationLine: 'underline', backgroundColor: C.okSoft},
  arrow: {color: C.muted, fontWeight: '400'},
  wall: {flex: 1, backgroundColor: C.wallpaper},
  chatBanners: {padding: 10, gap: 8},
  lessonBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginHorizontal: 10,
    marginTop: 8,
    paddingLeft: 14,
    paddingRight: 8,
    paddingVertical: 8,
    borderRadius: R.card,
    backgroundColor: C.surface,
  },
  lessonTitle: {flex: 1, fontSize: 14, fontWeight: '600', color: C.ink},
  score: {fontSize: 13, fontWeight: '700', color: C.ok, backgroundColor: C.okSoft, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, overflow: 'hidden'},
  chip: {paddingHorizontal: 12, paddingVertical: 6, borderRadius: R.pill, backgroundColor: C.accentSoft},
  chipStrong: {backgroundColor: C.accent},
  chipText: {color: C.accent, fontWeight: '600', fontSize: 13},
  chipTextStrong: {color: C.onAccent},
  listPad: {paddingHorizontal: 10, paddingVertical: 8},
  noticeWrap: {alignItems: 'center', marginVertical: 10, gap: 8},
  notice: {
    fontSize: 12.5,
    lineHeight: 17,
    color: C.noticeInk,
    backgroundColor: C.notice,
    textAlign: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 12,
    overflow: 'hidden',
    maxWidth: '92%',
  },
  noticeLink: {color: C.accent, fontWeight: '600', fontSize: 14},
  bubble: {
    maxWidth: '84%',
    borderRadius: R.bubble,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginVertical: 3,
    shadowColor: '#5a3b2a',
    shadowOpacity: 0.06,
    shadowRadius: 2,
    shadowOffset: {width: 0, height: 1},
    elevation: 1,
  },
  user: {alignSelf: 'flex-end', backgroundColor: C.userBubble, borderBottomRightRadius: 6},
  bot: {alignSelf: 'flex-start', backgroundColor: C.botBubble, borderBottomLeftRadius: 6},
  // an AI-written reply: the pixel robot beside it (the app's own messages have none)
  aiRow: {flexDirection: 'row', alignItems: 'flex-end', gap: 6},
  aiMark: {marginBottom: 8},
  aiBubble: {flexShrink: 1},
  msg: {fontSize: 16, lineHeight: 22, color: C.ink},
  bubbleBtn: {
    alignSelf: 'flex-start',
    marginTop: 10,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: R.pill,
    backgroundColor: C.accent,
  },
  bubbleBtnText: {color: C.onAccent, fontWeight: '700', fontSize: 15},
  aside: {fontSize: 13, lineHeight: 18, color: C.muted, marginTop: 8, fontStyle: 'italic'},
  replies: {flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10},
  inputRow: {paddingHorizontal: 8, paddingTop: 6},
  inputPill: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    minHeight: 46,
    borderRadius: 23,
    paddingLeft: 16,
    paddingRight: 4,
    paddingVertical: 4,
    backgroundColor: C.surface,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: C.line,
  },
  input: {
    flex: 1,
    maxHeight: 120,
    minHeight: 38,
    paddingTop: 9,
    paddingBottom: 9,
    paddingHorizontal: 0,
    marginRight: 6,
    fontSize: 16,
    color: C.ink,
  },
  send: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: C.accent,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stopSquare: {width: 12, height: 12, borderRadius: 2, backgroundColor: C.onAccent},
});
