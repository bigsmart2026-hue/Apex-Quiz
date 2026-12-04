import { useEffect, useMemo } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Award,
  Clock,
  Crown,
  Medal,
  Sparkles,
  Target,
  Trophy,
  TriangleAlert,
  Users,
  Zap,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Logo from '../components/Logo';
import Confetti from '../components/Confetti';
import Button from '../components/ui/Button';
import ShareResultButton from '../components/ShareResultButton';
import DownloadResultCardButton from '../components/DownloadResultCardButton';
import { decodeSharePayload } from '../utils/shareResult';

function formatTime(ms) {
  const seconds = Math.round(Number(ms || 0) / 1000);
  if (!seconds) return '—';
  const minutes = Math.floor(seconds / 60);
  return minutes > 0 ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function formatDate(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  } catch {
    return '';
  }
}

function Stat({ label, value, icon }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.055] p-3 backdrop-blur-sm">
      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.18em] text-white/45">
        {icon}
        {label}
      </div>
      <p className="mt-1 truncate text-lg font-bold text-white">{value}</p>
    </div>
  );
}

function MetaUpdate({ result }) {
  useEffect(() => {
    const previousTitle = document.title;
    const description = result
      ? `${result.title || 'Shared result'} on Apex Quiz${result.nickname ? ` — ${result.nickname}` : ''}.`
      : 'View a shared Apex Quiz result.';
    document.title = result ? `${result.title || 'Shared Result'} · Apex Quiz` : 'Shared Result · Apex Quiz';

    const meta = (selector) => document.querySelector(selector);
    const descriptionTag = meta('meta[name="description"]');
    const ogTitle = meta('meta[property="og:title"]');
    const ogDescription = meta('meta[property="og:description"]');
    const ogImage = meta('meta[property="og:image"]');
    const previous = {
      description: descriptionTag?.getAttribute('content'),
      ogTitle: ogTitle?.getAttribute('content'),
      ogDescription: ogDescription?.getAttribute('content'),
      ogImage: ogImage?.getAttribute('content'),
    };
    descriptionTag?.setAttribute('content', description);
    ogTitle?.setAttribute('content', document.title);
    ogDescription?.setAttribute('content', description);
    if (ogImage && typeof window !== 'undefined') {
      ogImage.setAttribute(
        'content',
        new URL('/logo-emblem-512.png', window.location.origin).toString(),
      );
    }

    return () => {
      document.title = previousTitle;
      if (previous.description != null) descriptionTag?.setAttribute('content', previous.description);
      if (previous.ogTitle != null) ogTitle?.setAttribute('content', previous.ogTitle);
      if (previous.ogDescription != null) ogDescription?.setAttribute('content', previous.ogDescription);
      if (previous.ogImage != null) ogImage?.setAttribute('content', previous.ogImage);
    };
  }, [result]);

  return null;
}

export default function SharedResultPage() {
  const { payload } = useParams();
  const navigate = useNavigate();
  const result = useMemo(() => decodeSharePayload(payload), [payload]);

  if (!result) {
    return (
      <div className="min-h-screen">
        <MetaUpdate result={null} />
        <Navbar />
        <main className="mx-auto flex max-w-lg flex-col items-center px-4 py-16">
          <div className="w-full rounded-[2rem] border border-white/10 bg-[#07111f] p-7 text-center text-white shadow-[0_30px_80px_-24px_rgba(2,6,23,0.8)]">
            <div className="dark flex justify-center">
              <Logo size={52} />
            </div>
            <TriangleAlert className="mx-auto mt-6 h-10 w-10 text-rose-400" />
            <h1 className="mt-3 text-2xl font-heading text-white">
              This result link is invalid
            </h1>
            <p className="mt-2 text-sm text-white/55">
              Ask your friend for a fresh share link, or start a quiz of your own.
            </p>
            <Button className="mt-6" onClick={() => navigate('/')}>
              Play Apex Quiz
            </Button>
          </div>
        </main>
      </div>
    );
  }

  const isArena = result.kind === 'arena';
  const standings = Array.isArray(result.standings) ? result.standings.slice(0, 8) : [];
  const winner = standings[0];
  const accuracy = Math.max(0, Math.min(100, Number(result.accuracy) || 0));
  const score = Number(result.score) || 0;
  const total = Number(result.total) || 0;
  const nickname = result.nickname || winner?.nickname;
  const champion = winner?.display_name || nickname || 'No players';
  const date = formatDate(result.date);
  const accent = accuracy >= 80 ? 'text-emerald-300' : accuracy >= 50 ? 'text-amber-300' : 'text-rose-300';
  const shareText = isArena
    ? `Final standings from "${result.title}" on Apex Arena! Champion: ${champion} with ${score} pts.`
    : `I scored ${score}/${total} (${accuracy}%) and earned the Naija name "${nickname || 'Quiz Player'}" on Apex Quiz!`;

  return (
    <div className="min-h-screen">
      <MetaUpdate result={result} />
      {!isArena && accuracy >= 80 && <Confetti />}
      <Navbar />
      <main className="mx-auto max-w-3xl space-y-5 px-3 pb-14 pt-6 sm:px-6">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: 'easeOut' }}
          className="space-y-5"
        >
          <div className="relative overflow-hidden rounded-[2rem] border border-white/10 bg-[#07111f] text-white shadow-[0_32px_90px_-26px_rgba(2,6,23,0.85)] ring-1 ring-amber-300/10">
            <div className="pointer-events-none absolute -left-24 -top-28 h-80 w-80 rounded-full bg-amber-400/20 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-32 -right-20 h-96 w-96 rounded-full bg-emerald-400/10 blur-3xl" />
            <div className="pointer-events-none absolute inset-0 opacity-[0.045] [background-image:linear-gradient(to_right,white_1px,transparent_1px),linear-gradient(to_bottom,white_1px,transparent_1px)] [background-size:36px_36px]" />

            <div className="relative p-5 sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="dark">
                  <Logo size={46} />
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300/25 bg-amber-300/10 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[0.18em] text-amber-200">
                    <Sparkles className="h-3.5 w-3.5" />
                    Shared result
                  </span>
                  {date && (
                    <span className="text-xs font-medium text-white/40">{date}</span>
                  )}
                </div>
              </div>

              <div className="mt-9 grid gap-8 sm:grid-cols-[1fr_auto] sm:items-center">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-[0.32em] text-amber-300/75">
                    {isArena ? 'Arena finale' : 'Quiz complete'}
                  </p>
                  <h1 className="mt-2 max-w-xl text-3xl font-heading leading-[1.05] text-white sm:text-5xl">
                    {result.title || (isArena ? 'Arena Battle' : 'Quiz Result')}
                  </h1>
                  {result.subtitle && (
                    <p className="mt-2 text-sm font-medium text-white/45">
                      {result.subtitle}
                    </p>
                  )}

                  <div className="mt-6 flex flex-wrap items-end gap-x-3 gap-y-2">
                    {isArena ? (
                      <>
                        <span className="max-w-full truncate font-heading text-5xl leading-none text-transparent bg-gradient-to-b from-amber-100 via-amber-300 to-amber-500 bg-clip-text sm:text-7xl">
                          {champion}
                        </span>
                        <span className={`pb-1 text-sm font-bold uppercase tracking-[0.2em] ${accent}`}>
                          {score} pts
                        </span>
                      </>
                    ) : (
                      <>
                        <span
                          aria-label={`${score} of ${total} correct`}
                          className="font-heading text-6xl leading-none text-transparent bg-gradient-to-b from-amber-100 via-amber-300 to-amber-500 bg-clip-text sm:text-8xl"
                        >
                          {score}
                          <span className="text-3xl text-amber-200/55 sm:text-4xl"> / {total}</span>
                        </span>
                        <span className="pb-2 text-[10px] font-bold uppercase tracking-[0.25em] text-white/40">
                          correct
                        </span>
                      </>
                    )}
                  </div>

                  {nickname && (
                    <div className="mt-5 inline-flex flex-wrap items-center gap-2 rounded-full border border-amber-300/20 bg-amber-300/10 px-4 py-2">
                      <Award className="h-4 w-4 text-amber-300" />
                      <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-amber-200/70">
                        {isArena ? 'Champion Naija name' : 'Your Naija name'}
                      </span>
                      <span className="text-sm font-bold text-amber-100">{nickname}</span>
                    </div>
                  )}
                </div>

                <div
                  className="relative mx-auto flex h-40 w-40 items-center justify-center rounded-full p-[2px] sm:mx-0"
                  style={{
                    background: `conic-gradient(#fbbf24 ${accuracy * 3.6}deg, rgba(255,255,255,0.08) 0deg)`,
                  }}
                  role="img"
                  aria-label={`${accuracy}% accuracy`}
                >
                  <div className="flex h-full w-full flex-col items-center justify-center rounded-full bg-[#07111f]">
                    <span className={`font-heading text-4xl ${accent}`}>
                      {accuracy}
                      <span className="text-xl">%</span>
                    </span>
                    <span className="text-[9px] font-bold uppercase tracking-[0.24em] text-white/35">
                      accuracy
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {isArena ? (
                  <>
                    <Stat label="Players" value={String(result.playerCount || standings.length)} icon={<Users className="h-3.5 w-3.5" />} />
                    <Stat label="Questions" value={String(total)} icon={<Target className="h-3.5 w-3.5" />} />
                    <Stat label="Winning score" value={`${score} pts`} icon={<Zap className="h-3.5 w-3.5" />} />
                    <Stat label="Top rank" value="1st place" icon={<Crown className="h-3.5 w-3.5" />} />
                  </>
                ) : (
                  <>
                    <Stat label="Points" value={result.points != null ? `+${result.points}` : '—'} icon={<Zap className="h-3.5 w-3.5" />} />
                    <Stat label="Time" value={formatTime(result.timeTakenMs)} icon={<Clock className="h-3.5 w-3.5" />} />
                    <Stat label="Questions" value={String(total)} icon={<Target className="h-3.5 w-3.5" />} />
                    <Stat label="Result" value={accuracy >= 80 ? 'Excellent' : accuracy >= 50 ? 'Good effort' : 'Keep trying'} icon={<Trophy className="h-3.5 w-3.5" />} />
                  </>
                )}
              </div>

              {isArena && nickname && (
                <p className="mt-4 rounded-xl border border-amber-300/15 bg-amber-300/[0.07] px-4 py-2.5 text-sm font-semibold text-amber-200">
                  Champion&apos;s Naija name: {nickname}
                </p>
              )}
            </div>

            <div className="relative flex flex-wrap items-center justify-between gap-2 border-t border-white/10 bg-white/[0.035] px-5 py-3 sm:px-8">
              <p className="text-[10px] font-bold uppercase tracking-[0.24em] text-white/35">
                Apex Quiz · Play. Compete. Rise.
              </p>
              <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-amber-300/70">
                {isArena ? 'Arena battle' : 'Single-player result'}
              </p>
            </div>
          </div>

          {isArena && standings.length > 0 && (
            <div className="overflow-hidden rounded-[2rem] border border-white/10 bg-[#07111f] p-5 text-white shadow-[0_24px_70px_-30px_rgba(2,6,23,0.8)] sm:p-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xl font-heading text-white">Final standings</h2>
                <span className="text-xs font-semibold uppercase tracking-[0.18em] text-white/35">
                  {standings.length} players
                </span>
              </div>
              <div className="mt-5 space-y-2.5">
                {standings.map((item, index) => (
                  <div
                    key={`${item.display_name}-${index}`}
                    className={`flex items-center gap-3 rounded-2xl border px-3 py-3 ${
                      index === 0
                        ? 'border-amber-300/25 bg-gradient-to-r from-amber-300/15 via-amber-300/[0.06] to-transparent'
                        : 'border-white/10 bg-white/[0.045]'
                    }`}
                  >
                    <span className={`flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl text-sm font-bold ${
                      index === 0
                        ? 'bg-amber-300 text-amber-950 shadow-[0_0_24px_rgba(251,191,36,0.35)]'
                        : index < 3
                          ? 'bg-white/10 text-white/70'
                          : 'bg-white/[0.06] text-white/45'
                    }`}>
                      {index < 3 ? <Medal className="h-4 w-4" /> : item.rank || index + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-white">
                        {item.display_name}
                      </p>
                      {item.nickname && (
                        <p className="truncate text-xs font-semibold text-amber-300/80">
                          {item.nickname}
                        </p>
                      )}
                    </div>
                    <span className="text-sm font-bold text-amber-200">
                      {item.score} pts
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="relative overflow-hidden rounded-[2rem] border border-white/10 bg-[#07111f] p-6 text-center text-white shadow-[0_24px_70px_-30px_rgba(2,6,23,0.8)] sm:p-8">
            <div className="pointer-events-none absolute -right-16 -top-20 h-52 w-52 rounded-full bg-amber-400/15 blur-3xl" />
            <div className="relative">
              <p className="text-sm font-medium text-white/55">
                {isArena
                  ? 'Want a battle like this? Host your own Arena room.'
                  : 'Think you can beat this score? Take the quiz.'}
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-3">
                <Button onClick={() => navigate(isArena ? '/arena' : '/')}>
                  {isArena ? 'Create an Arena' : 'Play Apex Quiz'}
                </Button>
                <ShareResultButton
                  payload={result}
                  text={shareText}
                  title={`${result.title || 'Apex Quiz'} result`}
                  label="Share this result"
                />
                <DownloadResultCardButton payload={result} />
                <Link
                  to="/leaderboard"
                  className="inline-flex items-center rounded-xl border-2 border-white/15 px-5 py-2.5 text-sm font-semibold text-white/75 transition-colors hover:border-amber-300/60 hover:text-amber-200"
                >
                  View leaderboard
                </Link>
              </div>
            </div>
          </div>
        </motion.div>
      </main>
    </div>
  );
}
