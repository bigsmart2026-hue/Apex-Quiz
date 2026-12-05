const KEY_PREFIX = 'apex-arena-session:';
const GUEST_KEY = 'apex-arena-guest-id';

function storageKey(roomId) {
  return `${KEY_PREFIX}${roomId}`;
}

/**
 * Stable anonymous identity for guests so an event entry can be reclaimed
 * after a refresh or reconnect. Never sent to other participants.
 */
export function getOrCreateGuestId() {
  try {
    const existing = localStorage.getItem(GUEST_KEY);
    if (existing && existing.length >= 8) return existing;
    const generated = (
      globalThis.crypto?.randomUUID?.()
      || `guest${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`
    ).replace(/[^a-zA-Z0-9]/g, '').slice(0, 32);
    localStorage.setItem(GUEST_KEY, generated);
    return generated;
  } catch {
    return `guest${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  }
}

export function saveArenaSession(session) {
  if (!session?.room?.id || !session?.participant_token) return;
  try {
    localStorage.setItem(
      storageKey(session.room.id),
      JSON.stringify({
        room: session.room,
        participant: session.participant,
        participantToken: session.participant_token,
        wsTicket: session.ws_ticket,
        savedAt: Date.now(),
      }),
    );
  } catch {
    // Storage can be unavailable in private mode; the room still works for
    // the current tab until it is refreshed.
  }
}

export function loadArenaSession(roomId) {
  if (!roomId) return null;
  try {
    const raw = localStorage.getItem(storageKey(roomId));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed?.participantToken || !parsed?.participant?.id) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function clearArenaSession(roomId) {
  if (!roomId) return;
  try {
    localStorage.removeItem(storageKey(roomId));
  } catch {
    // ignore
  }
}
