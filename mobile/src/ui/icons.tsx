// Small icons drawn with Views (no icon font or native module): chats, courses, profile, send, the robot.
import React from 'react';
import {StyleSheet, View} from 'react-native';

import ROBOT from './robot.json';

type P = {color: string; size?: number};

export function ChatsIcon({color, size = 24}: P) {
  const w = 2;
  return (
    <View style={[s.center, {width: size, height: size}]}>
      <View style={{width: size * 0.86, height: size * 0.66, borderWidth: w, borderColor: color, borderRadius: size * 0.3}} />
      <View
        style={{
          ...s.abs,
          left: size * 0.14,
          bottom: size * 0.07,
          width: size * 0.24,
          height: size * 0.24,
          borderLeftWidth: w,
          borderBottomWidth: w,
          borderColor: color,
          borderBottomLeftRadius: size * 0.08,
          transform: [{skewY: '-20deg'}],
        }}
      />
    </View>
  );
}

export function CoursesIcon({color, size = 24}: P) {
  const w = 2;
  const page = {width: size * 0.4, height: size * 0.66, borderWidth: w, borderColor: color};
  return (
    <View style={[s.center, s.rowDir, {width: size, height: size}]}>
      <View style={[page, {borderTopLeftRadius: size * 0.16, borderBottomLeftRadius: size * 0.06, marginRight: -w / 2}]} />
      <View style={[page, {borderTopRightRadius: size * 0.16, borderBottomRightRadius: size * 0.06}]} />
    </View>
  );
}

export function ProfileIcon({color, size = 24}: P) {
  const w = 2;
  return (
    <View style={[s.bottom, {width: size, height: size}]}>
      <View style={{width: size * 0.4, height: size * 0.4, borderRadius: size, borderWidth: w, borderColor: color}} />
      <View
        style={{
          marginTop: size * 0.05,
          width: size * 0.74,
          height: size * 0.34,
          borderWidth: w,
          borderColor: color,
          borderTopLeftRadius: size * 0.4,
          borderTopRightRadius: size * 0.4,
          borderBottomLeftRadius: size * 0.06,
          borderBottomRightRadius: size * 0.06,
        }}
      />
    </View>
  );
}

const s = StyleSheet.create({
  center: {justifyContent: 'center', alignItems: 'center'},
  rowDir: {flexDirection: 'row'},
  bottom: {alignItems: 'center', justifyContent: 'flex-end'},
  abs: {position: 'absolute'},
  tri: {width: 0, height: 0, borderTopColor: 'transparent', borderBottomColor: 'transparent'},
});

/** A paper plane pointing right: a triangle with a notch cut in its tail (the notch takes the button colour). */
export function SendIcon({color, under, size = 18}: P & {under: string}) {
  const h = size / 2;
  return (
    <View style={{width: size, height: size, marginLeft: size * 0.12}}>
      <View style={[s.tri, {borderTopWidth: h, borderBottomWidth: h, borderLeftWidth: size, borderLeftColor: color}]} />
      <View
        style={[
          s.tri,
          s.abs,
          {top: h * 0.35, left: 0, borderTopWidth: h * 0.65, borderBottomWidth: h * 0.65, borderLeftWidth: size * 0.4, borderLeftColor: under},
        ]}
      />
    </View>
  );
}

/** The pixel robot (ui/robot.json; also the app icon, scripts/make_app_icon.py): `variant` (a course id) gives it
 * that course's flag on the antenna; without one it has the plain antenna ball. Each row's runs of one colour are one
 * View each. */
export function RobotIcon({variant, size = 24}: {variant?: string; size?: number}) {
  const flag = (ROBOT.variants as Record<string, string[]>)[variant ?? ''];
  const rows = flag ? [...flag, ...ROBOT.base.slice(flag.length)] : ROBOT.base;
  const palette = ROBOT.palette as Record<string, string>;
  const cell = size / Math.max(rows.length, rows[0].length);
  const runs: {x: number; y: number; n: number; ch: string}[] = [];
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length; ) {
      let n = 1;
      while (row[x + n] === row[x]) {
        n++;
      }
      if (palette[row[x]]) {
        runs.push({x, y, n, ch: row[x]});
      }
      x += n;
    }
  });
  const top = (size - cell * rows.length) / 2;
  const left = (size - cell * rows[0].length) / 2;
  return (
    <View style={{width: size, height: size}}>
      {runs.map(r => (
        <View
          key={`${r.x}-${r.y}`}
          style={[
            s.abs,
            {left: left + r.x * cell, top: top + r.y * cell, width: r.n * cell + 0.5, height: cell + 0.5},
            {backgroundColor: palette[r.ch]},
          ]}
        />
      ))}
    </View>
  );
}

/** The robot's own background colour (the app icon's). */
export const ROBOT_BG = ROBOT.background;
