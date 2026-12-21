// Pieces shared by the app's screens: a course's avatar, the AI model's status, the credits and a course's material
// (chapters, words, grammar notes). The logic they show lives in src/ (pack, course, tutor); here only the look.
import React, {useState} from 'react';
import {ActivityIndicator, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {DEFAULT_MODEL} from '../models';
import {credits, noteSections, units, unitNotes, unitVocab, type Db, type Unit} from '../pack';
import {hasLessonPath, unitStatus, type Progress} from '../course';
import type {ModelPhase} from '../tutor';
import {REPLY_LANGUAGES} from '../settings';
import {C, R} from './theme';
import {RobotIcon, ROBOT_BG} from './icons';

const MODEL = DEFAULT_MODEL;
export const GB = (b: number) => (b / 1e9).toFixed(2);

/** A course's round avatar: its id in capitals on the course's colour. */
export function Avatar({id, size = 52}: {id: string; size?: number}) {
  // the course's robot (its flag on the antenna) on the robot's blue
  return (
    <View
      style={[s.avatar, {width: size, height: size, backgroundColor: ROBOT_BG}]}
      accessible
      accessibilityLabel={`${id.toUpperCase()} robot`}>
      <RobotIcon variant={id} size={size * 0.74} />
    </View>
  );
}

/** A screen's large title, as on the main tabs. */
export function ScreenTitle({title, sub, right}: {title: string; sub?: string; right?: React.ReactNode}) {
  return (
    <View style={s.screenHead}>
      <View style={s.flex}>
        <Text style={s.screenTitle} accessibilityRole="header">{title}</Text>
        {sub ? <Text style={s.sub}>{sub}</Text> : null}
      </View>
      {right}
    </View>
  );
}

export function Button({label, onPress, light, testID, disabled}: {
  label: string;
  onPress?: () => void;
  light?: boolean;
  testID?: string;
  disabled?: boolean;
}) {
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      style={({pressed}) => [s.btn, light && s.btnLight, (pressed || disabled) && s.pressed]}
      onPress={onPress}>
      <Text style={[s.btnText, light && s.btnTextLight]}>{label}</Text>
    </Pressable>
  );
}

/** The reply language, as a list of choices (Profile and the class screen show the same one). */
export function ReplyPicker({language, onPick}: {language: string; onPick: (name: string) => void}) {
  return (
    <View style={s.group}>
      {REPLY_LANGUAGES.map(([label, name], i) => {
        const on = name === language;
        return (
          <Pressable
            key={name}
            testID={`reply-${name}`}
            accessibilityRole="radio"
            accessibilityState={{selected: on}}
            style={({pressed}) => [s.option, i > 0 && s.optionLine, pressed && s.rowPressed]}
            onPress={() => onPick(name)}>
            <Text style={[s.optionText, on && s.optionOn]}>{label}</Text>
            {on ? <Text style={s.check}>✓</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

/** What to do about each failed step. Retry re-checks the file: if it is missing, Download is offered. */
const MODEL_ERROR_SAYS: Record<'check' | 'download' | 'load', string> = {
  check: 'Could not check the AI model file. Tap Retry.',
  download: `The AI model download stopped. Check the internet connection and that ${GB(MODEL.bytes)} GB are free, then tap Retry.`,
  load: 'The AI model did not load. Tap Retry; if it keeps failing, close other apps or download the model again.',
};

/** The model's status: the course, quiz, credits and language work whatever it says. */
export function Setup({phase, onDownload, onRetry, onRedownload}: {
  phase: ModelPhase;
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
        <View style={s.row}>
          <ActivityIndicator color={C.accent} />
          <Text style={s.statusText}>Checking the AI model…</Text>
        </View>
      )}
      {phase.kind === 'need-download' && (
        <>
          <Text style={s.statusText}>
            Download the AI model ({GB(MODEL.bytes)} GB) for free conversation (experimental). Lessons and quizzes work without it.
          </Text>
          <View style={s.row}>
            <Button label="Download model" onPress={onDownload} />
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
        <View style={s.row}>
          <ActivityIndicator color={C.accent} />
          <Text style={s.statusText}>Loading the AI model… {phase.pct}%</Text>
        </View>
      )}
      {phase.kind === 'error' && (
        <>
          <Text style={s.statusError}>{MODEL_ERROR_SAYS[phase.step]}</Text>
          <Text style={s.sub}>{phase.message}</Text>
          <View style={s.row}>
            <Button label="Retry" onPress={onRetry} />
            {phase.step === 'load' && <Button label="Download again" light onPress={onRedownload} />}
          </View>
        </>
      )}
    </View>
  );
}

/** Required by docs/content/SOURCES.md: every pack credits the sources it is built from (every installed pack,
 * whichever course is shown; a source two packs share is listed once). */
export function Credits({dbs, visible, onClose}: {dbs: Db[]; visible: boolean; onClose: () => void}) {
  if (!visible) {
    return null;
  }
  const rows = dbs.flatMap(credits).filter((r, i, all) => all.findIndex(x => x.url === r.url && x.title === r.title) === i);
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={s.modal}>
        <ScrollView contentContainerStyle={s.page}>
          <Text style={s.screenTitle}>Credits</Text>
          <Text style={[s.body, s.gap]}>
            This course is based on the open resources listed below, adapted by Beto.
            Language packs are published under CC BY-SA 4.0.
          </Text>
          {rows.length === 0 && <Text style={[s.body, s.gap]}>No language pack installed.</Text>}
          {rows.map(r => (
            <View key={`${r.url} ${r.title}`} style={s.card}>
              <Text style={s.cardTitle}>{r.title}</Text>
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
          <Text style={[s.sub, s.gap]}>
            Flashcard scheduling: ts-fsrs (FSRS algorithm, open-spaced-repetition, MIT licence), with srs-kit
            (BSD-3-Clause). Word audio: your phone's own voice.
          </Text>
          <View style={s.gap}>
            <Button label="Close" onPress={onClose} />
          </View>
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const pathSays = (st: {done: number; required: number; complete: boolean}) =>
  st.complete ? 'completed' : st.done ? `${st.done}/${st.required} steps` : `${st.required} steps`;

/** A course's material: its chapters, then one chapter's words and grammar notes; a chapter is started in the
 * course's chat. */
export function CourseBrowser({db, name, visible, progress, onStart, onClose}: {
  db: Db;
  name: string;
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
  const path = hasLessonPath(db);
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={() => (note ? setNote(null) : open ? setOpen(null) : close())}>
      <SafeAreaView style={s.modal}>
        <View style={s.modalBar}>
          {open ? (
            <Text accessibilityRole="button" style={s.link} onPress={() => (note ? setNote(null) : setOpen(null))}>
              {note ? `‹ ${open.title}` : '‹ All chapters'}
            </Text>
          ) : (
            <View />
          )}
          <Text accessibilityRole="button" style={s.linkStrong} onPress={close}>
            Close
          </Text>
        </View>
        <ScrollView key={note?.id ?? open?.id ?? 'chapters'} contentContainerStyle={s.page}>
          {!open && (
            <>
              <Text style={s.screenTitle}>{name} lessons</Text>
              <Text style={[s.sub, s.gapSmall]}>{units(db)[0]?.course}. Pick a chapter.</Text>
              {units(db).map(u => {
                const st = path ? unitStatus(db, u.id, progress) : null;
                return (
                  <Pressable key={u.id} style={({pressed}) => [s.card, pressed && s.pressed]} onPress={() => setOpen(u)}>
                    <Text style={s.cardTitle}>{u.title}</Text>
                    <Text style={s.sub}>
                      Level {u.level} · {unitVocab(db, u.id).length} words · {unitNotes(db, u.id).length} grammar notes
                      {st ? ` · ${pathSays(st)}` : ''}
                    </Text>
                    {st && st.required > 0 ? (
                      <View style={s.track}>
                        <View style={[s.fill, {width: `${Math.round((100 * st.done) / st.required)}%`}]} />
                      </View>
                    ) : null}
                  </Pressable>
                );
              })}
            </>
          )}
          {open && !note && (
            <>
              <Text style={s.screenTitle}>{open.title}</Text>
              <View style={s.gap}>
                <Button
                  testID="start-chapter"
                  label={path && unitStatus(db, open.id, progress).done ? 'Continue this chapter' : 'Start this chapter'}
                  onPress={() => {
                    setOpen(null);
                    onStart(open);
                  }}
                />
              </View>
              {unitNotes(db, open.id).length > 0 && <Text style={[s.section, s.gap]}>Grammar</Text>}
              {unitNotes(db, open.id).map(n => (
                <Pressable key={n.id} accessibilityRole="button" style={s.noteRow} onPress={() => setNote({id: n.id, title: n.title})}>
                  <Text style={s.link}>{n.title}</Text>
                </Pressable>
              ))}
              {vocab.length > 0 && <Text style={[s.section, s.gap]}>Words</Text>}
              {vocab.map((v, i) => (
                <View key={i}>
                  {(i === 0 || vocab[i - 1].topic !== v.topic) && <Text style={[s.sub, s.gap]}>{v.topic}</Text>}
                  <Text style={s.word}>
                    {v.target} <Text style={s.sub}>— {v.gloss}</Text>
                  </Text>
                </View>
              ))}
            </>
          )}
          {note && open && (
            <>
              <Text style={s.screenTitle}>{note.title}</Text>
              {!sections.length && <Text style={s.gap}>This reading is missing from the installed pack.</Text>}
              {sections.map((section, i) => (
                <View key={i} style={s.gap}>
                  {section.heading && section.heading !== sections[i - 1]?.heading ? (
                    <Text style={s.cardTitle}>{section.heading}</Text>
                  ) : null}
                  <Text selectable style={s.word}>{section.body}</Text>
                </View>
              ))}
            </>
          )}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

export const s = StyleSheet.create({
  flex: {flex: 1},
  row: {flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap'},
  avatar: {borderRadius: R.pill, alignItems: 'center', justifyContent: 'center'},
  screenHead: {flexDirection: 'row', alignItems: 'flex-end', paddingHorizontal: 20, paddingTop: 12, paddingBottom: 10},
  screenTitle: {fontSize: 32, fontWeight: '800', color: C.ink},
  sub: {fontSize: 13, color: C.muted, lineHeight: 18},
  body: {fontSize: 15, lineHeight: 21, color: C.ink},
  link: {color: C.accent, fontSize: 15},
  linkStrong: {color: C.accent, fontSize: 16, fontWeight: '700'},
  section: {fontSize: 13, fontWeight: '700', color: C.muted, textTransform: 'uppercase', letterSpacing: 0.6},
  gap: {marginTop: 16},
  gapSmall: {marginTop: 6},
  page: {padding: 20, paddingBottom: 48},
  modal: {flex: 1, backgroundColor: C.bg},
  modalBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderColor: C.line,
    backgroundColor: C.surface,
  },
  card: {
    marginTop: 12,
    padding: 16,
    gap: 4,
    borderRadius: R.card,
    backgroundColor: C.surface,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: C.line,
  },
  cardTitle: {fontSize: 17, fontWeight: '600', color: C.ink},
  noteRow: {paddingVertical: 8},
  word: {fontSize: 16, lineHeight: 23, color: C.ink},
  track: {height: 6, borderRadius: 3, backgroundColor: C.accentSoft, marginTop: 8, overflow: 'hidden'},
  fill: {height: 6, borderRadius: 3, backgroundColor: C.accent},
  status: {padding: 14, gap: 10, backgroundColor: C.notice, borderRadius: R.card},
  statusText: {flexShrink: 1, fontSize: 14, lineHeight: 20, color: C.noticeInk},
  statusError: {fontSize: 14, lineHeight: 20, color: C.bad},
  btn: {backgroundColor: C.accent, borderRadius: R.pill, paddingHorizontal: 18, paddingVertical: 10, alignSelf: 'flex-start'},
  btnLight: {backgroundColor: C.accentSoft},
  btnText: {color: C.onAccent, fontWeight: '700', fontSize: 15},
  btnTextLight: {color: C.accent},
  pressed: {opacity: 0.6},
  // grouped rows (Profile, the class screen)
  group: {backgroundColor: C.surface, borderRadius: R.card, borderWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  option: {flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 14},
  optionLine: {borderTopWidth: StyleSheet.hairlineWidth, borderColor: C.line},
  optionText: {fontSize: 16, color: C.ink},
  optionOn: {color: C.accent, fontWeight: '700'},
  check: {fontSize: 17, color: C.accent, fontWeight: '700'},
  rowPressed: {backgroundColor: C.accentSoft},
});
