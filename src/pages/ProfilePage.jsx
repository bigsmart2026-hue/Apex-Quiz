import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import {
  Crown, Flame, KeyRound, Lock, Puzzle, Sparkles, Swords, Target, TrendingUp, Zap,
} from 'lucide-react';
import useQuizStore from '../store/useQuizStore';
import { useProfileStore } from '../store/useProfileStore';
import { useSubscriptionStore } from '../store/useSubscriptionStore';
import Navbar from '../components/Navbar';
import Avatar from '../components/ui/Avatar';
import Card from '../components/ui/Card';
import Badge from '../components/ui/Badge';
import ProgressBar from '../components/ui/ProgressBar';
import StatCard from '../components/ui/StatCard';
import EmptyState from '../components/ui/EmptyState';
import { ACHIEVEMENTS } from '../utils/achievements';
import { categories } from '../utils/categories';
import { getNaijaNickname } from '../utils/naijaNickname';

export default function ProfilePage() {
  const navigate = useNavigate();
  const user = useQuizStore((s) => s.user);
  const profile = useProfileStore((s) => s.profile);
  const levelInfo = useProfileStore((s) => s.levelInfo);
  const sub = useSubscriptionStore((s) => s);
  const isPremium = sub.tier === 'premium';

  if (!profile) {
    return (
      <div className="min-h-screen flex flex-col">
        <Navbar showLeaderboard={false} />
        <main className="flex-1 flex items-center justify-center p-4">
          <div className="w-10 h-10 border-3 border-amber-500 border-t-transparent rounded-full animate-spin" />
        </main>
      </div>
    );
  }

  const accuracy = profile.questionsAnswered > 0
    ? Math.round((profile.correctAnswers / profile.questionsAnswered) * 100)
    : 0;
  const nickname = profile.nickname || getNaijaNickname({ accuracyPct: accuracy });

  const unlockedAchievements = Object.keys(profile.achievements || {});

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar showLeaderboard={false} />

      <main className="flex-1 flex flex-col items-center p-4 sm:p-6">
        <div className="w-full max-w-2xl py-6 sm:py-8 space-y-6">
          {/* Identity + level */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            className="bg-white dark:bg-slate-800 rounded-2xl border border-amber-300 dark:border-amber-400/40 p-6 sm:p-8"
          >
            <div className="flex flex-col sm:flex-row items-center gap-5">
              <Avatar src={user?.photoURL} name={user?.displayName} size={72} />
              <div className="text-center sm:text-left flex-1">
                <h1 className="text-2xl sm:text-3xl font-heading text-slate-900 dark:text-white">
                  {user?.displayName}
                </h1>
                <p className="text-sm text-slate-600 dark:text-slate-400">{user?.email}</p>
                <div className="mt-2 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
                  <Badge variant="amber">Level {levelInfo.level} — {levelInfo.name}</Badge>
                  <Badge variant="amber" icon={<Sparkles className="w-3.5 h-3.5" />}>
                    {nickname}
                  </Badge>
                  <Badge variant="emerald">
                    <Flame className="w-3.5 h-3.5" /> {profile.currentStreak} day streak
                  </Badge>
                </div>
              </div>
              <div className="w-full sm:w-48 flex-shrink-0">
                <ProgressBar value={levelInfo.progress} label="Level progress" />
                <p className="text-xs text-slate-600 dark:text-slate-400 text-right mt-1 tabular-nums">
                  {levelInfo.xp.toLocaleString()} XP{levelInfo.xpToNext > 0 ? ` · ${levelInfo.xpToNext} to next` : ''}
                </p>
              </div>
            </div>
          </motion.section>

          {/* Subscription */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.03 }}
          >
            <Card className="p-5 sm:p-6 flex flex-col sm:flex-row items-center gap-4">
              <div className={`w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0 ${isPremium ? 'bg-amber-100 dark:bg-amber-900/40' : 'bg-slate-100 dark:bg-slate-700'}`}>
                <Crown className={`w-5 h-5 ${isPremium ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500 dark:text-slate-400'}`} />
              </div>
              <div className="flex-1 w-full text-center sm:text-left">
                <div className="flex items-center justify-center sm:justify-start gap-2">
                  <h2 className="font-heading text-slate-900 dark:text-white">
                    {isPremium ? 'Premium' : 'Free plan'}
                  </h2>
                  <Badge variant={isPremium ? 'amber' : 'slate'}>
                    up to {sub.questionLimit} questions
                  </Badge>
                </div>
                <div className="mt-2 max-w-xs mx-auto sm:mx-0">
                  <ProgressBar
                    value={sub.questionLimit > 0 ? Math.min(1, sub.usedThisMonth / sub.questionLimit) : 0}
                    label="Monthly generation usage"
                  />
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 tabular-nums">
                  {sub.usedThisMonth} of {sub.questionLimit} generated
                  {!sub.backendAvailable && ' · offline'}
                </p>
              </div>
              {isPremium ? (
                <button
                  onClick={() => sub.cancel()}
                  className="w-full rounded-xl border-2 border-slate-200 px-5 py-2.5 text-sm font-semibold text-slate-600 transition-colors hover:border-slate-300 dark:border-slate-600 dark:text-slate-300 sm:w-auto sm:flex-shrink-0"
                >
                  Cancel premium
                </button>
              ) : (
                <button
                  onClick={() => sub.openUpgrade()}
                  className="w-full rounded-xl bg-amber-500 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-amber-600 active:bg-amber-700 sm:w-auto sm:flex-shrink-0"
                >
                  Go Premium
                </button>
              )}
            </Card>
          </motion.section>

          {/* New feature shortcuts */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.04 }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <Card className="relative overflow-hidden p-5">
              <div className="pointer-events-none absolute -right-8 -top-10 h-32 w-32 rounded-full bg-amber-400/15 blur-2xl" />
              <div className="relative">
                <div className="flex items-center gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                    <Sparkles className="h-5 w-5" />
                  </span>
                  <p className="text-caption text-amber-700 dark:text-amber-300">Naija identity</p>
                </div>
                <h2 className="mt-3 font-heading text-2xl text-slate-900 dark:text-white">
                  {nickname}
                </h2>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                  Your name updates as your accuracy and answer speed improve.
                </p>
                <button
                  type="button"
                  onClick={() => navigate('/')}
                  className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-amber-700 hover:text-amber-800 dark:text-amber-300 dark:hover:text-amber-200"
                >
                  Back to dashboard
                </button>
              </div>
            </Card>

            <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#07111f] p-5 text-white shadow-[0_24px_70px_-35px_rgba(2,6,23,0.9)]">
              <div className="pointer-events-none absolute -right-10 -top-12 h-40 w-40 rounded-full bg-amber-400/20 blur-3xl" />
              <div className="relative">
                <div className="flex items-center gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-400/15 text-amber-300">
                    <Swords className="h-5 w-5" />
                  </span>
                  <p className="text-xs font-bold uppercase tracking-widest text-amber-300/80">
                    Apex Arena
                  </p>
                </div>
                <h2 className="mt-3 font-heading text-2xl">Take it live</h2>
                <p className="mt-1 text-sm text-white/55">
                  Host a battle room or join one with a six-digit PIN.
                </p>
                <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                  <button
                    type="button"
                    onClick={() => navigate('/arena')}
                    className="rounded-xl bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400"
                  >
                    Host a room
                  </button>
                  <button
                    type="button"
                    onClick={() => navigate('/arena/join')}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-white/20 bg-white/5 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-white/10"
                  >
                    <KeyRound className="h-4 w-4" /> Join with PIN
                  </button>
                </div>
              </div>
            </div>
          </motion.section>

          {/* Stats */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 }}
            className="grid grid-cols-2 lg:grid-cols-4 gap-3"
          >
            <StatCard label="Quizzes" value={profile.quizzesCompleted} icon={<Zap className="w-5 h-5" />} />
            <StatCard label="Answered" value={profile.questionsAnswered} icon={<Puzzle className="w-5 h-5" />} />
            <StatCard label="Accuracy" value={`${accuracy}%`} icon={<Target className="w-5 h-5" />} />
            <StatCard label="Best score" value={`${profile.bestScorePct}%`} icon={<TrendingUp className="w-5 h-5" />} />
          </motion.section>

          {/* Category mastery */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1 }}
          >
            <h2 className="text-xl font-heading text-slate-900 dark:text-white mb-3 px-1">
              Category Mastery
            </h2>
            <Card className="p-5 space-y-4">
              {categories.map((category) => {
                const stat = profile.categoryStats?.[category.id];
                const mastery = stat?.answered
                  ? Math.min(100, Math.round((stat.correct / stat.answered) * 100))
                  : 0;
                return (
                  <div key={category.id} className="space-y-1">
                    <div className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:justify-between">
                      <span className="flex items-center gap-2 font-medium text-slate-600 dark:text-slate-300">
                        <category.icon className="w-4 h-4 text-amber-500" />
                        {category.name}
                      </span>
                      <span className="text-xs tabular-nums text-slate-600 dark:text-slate-400">
                        {stat?.answered ? `${stat.answered} answered · ${mastery}%` : 'Not played'}
                      </span>
                    </div>
                    <ProgressBar
                      value={mastery / 100}
                      barClassName={mastery >= 80 ? 'bg-emerald-500' : 'bg-amber-500'}
                    />
                  </div>
                );
              })}
            </Card>
          </motion.section>

          {/* Achievements */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.15 }}
          >
            <h2 className="text-xl font-heading text-slate-900 dark:text-white mb-3 px-1">
              Achievements{' '}
              <span className="text-sm font-sans text-slate-600 dark:text-slate-400">
                ({unlockedAchievements.length}/{ACHIEVEMENTS.length})
              </span>
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {ACHIEVEMENTS.map((achievement) => {
                const unlocked = profile.achievements?.[achievement.id];
                return (
                  <div
                    key={achievement.id}
                    className={`p-4 rounded-xl border-2 transition-colors ${
                      unlocked
                        ? 'border-amber-200 dark:border-amber-700 bg-amber-50/60 dark:bg-amber-900/20'
                        : 'border-slate-200 dark:border-slate-700 bg-white/50 dark:bg-slate-800/50'
                    }`}
                  >
                    <div className={`text-2xl mb-2 ${unlocked ? '' : 'opacity-30 grayscale'}`} aria-hidden="true">
                      {unlocked ? <achievement.Icon className="w-6 h-6 text-amber-500" /> : <Lock className="w-6 h-6 text-slate-300 dark:text-slate-600 inline" />}
                    </div>
                    <p className={`text-sm font-semibold ${unlocked ? 'text-slate-900 dark:text-white' : 'text-slate-600 dark:text-slate-400'}`}>
                      {achievement.title}
                    </p>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                      {achievement.description}
                    </p>
                  </div>
                );
              })}
            </div>
            {unlockedAchievements.length === 0 && (
              <EmptyState
                icon={<Lock className="w-6 h-6" />}
                title="No badges yet"
                description="Complete quizzes to unlock your first achievement."
              />
            )}
          </motion.section>
        </div>
      </main>
    </div>
  );
}