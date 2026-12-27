const MAX_HISTORY = 10;
const MAX_TURN_CHARS = 2000;

/** Turns already shown, as API history (greeting excluded). */
export function toHistory(messages) {
  return messages
    .slice(1)
    .filter((m) => !m.error)
    .map((m) => ({ role: m.role, content: m.text.slice(0, MAX_TURN_CHARS) }))
    .slice(-MAX_HISTORY);
}

