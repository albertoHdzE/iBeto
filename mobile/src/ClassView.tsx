// A course's class screen, opened by tapping the chat's header (as a messaging app shows a group's info): the open
// chapter and how far the learner is, and everything a lesson needs (practice, words, chapters, lesson steps,
// leaving the chapter, the reply language, the credits). The chat itself keeps only its messages.
import React from 'react';
import {Modal, Pressable, ScrollView, StyleSheet, Text, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {starterWords, type Cards} from './cards';
import {hasLessonPath, unitStatus, type Progress} from './course';
import {chapterHasWords, planLine, planState} from './lessonPlan';
import {units, type Db, type Unit} from './pack';
import {Avatar, ReplyPicker, s as ui} from './ui/parts';
import {C, R} from './ui/theme';

export function ClassView({db, id, name, unit, progress, cards, due, language, practising, onPractice, onWords,
  onChapters, onSteps, onLeave, onLanguage, onCredits, onClose}: {
  db: Db | null;
  id: string; // the course id (its robot's flag)
  name: string;
  unit: Unit | null;
  progress: Progress;
  cards: Cards;
  due: number;
  language: string;
  practising: boolean;
  onPractice: () => void;
  onWords: () => void;
  onChapters: () => void;
  onSteps: () => void;
  onLeave: () => void;
  onLanguage: (name: string) => void;
  onCredits: () => void;
  onClose: () => void;
}) {
  const path = !!db && hasLessonPath(db);
  const words = db && unit ? starterWords(db, unit.id, cards) : [];
  const learned = words.filter(w => cards[w.key]?.good).length;
  const steps = db && unit && path ? unitStatus(db, unit.id, progress) : null;
  const all = db ? units(db) : [];
  const complete = path && db ? all.filter(u => unitStatus(db, u.id, progress).complete).length : null;
  return (
    <Modal visible animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={ui.modal}>
        <View style={ui.modalBar}>
          <View />
          <Text testID="class-close" accessibilityRole="button" style={ui.linkStrong} onPress={onClose}>
            Close
          </Text>
        </View>
        <ScrollView contentContainerStyle={ui.page}>
          <View style={st.head}>
            <Avatar id={id} size={84} />
            <Text style={st.name} accessibilityRole="header">{name}</Text>
            <Text style={ui.sub}>
              {all.length} chapter{all.length === 1 ? '' : 's'}
              {complete !== null ? ` · ${complete} completed` : ''}
            </Text>
          </View>

          <Text style={[ui.section, st.label]}>Now</Text>
          <View style={[ui.group, st.pad]}>
            {unit ? (
              <>
                <Text testID="class-chapter" style={ui.cardTitle}>{unit.title}</Text>
                {words.length ? (
                  <Text style={ui.sub}>Starter words: {learned} of {words.length} learned</Text>
                ) : null}
                {/* the chapter's plan, as Beto says it in the chat (src/lessonPlan.ts) */}
                {db ? (
                  <Text testID="class-plan" style={[ui.sub, st.plan]}>{planLine(planState(db, unit.id, progress, cards), language)}</Text>
                ) : null}
                {steps && steps.required ? (
                  <>
                    <Text style={ui.sub}>Lesson steps: {steps.done} of {steps.required} done</Text>
                    <View style={ui.track}>
                      <View style={[ui.fill, {width: `${Math.round((100 * steps.done) / steps.required)}%`}]} />
                    </View>
                  </>
                ) : null}
              </>
            ) : (
              <Text style={ui.sub}>No chapter open. Pick one in Chapters.</Text>
            )}
          </View>

          <View style={[ui.group, st.gap]}>
            {unit && db && chapterHasWords(db, unit.id) ? ( // no word list: no gaps to fill
              <Row testID="class-practice" label={practising ? 'Practice (on now)' : 'Practice with Beto'}
                note="Fill the gaps" onPress={onPractice} />
            ) : null}
            {db ? (
              <Row testID="class-words" label="Words" note={due ? `${due} to review` : 'Flashcards'} onPress={onWords} line={!!unit && chapterHasWords(db, unit.id)} />
            ) : null}
            {db ? <Row testID="class-chapters" label="Chapters" note={`${all.length}`} onPress={onChapters} line /> : null}
            {unit && path ? <Row testID="class-steps" label="Lesson steps" note="Exercises" onPress={onSteps} line /> : null}
            {unit ? <Row testID="class-leave" label="Leave chapter" onPress={onLeave} line danger /> : null}
          </View>

          <Text style={[ui.section, st.label]}>Reply language</Text>
          <ReplyPicker language={language} onPick={onLanguage} />

          <View style={[ui.group, st.gap]}>
            <Row testID="class-credits" label="Credits" note="Sources and licences" onPress={onCredits} />
          </View>
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

function Row({label, note, onPress, line, danger, testID}: {
  label: string;
  note?: string;
  onPress: () => void;
  line?: boolean;
  danger?: boolean;
  testID?: string;
}) {
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({pressed}) => [ui.option, line && ui.optionLine, pressed && ui.rowPressed]}
      onPress={onPress}>
      <Text style={[ui.optionText, danger && st.danger]}>{label}</Text>
      <View style={st.right}>
        {note ? <Text style={ui.sub}>{note}</Text> : null}
        <Text style={st.chev}>›</Text>
      </View>
    </Pressable>
  );
}

const st = StyleSheet.create({
  head: {alignItems: 'center', gap: 6, marginBottom: 8},
  name: {fontSize: 26, fontWeight: '800', color: C.ink, marginTop: 6},
  label: {marginTop: 22, marginBottom: 8, marginLeft: 6},
  plan: {marginTop: 6},
  pad: {padding: 16, gap: 4, borderRadius: R.card},
  gap: {marginTop: 16},
  right: {flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1},
  chev: {fontSize: 22, color: C.muted},
  danger: {color: C.bad},
});
