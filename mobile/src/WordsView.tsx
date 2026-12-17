// Flashcards (src/cards.ts): the course's due reviews, then the open chapter's starter words. A card shows the
// word, Listen says it with the phone's voice, Show meaning turns it, and the learner's answer (Again / Hard /
// Good / Easy, each with when the card comes back) goes to the FSRS scheduler. Needs no AI model.
import React, {useState} from 'react';
import {Modal, Pressable, ScrollView, StyleSheet, Text, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {canPlay, speakWord, stopRecording} from './audio';
import {ANSWERS, nextIntervals, rate, session, span, wordsLearned, type Answer, type Card, type Cards} from './cards';
import {packLang, type Db, type Unit} from './pack';
import {C} from './ui/theme';

const LABEL: Record<Answer, string> = {again: 'Again', hard: 'Hard', good: 'Good', easy: 'Easy'};
const AGAIN_SOON = 20 * 60_000; // a card due again within this is asked again in the same session

export function WordsView({db, unit, cards, onRate, onLesson, onClose}: {
  db: Db;
  unit: Unit | null; // the open chapter: its starter words come after the reviews
  cards: Cards;
  onRate: (card: Card) => void;
  onLesson: (() => void) | null; // "Start the lesson" once the chapter's words are learned
  onClose: () => void;
}) {
  const [queue, setQueue] = useState<Card[]>(() => session(db, unit?.id ?? null, cards, new Date()));
  const [total] = useState(queue.length);
  const [shown, setShown] = useState(false);
  const [studied, setStudied] = useState(0);
  const card = queue[0];
  const close = () => {
    stopRecording().catch(() => {});
    onClose();
  };
  const answer = (a: Answer) => {
    const now = new Date();
    const next = rate(card, a, now);
    onRate(next);
    const again = new Date(next.due).getTime() - now.getTime() < AGAIN_SOON && (a === 'again' || a === 'hard');
    setQueue(q => (again ? [...q.slice(1), next] : q.slice(1)));
    setStudied(n => n + (again ? 0 : 1));
    setShown(false);
  };
  const learned = unit ? wordsLearned(db, unit.id, cards) : false;
  const lang = packLang(db) ?? '';
  const upcoming = Object.values(cards)
    .filter(c => c.lang === lang && c.state !== 0)
    .map(c => new Date(c.due).getTime())
    .filter(t => t > Date.now())
    .sort((a, b) => a - b)[0];
  return (
    <Modal visible animationType="slide" onRequestClose={close}>
      <SafeAreaView style={s.root}>
        <ScrollView contentContainerStyle={s.page}>
          <Text accessibilityRole="button" style={s.link} onPress={close}>
            ‹ Close
          </Text>
          <Text style={[s.kind, s.gap]}>Words</Text>
          <Text style={s.title}>{unit ? unit.title : 'Review'}</Text>
          {card ? (
            <>
              <Text testID="words-count" style={s.sub}>
                {Math.min(studied + 1, total)} of {total}
                {card.state === 0 ? ' · new word' : ''}
              </Text>
              <View style={s.card}>
                <Text testID="card-front" style={s.front}>{card.front}</Text>
                {canPlay() ? (
                  <Pressable
                    testID="card-listen"
                    accessibilityRole="button"
                    style={s.listen}
                    onPress={() => speakWord(card.front, card.lang).catch(() => false)}>
                    <Text style={s.listenText}>🔊 Listen</Text>
                  </Pressable>
                ) : null}
                {shown ? (
                  <Text testID="card-back" style={s.back}>{card.back}</Text>
                ) : null}
              </View>
              {!shown ? (
                <Pressable testID="card-show" style={[s.btn, s.gap]} onPress={() => setShown(true)}>
                  <Text style={s.btnText}>Show meaning</Text>
                </Pressable>
              ) : (
                <>
                  <Text style={[s.sub, s.gap]}>How well did you know it?</Text>
                  <View style={s.answers}>
                    {(() => {
                      const iv = nextIntervals(card, new Date());
                      return ANSWERS.map(a => (
                        <Pressable
                          key={a}
                          testID={`card-${a}`}
                          accessibilityRole="button"
                          accessibilityLabel={`${LABEL[a]}, again in ${iv[a]}`}
                          style={[s.answer, a === 'good' && s.answerMain]}
                          onPress={() => answer(a)}>
                          <Text style={[s.answerText, a === 'good' && s.answerMainText]}>{LABEL[a]}</Text>
                          <Text style={[s.answerWhen, a === 'good' && s.answerMainText]}>{iv[a]}</Text>
                        </Pressable>
                      ));
                    })()}
                  </View>
                </>
              )}
              <Text style={[s.sub, s.gapBig]}>
                Words from the course's own lists; the voice is your phone's. Cards come back when you are about to
                forget them (FSRS scheduling).
              </Text>
            </>
          ) : (
            <View testID="words-done" style={s.card}>
              <Text style={s.heading}>
                {studied ? `Done: ${studied} ${studied === 1 ? 'word' : 'words'} studied.` : 'Nothing to review now.'}
              </Text>
              {upcoming ? (
                <Text style={[s.sub, s.gap]}>Next review in {span(upcoming - Date.now())}.</Text>
              ) : null}
              {unit && learned && onLesson ? (
                <>
                  <Text style={[s.body, s.gap]}>You know the words of this chapter. Time for the lesson.</Text>
                  <Pressable testID="words-lesson" style={[s.btn, s.gap]} onPress={onLesson}>
                    <Text style={s.btnText}>Start the lesson</Text>
                  </Pressable>
                </>
              ) : (
                <Pressable style={[s.btn, s.gap]} onPress={close}>
                  <Text style={s.btnText}>Close</Text>
                </Pressable>
              )}
            </View>
          )}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const s = StyleSheet.create({
  root: {flex: 1, backgroundColor: C.bg},
  page: {padding: 20, paddingBottom: 60},
  title: {fontSize: 24, fontWeight: '800', color: C.ink},
  heading: {fontSize: 17, fontWeight: '700', color: C.ink},
  kind: {fontSize: 12, fontWeight: '600', color: C.noticeInk, textTransform: 'uppercase'},
  body: {fontSize: 16, lineHeight: 22, color: C.ink},
  sub: {fontSize: 13, color: C.muted},
  link: {color: C.accent, fontSize: 15},
  gap: {marginTop: 14},
  gapBig: {marginTop: 28},
  card: {marginTop: 18, padding: 22, borderRadius: 16, backgroundColor: C.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: C.line, alignItems: 'center'},
  front: {fontSize: 30, fontWeight: '700', color: C.ink, textAlign: 'center'},
  back: {fontSize: 20, color: C.ok, marginTop: 16, textAlign: 'center'},
  listen: {marginTop: 14, paddingHorizontal: 14, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: C.line},
  listenText: {color: C.accent, fontSize: 15, fontWeight: '600'},
  btn: {backgroundColor: C.accent, borderRadius: 999, paddingHorizontal: 18, paddingVertical: 11, alignSelf: 'center'},
  btnText: {color: C.onAccent, fontWeight: '700', fontSize: 16},
  answers: {flexDirection: 'row', gap: 8, marginTop: 10},
  answer: {flex: 1, alignItems: 'center', paddingVertical: 10, borderRadius: 12, borderWidth: 1, borderColor: C.line, backgroundColor: C.surface},
  answerMain: {backgroundColor: C.accent, borderColor: C.accent},
  answerText: {fontSize: 15, fontWeight: '700', color: C.ink},
  answerMainText: {color: C.onAccent},
  answerWhen: {fontSize: 12, color: C.muted, marginTop: 2},
});
