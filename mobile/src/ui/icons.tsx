// Small icons drawn with Views (no icon font or native module): chats, courses, profile, send.
import React from 'react';
import {StyleSheet, View} from 'react-native';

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
