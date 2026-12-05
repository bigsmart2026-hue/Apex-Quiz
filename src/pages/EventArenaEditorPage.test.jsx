import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import EventArenaEditorPage from './EventArenaEditorPage';

vi.mock('../components/Navbar', () => ({
  default: () => <nav>Navigation</nav>,
}));

vi.mock('../store/useToastStore', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('../store/useSubscriptionStore', () => ({
  useSubscriptionStore: (selector) => selector({ tier: 'free' }),
}));

const listArenaQuizzes = vi.fn();
const createArenaEvent = vi.fn();
const getArenaEvent = vi.fn();
const updateArenaEvent = vi.fn();
const publishArenaEvent = vi.fn();

vi.mock('../services/backend/arenaService', () => ({
  listArenaQuizzes: (...args) => listArenaQuizzes(...args),
  createArenaEvent: (...args) => createArenaEvent(...args),
  getArenaEvent: (...args) => getArenaEvent(...args),
  updateArenaEvent: (...args) => updateArenaEvent(...args),
  publishArenaEvent: (...args) => publishArenaEvent(...args),
  arenaErrorMessage: (error) => error.message,
}));

const saveArenaSession = vi.fn();

vi.mock('../services/arenaSession', () => ({
  saveArenaSession: (...args) => saveArenaSession(...args),
}));

const quiz = {
  id: 'quiz-1',
  title: 'Science Set',
  status: 'published',
  current_version_id: 'version-1',
  draft_question_count: 10,
};

function renderPage(path = '/arena/events/new') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/arena/events/new" element={<EventArenaEditorPage />} />
        <Route path="/arena/events/:eventId" element={<div>Edit page</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

function renderEditPage(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/arena/events/:eventId" element={<EventArenaEditorPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('EventArenaEditorPage', () => {
  beforeEach(() => {
    listArenaQuizzes.mockReset();
    createArenaEvent.mockReset();
    getArenaEvent.mockReset();
    updateArenaEvent.mockReset();
    publishArenaEvent.mockReset();
    saveArenaSession.mockReset();
  });

  it('creates a draft event with the selected quiz and free-tier limits', async () => {
    listArenaQuizzes.mockResolvedValue({ items: [quiz], total: 1 });
    createArenaEvent.mockImplementation(async (payload) => ({
      id: 'event-9',
      ...payload,
      status: 'draft',
      quiz_id: payload.quiz_id,
      settings: payload.settings,
    }));

    renderPage();

    const titleInput = await screen.findByLabelText('Title');
    await userEvent.type(titleInput, 'Campus Championship');
    await userEvent.click(screen.getByRole('button', { name: /^save draft$/i }));

    await waitFor(() => expect(createArenaEvent).toHaveBeenCalledTimes(1));
    const payload = createArenaEvent.mock.calls[0][0];
    expect(payload.title).toBe('Campus Championship');
    expect(payload.quiz_id).toBe('quiz-1');
    expect(payload.access_mode).toBe('public');
    expect(payload.display_mode).toBe('full');
    expect(payload.settings.question_count).toBe(20);
    expect(payload.settings.max_players).toBe(100);
    expect(await screen.findByText('Edit page')).toBeInTheDocument();
  });

  it('blocks saving when the event has no title', async () => {
    listArenaQuizzes.mockResolvedValue({ items: [quiz], total: 1 });

    renderPage();

    await screen.findByLabelText('Title');
    await userEvent.click(screen.getByRole('button', { name: /^save draft$/i }));

    expect(await screen.findByText('Give the event a title.')).toBeInTheDocument();
    expect(createArenaEvent).not.toHaveBeenCalled();
  });

  it('loads an existing event for editing', async () => {
    listArenaQuizzes.mockResolvedValue({ items: [quiz], total: 1 });
    getArenaEvent.mockResolvedValue({
      id: 'event-3',
      title: 'Existing Event',
      description: 'Already configured',
      category: 'Math',
      status: 'draft',
      access_mode: 'private',
      display_mode: 'big_screen',
      quiz_id: 'quiz-1',
      settings: {
        question_timer_seconds: 30,
        auto_advance: true,
        reveal_pause_seconds: 5,
        allow_late_join: false,
        late_join_cutoff_pct: 40,
        time_multiplier_pct: 25,
        question_count: 8,
        max_players: 80,
        answering_mode: 'together',
      },
      invite_code: 'ABC12345',
      updated_at: '2026-12-04T10:00:00Z',
    });

    renderEditPage('/arena/events/event-3');

    expect(await screen.findByDisplayValue('Existing Event')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Already configured')).toBeInTheDocument();
    expect(screen.getByText('ABC12345')).toBeInTheDocument();
    expect(screen.getByDisplayValue('8')).toBeInTheDocument();
    expect(screen.getByDisplayValue('80')).toBeInTheDocument();
  });
});
