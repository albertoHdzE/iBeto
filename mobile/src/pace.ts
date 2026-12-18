// Beto's timing: its own (code-written) messages appear one at a time, each after a short "writing…" pause, as a
// person texting would — not all at once like a machine, not slow like a turtle. The model's replies are not paced
// (they are written live, word by word). The owner of the pause length and of the reveal order.
import type {ChatMessage} from './llm';

/** Milliseconds: a pause grows with the message (about a fast typist's glance-and-send), within [min, max]. */
export const PACE = {min: 600, max: 1600, base: 450, perChar: 6};

export function paceMs(text: string): number {
  return Math.min(PACE.max, Math.max(PACE.min, Math.round(PACE.base + PACE.perChar * [...text].length)));
}

/** Is it one of Beto's own messages (paced), rather than the learner's or the model's (shown at once)? */
export const paced = (m: ChatMessage) => m.role === 'assistant' && !!m.code;

const sleep = (ms: number) => new Promise<void>(r => setTimeout(r, ms));

/** Show `messages` in order: each of Beto's own after `writing(true)` and its pause, the rest at once; `writing(false)`
 * at the end. Stops (showing nothing more) once `live()` is false; `hurry()` true skips the remaining pauses. */
export async function reveal(messages: ChatMessage[], show: (m: ChatMessage, i: number) => void,
  writing: (on: boolean) => void, live: () => boolean, hurry: () => boolean = () => false,
  wait: (ms: number) => Promise<void> = sleep): Promise<void> {
  try {
    for (const [i, m] of messages.entries()) {
      if (paced(m) && !hurry()) {
        writing(true);
        await wait(paceMs(m.content));
      }
      if (!live()) {
        return;
      }
      show(m, i);
    }
  } finally {
    writing(false);
  }
}
