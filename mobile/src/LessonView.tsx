// The lesson path of one chapter (src/course.ts): its steps in order, each reading or activity opened in turn,
// answers checked by code, recordings played from the app. Needs no AI model.
import React, {useEffect, useRef, useState} from 'react';
import {Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {canPlay, playRecording, stopRecording} from './audio';
import {
  activity as loadActivity,
  activityItems,
  checkItem,
  isSelfItem,
  lessonSteps,
  unitStatus,
  type Activity,
  type Checked,
  type Item,
  type Progress,
  type Step,
  type StepResult,
} from './course';
import {noteSections, type Db, type Unit} from './pack';
import {C} from './ui/theme';

const KIND: Record<string, string> = {
  reading: 'Read',
  vocabulary: 'Vocabulary',
  grammar: 'Grammar',
  pronunciation: 'Pronunciation',
  listening: 'Listening',
  culture: 'Culture',
  communication: 'Speaking',
  writing: 'Writing',
  quiz: 'Chapter quiz',
};

const SAYS: Record<string, string> = {
  right: 'Right.',
  case: 'Right; mind the capital letters.',
  accent: 'Not accepted: check the accents.',
  article: 'Not accepted: check the article.',
  script: 'Not accepted: write it in the script asked for.',
  small: 'Not accepted: mind the small letters (っ ゃ ゅ ょ).',
  voicing: 'Not accepted: mind the voicing marks (゛ ゜).',
  wrong: 'Not quite.',
};

export function LessonView({db, unit, progress, focus, onDone, onClose}: {
  db: Db;
  unit: Unit;
  progress: Progress;
  focus: number | null; // a step to open first (e.g. the topic an older lesson id pointed to)
  onDone: (key: string, result: StepResult) => void;
  onClose: () => void;
}) {
  const steps = lessonSteps(db, unit.id);
  const [open, setOpen] = useState<Step | null>(() => steps.find(x => x.ord === focus) ?? null);
  const status = unitStatus(db, unit.id, progress);
  const done = progress[unit.id] ?? {};
  const finish = (result: StepResult) => {
    if (!open) {
      return;
    }
    onDone(open.key, result);
    const next = steps.find(x => x.ord > open.ord && !done[x.key]);
    setOpen(next ?? null);
  };
  const back = () => {
    stopRecording().catch(() => {});
    setOpen(null);
  };
  return (
    <Modal visible animationType="slide" onRequestClose={() => (open ? back() : onClose())}>
      <SafeAreaView style={s.root}>
        <ScrollView
          key={open ? `step-${open.ord}` : 'steps'}
          contentContainerStyle={s.page}
          keyboardShouldPersistTaps="handled"
          automaticallyAdjustKeyboardInsets>
          {!open && (
            <>
              <Text accessibilityRole="button" style={s.link} onPress={onClose}>
                ‹ Close
              </Text>
              <Text style={[s.title, s.gap]}>{unit.title}</Text>
              <Text testID="lesson-status" style={s.sub}>
                {status.complete
                  ? `Chapter completed: ${status.done} of ${status.required} steps.`
                  : `${status.done} of ${status.required} steps done.`}
              </Text>
              {status.next && (
                <Pressable testID="lesson-continue" style={[s.btn, s.gap]} onPress={() => setOpen(status.next)}>
                  <Text style={s.btnText}>{status.done ? 'Continue' : 'Start'}: {status.next.title}</Text>
                </Pressable>
              )}
              {steps.map(x => {
                const r = done[x.key];
                return (
                  <Pressable key={x.ord} testID={`step-${x.ord}`} style={s.row} onPress={() => setOpen(x)}>
                    <Text style={s.mark}>{r ? '✓' : '○'}</Text>
                    <View style={s.flex}>
                      <Text style={s.kind}>{KIND[x.kind] ?? x.kind}</Text>
                      <Text style={s.body}>{x.title}</Text>
                      {r && r.total > 0 ? <Text style={s.sub}>{r.right} of {r.total} right</Text> : null}
                    </View>
                  </Pressable>
                );
              })}
            </>
          )}
          {open && (
            <>
              <Text accessibilityRole="button" style={s.link} onPress={back}>
                ‹ {unit.title}
              </Text>
              <Text style={[s.kind, s.gap]}>{KIND[open.kind] ?? open.kind}</Text>
              <Text style={s.title}>{open.title}</Text>
              {open.noteId ? (
                <Reading db={db} noteId={open.noteId} onDone={() => finish({right: 0, total: 0})} />
              ) : open.activityId ? (
                <Runner key={open.activityId} db={db} id={open.activityId} onDone={finish} />
              ) : null}
            </>
          )}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

function Reading({db, noteId, onDone}: {db: Db; noteId: string; onDone: () => void}) {
  const sections = noteSections(db, noteId);
  return (
    <>
      {!sections.length && <Text style={s.gap}>This reading is missing from the installed pack.</Text>}
      {sections.map((x, i) => (
        <View key={i} style={s.gap}>
          {x.heading && x.heading !== sections[i - 1]?.heading ? <Text style={s.heading}>{x.heading}</Text> : null}
          <Text selectable style={s.body}>
            {x.body}
          </Text>
        </View>
      ))}
      <Pressable testID="reading-done" style={[s.btn, s.gap]} onPress={onDone}>
        <Text style={s.btnText}>I have read it</Text>
      </Pressable>
    </>
  );
}

function PlayButton({file, label}: {file: string; label: string}) {
  const [state, setState] = useState<'idle' | 'playing' | 'error'>('idle');
  const live = useRef(true);
  useEffect(
    () => () => {
      live.current = false;
    },
    [],
  );
  if (!canPlay()) {
    return <Text style={s.sub}>Recordings cannot be played in this build.</Text>;
  }
  const press = () => {
    if (state === 'playing') {
      stopRecording().catch(() => {});
      setState('idle');
      return;
    }
    setState('playing');
    playRecording(file)
      .then(() => live.current && setState('idle'))
      .catch(() => live.current && setState('error'));
  };
  return (
    <Pressable testID="play" accessibilityRole="button" style={[s.btnLight, s.gap]} onPress={press}>
      <Text style={s.link}>{state === 'playing' ? '■ Stop' : state === 'error' ? '▶ Recording unavailable, try again' : `▶ ${label}`}</Text>
    </Pressable>
  );
}

/** One activity, item by item: graded by code (exact, choice) or compared by the learner (self). */
function Runner({db, id, onDone}: {db: Db; id: string; onDone: (r: StepResult) => void}) {
  const [act] = useState<Activity | null>(() => loadActivity(db, id));
  const [items] = useState<Item[]>(() => activityItems(db, id));
  const [i, setI] = useState(0);
  const [answer, setAnswer] = useState('');
  const [checked, setChecked] = useState<Checked | null>(null);
  const [shown, setShown] = useState(false); // self item: reference revealed
  const [score, setScore] = useState({right: 0, total: 0});
  if (!act) {
    return <Text style={s.gap}>This activity is missing from the installed pack.</Text>;
  }
  const finished = i >= items.length;
  const item = items[i];
  const next = (counted: boolean, correct: boolean) => {
    if (counted) {
      setScore(x => ({right: x.right + (correct ? 1 : 0), total: x.total + 1}));
    }
    setI(i + 1);
    setAnswer('');
    setChecked(null);
    setShown(false);
  };
  const check = (given: string) => {
    if (!given.trim() || checked) {
      return;
    }
    setAnswer(given);
    setChecked(checkItem(db, act, item, given));
  };
  return (
    <>
      <Text style={[s.body, s.gap]}>{act.instructions}</Text>
      {act.audioFile && <PlayButton file={act.audioFile} label="Play the recording" />}
      {finished ? (
        <>
          <Text testID="activity-score" style={[s.heading, s.gap]}>
            {score.total ? `${score.right} of ${score.total} right.` : 'Done.'}
          </Text>
          <Pressable testID="activity-finish" style={[s.btn, s.gap]} onPress={() => onDone(score)}>
            <Text style={s.btnText}>Finish</Text>
          </Pressable>
        </>
      ) : (
        <View style={s.card}>
          <Text style={s.sub}>
            {i + 1} / {items.length}
          </Text>
          <Text testID="item-prompt" style={s.prompt}>{item.prompt}</Text>
          {item.audioFile && <PlayButton key={item.audioFile} file={item.audioFile} label="Listen" />}
          {isSelfItem(act, item) ? (
            <>
              {item.cues ? <Text style={[s.sub, s.gap]}>{item.cues}</Text> : null}
              <TextInput
                testID="answer"
                style={[s.input, s.gap]}
                value={answer}
                onChangeText={setAnswer}
                placeholder="Your answer (optional)"
                autoCapitalize="none"
                autoCorrect={false}
                multiline
              />
              {!shown ? (
                <Pressable testID="show-reference" style={[s.btn, s.gap]} onPress={() => setShown(true)}>
                  <Text style={s.btnText}>{item.reference ? 'Compare with the answer' : 'Done'}</Text>
                </Pressable>
              ) : (
                <>
                  {item.reference ? <Text testID="reference" style={[s.answer, s.gap]}>{item.reference}</Text> : null}
                  <View style={s.rowButtons}>
                    <Pressable testID="self-ok" style={s.btn} onPress={() => next(false, true)}>
                      <Text style={s.btnText}>Next</Text>
                    </Pressable>
                  </View>
                </>
              )}
            </>
          ) : item.choices ? (
            <View style={s.choices}>
              {item.choices.map(c => (
                <Pressable
                  key={c}
                  testID={`choice-${c}`}
                  style={[s.choice, checked && c === answer && (checked.correct ? s.ok : s.bad)]}
                  onPress={() => check(c)}>
                  <Text style={s.body}>{c}</Text>
                </Pressable>
              ))}
            </View>
          ) : (
            <>
              <TextInput
                testID="answer"
                style={[s.input, s.gap]}
                value={answer}
                onChangeText={x => !checked && setAnswer(x)}
                editable={!checked}
                placeholder="Your answer"
                autoCapitalize="none"
                autoCorrect={false}
                onSubmitEditing={() => check(answer)}
                returnKeyType="done"
              />
              {!checked && (
                <Pressable testID="check" style={[s.btn, s.gap]} onPress={() => check(answer)}>
                  <Text style={s.btnText}>Check</Text>
                </Pressable>
              )}
            </>
          )}
          {checked && (
            <>
              <Text testID="verdict" style={[s.heading, s.gap, checked.correct ? s.okText : s.badText]}>
                {SAYS[checked.verdict] ?? checked.verdict}
              </Text>
              {!(checked.correct && checked.verdict === 'right' && checked.expected.length === 1) && (
                <Text style={s.answer}>
                  {checked.expected.length > 1 ? 'Accepted: ' : 'Answer: '}
                  {checked.expected.join(' / ')}
                </Text>
              )}
              {item.reference && !checked.expected.includes(item.reference) ? (
                <Text style={[s.sub, s.gap]}>{item.reference}</Text>
              ) : null}
              <Pressable testID="next" style={[s.btn, s.gap]} onPress={() => next(true, checked.correct)}>
                <Text style={s.btnText}>Next</Text>
              </Pressable>
            </>
          )}
        </View>
      )}
    </>
  );
}

const s = StyleSheet.create({
  root: {flex: 1, backgroundColor: C.bg},
  page: {padding: 20, paddingBottom: 60},
  flex: {flex: 1},
  title: {fontSize: 24, fontWeight: '800', color: C.ink},
  heading: {fontSize: 16, fontWeight: '600', color: C.ink},
  kind: {fontSize: 12, fontWeight: '600', color: C.noticeInk, textTransform: 'uppercase'},
  body: {fontSize: 16, lineHeight: 22, color: C.ink},
  prompt: {fontSize: 18, lineHeight: 26, marginTop: 8, color: C.ink},
  answer: {fontSize: 16, lineHeight: 22, color: C.ok},
  sub: {fontSize: 13, color: C.muted},
  link: {color: C.accent, fontSize: 15},
  gap: {marginTop: 14},
  row: {flexDirection: 'row', gap: 12, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  mark: {fontSize: 18, width: 22, color: C.ok},
  card: {marginTop: 18, padding: 16, borderRadius: 16, backgroundColor: C.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  input: {borderWidth: 1, borderColor: C.line, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, fontSize: 17, backgroundColor: C.surface},
  btn: {backgroundColor: C.accent, borderRadius: 999, paddingHorizontal: 16, paddingVertical: 10, alignSelf: 'flex-start'},
  btnLight: {alignSelf: 'flex-start', paddingVertical: 6},
  btnText: {color: C.onAccent, fontWeight: '700'},
  rowButtons: {flexDirection: 'row', gap: 12, marginTop: 14},
  choices: {flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 14},
  choice: {borderWidth: 1, borderColor: C.line, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, backgroundColor: C.surface},
  ok: {borderColor: C.ok, backgroundColor: C.okSoft},
  bad: {borderColor: C.bad, backgroundColor: C.badSoft},
  okText: {color: C.ok},
  badText: {color: C.bad},
});
