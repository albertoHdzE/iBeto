// The lesson screen on the shipped French pack, driven as a learner would: open chapter 1, read a grammar
// explanation, answer vocabulary items rightly and wrongly, answer a listening item by its buttons with
// the recording played, finish an activity and see the step recorded.
import path from 'path';
import React from 'react';
import {NativeModules} from 'react-native';
import renderer, {act, type ReactTestInstance} from 'react-test-renderer';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));
jest.mock('react-native-safe-area-context', () => ({SafeAreaView: ({children}: {children: React.ReactNode}) => children}));

import {LessonView} from '../src/LessonView';
import {lessonSteps, type Progress, type StepResult} from '../src/course';
import {units, type Db} from '../src/pack';

const {DatabaseSync} = require('node:sqlite');
const raw = new DatabaseSync(path.join(__dirname, '..', 'assets', 'packs', 'fr.pack.sqlite'), {readOnly: true});
const fr: Db = {all: (sql, params = []) => raw.prepare(sql).all(...params)};
const played: string[] = [];
NativeModules.IBetoAudio = {
  play: async (f: string) => {
    played.push(f);
    return true;
  },
  stop: async () => {},
};

const byId = (root: ReactTestInstance, id: string) => root.find(n => n.props.testID === id && typeof n.props.onPress === 'function');
const textOf = (root: ReactTestInstance, id: string) => {
  const n = root.find(x => x.props.testID === id);
  return ([] as unknown[]).concat(n.props.children).join('');
};

test('chapter 1: reading, vocabulary right and wrong, listening by buttons, progress recorded', async () => {
  const unit = units(fr).find(u => u.id === 'fi-c01')!;
  const steps = lessonSteps(fr, unit.id);
  const done: [number, StepResult][] = [];
  let progress: Progress = {};
  const view = () => (
    <LessonView db={fr} unit={unit} progress={progress} focus={null} onDone={(o, r) => {
      done.push([o, r]);
      progress = {...progress, [unit.id]: {...(progress[unit.id] ?? {}), [String(o)]: r}};
    }} onClose={() => {}} />
  );
  let tree!: renderer.ReactTestRenderer;
  await act(async () => {
    tree = renderer.create(view());
  });
  const root = tree.root;
  expect(textOf(root, 'lesson-status')).toBe(`0 of ${steps.length} steps done.`);

  // a grammar explanation (reading step) is marked read
  const reading = steps.find(x => x.kind === 'reading')!;
  await act(async () => byId(root, `step-${reading.ord}`).props.onPress());
  await act(async () => byId(root, 'reading-done').props.onPress());
  expect(done).toEqual([[reading.ord, {right: 0, total: 0}]]);
  // the next step opens; back to the list
  const back = () => root.find(n => n.props.accessibilityRole === 'button' && typeof n.props.onPress === 'function');
  await act(async () => tree.update(view()));
  expect(root.findAll(n => n.props.testID === 'reading-done' || n.props.testID === 'item-prompt').length).toBeGreaterThan(0);
  await act(async () => back().props.onPress());
  expect(textOf(root, 'lesson-status')).toBe(`1 of ${steps.length} steps done.`);

  // vocabulary: right (capital not required), then wrong
  await act(async () => byId(root, `step-${steps[0].ord}`).props.onPress());
  expect(textOf(root, 'item-prompt')).toBe('Sir');
  const input = () => root.find(n => n.props.testID === 'answer' && n.props.onChangeText);
  await act(async () => input().props.onChangeText('monsieur'));
  await act(async () => byId(root, 'check').props.onPress());
  expect(textOf(root, 'verdict')).toBe('Right.');
  await act(async () => byId(root, 'next').props.onPress());
  expect(textOf(root, 'item-prompt')).toBe("Ma'am (Mrs.)");
  await act(async () => input().props.onChangeText('Madam'));
  await act(async () => byId(root, 'check').props.onPress());
  expect(textOf(root, 'verdict')).toBe('Not quite.');

  // listening: the recording plays from the app, answers are buttons
  await act(async () => back().props.onPress());
  const listening = steps.find(x => x.activityId === 'fi-01-l-01_ex07')!;
  await act(async () => byId(root, `step-${listening.ord}`).props.onPress());
  await act(async () => byId(root, 'play').props.onPress());
  expect(played).toEqual(['fr/l01_ex07.m4a']);
  await act(async () => byId(root, 'choice-pluriel').props.onPress());
  expect(textOf(root, 'verdict')).toBe('Not quite.');
  await act(async () => byId(root, 'next').props.onPress());
  await act(async () => byId(root, 'choice-singulier').props.onPress());
  expect(textOf(root, 'verdict')).toBe('Right.');
});

test('an activity is finished with its score; after the last step the list shows again', async () => {
  const unit = units(fr).find(u => u.id === 'fi-c13')!;
  const steps = lessonSteps(fr, unit.id);
  const quiz = steps[steps.length - 1];
  const done: [number, StepResult][] = [];
  let tree!: renderer.ReactTestRenderer;
  await act(async () => {
    tree = renderer.create(
      <LessonView db={fr} unit={unit} progress={{}} focus={quiz.ord} onDone={(o, r) => done.push([o, r])} onClose={() => {}} />,
    );
  });
  const root = tree.root;
  const answers = fr.all('SELECT answers FROM activity_item WHERE activity_id = ? ORDER BY ord', [quiz.activityId!]);
  for (const a of answers) {
    const [first] = JSON.parse(a.answers);
    await act(async () => root.find(n => n.props.testID === 'answer' && n.props.onChangeText).props.onChangeText(first));
    await act(async () => byId(root, 'check').props.onPress());
    await act(async () => byId(root, 'next').props.onPress());
  }
  expect(textOf(root, 'activity-score')).toBe(`${answers.length} of ${answers.length} right.`);
  await act(async () => byId(root, 'activity-finish').props.onPress());
  expect(done).toEqual([[quiz.ord, {right: answers.length, total: answers.length}]]);
  expect(root.findAll(n => n.props.testID === 'lesson-continue').length).toBeGreaterThan(0); // back on the list
});
