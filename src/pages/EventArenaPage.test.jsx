import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import EventArenaPage from './EventArenaPage';

vi.mock('../components/Navbar', () => ({
  default: () => <nav>Navigation</nav>,
}));

vi.mock('../store/useToastStore', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

const listArenaEvents = vi.fn();
const publishArenaEvent = vi.fn();
const deleteArenaEvent = vi.fn();

vi.mock('../services/backend/arenaService', () => ({
  listArenaEvents: (...args) => listArenaEvents(...args),
  publishArenaEvent: (...args) => publishArenaEvent(...args),
  deleteArenaEvent: (...args) => deleteArenaEvent(...args),
  arenaErrorMessage: (error) => error.message,
}));

const saveArenaSession = vi.fn();
const loadArenaSession = vi.fn();

vi.mock('../services/arenaSession', () => ({
  saveArenaSession: (...args) => saveArenaSession(...args),
  loadArenaSession: (...args) => loadArenaSession(...args),
}));

const lobbyEvent = {
  id: 'event-1',
  title: 'Campus Championship',
  description: 'The big one',
  category: 'Science',
  status: 'lobby',
  access_mode: 'private',
  display_mode: 'full',
  quiz_id: 'quiz-1',
  quiz_title: 'Science Set',
  question_count: 10,
  room_id: 'room-1',
  pin: '654321',
  join_path: '/arena/join?pin=654321&event=event-1&code=ABC123',
  participant_count: 42,
  created_at: '2026-12-04T10:00:00Z',
  updated_at: '2026-12-04T10:05:00Z',
};

const draftEvent = {
  ...lobbyEvent,
  id: 'event-2',
  title: 'Friday Draft',
  status: 'draft',
  room_id: null,
  pin: null,
  join_path: null,
  participant_count: 0,
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/arena/events']}>
      <Routes>
        <Route path="/arena/events" element={<EventArenaPage />} />
        <Route path="/arena/events/new" element={<div>New event page</div>} />
        <Route path="/arena/room/:roomId" element={<div>Room page</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('EventArenaPage', () => {
  beforeEach(() => {
    listArenaEvents.mockReset();
    publishArenaEvent.mockReset();
    deleteArenaEvent.mockReset();
    saveArenaSession.mockReset();
    loadArenaSession.mockReset();
  });

  it('lists events with status, PIN, and participant count', async () => {
    listArenaEvents.mockResolvedValue({ items: [lobbyEvent], total: 1 });

    renderPage();

    expect(await screen.findByText('Campus Championship')).toBeInTheDocument();
    expect(screen.getByText('Lobby open')).toBeInTheDocument();
    expect(screen.getByText('PIN 654321')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /open room/i })).toBeInTheDocument();
  });

  it('publishes a draft event and opens the saved room session', async () => {
    listArenaEvents.mockResolvedValue({ items: [draftEvent], total: 1 });
    const session = {
      room: { id: 'room-9', pin: '111111' },
      participant: { id: 'host-1', role: 'host' },
      participant_token: 'host-token',
      ws_ticket: 'ws-ticket',
    };
    publishArenaEvent.mockResolvedValue({
      event: { ...draftEvent, status: 'lobby', room_id: 'room-9' },
      session,
    });

    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: /^publish$/i }));

    await waitFor(() => expect(publishArenaEvent).toHaveBeenCalledWith('event-2'));
    expect(saveArenaSession).toHaveBeenCalledWith(session);
    expect(await screen.findByText('Room page')).toBeInTheDocument();
  });

  it('opens a QR modal with the join link', async () => {
    listArenaEvents.mockResolvedValue({ items: [lobbyEvent], total: 1 });

    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: /^qr$/i }));

    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(
      screen.getByText(`${window.location.origin}${lobbyEvent.join_path}`),
    ).toBeInTheDocument();
  });

  it('copies the absolute join link for a live event', async () => {
    listArenaEvents.mockResolvedValue({ items: [lobbyEvent], total: 1 });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    });

    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: /copy link/i }));

    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    expect(writeText.mock.calls[0][0]).toContain('/arena/join?pin=654321');
    expect(writeText.mock.calls[0][0]).toContain('code=ABC123');
  });
});
