import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowLeft, CalendarDays, CheckCircle2, Copy, Rocket, Save, Sparkles,
  TriangleAlert, Users,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import JoinQrCard from '../components/arena/JoinQrCard';
import { useSubscriptionStore } from '../store/useSubscriptionStore';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage, createArenaEvent, getArenaEvent, listArenaQuizzes,
  publishArenaEvent, updateArenaEvent,
} from '../services/backend/arenaService';
import { saveArenaSession } from '../services/arenaSession';

const fieldClass =
  'w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition-colors placeholder:text-slate-400 focus:border-amber-400 focus:ring-2 focus:ring-amber-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-500';

const labelClass = 'mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400';

const STATUS = {
  draft: { label: 'Draft', variant: 'amber' },
  published: { label: 'Published', variant: 'emerald' },
  lobby: { label: 'Lobby open', variant: 'sky' },
  live: { label: 'Live', variant: 'emerald' },
  paused: { label: 'Paused', variant: 'amber' },
  ended: { label: 'Ended', variant: 'slate' },
  cancelled: { label: 'Cancelled', variant: 'rose' },
};

const LOCKED_STATUSES = new Set(['live', 'paused', 'ended', 'cancelled']);

function defaultSettings(maxPlayers) {
  return {
    question_timer_seconds: 20,
    auto_advance: false,
    reveal_pause_seconds: 3,
    allow_late_join: true,
    late_join_cutoff_pct: 50,
    time_multiplier_pct: 0,
    question_count: 20,
    max_players: maxPlayers,
    answering_mode: 'together',
  };
}

function settingsFromEvent(event, maxPlayers) {
  const incoming = event?.settings || {};
  return {
    ...defaultSettings(maxPlayers),
    ...incoming,
    question_count: incoming.question_count ?? 20,
    max_players: incoming.max_players ?? maxPlayers,
  };
}

export default function EventArenaEditorPage() {
  const { eventId } = useParams();
  const navigate = useNavigate();
  const isEdit = Boolean(eventId);
  const tier = useSubscriptionStore((s) => s.tier);

  const maxPlayers = tier === 'premium' ? 500 : 100;
  const maxQuestions = tier === 'premium' ? 50 : 20;

  const [quizzes, setQuizzes] = useState([]);
  const [event, setEvent] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  const [form, setForm] = useState({
    title: '',
    description: '',
    category: '',
    quizId: '',
    accessMode: 'public',
    displayMode: 'full',
    logoUrl: '',
    bannerUrl: '',
  });
  const [settings, setSettings] = useState(() => defaultSettings(maxPlayers));

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const list = await listArenaQuizzes({ limit: 100 });
        if (cancelled) return;
        const available = (list?.items || []).filter((quiz) => quiz.status !== 'archived');
        setQuizzes(available);

        if (isEdit) {
          const detail = await getArenaEvent(eventId);
          if (cancelled) return;
          setEvent(detail);
          setForm({
            title: detail.title || '',
            description: detail.description || '',
            category: detail.category || '',
            quizId: detail.quiz_id || '',
            accessMode: detail.access_mode || 'public',
            displayMode: detail.display_mode || 'full',
            logoUrl: detail.logo_url || '',
            bannerUrl: detail.banner_url || '',
          });
          setSettings(settingsFromEvent(detail, maxPlayers));
        } else {
          setForm((current) => ({
            ...current,
            quizId: current.quizId || available[0]?.id || '',
          }));
        }
      } catch (err) {
        if (!cancelled) setError(arenaErrorMessage(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [eventId, isEdit, maxPlayers]);

  const locked = Boolean(event && LOCKED_STATUSES.has(event.status));
  const selectedQuiz = quizzes.find((quiz) => quiz.id === form.quizId);
  const selectedQuizReady = Boolean(selectedQuiz?.current_version_id);
  const status = event ? (STATUS[event.status] || STATUS.draft) : null;
  const eventJoinUrl = event?.join_path
    ? `${window.location.origin}${event.join_path}`
    : '';

  const updateForm = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const updateSetting = (key, value) => setSettings((current) => ({ ...current, [key]: value }));

  const buildPayload = () => ({
    title: form.title.trim(),
    description: form.description.trim() || null,
    category: form.category.trim() || null,
    quiz_id: form.quizId,
    access_mode: form.accessMode,
    display_mode: form.displayMode,
    logo_url: form.logoUrl.trim() || null,
    banner_url: form.bannerUrl.trim() || null,
    settings: {
      question_timer_seconds: Number(settings.question_timer_seconds),
      auto_advance: Boolean(settings.auto_advance),
      reveal_pause_seconds: Number(settings.reveal_pause_seconds),
      allow_late_join: Boolean(settings.allow_late_join),
      late_join_cutoff_pct: Number(settings.late_join_cutoff_pct),
      time_multiplier_pct: Number(settings.time_multiplier_pct),
      question_count: settings.question_count === '' ? null : Number(settings.question_count),
      max_players: settings.max_players === '' ? null : Number(settings.max_players),
      answering_mode: 'together',
    },
  });

  const validate = () => {
    if (!form.title.trim()) return 'Give the event a title.';
    if (!form.quizId) return 'Choose an Arena quiz for this event.';
    if (settings.question_count !== '' && settings.question_count !== null) {
      const count = Number(settings.question_count);
      if (!Number.isFinite(count) || count < 1 || count > maxQuestions) {
        return `Question count must be between 1 and ${maxQuestions}.`;
      }
    }
    if (settings.max_players !== '' && settings.max_players !== null) {
      const players = Number(settings.max_players);
      if (!Number.isFinite(players) || players < 1 || players > maxPlayers) {
        return `Participant cap must be between 1 and ${maxPlayers}.`;
      }
    }
    return null;
  };

  const persist = async () => {
    const payload = buildPayload();
    return isEdit
      ? updateArenaEvent(eventId, payload)
      : createArenaEvent(payload);
  };

  const handleSave = async (submitEvent) => {
    submitEvent?.preventDefault();
    setError(null);
    const validation = validate();
    if (validation) {
      setError(validation);
      return;
    }
    setSaving(true);
    try {
      const saved = await persist();
      setEvent(saved);
      setSettings(settingsFromEvent(saved, maxPlayers));
      if (!isEdit) {
        toast.success('Event draft created', 'Publish it when you are ready to open the lobby.');
        navigate(`/arena/events/${saved.id}`, { replace: true });
      } else {
        toast.success('Event saved', saved.title);
      }
    } catch (err) {
      setError(arenaErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handlePublish = async () => {
    setError(null);
    const validation = validate();
    if (validation) {
      setError(validation);
      return;
    }
    setPublishing(true);
    try {
      const saved = await persist();
      const result = await publishArenaEvent(saved.id);
      if (result?.session) saveArenaSession(result.session);
      toast.success('Event room is open', `PIN ${result?.session?.room?.pin || ''}`);
      if (result?.session?.room?.id) {
        navigate(`/arena/room/${result.session.room.id}`);
      } else {
        navigate('/arena/events');
      }
    } catch (err) {
      setError(arenaErrorMessage(err));
    } finally {
      setPublishing(false);
    }
  };

  const handleCopyInvite = async () => {
    if (!event?.invite_code) return;
    try {
      await navigator.clipboard.writeText(event.invite_code);
      setCopied(true);
      toast.success('Invite code copied', event.invite_code);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error('Copy failed', event.invite_code);
    }
  };

  const numberSetting = (key, label, { min, max, step = 1, hint } = {}) => (
    <label className="block">
      <span className={labelClass}>{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={settings[key]}
        onChange={(changeEvent) => updateSetting(key, changeEvent.target.value)}
        disabled={locked}
        className={fieldClass}
      />
      {hint && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</p>}
    </label>
  );

  const toggleSetting = (key, label) => (
    <label className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
      {label}
      <input
        type="checkbox"
        checked={Boolean(settings[key])}
        onChange={(changeEvent) => updateSetting(key, changeEvent.target.checked)}
        disabled={locked}
        className="h-4 w-4 accent-amber-500"
      />
    </label>
  );

  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="mx-auto max-w-5xl px-3 py-6 sm:px-6 sm:py-10">
        <button
          type="button"
          onClick={() => navigate('/arena/events')}
          className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Event Arena
        </button>

        {loading ? (
          <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
            <div className="h-[32rem] animate-pulse rounded-2xl bg-slate-200/60 dark:bg-slate-800/60" />
            <div className="h-72 animate-pulse rounded-2xl bg-slate-200/60 dark:bg-slate-800/60" />
          </div>
        ) : (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]"
          >
            <Card className="border-t-4 border-t-amber-400 p-5 sm:p-6">
              <div className="mb-5">
                <div className="flex items-center gap-2 text-caption text-amber-700 dark:text-amber-300">
                  <CalendarDays className="h-4 w-4" />
                  {isEdit ? 'Event settings' : 'New event'}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl text-slate-900 dark:text-white sm:text-3xl">
                    {isEdit ? form.title || 'Untitled event' : 'Create an event'}
                  </h1>
                  {status && <Badge variant={status.variant}>{status.label}</Badge>}
                </div>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                  Events reuse an Arena quiz. The room engine stays the same, so scoring and
                  timers behave exactly like a normal Arena battle.
                </p>
              </div>

              {locked && (
                <div className="mb-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/20 dark:text-amber-200">
                  <TriangleAlert className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  This event is locked because it is running or finished. Settings can no longer change.
                </div>
              )}

              <form onSubmit={handleSave} className="space-y-5">
                <div>
                  <label htmlFor="event-title" className={labelClass}>Title</label>
                  <input
                    id="event-title"
                    value={form.title}
                    onChange={(changeEvent) => updateForm('title', changeEvent.target.value)}
                    maxLength={120}
                    disabled={locked}
                    placeholder="Friday night championship"
                    className={fieldClass}
                  />
                </div>

                <div>
                  <label htmlFor="event-description" className={labelClass}>Description <span className="font-normal normal-case">(optional)</span></label>
                  <textarea
                    id="event-description"
                    value={form.description}
                    onChange={(changeEvent) => updateForm('description', changeEvent.target.value)}
                    rows={3}
                    maxLength={2000}
                    disabled={locked}
                    placeholder="What is this event about?"
                    className={fieldClass}
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="event-category" className={labelClass}>Category <span className="font-normal normal-case">(optional)</span></label>
                    <input
                      id="event-category"
                      value={form.category}
                      onChange={(changeEvent) => updateForm('category', changeEvent.target.value)}
                      maxLength={60}
                      disabled={locked}
                      placeholder="Science"
                      className={fieldClass}
                    />
                  </div>
                  <div>
                    <label htmlFor="event-quiz" className={labelClass}>Arena quiz</label>
                    <select
                      id="event-quiz"
                      value={form.quizId}
                      onChange={(changeEvent) => updateForm('quizId', changeEvent.target.value)}
                      disabled={locked}
                      className={fieldClass}
                    >
                      <option value="">Choose a quiz</option>
                      {quizzes.map((quiz) => (
                        <option key={quiz.id} value={quiz.id}>
                          {quiz.title} · {quiz.status}{quiz.current_version_id ? '' : ' (not published)'}
                        </option>
                      ))}
                    </select>
                    {selectedQuiz && !selectedQuizReady && (
                      <p className="mt-1 text-xs text-amber-600 dark:text-amber-300">
                        Publish this quiz in Arena before publishing the event.
                      </p>
                    )}
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <span className={labelClass}>Access</span>
                    <div className="grid grid-cols-2 gap-2 rounded-2xl bg-slate-100 p-1 dark:bg-slate-800">
                      {[
                        { id: 'public', label: 'Public' },
                        { id: 'private', label: 'Private' },
                      ].map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => updateForm('accessMode', item.id)}
                          disabled={locked}
                          className={`rounded-xl px-3 py-2 text-sm font-semibold transition-colors ${
                            form.accessMode === item.id
                              ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white'
                              : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div>
                    <span className={labelClass}>Display</span>
                    <div className="grid grid-cols-2 gap-2 rounded-2xl bg-slate-100 p-1 dark:bg-slate-800">
                      {[
                        { id: 'full', label: 'Full' },
                        { id: 'big_screen', label: 'Big screen' },
                      ].map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => updateForm('displayMode', item.id)}
                          disabled={locked}
                          className={`rounded-xl px-3 py-2 text-sm font-semibold transition-colors ${
                            form.displayMode === item.id
                              ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white'
                              : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="event-logo" className={labelClass}>Logo URL <span className="font-normal normal-case">(optional)</span></label>
                    <input
                      id="event-logo"
                      value={form.logoUrl}
                      onChange={(changeEvent) => updateForm('logoUrl', changeEvent.target.value)}
                      maxLength={500}
                      disabled={locked}
                      placeholder="https://…"
                      className={fieldClass}
                    />
                  </div>
                  <div>
                    <label htmlFor="event-banner" className={labelClass}>Banner URL <span className="font-normal normal-case">(optional)</span></label>
                    <input
                      id="event-banner"
                      value={form.bannerUrl}
                      onChange={(changeEvent) => updateForm('bannerUrl', changeEvent.target.value)}
                      maxLength={500}
                      disabled={locked}
                      placeholder="https://…"
                      className={fieldClass}
                    />
                  </div>
                </div>

                <fieldset className="space-y-4">
                  <legend className={labelClass}>Competition settings</legend>

                  <div className="grid gap-4 sm:grid-cols-2">
                    {numberSetting('question_timer_seconds', 'Seconds per question', { min: 5, max: 120 })}
                    {numberSetting('reveal_pause_seconds', 'Reveal pause (seconds)', { min: 0, max: 30 })}
                    {numberSetting('question_count', 'Questions to play', {
                      min: 1,
                      max: maxQuestions,
                      hint: `Leave blank to use the full quiz. Plan limit: ${maxQuestions}.`,
                    })}
                    {numberSetting('max_players', 'Participant cap', {
                      min: 1,
                      max: maxPlayers,
                      hint: `Plan limit: ${maxPlayers} players.`,
                    })}
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <label className="block">
                      <span className={labelClass}>Late-join cutoff</span>
                      <input
                        type="range"
                        min="0"
                        max="100"
                        step="5"
                        value={settings.late_join_cutoff_pct}
                        onChange={(changeEvent) => updateSetting('late_join_cutoff_pct', changeEvent.target.value)}
                        disabled={locked}
                        className="mt-2 w-full accent-amber-500"
                      />
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        Stop new players after {settings.late_join_cutoff_pct}% of questions
                      </span>
                    </label>
                    <label className="block">
                      <span className={labelClass}>Extra time</span>
                      <select
                        value={settings.time_multiplier_pct}
                        onChange={(changeEvent) => updateSetting('time_multiplier_pct', Number(changeEvent.target.value))}
                        disabled={locked}
                        className={fieldClass}
                      >
                        <option value={0}>Standard</option>
                        <option value={25}>+25% time</option>
                        <option value={50}>+50% time</option>
                      </select>
                    </label>
                  </div>

                  <div className="grid gap-2 sm:grid-cols-2">
                    {toggleSetting('auto_advance', 'Advance questions automatically')}
                    {toggleSetting('allow_late_join', 'Allow late joining')}
                  </div>
                </fieldset>

                {error && (
                  <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-300">
                    <TriangleAlert className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    {error}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <Button
                    type="submit"
                    icon={<Save className="h-4 w-4" />}
                    loading={saving}
                    disabled={locked || publishing}
                  >
                    {isEdit ? 'Save changes' : 'Save draft'}
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    icon={<Rocket className="h-4 w-4" />}
                    onClick={handlePublish}
                    loading={publishing}
                    disabled={locked || saving}
                  >
                    {isEdit && event?.status === 'draft' ? 'Save & publish' : 'Save & open lobby'}
                  </Button>
                </div>
              </form>
            </Card>

            <div className="space-y-4">
              <Card className="overflow-hidden">
                <div className="relative overflow-hidden border-b-2 border-dashed border-amber-400/40 bg-slate-900 p-5 text-white">
                  <div className="pointer-events-none absolute -right-6 -top-6 h-20 w-20 rounded-full border-[6px] border-amber-400/30" />
                  <div className="relative">
                    <div className="flex items-center gap-2 text-caption text-amber-300">
                      <Sparkles className="h-4 w-4" />
                      Event pass preview
                    </div>
                    <h2 className="mt-2 text-xl text-white">
                      {form.title || 'Your event title'}
                    </h2>
                    <p className="mt-1 text-sm text-slate-300">
                      {form.description || 'A short description will appear here.'}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2 text-xs">
                      <span className="rounded-lg border border-white/15 bg-white/10 px-2 py-1 font-semibold capitalize text-slate-200">
                        {form.accessMode}
                      </span>
                      <span className="rounded-lg border border-white/15 bg-white/10 px-2 py-1 font-semibold text-slate-200">
                        {form.displayMode === 'big_screen' ? 'Big screen' : 'Full display'}
                      </span>
                      {form.category && (
                        <span className="rounded-lg border border-white/15 bg-white/10 px-2 py-1 font-semibold text-slate-200">
                          {form.category}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="space-y-3 p-5 text-sm text-slate-600 dark:text-slate-300">
                  <div className="flex items-center justify-between gap-2">
                    <span>Quiz</span>
                    <span className="truncate font-semibold text-slate-900 dark:text-white">
                      {selectedQuiz?.title || 'Not selected'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span>Questions</span>
                    <span className="font-semibold text-slate-900 dark:text-white">
                      {settings.question_count === '' ? 'Full quiz' : settings.question_count}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span>Timer</span>
                    <span className="font-semibold text-slate-900 dark:text-white">
                      {settings.question_timer_seconds}s
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span>Capacity</span>
                    <span className="flex items-center gap-1 font-semibold text-slate-900 dark:text-white">
                      <Users className="h-3.5 w-3.5" />
                      {settings.max_players || maxPlayers}
                    </span>
                  </div>
                </div>
              </Card>

              {event?.join_path && (
                <Card className="p-5">
                  <JoinQrCard
                    value={eventJoinUrl}
                    pin={event.pin}
                    inviteCode={event.invite_code}
                    title="Share this event"
                    description="Guests can scan the code or open the link. Private events keep the invite code in the link."
                    size={148}
                  />
                </Card>
              )}

              {event?.invite_code && (
                <Card className="p-5">
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                    Private event
                  </div>
                  <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                    Share this invite code with your guests. The join link already includes it.
                  </p>
                  <div className="mt-3 flex items-center justify-between gap-2 rounded-xl bg-slate-100 px-3 py-2 dark:bg-slate-900">
                    <span className="font-mono text-lg font-bold tracking-[0.25em] text-slate-900 dark:text-white">
                      {event.invite_code}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      icon={<Copy className="h-3.5 w-3.5" />}
                      onClick={handleCopyInvite}
                    >
                      {copied ? 'Copied' : 'Copy'}
                    </Button>
                  </div>
                </Card>
              )}

              <Card className="p-5">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white">How events run</h3>
                <ol className="mt-3 space-y-2 text-sm text-slate-600 dark:text-slate-300">
                  {[
                    'Save the event as a draft.',
                    'Publish to open a lobby and get a PIN.',
                    'Share the PIN or join link with the audience.',
                    'Run the room exactly like an Arena battle.',
                  ].map((step, index) => (
                    <li key={step} className="flex gap-2.5">
                      <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-amber-100 text-[11px] font-bold text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                        {index + 1}
                      </span>
                      {step}
                    </li>
                  ))}
                </ol>
              </Card>
            </div>
          </motion.div>
        )}
      </main>
    </div>
  );
}
