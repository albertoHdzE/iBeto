// The bottom bar: Chats (one per course language), Courses (every course and its material), Profile (reply
// language, AI model, packs, credits). Hidden while a chat is open, as in common messaging apps.
import React from 'react';
import {Pressable, StyleSheet, Text, View} from 'react-native';

import {ChatsIcon, CoursesIcon, ProfileIcon} from './icons';
import {C, R} from './theme';

export type Tab = 'chats' | 'courses' | 'profile';

const TABS: {id: Tab; label: string; Icon: typeof ChatsIcon}[] = [
  {id: 'chats', label: 'Chats', Icon: ChatsIcon},
  {id: 'courses', label: 'Courses', Icon: CoursesIcon},
  {id: 'profile', label: 'Profile', Icon: ProfileIcon},
];

export function TabBar({tab, onTab}: {tab: Tab; onTab: (t: Tab) => void}) {
  return (
    <View style={s.wrap}>
      <View style={s.bar} accessibilityRole="tablist">
        {TABS.map(({id, label, Icon}) => {
          const on = id === tab;
          return (
            <Pressable
              key={id}
              testID={`tab-${id}`}
              accessibilityRole="tab"
              accessibilityLabel={label}
              accessibilityState={{selected: on}}
              style={[s.item, on && s.itemOn]}
              onPress={() => onTab(id)}>
              <Icon color={on ? C.accent : C.muted} />
              <Text style={[s.label, on && s.labelOn]}>{label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: {paddingHorizontal: 16, paddingTop: 6, paddingBottom: 6, backgroundColor: 'transparent'},
  bar: {
    flexDirection: 'row',
    backgroundColor: C.surface,
    borderRadius: R.pill,
    padding: 6,
    shadowColor: '#5a3b2a',
    shadowOpacity: 0.12,
    shadowRadius: 12,
    shadowOffset: {width: 0, height: 4},
    elevation: 6,
  },
  item: {flex: 1, alignItems: 'center', paddingVertical: 6, borderRadius: R.pill, gap: 2},
  itemOn: {backgroundColor: C.accentSoft},
  label: {fontSize: 12, color: C.muted, fontWeight: '500'},
  labelOn: {color: C.accent, fontWeight: '700'},
});
