import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ArenaResultsPage from './ArenaResultsPage';

vi.mock('../components/Navbar', () => ({
  default: () => <nav>Navigation</nav>,
}));

const getHostedArenaRoomResults = vi.fn();
const rematchArenaRoom = vi.fn();

vi.mock('../services/backend/arenaService', () => ({
  getHostedArenaRoomResults: (...args) => getHostedArenaRoomResults(...args),
  rematchArenaRoom: (...args) => rematchArenaRoom(...args),
  arenaErrorMessage: (error) => error.message,
}));

const results = {
  room_id: 'room-1',
  pin: '123456',
  title: 'Friday Night Battle',
  status: 'ended',
  version_number: 2,
  total_questions: 2,
  started_at: '2026-12-04T10:00:00Z',
  ended_at: '2026-12-04T10:05:00Z',
  standings: [
    {
      participant_id: 'player-1',
      display_name: 'Ada',
      nickname: 'Odogwu',
      rank: 1,
      score: 240,
      answered_count: 2,
      correct_count: 2,
      total_time_ms: 6200,
    },
  ],
  questions: [],
  my_answers: [],
  my_rank: null,
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/arena/results/room-1']}>
      <Routes>
        <Route path="/arena/results/:roomId" element={<ArenaResultsPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('ArenaResultsPage', () => {
  beforeEach(() => {
    getHostedArenaRoomResults.mockReset();
    rematchArenaRoom.mockReset();
  });

  it('renders final standings with the saved Naija nickname', async () => {
    getHostedArenaRoomResults.mockResolvedValue(results);

    renderPage();

    expect(await screen.findByText('Friday Night Battle')).toBeInTheDocument();
    expect(screen.getByText('Ada')).toBeInTheDocument();
    expect(screen.getByText('Odogwu')).toBeInTheDocument();
    expect(screen.getByText('1 finalists')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /share/i })).toBeInTheDocument();
    expect(getHostedArenaRoomResults).toHaveBeenCalledWith('room-1');
  });

  it('shows a recoverable error when results cannot be loaded', async () => {
    getHostedArenaRoomResults.mockRejectedValue(new Error('Room not found'));

    renderPage();

    expect(await screen.findByText('Results unavailable')).toBeInTheDocument();
    expect(screen.getByText('Room not found')).toBeInTheDocument();
  });
});
