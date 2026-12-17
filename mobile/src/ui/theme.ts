// The app's look: one warm, gentle palette for every screen (chats, courses, profile, lessons).
export const C = {
  bg: '#FBF7F2', // screens (cream)
  surface: '#FFFFFF', // cards, rows, the tab bar
  wallpaper: '#F3EBE0', // behind a chat's bubbles
  ink: '#3A2E28', // text (warm dark brown)
  muted: '#8A7B71', // secondary text
  line: '#EADFD3', // separators and borders
  accent: '#C4673F', // terracotta: buttons, links, the active tab
  accentSoft: '#F7E4D9', // the active tab's pill, soft buttons
  onAccent: '#FFFFFF',
  userBubble: '#FADCC8', // the learner's messages
  botBubble: '#FFFFFF', // iBeto's messages
  notice: '#FFF1D6', // notices (experimental chat, status)
  noticeInk: '#7A5520',
  ok: '#3F7D4E',
  okSoft: '#E6F2E6',
  bad: '#B3261E',
  badSoft: '#FBE9E7',
};

/** A course's avatar colour, by course id; an unknown course gets one from the list by its id. */
const AVATARS: Record<string, string> = {de: '#D98E4A', fr: '#7C9CC4', ja: '#D47C7A'};
const MORE = ['#8FB08A', '#B58DB8', '#C9A55A', '#6FA8A3'];
export function avatarColor(id: string): string {
  return AVATARS[id] ?? MORE[[...id].reduce((n, ch) => n + ch.charCodeAt(0), 0) % MORE.length];
}

export const R = {card: 16, pill: 999, bubble: 18};
