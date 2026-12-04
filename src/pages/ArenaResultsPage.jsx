import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, Medal, RefreshCw, TriangleAlert, Trophy } from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import ShareResultButton from '../components/ShareResultButton';
import DownloadResultCardButton from '../components/DownloadResultCardButton';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage,
  getHostedArenaRoomResults,
  rematchArenaRoom,
} from '../services/backend/arenaService';
import { saveArenaSession } from '../services/arenaSession';

function formatDate(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
}

export default function ArenaResultsPage() {
  const { roomId } = useParams();
  const navigate = useNavigate();
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [rematching, setRematching] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setResults(await getHostedArenaRoomResults(roomId));
    } catch (err) {
      setError(arenaErrorMessage(err));
      setResults(null);
    } finally {
      setLoading(false);
    }
  }, [roomId]);

  useEffect(() => {
    load();
  }, [load]);

  const sharePayload = useMemo(() => {
    if (!results) return null;
    const winner = results.standings?.[0];
    return {
      kind: 'arena',
      title: results.title,
      subtitle: `${results.total_questions} questions · PIN ${results.pin}`,
      score: winner?.score ?? 0,
      total: results.total_questions,
      accuracy: winner?.answered_count
        ? Math.round((winner.correct_count / winner.answered_count) * 100)
        : 0,
      nickname: winner?.nickname || '',
      playerCount: results.standings?.length || 0,
      standings: (results.standings || []).slice(0, 8).map((item) => ({
        display_name: item.display_name,
        nickname: item.nickname,
        score: item.score,
        rank: item.rank,
      })),
      date: results.ended_at,
    };
  }, [results]);

  const shareText = results
    ? `Final standings from "${results.title}" on Apex Arena! Champion: ${
        results.standings?.[0]?.display_name || 'No players'
      } with ${results.standings?.[0]?.score ?? 0} pts.`
    : '';

  const handleRematch = async () => {
    setRematching(true);
    try {
      const session = await rematchArenaRoom(roomId);
      saveArenaSession(session);
      toast.success('Rematch lobby ready', `New PIN: ${session.room.pin}`);
      navigate(`/arena/room/${session.room.id}`);
    } catch (err) {
      toast.error('Could not create rematch', arenaErrorMessage(err));
    } finally {
      setRematching(false);
    }
  };

  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="mx-auto max-w-4xl space-y-4 px-3 pb-10 pt-6 sm:px-6">
        <div className="flex items-center justify-between gap-3">
          <Link
            to="/arena"
            className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300"
          >
            <ArrowLeft className="h-4 w-4" />
            Arena home
          </Link>
          {results && (
            <div className="flex flex-wrap items-center justify-end gap-2">
              {sharePayload && (
                <>
                  <ShareResultButton
                    size="sm"
                    payload={sharePayload}
                    text={shareText}
                    title={`${results.title} results`}
                    label="Share"
                  />
                  <DownloadResultCardButton
                    size="sm"
                    variant="outline"
                    payload={sharePayload}
                  />
                </>
              )}
              <Button
                size="sm"
                variant="outline"
                icon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={handleRematch}
                loading={rematching}
              >
                Rematch
              </Button>
            </div>
          )}
        </div>

        {loading ? (
          <Card className="h-48 animate-pulse bg-slate-200/60 dark:bg-slate-800/60" />
        ) : error ? (
          <Card className="flex items-start gap-3 border-rose-200 bg-rose-50/80 p-4 dark:border-rose-900/50 dark:bg-rose-950/20">
            <TriangleAlert className="mt-0.5 h-5 w-5 flex-shrink-0 text-rose-500" />
            <div>
              <p className="text-sm font-semibold text-rose-700 dark:text-rose-300">
                Results unavailable
              </p>
              <p className="text-sm text-rose-600/90 dark:text-rose-300/80">{error}</p>
            </div>
          </Card>
        ) : (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
            <Card className="p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Trophy className="h-5 w-5 text-amber-600 dark:text-amber-300" />
                    <Badge variant="slate">Ended</Badge>
                  </div>
                  <h1 className="mt-2 text-2xl font-semibold text-slate-900 dark:text-white">
                    {results.title}
                  </h1>
                  <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                    PIN {results.pin} · v{results.version_number} · {results.total_questions} questions
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {formatDate(results.started_at)} – {formatDate(results.ended_at)}
                  </p>
                </div>
                <p className="text-sm text-slate-600 dark:text-slate-300">
                  {results.standings.length} finalists
                </p>
              </div>
            </Card>

            <Card className="p-5 sm:p-6">
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Final standings</h2>
              {results.standings.length ? (
                <div className="mt-4 space-y-2">
                  {results.standings.map((item, index) => (
                    <div
                      key={item.participant_id}
                      className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-3 dark:border-slate-700/60 dark:bg-slate-900/30"
                    >
                      <span className={`flex h-9 w-9 items-center justify-center rounded-xl text-sm font-bold ${
                        index === 0
                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                          : 'bg-white text-slate-500 dark:bg-slate-800 dark:text-slate-300'
                      }`}>
                        {index < 3 ? <Medal className="h-4 w-4" /> : item.rank}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                          {item.display_name}
                        </p>
                        {item.nickname && (
                          <p className="truncate text-xs font-semibold text-amber-700 dark:text-amber-300">
                            {item.nickname}
                          </p>
                        )}
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {item.correct_count}/{item.answered_count} correct · {Math.round(item.total_time_ms / 1000)}s
                        </p>
                      </div>
                      <span className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                        {item.score} pts
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                  No players completed this room.
                </p>
              )}
            </Card>

            <Card className="p-5 sm:p-6">
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Question recap</h2>
              <div className="mt-4 space-y-3">
                {results.questions.map((question) => (
                  <div
                    key={question.id}
                    className="rounded-xl border border-slate-100 bg-slate-50/60 p-4 dark:border-slate-700/60 dark:bg-slate-900/30"
                  >
                    <p className="text-sm font-semibold text-slate-900 dark:text-white">
                      {question.number}. {question.prompt}
                    </p>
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
                ))}
              </div>
            </Card>
          </motion.div>
        )}
      </main>
    </div>
  );
}
