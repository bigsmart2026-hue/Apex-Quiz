import { beforeEach, describe, expect, it } from 'vitest';
import {
  clearArenaSession, getOrCreateGuestId, loadArenaSession, saveArenaSession,
} from './arenaSession';

describe('arenaSession', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('reuses a stable guest id across calls', () => {
    const first = getOrCreateGuestId();

    expect(first.length).toBeGreaterThanOrEqual(8);
    expect(getOrCreateGuestId()).toBe(first);
  });

  it('saves, loads, and clears a room session', () => {
    const session = {
      room: { id: 'room-1', pin: '123456' },
      participant: { id: 'player-1', role: 'player' },
      participant_token: 'participant-token',
      ws_ticket: 'ws-ticket',
    };

    saveArenaSession(session);

    expect(loadArenaSession('room-1')).toMatchObject({
      participantToken: 'participant-token',
      participant: { id: 'player-1' },
    });

    clearArenaSession('room-1');
    expect(loadArenaSession('room-1')).toBeNull();
  });

  it('ignores incomplete sessions', () => {
    saveArenaSession({ room: { id: 'room-2' } });

    expect(loadArenaSession('room-2')).toBeNull();
  });
});
