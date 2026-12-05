import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  CalendarDays, Copy, KeyRound, Pencil, Plus, QrCode, Radio, RefreshCw, Rocket,
  Trash2, TriangleAlert, Trophy, Users,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import EmptyState from '../components/ui/EmptyState';
import JoinQrModal from '../components/arena/JoinQrModal';
import {
  ArenaDashboardActions, ArenaDashboardCard, ArenaStatCard,
} from '../components/arena/ArenaDashboardCard';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage, deleteArenaEvent, listArenaEvents, publishArenaEvent,
} from '../services/backend/arenaService';
import { loadArenaSession, saveArenaSession } from '../services/arenaSession';

const STATUS = {
  draft: { label: 'Draft', variant: 'amber', accent: 'amber' },
  published: { label: 'Published', variant: 'emerald', accent: 'emerald' },
  lobby: { label: 'Lobby open', variant: 'sky', accent: 'sky' },
  live: { label: 'Live', variant: 'emerald', accent: 'emerald' },
  paused: { label: 'Paused', variant: 'amber', accent: 'amber' },
  ended: { label: 'Ended', variant: 'slate', accent: 'slate' },
  cancelled: { label: 'Cancelled', variant: 'rose', accent: 'rose' },
};

const ACTIVE_STATUSES = new Set(['lobby', 'live', 'paused']);

function statusOf(event) {
  return STATUS[event.status] || STATUS.draft;
}

function formatDate(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  } catch {
    return '';
  }
}

function joinUrl(event) {
  if (!event?.join_path) return '';
  return `${window.location.origin}${event.join_path}`;
}

function inviteCodeOf(event) {
  if (!event?.join_path) return null;
  try {
    return new URL(event.join_path, window.location.origin).searchParams.get('code');
  } catch {
    return null;
  }
}

export default function EventArenaPage() {
  const navigate = useNavigate();
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [copiedId, setCopiedId] = useState(null);
  const [qrEvent, setQrEvent] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listArenaEvents({ limit: 50 });
      setEvents(result?.items || []);
    } catch (err) {
      setError(arenaErrorMessage(err));
      setEvents([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const activeCount = events.filter((item) => ACTIVE_STATUSES.has(item.status)).length;
  const endedCount = events.filter((item) => item.status === 'ended').length;

  const handlePublish = async (event) => {
    setBusyId(event.id);
    try {
      const result = await publishArenaEvent(event.id);
      if (result?.session) {
        saveArenaSession(result.session);
        toast.success('Event room is open', `PIN ${result.session.room.pin}`);
        navigate(`/arena/room/${result.session.room.id}`);
      } else {
        toast.success('Event published');
        await load();
      }
    } catch (err) {
      toast.error('Could not publish event', arenaErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (event) => {
    if (!window.confirm(`Delete "${event.title}"? This cannot be undone.`)) return;
    setBusyId(event.id);
    try {
      await deleteArenaEvent(event.id);
      toast.success('Event deleted', event.title);
      await load();
    } catch (err) {
      toast.error('Could not delete event', arenaErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleCopy = async (event) => {
    const url = joinUrl(event);
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedId(event.id);
      toast.success('Join link copied', url);
      window.setTimeout(() => setCopiedId((current) => (current === event.id ? null : current)), 2000);
    } catch {
      toast.error('Copy failed', url);
    }
  };

  const handleOpenRoom = (event) => {
    if (!event.room_id) return;
    const session = loadArenaSession(event.room_id);
    if (!session) {
      toast.error('Room session expired', 'Rejoin with the PIN from this device to host again.');
      return;
    }
    navigate(`/arena/room/${event.room_id}`);
  };

  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="mx-auto max-w-6xl space-y-6 px-3 py-6 sm:px-6 sm:py-10">
        <motion.section
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="relative overflow-hidden rounded-3xl border-2 border-amber-300 bg-white p-5 shadow-[8px_8px_0_0_#fbbf24] dark:border-amber-400/40 dark:bg-slate-900 dark:shadow-[8px_8px_0_0_rgba(245,158,11,0.35)] sm:p-8"
        >
          <div className="pointer-events-none absolute -right-10 -top-12 h-40 w-40 rounded-full border-[14px] border-amber-400/25" />
          <div className="pointer-events-none absolute -bottom-10 right-24 h-24 w-24 rotate-12 border-2 border-amber-400/30" />
          <div className="pointer-events-none absolute bottom-6 right-6 hidden h-16 w-16 rounded-full bg-amber-400/10 sm:block" />
          <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-400 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.18em] text-slate-900">
                  <Radio className="h-3 w-3" />
                  Event control
                </span>
                <span className="inline-flex items-center gap-1.5 text-caption text-amber-600 dark:text-amber-300">
                  <CalendarDays className="h-4 w-4" />
                  Apex Event Arena
                </span>
              </div>
              <h1 className="text-3xl text-slate-900 dark:text-white sm:text-4xl">
                Run the room like a show
              </h1>
              <p className="max-w-xl text-sm text-slate-600 dark:text-slate-300 sm:text-base">
                Create a branded event around an Arena quiz, publish the room, then share
                the PIN or join link with everyone in the room.
              </p>
              <div className="flex flex-wrap gap-2 pt-1 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-600 dark:text-slate-300">
                {['Brand it', 'Open the lobby', 'Share the PIN'].map((step) => (
                  <span key={step} className="rounded-full border border-amber-300/70 bg-amber-50/60 px-2.5 py-1 text-amber-800 dark:border-white/15 dark:bg-white/5 dark:text-slate-300">
                    {step}
                  </span>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
              <Button
                variant="outline"
                icon={<KeyRound className="h-4 w-4" />}
                onClick={() => navigate('/arena/join')}
                className="w-full sm:w-auto"
              >
                Join with PIN
              </Button>
              <Button
                variant="outline"
                icon={<RefreshCw className="h-4 w-4" />}
                onClick={load}
                loading={loading}
                className="w-full sm:w-auto"
              >
                Refresh
              </Button>
              <Button
                icon={<Plus className="h-4 w-4" />}
                onClick={() => navigate('/arena/events/new')}
                className="col-span-2 w-full sm:w-auto"
              >
                New event
              </Button>
            </div>
          </div>
        </motion.section>

        <section className="grid grid-cols-3 gap-2 sm:gap-3">
          {[
            { label: 'Total events', value: events.length, icon: CalendarDays, accent: 'amber' },
            { label: 'Live or waiting', value: activeCount, icon: Radio, accent: 'emerald' },
            { label: 'Completed', value: endedCount, icon: Trophy, accent: 'slate' },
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

        {error && (
          <Card className="flex items-start gap-3 border-rose-200 bg-rose-50/80 p-4 dark:border-rose-900/50 dark:bg-rose-950/20">
            <TriangleAlert className="mt-0.5 h-5 w-5 flex-shrink-0 text-rose-500" />
            <div>
              <p className="text-sm font-semibold text-rose-700 dark:text-rose-300">
                Event Arena is unavailable
              </p>
              <p className="text-sm text-rose-600/90 dark:text-rose-300/80">{error}</p>
            </div>
          </Card>
        )}

        {loading ? (
          <div className="grid gap-3 sm:grid-cols-2">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="h-52 animate-pulse rounded-2xl bg-slate-200/60 dark:bg-slate-800/60" />
            ))}
          </div>
        ) : events.length === 0 && !error ? (
          <Card className="p-2">
            <EmptyState
              icon={<CalendarDays className="h-7 w-7" />}
              title="No events yet"
              description="Create an event from one of your Arena quizzes, then publish it to open a lobby for your audience."
              action={
                <Button icon={<Plus className="h-4 w-4" />} onClick={() => navigate('/arena/events/new')}>
                  Create your first event
                </Button>
              }
            />
          </Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {events.map((event) => {
              const status = statusOf(event);
              const busy = busyId === event.id;
              const isDraft = event.status === 'draft';
              const isActive = ACTIVE_STATUSES.has(event.status);
              const isEnded = event.status === 'ended';
              return (
                <motion.div key={event.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
                  <ArenaDashboardCard accent={status.accent}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <button
                          type="button"
                          onClick={() => navigate(`/arena/events/${event.id}`)}
                          className="block max-w-full truncate text-left text-lg font-semibold text-slate-900 hover:text-amber-600 dark:text-white dark:hover:text-amber-300"
                        >
                          {event.title}
                        </button>
                        <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
                          {event.category || event.quiz_title || 'Open format'}
                        </p>
                      </div>
                      <Badge variant={status.variant}>{status.label}</Badge>
                    </div>

                    <div className="flex flex-wrap gap-2 text-xs text-slate-600 dark:text-slate-300">
                      <span className="rounded-lg bg-slate-100 px-2 py-1 capitalize dark:bg-slate-700/60">
                        {event.access_mode}
                      </span>
                      <span className="rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                        {event.question_count || 0} questions
                      </span>
                      <span className="flex items-center gap-1 rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                        <Users className="h-3 w-3" />
                        {event.participant_count || 0}
                      </span>
                      {event.pin && (
                        <span className="rounded-lg bg-amber-100 px-2 py-1 font-semibold text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                          PIN {event.pin}
                        </span>
                      )}
                      <span className="rounded-lg bg-slate-100 px-2 py-1 dark:bg-slate-700/60">
                        {formatDate(event.updated_at)}
                      </span>
                    </div>

                    <ArenaDashboardActions>
                      {isDraft && (
                        <>
                          <Button
                            size="sm"
                            icon={<Rocket className="h-3.5 w-3.5" />}
                            onClick={() => handlePublish(event)}
                            loading={busy}
                          >
                            Publish
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            icon={<Pencil className="h-3.5 w-3.5" />}
                            onClick={() => navigate(`/arena/events/${event.id}`)}
                            disabled={busy}
                          >
                            Edit
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<Trash2 className="h-3.5 w-3.5" />}
                            onClick={() => handleDelete(event)}
                            disabled={busy}
                          >
                            Delete
                          </Button>
                        </>
                      )}

                      {isActive && (
                        <>
                          <Button
                            size="sm"
                            icon={<Radio className="h-3.5 w-3.5" />}
                            onClick={() => handleOpenRoom(event)}
                          >
                            Open room
                          </Button>
                          {event.join_path && (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                icon={<Copy className="h-3.5 w-3.5" />}
                                onClick={() => handleCopy(event)}
                              >
                                {copiedId === event.id ? 'Copied' : 'Copy link'}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                icon={<QrCode className="h-3.5 w-3.5" />}
                                onClick={() => setQrEvent(event)}
                              >
                                QR
                              </Button>
                            </>
                          )}
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<Pencil className="h-3.5 w-3.5" />}
                            onClick={() => navigate(`/arena/events/${event.id}`)}
                          >
                            Details
                          </Button>
                        </>
                      )}

                      {isEnded && event.room_id && (
                        <>
                          <Button
                            size="sm"
                            icon={<Trophy className="h-3.5 w-3.5" />}
                            onClick={() => navigate(`/arena/results/${event.room_id}`)}
                          >
                            View results
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            icon={<Pencil className="h-3.5 w-3.5" />}
                            onClick={() => navigate(`/arena/events/${event.id}`)}
                          >
                            Details
                          </Button>
                        </>
                      )}

                      {(event.status === 'cancelled' || event.status === 'published') && (
                        <Button
                          size="sm"
                          variant="outline"
                          icon={<Pencil className="h-3.5 w-3.5" />}
                          onClick={() => navigate(`/arena/events/${event.id}`)}
                        >
                          Details
                        </Button>
                      )}
                    </ArenaDashboardActions>
                  </ArenaDashboardCard>
                </motion.div>
              );
            })}
          </div>
        )}

        <JoinQrModal
          open={Boolean(qrEvent)}
          onClose={() => setQrEvent(null)}
          title={qrEvent?.title || 'Join event'}
          value={qrEvent ? joinUrl(qrEvent) : ''}
          pin={qrEvent?.pin}
          inviteCode={inviteCodeOf(qrEvent)}
          description="Scan with a phone camera, or copy the link to share it in chat."
        />
      </main>
    </div>
  );
}
