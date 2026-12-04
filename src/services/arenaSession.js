const KEY_PREFIX = 'apex-arena-session:';

function storageKey(roomId) {
  return `${KEY_PREFIX}${roomId}`;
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
