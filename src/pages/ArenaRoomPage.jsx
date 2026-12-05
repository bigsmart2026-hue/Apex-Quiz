import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  Check,
  ChevronRight,
  Clock3,
  Copy,
  Crown,
  Eye,
  Loader2,
  LogOut,
  Medal,
  Pause,
  Play,
  QrCode,
  Radio,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Timer,
  Trophy,
  Users,
  Wifi,
  WifiOff,
  X,
  Zap,
} from 'lucide-react';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import JoinQrModal from '../components/arena/JoinQrModal';
import { toast } from '../store/useToastStore';
import useQuizStore from '../store/useQuizStore';
import { useProfileStore } from '../store/useProfileStore';
import { recordArenaCompletion } from '../services/profile.service';
import { useArenaSocket } from '../hooks/useArenaSocket';
import { clearArenaSession, loadArenaSession, saveArenaSession } from '../services/arenaSession';
import {
  arenaErrorMessage,
  cancelArenaRoom,
  claimArenaEventResult,
  endArenaRoom,
  getArenaRoom,
  getArenaRoomResults,
  kickArenaParticipant,
  leaveArenaRoom,
  nextArenaQuestion,
  pauseArenaRoom,
  rematchArenaRoom,
  resumeArenaRoom,
  revealArenaQuestion,
  setArenaReady,
  startArenaRoom,
  submitArenaAnswer,
  updateArenaRoomSettings,
} from '../services/backend/arenaService';

const STATUS_META = {
  lobby: { label: 'Lobby', variant: 'amber' },
  live: { label: 'Live', variant: 'emerald' },
  paused: { label: 'Paused', variant: 'sky' },
  ended: { label: 'Ended', variant: 'slate' },
  cancelled: { label: 'Cancelled', variant: 'rose' },
};

const CONNECTION_META = {
  idle: { label: 'Offline', icon: WifiOff, className: 'text-slate-400' },
  connecting: { label: 'Connecting', icon: Wifi, className: 'text-amber-500' },
  reconnecting: { label: 'Reconnecting', icon: Wifi, className: 'text-amber-500' },
  open: { label: 'Live sync', icon: Wifi, className: 'text-emerald-500' },
  closed: { label: 'Disconnected', icon: WifiOff, className: 'text-rose-500' },
};

function statusMeta(room) {
  return STATUS_META[room?.status] || STATUS_META.lobby;
}

function formatSetting(value) {
  if (typeof value === 'number') return String(value);
  return value ? 'On' : 'Off';
}

function MissingSession() {
  return (
    <div className="min-h-screen flex items-center justify-center px-4">
      <Card className="max-w-md p-6 text-center sm:p-8">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
          <ShieldCheck className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-2xl text-slate-900 dark:text-white">Room session not found</h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
          Join the room again with your host&apos;s PIN to continue.
        </p>
        <Button className="mt-5" fullWidth onClick={() => window.location.assign('/arena/join')}>
          Enter a PIN
        </Button>
      </Card>
    </div>
  );
}

export default function ArenaRoomPage() {
  const { roomId } = useParams();
  const navigate = useNavigate();
  const user = useQuizStore((s) => s.user);
  const session = useMemo(() => loadArenaSession(roomId), [roomId]);
  const [room, setRoom] = useState(session?.room || null);
  const [participant, setParticipant] = useState(session?.participant || null);
  const [settingsDraft, setSettingsDraft] = useState(null);
  const [busy, setBusy] = useState(null);
  const [copyState, setCopyState] = useState('idle');
  const [qrOpen, setQrOpen] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [selectedOption, setSelectedOption] = useState(null);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const [results, setResults] = useState(null);
  const [resultsError, setResultsError] = useState(null);
  const snapshotAtRef = useRef(Date.now());
  const arenaXpRoomRef = useRef(null);

  const participantToken = session?.participantToken;
  const isHost = participant?.role === 'host';
  const isPlayer = participant?.role === 'player';
  const isSpectator = participant?.role === 'spectator';
  const eventInfo = room?.event || null;
  const isEventRoom = room?.mode === 'event' || Boolean(eventInfo);
  const isBigScreen = eventInfo?.display_mode === 'big_screen';
  const canShareQr = Boolean(
    isHost
    && room?.pin
    && !(isEventRoom && eventInfo?.invite_required),
  );
  const roomJoinUrl = canShareQr
    ? `${window.location.origin}/arena/join?pin=${room.pin}${
      eventInfo?.event_id ? `&event=${eventInfo.event_id}` : ''
    }`
    : '';

  const applySnapshot = useCallback((snapshot) => {
    if (!snapshot) return;
    snapshotAtRef.current = Date.now();
    setNowTick(Date.now());
    setRoom((current) => {
      const sameQuestion = (
        current?.current_question_index === snapshot.current_question_index
        && current?.phase === snapshot.phase
      );
      return {
        ...snapshot,
        my_answer: snapshot.my_answer ?? (sameQuestion ? current?.my_answer : null) ?? null,
      };
    });
    setParticipant((current) => {
      const me = snapshot?.participants?.find((item) => item.id === current?.id);
      return me || current;
    });
  }, []);

  const refreshRoom = useCallback(() => {
    if (!participantToken) return;
    getArenaRoom(roomId, participantToken)
      .then((snapshot) => applySnapshot(snapshot))
      .catch(() => {});
  }, [applySnapshot, participantToken, roomId]);

  const handleEvent = useCallback(
    (message) => {
      if (message?.data?.snapshot) applySnapshot(message.data.snapshot);
      if (message.type === 'question.revealed' || message.type === 'room.ended') {
        refreshRoom();
      }
      if (
        message.type === 'participant.kicked'
        && message.data?.participant_id === participant?.id
      ) {
        clearArenaSession(roomId);
        toast.error('Removed from room', 'The host removed you from this Arena room.');
        navigate(`/arena/join?pin=${room?.pin || ''}`, { replace: true });
      } else if (message.type === 'session.ended') {
        clearArenaSession(roomId);
        navigate('/arena/join', { replace: true });
      }
    },
    [applySnapshot, navigate, participant?.id, refreshRoom, room?.pin, roomId],
  );

  const { status: socketStatus } = useArenaSocket({
    roomId,
    participantToken,
    enabled: Boolean(participantToken),
    onEvent: handleEvent,
  });

  useEffect(() => {
    if (!participantToken) return undefined;
    let cancelled = false;
    getArenaRoom(roomId, participantToken)
      .then((snapshot) => {
        if (cancelled) return;
        applySnapshot(snapshot);
        setLoadError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err?.status === 401 || err?.status === 403) {
          clearArenaSession(roomId);
          navigate(`/arena/join?pin=${session?.room?.pin || ''}`, { replace: true });
          return;
        }
        setLoadError(arenaErrorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [applySnapshot, navigate, participantToken, roomId, session?.room?.pin]);

  useEffect(() => {
    if (!room) return;
    setSettingsDraft({ ...room.settings, lobby_locked: room.lobby_locked });
  }, [room]);

  useEffect(() => {
    const timer = window.setInterval(() => setNowTick(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    setSelectedOption(null);
  }, [room?.current_question_index]);

  useEffect(() => {
    if (room?.status !== 'ended' || !participantToken) {
      setResults(null);
      setResultsError(null);
      return undefined;
    }
    let cancelled = false;
    setResultsError(null);
    getArenaRoomResults(roomId, participantToken)
      .then((data) => {
        if (!cancelled) setResults(data);
      })
      .catch((err) => {
        if (!cancelled) setResultsError(arenaErrorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [participantToken, room?.status, roomId]);

  useEffect(() => {
    if (!results || room?.status !== 'ended') return;
    if (participant?.role !== 'player' || !user?.uid) return;
    if (arenaXpRoomRef.current === roomId) return;

    const standing = results.standings?.find(
      (item) => item.participant_id === participant.id,
    );
    if (!standing) return;

    const total = results.total_questions || 0;
    const score = standing.correct_count || 0;
    const avgAnswerSec = standing.answered_count
      ? standing.total_time_ms / standing.answered_count / 1000
      : 0;
    const isEvent = room?.mode === 'event';

    arenaXpRoomRef.current = roomId;

    const award = (xpOverride) => recordArenaCompletion(user, {
      roomId,
      title: results.title,
      score,
      total,
      avgAnswerSec,
      isEvent,
      xpOverride,
    })
      .then((summary) => {
        if (summary?.alreadyRecorded) return;
        useProfileStore.getState().applyCompletion(summary);
        if (summary?.xpGained > 0) {
          toast.success('Arena XP earned', `+${summary.xpGained} XP`);
        }
      })
      .catch((err) => {
        arenaXpRoomRef.current = null;
        console.error('[arena] xp award failed:', err);
      });

    const eventId = room?.event?.event_id;
    if (isEvent && eventId) {
      claimArenaEventResult(eventId, participantToken)
        .then((claim) => award(claim?.xp_awarded))
        .catch((err) => {
          arenaXpRoomRef.current = null;
          console.error('[arena] event result claim failed:', err);
        });
    } else {
      award(null);
    }
  }, [
    participant?.id,
    participant?.role,
    participantToken,
    results,
    room?.event?.event_id,
    room?.mode,
    room?.status,
    roomId,
    user,
  ]);

  if (!session) return <MissingSession />;

  if (!room) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading arena room
        </div>
      </div>
    );
  }

  const status = statusMeta(room);
  const connection = CONNECTION_META[socketStatus] || CONNECTION_META.idle;
  const ConnectionIcon = connection.icon;
  const players = room.participants.filter((item) => item.role === 'player');
  const spectators = room.participants.filter((item) => item.role === 'spectator');
  const rankedPlayers = [...players].sort((a, b) => (b.score || 0) - (a.score || 0));
  const finalStandings = results?.standings?.length
    ? results.standings.map((item) => ({
        id: item.participant_id,
        display_name: item.display_name,
        nickname: item.nickname,
        score: item.score,
        rank: item.rank,
        correct_count: item.correct_count,
        answered_count: item.answered_count,
      }))
    : rankedPlayers.map((item, index) => ({
        ...item,
        rank: index + 1,
        correct_count: null,
        answered_count: null,
      }));
  const canStart = isHost && room.status === 'lobby' && players.length > 0;
  const editable = isHost && room.status === 'lobby' && settingsDraft;
  const phase = room.phase || (room.status === 'lobby' ? 'lobby' : room.status);
  const myAnswer = room.my_answer;
  const chosenOption = myAnswer?.selected_option_id || selectedOption;
  const isLastQuestion = room.current_question_index + 1 >= room.total_questions;
  const deadline = phase === 'question' ? room.question?.ends_at : room.phase_ends_at;
  const serverNow = room.server_time
    ? new Date(room.server_time).getTime() + Math.max(0, nowTick - snapshotAtRef.current)
    : Date.now();
  const remainingSeconds = deadline
    ? Math.max(0, Math.ceil((new Date(deadline).getTime() - serverNow) / 1000))
    : null;
  const timerUrgent = remainingSeconds !== null && remainingSeconds <= 5;
  const correctOption = room.question?.options?.find(
    (option) => option.id === room.reveal?.correct_option_id,
  );

  const handleCopyPin = async () => {
    try {
      await navigator.clipboard.writeText(room.pin);
      setCopyState('copied');
      window.setTimeout(() => setCopyState('idle'), 1800);
    } catch {
      toast.error('Could not copy PIN');
    }
  };

  const handleSaveSettings = async () => {
    if (!settingsDraft) return;
    setBusy('settings');
    try {
      const snapshot = await updateArenaRoomSettings(roomId, participantToken, {
        question_timer_seconds: Number(settingsDraft.question_timer_seconds),
        auto_advance: Boolean(settingsDraft.auto_advance),
        reveal_pause_seconds: Number(settingsDraft.reveal_pause_seconds),
        allow_late_join: Boolean(settingsDraft.allow_late_join),
        late_join_cutoff_pct: Number(settingsDraft.late_join_cutoff_pct),
        time_multiplier_pct: Number(settingsDraft.time_multiplier_pct),
        lobby_locked: Boolean(settingsDraft.lobby_locked),
      });
      applySnapshot(snapshot);
      toast.success('Lobby updated', 'Players will see the new rules immediately.');
    } catch (err) {
      toast.error('Could not save settings', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleStart = async () => {
    if (!window.confirm('Start this room now? Lobby settings will be frozen.')) return;
    setBusy('start');
    try {
      const snapshot = await startArenaRoom(roomId, participantToken);
      applySnapshot(snapshot);
      toast.success('Room started', 'The lobby is now live.');
    } catch (err) {
      toast.error('Could not start room', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleEnd = async () => {
    if (!window.confirm('End this room for everyone?')) return;
    setBusy('end');
    try {
      const snapshot = await endArenaRoom(roomId, participantToken);
      applySnapshot(snapshot);
      toast.info('Room ended');
    } catch (err) {
      toast.error('Could not end room', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handlePause = async () => {
    setBusy('pause');
    try {
      const snapshot = await pauseArenaRoom(roomId, participantToken);
      applySnapshot(snapshot);
      toast.info('Battle paused', 'Timers are frozen until you resume.');
    } catch (err) {
      toast.error('Could not pause room', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleResume = async () => {
    setBusy('resume');
    try {
      const snapshot = await resumeArenaRoom(roomId, participantToken);
      applySnapshot(snapshot);
      toast.success('Battle resumed', 'The remaining time has been restored.');
    } catch (err) {
      toast.error('Could not resume room', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleCancel = async () => {
    if (!window.confirm('Cancel this room? No final results will be saved.')) return;
    setBusy('cancel');
    try {
      const snapshot = await cancelArenaRoom(roomId, participantToken);
      applySnapshot(snapshot);
      toast.info('Room cancelled');
    } catch (err) {
      toast.error('Could not cancel room', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleKick = async (target) => {
    if (!window.confirm(`Remove ${target.display_name} from the room?`)) return;
    setBusy(`kick-${target.id}`);
    try {
      const snapshot = await kickArenaParticipant(roomId, participantToken, target.id);
      applySnapshot(snapshot);
      toast.info('Participant removed', target.display_name);
    } catch (err) {
      toast.error('Could not remove participant', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleReady = async () => {
    setBusy('ready');
    try {
      const snapshot = await setArenaReady(roomId, participantToken, !participant.is_ready);
      applySnapshot(snapshot);
    } catch (err) {
      toast.error('Could not update ready state', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleSubmitAnswer = async () => {
    if (!chosenOption) {
      toast.error('Pick an answer first');
      return;
    }
    setBusy('answer');
    try {
      const snapshot = await submitArenaAnswer(roomId, participantToken, chosenOption);
      applySnapshot(snapshot);
      toast.success('Answer locked', 'Your choice is in. Wait for the reveal.');
    } catch (err) {
      toast.error('Could not lock answer', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleReveal = async () => {
    setBusy('reveal');
    try {
      const snapshot = await revealArenaQuestion(roomId, participantToken);
      applySnapshot(snapshot);
    } catch (err) {
      toast.error('Could not reveal answer', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleNext = async () => {
    setBusy('next');
    try {
      const snapshot = await nextArenaQuestion(roomId, participantToken);
      applySnapshot(snapshot);
      if (snapshot.status === 'ended') {
        toast.success('Battle complete', 'Final standings are ready.');
      }
    } catch (err) {
      toast.error('Could not advance question', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleRematch = async () => {
    setBusy('rematch');
    try {
      const nextSession = await rematchArenaRoom(roomId);
      saveArenaSession(nextSession);
      toast.success('Rematch lobby ready', `New PIN: ${nextSession.room.pin}`);
      navigate(`/arena/room/${nextSession.room.id}`);
    } catch (err) {
      toast.error('Could not create rematch', arenaErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const handleLeave = async () => {
    setBusy('leave');
    try {
      await leaveArenaRoom(roomId, participantToken);
    } catch (err) {
      if (err?.status !== 403) toast.error('Could not leave room', arenaErrorMessage(err));
    } finally {
      clearArenaSession(roomId);
      navigate(isHost ? '/arena' : '/arena/join', { replace: true });
      setBusy(null);
    }
  };

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-3 py-4 sm:px-6">
        <Link
          to={isHost ? (isEventRoom ? '/arena/events' : '/arena') : '/arena/join'}
          className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 transition-colors hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300"
        >
          <ArrowLeft className="h-4 w-4" />
          {isHost ? (isEventRoom ? 'Event Arena' : 'Arena home') : 'Join another'}
        </Link>
        <div className="flex items-center gap-3">
          <span className={`inline-flex items-center gap-1.5 text-xs font-semibold ${connection.className}`}>
            <ConnectionIcon className="h-3.5 w-3.5" />
            {connection.label}
          </span>
          <Button
            size="sm"
            variant="ghost"
            icon={<LogOut className="h-3.5 w-3.5" />}
            onClick={handleLeave}
            loading={busy === 'leave'}
          >
            Leave
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-4 px-3 pb-10 sm:px-6">
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-3xl border border-amber-300 bg-white p-5 shadow-sm dark:border-amber-400/40 dark:bg-slate-800 sm:p-7"
        >
          {eventInfo?.banner_url && (
            <img
              src={eventInfo.banner_url}
              alt=""
              className="absolute inset-0 h-full w-full object-cover opacity-15 dark:opacity-10"
            />
          )}
          <div className="absolute -right-16 -top-20 h-56 w-56 rounded-full bg-amber-400/15 blur-3xl" />
          <div className="relative flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={status.variant}>{status.label}</Badge>
                {isEventRoom && <Badge variant="sky">Event</Badge>}
                {eventInfo?.invite_required && <Badge variant="slate">Invite only</Badge>}
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  {room.total_questions} questions · v{room.version_number}
                </span>
              </div>
              <div className="mt-3 flex items-center gap-3">
                {eventInfo?.logo_url && (
                  <img
                    src={eventInfo.logo_url}
                    alt=""
                    className="h-11 w-11 flex-shrink-0 rounded-xl object-cover shadow-sm"
                  />
                )}
                <h1 className="truncate text-3xl text-slate-900 dark:text-white sm:text-4xl">
                  {eventInfo?.title || room.title}
                </h1>
              </div>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                Hosted by {room.host.display_name}
                {eventInfo?.category ? ` · ${eventInfo.category}` : ''}
              </p>
              {eventInfo?.description && (
                <p className="mt-2 max-w-2xl text-sm text-slate-600 dark:text-slate-300">
                  {eventInfo.description}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-amber-200/70 bg-amber-50/80 px-4 py-3 dark:border-amber-500/20 dark:bg-amber-900/20">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-amber-700/80 dark:text-amber-300/80">
                  Room PIN
                </p>
                <p className="text-2xl font-semibold tracking-[0.25em] text-amber-800 dark:text-amber-200">
                  {room.pin}
                </p>
              </div>
              <Button
                size="sm"
                variant="outline"
                icon={copyState === 'copied' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                onClick={handleCopyPin}
              >
                {copyState === 'copied' ? 'Copied' : 'Copy'}
              </Button>
              {canShareQr && (
                <Button
                  size="sm"
                  variant="outline"
                  icon={<QrCode className="h-3.5 w-3.5" />}
                  onClick={() => setQrOpen(true)}
                >
                  QR
                </Button>
              )}
            </div>
          </div>
        </motion.section>

        {room.status === 'paused' && (
          <Card className="flex items-start gap-3 border-sky-200 bg-sky-50/80 p-4 dark:border-sky-900/50 dark:bg-sky-950/20">
            <Pause className="mt-0.5 h-5 w-5 flex-shrink-0 text-sky-600 dark:text-sky-300" />
            <div>
              <p className="text-sm font-semibold text-sky-800 dark:text-sky-200">
                Battle paused
              </p>
              <p className="text-sm text-sky-700/80 dark:text-sky-300/80">
                The host paused the room. Timers and answers are frozen.
              </p>
            </div>
          </Card>
        )}

        {(room.status === 'live' || room.status === 'paused') && room.question && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
            <Card className="overflow-hidden p-0">
              <div className="border-b border-slate-100 bg-slate-50/70 p-5 dark:border-slate-700 dark:bg-slate-900/40 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={phase === 'reveal' ? 'emerald' : 'amber'}>
                      {phase === 'reveal'
                        ? 'Answer revealed'
                        : `Question ${room.question.number} of ${room.question.total}`}
                    </Badge>
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      {room.answered_count} of {players.length} players answered
                    </span>
                  </div>
                  <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                    timerUrgent
                      ? 'bg-rose-100 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300'
                      : 'bg-white text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                  }`}>
                    <Timer className="h-3.5 w-3.5" />
                    {room.status === 'paused'
                      ? 'Paused'
                      : phase === 'reveal'
                        ? (room.settings.auto_advance ? `Next in ${remainingSeconds ?? 0}s` : 'Revealed')
                        : `${remainingSeconds ?? 0}s`}
                  </span>
                </div>
                <h2 className={`mt-4 font-semibold leading-snug text-slate-900 dark:text-white ${
                  isBigScreen ? 'text-2xl sm:text-4xl' : 'text-xl sm:text-2xl'
                }`}>
                  {room.question.prompt}
                </h2>
              </div>

              <div className="grid gap-2 p-5 sm:grid-cols-2 sm:p-6">
                {room.question.options.map((option, index) => {
                  const chosen = chosenOption === option.id;
                  const correct = phase !== 'question' && room.reveal?.correct_option_id === option.id;
                  const wrongChoice = phase !== 'question' && chosen && !correct;
                  const selectable = (
                    room.status === 'live'
                    && phase === 'question'
                    && isPlayer
                    && !myAnswer
                    && remainingSeconds !== 0
                    && busy !== 'answer'
                  );
                  const optionClass = correct
                    ? 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-600/60 dark:bg-emerald-950/30 dark:text-emerald-100'
                    : wrongChoice
                      ? 'border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-700/60 dark:bg-rose-950/30 dark:text-rose-100'
                      : chosen
                        ? 'border-amber-400 bg-amber-50 text-amber-900 ring-2 ring-amber-500/20 dark:border-amber-500/60 dark:bg-amber-900/20 dark:text-amber-100'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-amber-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200';
                  return (
                    <button
                      key={option.id}
                      type="button"
                      aria-pressed={chosen}
                      disabled={!selectable}
                      onClick={() => selectable && setSelectedOption(option.id)}
                      className={`flex items-center gap-3 rounded-xl border p-3 text-left transition disabled:cursor-default ${optionClass}`}
                    >
                      <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-white/80 text-xs font-bold text-slate-500 dark:bg-slate-800 dark:text-slate-300">
                        {String.fromCharCode(65 + index)}
                      </span>
                      <span className={`min-w-0 flex-1 font-medium ${isBigScreen ? 'text-base sm:text-lg' : 'text-sm'}`}>
                        {option.text}
                      </span>
                      {correct && <Check className="h-4 w-4 flex-shrink-0" />}
                      {wrongChoice && <X className="h-4 w-4 flex-shrink-0" />}
                    </button>
                  );
                })}
              </div>

              <div className="border-t border-slate-100 p-5 dark:border-slate-700 sm:p-6">
                {phase === 'question' && isPlayer && !myAnswer && (
                  <Button
                    fullWidth
                    size="lg"
                    icon={<Zap className="h-4 w-4" />}
                    onClick={handleSubmitAnswer}
                    loading={busy === 'answer'}
                    disabled={!chosenOption || remainingSeconds === 0 || room.status !== 'live'}
                  >
                    Lock answer
                  </Button>
                )}

                {phase === 'question' && isPlayer && myAnswer && (
                  <p className="rounded-xl bg-emerald-50 px-4 py-3 text-center text-sm font-semibold text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
                    Answer locked. Waiting for the reveal.
                  </p>
                )}

                {phase === 'question' && isHost && room.status === 'live' && (
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <p className="text-sm text-slate-600 dark:text-slate-300">
                      Reveal when everyone is ready, or let the timer close it.
                    </p>
                    <Button
                      variant="outline"
                      icon={<Eye className="h-4 w-4" />}
                      onClick={handleReveal}
                      loading={busy === 'reveal'}
                    >
                      Reveal answer
                    </Button>
                  </div>
                )}

                {phase === 'question' && isSpectator && (
                  <p className="text-center text-sm text-slate-500 dark:text-slate-400">
                    Answers are open. The correct answer appears when the host reveals it.
                  </p>
                )}

                {phase === 'reveal' && (
                  <div className="space-y-3">
                    <div className="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-900/50">
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">
                        Correct answer: {correctOption?.text || room.reveal?.correct_option_text}
                      </p>
                      {room.reveal?.explanation && (
                        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                          {room.reveal.explanation}
                        </p>
                      )}
                      {isPlayer && (
                        <p className={`mt-2 text-sm font-semibold ${
                          myAnswer?.is_correct
                            ? 'text-emerald-700 dark:text-emerald-300'
                            : 'text-rose-700 dark:text-rose-300'
                        }`}>
                          {myAnswer
                            ? `${myAnswer.is_correct ? 'Correct' : 'Not quite'} · +${myAnswer.points ?? 0} points`
                            : 'You did not answer this question.'}
                        </p>
                      )}
                    </div>
                    {isHost && room.status === 'live' ? (
                      <Button
                        fullWidth
                        icon={<ChevronRight className="h-4 w-4" />}
                        onClick={handleNext}
                        loading={busy === 'next'}
                      >
                        {isLastQuestion ? 'Finish battle' : 'Next question'}
                      </Button>
                    ) : isHost ? (
                      <p className="text-center text-sm text-slate-500 dark:text-slate-400">
                        Resume the battle to continue.
                      </p>
                    ) : (
                      <p className="text-center text-sm text-slate-500 dark:text-slate-400">
                        {room.settings.auto_advance
                          ? 'The next question opens automatically.'
                          : 'Waiting for the host to continue.'}
                      </p>
                    )}
                  </div>
                )}
              </div>
            </Card>
          </motion.div>
        )}

        {room.status === 'live' && !room.question && (
          <Card className="flex items-start gap-3 border-emerald-200 bg-emerald-50/80 p-4 dark:border-emerald-900/50 dark:bg-emerald-950/20">
            <Radio className="mt-0.5 h-5 w-5 flex-shrink-0 text-emerald-600 dark:text-emerald-300" />
            <div>
              <p className="text-sm font-semibold text-emerald-800 dark:text-emerald-200">
                The room is live
              </p>
              <p className="text-sm text-emerald-700/80 dark:text-emerald-300/80">
                Waiting for the next question.
              </p>
            </div>
          </Card>
        )}

        {room.status === 'cancelled' && (
          <Card className="flex items-start gap-3 border-rose-200 bg-rose-50/80 p-4 dark:border-rose-900/50 dark:bg-rose-950/20">
            <X className="mt-0.5 h-5 w-5 flex-shrink-0 text-rose-500" />
            <div>
              <p className="text-sm font-semibold text-rose-800 dark:text-rose-200">
                Battle cancelled
              </p>
              <p className="text-sm text-rose-700/80 dark:text-rose-300/80">
                The host cancelled this room. No final results were saved.
              </p>
            </div>
          </Card>
        )}

        {room.status === 'ended' && (
          <Card className="p-5 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Trophy className="h-5 w-5 text-amber-600 dark:text-amber-300" />
                <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Final standings</h2>
              </div>
              {isHost && (
                <Button
                  variant="outline"
                  icon={<RefreshCw className="h-4 w-4" />}
                  onClick={handleRematch}
                  loading={busy === 'rematch'}
                >
                  Rematch
                </Button>
              )}
            </div>
            {finalStandings.length ? (
              <div className="mt-4 space-y-2">
                {finalStandings.map((item, index) => (
                  <div
                    key={item.id}
                    className={`flex items-center gap-3 rounded-xl border px-3 py-3 ${
                      item.id === participant?.id
                        ? 'border-amber-200 bg-amber-50/80 dark:border-amber-500/30 dark:bg-amber-900/10'
                        : 'border-slate-100 bg-slate-50/60 dark:border-slate-700/60 dark:bg-slate-900/30'
                    }`}
                  >
                    <span className={`flex h-9 w-9 items-center justify-center rounded-xl text-sm font-bold ${
                      index === 0
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        : 'bg-white text-slate-500 dark:bg-slate-800 dark:text-slate-300'
                    }`}>
                      {index < 3 ? <Medal className="h-4 w-4" /> : index + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                        {item.display_name}
                        {item.id === participant?.id && (
                          <span className="ml-2 text-xs font-normal text-amber-600 dark:text-amber-300">You</span>
                        )}
                      </p>
                      {item.nickname && (
                        <p className="truncate text-xs font-semibold text-amber-700 dark:text-amber-300">
                          {item.nickname}
                        </p>
                      )}
                      {item.correct_count !== null && (
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {item.correct_count}/{item.answered_count} correct
                        </p>
                      )}
                    </div>
                    <span className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                      {item.score} pts
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                This room ended before any players scored.
              </p>
            )}
            {resultsError && (
              <p className="mt-3 text-sm text-rose-600 dark:text-rose-300">{resultsError}</p>
            )}
          </Card>
        )}

        {room.status === 'ended' && results?.questions?.length > 0 && (
          <Card className="p-5 sm:p-6">
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Question recap</h2>
            <div className="mt-4 space-y-3">
              {results.questions.map((question) => {
                const myAnswer = results.my_answers?.find(
                  (answer) => answer.question_index === question.index,
                );
                return (
                  <div
                    key={question.id}
                    className="rounded-xl border border-slate-100 bg-slate-50/60 p-4 dark:border-slate-700/60 dark:bg-slate-900/30"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">
                        {question.number}. {question.prompt}
                      </p>
                      {myAnswer && (
                        <Badge variant={myAnswer.is_correct ? 'emerald' : 'rose'}>
                          {myAnswer.is_correct ? 'Correct' : 'Missed'} · +{myAnswer.points}
                        </Badge>
                      )}
                    </div>
                    <p className="mt-2 text-sm text-emerald-700 dark:text-emerald-300">
                      Answer: {question.correct_option_text || question.correct_option_id}
                    </p>
                    {question.explanation && (
                      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                        {question.explanation}
                      </p>
                    )}
                    <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                      {question.correct_count} of {question.answered_count} answered correctly
                    </p>
                  </div>
                );
              })}
            </div>
          </Card>
        )}

        {loadError && (
          <Card className="border-rose-200 bg-rose-50/80 p-4 text-sm text-rose-700 dark:border-rose-900/50 dark:bg-rose-950/20 dark:text-rose-300">
            {loadError}
          </Card>
        )}

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
          <Card className="p-5 sm:p-6">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Users className="h-4 w-4 text-amber-600 dark:text-amber-300" />
                <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Participants</h2>
              </div>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {players.length} playing · {spectators.length} watching
              </span>
            </div>

            <div className="mt-4 space-y-2">
              {room.participants.map((item) => {
                const isMe = item.id === participant?.id;
                const isRoomHost = item.role === 'host';
                const canKick = isHost && !isRoomHost && room.status !== 'ended';
                return (
                  <div
                    key={item.id}
                    className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 ${
                      isMe
                        ? 'border-amber-200 bg-amber-50/70 dark:border-amber-500/30 dark:bg-amber-900/10'
                        : 'border-slate-100 bg-slate-50/60 dark:border-slate-700/60 dark:bg-slate-900/30'
                    }`}
                  >
                    <div className={`flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl ${
                      isRoomHost
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        : 'bg-white text-slate-500 dark:bg-slate-800 dark:text-slate-300'
                    }`}>
                      {isRoomHost ? <Crown className="h-4 w-4" /> : item.role === 'spectator' ? <Eye className="h-4 w-4" /> : <Users className="h-4 w-4" />}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                        {item.display_name}
                        {isMe && <span className="ml-2 text-xs font-normal text-amber-600 dark:text-amber-300">You</span>}
                      </p>
                      <p className="text-xs capitalize text-slate-500 dark:text-slate-400">
                        {item.role} · {item.status}
                      </p>
                    </div>
                    {item.role === 'player' && room.status === 'lobby' && (
                      <Badge variant={item.is_ready ? 'emerald' : 'slate'}>
                        {item.is_ready ? <Check className="h-3 w-3" /> : <Clock3 className="h-3 w-3" />}
                        {item.is_ready ? 'Ready' : 'Waiting'}
                      </Badge>
                    )}
                    {item.role === 'player' && room.status !== 'lobby' && (
                      <span className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                        {item.score ?? 0} pts
                      </span>
                    )}
                    {canKick && (
                      <Button
                        size="sm"
                        variant="ghost"
                        icon={<X className="h-3.5 w-3.5" />}
                        onClick={() => handleKick(item)}
                        loading={busy === `kick-${item.id}`}
                      >
                        Remove
                      </Button>
                    )}
                  </div>
                );
              })}
            </div>
          </Card>

          <div className="space-y-4">
            {isHost && room.status === 'lobby' && settingsDraft && (
              <Card className="p-5">
                <div className="flex items-center gap-2">
                  <Settings2 className="h-4 w-4 text-amber-600 dark:text-amber-300" />
                  <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Lobby controls</h2>
                </div>

                <div className="mt-4 space-y-3">
                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Question timer (seconds)
                    <input
                      type="number"
                      min="5"
                      max="120"
                      value={settingsDraft.question_timer_seconds}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, question_timer_seconds: event.target.value })}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                    />
                  </label>

                  <label className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 px-3 py-2 text-sm text-slate-700 dark:border-slate-700 dark:text-slate-200">
                    Auto-advance
                    <input
                      type="checkbox"
                      checked={Boolean(settingsDraft.auto_advance)}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, auto_advance: event.target.checked })}
                      className="h-4 w-4 accent-amber-500"
                    />
                  </label>

                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Reveal pause (seconds)
                    <input
                      type="number"
                      min="0"
                      max="30"
                      value={settingsDraft.reveal_pause_seconds}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, reveal_pause_seconds: event.target.value })}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                    />
                  </label>

                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Late-join cutoff ({settingsDraft.late_join_cutoff_pct}% of questions)
                    <input
                      type="range"
                      min="0"
                      max="100"
                      step="5"
                      value={settingsDraft.late_join_cutoff_pct}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, late_join_cutoff_pct: event.target.value })}
                      className="mt-2 w-full accent-amber-500"
                    />
                  </label>

                  <label className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 px-3 py-2 text-sm text-slate-700 dark:border-slate-700 dark:text-slate-200">
                    Allow late joining
                    <input
                      type="checkbox"
                      checked={Boolean(settingsDraft.allow_late_join)}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, allow_late_join: event.target.checked })}
                      className="h-4 w-4 accent-amber-500"
                    />
                  </label>

                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Accessibility time multiplier
                    <select
                      value={settingsDraft.time_multiplier_pct}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, time_multiplier_pct: Number(event.target.value) })}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                    >
                      <option value={0}>+0%</option>
                      <option value={25}>+25%</option>
                      <option value={50}>+50%</option>
                    </select>
                    <span className="mt-1 block text-[11px] font-normal text-slate-500 dark:text-slate-400">
                      Disclosed to every player and frozen when the room starts.
                    </span>
                  </label>

                  <label className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 px-3 py-2 text-sm text-slate-700 dark:border-slate-700 dark:text-slate-200">
                    Lock lobby
                    <input
                      type="checkbox"
                      checked={Boolean(settingsDraft.lobby_locked)}
                      onChange={(event) => setSettingsDraft({ ...settingsDraft, lobby_locked: event.target.checked })}
                      className="h-4 w-4 accent-amber-500"
                    />
                  </label>
                </div>

                <Button
                  className="mt-4"
                  fullWidth
                  variant="outline"
                  onClick={handleSaveSettings}
                  loading={busy === 'settings'}
                  disabled={!editable}
                >
                  Save settings
                </Button>

                <Button
                  className="mt-2"
                  fullWidth
                  icon={<Play className="h-4 w-4" />}
                  onClick={handleStart}
                  loading={busy === 'start'}
                  disabled={!canStart || busy !== null}
                >
                  Start room
                </Button>
                {players.length === 0 && (
                  <p className="mt-2 text-center text-xs text-amber-600 dark:text-amber-300">
                    At least one player must join first.
                  </p>
                )}
              </Card>
            )}

            {isPlayer && room.status === 'lobby' && (
              <Card className="p-5">
                <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Your status</h2>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                  Ready up so the host knows you are set.
                </p>
                <Button
                  className="mt-4"
                  fullWidth
                  variant={participant?.is_ready ? 'secondary' : 'primary'}
                  icon={participant?.is_ready ? <Check className="h-4 w-4" /> : <Clock3 className="h-4 w-4" />}
                  onClick={handleReady}
                  loading={busy === 'ready'}
                  disabled={room.status !== 'lobby'}
                >
                  {participant?.is_ready ? 'Ready — tap to undo' : 'I am ready'}
                </Button>
              </Card>
            )}

            {isPlayer && room.status !== 'lobby' && (
              <Card className="p-5">
                <div className="flex items-center gap-2">
                  <Zap className="h-4 w-4 text-amber-600 dark:text-amber-300" />
                  <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Your score</h2>
                </div>
                <p className="mt-3 text-3xl font-semibold text-slate-900 dark:text-white">
                  {participant?.score ?? 0}
                  <span className="ml-1 text-sm font-normal text-slate-500 dark:text-slate-400">pts</span>
                </p>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                  {myAnswer
                    ? (phase === 'question' ? 'Answer locked for this question.' : 'This question is scored.')
                    : 'Answer the open question to climb the board.'}
                </p>
              </Card>
            )}

            {isSpectator && (
              <Card className="p-5">
                <div className="flex items-center gap-2">
                  <Eye className="h-4 w-4 text-sky-600 dark:text-sky-300" />
                  <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Spectating</h2>
                </div>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                  You are watching this room. The host can still remove spectators.
                </p>
              </Card>
            )}

            <Card className="p-5">
              <h2 className="text-sm font-semibold uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                Room rules
              </h2>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Timer</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">{room.settings.question_timer_seconds}s</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Auto-advance</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">{formatSetting(room.settings.auto_advance)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Reveal pause</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">{room.settings.reveal_pause_seconds}s</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Time multiplier</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">+{room.settings.time_multiplier_pct}%</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Late join</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">{room.settings.allow_late_join ? 'On' : 'Off'}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Lobby</dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">{room.lobby_locked ? 'Locked' : 'Open'}</dd>
                </div>
              </dl>
              <p className="mt-4 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-500 dark:bg-slate-900/40 dark:text-slate-400">
                Share PIN <span className="font-semibold tracking-wider text-slate-700 dark:text-slate-200">{room.pin}</span> or send the join page link.
              </p>
            </Card>

            {isHost && (room.status === 'live' || room.status === 'paused') && (
              <Button
                fullWidth
                variant="secondary"
                icon={room.status === 'paused'
                  ? <Play className="h-4 w-4" />
                  : <Pause className="h-4 w-4" />}
                onClick={room.status === 'paused' ? handleResume : handlePause}
                loading={busy === 'resume' || busy === 'pause'}
              >
                {room.status === 'paused' ? 'Resume battle' : 'Pause battle'}
              </Button>
            )}

            {isHost && room.status !== 'ended' && room.status !== 'cancelled' && (
              <div className="space-y-2">
                <Button
                  fullWidth
                  variant="danger"
                  icon={<X className="h-4 w-4" />}
                  onClick={handleEnd}
                  loading={busy === 'end'}
                >
                  End room
                </Button>
                <Button
                  fullWidth
                  variant="ghost"
                  onClick={handleCancel}
                  loading={busy === 'cancel'}
                >
                  Cancel without results
                </Button>
              </div>
            )}
          </div>
        </div>

        <JoinQrModal
          open={qrOpen && canShareQr}
          onClose={() => setQrOpen(false)}
          title={eventInfo?.title || room.title || 'Join room'}
          value={roomJoinUrl}
          pin={room.pin}
          description="Scan with a phone camera, or copy the link to invite players."
        />
      </main>
    </div>
  );
}
