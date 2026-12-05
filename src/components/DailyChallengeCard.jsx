import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Flame, Loader2 } from 'lucide-react';
import { toDateKey } from '../utils/dates';
import { getDailyChallenge, DAILY_QUESTION_COUNT } from '../utils/dailyChallenge';
import useQuizStore from '../store/useQuizStore';
import { useProfileStore } from '../store/useProfileStore';
import { ArenaDashboardCard } from './arena/ArenaDashboardCard';
import Button from './ui/Button';

export default function DailyChallengeCard({ completedToday = false, streak = 0 }) {
  const navigate = useNavigate();
  const setDailyChallenge = useQuizStore((s) => s.setDailyChallenge);
  const [loading, setLoading] = useState(false);
  const { category } = getDailyChallenge(toDateKey());
  const profile = useProfileStore((s) => s.profile);

  const handleStart = async () => {
    setLoading(true);
    try {
      const { getQuizQuestions } = await import('../services/quiz/questionEngine');
      const userLevel = profile?.unlockedLevel || 1;
      const questions = await getQuizQuestions({
        categoryId: category.id,
        userLevel,
        amount: DAILY_QUESTION_COUNT,
      });
      setDailyChallenge(category, questions);
      navigate('/quiz');
    } catch {
      setDailyChallenge(category, []);
      navigate('/quiz');
    } finally {
      setLoading(false);
    }
  };

  return (
    <ArenaDashboardCard accent="amber">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="flex items-center gap-4">
          <div className="flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl border-2 border-amber-300 bg-amber-400 text-slate-950 shadow-[3px_3px_0_0_rgba(15,23,42,0.25)] dark:border-amber-400/40 dark:shadow-[3px_3px_0_0_rgba(0,0,0,0.4)]">
            <Flame className="h-6 w-6" />
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-amber-600 dark:text-amber-400">
              Daily Challenge
            </p>
            <h3 className="font-heading text-lg text-slate-900 dark:text-white">
              {category.name}
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {DAILY_QUESTION_COUNT} questions · 2x XP
              {streak > 0 && ` · ${streak} day streak`}
            </p>
          </div>
        </div>

        <Button
          onClick={handleStart}
          disabled={completedToday || loading}
          size="md"
          className="w-full sm:w-auto"
        >
          {loading ? (
            <span className="flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" /> Loading...</span>
          ) : completedToday ? 'Completed today' : 'Start Challenge'}
        </Button>
      </div>
    </ArenaDashboardCard>
  );
}
