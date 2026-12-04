import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import SharedResultPage from './SharedResultPage';
import { encodeSharePayload } from '../utils/shareResult';

vi.mock('../components/Navbar', () => ({
  default: () => <nav>Navigation</nav>,
}));

function renderShare(payload) {
  const encoded = payload === null ? 'invalid' : encodeSharePayload(payload);
  return render(
    <MemoryRouter initialEntries={[`/share/${encoded}`]}>
      <Routes>
        <Route path="/share/:payload" element={<SharedResultPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('SharedResultPage', () => {
  it('renders a shared quiz result', () => {
    renderShare({
      kind: 'quiz',
      title: 'Naija Trivia',
      subtitle: 'Daily Challenge',
      score: 8,
      total: 10,
      accuracy: 80,
      nickname: 'Odogwu',
      timeTakenMs: 42000,
    });

    expect(screen.getByText('Shared result')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /save card/i })).toBeInTheDocument();
    expect(screen.getByAltText('Apex Quiz logo')).toBeInTheDocument();
    expect(screen.getByText('Naija Trivia')).toBeInTheDocument();
    expect(screen.getByLabelText('8 of 10 correct')).toBeInTheDocument();
    expect(screen.getByLabelText('80% accuracy')).toBeInTheDocument();
    expect(screen.getByText('Odogwu')).toBeInTheDocument();
  });

  it('renders shared Arena standings', () => {
    renderShare({
      kind: 'arena',
      title: 'Friday Night Battle',
      subtitle: '2 questions · PIN 123456',
      score: 240,
      total: 2,
      accuracy: 100,
      nickname: 'Jagaban',
      playerCount: 2,
      standings: [
        { display_name: 'Ada', nickname: 'Jagaban', score: 240, rank: 1 },
        { display_name: 'Bola', nickname: 'Area Father', score: 180, rank: 2 },
      ],
    });

    expect(screen.getByAltText('Apex Quiz logo')).toBeInTheDocument();
    expect(screen.getByText('Friday Night Battle')).toBeInTheDocument();
    expect(screen.getByText('Final standings')).toBeInTheDocument();
    expect(screen.getAllByText('Ada')).toHaveLength(2);
    expect(screen.getByText('Bola')).toBeInTheDocument();
    expect(screen.getByText('Champion\'s Naija name: Jagaban')).toBeInTheDocument();
  });

  it('shows a fallback for invalid links', () => {
    renderShare(null);
    expect(screen.getByText('This result link is invalid')).toBeInTheDocument();
  });
});
