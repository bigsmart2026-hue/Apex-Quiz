import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  CalendarDays, Copy, FilePlus2, KeyRound, Library, Pencil, Plus, Radio, RefreshCw, Rocket, Swords, Trash2, TriangleAlert, Trophy,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import EmptyState from '../components/ui/EmptyState';
import {
  ArenaDashboardActions, ArenaDashboardCard, ArenaStatCard,
} from '../components/arena/ArenaDashboardCard';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage, createArenaQuiz, createArenaRoom, deleteArenaQuiz, duplicateArenaQuiz,
  listArenaQuizzes, listHostedArenaRooms, publishArenaQuiz,
} from '../services/backend/arenaService';
import { saveArenaSession } from '../services/arenaSession';

const STATUS = {
  draft: { label: 'Draft', variant: 'amber', accent: 'amber' },
  published: { label: 'Published', variant: 'emerald', accent: 'emerald' },
  archived: { label: 'Archived', variant: 'slate', accent: 'slate' },
};

const ROOM_STATUS = {
  lobby: { label: 'Lobby', variant: 'sky', accent: 'sky' },
  active: { label: 'Live', variant: 'emerald', accent: 'emerald' },
  ended: { label: 'Ended', variant: 'slate', accent: 'slate' },
  cancelled: { label: 'Cancelled', variant: 'rose', accent: 'rose' },
};

const FILTERS = [
  { id: '', label: 'All' },
  { id: 'draft', label: 'Drafts' },
  { id: 'published', label: 'Published' },
  { id: 'archived', label: 'Archived' },
];

function statusOf(quiz) {
  return STATUS[quiz.status] || STATUS.draft;
}

function venueLabel(quiz) {
  return quiz.subject || quiz.topic || 'Open format';
}

function formatDate(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  } catch {
    return '';
  }
}

export default function ArenaPage() {
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState([]);
  const [hostedRooms, setHostedRooms] = useState([]);
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [hostingId, setHostingId] = useState(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listArenaQuizzes({ limit: 50 });
      setQuizzes(result?.items || []);
    } catch (err) {
      setError(arenaErrorMessage(err));
      setQuizzes([]);
    }
    try {
      const hosted = await listHostedArenaRooms(12);
      setHostedRooms((hosted?.items || []).filter((room) => room.status === 'ended'));
    } catch {
      setHostedRooms([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const drafts = quizzes.filter((q) => q.status === 'draft');
  const published = quizzes.filter((q) => q.status === 'published');
  const visible = filter ? quizzes.filter((q) => q.status === filter) : quizzes;

  const handleCreateBlank = async () => {
    setCreating(true);
    try {
      const quiz = await createArenaQuiz({ title: 'Untitled Arena Quiz', questions: [] });
      navigate(`/arena/quiz/${quiz.id}`);
    } catch (err) {
      toast.error('Could not create quiz', arenaErrorMessage(err));
    } finally {
      setCreating(false);
    }
  };

  const handlePublish = async (quiz) => {
    setBusyId(quiz.id);
    try {
      await publishArenaQuiz(quiz.id);
      toast.success('Arena quiz published', `${quiz.title} is ready to host.`);
      await load();
    } catch (err) {
      toast.error('Publish failed', arenaErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleHost = async (quiz) => {
    setHostingId(quiz.id);
    try {
      const session = await createArenaRoom({ quiz_id: quiz.id });
      saveArenaSession(session);
      navigate(`/arena/room/${session.room.id}`);
    } catch (err) {
      toast.error('Could not open room', arenaErrorMessage(err));
    } finally {
      setHostingId(null);
    }
  };

  const handleDuplicate = async (quiz) => {
    setBusyId(quiz.id);
    try {
      const clone = await duplicateArenaQuiz(quiz.id);
      toast.success('Quiz duplicated', clone.title);
      navigate(`/arena/quiz/${clone.id}`);
    } catch (err) {
      toast.error('Duplicate failed', arenaErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (quiz) => {
    const verb = quiz.current_version_id ? 'Archive' : 'Delete';
    if (!window.confirm(`${verb} "${quiz.title}"?`)) return;
    setBusyId(quiz.id);
    try {
      await deleteArenaQuiz(quiz.id);
      toast.success(`${verb}d`, quiz.title);
      await load();
    } catch (err) {
      toast.error(`${verb} failed`, arenaErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="max-w-6xl mx-auto px-3 sm:px-6 py-6 sm:py-10 space-y-6">
        <motion.section
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="relative overflow-hidden rounded-3xl border-2 border-amber-300 bg-white p-5 shadow-[8px_8px_0_0_#fbbf24] dark:border-amber-400/40 dark:bg-slate-900 dark:shadow-[8px_8px_0_0_rgba(245,158,11,0.35)] sm:p-8"
        >
          <div className="pointer-events-none absolute inset-y-0 left-0 w-1.5 bg-amber-400" />
          <div className="pointer-events-none absolute -right-10 -top-12 h-40 w-40 rounded-full border-[14px] border-amber-400/30" />
          <div className="pointer-events-none absolute -bottom-8 right-24 h-20 w-20 rotate-12 border-2 border-amber-400/30 dark:border-white/10" />
          <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-caption text-amber-700 dark:text-amber-300">
                <Swords className="w-4 h-4" />
                Apex Arena
              </div>
              <h1 className="text-3xl sm:text-4xl text-slate-900 dark:text-white">
                Build the next battle
              </h1>
              <p className="max-w-xl text-sm sm:text-base text-slate-600 dark:text-slate-300">
                Prepare quiz sets, publish a version, then open a room and invite players
                with a six-digit PIN.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
              <Button
                variant="outline"
                icon={<KeyRound className="w-4 h-4" />}
                onClick={() => navigate('/arena/join')}
                className="w-full sm:w-auto"
              >
                Join with PIN
              </Button>
              <Button
                variant="outline"
                icon={<CalendarDays className="w-4 h-4" />}
                onClick={() => navigate('/arena/events')}
                className="w-full sm:w-auto"
              >
                Event Arena
              </Button>
              <Button
                variant="outline"
                icon={<RefreshCw className="w-4 h-4" />}
                onClick={load}
                loading={loading}
                className="w-full sm:w-auto"
              >
                Refresh
              </Button>
              <Button
                variant="secondary"
                icon={<FilePlus2 className="w-4 h-4" />}
                onClick={handleCreateBlank}
                loading={creating}
                className="w-full sm:w-auto"
              >
                Blank quiz
              </Button>
              <Button
                icon={<Plus className="w-4 h-4" />}
                onClick={() => navigate('/arena/create')}
                className="w-full sm:w-auto"
              >
                Generate with AI
              </Button>
            </div>
          </div>
        </motion.section>

        <section className="grid grid-cols-3 gap-2 sm:gap-3">
          {[
            { label: 'Drafts in progress', value: drafts.length, icon: Pencil, accent: 'amber' },
            { label: 'Published sets', value: published.length, icon: Rocket, accent: 'emerald' },
            { label: 'Total quizzes', value: quizzes.length, icon: Library, accent: 'sky' },
          ].map(({ label, value, icon, accent }) => (
            <ArenaStatCard
              key={label}
              icon={icon}
              label={label}
              value={value}
              accent={accent}
            />
          ))}
        </section>

        {hostedRooms.length > 0 && (
          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <Trophy className="h-4 w-4 text-amber-600 dark:text-amber-300" />
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Recent battles</h2>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {hostedRooms.map((room) => {
                const status = ROOM_STATUS[room.status] || ROOM_STATUS.ended;
                return (
                  <ArenaDashboardCard key={room.id} accent={status.accent}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                          {room.title}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                          PIN {room.pin} · {room.players_count} players · {room.total_questions} questions
                        </p>
                      </div>
                      <Badge variant={status.variant}>{status.label}</Badge>
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {formatDate(room.ended_at || room.created_at)}
                    </p>
                    <ArenaDashboardActions>
                      <Button
                        size="sm"
                        variant="outline"
                        icon={<Trophy className="h-3.5 w-3.5" />}
                        onClick={() => navigate(`/arena/results/${room.id}`)}
                        className="w-full sm:w-auto"
                      >
                        View results
                      </Button>
                    </ArenaDashboardActions>
                  </ArenaDashboardCard>
                );
              })}
            </div>
          </section>
        )}

        <section className="flex flex-wrap items-center gap-2">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setFilter(item.id)}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                filter === item.id
                  ? 'bg-amber-500 text-white shadow-sm'
                  : 'bg-white/70 text-slate-600 hover:text-amber-700 dark:bg-slate-800/70 dark:text-slate-300 dark:hover:text-amber-300'
              }`}
            >
              {item.label}
            </button>
          ))}
        </section>

        {error && (
          <Card className="flex items-start gap-3 border-rose-200 bg-rose-50/80 p-4 dark:border-rose-900/50 dark:bg-rose-950/20">
            <TriangleAlert className="mt-0.5 w-5 h-5 flex-shrink-0 text-rose-500" />
            <div>
              <p className="text-sm font-semibold text-rose-700 dark:text-rose-300">
                Arena is unavailable
              </p>
              <p className="text-sm text-rose-600/90 dark:text-rose-300/80">{error}</p>
            </div>
          </Card>
        )}

        {loading ? (
          <div className="grid gap-3 sm:grid-cols-2">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="h-44 animate-pulse rounded-2xl bg-slate-200/60 dark:bg-slate-800/60" />
            ))}
          </div>
        ) : visible.length === 0 && !error ? (
          <Card className="p-2">
            <EmptyState
              icon={<Swords className="w-7 h-7" />}
              title="No Arena quizzes here yet"
              description="Generate a set from a topic or upload a PDF, then shape it into a battle-ready quiz."
              action={
                <Button icon={<Plus className="w-4 h-4" />} onClick={() => navigate('/arena/create')}>
                  Create your first Arena quiz
                </Button>
              }
            />
          </Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {visible.map((quiz) => {
              const status = statusOf(quiz);
              const busy = busyId === quiz.id;
              return (
                <motion.div key={quiz.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
                  <ArenaDashboardCard accent={status.accent}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <Link
                          to={`/arena/quiz/${quiz.id}`}
                          className="block truncate text-lg font-semibold text-slate-900 hover:text-amber-600 dark:text-white dark:hover:text-amber-300"
                        >
                          {quiz.title}
                        </Link>
                        <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
                          {venueLabel(quiz)}
                        </p>
                      </div>
                      <Badge variant={status.variant}>{status.label}</Badge>
                    </div>

                    <div className="flex flex-wrap gap-2 text-xs text-slate-600 dark:text-slate-300">
                      <span className="rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                        {quiz.draft_question_count || quiz.published_question_count || 0} questions
                      </span>
                      <span className="rounded-lg bg-slate-100 px-2 py-1 capitalize dark:bg-slate-700/60">
                        {quiz.source_type}
                      </span>
                      {quiz.current_version_number && (
                        <span className="rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                          v{quiz.current_version_number}
                        </span>
                      )}
                      <span className="rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                        Updated {formatDate(quiz.updated_at)}
                      </span>
                    </div>

                    <ArenaDashboardActions>
                      {quiz.current_version_id && (
                        <Button
                          size="sm"
                          icon={<Radio className="w-3.5 h-3.5" />}
                          onClick={() => handleHost(quiz)}
                          loading={hostingId === quiz.id}
                          disabled={Boolean(hostingId) || busy}
                        >
                          Host live
                        </Button>
                      )}
                      <Button size="sm" variant="outline" icon={<Pencil className="w-3.5 h-3.5" />} onClick={() => navigate(`/arena/quiz/${quiz.id}`)}>
                        Edit
                      </Button>
                      {quiz.draft_version_id && quiz.draft_question_count > 0 && (
                        <Button size="sm" icon={<Rocket className="w-3.5 h-3.5" />} onClick={() => handlePublish(quiz)} loading={busy}>
                          Publish
                        </Button>
                      )}
                      <Button size="sm" variant="ghost" icon={<Copy className="w-3.5 h-3.5" />} onClick={() => handleDuplicate(quiz)} disabled={busy}>
                        Duplicate
                      </Button>
                      <Button size="sm" variant="ghost" icon={<Trash2 className="w-3.5 h-3.5" />} onClick={() => handleDelete(quiz)} disabled={busy}>
                        {quiz.current_version_id ? 'Archive' : 'Delete'}
                      </Button>
                    </ArenaDashboardActions>
                  </ArenaDashboardCard>
                </motion.div>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
