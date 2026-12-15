// Course recordings shipped with the app (mobile/assets/audio, file names from the pack's `audio` table), played
// by the native players: ios/IBeto/IBetoAudio.m (AVAudioPlayer), android/.../AudioModule.kt (MediaPlayer).
import {NativeModules} from 'react-native';

type Player = {play(file: string): Promise<boolean>; stop(): Promise<void>};

const player = (): Player | null => (NativeModules.IBetoAudio as Player | undefined) ?? null;

/** Can this build play the recordings? (false in tests and in a build without the native module) */
export const canPlay = (): boolean => player() !== null;

/** Play `file` (e.g. "fr/l03_ex03.m4a") from the app; resolves true when it played to the end, false when it was
 * stopped or another recording started. Rejects if the file is not in the app. */
export async function playRecording(file: string): Promise<boolean> {
  const p = player();
  if (!p) {
    throw new Error('this build cannot play recordings');
  }
  return p.play(file);
}

export async function stopRecording(): Promise<void> {
  await player()?.stop();
}
