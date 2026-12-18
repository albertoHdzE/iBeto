// Every course in the registry has a phone voice for its word cards (src/audio.ts speakWord): the English preview
// shipped without one and its Listen button was silent on the device (2026-12-18).
import {NativeModules} from 'react-native';

import {TARGETS} from '../src/courses';
import {speakWord} from '../src/audio';

test('speakWord reaches the phone voice for every registered course', async () => {
  const speak = jest.fn(async () => true);
  NativeModules.IBetoAudio = {speak, play: jest.fn(), stop: jest.fn()};
  expect(TARGETS.length).toBeGreaterThanOrEqual(4);
  for (const t of TARGETS) {
    expect(await speakWord('meet (v)', t)).toBe(true);
  }
  expect(speak).toHaveBeenCalledTimes(TARGETS.length);
  expect(speak).toHaveBeenCalledWith('meet', 'en-US');
  delete NativeModules.IBetoAudio;
});
