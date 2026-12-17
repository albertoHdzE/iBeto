// The class screen (src/ClassView.tsx), opened from the chat header: what it shows for an open chapter and with
// none, and that each row calls its action (the chat itself has no lesson buttons any more).
import path from 'path';
import React from 'react';
import renderer, {act, type ReactTestInstance} from 'react-test-renderer';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));
jest.mock('react-native-safe-area-context', () => ({SafeAreaView: ({children}: {children: React.ReactNode}) => children}));

import {ClassView} from '../src/ClassView';
import {starterWords, newCard, type Cards} from '../src/cards';
import {units} from '../src/pack';
import {nodeDb} from '../test-utils/packDb';

const fr = nodeDb(path.join(__dirname, '..', 'assets', 'packs', 'fr.pack.sqlite'));
const unit = units(fr).find(u => u.id === 'fi-c01')!;
const tap = (root: ReactTestInstance, id: string) =>
  act(() => root.find(n => n.props.testID === id && typeof n.props.onPress === 'function').props.onPress());
const texts = (root: ReactTestInstance) =>
  root.findAll(n => typeof n.props.children === 'string' || Array.isArray(n.props.children))
    .map(n => [n.props.children].flat().filter(x => typeof x === 'string' || typeof x === 'number').join('')).join('\n');

function render(withUnit: boolean, cards: Cards = {}) {
  const calls: string[] = [];
  const on = (k: string) => () => calls.push(k);
  let r!: renderer.ReactTestRenderer;
  act(() => {
    r = renderer.create(
      <ClassView db={fr} id="fr" name="French" unit={withUnit ? unit : null} progress={{}} cards={cards} due={3}
        language="English" practising={false} onPractice={on('practice')} onWords={on('words')}
        onChapters={on('chapters')} onSteps={on('steps')} onLeave={on('leave')}
        onLanguage={n => calls.push(`lang:${n}`)} onCredits={on('credits')} onClose={on('close')} />,
    );
  });
  return {root: r.root, calls};
}

test('an open chapter: its title, words learned, steps, and every row calls its action', () => {
  const ws = starterWords(fr, 'fi-c01');
  const cards: Cards = Object.fromEntries(ws.slice(0, 4).map(w => [w.key, {...newCard('fr', 'fi-c01', w, new Date()), good: true}]));
  const {root, calls} = render(true, cards);
  const all = texts(root);
  expect(all).toContain(unit.title);
  expect(all).toContain('Starter words: 4 of 10 learned');
  expect(all).toContain('3 to review');
  for (const id of ['class-practice', 'class-words', 'class-chapters', 'class-steps', 'class-leave', 'class-credits', 'reply-Spanish']) {
    tap(root, id);
  }
  tap(root, 'class-close');
  expect(calls).toEqual(['practice', 'words', 'chapters', 'steps', 'leave', 'credits', 'lang:Spanish', 'close']);
});

test('no chapter open: no practice, steps or leave; chapters still there', () => {
  const {root} = render(false);
  const ids = root.findAll(n => typeof n.props.testID === 'string' && typeof n.props.onPress === 'function').map(n => n.props.testID);
  expect(ids).toEqual(expect.arrayContaining(['class-words', 'class-chapters', 'class-credits']));
  expect(ids).not.toEqual(expect.arrayContaining(['class-practice']));
  expect(ids.some((x: string) => ['class-practice', 'class-steps', 'class-leave'].includes(x))).toBe(false);
  expect(texts(root)).toContain('No chapter open');
});
